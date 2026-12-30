"""
调度任务、初始化与日志维护。
"""

import logging
from datetime import datetime, timedelta
from pathlib import Path

from .. import config, runtime
from ..core.database import config_db
from ..core.logging_utils import DailyFileHandler
from ..services.ai_organizer import (
    auto_organizer,
    organize_enabled,
    organize_interval,
)
from ..services.embress_renamer import OperationBusy


def scheduled_scan() -> None:
    try:
        runtime.app.logger.info("Start scheduled scanning … …")
        result = runtime.renamer.scan_and_rename()
        config_db.add_scan_history(result)
        runtime.app.logger.info(f"Scheduled scanning completed: {result}")
        runtime.email_notifier.send_notification(result)
    except OperationBusy:
        # 手动任务或上一轮任务仍在执行：跳过本轮即可，不写错误历史、不发通知
        runtime.app.logger.info("定时扫描跳过：已有扫描或整理任务正在执行")
    except Exception as exc:
        runtime.app.logger.exception("Scheduled scanning failed")
        error_result = {
            "status": "error",
            "message": str(exc),
            "timestamp": datetime.now().isoformat(),
        }
        config_db.add_scan_history(error_result)
        runtime.email_notifier.send_notification(error_result)


def _job_next_run_time(job_id: str):
    """返回任务下次执行时间字符串，未运行返回 None"""
    job = runtime.scheduler.get_job(job_id)
    if not job or job.next_run_time is None:
        return None
    return job.next_run_time.astimezone().strftime("%Y-%m-%d %H:%M:%S")


def scheduled_organize() -> None:
    """定时智能整理：把散落的剧集文件归类到规范目录"""
    if not organize_enabled():
        return
    try:
        runtime.app.logger.info("Start scheduled auto organizing … …")
        result = auto_organizer.run()
        if result.get("busy"):
            # 手动任务或扫描任务正在执行：跳过本轮，不污染扫描历史
            runtime.app.logger.info("定时智能整理跳过：已有扫描或整理任务正在执行")
            return
        runtime.app.logger.info("Auto organizing completed: %s", result.get("status"))
        # 无候选文件时不留痕，避免污染扫描历史
        if result.get("processed") or result.get("status") == "error":
            config_db.add_scan_history(result)
        if result.get("status") == "completed" and result.get("moved"):
            runtime.email_notifier.send_notification(result)
    except Exception as exc:
        runtime.app.logger.exception("Scheduled auto organizing failed")
        error_result = {
            "status": "error",
            "scan_type": "organize",
            "message": str(exc),
            "timestamp": datetime.now().isoformat(),
            "target": "AUTO",
        }
        config_db.add_scan_history(error_result)
        runtime.email_notifier.send_notification(error_result)


def setup_logging() -> None:
    config.LOGS_PATH.mkdir(parents=True, exist_ok=True)

    fmt = "%(asctime)s - %(levelname)s - %(name)s - %(message)s"
    formatter = logging.Formatter(fmt)

    file_handler = DailyFileHandler(log_dir=config.LOGS_PATH, base_name="app")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
    if not any(isinstance(h, DailyFileHandler) for h in root_logger.handlers):
        root_logger.addHandler(file_handler)
    if not any(isinstance(h, logging.StreamHandler) for h in root_logger.handlers):
        root_logger.addHandler(console_handler)
    runtime.app.logger.propagate = True
    werkzeug_logger = logging.getLogger("werkzeug")
    werkzeug_logger.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
    werkzeug_logger.handlers.clear()
    werkzeug_logger.addHandler(file_handler)
    werkzeug_logger.addHandler(console_handler)
    werkzeug_logger.propagate = False


def get_aligned_start(interval_seconds: int) -> datetime:
    now = datetime.now()
    anchor = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elapsed = (now - anchor).total_seconds()
    next_interval_index = int(elapsed // interval_seconds) + 1
    aligned_seconds = next_interval_index * interval_seconds
    aligned_time = anchor + timedelta(seconds=aligned_seconds)

    return aligned_time


def clean_old_logs():
    """清理超过5天的日志文件"""
    log_dir = Path(config.LOGS_PATH)
    if not log_dir.exists():
        return
    cutoff_time = datetime.now() - timedelta(days=5)
    deleted_files = []

    for log_file in log_dir.glob("*.log"):
        if not (
            log_file.name.startswith("emby_renamer_")
            or log_file.name.startswith("app_")
            or log_file.name.startswith("email_notifier_")
        ):
            continue

        # 获取文件修改时间
        mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
        if mtime < cutoff_time:
            try:
                log_file.unlink()
                deleted_files.append(log_file.name)
            except Exception as e:
                runtime.app.logger.error(
                    f"Failed to delete old log file {log_file.name}: {str(e)}"
                )

    if deleted_files:
        runtime.app.logger.info(
            f"Deleted {len(deleted_files)} old log files: {', '.join(deleted_files)}"
        )
    else:
        runtime.app.logger.debug("No old log files to delete")


def init_scheduler() -> None:
    scheduler = runtime.scheduler
    if not scheduler.running:
        # 扫描任务（默认暂停）
        scan_job = scheduler.add_job(
            func=scheduled_scan,
            trigger="interval",
            seconds=config.SCAN_INTERVAL,
            id="scan_job",
            name="文件扫描任务",
            start_date=get_aligned_start(config.SCAN_INTERVAL),
            replace_existing=True,
        )
        scan_job.pause()

        # 智能整理任务（按开关状态决定是否运行）
        organize_job = scheduler.add_job(
            func=scheduled_organize,
            trigger="interval",
            seconds=organize_interval(),
            id="organize_job",
            name="智能整理任务",
            start_date=get_aligned_start(organize_interval()),
            replace_existing=True,
        )
        if organize_enabled():
            organize_job.resume()
        else:
            organize_job.pause()

        # 日志清理任务（始终运行）
        scheduler.add_job(
            func=clean_old_logs,
            trigger="cron",
            hour=1,
            minute=0,
            id="log_cleanup_job",
            name="日志清理任务",
            replace_existing=True,
        )

        scheduler.start()
        runtime.app.logger.info(
            "Scheduler started. scan_job is paused by default, log_cleanup_job is active."
        )
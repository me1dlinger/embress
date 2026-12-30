"""
系统状态、调度开关与扫描间隔路由。
"""

from apscheduler.schedulers.base import (  # type: ignore
    STATE_PAUSED,
    STATE_RUNNING,
    STATE_STOPPED,
)
from flask import jsonify, request  # type: ignore

from ... import config, runtime
from ...core.database import config_db
from ...services.ai_organizer import (
    organize_enabled,
    organize_interval,
    organize_model_id,
    organize_provider_id,
)
from ...services.ai_renamer import ai_renamer
from ..helpers import enrich_path_fields
from ..scheduler import _job_next_run_time, get_aligned_start, scheduled_scan


def register_status_routes(app) -> None:
    @app.route("/api/status")
    def get_status():
        scheduler = runtime.scheduler
        job = scheduler.get_job("scan_job")
        if not job:
            scheduler_state = STATE_STOPPED
            next_run_time = None
        elif job.next_run_time is None:
            scheduler_state = STATE_PAUSED
            next_run_time = "已暂停"
        else:
            scheduler_state = STATE_RUNNING
            next_run_time = job.next_run_time.astimezone().strftime(
                "%Y-%m-%d %H:%M:%S"
            )

        last_scan = config_db.get_last_scan_result()
        last_effect_scan = config_db.get_last_effect_scan_result()

        if last_scan and "unrenamed_files" in last_scan:
            last_scan["unrenamed_files"] = enrich_path_fields(
                last_scan["unrenamed_files"]
            )

        if last_effect_scan and "unrenamed_files" in last_effect_scan:
            last_effect_scan["unrenamed_files"] = enrich_path_fields(
                last_effect_scan["unrenamed_files"]
            )

        return jsonify(
            {
                "media_path": config.MEDIA_PATH,
                "scan_interval": config.SCAN_INTERVAL,
                "last_scan": last_scan,
                "last_effect_scan": last_effect_scan,
                "scheduler_running": scheduler_state,
                "total_scans": config_db.get_scan_history_count(),
                "total_whitelist": len(config_db.get_whitelist()),
                "next_scan_time": next_run_time,
                "scheduler_state_name": {
                    STATE_STOPPED: "已停止",
                    STATE_RUNNING: "运行中",
                    STATE_PAUSED: "已暂停",
                }.get(scheduler_state, f"UNKNOWN({scheduler_state})"),
                "ai_enabled": ai_renamer.is_configured(),
                "organize_enabled": organize_enabled(),
                "organize_interval": organize_interval(),
                "organize_provider_id": organize_provider_id(),
                "organize_model_id": organize_model_id(),
                "organize_next_run_time": _job_next_run_time("organize_job"),
            }
        )

    @app.route("/api/scheduler/toggle", methods=["POST"])
    def toggle_scheduler():
        try:
            scheduler = runtime.scheduler
            job = scheduler.get_job("scan_job")
            if not job:
                return jsonify({"success": False, "message": "扫描任务不存在"}), 404

            if job.next_run_time is None:
                job.resume()
                msg = "扫描任务已启动"
                running = True
            else:
                job.pause()
                msg = "扫描任务已停止"
                running = False

            app.logger.info(msg)
            return jsonify(
                {
                    "success": True,
                    "scan_job_running": running,
                    "message": msg,
                }
            )
        except Exception as exc:
            app.logger.exception("切换扫描任务状态失败")
            return jsonify({"success": False, "message": str(exc)}), 500

    @app.route("/api/config/scan-interval", methods=["POST"])
    def update_scan_interval():
        """更新扫描间隔配置并重新调度任务"""
        scheduler = runtime.scheduler

        data = request.get_json(silent=True) or {}
        new_interval = data.get("scan_interval")

        if not new_interval:
            return jsonify({"success": False, "message": "缺少 scan_interval 参数"}), 200
        try:
            new_interval = int(new_interval)
        except ValueError:
            return jsonify({"success": False, "message": "scan_interval 必须是整数"}), 200

        try:
            # 更新全局配置
            config.SCAN_INTERVAL = new_interval

            # 获取当前任务
            job = scheduler.get_job("scan_job")

            if job:
                # 更新任务间隔
                scheduler.reschedule_job(
                    "scan_job",
                    trigger="interval",
                    seconds=config.SCAN_INTERVAL,
                    start_date=get_aligned_start(config.SCAN_INTERVAL),
                )
                app.logger.info(
                    f"已更新扫描间隔为 {config.SCAN_INTERVAL} 秒，下次执行时间: {get_aligned_start(config.SCAN_INTERVAL)}"
                )
            else:
                # 如果任务不存在，创建新任务
                scheduler.add_job(
                    func=scheduled_scan,
                    trigger="interval",
                    seconds=config.SCAN_INTERVAL,
                    id="scan_job",
                    name="文件扫描任务",
                    start_date=get_aligned_start(config.SCAN_INTERVAL),
                    replace_existing=True,
                )
                app.logger.info(
                    f"已创建新的扫描任务，间隔为 {config.SCAN_INTERVAL} 秒，首次执行时间: {get_aligned_start(config.SCAN_INTERVAL)}"
                )

            return jsonify(
                {
                    "success": True,
                    "scan_interval": config.SCAN_INTERVAL,
                    "next_run_time": get_aligned_start(config.SCAN_INTERVAL).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),
                    "message": f"扫描间隔已更新为 {config.SCAN_INTERVAL} 秒",
                }
            )
        except Exception as e:
            app.logger.error(f"更新扫描间隔失败: {str(e)}")
            return (
                jsonify({"success": False, "message": f"更新扫描间隔失败: {str(e)}"}),
                200,
            )
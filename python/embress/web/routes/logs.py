"""
日志查看路由。
"""

from datetime import datetime
from pathlib import Path

from flask import jsonify  # type: ignore

from ... import config


def register_logs_routes(app) -> None:
    @app.route("/api/logs")
    def get_logs():
        log_dir = Path(config.LOGS_PATH)
        if not log_dir.exists():
            return jsonify({"logs": []})
        logs = []
        for log_file in sorted(log_dir.glob("*.log"), reverse=True):
            stat = log_file.stat()
            logs.append(
                {
                    "name": log_file.name,
                    "size": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                }
            )
        return jsonify({"logs": logs})

    @app.route("/api/logs/<filename>")
    def get_log_content(filename: str):
        log_dir = Path(config.LOGS_PATH).resolve()
        if Path(filename).name != filename or not filename.endswith(".log"):
            return jsonify({"error": "非法文件名"}), 400
        log_file = (log_dir / filename).resolve()
        if log_dir not in log_file.parents or not log_file.exists():
            return jsonify({"error": "日志文件不存在"}), 404
        try:
            with log_file.open("r", encoding="utf-8") as f:
                lines = f.readlines()
            content = "".join(lines[-1000:])
            return jsonify(
                {"filename": filename, "content": content, "total_lines": len(lines)}
            )
        except Exception as exc:
            app.logger.exception("Failed to read log")
            return jsonify({"error": f"读取日志失败: {exc}"}), 500
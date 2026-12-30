"""
扫描历史与变更记录路由。
"""

import os
from pathlib import Path

from flask import jsonify, request  # type: ignore

from ... import config
from ...core.database import config_db
from ..helpers import enrich_path_fields


def register_history_routes(app) -> None:
    @app.route("/api/history/<filter_flag>")
    def get_history(filter_flag: str):
        historys = config_db.get_scan_history(filter_flag)
        for history in historys:
            if "unrenamed_files" in history:
                history["unrenamed_files"] = enrich_path_fields(
                    history["unrenamed_files"]
                )
        return jsonify({"history": historys, "total": len(historys)})

    @app.route("/api/change-records")
    def get_change_records():
        try:
            # 获取分组的节目列表
            shows = config_db.get_change_records_by_shows(limit=200)
            return jsonify({"shows": shows, "total": len(shows)})
        except Exception as e:
            app.logger.error(f"Failed to get change records: {e}")
            return jsonify({"shows": [], "total": 0, "error": str(e)}), 500

    @app.route("/api/change-records/show", methods=["POST"])
    def get_change_records_by_show():
        data = request.get_json(silent=True) or {}
        media_type = data.get("media_type")
        show_name = data.get("show_name")
        if not media_type or not show_name:
            return jsonify({"success": False, "message": "缺少参数"}), 400
        try:
            records = config_db.get_change_records_by_show(
                media_type, show_name, limit=200
            )
            media_root_path = Path(config.MEDIA_PATH).resolve()
            for record in records:
                try:
                    absolute_path = Path(record["path"]).resolve()
                    season_absolute_path = Path(record["season_dir"]).resolve()
                    record["relative_path"] = str(
                        absolute_path.relative_to(media_root_path)
                    )
                    record["season_relative_path"] = str(
                        season_absolute_path.relative_to(media_root_path)
                    )
                except ValueError:
                    media_str = str(media_root_path)
                    record["relative_path"] = record["path"].replace(
                        media_str + os.sep, ""
                    )
                    record["season_relative_path"] = record["season_dir"].replace(
                        media_str + os.sep, ""
                    )
                original_dir = record.get("original_dir")
                if original_dir and record.get("original"):
                    try:
                        record["original_relative_path"] = str(
                            (Path(original_dir) / record["original"])
                            .resolve()
                            .relative_to(media_root_path)
                        )
                    except ValueError:
                        record["original_relative_path"] = str(
                            Path(original_dir) / record["original"]
                        )
                else:
                    record["original_relative_path"] = record.get("original")
            return jsonify({"records": records, "total": len(records)})
        except Exception as e:
            app.logger.error(f"Failed to get change records for show {show_name}: {e}")
            return jsonify({"records": [], "total": 0, "error": str(e)}), 500
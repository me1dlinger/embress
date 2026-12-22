"""
正则配置路由。
"""

from flask import jsonify, request  # type: ignore

from ...core.database import config_db
from ...services.embress_renamer import RegexLoader


def register_regex_routes(app) -> None:
    @app.route("/api/regex-patterns", methods=["GET"])
    def get_regex_patterns():
        try:
            patterns = config_db.get_regex_patterns()
            return jsonify({"success": True, "patterns": patterns})
        except Exception as exc:
            app.logger.exception("Reading regex configuration failed")
            return jsonify({"success": False, "message": str(exc)}), 500

    @app.route("/api/regex-patterns", methods=["POST"])
    def update_regex_patterns():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"success": False, "message": "请求体必须为 JSON 对象"}), 400
        if not {"season_episode", "episode_only"}.issubset(payload.keys()):
            return (
                jsonify(
                    {
                        "success": False,
                        "message": "缺少必要字段: season_episode / episode_only",
                    }
                ),
                400,
            )
        try:
            config_db.update_regex_patterns(payload)
            RegexLoader.force_reload()
            return jsonify({"success": True, "message": "正则配置已更新"})
        except Exception as exc:
            app.logger.exception("Writing regex configuration failed")
            return jsonify({"success": False, "message": str(exc)}), 500
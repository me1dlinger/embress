"""
首页与鉴权路由。
"""

from flask import jsonify, render_template, request  # type: ignore

from ... import config


def register_auth_routes(app) -> None:
    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/api/auth", methods=["POST"])
    def authenticate():
        data = request.get_json(silent=True) or {}
        if data.get("access_key") == config.ACCESS_KEY:
            return jsonify({"success": True, "message": "验证成功"})
        return jsonify({"success": False, "message": "访问密钥错误"})
"""
Flask 应用工厂：创建 app、注册访问密钥守卫与全部路由。
"""

import hmac

from flask import Flask, jsonify, request  # type: ignore

from .. import config, runtime
from .routes import register_routes

WHITELIST_ENDPOINTS = {
    "static",
    "index",
    "authenticate",
}


def _unauthorized():
    """统一401响应"""
    return jsonify({"success": False, "message": "未授权或密钥无效"}), 401


def create_app(import_name: str = "app") -> Flask:
    app = Flask(
        import_name,
        template_folder=str(config.TEMPLATES_DIR),
        static_folder=str(config.STATIC_DIR),
    )
    app.logger.propagate = False
    runtime.app = app

    @app.context_processor
    def inject_template_vars():
        return {"asset_version": config.asset_version()}

    @app.before_request
    def global_access_key_guard():
        """所有请求在真正进入视图函数前先经过这里"""
        # 2. 跳过豁免端点
        if request.endpoint in WHITELIST_ENDPOINTS:
            return
        key = (
            request.headers.get("X-Access-Key")
            or request.args.get("access_key")
            or (request.get_json(silent=True) or {}).get("access_key")
        )
        if not hmac.compare_digest(str(key or ""), config.ACCESS_KEY):
            app.logger.warning(
                "Unauthorized access: endpoint=%s ip=%s",
                request.endpoint,
                request.remote_addr,
            )
            return _unauthorized()

    register_routes(app)
    return app
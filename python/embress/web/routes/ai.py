"""
AI 供应商与目录绑定路由。
"""

from flask import jsonify, request  # type: ignore

from ...core.crypto_utils import decrypt, encrypt
from ...core.database import config_db
from ...services.ai_renamer import AI_BASE_URL, AI_MODEL, ai_renamer, normalize_binding_path
from ..helpers import _provider_public, _safe_media_path


def register_ai_routes(app) -> None:
    @app.route("/api/ai/status")
    def ai_status():
        default = config_db.get_default_ai_provider()
        return jsonify(
            {
                "success": True,
                "configured": ai_renamer.is_configured(),
                "env_ready": bool(AI_BASE_URL),
                "base_url": AI_BASE_URL,
                "model": AI_MODEL,
                "default_provider": _provider_public(default) if default else None,
                "provider_count": len(config_db.get_ai_providers()),
                "bindings": len(config_db.get_ai_bindings()),
            }
        )

    @app.route("/api/ai/providers", methods=["GET"])
    def get_ai_providers():
        return jsonify(
            {
                "success": True,
                "providers": [_provider_public(p) for p in config_db.get_ai_providers()],
            }
        )

    @app.route("/api/ai/providers", methods=["POST"])
    def save_ai_provider():
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        base_url = (data.get("base_url") or "").strip().rstrip("/")
        if not name or not base_url:
            return jsonify({"success": False, "message": "名称与 Base URL 必填"}), 200
        model = (data.get("model") or "").strip() or None
        enabled = bool(data.get("enabled", True))
        is_default = bool(data.get("is_default", False))
        api_key = data.get("api_key")
        provider_id = data.get("id")

        try:
            if provider_id:
                fields = {
                    "name": name,
                    "base_url": base_url,
                    "model": model,
                    "enabled": enabled,
                    "is_default": is_default,
                }
                if api_key is not None and str(api_key).strip() != "":
                    fields["api_key"] = encrypt(str(api_key).strip())
                config_db.update_ai_provider(int(provider_id), **fields)
                return jsonify({"success": True, "id": int(provider_id), "message": "已更新"})

            encrypted = encrypt(str(api_key).strip()) if api_key else None
            new_id = config_db.add_ai_provider(
                name, base_url, encrypted, model, enabled, is_default
            )
            return jsonify({"success": True, "id": new_id, "message": "已添加"})
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 200

    @app.route("/api/ai/providers", methods=["DELETE"])
    def delete_ai_provider():
        data = request.get_json(silent=True) or {}
        provider_id = data.get("id")
        if not provider_id:
            return jsonify({"success": False, "message": "缺少 id"}), 200
        removed = config_db.remove_ai_provider(int(provider_id))
        return jsonify(
            {
                "success": True,
                "removed": removed,
                "message": "已删除" if removed else "未找到该供应商",
            }
        )

    @app.route("/api/ai/providers/test", methods=["POST"])
    def test_ai_provider():
        data = request.get_json(silent=True) or {}
        provider_id = data.get("id")
        base_url = (data.get("base_url") or "").strip().rstrip("/")
        api_key = data.get("api_key")
        model = (data.get("model") or "").strip() or None

        if provider_id and not base_url:
            provider = config_db.get_ai_provider(int(provider_id))
            if not provider:
                return jsonify({"success": False, "message": "供应商不存在"}), 200
            base_url = provider["base_url"]
            model = model or provider.get("model")
            api_key = decrypt(provider.get("api_key") or "")
        elif provider_id and (api_key is None or str(api_key).strip() == ""):
            provider = config_db.get_ai_provider(int(provider_id))
            if provider:
                api_key = decrypt(provider.get("api_key") or "")

        if not base_url:
            return jsonify({"success": False, "message": "缺少 Base URL"}), 200
        try:
            ok, message = ai_renamer.test(base_url, api_key or "", model)
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 200
        return jsonify({"success": bool(ok), "message": message}), 200

    @app.route("/api/ai/bindings", methods=["GET"])
    def get_ai_bindings():
        return jsonify({"success": True, "bindings": config_db.get_ai_bindings()})

    @app.route("/api/ai/bindings", methods=["POST"])
    def add_ai_binding():
        data = request.get_json(silent=True) or {}
        try:
            path = normalize_binding_path(data.get("path"))
        except ValueError:
            return jsonify({"success": False, "message": "路径不合法"}), 200
        if not path:
            return jsonify({"success": False, "message": "缺少 path"}), 200
        try:
            target = _safe_media_path(path)
        except ValueError:
            return jsonify({"success": False, "message": "路径越界"}), 200
        if not target.is_dir():
            return jsonify({"success": False, "message": "目录不存在于媒体库中"}), 200

        model = (data.get("model") or "").strip() or None
        prompt = (data.get("prompt") or "").strip() or None
        provider_id = data.get("provider_id")
        provider_id = int(provider_id) if provider_id else None
        if provider_id and not config_db.get_ai_provider(provider_id):
            return jsonify({"success": False, "message": "供应商不存在"}), 200
        config_db.add_ai_binding(path, model, prompt, provider_id)
        return jsonify({"success": True, "message": "AI 绑定已保存"})

    @app.route("/api/ai/bindings", methods=["DELETE"])
    def delete_ai_binding():
        data = request.get_json(silent=True) or {}
        try:
            path = normalize_binding_path(data.get("path"))
        except ValueError:
            return jsonify({"success": False, "message": "路径不合法"}), 200
        if not path:
            return jsonify({"success": False, "message": "缺少 path"}), 200
        removed = config_db.remove_ai_binding(path)
        return jsonify(
            {
                "success": True,
                "removed": removed,
                "message": "已解除绑定" if removed else "未找到该绑定",
            }
        )
"""
AI 供应商与目录绑定路由。
"""

from flask import jsonify, request  # type: ignore

from ...core.crypto_utils import decrypt, encrypt
from ...core.database import config_db
from ...services.ai_custom_rename import (
    apply_custom_operations,
    plan_custom_rename,
)
from ...services.ai_organizer import reset_organize_attempts
from ...services.ai_renamer import AI_BASE_URL, AI_MODEL, ai_renamer, normalize_binding_path
from ...services.embress_renamer import OperationBusy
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

    @app.route("/api/ai/providers/models", methods=["POST"])
    def add_ai_provider_model():
        data = request.get_json(silent=True) or {}
        provider_id = data.get("provider_id")
        name = (data.get("name") or "").strip()
        if not provider_id or not name:
            return jsonify({"success": False, "message": "缺少 provider_id 或模型名称"}), 200
        try:
            model = config_db.add_ai_model(int(provider_id), name)
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 200
        if not model.get("created"):
            return jsonify({"success": False, "message": "该模型已存在"}), 200
        return jsonify(
            {
                "success": True,
                "model": {
                    "id": model["id"],
                    "provider_id": model["provider_id"],
                    "name": model["name"],
                },
                "message": "模型已添加",
            }
        )

    @app.route("/api/ai/providers/models", methods=["PUT"])
    def update_ai_provider_model():
        data = request.get_json(silent=True) or {}
        model_id = data.get("id")
        name = (data.get("name") or "").strip()
        if not model_id or not name:
            return jsonify({"success": False, "message": "缺少 id 或模型名称"}), 200
        try:
            model = config_db.update_ai_model(int(model_id), name)
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 200
        return jsonify(
            {
                "success": True,
                "model": {
                    "id": model["id"],
                    "provider_id": model["provider_id"],
                    "name": model["name"],
                },
                "message": "模型已更新",
            }
        )

    @app.route("/api/ai/providers/models/default", methods=["POST"])
    def set_default_ai_model():
        data = request.get_json(silent=True) or {}
        model_id = data.get("id")
        if not model_id:
            return jsonify({"success": False, "message": "缺少 id"}), 200
        model = config_db.set_default_ai_model(int(model_id))
        if not model:
            return jsonify({"success": False, "message": "模型不存在"}), 200
        reset_organize_attempts()
        return jsonify(
            {
                "success": True,
                "model": {
                    "id": model["id"],
                    "provider_id": model["provider_id"],
                    "name": model["name"],
                },
                "message": f"已将 {model['name']} 设为默认模型",
            }
        )

    @app.route("/api/ai/providers/models", methods=["DELETE"])
    def delete_ai_provider_model():
        data = request.get_json(silent=True) or {}
        model_id = data.get("id")
        if not model_id:
            return jsonify({"success": False, "message": "缺少 id"}), 200
        removed = config_db.remove_ai_model(int(model_id))
        return jsonify(
            {
                "success": True,
                "removed": removed,
                "message": "模型已删除" if removed else "未找到该模型",
            }
        )

    @app.route("/api/ai/providers/models/fetch", methods=["POST"])
    def fetch_ai_provider_models():
        data = request.get_json(silent=True) or {}
        provider_id = data.get("provider_id") or data.get("id")
        if not provider_id:
            return jsonify({"success": False, "message": "缺少 provider_id"}), 200
        provider = config_db.get_ai_provider(int(provider_id))
        if not provider:
            return jsonify({"success": False, "message": "供应商不存在"}), 200
        try:
            api_key = decrypt(provider.get("api_key") or "")
            ok, result = ai_renamer.fetch_models(provider["base_url"], api_key)
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 200
        if not ok:
            return jsonify({"success": False, "message": result}), 200
        models = result or []
        try:
            summary = config_db.add_ai_models(provider["id"], models)
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 500
        return jsonify(
            {
                "success": True,
                "models": models,
                "total": len(models),
                "added": summary["added"],
                "existing": summary["existing"],
                "message": f"获取 {len(models)} 个模型，新增 {summary['added']} 个",
            }
        )

    @app.route("/api/ai/providers/test", methods=["POST"])
    def test_ai_provider():
        data = request.get_json(silent=True) or {}
        provider_id = data.get("id")
        base_url = (data.get("base_url") or "").strip().rstrip("/")
        api_key = data.get("api_key")
        model = (data.get("model") or "").strip() or None
        model_id = data.get("model_id")

        if model_id and not model:
            model_row = config_db.get_ai_model(int(model_id))
            if not model_row:
                return jsonify({"success": False, "message": "模型不存在"}), 200
            model = model_row["name"]
            provider_id = provider_id or model_row["provider_id"]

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

    @app.route("/api/ai/custom/plan", methods=["POST"])
    def ai_custom_plan():
        """根据目录与自然语言命令生成文件修改方案（不直接执行）"""
        data = request.get_json(silent=True) or {}
        provider_id = data.get("provider_id")
        model_id = data.get("model_id")
        try:
            provider_id = int(provider_id) if provider_id not in (None, "", "null") else None
            model_id = int(model_id) if model_id not in (None, "", "null") else None
        except (TypeError, ValueError):
            return jsonify({"success": False, "message": "模型参数不合法"}), 200
        try:
            result = plan_custom_rename(
                data.get("path"),
                data.get("instructions"),
                provider_id=provider_id,
                model_id=model_id,
            )
        except Exception as exc:
            app.logger.exception("AI custom rename plan failed")
            return jsonify({"success": False, "message": str(exc)}), 500
        return jsonify(result), 200

    @app.route("/api/ai/custom/apply", methods=["POST"])
    def ai_custom_apply():
        """执行用户在预览界面确认后的文件修改方案"""
        data = request.get_json(silent=True) or {}
        try:
            result = apply_custom_operations(data.get("path"), data.get("items"))
        except OperationBusy as exc:
            return jsonify({"success": False, "message": str(exc)}), 409
        except Exception as exc:
            app.logger.exception("AI custom rename apply failed")
            return jsonify({"success": False, "message": str(exc)}), 500
        if result.get("success"):
            app.logger.info(
                "AI custom rename applied: %s",
                (result.get("result") or {}).get("processed"),
            )
        return jsonify(result), 200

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
        model_id = data.get("model_id")
        model_id = int(model_id) if model_id else None
        if model_id:
            model_row = config_db.get_ai_model(model_id)
            if not model_row:
                return jsonify({"success": False, "message": "模型不存在"}), 200
            if provider_id and provider_id != model_row["provider_id"]:
                return jsonify({"success": False, "message": "模型不属于该供应商"}), 200
            provider_id = model_row["provider_id"]
            model = model_row["name"]
        if provider_id and not config_db.get_ai_provider(provider_id):
            return jsonify({"success": False, "message": "供应商不存在"}), 200
        config_db.add_ai_binding(path, model, prompt, provider_id, model_id)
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
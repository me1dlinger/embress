"""
/**
 * AI 重命名：OpenAI 兼容接口 + 目录绑定 + 预设提示词
 * @author: Meidlinger
 */
"""

import json
import logging
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

from ..config import LOGS_PATH, MEDIA_PATH, LOG_LEVEL
from ..core.crypto_utils import decrypt
from ..core.database import config_db
from ..core.logging_utils import get_logger
from ..core.prompt_loader import load_prompt

AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_MODEL = os.getenv("AI_MODEL", "deepseek-v4.1-flash")
AI_TIMEOUT = float(os.getenv("AI_TIMEOUT", "120"))
AI_PROBE_TIMEOUT = float(os.getenv("AI_PROBE_TIMEOUT", "20"))
AI_MAX_FILES = int(os.getenv("AI_MAX_FILES", "80"))
# 低思考强度/加速模式：依次尝试关闭或降低模型思考深度，网关不认某档位时自动降级
AI_LOW_THINKING = os.getenv("AI_LOW_THINKING", "1").strip().lower() not in ("0", "false", "no", "off")
_LOW_THINKING_PROFILES = (
    {"reasoning_effort": "none", "thinking": {"type": "disabled"}, "enable_thinking": False},
    {"reasoning_effort": "none"},
    {"reasoning_effort": "low"},
)

# 默认系统提示词来自独立文件 prompts/rename_system.txt，可通过 AI_PROMPT 覆盖
DEFAULT_SYSTEM_PROMPT = load_prompt("rename_system.txt")


def normalize_binding_path(raw: str) -> str:
    """把绑定路径规范化为相对媒体根的 POSIX 路径，防止越权与不一致"""
    if raw is None:
        return ""
    text = str(raw).strip().replace("\\", "/").strip("/")
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ValueError("绑定路径不合法")
    return "/".join(parts)


class AIClient:
    def __init__(self, base_url: str = None, api_key: str = None, model: str = None, timeout: Optional[float] = None):
        self.base_url = (base_url or AI_BASE_URL).rstrip("/")
        self.api_key = api_key if api_key is not None else AI_API_KEY
        self.model = model or AI_MODEL
        self.timeout = timeout if timeout is not None else AI_TIMEOUT
        self.logger = get_logger(
            name="AIRenamer",
            log_dir=LOGS_PATH,
            base_name="ai_renamer",
            level=getattr(logging, LOG_LEVEL, logging.INFO),
            to_console=True,
        )

    _profile_cache: Dict[str, int] = {}

    def _payload_profiles(self) -> List[Dict]:
        if AI_LOW_THINKING:
            return list(_LOW_THINKING_PROFILES) + [{}]
        return [{}]

    def chat(self, messages: List[Dict], model: Optional[str] = None) -> str:
        model_name = model or self.model
        profiles = self._payload_profiles()
        cache_key = f"{self.base_url}|{model_name}"
        start = min(AIClient._profile_cache.get(cache_key, 0), len(profiles) - 1)
        last_exc = None
        for index in range(start, len(profiles)):
            payload = json.dumps(
                {
                    "model": model_name,
                    "messages": messages,
                    "temperature": 0.2,
                    "stream": False,
                    **profiles[index],
                }
            ).encode("utf-8")
            request = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=payload,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}),
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                AIClient._profile_cache[cache_key] = index
                return data["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as exc:
                last_exc = exc
                if exc.code in (400, 422) and index < len(profiles) - 1:
                    try:
                        detail = exc.read().decode("utf-8", "ignore")[:200]
                    except Exception:
                        detail = ""
                    self.logger.info(
                        "AI 请求参数档位 %s 不被接受，降级重试：HTTP %s %s",
                        index,
                        exc.code,
                        detail,
                    )
                    continue
                raise
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("AI 请求失败：没有可用的请求参数档位")


def extract_json(text: str) -> Optional[dict]:
    """从模型回复中稳健地提取 JSON 对象"""
    if not text:
        return None
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


def build_messages(
    show_name: str,
    media_type: str,
    season_name: str,
    filenames: List[str],
    history: List[Dict],
    custom_prompt: str = None,
) -> List[Dict]:
    # 基础系统提示词与输出格式始终保留；自定义/环境提示词只作为附加命名要求追加，
    # 避免被用户文本整体覆盖掉约束与 JSON 输出规范。
    system = DEFAULT_SYSTEM_PROMPT.strip()
    extras = []
    env_prompt = (os.getenv("AI_PROMPT") or "").strip()
    if env_prompt:
        extras.append(env_prompt)
    if custom_prompt and str(custom_prompt).strip():
        extras.append(str(custom_prompt).strip())
    if extras:
        system += (
            "\n\n附加要求（仅用于补充命名习惯，不得放宽或覆盖上述命名规则、安全约束与 JSON 输出格式）：\n"
            + "\n\n".join(extras)
        )
    payload = {
        "media_type": media_type,
        "show_name": show_name,
        "season": season_name,
        "files": filenames,
        "history_examples": history,
    }
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": "请为以下待处理文件生成新文件名：\n"
            + json.dumps(payload, ensure_ascii=False),
        },
    ]


_INVALID_FILENAME_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')


def sanitize_new_name(original: str, proposed: str) -> Optional[str]:
    """校验 AI 产出的文件名，非法则返回 None"""
    if not proposed:
        return None
    name = str(proposed).strip().strip('"').strip()
    if not name or name in (".", "..") or name.startswith("."):
        return None
    if any(sep in name for sep in ("/", "\\", "\n", "\r", "\0")):
        return None
    if _INVALID_FILENAME_CHARS.search(name):
        return None
    if name.endswith((" ", ".")):
        return None
    if len(name) > 200:
        return None
    if Path(name).name != name:
        return None
    original_suffix = Path(original).suffix
    if Path(name).suffix.lower() != original_suffix.lower():
        return None
    if name == original:
        return None
    return name


class AIRenamer:
    def __init__(self, media_path: str = None):
        self.media_root = Path(media_path or MEDIA_PATH)

    @staticmethod
    def _env_config() -> Optional[Dict]:
        if not AI_BASE_URL:
            return None
        if AI_API_KEY or "localhost" in AI_BASE_URL or "127.0.0.1" in AI_BASE_URL:
            return {
                "name": "环境变量",
                "base_url": AI_BASE_URL,
                "api_key": AI_API_KEY,
                "model": AI_MODEL,
            }
        return None

    @staticmethod
    def _pick_model(provider: Dict, binding: Optional[Dict]) -> str:
        """按 绑定模型ID > 绑定模型名 > 供应商默认模型 > 首个模型 > 环境变量默认 的顺序选模型"""
        binding = binding or {}
        provider_id = provider.get("id")
        model_id = binding.get("model_id")
        if model_id:
            try:
                model = config_db.get_ai_model(int(model_id))
            except (TypeError, ValueError):
                model = None
            if model and model.get("provider_id") == provider_id and model.get("name"):
                return model["name"]
        if binding.get("model"):
            return str(binding.get("model")).strip()
        if provider.get("model"):
            return str(provider.get("model")).strip()
        try:
            models = config_db.get_provider_models(provider_id)
        except Exception:
            models = []
        if models:
            return models[0]["name"]
        return AI_MODEL

    def _resolve(self, binding: Optional[Dict]) -> Optional[Dict]:
        """实际使用的供应商：绑定指定 > 默认供应商 > 环境变量"""
        provider = None
        if binding and binding.get("provider_id"):
            provider = config_db.get_ai_provider(binding["provider_id"])
        if not provider:
            provider = config_db.get_default_ai_provider()
        if provider:
            try:
                api_key = decrypt(provider.get("api_key") or "")
            except ValueError:
                api_key = ""
            return {
                "name": provider.get("name"),
                "provider_id": provider.get("id"),
                "base_url": provider.get("base_url"),
                "api_key": api_key,
                "model": self._pick_model(provider, binding),
            }
        return self._env_config()

    @staticmethod
    def is_configured() -> bool:
        try:
            if config_db.get_ai_providers():
                return True
        except Exception:
            pass
        return AIRenamer._env_config() is not None

    def config_for(self, provider_id=None, model_id=None) -> Optional[Dict]:
        """返回指定供应商/模型的配置；未指定时回退默认供应商"""
        binding = {}
        if provider_id:
            binding["provider_id"] = provider_id
        if model_id:
            binding["model_id"] = model_id
        return self._resolve(binding or None)

    def fetch_models(self, base_url: str, api_key: str = ""):
        """通过 OpenAI 兼容的 /models 接口获取可用模型，返回 (ok, 模型列表或错误信息)"""
        base_url = (base_url or "").strip().rstrip("/")
        if not base_url:
            return False, "缺少 Base URL"
        request = urllib.request.Request(
            f"{base_url}/models",
            method="GET",
            headers={
                **({"Authorization": f"Bearer {api_key}"} if api_key else {}),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=AI_PROBE_TIMEOUT) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8")[:200]
            except Exception:
                pass
            return False, f"HTTP {exc.code}：{detail or exc.reason}"
        except urllib.error.URLError as exc:
            return False, f"网络错误：{exc.reason}"
        except Exception as exc:
            return False, f"失败：{exc}"

        items = None
        if isinstance(payload, dict):
            items = payload.get("data")
            if not isinstance(items, list):
                items = payload.get("models")
        elif isinstance(payload, list):
            items = payload
        models = []
        seen = set()
        for item in items or []:
            name = None
            if isinstance(item, str):
                name = item
            elif isinstance(item, dict):
                name = item.get("id") or item.get("name") or item.get("model")
            if not name:
                continue
            name = str(name).strip()
            if name and name not in seen:
                seen.add(name)
                models.append(name)
        if not models:
            return False, "接口未返回模型列表"
        return True, sorted(models, key=lambda item: item.lower())

    def test(self, base_url: str, api_key: str = "", model: str = None):
        """连通性测试，返回 (ok, message)"""
        if not base_url:
            return False, "缺少 Base URL"
        probe_model = model or AI_MODEL
        try:
            client = AIClient(
                base_url=base_url, api_key=api_key or "", model=probe_model,
                timeout=AI_PROBE_TIMEOUT,
            )
            reply = client.chat(
                [
                    {"role": "system", "content": load_prompt("connectivity_probe.txt")},
                    {"role": "user", "content": "ping"},
                ],
                model=probe_model,
            )
            snippet = (reply or "").strip().replace("\n", " ")[:40]
            return True, f"连接成功 · 模型 {probe_model} 响应：{snippet or '(空)'}"
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8")[:200]
            except Exception:
                pass
            return False, f"HTTP {exc.code}：{detail or exc.reason}"
        except urllib.error.URLError as exc:
            return False, f"网络错误：{exc.reason}"
        except Exception as exc:
            return False, f"失败：{exc}"

    def _relative(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.media_root.resolve()).as_posix()
        except ValueError:
            return ""

    def get_binding(self, season_dir: Path) -> Optional[Dict]:
        """返回匹配该季度目录的 AI 绑定（最长前缀优先）"""
        rel = self._relative(season_dir)
        if not rel:
            return None
        best = None
        for binding in config_db.get_ai_bindings():
            if not binding.get("enabled"):
                continue
            bpath = binding.get("path") or ""
            if rel == bpath or rel.startswith(bpath + "/"):
                if best is None or len(bpath) > len(best.get("path") or ""):
                    best = binding
        return best

    def _history(self, media_type: str, show_name: str) -> List[Dict]:
        try:
            records = config_db.get_change_records_by_show(media_type, show_name, limit=40)
        except Exception:
            return []
        history = []
        for rec in records:
            if (
                rec.get("type") == "rename"
                and rec.get("status") == "success"
                and rec.get("original")
                and rec.get("new")
            ):
                history.append({"original": rec["original"], "new": rec["new"]})
        return history[:20]

    def propose(
        self,
        season_dir: Path,
        show_name: str,
        media_type: str,
        season_name: str,
        filenames: List[str],
    ) -> Dict[str, str]:
        """请求 AI 给出 {原文件名: 新文件名}；失败或无结果时返回空字典。"""
        if not filenames:
            return {}
        binding = self.get_binding(season_dir) or {}
        config = self._resolve(binding)
        if not config or not config.get("base_url"):
            return {}
        model = config["model"]
        filenames = filenames[:AI_MAX_FILES]
        try:
            client = AIClient(
                base_url=config["base_url"],
                api_key=config.get("api_key") or "",
                model=model,
            )
            messages = build_messages(
                show_name=show_name,
                media_type=media_type,
                season_name=season_name,
                filenames=filenames,
                history=self._history(media_type, show_name),
                custom_prompt=binding.get("prompt"),
            )
            raw = client.chat(messages, model=model)
            data = extract_json(raw) or {}
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError, ValueError) as exc:
            get_logger("AIRenamer", LOGS_PATH, "ai_renamer").error(
                "AI 重命名请求失败: %s", exc
            )
            return {}
        except Exception as exc:  # 兜底，绝不影响正则主流程
            get_logger("AIRenamer", LOGS_PATH, "ai_renamer").exception(
                "AI 重命名异常: %s", exc
            )
            return {}

        result: Dict[str, str] = {}
        for item in data.get("renames", []) if isinstance(data, dict) else []:
            original = item.get("original")
            new_name = sanitize_new_name(original or "", item.get("new"))
            if original in filenames and new_name:
                result[original] = new_name
        return result


ai_renamer = AIRenamer()
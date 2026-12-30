"""
Web 层通用辅助函数。
"""

import os
from pathlib import Path

from ..config import MEDIA_ROOT
from ..core.crypto_utils import mask


def _safe_media_path(raw: str) -> Path:
    """把用户输入的子路径限制在媒体根目录内，阻止目录穿越"""
    target = (MEDIA_ROOT / (raw or "")).resolve()
    if target != MEDIA_ROOT and MEDIA_ROOT not in target.parents:
        raise ValueError("路径越界")
    return target


def _safe_child(name: str) -> str:
    """校验纯文件名：不含目录分隔符，且不是 . 或 .."""
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise ValueError("非法文件名")
    if os.path.basename(name) != name:
        raise ValueError("非法文件名")
    return name


def _resolve_media_input(raw) -> Path:
    """解析前端传入的媒体库路径：支持相对媒体根的路径或媒体根内的绝对路径"""
    text = str(raw or "").strip().replace("\\", "/")
    if not text:
        return MEDIA_ROOT
    candidate = Path(text)
    if candidate.is_absolute():
        target = candidate.resolve()
        if target != MEDIA_ROOT and MEDIA_ROOT not in target.parents:
            raise ValueError("路径越界")
        return target
    return _safe_media_path(text)


def _media_relative(target: Path) -> str:
    """返回相对媒体根目录的 POSIX 路径，根目录返回空字符串"""
    try:
        rel = target.relative_to(MEDIA_ROOT)
    except ValueError:
        return str(target)
    text = rel.as_posix()
    return "" if text == "." else text


def _normalize_whitelist_items(items: list) -> tuple:
    """按媒体库内实际存在的对象自动识别白名单项类型并规范化存储路径"""
    normalized = []
    failed = []
    for item in items:
        if not isinstance(item, dict):
            failed.append({"path": None, "error": "条目格式不正确"})
            continue
        raw = item.get("path")
        if not raw or not str(raw).strip():
            failed.append({"path": raw, "error": "path 为空"})
            continue
        try:
            target = _resolve_media_input(raw)
        except ValueError:
            failed.append({"path": raw, "error": "路径越界"})
            continue
        if not target.exists():
            failed.append({"path": raw, "error": "路径不存在"})
            continue
        if target.is_dir():
            if target == MEDIA_ROOT:
                failed.append({"path": raw, "error": "不能将媒体库根目录加入白名单"})
                continue
            item_type = "directory"
            stored_path = _media_relative(target)
        else:
            item_type = "file"
            stored_path = str(target)
        normalized.append({**item, "path": stored_path, "type": item_type})
    return normalized, failed


def enrich_path_fields(entries: list[dict]) -> list[dict]:
    enriched = []
    for item in entries:
        path_str = item.get("path")
        if not path_str:
            enriched.append(item)
            continue
        p = Path(path_str)
        enriched.append({**item, "file_name": p.name, "file_directory": str(p.parent)})
    return enriched


def _provider_public(provider) -> dict:
    return {
        "id": provider["id"],
        "name": provider["name"],
        "base_url": provider["base_url"],
        "model": provider["model"],
        "models": [
            {
                "id": item["id"],
                "provider_id": item["provider_id"],
                "name": item["name"],
                "timestamp": item.get("timestamp"),
            }
            for item in provider.get("models", [])
        ],
        "enabled": provider["enabled"],
        "is_default": provider["is_default"],
        "has_key": bool(provider.get("api_key")),
        "key_hint": mask(provider.get("api_key") or ""),
        "timestamp": provider.get("timestamp"),
    }
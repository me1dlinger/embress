"""
AI 命令式重命名：按用户自然语言命令生成结构化修改方案（重命名 / 移动 / 新建目录 / 删除），
确认后执行，并写入变更记录以支持回滚。
"""

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..config import MEDIA_PATH
from ..core.database import config_db
from ..core.prompt_loader import load_prompt
from .ai_organizer import VIDEO_EXTS, build_library_structure
from .ai_renamer import AIClient, ai_renamer, extract_json
from .embress_renamer import (
    AUDIO_EXTS,
    PICTURE_EXTS,
    SEASON_PATTERNS,
    SUBTITLE_EXTS,
    _operation_guard,
)
from .media_semantics import list_top_level_dirs, name_skeleton, normalize_target_parts

CUSTOM_MAX_FILES = 300
CUSTOM_STRUCTURE_SHOWS = 120
# 媒体库元数据文件：不得被命令重命名/删除
PROTECTED_METADATA_FILES = {"tvshow.nfo", "season.nfo", "movie.nfo"}
SYSTEM_FILES = {"rename_record.json", "rollback.json"} | PROTECTED_METADATA_FILES
CUSTOM_SYSTEM_PROMPT = load_prompt("command_rename_system.txt")
_INVALID_NAME_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def _logger() -> logging.Logger:
    return logging.getLogger("AICustomRename")


def _media_root() -> Path:
    return Path(MEDIA_PATH).resolve()


def _nfo_has_matching_video(nfo_path: Path) -> bool:
    """同目录下存在与 NFO 同主名的视频（如 X.mp4 与 X.nfo）则视为匹配，该 NFO 不应被删除"""
    try:
        stem = nfo_path.stem.casefold()
        for entry in nfo_path.parent.iterdir():
            if not entry.is_file():
                continue
            if entry.suffix.lower() in VIDEO_EXTS and entry.stem.casefold() == stem:
                return True
    except OSError:
        return False
    return False


def _resolve_selected_directory(directory) -> Tuple[Path, str]:
    """解析所选目录；空字符串表示媒体库根目录"""
    text = str(directory or "").strip().replace("\\", "/").strip("/")
    root = _media_root()
    if not text:
        return root, ""
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise ValueError("路径不合法")
    target = (root / "/".join(parts)).resolve()
    if target != root and root not in target.parents:
        raise ValueError("路径越界")
    if not target.exists() or not target.is_dir():
        raise ValueError("所选目录不存在")
    return target, "/".join(parts)


# 命令中明确提到子目录时才递归处理所选目录下的子文件夹
_RECURSIVE_KEYWORDS = ("子目录", "子文件夹", "子目录下", "递归", "包含子级", "全部子文件夹")


def _list_media_files(selected_dir: Path, recursive: bool = False) -> List[Path]:
    """列出所选目录下可操作文件；默认只处理当前层级，避免误改子目录里的留档文件"""
    files = []
    candidates = selected_dir.rglob("*") if recursive else selected_dir.iterdir()
    for path in sorted(candidates):
        if not path.is_file():
            continue
        if recursive:
            rel_parts = path.relative_to(selected_dir).parts
            if any(part.startswith(".") for part in rel_parts):
                continue
        elif path.name.startswith("."):
            continue
        if path.name.lower() in SYSTEM_FILES:
            continue
        files.append(path)
    return files


def _classify_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext in SUBTITLE_EXTS:
        return "subtitle_rename"
    if ext in AUDIO_EXTS:
        return "audio_rename"
    if ext in PICTURE_EXTS:
        return "picture_rename"
    return "rename"


def _media_meta(file_abs: Path) -> Tuple[str, str, str]:
    root = _media_root()
    parent = file_abs.parent
    try:
        rel = parent.relative_to(root)
        parts = rel.parts
        media_type = parts[0] if parts else parent.name
        if len(parts) >= 2:
            show_name, season_name = parts[-2], parts[-1]
        else:
            show_name, season_name = parent.parent.name, parent.name
    except ValueError:
        media_type = parent.name
        show_name, season_name = parent.parent.name, parent.name
    return media_type, show_name, season_name


def _dir_meta(dir_abs: Path) -> Tuple[str, str, str]:
    root = _media_root()
    try:
        parts = dir_abs.relative_to(root).parts
    except ValueError:
        parts = ()
    if not parts:
        return "", "", ""
    media_type = parts[0]
    show_name = parts[1] if len(parts) >= 2 else ""
    season_name = parts[2] if len(parts) >= 3 else ""
    return media_type, show_name, season_name


def _clean_rel_parts(raw) -> Tuple[Optional[List[str]], str]:
    """把相对路径文本解析为安全路径片段列表，返回 (parts, 错误信息)"""
    text = str(raw or "").strip().replace("\\", "/")
    if not text:
        return None, "缺少路径"
    if text.startswith("/") or _DRIVE_RE.match(text):
        return None, "不能使用绝对路径"
    if text.endswith("/"):
        return None, "路径不能以 / 结尾"
    parts: List[str] = []
    for piece in text.split("/"):
        if piece in ("", "."):
            continue
        if piece == "..":
            return None, "路径不能包含 .."
        if _INVALID_NAME_CHARS.search(piece) or piece.endswith((" ", ".")):
            return None, f"路径包含非法片段：{piece}"
        if len(piece) > 200:
            return None, "路径片段过长"
        parts.append(piece)
    if not parts:
        return None, "路径不合法"
    return parts, ""


def _validate_filename(name) -> str:
    """校验纯文件名，返回错误信息（空串代表合法）"""
    text = str(name or "").strip()
    if not text:
        return "缺少文件名"
    if "/" in text or "\\" in text:
        return "只能填写文件名，不能包含路径"
    if text in (".", "..") or text.startswith("."):
        return "文件名不合法"
    if text.endswith((" ", ".")):
        return "文件名不能以空格或点结尾"
    if _INVALID_NAME_CHARS.search(text):
        return "文件名包含非法字符"
    if len(text) > 200:
        return "文件名过长"
    return ""


def _derive_show(dir_parts: List[str]) -> str:
    """从目录路径片段推导剧集名：取 Season 命名目录的上一级，否则取末级目录"""
    for idx in range(len(dir_parts) - 1, -1, -1):
        if any(pat.search(dir_parts[idx]) for pat in SEASON_PATTERNS):
            if idx > 0:
                return dir_parts[idx - 1]
    if len(dir_parts) >= 2:
        return dir_parts[-1]
    return ""


def _clean_show(raw) -> str:
    text = str(raw or "").strip().strip("[]【】").strip()
    if not text or "/" in text or "\\" in text:
        return ""
    if text in (".", "..") or len(text) > 60:
        return ""
    return text


def _match_source(raw, selected_dir: Path, relative_paths: Dict[str, str], rel_dir: str) -> Optional[str]:
    text = str(raw or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    text = text.lstrip("/")
    if rel_dir and text.startswith(rel_dir + "/"):
        text = text[len(rel_dir) + 1 :]
    if not text:
        return None
    if text in relative_paths:
        return text
    lower_map = {key.casefold(): key for key in relative_paths}
    if text.casefold() in lower_map:
        return lower_map[text.casefold()]
    name = text.rsplit("/", 1)[-1]
    candidates = [path for path in relative_paths if path.rsplit("/", 1)[-1] == name]
    if len(candidates) == 1:
        return candidates[0]
    lower_candidates = [
        path for path in relative_paths if path.rsplit("/", 1)[-1].casefold() == name.casefold()
    ]
    if len(lower_candidates) == 1:
        return lower_candidates[0]
    return None


def _compose_move_target(raw_item: Dict, original_name: str) -> str:
    """从 AI 返回字段拼出移动目标（相对媒体根目录的路径）"""
    target = (
        raw_item.get("target")
        or raw_item.get("target_path")
        or raw_item.get("new_path")
        or raw_item.get("to")
    )
    if not target:
        raw_dir = raw_item.get("target_dir") or raw_item.get("dir") or raw_item.get("to_dir")
        raw_name = raw_item.get("target_name") or raw_item.get("new_name") or original_name
        if raw_dir:
            target = str(raw_dir).rstrip("/\\") + "/" + str(raw_name).strip()
        else:
            target = raw_item.get("target_name") or raw_item.get("new_name") or ""
    return str(target or "").strip().replace("\\", "/")


def plan_custom_rename(
    directory,
    instructions,
    provider_id=None,
    model_id=None,
) -> Dict:
    instructions = str(instructions or "").strip()
    if not instructions:
        return {"success": False, "message": "请输入要执行的修改命令"}
    if len(instructions) > 4000:
        return {"success": False, "message": "命令内容过长，请精简到 4000 字以内"}
    try:
        selected_dir, rel_dir = _resolve_selected_directory(directory)
    except ValueError as exc:
        return {"success": False, "message": str(exc)}
    try:
        recursive = any(keyword in instructions for keyword in _RECURSIVE_KEYWORDS)
        files = _list_media_files(selected_dir, recursive=recursive)
    except OSError as exc:
        return {"success": False, "message": f"读取目录失败：{exc}"}
    if not files:
        return {"success": False, "message": "所选目录下没有可处理的文件"}
    if len(files) > CUSTOM_MAX_FILES:
        return {
            "success": False,
            "message": f"所选目录文件过多（{len(files)} 个），请选择更具体的目录（最多 {CUSTOM_MAX_FILES} 个文件）",
        }
    config = ai_renamer.config_for(provider_id, model_id)
    if not config or not config.get("base_url"):
        return {"success": False, "message": "未配置可用的 AI 供应商或模型"}

    root = _media_root()
    existing_types = list_top_level_dirs(root)
    file_entries = [
        {"path": path.relative_to(selected_dir).as_posix(), "name": path.name}
        for path in files
    ]
    relative_paths = {entry["path"]: entry["name"] for entry in file_entries}
    try:
        structure = build_library_structure(root, CUSTOM_STRUCTURE_SHOWS)
    except Exception:
        structure = {}
    payload = {
        "directory": rel_dir,
        "instructions": instructions,
        "files": file_entries,
        "library_structure": structure,
    }
    messages = [
        {"role": "system", "content": CUSTOM_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    try:
        client = AIClient(
            base_url=config["base_url"],
            api_key=config.get("api_key") or "",
            model=config["model"],
        )
        raw = client.chat(messages, model=config["model"])
        data = extract_json(raw) or {}
    except Exception as exc:
        _logger().exception("AI 自定义重命名请求失败: %s", exc)
        return {"success": False, "message": f"AI 请求失败：{exc}"}

    raw_items = []
    if isinstance(data, dict):
        raw_items = data.get("items")
        if not isinstance(raw_items, list):
            raw_items = data.get("changes")
            if not isinstance(raw_items, list):
                raw_items = []

    selected_rel_parts = rel_dir.split("/") if rel_dir else []
    items: List[Dict] = []
    dropped = 0
    cosmetic_skipped = 0
    ignored_nfo = 0
    used_sources = set()
    seen_targets = set()
    seen_dirs = set()

    for raw_item in raw_items:
        if not isinstance(raw_item, dict):
            dropped += 1
            continue
        action = str(raw_item.get("action") or raw_item.get("op") or "").strip().lower()
        if action in ("remove", "delete_file"):
            action = "delete"
        elif action in ("move", "relocate", "mv", "move_file"):
            action = "move"
        elif action in ("rename", "rename_file", "ren"):
            action = "rename"
        elif action in ("mkdir", "create_dir", "new_dir", "createdir", "mkdirs"):
            action = "mkdir"
        if action not in ("rename", "move", "mkdir", "delete"):
            dropped += 1
            continue
        reason = str(raw_item.get("reason") or raw_item.get("note") or "").strip()[:200]

        if action == "mkdir":
            raw_path = (
                raw_item.get("target")
                or raw_item.get("path")
                or raw_item.get("dir")
                or raw_item.get("target_dir")
            )
            parts, err = _clean_rel_parts(raw_path)
            if parts is None:
                dropped += 1
                continue
            parts = normalize_target_parts(parts, root, existing_types)
            dir_rel = "/".join(parts)
            if dir_rel.casefold() in seen_dirs:
                dropped += 1
                continue
            seen_dirs.add(dir_rel.casefold())
            dir_abs = (root / dir_rel).resolve()
            error = ""
            exists = False
            if dir_abs == root or root not in dir_abs.parents:
                error = "目录路径越界"
            elif dir_abs.exists() and not dir_abs.is_dir():
                error = "同名文件已存在，无法创建目录"
            elif dir_abs.is_dir():
                exists = True
            show = _derive_show(parts) or _clean_show(
                raw_item.get("show") or raw_item.get("series") or raw_item.get("show_name")
            )
            items.append(
                {
                    "action": "mkdir",
                    "source": "",
                    "name": "",
                    "target": dir_rel,
                    "show": show,
                    "reason": reason,
                    "valid": error == "",
                    "error": error,
                    "exists": exists,
                }
            )
            continue

        source = _match_source(
            raw_item.get("source")
            or raw_item.get("path")
            or raw_item.get("file")
            or raw_item.get("old")
            or raw_item.get("original"),
            selected_dir,
            relative_paths,
            rel_dir,
        )
        if not source or source in used_sources:
            dropped += 1
            continue
        name = relative_paths[source]
        source_abs = (selected_dir / source).resolve()
        source_dir_parts = source.split("/")[:-1]
        show_fallback = _clean_show(
            raw_item.get("show") or raw_item.get("series") or raw_item.get("show_name")
        )

        if action == "delete":
            if source_abs.suffix.lower() == ".nfo" and _nfo_has_matching_video(source_abs):
                # 与视频同名的 NFO 必须保留：AI 误判为无匹配时由后端兜底忽略
                ignored_nfo += 1
                used_sources.add(source)
                continue
            show = _derive_show(selected_rel_parts + source_dir_parts) or show_fallback
            items.append(
                {
                    "action": "delete",
                    "source": source,
                    "name": name,
                    "target": "",
                    "show": show,
                    "reason": reason,
                    "valid": True,
                    "error": "",
                }
            )
            used_sources.add(source)
            continue

        # rename / move
        if action == "rename":
            target = str(
                raw_item.get("target")
                or raw_item.get("new_name")
                or raw_item.get("new")
                or ""
            ).strip().replace("\\", "/")
        else:
            target = _compose_move_target(raw_item, name)

        norm_action = action
        target_abs: Optional[Path] = None
        error = ""
        if norm_action == "rename":
            error = _validate_filename(target)
            if not error and target == name:
                error = "新文件名与原文件名相同"
            if not error:
                target_abs = (source_abs.parent / target).resolve()
                if target_abs.parent != source_abs.parent:
                    error = "新文件名不合法"
            if not error and target_abs is not None and target_abs.exists():
                error = "目标文件已存在"
        else:
            parts, err = _clean_rel_parts(target)
            if parts is None:
                error = "移动目标不合法：" + (err or "路径为空")
            else:
                # 语义归一：已有 Anime 时“动漫/…”归一为 Anime/…，并复用已有剧名/季目录命名
                parts = normalize_target_parts(parts, root, existing_types)
                target = "/".join(parts)
                if len(parts) < 2:
                    error = "移动目标需包含目标目录与文件名"
            if not error:
                # 移动时若目标文件名只是空格/连字符/方括号等风格差异，保留原文件名，只移动目录
                if len(parts) >= 2 and name_skeleton(parts[-1]) == name_skeleton(name):
                    parts[-1] = name
                    target = "/".join(parts)
                error = _validate_filename(parts[-1])
            if not error:
                target_abs = (root / "/".join(parts)).resolve()
                if target_abs == root or root not in target_abs.parents:
                    error = "目标路径越界"
                    target_abs = None
                elif target_abs == source_abs:
                    error = "目标与源文件相同"
                elif target_abs.parent == source_abs.parent:
                    # 同目录内“移动”等同于重命名
                    norm_action = "rename"
                    target = parts[-1]
                    if target == name:
                        error = "新文件名与原文件名相同"
                if not error and target_abs is not None and target_abs.exists():
                    error = "目标文件已存在"

        if not error and norm_action == "rename" and name_skeleton(target) == name_skeleton(name):
            # 仅空格/连字符/括号风格差异，属于无意义的格式替换，直接跳过
            cosmetic_skipped += 1
            used_sources.add(source)
            continue

        if not error and target_abs is not None:
            target_key = str(target_abs).casefold()
            if target_key in seen_targets:
                error = "目标路径与其他条目重复"
            else:
                seen_targets.add(target_key)

        dir_parts: List[str] = []
        if norm_action == "move" and target_abs is not None:
            try:
                dir_parts = list(target_abs.relative_to(root).parts[:-1])
            except ValueError:
                dir_parts = []
        if not dir_parts:
            dir_parts = selected_rel_parts + source_dir_parts
        show = _derive_show(dir_parts) or show_fallback

        items.append(
            {
                "action": norm_action,
                "source": source,
                "name": name,
                "target": target,
                "show": show,
                "reason": reason,
                "valid": error == "",
                "error": error,
            }
        )
        used_sources.add(source)

    result = {
        "success": True,
        "directory": rel_dir,
        "provider": config.get("name"),
        "model": config.get("model"),
        "items": items,
        "dropped": dropped,
        "skipped": cosmetic_skipped,
        "ignored_nfo": ignored_nfo,
        "message": "",
    }
    if not items:
        if ignored_nfo:
            result["message"] = (
                f"已保留 {ignored_nfo} 个与视频同名的 NFO，未发现可删除的无匹配旧 NFO"
            )
        elif cosmetic_skipped:
            result["message"] = "现有文件名已符合规范，无需修改"
        else:
            result["message"] = "AI 没有生成可执行的修改，请尝试调整命令描述"
    return result


def apply_custom_operations(directory, items) -> Dict:
    try:
        selected_dir, rel_dir = _resolve_selected_directory(directory)
    except ValueError as exc:
        return {"success": False, "message": str(exc)}
    if not isinstance(items, list) or not items:
        return {"success": False, "message": "没有可执行的修改"}

    root = _media_root()
    existing_types = list_top_level_dirs(root)
    validated: List[Dict] = []
    mkdir_ops: List[Dict] = []
    errors: List[str] = []
    seen_targets = set()
    seen_sources = set()
    seen_dirs = set()

    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append(f"第 {index} 项格式不正确")
            continue
        action = str(item.get("action") or "").strip().lower()
        if action not in ("rename", "move", "mkdir", "delete"):
            errors.append(f"第 {index} 项操作类型不合法")
            continue

        if action == "mkdir":
            raw_path = item.get("target")
            if raw_path in (None, ""):
                raw_path = item.get("path")
            parts, err = _clean_rel_parts(raw_path)
            if parts is None:
                errors.append(f"第 {index} 项目录路径不合法" + (f"：{err}" if err else ""))
                continue
            parts = normalize_target_parts(parts, root, existing_types)
            dir_rel = "/".join(parts)
            dir_key = dir_rel.casefold()
            if dir_key in seen_dirs:
                continue
            seen_dirs.add(dir_key)
            dir_abs = (root / dir_rel).resolve()
            if dir_abs == root or root not in dir_abs.parents:
                errors.append(f"第 {index} 项目录路径越界")
                continue
            if dir_abs.exists() and not dir_abs.is_dir():
                errors.append(f"同名文件已存在，无法创建目录：{dir_rel}")
                continue
            mkdir_ops.append({"action": "mkdir", "dir_rel": dir_rel, "dir_abs": dir_abs})
            continue

        source_rel = str(item.get("source") or "").strip().replace("\\", "/").strip("/")
        parts = [p for p in source_rel.split("/") if p]
        if not parts or any(p == ".." for p in parts):
            errors.append(f"第 {index} 项源文件路径不合法")
            continue
        source_path = (selected_dir / "/".join(parts)).resolve()
        if source_path != selected_dir and selected_dir not in source_path.parents:
            errors.append(f"第 {index} 项源文件路径越界")
            continue
        if not source_path.is_file():
            errors.append(f"源文件不存在：{source_rel}")
            continue
        if source_path.name.lower() in PROTECTED_METADATA_FILES:
            errors.append(f"媒体库元数据文件不允许修改或删除：{source_rel}")
            continue
        source_key = str(source_path).casefold()
        if source_key in seen_sources:
            errors.append(f"第 {index} 项重复操作同一文件：{source_rel}")
            continue

        if action == "delete":
            if source_path.suffix.lower() == ".nfo" and _nfo_has_matching_video(source_path):
                errors.append(f"该 NFO 存在同名视频，不允许删除：{source_rel}")
                continue
            seen_sources.add(source_key)
            validated.append(
                {"action": "delete", "source_path": source_path, "source_rel": source_rel}
            )
            continue

        if action == "rename":
            target = str(item.get("target") or "").strip().replace("\\", "/")
            err = _validate_filename(target)
            if err:
                errors.append(f"第 {index} 项{err}")
                continue
            if target == source_path.name:
                errors.append(f"新文件名与原文件名相同：{source_rel}")
                continue
            target_path = (source_path.parent / target).resolve()
            if target_path.parent != source_path.parent or (
                target_path != selected_dir and selected_dir not in target_path.parents
            ):
                errors.append(f"第 {index} 项目标路径不合法")
                continue
            if target_path.exists():
                errors.append(f"目标文件已存在：{target}")
                continue
            key = str(target_path).casefold()
            if key in seen_targets:
                errors.append(f"目标路径重复：{target}")
                continue
            seen_sources.add(source_key)
            seen_targets.add(key)
            validated.append(
                {
                    "action": "rename",
                    "source_path": source_path,
                    "source_rel": source_rel,
                    "target_path": target_path,
                    "target": target,
                }
            )
            continue

        # move
        target = str(item.get("target") or "").strip().replace("\\", "/")
        if not target:
            tdir = item.get("target_dir")
            tname = item.get("target_name") or source_path.name
            if tdir:
                target = str(tdir).rstrip("/\\") + "/" + str(tname).strip()
        parts, err = _clean_rel_parts(target)
        if parts is None:
            errors.append(f"第 {index} 项移动目标不合法" + (f"：{err}" if err else ""))
            continue
        parts = normalize_target_parts(parts, root, existing_types)
        target = "/".join(parts)
        if len(parts) < 2:
            errors.append(f"第 {index} 项移动目标需包含目录与文件名")
            continue
        fname_err = _validate_filename(parts[-1])
        if fname_err:
            errors.append(f"第 {index} 项{fname_err}")
            continue
        target_path = (root / "/".join(parts)).resolve()
        if target_path == root or root not in target_path.parents:
            errors.append(f"第 {index} 项目标路径越界")
            continue
        if target_path == source_path:
            errors.append(f"第 {index} 项目标与源文件相同")
            continue
        if target_path.exists():
            errors.append(f"目标文件已存在：{target}")
            continue
        key = str(target_path).casefold()
        if key in seen_targets:
            errors.append(f"目标路径重复：{target}")
            continue

        seen_sources.add(source_key)
        seen_targets.add(key)
        if target_path.parent == source_path.parent:
            validated.append(
                {
                    "action": "rename",
                    "source_path": source_path,
                    "source_rel": source_rel,
                    "target_path": target_path,
                    "target": parts[-1],
                }
            )
        else:
            validated.append(
                {
                    "action": "move",
                    "source_path": source_path,
                    "source_rel": source_rel,
                    "target_path": target_path,
                    "target": target,
                }
            )

    if errors:
        return {"success": False, "message": "；".join(errors[:3])}

    applied_rows: List[Dict] = []  # 文件类变更（重命名 / 移动 / 删除）
    dir_rows: List[Dict] = []  # 实际新建的目录
    failed: List[Dict] = []
    now = datetime.now().isoformat()

    def _dir_row(dir_abs: Path, dir_rel: str) -> Dict:
        media_type, show_name, season_name = _dir_meta(dir_abs)
        return {
            "path": str(dir_abs.absolute()),
            "original": dir_rel,
            "new": None,
            "type": "dir_create",
            "status": "success",
            "error": None,
            "timestamp": now,
            "media_type": media_type,
            "show_name": show_name,
            "season_name": season_name,
            "rollback": False,
            "season_dir": str(dir_abs.parent.absolute()),
            "source": "ai-custom",
        }

    with _operation_guard():
        # 1) 先按层级从浅到深创建目录
        for op in sorted(mkdir_ops, key=lambda o: len(o["dir_rel"].split("/"))):
            dir_abs = op["dir_abs"]
            try:
                if dir_abs.is_dir():
                    continue
                if dir_abs.exists():
                    raise FileExistsError("同名文件已存在")
                dir_abs.mkdir(parents=True, exist_ok=True)
                dir_rows.append(_dir_row(dir_abs, op["dir_rel"]))
            except Exception as exc:
                _logger().exception("AI 自定义新建目录失败: %s", op["dir_rel"])
                failed.append({"source": op["dir_rel"], "error": str(exc)})

        # 2) 执行文件操作
        for op in validated:
            source_path = op["source_path"]
            try:
                if op["action"] == "rename":
                    target_path = op["target_path"]
                    if not source_path.exists():
                        raise FileNotFoundError("源文件不存在")
                    if target_path.exists():
                        raise FileExistsError("目标文件已存在")
                    source_path.rename(target_path)
                    media_type, show_name, season_name = _media_meta(target_path)
                    applied_rows.append(
                        {
                            "path": str(target_path.absolute()),
                            "original": source_path.name,
                            "new": target_path.name,
                            "type": _classify_type(target_path.name),
                            "status": "success",
                            "error": None,
                            "timestamp": now,
                            "media_type": media_type,
                            "show_name": show_name,
                            "season_name": season_name,
                            "rollback": False,
                            "season_dir": str(target_path.parent.absolute()),
                            "source": "ai-custom",
                        }
                    )
                elif op["action"] == "move":
                    target_path = op["target_path"]
                    if not source_path.exists():
                        raise FileNotFoundError("源文件不存在")
                    if target_path.exists():
                        raise FileExistsError("目标文件已存在")
                    missing_dirs: List[Path] = []
                    probe = target_path.parent
                    while probe != root and root in probe.parents and not probe.exists():
                        missing_dirs.append(probe)
                        probe = probe.parent
                    if missing_dirs:
                        missing_dirs.reverse()
                        target_path.parent.mkdir(parents=True, exist_ok=True)
                        for created in missing_dirs:
                            dir_rows.append(
                                _dir_row(created, created.relative_to(root).as_posix())
                            )
                    source_path.rename(target_path)
                    media_type, show_name, season_name = _media_meta(target_path)
                    applied_rows.append(
                        {
                            "path": str(target_path.absolute()),
                            "original": source_path.name,
                            "new": target_path.name,
                            "type": "move",
                            "status": "success",
                            "error": None,
                            "timestamp": now,
                            "media_type": media_type,
                            "show_name": show_name,
                            "season_name": season_name,
                            "rollback": False,
                            "season_dir": str(target_path.parent.absolute()),
                            "original_dir": str(source_path.parent.absolute()),
                            "source": "ai-custom",
                        }
                    )
                else:
                    if not source_path.exists():
                        raise FileNotFoundError("文件不存在")
                    source_path.unlink()
                    media_type, show_name, season_name = _media_meta(source_path)
                    applied_rows.append(
                        {
                            "path": str(source_path.absolute()),
                            "original": source_path.name,
                            "new": None,
                            "type": "file_delete",
                            "status": "success",
                            "error": None,
                            "timestamp": now,
                            "media_type": media_type,
                            "show_name": show_name,
                            "season_name": season_name,
                            "rollback": False,
                            "season_dir": str(source_path.parent.absolute()),
                            "source": "ai-custom",
                        }
                    )
            except Exception as exc:
                _logger().exception("AI 自定义修改执行失败: %s", op["source_rel"])
                failed.append({"source": op["source_rel"], "error": str(exc)})

        file_rows = list(applied_rows)
        if file_rows:
            config_db.add_change_records(file_rows)

    total_rows = applied_rows + dir_rows
    if not total_rows:
        first_error = failed[0]["error"] if failed else "未知错误"
        return {"success": False, "message": f"执行失败：{first_error}", "failed": failed}

    counts = {
        "rename": 0,
        "subtitle_rename": 0,
        "audio_rename": 0,
        "picture_rename": 0,
        "move": 0,
        "file_delete": 0,
    }
    for row in applied_rows:
        if row["type"] in counts:
            counts[row["type"]] += 1
    created_dirs = len(dir_rows)

    def _change_entry(row: Dict) -> Dict:
        entry = {
            "type": row["type"],
            "original": row["original"],
            "new": row["new"],
            "status": "success",
            "media_type": row["media_type"],
            "show_name": row["show_name"],
            "season_name": row["season_name"],
            "path": row["path"],
        }
        if row.get("original_dir"):
            entry["original_dir"] = row["original_dir"]
            try:
                entry["original_relative_path"] = (
                    Path(row["original_dir"]).resolve().relative_to(root).as_posix()
                    + "/"
                    + str(row["original"])
                )
            except ValueError:
                entry["original_relative_path"] = str(row["original"])
        if row["type"] == "move":
            try:
                entry["target_relative_path"] = (
                    Path(row["path"]).resolve().relative_to(root).as_posix()
                )
            except ValueError:
                entry["target_relative_path"] = Path(row["path"]).name
        elif row["type"] == "dir_create":
            entry["target_relative_path"] = row["original"]
        return entry

    changes = [_change_entry(row) for row in total_rows]
    result = {
        "status": "completed",
        "processed": len(total_rows),
        "renamed": counts["rename"],
        "renamed_subtitle": counts["subtitle_rename"],
        "renamed_audio": counts["audio_rename"],
        "renamed_picture": counts["picture_rename"],
        "moved": counts["move"],
        "created_dirs": created_dirs,
        "deleted_nfo": 0,
        "unrenamed_count": 0,
        "unrenamed_files": [],
        "changes": changes,
        "timestamp": now,
        "target": rel_dir or "ROOT",
        "scan_type": "scan",
        "source": "ai-custom",
    }
    config_db.add_scan_history(result)
    message = f"已执行 {len(total_rows)} 项修改"
    if failed:
        message += f"，{len(failed)} 项失败"
    return {"success": True, "result": result, "failed": failed, "message": message}
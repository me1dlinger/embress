"""
媒体库目录语义归一：避免 AI 在已有同类顶层目录（如 Anime）时又新建语义相同的别名目录（如 动漫 / 动画）。
"""

import re
from pathlib import Path
from typing import Dict, List, Optional

from .embress_renamer import SEASON_PATTERNS

# 常见媒体类型同义词：同一组内的中英文/别名视为同一语义类别
_MEDIA_TYPE_SYNONYMS: Dict[str, set] = {
    "anime": {
        "anime",
        "animes",
        "animation",
        "animations",
        "动漫",
        "动画",
        "动画片",
        "番剧",
        "新番",
        "番",
        "acg",
        "二次元",
        "卡通",
        "cartoon",
        "cartoons",
    },
    "tv": {
        "tv",
        "tvseries",
        "tvshow",
        "tvshows",
        "series",
        "show",
        "shows",
        "drama",
        "dramas",
        "电视剧",
        "剧集",
        "连续剧",
        "剧",
        "美剧",
        "日剧",
        "韩剧",
        "英剧",
        "港剧",
        "台剧",
        "国产剧",
        "国剧",
        "海外剧",
    },
    "movie": {
        "movie",
        "movies",
        "film",
        "films",
        "电影",
        "影片",
        "院线电影",
        "电影版",
    },
    "variety": {"variety", "varieties", "综艺", "综艺节目", "真人秀"},
    "documentary": {"documentary", "documentaries", "docu", "纪录片", "纪录", "纪实"},
    "short": {"short", "shorts", "短片", "微电影"},
    "music": {"music", "mv", "mvs", "音乐", "音乐视频"},
    "other": {"other", "others", "uncategorized", "未分类", "其他", "其它", "杂项"},
}

_ALIAS_TO_CANON: Dict[str, str] = {
    alias: canonical
    for canonical, aliases in _MEDIA_TYPE_SYNONYMS.items()
    for alias in aliases
}
_PUNCT_RE = re.compile(r"[\s_\-·・.()（）\[\]【】]+")
_SEASON_NUMBER_PATTERNS = [
    re.compile(r"season[ _\-]?(\d{1,2})", re.I),
    re.compile(r"(?:^|[ _\-])s(\d{1,2})$", re.I),
    re.compile(r"第(\d{1,2})季"),
]


def media_type_key(name) -> str:
    return _PUNCT_RE.sub("", str(name or "").strip().casefold())


def canonical_media_type(name) -> Optional[str]:
    """返回媒体类型对应的语义类别（如 Anime/动漫/动画 → anime），无法识别返回 None"""
    key = media_type_key(name)
    if not key:
        return None
    return _ALIAS_TO_CANON.get(key)


def list_top_level_dirs(media_root: Path) -> List[str]:
    """列出媒体库根目录下已存在的顶层目录名（忽略隐藏目录）"""
    root = Path(media_root)
    try:
        return sorted(
            p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")
        )
    except OSError:
        return []


def match_existing_name(candidate, existing_names) -> Optional[str]:
    """候选名称与已有名称做精确 / 忽略大小写匹配，返回已有名称"""
    names = [n for n in (existing_names or []) if n]
    text = str(candidate or "").strip()
    if not text:
        return None
    if text in names:
        return text
    low = text.casefold()
    for name in names:
        if name.strip().casefold() == low:
            return name
    return None


def match_existing_media_type(candidate, existing_names) -> Optional[str]:
    """把候选媒体类型映射到已有顶层目录名：先名称/大小写匹配，再按同义类别归一"""
    exact = match_existing_name(candidate, existing_names)
    if exact:
        return exact
    canon = canonical_media_type(candidate)
    if not canon:
        return None
    for name in existing_names or []:
        if canonical_media_type(name) == canon:
            return name
    return None


def resolve_media_type(candidate, existing_names) -> str:
    """媒体类型归一：已存在同义顶层目录时复用其名称，否则保留原候选名"""
    matched = match_existing_media_type(candidate, existing_names)
    return matched if matched else str(candidate or "").strip()


def season_number_from_name(name) -> Optional[int]:
    text = str(name or "").strip()
    for pattern in _SEASON_NUMBER_PATTERNS:
        match = pattern.search(text)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                return None
    return None


def find_existing_season_dir(show_dir: Path, season_number: int) -> Optional[str]:
    """在已有剧集目录里找同一季的季目录（Season 01 / 第1季 / S01 等），返回其原始目录名"""
    if season_number is None:
        return None
    try:
        entries = [
            p
            for p in Path(show_dir).iterdir()
            if p.is_dir() and not p.name.startswith(".")
        ]
    except OSError:
        return None
    for entry in entries:
        if not any(pat.search(entry.name) for pat in SEASON_PATTERNS):
            continue
        if season_number_from_name(entry.name) == int(season_number):
            return entry.name
    return None


def normalize_target_parts(
    parts: List[str],
    media_root: Path,
    existing_types: Optional[List[str]] = None,
) -> List[str]:
    """对相对媒体根的路径做通用语义归一：顶层媒体类型 / 已有剧名 / 已有季目录命名。

    例：已有 ``Anime`` 顶层目录时，``动漫/新番/Season 01`` 会被归一为 ``Anime/新番/Season 01``；
    已有剧名目录仅大小写不同时沿用已有名称；已有同季目录名叫 ``第2季`` 时复用该目录名。
    """
    if not parts:
        return parts
    result = list(parts)
    root = Path(media_root)
    types = (
        existing_types
        if existing_types is not None
        else list_top_level_dirs(root)
    )
    matched_type = match_existing_media_type(result[0], types)
    if matched_type:
        result[0] = matched_type
    media_dir = root / result[0]
    if len(result) >= 2 and media_dir.is_dir():
        try:
            show_dirs = [
                p.name
                for p in media_dir.iterdir()
                if p.is_dir() and not p.name.startswith(".")
            ]
        except OSError:
            show_dirs = []
        matched_show = match_existing_name(result[1], show_dirs)
        if matched_show:
            result[1] = matched_show
        show_dir = media_dir / result[1]
        if len(result) >= 3 and show_dir.is_dir():
            segment = result[2]
            if any(pat.search(segment) for pat in SEASON_PATTERNS):
                number = season_number_from_name(segment)
                existing = find_existing_season_dir(show_dir, number)
                if existing:
                    result[2] = existing
    return result


_STYLE_NOISE_RE = re.compile(r"[\s\-_.·・\[\]【】()（）]+")


def name_skeleton(name) -> str:
    """文件名骨架：忽略空白、连字符、下划线、括号等风格差异，用于判断是否只是换了个写法。

    例：``[Group][Show][S01E07][1080p].mkv`` 与 ``[Group] Show - [S01E07] [1080p].mkv``
    去掉风格符号后相同，视为无意义的格式替换。
    """
    text = str(name or "").strip()
    if not text:
        return ""
    path = Path(text)
    suffix = path.suffix.lower() if path.suffix else ""
    stem = path.stem if path.suffix else path.name
    core = _STYLE_NOISE_RE.sub("", stem).casefold()
    return core + suffix
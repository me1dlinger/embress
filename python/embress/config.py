"""
环境变量与路径常量。
所有相对默认值仍按当前工作目录解析，保持原有行为。
"""

import hashlib
import os
from pathlib import Path

# 包目录 python/ 下的静态资源与提示词目录
BASE_DIR = Path(__file__).resolve().parent.parent
PROMPTS_DIR = BASE_DIR / "prompts"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

LOGS_PATH = Path(os.getenv("LOG_PATH", "./data/logs"))
MEDIA_PATH = os.getenv("MEDIA_PATH", "./data/media")
ACCESS_KEY = os.getenv("ACCESS_KEY", "12345")
SCAN_INTERVAL = int(os.getenv("SCAN_INTERVAL", 600))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

MAX_RETRIES = 3
RETRY_DELAY = 0.5

MEDIA_ROOT = Path(MEDIA_PATH).resolve()

CONFIG_DB_PATH = os.getenv("CONFIG_DB_PATH", "data/conf/config.db")
DEFAULT_REGEX_PATH = os.getenv("DEFAULT_REGEX_PATH", "/app/conf/regex_pattern.json")
KEY_PATH = Path(
    os.getenv("EMBRESS_KEY_PATH", str(Path(CONFIG_DB_PATH).parent / "secret.key"))
)

_ASSET_VERSION = None


def asset_version() -> str:
    """按静态资源清单计算版本串，镜像升级后浏览器会自动拉取新资源而非旧缓存"""
    global _ASSET_VERSION
    if _ASSET_VERSION:
        return _ASSET_VERSION
    digest = hashlib.sha1()
    try:
        for path in sorted(STATIC_DIR.rglob("*")):
            if not path.is_file():
                continue
            stat = path.stat()
            digest.update(path.relative_to(STATIC_DIR).as_posix().encode("utf-8"))
            digest.update(f":{stat.st_size}:{int(stat.st_mtime)};".encode("ascii"))
    except OSError:
        pass
    _ASSET_VERSION = digest.hexdigest()[:10]
    return _ASSET_VERSION
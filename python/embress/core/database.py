"""
/**
 * @author: Meidlinger
 * @date: 2025-07-01
 */
"""

import os
import json
import logging
import sqlite3
import threading
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import functools
import time

from ..config import CONFIG_DB_PATH, DEFAULT_REGEX_PATH

# 数据库结构版本号；升级镜像后启动时自动执行幂等迁移并备份旧库
SCHEMA_VERSION = 2


def retry_db_operation(max_retries=3, delay=0.1):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            for attempt in range(max_retries):
                try:
                    return func(self, *args, **kwargs)
                except sqlite3.OperationalError as e:
                    if "database is locked" in str(e) and attempt < max_retries - 1:
                        time.sleep(delay * (2**attempt))  # 指数退避
                        continue
                    raise
            return None

        return wrapper

    return decorator


def load_regex_from_file():
    try:
        if os.path.exists(DEFAULT_REGEX_PATH):
            with open(DEFAULT_REGEX_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        print(f"加载正则表达式文件失败: {e}")
    return {
        "episode_only": [
            r"\[(\d{1,3}(?:\.\d)?)\]",
            r"第(\d{1,3}(?:\.\d)?)集",
            r"Episode\s(\d{1,3}(?:\.\d)?)",
            r"-\s(\d{1,3}(?:\.\d)?)\s-",
            r"(?<![a-zA-Z0-9])E(\d{1,3}(?:\.\d)?)(?!\d)",
            r"-\s(\d{1,3}(?:\.\d)?)(?=\s|\.|\[|$)",
            r"\s+(\d{1,3}(?:\.\d)?)(?=\s\[)",
            r"\s(\d{1,3}(?:\.\d)?)(?=\s\()",
            r"(?<=\.)(\d{2,3})(?=\.[A-Za-z][a-zA-Z])",
        ],
        "season_episode": [
            r"\[S(\d{1,2})E(\d{1,3}(?:\.\d)?)\]",
            r"[Ss](\d{1,2})[Ee](\d{1,3}(?:\.\d)?)",
            r"第(\d{1,2})季.?第(\d{1,3}(?:\.\d)?)集",
            r"Season\s(\d{1,2}).?Episode\s(\d{1,3}(?:\.\d)?)",
            r"\[(\d{1,2})\]\[(\d{1,3}(?:\.\d)?)\]",
            r"-\s(\d{1,2})\s-\s*(\d{1,3}(?:\.\d)?)",
            r"\.(\d{1,2})\.(\d{1,3}(?:\.\d)?)\.",
        ],
    }


DEFAULT_REGEX = load_regex_from_file()


# ========= 数据库单例 ========= #
class ConfigDB:
    """线程隔离 + 进程单例 + 全局一次初始化"""

    _instance = None
    _local = threading.local()
    _init_lock = threading.Lock()
    _initialized = False

    def __new__(cls):
        if not cls._instance:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _get_connection(self):
        """为当前线程获取 / 创建独立连接"""
        if not hasattr(self._local, "conn"):
            Path(CONFIG_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
            self._local.conn = sqlite3.connect(
                CONFIG_DB_PATH, check_same_thread=False, timeout=30.0  # 添加30秒超时
            )
            self._local.cursor = self._local.conn.cursor()

            # 并发优化
            self._local.cursor.execute("PRAGMA journal_mode=WAL;")
            self._local.cursor.execute("PRAGMA foreign_keys=ON;")
            self._local.cursor.execute("PRAGMA busy_timeout=30000;")  # 30秒忙等待
            self._local.cursor.execute("PRAGMA synchronous=NORMAL;")  # WAL 下兼顾性能与安全
            self._ensure_initialized()
        return self._local.conn, self._local.cursor

    def _ensure_initialized(self):
        if ConfigDB._initialized:
            return

        with ConfigDB._init_lock:
            if not ConfigDB._initialized:
                self._backup_before_migration()
                self._init_tables()
                ConfigDB._initialized = True

    def _backup_before_migration(self):
        """结构版本低于当前版本时，先备份旧数据库，便于升级失败回退"""
        self._schema_version_before = 0
        try:
            conn = self._local.conn
            version = conn.execute("PRAGMA user_version;").fetchone()[0]
            self._schema_version_before = version
            table_count = conn.execute(
                "SELECT count(*) FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%';"
            ).fetchone()[0]
            if table_count == 0 or version >= SCHEMA_VERSION:
                return
            db_path = Path(CONFIG_DB_PATH)
            backup_path = db_path.with_name(f"{db_path.name}.bak-v{version}")
            target = sqlite3.connect(str(backup_path))
            try:
                conn.backup(target)
            finally:
                target.close()
            logging.getLogger("ConfigDB").info(
                "数据库结构将从 v%s 升级到 v%s，已备份到 %s",
                version,
                SCHEMA_VERSION,
                backup_path,
            )
        except Exception as exc:
            logging.getLogger("ConfigDB").warning("数据库升级前备份失败: %s", exc)

    def _init_tables(self):
        conn, cursor = self._local.conn, self._local.cursor

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS regex_config (
                id INTEGER PRIMARY KEY,
                pattern_type TEXT NOT NULL,
                pattern TEXT NOT NULL,
                UNIQUE(pattern_type, pattern)
            );
        """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS whitelist (
                path TEXT PRIMARY KEY,
                item_type TEXT NOT NULL DEFAULT 'file',
                added_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                status TEXT NOT NULL,
                message TEXT,
                processed INTEGER DEFAULT 0,
                renamed INTEGER DEFAULT 0,
                target TEXT,
                data TEXT
            );
        """
        )
        cursor.execute("SELECT COUNT(*) FROM regex_config;")
        if cursor.fetchone()[0] == 0:
            for p_type, patterns in DEFAULT_REGEX.items():
                for pat in patterns:
                    cursor.execute(
                        "INSERT OR IGNORE INTO regex_config (pattern_type, pattern) VALUES (?, ?)",
                        (p_type, pat),
                    )

        conn.commit()

        self._add_column_if_missing(
            "scan_history", "renamed_subtitle INTEGER DEFAULT 0"
        )
        self._add_column_if_missing("scan_history", "deleted_nfo INTEGER DEFAULT 0")
        self._add_column_if_missing("scan_history", "scan_type TEXT")
        self._add_column_if_missing("scan_history", "renamed_audio INTEGER DEFAULT 0")
        self._add_column_if_missing("scan_history", "renamed_picture INTEGER DEFAULT 0")
        self._init_change_record_table()

        # change_record 增加 source 列（regex / ai），用于区分重命名来源
        self._add_column_if_missing("change_record", "source TEXT DEFAULT 'regex'")

        # change_record 增加 run_id 列，标记该变更属于哪一轮 AI 整理，用于按整理任务筛选/还原
        self._add_column_if_missing("change_record", "run_id TEXT")

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_binding (
                path TEXT PRIMARY KEY,
                model TEXT,
                prompt TEXT,
                enabled INTEGER NOT NULL DEFAULT 1,
                added_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_provider (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                base_url TEXT NOT NULL,
                api_key TEXT,
                model TEXT,
                enabled INTEGER NOT NULL DEFAULT 1,
                is_default INTEGER NOT NULL DEFAULT 0,
                added_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        self._add_column_if_missing("ai_binding", "provider_id INTEGER")
        self._add_column_if_missing("ai_binding", "model_id INTEGER")

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_model (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                added_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(provider_id, name)
            );
            """
        )
        # change_record 增加 original_dir 列，记录整理前文件所在目录，用于还原
        self._add_column_if_missing("change_record", "original_dir TEXT")

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS app_setting (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        if getattr(self, "_schema_version_before", 0) < SCHEMA_VERSION:
            self._migrate_ai_schema(conn, cursor)
        cursor.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")
        conn.commit()

    def _migrate_ai_schema(self, conn, cursor):
        """幂等迁移：旧版 ai_provider.model -> ai_model 列表、回填 model_id 与整理模型设置"""
        # 1) 旧版供应商的单模型字段迁移为模型列表中的一项
        cursor.execute(
            "SELECT id, model FROM ai_provider "
            "WHERE model IS NOT NULL AND TRIM(model) <> '';"
        )
        legacy_models = cursor.fetchall()
        for provider_id, model_name in legacy_models:
            name = str(model_name).strip()
            if name:
                cursor.execute(
                    "INSERT OR IGNORE INTO ai_model (provider_id, name) VALUES (?, ?);",
                    (provider_id, name),
                )

        # 2) 回填绑定记录上的 model_id
        cursor.execute(
            "SELECT path, provider_id, model FROM ai_binding "
            "WHERE provider_id IS NOT NULL AND model IS NOT NULL AND TRIM(model) <> '' "
            "AND (model_id IS NULL OR model_id = 0);"
        )
        for path, provider_id, model_name in cursor.fetchall():
            name = str(model_name).strip()
            if not name:
                continue
            cursor.execute(
                "INSERT OR IGNORE INTO ai_model (provider_id, name) VALUES (?, ?);",
                (provider_id, name),
            )
            cursor.execute(
                "SELECT id FROM ai_model WHERE provider_id = ? AND name = ?;",
                (provider_id, name),
            )
            row = cursor.fetchone()
            if row:
                cursor.execute(
                    "UPDATE ai_binding SET model_id = ? WHERE path = ?;",
                    (row[0], path),
                )

        # 3) 智能整理已指定供应商但还没有模型选择时，绑定到旧版供应商默认模型
        cursor.execute(
            "SELECT value FROM app_setting WHERE key = 'auto_organize_provider_id';"
        )
        row = cursor.fetchone()
        if row and row[0] not in (None, "", "null"):
            try:
                provider_id = int(row[0])
            except (TypeError, ValueError):
                provider_id = None
            if provider_id:
                cursor.execute(
                    "SELECT value FROM app_setting WHERE key = 'auto_organize_model_id';"
                )
                model_row = cursor.fetchone()
                has_model = False
                if model_row and model_row[0] not in (None, "", "null"):
                    try:
                        int(model_row[0])
                        has_model = True
                    except (TypeError, ValueError):
                        has_model = False
                if not has_model:
                    cursor.execute(
                        "SELECT id FROM ai_model WHERE provider_id = ? "
                        "ORDER BY CASE WHEN name = (SELECT model FROM ai_provider WHERE id = ?) "
                        "THEN 0 ELSE 1 END, id ASC LIMIT 1;",
                        (provider_id, provider_id),
                    )
                    chosen = cursor.fetchone()
                    if chosen:
                        cursor.execute(
                            "INSERT INTO app_setting (key, value, updated_time) "
                            "VALUES ('auto_organize_model_id', ?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                            "updated_time = excluded.updated_time;",
                            (str(chosen[0]), datetime.now().isoformat()),
                        )

    def _init_change_record_table(self):
        conn, cursor = self._get_connection()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='change_record';"
        )
        change_record_exists = cursor.fetchone() is not None
        if not change_record_exists:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS change_record (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL,
                    original TEXT NOT NULL,
                    new TEXT,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error TEXT,
                    timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    media_type TEXT,
                    show_name TEXT,
                    season_name TEXT,
                    rollback INTEGER DEFAULT 0,
                    season_dir TEXT NOT NULL
                );
                """
            )

            # 创建索引
            cursor.execute(
                "CREATE INDEX idx_change_record_season_dir ON change_record(season_dir);"
            )
            cursor.execute(
                "CREATE INDEX idx_change_record_timestamp ON change_record(timestamp DESC);"
            )
            cursor.execute(
                "CREATE INDEX idx_change_record_path ON change_record(path);"
            )
            return False
        else:
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_change_record_season_dir ON change_record(season_dir);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_change_record_timestamp ON change_record(timestamp DESC);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_change_record_path ON change_record(path);"
            )
            return True

    def _add_column_if_missing(self, table: str, column_def: str):
        conn, cursor = self._get_connection()
        col_name = column_def.split()[0]  # 提取列名

        cursor.execute(f"PRAGMA table_info({table});")
        if col_name in (row[1].strip() for row in cursor.fetchall()):
            return

        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column_def};")
            conn.commit()
        except sqlite3.OperationalError as exc:
            if "duplicate column name" not in str(exc).lower():
                raise

    def get_regex_patterns(self):
        conn, cursor = self._get_connection()
        cursor.execute("SELECT pattern_type, pattern FROM regex_config;")
        patterns = {}
        for p_type, pat in cursor.fetchall():
            patterns.setdefault(p_type, []).append(pat)
        return patterns

    def update_regex_patterns(self, new_patterns: dict):
        conn, cursor = self._get_connection()
        cursor.execute("DELETE FROM regex_config;")
        for p_type, pats in new_patterns.items():
            for pat in pats:
                cursor.execute(
                    "INSERT INTO regex_config (pattern_type, pattern) VALUES (?, ?)",
                    (p_type, pat),
                )
        conn.commit()

    def get_whitelist(self):
        conn, cursor = self._get_connection()
        cursor.execute(
            "SELECT path, item_type, added_time FROM whitelist "
            "ORDER BY added_time DESC;"
        )
        return [
            {"path": row[0], "type": row[1], "timestamp": row[2]}
            for row in cursor.fetchall()
        ]

    def add_whitelist_items(self, items: list):
        """批量添加白名单"""
        conn, cursor = self._get_connection()
        inserted = skipped = 0
        failed = []

        for item in items:
            path = item.get("path")
            item_type = item.get("type", "file")
            ts = item.get("timestamp") or datetime.now().isoformat()

            if not path:
                failed.append({"path": None, "error": "path 为空"})
                continue

            try:
                cursor.execute(
                    "INSERT OR IGNORE INTO whitelist (path, item_type, added_time) "
                    "VALUES (?, ?, ?);",
                    (path, item_type, ts),
                )
                if cursor.rowcount:
                    inserted += 1
                else:
                    skipped += 1
            except Exception as exc:
                failed.append({"path": path, "error": str(exc)})

        conn.commit()
        return {"inserted": inserted, "skipped": skipped, "failed": failed}

    def add_to_whitelist(self, file_path: str):
        return self.add_whitelist_items([{"path": file_path}])["inserted"] == 1

    def remove_from_whitelist(self, file_path: str):
        conn, cursor = self._get_connection()
        cursor.execute("DELETE FROM whitelist WHERE path = ?;", (file_path,))
        conn.commit()
        return cursor.rowcount > 0

    @retry_db_operation()
    def add_scan_history(self, result: dict):
        conn, cursor = self._get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cursor.execute(
                """
                INSERT INTO scan_history
                (timestamp, status, scan_type, message, processed, renamed,
                renamed_subtitle, renamed_audio, renamed_picture, deleted_nfo, target, data)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
                (
                    result.get("timestamp"),
                    result.get("status"),
                    result.get("scan_type", "scan"),
                    result.get("message"),
                    result.get("processed", 0),
                    result.get("renamed", 0),
                    result.get("renamed_subtitle", 0),
                    result.get("renamed_audio", 0),
                    result.get("renamed_picture", 0),
                    result.get("deleted_nfo", 0),
                    result.get("target"),
                    json.dumps(result, ensure_ascii=False),
                ),
            )
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise sqlite3.OperationalError(f"添加扫描历史失败: {e}")

    @staticmethod
    def _history_has_effect(item: dict) -> bool:
        """是否属于有效操作（重命名/移动/新建目录/删除等产生了实际变更）"""
        return any(
            (item.get(key) or 0) > 0
            for key in (
                "renamed",
                "renamed_subtitle",
                "renamed_audio",
                "renamed_picture",
                "deleted_nfo",
                "moved",
                "created_dirs",
            )
        )

    def get_scan_history(self, filter_flag: str):
        conn, cursor = self._get_connection()
        if filter_flag == "1":
            # 需覆盖命令重命名产生的移动/新建目录记录，按数据内容判断是否有实际变更
            cursor.execute(
                "SELECT data FROM scan_history ORDER BY timestamp DESC LIMIT 500;"
            )
            history = []
            for (row,) in cursor.fetchall():
                try:
                    item = json.loads(row)
                except json.JSONDecodeError:
                    continue
                if not self._history_has_effect(item):
                    continue
                history.append(item)
                if len(history) >= 50:
                    break
            return history
        cursor.execute(
            "SELECT data FROM scan_history ORDER BY timestamp DESC LIMIT 50;"
        )
        history = []
        for (row,) in cursor.fetchall():
            try:
                history.append(json.loads(row))
            except json.JSONDecodeError:
                pass
        return history

    def get_scan_history_count(self):
        conn, cursor = self._get_connection()
        cursor.execute("SELECT count(*) FROM scan_history;")
        return cursor.fetchone()[0]

    def get_organize_history(self, limit: int = 20):
        """仅返回 AI 智能整理的执行历史"""
        conn, cursor = self._get_connection()
        cursor.execute(
            "SELECT data FROM scan_history WHERE scan_type = 'organize' "
            "ORDER BY timestamp DESC LIMIT ?;",
            (int(limit),),
        )
        history = []
        for (row,) in cursor.fetchall():
            try:
                history.append(json.loads(row))
            except json.JSONDecodeError:
                pass
        return history

    def get_last_scan_result(self):
        conn, cursor = self._get_connection()
        cursor.execute("SELECT data FROM scan_history ORDER BY timestamp DESC LIMIT 1;")
        row = cursor.fetchone()
        if row:
            try:
                return json.loads(row[0])
            except json.JSONDecodeError:
                pass
        return None

    def get_last_effect_scan_result(self):
        conn, cursor = self._get_connection()
        cursor.execute(
            "SELECT data FROM scan_history "
            "WHERE deleted_nfo > 0 "
            "OR renamed > 0 "
            "OR renamed_subtitle > 0 "
            "OR renamed_audio > 0 "
            "OR renamed_picture > 0 "
            "ORDER BY timestamp DESC LIMIT 1;"
        )
        row = cursor.fetchone()
        if row:
            try:
                return json.loads(row[0])
            except json.JSONDecodeError:
                pass
        return None

    def add_change_records(self, records: List[Dict]):
        """批量写入变更记录：单事务提交，避免逐条 commit 带来的开销与锁竞争"""
        if not records:
            return
        conn, cursor = self._get_connection()
        try:
            for record in records:
                path = record.get("path")
                original = record.get("original")
                record_type = record.get("type")
                status = record.get("status")

                cursor.execute(
                    "SELECT id FROM change_record "
                    "WHERE path = ? AND original = ? AND type = ? AND status = ? LIMIT 1;",
                    (path, original, record_type, status),
                )
                row = cursor.fetchone()
                if row:
                    if status == "skip":
                        continue
                    cursor.execute(
                        "UPDATE change_record SET new = ?, status = ?, error = ?, "
                        "timestamp = ?, rollback = ?, source = COALESCE(?, source), "
                        "original_dir = COALESCE(?, original_dir), "
                        "run_id = COALESCE(?, run_id) "
                        "WHERE id = ?;",
                        (
                            record.get("new"),
                            status,
                            record.get("error"),
                            datetime.now().isoformat(),
                            1 if record.get("rollback") else 0,
                            record.get("source"),
                            record.get("original_dir"),
                            record.get("run_id"),
                            row[0],
                        ),
                    )
                else:
                    cursor.execute(
                        """
                        INSERT INTO change_record
                        (path, original, new, type, status, error, timestamp, media_type,
                        show_name, season_name, rollback, season_dir, source, original_dir,
                        run_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            path,
                            original,
                            record.get("new"),
                            record_type,
                            status,
                            record.get("error"),
                            record.get("timestamp"),
                            record.get("media_type"),
                            record.get("show_name"),
                            record.get("season_name"),
                            1 if record.get("rollback") else 0,
                            record.get("season_dir"),
                            record.get("source", "regex"),
                            record.get("original_dir"),
                            record.get("run_id"),
                        ),
                    )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def get_change_records_by_shows(self, limit: int = 200) -> List[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            """
            SELECT 
                media_type,show_name,
                COUNT(*) as record_count,
                MAX(timestamp) as latest_timestamp,
                GROUP_CONCAT(DISTINCT type) as types,
                MAX(CASE WHEN source IN ('ai', 'ai-organize', 'ai-custom') THEN 1 ELSE 0 END) as ai,
                MAX(CASE WHEN source = 'ai-organize' THEN 1 ELSE 0 END) as organize,
                MAX(CASE WHEN source = 'ai-custom' THEN 1 ELSE 0 END) as ai_custom
            FROM change_record 
            WHERE status = 'success'
            GROUP BY media_type,show_name
            ORDER BY latest_timestamp DESC 
            LIMIT ?
            """,
            (limit,),
        )

        columns = [desc[0] for desc in cursor.description]
        shows = []
        for row in cursor.fetchall():
            show_data = dict(zip(columns, row))
            show_data["types"] = (
                show_data["types"].split(",") if show_data["types"] else []
            )
            shows.append(show_data)

        return shows

    def get_change_records_by_show(
        self, media_type: str, show_name: str, limit: int = 100
    ) -> List[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            """
            SELECT path, original, new, type, status, error, timestamp,
                media_type, show_name, season_name, rollback, season_dir, source,
                original_dir
            FROM change_record 
            WHERE status = 'success' AND media_type = ? AND show_name = ? 
            ORDER BY timestamp DESC 
            LIMIT ?
            """,
            (media_type, show_name, limit),
        )

        columns = [desc[0] for desc in cursor.description]
        records = [dict(zip(columns, row)) for row in cursor.fetchall()]
        return records

    def get_organize_change_records(
        self,
        media_type: str = None,
        show_name: str = None,
        season_name: str = None,
        path: str = None,
        run_id: str = None,
        only_active: bool = False,
        paths: List[str] = None,
        limit: int = 1000,
    ) -> List[Dict]:
        """查询 AI 整理产生的变更记录，支持按剧集/季/单个文件/路径集合/整理任务 ID 过滤"""
        sql = (
            "SELECT path, original, new, type, status, timestamp, media_type, show_name, "
            "season_name, rollback, season_dir, source, original_dir, run_id "
            "FROM change_record WHERE type = 'organize' AND status = 'success'"
        )
        params: List = []
        if only_active:
            sql += " AND rollback = 0"
        if path:
            sql += " AND path = ?"
            params.append(path)
        elif media_type and show_name:
            sql += " AND media_type = ? AND show_name = ?"
            params.extend([media_type, show_name])
            if season_name:
                sql += " AND season_name = ?"
                params.append(season_name)
        if run_id:
            sql += " AND run_id = ?"
            params.append(run_id)
        if paths:
            placeholders = ", ".join("?" for _ in paths)
            sql += f" AND path IN ({placeholders})"
            params.extend(paths)
        sql += " ORDER BY timestamp DESC LIMIT ?"
        params.append(int(limit))

        conn, cursor = self._get_connection()
        cursor.execute(sql, tuple(params))
        columns = [desc[0] for desc in cursor.description]
        records = []
        for row in cursor.fetchall():
            record = dict(zip(columns, row))
            record["rollback"] = bool(record.get("rollback"))
            records.append(record)
        return records

    def record_exists(
        self, path: str, original: str, record_type: str, status: str
    ) -> bool:
        """检查记录是否已存在"""
        conn, cursor = self._get_connection()
        cursor.execute(
            "SELECT COUNT(*) FROM change_record WHERE path = ? AND original = ? AND type = ? AND status = ?",
            (path, original, record_type, status),
        )
        return cursor.fetchone()[0] > 0

    def update_existing_record(
        self, path: str, original: str, record_type: str, **updates
    ):
        """更新现有记录"""
        conn, cursor = self._get_connection()
        update_fields = []
        values = []
        for field, value in updates.items():
            if field in ["new", "status", "error", "timestamp", "rollback"]:
                update_fields.append(f"{field} = ?")
                if field == "rollback":
                    values.append(1 if value else 0)
                else:
                    values.append(value)

        if not update_fields:
            return

        values.extend([path, original, record_type])
        cursor.execute(
            f"UPDATE change_record SET {', '.join(update_fields)} WHERE path = ? AND original = ? AND type = ?",
            values,
        )
        conn.commit()

    def update_change_record_rollback(
        self, path: str, original: str, rollback: bool = True
    ):
        conn, cursor = self._get_connection()
        cursor.execute(
            "UPDATE change_record SET rollback = ? WHERE path = ? AND original = ?",
            (1 if rollback else 0, path, original),
        )
        conn.commit()

    def get_season_change_records(self, season_dir: str) -> List[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            """
            SELECT path, original, new, type, status, error, timestamp, 
                media_type, rollback, source
            FROM change_record 
            WHERE season_dir = ?
            ORDER BY timestamp DESC
            """,
            (season_dir,),
        )

        records = []
        for row in cursor.fetchall():
            records.append(
                {
                    "path": row[0],
                    "original": row[1],
                    "new": row[2],
                    "type": row[3],
                    "status": row[4],
                    "error": row[5],
                    "timestamp": row[6],
                    "media_type": row[7],
                    "rollback": bool(row[8]),
                    "source": row[9],
                }
            )

        return records

    # ========= AI 绑定 ========= #
    def get_ai_bindings(self) -> List[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            "SELECT path, model, prompt, enabled, added_time, provider_id, model_id "
            "FROM ai_binding ORDER BY added_time DESC;"
        )
        return [
            {
                "path": row[0],
                "model": row[1],
                "prompt": row[2],
                "enabled": bool(row[3]),
                "timestamp": row[4],
                "provider_id": row[5],
                "model_id": row[6],
            }
            for row in cursor.fetchall()
        ]

    def add_ai_binding(
        self,
        path: str,
        model: str = None,
        prompt: str = None,
        provider_id: int = None,
        model_id: int = None,
    ):
        conn, cursor = self._get_connection()
        cursor.execute(
            "INSERT INTO ai_binding (path, model, prompt, enabled, provider_id, model_id) "
            "VALUES (?, ?, ?, 1, ?, ?) "
            "ON CONFLICT(path) DO UPDATE SET model = excluded.model, "
            "prompt = excluded.prompt, provider_id = excluded.provider_id, "
            "model_id = excluded.model_id, enabled = 1;",
            (path, model, prompt, provider_id, model_id),
        )
        conn.commit()

    def remove_ai_binding(self, path: str) -> bool:
        conn, cursor = self._get_connection()
        cursor.execute("DELETE FROM ai_binding WHERE path = ?;", (path,))
        conn.commit()
        return cursor.rowcount > 0

    # ========= AI 供应商 ========= #
    _PROVIDER_COLS = (
        "id, name, base_url, api_key, model, enabled, is_default, added_time"
    )
    _MODEL_COLS = "id, provider_id, name, added_time"

    @staticmethod
    def _provider_row(row) -> Dict:
        return {
            "id": row[0],
            "name": row[1],
            "base_url": row[2],
            "api_key": row[3],
            "model": row[4],
            "enabled": bool(row[5]),
            "is_default": bool(row[6]),
            "timestamp": row[7],
        }

    @staticmethod
    def _model_row(row) -> Dict:
        return {
            "id": row[0],
            "provider_id": row[1],
            "name": row[2],
            "timestamp": row[3],
        }

    def _attach_models(self, provider: Dict, cursor) -> Dict:
        cursor.execute(
            f"SELECT {self._MODEL_COLS} FROM ai_model "
            "WHERE provider_id = ? ORDER BY id ASC;",
            (provider["id"],),
        )
        provider["models"] = [self._model_row(row) for row in cursor.fetchall()]
        return provider

    def get_ai_providers(self) -> List[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            f"SELECT {self._PROVIDER_COLS} FROM ai_provider "
            "ORDER BY is_default DESC, id ASC;"
        )
        return [self._attach_models(self._provider_row(row), cursor) for row in cursor.fetchall()]

    def get_ai_provider(self, provider_id: int) -> Optional[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            f"SELECT {self._PROVIDER_COLS} FROM ai_provider WHERE id = ?;",
            (provider_id,),
        )
        row = cursor.fetchone()
        return self._attach_models(self._provider_row(row), cursor) if row else None

    def get_default_ai_provider(self) -> Optional[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            f"SELECT {self._PROVIDER_COLS} FROM ai_provider "
            "WHERE enabled = 1 ORDER BY is_default DESC, id ASC LIMIT 1;"
        )
        row = cursor.fetchone()
        return self._attach_models(self._provider_row(row), cursor) if row else None

    def get_provider_models(self, provider_id: int) -> List[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            f"SELECT {self._MODEL_COLS} FROM ai_model "
            "WHERE provider_id = ? ORDER BY id ASC;",
            (provider_id,),
        )
        return [self._model_row(row) for row in cursor.fetchall()]

    def get_ai_model(self, model_id: int) -> Optional[Dict]:
        conn, cursor = self._get_connection()
        cursor.execute(
            f"SELECT {self._MODEL_COLS} FROM ai_model WHERE id = ?;",
            (model_id,),
        )
        row = cursor.fetchone()
        return self._model_row(row) if row else None

    def add_ai_model(self, provider_id: int, name: str) -> Dict:
        name = str(name or "").strip()
        if not name:
            raise ValueError("模型名称不能为空")
        conn, cursor = self._get_connection()
        cursor.execute("SELECT 1 FROM ai_provider WHERE id = ?;", (provider_id,))
        if not cursor.fetchone():
            raise ValueError("供应商不存在")
        cursor.execute(
            "INSERT OR IGNORE INTO ai_model (provider_id, name) VALUES (?, ?);",
            (provider_id, name),
        )
        created = cursor.rowcount > 0
        cursor.execute(
            f"SELECT {self._MODEL_COLS} FROM ai_model WHERE provider_id = ? AND name = ?;",
            (provider_id, name),
        )
        row = cursor.fetchone()
        if created:
            # 供应商未设置默认模型时，将第一个模型设为默认
            cursor.execute(
                "UPDATE ai_provider SET model = ? WHERE id = ? "
                "AND (model IS NULL OR TRIM(model) = '');",
                (name, provider_id),
            )
        conn.commit()
        result = self._model_row(row)
        result["created"] = created
        return result

    def add_ai_models(self, provider_id: int, names: List[str]) -> Dict:
        clean_names = []
        seen = set()
        for raw in names or []:
            name = str(raw or "").strip()
            if name and name not in seen:
                seen.add(name)
                clean_names.append(name)
        if not clean_names:
            return {"added": 0, "existing": 0}
        conn, cursor = self._get_connection()
        cursor.execute("SELECT 1 FROM ai_provider WHERE id = ?;", (provider_id,))
        if not cursor.fetchone():
            raise ValueError("供应商不存在")
        added = 0
        for name in clean_names:
            cursor.execute(
                "INSERT OR IGNORE INTO ai_model (provider_id, name) VALUES (?, ?);",
                (provider_id, name),
            )
            if cursor.rowcount > 0:
                added += 1
        if added:
            cursor.execute(
                "UPDATE ai_provider SET model = ? WHERE id = ? "
                "AND (model IS NULL OR TRIM(model) = '');",
                (clean_names[0], provider_id),
            )
        conn.commit()
        return {"added": added, "existing": len(clean_names) - added}

    def update_ai_model(self, model_id: int, name: str) -> Dict:
        """编辑模型名称，并同步更新供应商默认模型与绑定记录中的模型名"""
        name = str(name or "").strip()
        if not name:
            raise ValueError("模型名称不能为空")
        conn, cursor = self._get_connection()
        cursor.execute(
            f"SELECT {self._MODEL_COLS} FROM ai_model WHERE id = ?;", (model_id,)
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError("模型不存在")
        provider_id = row[1]
        old_name = row[2]
        if old_name == name:
            return self._model_row(row)
        try:
            cursor.execute(
                "UPDATE ai_model SET name = ? WHERE id = ?;", (name, model_id)
            )
            cursor.execute(
                "UPDATE ai_provider SET model = ? WHERE id = ? AND model = ?;",
                (name, provider_id, old_name),
            )
            cursor.execute(
                "UPDATE ai_binding SET model = ? WHERE model_id = ?;",
                (name, model_id),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError("该供应商下已存在同名模型") from exc
        cursor.execute(
            f"SELECT {self._MODEL_COLS} FROM ai_model WHERE id = ?;", (model_id,)
        )
        return self._model_row(cursor.fetchone())

    def set_default_ai_model(self, model_id: int) -> Optional[Dict]:
        """将某个模型设为所属供应商的默认模型（记录在 ai_provider.model）"""
        conn, cursor = self._get_connection()
        cursor.execute(
            f"SELECT {self._MODEL_COLS} FROM ai_model WHERE id = ?;", (model_id,)
        )
        row = cursor.fetchone()
        if not row:
            return None
        provider_id, name = row[1], row[2]
        cursor.execute(
            "UPDATE ai_provider SET model = ? WHERE id = ?;", (name, provider_id)
        )
        conn.commit()
        return self._model_row(row)

    def remove_ai_model(self, model_id: int) -> bool:
        conn, cursor = self._get_connection()
        cursor.execute(
            f"SELECT {self._MODEL_COLS} FROM ai_model WHERE id = ?;", (model_id,)
        )
        row = cursor.fetchone()
        if not row:
            return False
        provider_id, name = row[1], row[2]
        cursor.execute("DELETE FROM ai_model WHERE id = ?;", (model_id,))
        cursor.execute(
            "UPDATE ai_binding SET model_id = NULL, model = NULL "
            "WHERE model_id = ? OR (provider_id = ? AND model = ?);",
            (model_id, provider_id, name),
        )
        cursor.execute(
            "DELETE FROM app_setting WHERE key = 'auto_organize_model_id' AND value = ?;",
            (str(model_id),),
        )
        cursor.execute(
            "UPDATE ai_provider SET model = "
            "(SELECT name FROM ai_model WHERE provider_id = ? ORDER BY id ASC LIMIT 1) "
            "WHERE id = ? AND model = ?;",
            (provider_id, provider_id, name),
        )
        conn.commit()
        return True

    def add_ai_provider(
        self,
        name: str,
        base_url: str,
        api_key: str = None,
        model: str = None,
        enabled: bool = True,
        is_default: bool = False,
    ) -> int:
        conn, cursor = self._get_connection()
        try:
            if is_default:
                cursor.execute("UPDATE ai_provider SET is_default = 0;")
            model_name = str(model).strip() if model else None
            cursor.execute(
                "INSERT INTO ai_provider "
                "(name, base_url, api_key, model, enabled, is_default) "
                "VALUES (?, ?, ?, ?, ?, ?);",
                (
                    name,
                    base_url,
                    api_key,
                    model_name,
                    1 if enabled else 0,
                    1 if is_default else 0,
                ),
            )
            provider_id = cursor.lastrowid
            if model_name:
                cursor.execute(
                    "INSERT OR IGNORE INTO ai_model (provider_id, name) VALUES (?, ?);",
                    (provider_id, model_name),
                )
            conn.commit()
            return provider_id
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError(f"供应商名称已存在: {name}") from exc

    def update_ai_provider(self, provider_id: int, **fields):
        allowed = {"name", "base_url", "api_key", "model", "enabled", "is_default"}
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return
        conn, cursor = self._get_connection()
        try:
            if updates.get("is_default"):
                cursor.execute("UPDATE ai_provider SET is_default = 0;")
            sets = ", ".join(f"{k} = ?" for k in updates)
            values = []
            for key, value in updates.items():
                if key in ("enabled", "is_default"):
                    values.append(1 if value else 0)
                else:
                    values.append(value)
            values.append(provider_id)
            cursor.execute(f"UPDATE ai_provider SET {sets} WHERE id = ?;", values)
            if updates.get("model"):
                cursor.execute(
                    "INSERT OR IGNORE INTO ai_model (provider_id, name) VALUES (?, ?);",
                    (provider_id, str(updates["model"]).strip()),
                )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError(f"供应商名称已存在: {updates.get('name')}") from exc

    def remove_ai_provider(self, provider_id: int) -> bool:
        conn, cursor = self._get_connection()
        cursor.execute(
            "UPDATE ai_binding SET provider_id = NULL, model_id = NULL, model = NULL "
            "WHERE provider_id = ?;",
            (provider_id,),
        )
        cursor.execute(
            "DELETE FROM ai_model WHERE provider_id = ?;", (provider_id,)
        )
        cursor.execute(
            "DELETE FROM app_setting WHERE key = 'auto_organize_provider_id' AND value = ?;",
            (str(provider_id),),
        )
        cursor.execute(
            "DELETE FROM app_setting WHERE key = 'auto_organize_model_id' AND value "
            "NOT IN (SELECT CAST(id AS TEXT) FROM ai_model);"
        )
        cursor.execute("DELETE FROM ai_provider WHERE id = ?;", (provider_id,))
        conn.commit()
        return cursor.rowcount > 0

    # ========= 通用设置 ========= #
    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        conn, cursor = self._get_connection()
        cursor.execute("SELECT value FROM app_setting WHERE key = ?;", (key,))
        row = cursor.fetchone()
        return row[0] if row else default

    def set_setting(self, key: str, value: str):
        conn, cursor = self._get_connection()
        cursor.execute(
            "INSERT INTO app_setting (key, value, updated_time) "
            "VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
            "updated_time = excluded.updated_time;",
            (key, str(value), datetime.now().isoformat()),
        )
        conn.commit()

    def close(self):
        if hasattr(self._local, "conn"):
            try:
                self._local.conn.close()
            finally:
                del self._local.conn
                del self._local.cursor


config_db = ConfigDB()

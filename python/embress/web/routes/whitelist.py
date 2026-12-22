"""
文件系统浏览与白名单路由。
"""

import os

from flask import jsonify, request  # type: ignore

from ... import config
from ...core.database import config_db
from ...services.embress_renamer import WhitelistLoader
from ..helpers import (
    _media_relative,
    _normalize_whitelist_items,
    _resolve_media_input,
    enrich_path_fields,
)

FS_LIST_LIMIT = 800


def register_whitelist_routes(app) -> None:
    @app.route("/api/fs/stat")
    def fs_stat():
        """校验媒体库内路径是否存在，并返回类型（目录/文件）"""
        raw = request.args.get("path", "")
        try:
            target = _resolve_media_input(raw)
        except ValueError:
            return jsonify(
                {
                    "success": True,
                    "exists": False,
                    "type": None,
                    "path": raw,
                    "relative_path": None,
                    "storage_path": None,
                    "message": "路径越界，仅支持媒体库内的路径",
                }
            )
        if not target.exists():
            return jsonify(
                {
                    "success": True,
                    "exists": False,
                    "type": None,
                    "path": raw,
                    "relative_path": None,
                    "storage_path": None,
                    "message": "路径不存在于媒体库中",
                }
            )
        if target.is_dir():
            item_type = "directory"
            relative_path = _media_relative(target)
            storage_path = relative_path
        else:
            item_type = "file"
            relative_path = _media_relative(target)
            storage_path = str(target)
        return jsonify(
            {
                "success": True,
                "exists": True,
                "type": item_type,
                "path": raw,
                "relative_path": relative_path,
                "storage_path": storage_path,
                "message": "",
            }
        )

    @app.route("/api/fs/list")
    def fs_list():
        """列出媒体库内指定目录的子目录与文件（用于目录选择器）"""
        raw = request.args.get("path", "")
        try:
            target = _resolve_media_input(raw)
        except ValueError:
            return jsonify({"success": False, "message": "路径越界"}), 200
        if not target.exists():
            return jsonify({"success": False, "message": "目录不存在"}), 200
        if target.is_file():
            target = target.parent
        if not target.is_dir():
            return jsonify({"success": False, "message": "不是有效的目录"}), 200

        current = _media_relative(target)
        parent = (
            None if target == config.MEDIA_ROOT else _media_relative(target.parent)
        )
        dirs = []
        files = []
        try:
            with os.scandir(target) as entries:
                for entry in entries:
                    name = entry.name
                    if name.startswith("."):
                        continue
                    child = f"{current}/{name}" if current else name
                    try:
                        if entry.is_dir():
                            dirs.append(
                                {"name": name, "path": child, "type": "directory"}
                            )
                        elif entry.is_file():
                            stat = entry.stat()
                            files.append(
                                {
                                    "name": name,
                                    "path": child,
                                    "type": "file",
                                    "size": stat.st_size,
                                }
                            )
                    except OSError:
                        continue
        except OSError as exc:
            return jsonify({"success": False, "message": f"读取目录失败: {exc}"}), 200

        dirs.sort(key=lambda item: item["name"].lower())
        files.sort(key=lambda item: item["name"].lower())
        truncated = len(dirs) > FS_LIST_LIMIT or len(files) > FS_LIST_LIMIT
        return jsonify(
            {
                "success": True,
                "path": current,
                "parent": parent,
                "dirs": dirs[:FS_LIST_LIMIT],
                "files": files[:FS_LIST_LIMIT],
                "truncated": truncated,
            }
        )

    @app.route("/api/whitelist", methods=["POST"])
    def add_to_whitelist():
        data = request.get_json(silent=True) or {}
        # 批量优先
        if "items" in data:
            if not isinstance(data["items"], list) or not data["items"]:
                return jsonify({"success": False, "message": "items 必须为非空数组"}), 400
            try:
                items, failed = _normalize_whitelist_items(data["items"])
                summary = config_db.add_whitelist_items(items)
                summary["failed"] = failed + summary["failed"]
                if summary["inserted"]:
                    WhitelistLoader.force_reload()
                return jsonify({"success": summary["failed"] == [], **summary})
            except Exception as exc:
                app.logger.exception("Batch writing to whitelist failed")
                return jsonify({"success": False, "message": str(exc)}), 500
        # 兼容单条
        file_path = data.get("file_path")
        if not file_path:
            return jsonify({"success": False, "message": "缺少 file_path 或 items"}), 400
        try:
            items, failed = _normalize_whitelist_items([{"path": file_path}])
            if failed:
                return jsonify({"success": False, "message": failed[0]["error"]}), 200
            summary = config_db.add_whitelist_items(items)
            inserted = summary["inserted"] == 1
            if inserted:
                WhitelistLoader.force_reload()
            return jsonify(
                {
                    "success": True,
                    "inserted": inserted,
                    "path": items[0]["path"],
                    "type": items[0]["type"],
                    "message": "加入白名单成功" if inserted else "已在白名单中",
                }
            )
        except Exception as exc:
            app.logger.exception("Writing to whitelist failed")
            return jsonify({"success": False, "message": str(exc)}), 500

    @app.route("/api/whitelist", methods=["GET"])
    def get_whitelist():
        try:
            entries = config_db.get_whitelist()
            enriched = enrich_path_fields(entries)
            return jsonify({"success": True, "whitelist": enriched})
        except Exception as exc:
            app.logger.exception("Reading from whitelist failed")
            return jsonify({"success": False, "message": str(exc)}), 500

    @app.route("/api/whitelist", methods=["DELETE"])
    def delete_from_whitelist():
        data = request.get_json(silent=True) or {}
        file_path = data.get("file_path")
        if not file_path:
            return jsonify({"success": False, "message": "缺少 file_path"}), 400
        try:
            removed = config_db.remove_from_whitelist(file_path)
            message = "移出白名单成功" if removed else "不在白名单中"
            WhitelistLoader.force_reload()
            return jsonify({"success": True, "removed": removed, "message": message})
        except Exception as exc:
            app.logger.exception("Writing to whitelist failed")
            return jsonify({"success": False, "message": str(exc)}), 500
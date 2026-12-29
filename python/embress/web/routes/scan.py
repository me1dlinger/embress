"""
扫描、单文件重命名与回滚路由。
"""

from datetime import datetime

from flask import jsonify, request  # type: ignore

from ... import runtime
from ...core.database import config_db
from ...services.embress_renamer import OperationBusy
from ..helpers import _safe_child, _safe_media_path


def register_scan_routes(app) -> None:
    @app.route("/api/manual-scan", methods=["POST"])
    def manual_scan():
        try:
            app.logger.info("Start manual scanning … …")
            result = runtime.renamer.scan_and_rename()
            config_db.add_scan_history(result)
            app.logger.info(f"Manual scanning completed: {result}")
            return jsonify({"success": True, "result": result})
        except OperationBusy as exc:
            return jsonify({"success": False, "message": str(exc)}), 409
        except Exception as exc:
            app.logger.exception("Manual scanning failed")
            error_result = {
                "status": "error",
                "message": str(exc),
                "timestamp": datetime.now().isoformat(),
            }
            config_db.add_scan_history(error_result)
            return jsonify({"success": False, "result": error_result}), 500

    @app.route("/api/scan-directory", methods=["POST"])
    def scan_directory():
        data = request.get_json(silent=True) or {}
        sub_path = data.get("sub_path")
        if not sub_path:
            return jsonify({"success": False, "message": "缺少 sub_path"}), 200
        try:
            _safe_media_path(sub_path)
        except ValueError:
            return jsonify({"success": False, "message": "路径越界"}), 200
        try:
            app.logger.info(f"Start scan directory: {sub_path}")
            result = runtime.renamer.scan_and_rename(sub_path=sub_path)
            app.logger.info(f"Directory scan completed: {result}")
            if result.get("status") == "error":
                return jsonify({"success": False, "message": result.get("message")}), 200
            config_db.add_scan_history(result)
            return jsonify({"success": True, "result": result})
        except OperationBusy as exc:
            return jsonify({"success": False, "message": str(exc)}), 409
        except Exception as exc:
            app.logger.exception("Directory scan failed")
            return jsonify({"success": False, "message": str(exc)}), 200

    @app.route("/api/rename-file", methods=["POST"])
    def rename_file():
        data = request.get_json(silent=True) or {}

        file_path = data.get("file_path")
        file_name = data.get("file_name")
        new_file_name = data.get("new_file_name")

        if not all([file_path, file_name, new_file_name]):
            return (
                jsonify(
                    {
                        "success": False,
                        "message": "缺少必要参数：file_path、file_name 或 new_file_name",
                    }
                ),
                200,
            )

        try:
            parent = _safe_media_path(file_path)
            file_name = _safe_child(file_name)
            new_file_name = _safe_child(new_file_name)
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 200

        try:
            original_file = parent / file_name
            new_file = parent / new_file_name

            if not original_file.exists():
                return (
                    jsonify({"success": False, "message": f"文件不存在: {original_file}"}),
                    200,
                )

            if new_file.exists():
                return (
                    jsonify({"success": False, "message": f"目标文件已存在: {new_file}"}),
                    200,
                )

            original_file.rename(new_file)

            return jsonify(
                {
                    "success": True,
                    "old_path": str(original_file),
                    "new_path": str(new_file),
                    "message": "重命名成功",
                }
            )

        except Exception as e:
            app.logger.exception("文件重命名失败")
            return jsonify({"success": False, "message": f"文件重命名失败: {str(e)}"}), 500

    @app.route("/api/rollback", methods=["POST"])
    def rollback_season():
        data = request.get_json(silent=True) or {}
        sub_path = data.get("sub_path")
        if not sub_path:
            return jsonify({"success": False, "message": "缺少 sub_path"}), 200

        try:
            full_path = _safe_media_path(sub_path)
        except ValueError:
            return jsonify({"success": False, "message": "路径越界"}), 200
        if not full_path.exists():
            return jsonify({"success": False, "message": f"路径不存在: {sub_path}"}), 200

        try:
            if full_path.is_file():
                app.logger.info(f"Detected file path, start rollback file: {sub_path}")
                rollback_result = runtime.renamer.rollback_single_file(sub_path)
            elif full_path.is_dir():
                app.logger.info(f"Start rollback Season: {sub_path}")
                rollback_result = runtime.renamer.scan_and_rollback(sub_path)
            else:
                return (
                    jsonify({"success": False, "message": f"路径类型不明确: {sub_path}"}),
                    200,
                )
        except OperationBusy as exc:
            return jsonify({"success": False, "message": str(exc)}), 409

        return (
            jsonify({"success": True, "result": rollback_result.get("result", {})}),
            rollback_result.get("code", 200),
        )

    @app.route("/api/rollback-changes", methods=["POST"])
    def rollback_changes():
        """按扫描明细中的逐项变更回滚文件"""
        data = request.get_json(silent=True) or {}
        changes = data.get("changes")
        if not isinstance(changes, list) or not changes:
            return jsonify({"success": False, "message": "缺少 changes"}), 200
        try:
            result = runtime.renamer.rollback_scan_changes(
                changes, target=str(data.get("target") or "")
            )
            app.logger.info(
                "Rollback scan changes completed: %s rolled back, %s skipped, %s failed",
                result.get("processed"),
                result.get("skipped"),
                result.get("failed"),
            )
            return jsonify({"success": True, "result": result})
        except OperationBusy as exc:
            return jsonify({"success": False, "message": str(exc)}), 409
        except Exception as exc:
            app.logger.exception("Rollback scan changes failed")
            return jsonify({"success": False, "message": str(exc)}), 500
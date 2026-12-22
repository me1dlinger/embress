"""
汇总注册所有路由。
"""

from .ai import register_ai_routes
from .auth import register_auth_routes
from .history import register_history_routes
from .logs import register_logs_routes
from .organize import register_organize_routes
from .regex import register_regex_routes
from .scan import register_scan_routes
from .status import register_status_routes
from .whitelist import register_whitelist_routes


def register_routes(app) -> None:
    register_auth_routes(app)
    register_status_routes(app)
    register_scan_routes(app)
    register_history_routes(app)
    register_regex_routes(app)
    register_ai_routes(app)
    register_organize_routes(app)
    register_whitelist_routes(app)
    register_logs_routes(app)
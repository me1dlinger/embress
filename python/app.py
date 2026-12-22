"""
/**
 * @author: Meidlinger
 * @date: 2025-06-26
 */
"""

import os

from embress.web import create_app
from embress.web.scheduler import clean_old_logs, init_scheduler, setup_logging

app = create_app(__name__)


if __name__ == "__main__":
    setup_logging()
    clean_old_logs()
    init_scheduler()

    port = int(os.getenv("FLASK_PORT", 15000))
    try:
        from waitress import serve  # type: ignore

        app.logger.info("Serving with waitress on 0.0.0.0:%s", port)
        serve(
            app,
            host="0.0.0.0",
            port=port,
            threads=int(os.getenv("SERVER_THREADS", "8")),
        )
    except ImportError:
        app.logger.warning("waitress 未安装，回退到 Flask 开发服务器")
        app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
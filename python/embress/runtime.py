"""
跨模块共享的运行时单例。
"""

from apscheduler.schedulers.background import BackgroundScheduler  # type: ignore

from . import config
from .services.embress_renamer import EmbressRenamer
from .services.email_notifier import EmailNotifier

renamer = EmbressRenamer(config.MEDIA_PATH)
scheduler = BackgroundScheduler()
email_notifier = EmailNotifier()

# 由 embress.web.create_app 创建后回填，供定时任务使用 app.logger
app = None
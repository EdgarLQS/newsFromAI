"""本地日报工作台模块 - v0.4

提供 HTTP 服务作为日报工作台的唯一人工入口。
"""

from news_from_ai.serve.server import run_server

__all__ = ["run_server"]

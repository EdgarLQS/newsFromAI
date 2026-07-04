"""PPT project export routes - v0.14.8 real registration."""

from __future__ import annotations

import logging
from typing import Any

from news_from_ai.serve.router import MatchMode, register_route

logger = logging.getLogger(__name__)


def register_ppt_project_routes(app: Any, context: Any) -> None:
    """Register ppt project routes via route table.

    v0.14.8: Routes point to existing APIHandler methods for backward compat.
    """
    register_route("POST", "/api/export-ppt-project", "_export_ppt_project")
    register_route("GET", "/api/ppt-master-status", "_get_ppt_master_status")
    register_route("GET", "/api/ppt-master-progress", "_get_ppt_master_progress")
    register_route("GET", "/api/ppt-master-log", "_get_ppt_master_log", MatchMode.PREFIX)
    register_route("GET", "/api/ppt-agent-progress", "_get_ppt_agent_progress")
    register_route("GET", "/api/ppt-agent-log", "_get_ppt_agent_log", MatchMode.PREFIX)
    register_route("POST", "/api/ppt-agent-run", "_ppt_agent_run")
    register_route("POST", "/api/ppt-agent-cancel", "_ppt_agent_cancel")
    register_route("POST", "/api/ppt-master-command", "_ppt_master_command")
    register_route("POST", "/api/ppt-master-cancel", "_ppt_master_cancel")
    logger.info("PPT project routes registered (%d routes)", 10)
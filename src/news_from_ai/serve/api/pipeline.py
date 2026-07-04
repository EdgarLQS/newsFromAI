"""Pipeline (collect/curate/localize) routes - v0.14.8 real registration."""

from __future__ import annotations

import logging
from typing import Any

from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def register_pipeline_routes(app: Any, context: Any) -> None:
    """Register pipeline routes via route table.

    v0.14.8: Routes point to existing APIHandler methods for backward compat.
    Once fully migrated, api/* modules will contain the actual handler logic.
    """
    register_route("POST", "/api/run-pipeline", "_run_pipeline")
    register_route("POST", "/api/run-step", "_run_step")
    register_route("POST", "/api/render-output", "_render_output")
    logger.info("Pipeline routes registered (%d routes)", 3)
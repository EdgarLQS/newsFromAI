"""Route registration aggregator."""

from __future__ import annotations

import logging
from typing import Any

from news_from_ai.serve.api.audio import register_audio_routes
from news_from_ai.serve.api.pipeline import register_pipeline_routes
from news_from_ai.serve.api.ppt_project import register_ppt_project_routes
from news_from_ai.serve.api.production import register_production_routes
from news_from_ai.serve.api.selection import register_selection_routes
from news_from_ai.serve.api.settings import register_settings_routes
from news_from_ai.serve.api.status import register_status_routes

logger = logging.getLogger(__name__)


def register_routes(app: Any, context: Any) -> None:
    """Register all API routes with the application.

    Args:
        app: The APIHandler class (or its subclass) to extend.
        context: The ServeContext instance.
    """
    register_status_routes(app, context)
    register_pipeline_routes(app, context)
    register_selection_routes(app, context)
    register_production_routes(app, context)
    register_audio_routes(app, context)
    register_ppt_project_routes(app, context)
    register_settings_routes(app, context)
    logger.info("All API routes registered")

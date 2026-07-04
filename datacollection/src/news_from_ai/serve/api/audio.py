"""Audio render routes - v0.14.8 real registration."""

from __future__ import annotations

import logging
from typing import Any

from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def register_audio_routes(app: Any, context: Any) -> None:
    """Register audio routes via route table.

    v0.14.8: Routes point to existing APIHandler methods for backward compat.
    """
    register_route("POST", "/api/render-audio", "_render_audio")
    logger.info("Audio routes registered (1 route)")
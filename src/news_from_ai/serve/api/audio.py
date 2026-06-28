"""Audio render routes."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def register_audio_routes(app: Any, context: Any) -> None:
    """Register audio routes.

    v0.14.6.5: placeholder - actual handler logic lives in serve/handlers.py.
    Migration target: move render-audio handler here.
    """
    logger.debug("Audio routes registered (placeholder)")

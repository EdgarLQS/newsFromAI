"""Status and capabilities routes."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def register_status_routes(app: Any, context: Any) -> None:
    """Register status and capabilities routes.

    v0.14.6.5: placeholder - actual handler logic lives in serve/handlers.py.
    Migration target: move _get_status, _get_capabilities from APIHandler here.
    """
    # TODO: v0.14.7 - migrate status/capability handlers from handlers.py
    logger.debug("Status routes registered (placeholder)")

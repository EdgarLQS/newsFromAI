"""Production detail and stage routes."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def register_production_routes(app: Any, context: Any) -> None:
    """Register production routes.

    v0.14.6.5: placeholder - actual handler logic lives in serve/handlers.py.
    Migration target: move all _production_* handlers here.
    """
    logger.debug("Production routes registered (placeholder)")

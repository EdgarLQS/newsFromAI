"""Selection (candidate/selected/review-decisions) routes."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def register_selection_routes(app: Any, context: Any) -> None:
    """Register selection/candidate routes.

    v0.14.6.5: placeholder - actual handler logic lives in serve/handlers.py.
    Migration target: move _get_candidate, _save_selected here.
    """
    logger.debug("Selection routes registered (placeholder)")

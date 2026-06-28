"""Pipeline (collect/curate/localize) routes."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def register_pipeline_routes(app: Any, context: Any) -> None:
    """Register pipeline routes.

    v0.14.6.5: placeholder - actual handler logic lives in serve/handlers.py.
    Migration target: move pipeline/step/background-task handlers here.
    """
    logger.debug("Pipeline routes registered (placeholder)")

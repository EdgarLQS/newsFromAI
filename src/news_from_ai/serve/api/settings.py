"""Settings routes."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def register_settings_routes(app: Any, context: Any) -> None:
    """Register settings routes.

    v0.14.7: migrate settings/capabilities-test handlers here.
    """
    logger.debug("Settings routes registered (placeholder)")

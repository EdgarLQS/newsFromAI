"""Static HTML page routes for the web workbench."""
from __future__ import annotations

from typing import Any


def register_page_routes(app: Any, context: Any) -> None:
    """Register standalone page routes that are not data APIs.

    v0.29: /synthesis page has been removed. The /presentation page
    is now the live news report page, routed through the legacy handler.
    """
    # No standalone page routes currently registered.
    # /presentation is handled by the legacy handler chain in handlers.py
    pass
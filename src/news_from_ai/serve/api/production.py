"""Production routes - v0.14.8 real registration.

Routes point to existing APIHandler methods for backward compat.
Handler logic lives in serve/handlers.py during migration.
"""

from __future__ import annotations

import logging
from typing import Any

from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def register_production_routes(app: Any, context: Any) -> None:
    """Register production routes via route table."""
    # GET routes
    register_route("GET", "/api/production/state", "_get_production_state")
    register_route("GET", "/api/production/progress", "_get_production_progress")
    register_route("GET", "/api/production-detail", "_get_production_detail")

    # POST routes
    register_route("POST", "/api/production/items/add", "_production_add_items")
    register_route("POST", "/api/production/items/disable", "_production_disable_item")
    register_route("POST", "/api/production/items/restore", "_production_restore_item")
    register_route("POST", "/api/production/items/reorder", "_production_reorder")
    register_route("POST", "/api/production/items/translate", "_production_translate_item")
    register_route("POST", "/api/production/items/save-script", "_production_save_script")
    register_route("POST", "/api/production/items/generate-script", "_production_generate_script")
    register_route("POST", "/api/production/items/confirm", "_production_confirm_item")
    register_route(
        "POST", "/api/production/generate-final-script", "_production_generate_final_script"
    )
    register_route(
        "POST", "/api/production/generate-ppt-outline", "_production_generate_ppt_outline"
    )
    register_route("POST", "/api/production/save-ppt-outline", "_production_save_ppt_outline")
    register_route("POST", "/api/production/confirm-ppt-outline", "_production_confirm_ppt_outline")
    register_route(
        "POST", "/api/production/regenerate-image-prompts", "_production_regenerate_image_prompts"
    )
    logger.info("Production routes registered (%d routes)", 14)

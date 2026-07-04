"""Selection routes - migrated from handlers.py v0.14.8."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def register_selection_routes(app: Any, context: Any) -> None:
    """Register selection-related routes."""
    register_route("GET", "/api/selection/candidates", "_selection_candidates_rt")
    register_route("GET", "/api/selection/decisions", "_selection_decisions_rt")
    register_route("POST", "/api/selection/decision", "_save_selection_decision_rt")
    register_route("POST", "/api/selection/publish", "_publish_selection_rt")
    register_route("POST", "/api/selection/migrate", "_migrate_selection_rt")

    _attach_methods(app, context)


def _attach_methods(app: Any, context: Any) -> None:
    """Attach handler methods to the APIHandler class."""
    app._selection_candidates_rt = lambda self: _handle_candidates(self, context)
    app._selection_decisions_rt = lambda self: _handle_decisions(self, context)
    app._save_selection_decision_rt = (
        lambda self, body: _handle_save_decision(self, context, body)
    )
    app._publish_selection_rt = lambda self, body: _handle_publish(self, context, body)
    app._migrate_selection_rt = lambda self, body: _handle_migrate(self, context, body)


def _get_selection_service(handler: Any) -> Any:
    """Get SelectionService instance."""
    from news_from_ai.features.selection.service import SelectionService

    return SelectionService(paths=handler.paths, config=handler.config)


def _handle_candidates(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/selection/candidates - 获取候选新闻（含兴趣匹配）"""
    del context
    try:
        svc = _get_selection_service(handler)
        result = svc.list_candidates()
        if result.get("status") == "not_found":
            return HTTPStatus.NOT_FOUND, {"error": "候选数据不存在"}
        _apply_database_decisions(handler, result)
        return HTTPStatus.OK, result
    except Exception as e:
        logger.exception("获取候选新闻失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_decisions(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/selection/decisions - 获取已有决定"""
    del context
    try:
        svc = _get_selection_service(handler)
        decisions = svc.list_decisions()
        if decisions is None:
            return HTTPStatus.OK, {"items": [], "date": handler.paths.date}
        return HTTPStatus.OK, decisions.to_dict()
    except Exception as e:
        logger.exception("获取决定失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_save_decision(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/selection/decision - atomically save a live decision."""
    del context
    item_id = body.get("item_id", "")
    decision = body.get("decision", "")
    reason = body.get("reason", "")
    tags_feedback = body.get("tags_feedback")
    if not item_id:
        return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}
    if decision not in {"added", "not_interested", "later", "skipped"}:
        return HTTPStatus.BAD_REQUEST, {"error": f"无效的决定: {decision}"}
    if tags_feedback is not None and not isinstance(tags_feedback, list):
        return HTTPStatus.BAD_REQUEST, {"error": "tags_feedback 必须是列表"}

    try:
        candidate = _find_candidate_item(handler, item_id)
        if candidate is None:
            return HTTPStatus.BAD_REQUEST, {"error": f"未找到条目: {item_id}"}
        repo, news_item_id = _open_repo_for_candidate(handler, candidate)
        try:
            integration, confirmed_count = repo.save_integration_decision(
                handler.paths.date,
                news_item_id,
                decision,
                reason,
                tags_feedback,
            )
        finally:
            repo.close()
        return HTTPStatus.OK, {
            "business_date": integration.business_date,
            "version": integration.version,
            "confirmed_count": confirmed_count,
            "decision": decision,
            "synthesis_status": "pending",
        }
    except ValueError as e:
        return HTTPStatus.BAD_REQUEST, {"error": str(e)}
    except Exception as e:
        from news_from_ai.storage.news_store.repository import VersionConflictError

        if isinstance(e, VersionConflictError):
            return HTTPStatus.CONFLICT, {"error": str(e)}
        logger.exception("保存决定失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "保存决定失败"}


def _find_candidate_item(handler: Any, item_id: str) -> dict[str, Any] | None:
    from news_from_ai.storage.json_io import read_json

    for path in (handler.paths.localized_candidate_json, handler.paths.candidate_json):
        if not path.exists():
            continue
        data = read_json(path)
        categories = data.get("categories", {}) if isinstance(data, dict) else {}
        for category in categories.values():
            if not isinstance(category, dict):
                continue
            for item in category.get("items", []):
                if isinstance(item, dict) and item.get("id") == item_id:
                    return item
    return None


def _open_repo_for_candidate(handler: Any, item: dict[str, Any]) -> tuple[Any, str]:
    from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

    dedup_key = _candidate_dedup_key(item, handler.paths.date)
    repo = SQLiteNewsRepository(handler.paths.news_store_db)
    repo.initialize()
    try:
        news_item = repo.find_news_item_by_dedup_key(dedup_key)
        if news_item is None:
            news_item = _persist_candidate_news_item(
                repo,
                item,
                dedup_key,
                handler.paths.date,
            )
        news_item = _sync_candidate_metadata(repo, item, news_item)
        _link_candidate_cluster(repo, item, news_item.id, handler.paths.date)
        return repo, news_item.id
    except Exception:
        repo.close()
        raise


def _candidate_dedup_key(item: dict[str, Any], date: str) -> str:
    from news_from_ai.storage.news_store.dedup import make_dedup_key

    source_id = _candidate_source_id(item)
    title = _candidate_title(item)
    url = _str_field(item, "url")
    if not source_id or (not title and not url):
        raise ValueError("候选条目缺少 source_id、title 或 url")
    return make_dedup_key(
        source_id=source_id,
        title=title,
        publish_date=_str_field(item, "published_at") or date,
        url=url or None,
    )


def _candidate_source_id(item: dict[str, Any]) -> str:
    return _str_field(item, "source_id") or _str_field(item, "source_name") or "candidate"


def _candidate_title(item: dict[str, Any]) -> str:
    return _str_field(item, "title") or _str_field(item, "display_title")


def _candidate_metadata(item: dict[str, Any]) -> dict[str, str]:
    values = {
        "candidate_id": _str_field(item, "id"),
        "cluster_id": _str_field(item, "cluster_id"),
        "display_title": _str_field(item, "display_title"),
        "display_summary": _str_field(item, "display_summary"),
        "translation_status": _str_field(item, "translation_status"),
        "ingested_from": "selection_candidate",
    }
    return {key: value for key, value in values.items() if value}


def _sync_candidate_metadata(repo: Any, item: dict[str, Any], news_item: Any) -> Any:
    metadata = {**news_item.metadata, **_candidate_metadata(item)}
    if metadata == news_item.metadata:
        return news_item
    return repo.update_news_item_metadata(news_item.id, metadata)


def sync_localized_candidates_to_db(paths: Any) -> int:
    """Backfill localization metadata for news already present in the database."""
    from news_from_ai.storage.json_io import read_json
    from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

    if not paths.localized_candidate_json.exists() or not paths.news_store_db.exists():
        return 0
    data = read_json(paths.localized_candidate_json)
    categories = data.get("categories", {}) if isinstance(data, dict) else {}
    repo = SQLiteNewsRepository(paths.news_store_db)
    repo.initialize()
    updated = 0
    try:
        for category in categories.values():
            items = category.get("items", []) if isinstance(category, dict) else []
            for item in items:
                if not isinstance(item, dict) or not _candidate_metadata(item):
                    continue
                try:
                    news_item = repo.find_news_item_by_dedup_key(
                        _candidate_dedup_key(item, paths.date),
                    )
                except ValueError:
                    continue
                if news_item is None:
                    continue
                synced = _sync_candidate_metadata(repo, item, news_item)
                if synced.metadata != news_item.metadata:
                    updated += 1
    finally:
        repo.close()
    return updated


def _str_field(item: dict[str, Any], name: str, default: str = "") -> str:
    value = item.get(name, default)
    if value is None:
        return default
    return str(value).strip()


def _list_field(item: dict[str, Any], name: str) -> list[Any]:
    value = item.get(name, [])
    return value if isinstance(value, list) else []


def _float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _persist_candidate_news_item(
    repo: Any,
    item: dict[str, Any],
    dedup_key: str,
    date: str,
) -> Any:
    """Persist a candidate item on demand before saving an integration decision."""
    from news_from_ai.storage.news_store.models import NewsItem, Source
    from news_from_ai.storage.news_store.repository import NewsRepositoryError

    source_id = _candidate_source_id(item)
    source_name = _str_field(item, "source_name") or source_id
    source_type = (
        _str_field(item, "source_type")
        or _str_field(item, "type")
        or "candidate"
    )
    source_tier = _str_field(item, "source_tier") or "secondary"
    lang = _str_field(item, "lang") or _str_field(item, "language") or "en"

    if repo.get_source(source_id) is None:
        try:
            repo.add_source(Source(
                id=source_id,
                name=source_name,
                type=source_type,
                tier=source_tier,
                lang=lang,
            ))
        except NewsRepositoryError:
            pass

    news_item = NewsItem.from_dict({
        "dedup_key": dedup_key,
        "source_id": source_id,
        "source_name": source_name,
        "source_type": source_type,
        "source_tier": source_tier,
        "lang": lang,
        "title": _candidate_title(item),
        "url": _str_field(item, "url"),
        "summary": _str_field(item, "summary") or _str_field(item, "display_summary"),
        "published_at": _str_field(item, "published_at") or date,
        "crawled_at": (
            _str_field(item, "crawled_at")
            or _str_field(item, "observed_at")
            or _now_iso()
        ),
        "authors": _list_field(item, "authors"),
        "tags": _list_field(item, "tags"),
        "content_text": _str_field(item, "content_text") or _str_field(item, "content"),
        "external_links": _list_field(item, "external_links"),
        "image_candidates": _list_field(item, "image_candidates"),
        "source_rank": _int_or_none(item.get("source_rank")),
        "source_heat": _float_or_none(item.get("source_heat")),
        "observed_at": _str_field(item, "observed_at"),
        "metadata": _candidate_metadata(item),
    })
    try:
        return repo.add_news_item(news_item)
    except NewsRepositoryError:
        existing = repo.find_news_item_by_dedup_key(dedup_key)
        if existing is not None:
            return existing
        raise


def _link_candidate_cluster(
    repo: Any,
    item: dict[str, Any],
    news_item_id: str,
    date: str,
) -> None:
    """Keep candidate cluster metadata available for the live report grouping."""
    from news_from_ai.storage.news_store.models import ClusterMember, StoryCluster
    from news_from_ai.storage.news_store.repository import NewsRepositoryError

    cluster_id = _str_field(item, "cluster_id")
    if not cluster_id:
        return
    subject = (
        _str_field(item, "cluster_subject")
        or _str_field(item, "subject")
        or _candidate_title(item)
        or cluster_id
    )
    if repo.get_story_cluster(cluster_id) is None:
        try:
            repo.add_story_cluster(StoryCluster(
                cluster_id=cluster_id,
                subject=subject,
                first_seen=_str_field(item, "published_at") or date,
                last_update=_str_field(item, "published_at") or date,
            ))
        except NewsRepositoryError:
            pass
    try:
        repo.add_cluster_member(ClusterMember(
            cluster_id=cluster_id,
            news_item_id=news_item_id,
        ))
    except NewsRepositoryError:
        pass


def _apply_database_decisions(handler: Any, result: dict[str, Any]) -> None:
    from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

    if not handler.paths.news_store_db.exists():
        return
    repo = SQLiteNewsRepository(handler.paths.news_store_db)
    repo.initialize()
    try:
        integration = repo.get_daily_integration(handler.paths.date)
        if integration is None:
            return
        decisions = {
            item.news_item_id: item.decision
            for item in repo.list_integration_items(integration.id)
        }
        for candidate in result.get("items", []):
            if not isinstance(candidate, dict):
                continue
            try:
                news = repo.find_news_item_by_dedup_key(
                    _candidate_dedup_key(candidate, handler.paths.date),
                )
            except ValueError:
                continue
            if news is not None:
                candidate["decision"] = decisions.get(news.id)
    finally:
        repo.close()


def _sync_published_to_db(handler: Any) -> None:
    """Sync all published (added) items from selected.json to news_store.db.

    Best-effort: failures are logged but never block the user.
    """
    from news_from_ai.storage.json_io import read_json
    from news_from_ai.storage.news_store.models import (
        DailyIntegration,
        IntegrationItem,
        SynthesisRun,
    )
    from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

    selected_path = handler.paths.selected_json
    if not selected_path.exists():
        return

    try:
        selected_data = read_json(selected_path)
        items = selected_data.get("items", [])
        if not items:
            return

        date = handler.paths.date
        repo = SQLiteNewsRepository(handler.paths.news_store_db)
        repo.initialize()
        try:
            # Get or create daily integration
            di = repo.get_daily_integration(date)
            if di is None:
                di = repo.add_or_update_daily_integration(DailyIntegration(
                    business_date=date, status="open", version=1,
                ))
            else:
                di = repo.add_or_update_daily_integration(DailyIntegration(
                    business_date=date, status=di.status, version=di.version + 1,
                ))

            synced = 0
            for item in items:
                if not isinstance(item, dict):
                    continue
                try:
                    dedup_key = _candidate_dedup_key(item, date)
                    news_item = repo.find_news_item_by_dedup_key(dedup_key)
                    if news_item is None:
                        news_item = _persist_candidate_news_item(repo, item, dedup_key, date)
                    _link_candidate_cluster(repo, item, news_item.id, date)
                except (ValueError, TypeError):
                    continue
                repo.add_integration_item(IntegrationItem(
                    integration_id=di.id,
                    news_item_id=news_item.id,
                    decision="added",
                    origin="legacy_import",
                ))
                synced += 1

            if synced > 0:
                repo.add_or_update_synthesis_run(SynthesisRun(
                    integration_id=di.id,
                    source_version=di.version,
                    status="pending",
                ))
                logger.info(
                    "Synced %d published items to DB for %s (v%d)",
                    synced, date, di.version,
                )
        finally:
            repo.close()
    except Exception as e:
        logger.exception("Failed to sync published items to DB: %s", e)


def _handle_publish(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/selection/publish - 发布选择到 selected.json

    v0.29: Also syncs all 'added' decisions to news_store.db.
    """
    del context
    del body
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
    try:
        svc = _get_selection_service(handler)
        result = svc.publish_selection()
        if result.get("status") == "error":
            return HTTPStatus.BAD_REQUEST, {"error": result["error"]}

        if result.get("count", 0) > 0:
            from news_from_ai.storage.json_io import read_json

            try:
                selected = read_json(handler.paths.selected_json)
                from news_from_ai.production.state import initialize_from_selected

                initialize_from_selected(handler.paths, selected)
            except Exception:
                logger.warning("初始化 production_state 失败", exc_info=True)

            # v0.29: Sync all selected items to DB
            _sync_published_to_db(handler)

        return HTTPStatus.OK, result
    except Exception as e:
        logger.exception("发布选择失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_migrate(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/selection/migrate - 迁移旧版本选择"""
    del context
    del body
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
    try:
        svc = _get_selection_service(handler)
        result = svc.migrate_legacy_selection()
        if result.get("status") == "error":
            return HTTPStatus.BAD_REQUEST, {"error": result["error"]}
        return HTTPStatus.OK, result
    except Exception as e:
        logger.exception("迁移选择失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()

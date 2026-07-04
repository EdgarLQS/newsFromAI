"""统一 Bundle Loader — 读取并校验 PPT 三产物一致性状态

返回六种状态：
- missing: 三产物均不存在
- legacy: 三产物存在且均无 generation_id，production state 也无 ppt_generation_id
- consistent: 三产物和 production state 的 ID 一致
- incomplete: 只存在部分产物
- inconsistent: ID 缺失、混用或不一致
- invalid: JSON 或数据模型校验失败
"""

from __future__ import annotations

import logging
from typing import Any

from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.paths import DatePaths

logger = logging.getLogger(__name__)


class PptBundleState:
    """PPT 产物束的一致性状态"""

    def __init__(self) -> None:
        # 状态: missing/legacy/consistent/incomplete/inconsistent/invalid
        self.status: str = "missing"
        self.generation_id: str | None = None
        self.message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "generation_id": self.generation_id,
            "message": self.message,
        }


def check_ppt_bundle(paths: DatePaths) -> PptBundleState:
    """检查 PPT 三产物束的一致性状态

    依次检查：
    1. 文件是否存在
    2. JSON 合法性
    3. generation_id 存在性
    4. ID 一致性

    Returns:
        PptBundleState
    """
    result = PptBundleState()

    # 定义要检查的产物及其 generation_id 字段名
    artifacts: list[dict[str, Any]] = [
        {
            "name": "ppt_outline.json",
            "path": paths.ppt_outline_json,
            "id_field": "generation_id",
            "optional": False,
        },
        {
            "name": "image_prompts.json",
            "path": paths.image_prompts_json,
            "id_field": "generation_id",
            "optional": False,
        },
        {
            "name": "ppt_style.json",
            "path": paths.ppt_style_json,
            "id_field": "generation_id",
            "optional": False,
        },
    ]

    # 收集完整的 production state 信息
    prod_state = None
    prod_ppt_generation_id = None
    if paths.production_state_json.exists():
        try:
            prod_state = read_json(paths.production_state_json)
            if isinstance(prod_state, dict):
                prod_ppt_generation_id = prod_state.get("ppt_generation_id")
        except (FileNotFoundError, ValueError):
            prod_state = None
            prod_ppt_generation_id = None

    # Phase 1: 文件存在性检查
    existing_files: dict[str, dict[str, Any] | None] = {}
    all_missing = True
    for art in artifacts:
        if art["path"].exists():
            all_missing = False
            try:
                data = read_json(art["path"])
                if isinstance(data, dict):
                    existing_files[art["name"]] = data
                else:
                    result.status = "invalid"
                    result.message = f"{art['name']}: 顶层不是 dict"
                    return result
            except (FileNotFoundError, ValueError, TypeError) as e:
                existing_files[art["name"]] = None
                # 文件存在但无法读取
                result.status = "invalid"
                result.message = f"{art['name']}: 无法读取 ({e})"
                return result
        else:
            existing_files[art["name"]] = None

    if all_missing:
        result.status = "missing"
        return result

    # Phase 2: 检查 incomplete — 部分产物缺失
    any_missing = any(v is None for v in existing_files.values())
    if any_missing:
        result.status = "incomplete"
        result.message = "部分 PPT 产物文件缺失"
        return result

    # Phase 3: 读取各产物的 generation_id
    gen_ids: dict[str, str | None] = {}
    for art in artifacts:
        data = existing_files[art["name"]]
        if data is None:
            # Safety check — should not reach here due to Phase 2 early return
            result.status = "incomplete"
            result.message = f"{art['name']} 数据缺失"
            return result
        gen_ids[art["name"]] = data.get("generation_id")

    # Phase 4: 判断 legacy / consistent / inconsistent

    # 检查有无 generation_id
    has_any_id = any(gid is not None for gid in gen_ids.values())
    has_all_ids = all(gid is not None for gid in gen_ids.values())

    if not has_any_id and prod_ppt_generation_id is None:
        # 所有产物和 state 都没有 ID
        result.status = "legacy"
        return result

    if has_all_ids:
        # 所有三产物都有 ID：检查一致性
        unique_ids = {gid for gid in gen_ids.values() if gid is not None}
        if len(unique_ids) == 1:
            the_id = unique_ids.pop()

            # 检查 production state 的 ID
            prod_id_ok = (prod_ppt_generation_id == the_id) if prod_ppt_generation_id else True
            # legacy production state 允许无 ID

            if prod_id_ok:
                result.status = "consistent"
                result.generation_id = the_id
                return result
            else:
                # 三产物一致但与 production state 不一致
                result.status = "inconsistent"
                result.generation_id = the_id
                result.message = (
                    f"PPT 三产物 ID 一致 ({the_id}) 但 production state 的 "
                    f"ppt_generation_id ({prod_ppt_generation_id}) 不匹配"
                )
                return result
        else:
            # 产物 ID 不一致
            result.status = "inconsistent"
            result.message = f"PPT 产物 generation_id 不一致: {gen_ids}"
            return result
    else:
        # 部分产物有 ID，部分没有
        result.status = "inconsistent"
        result.message = f"部分产物缺少 generation_id: {gen_ids}"
        return result


def is_bundle_usable(status: str) -> bool:
    """检查 bundle 状态是否可被使用（读取、确认、导出）"""
    return status in ("legacy", "consistent")


def is_bundle_invalid(status: str) -> bool:
    """检查 bundle 是否处于不可用状态"""
    return status in ("incomplete", "inconsistent", "invalid")
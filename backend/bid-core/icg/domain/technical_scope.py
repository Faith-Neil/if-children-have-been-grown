# 为什么有这个文件：全系统唯一的「可挂载条款」判定口径（ISSUE-076 T02）。
# 它解决什么问题：plan_validation、质量规则 1/7、outline.missing（uncovered）、未挂载池四处过去各自
# 实现过滤条件，merged_into/豁免/商务/约束/残句的口径不一，导致已合并条款仍被计为「未映射/未挂目录」、
# 覆盖视图满屏假阳性。这里定义唯一判定，所有消费方必须委托，不得再各写一份。

from __future__ import annotations

NON_SERVICE_SECTION_KINDS = frozenset({"business", "qualification"})
NON_MOUNT_REQUIREMENT_TYPES = frozenset({"qualification", "rejection_item"})


def scoring_volume_allows_mount(row: dict) -> bool:
    """评分行技术分流条件：business/price 评分行绝不进入技术挂载/技术任务。"""
    if not (row.get("section_kind") == "scoring" or row.get("score_item")):
        return True
    from icg.domain.technical_digest import scoring_response_mode, scoring_volume_for_row
    return scoring_volume_for_row(row) not in {"business", "price"} and scoring_response_mode(row) != "evidentiary"


def is_mount_candidate(row: dict) -> bool:
    """可挂载技术条款的唯一判定。

    同时满足：技术条款、未拒绝、未并入他行（merged_into 由目标行代表）、非商务/资格 sections、
    非资格/废标条目类型、非废标约束角色（约束经 constraint_ids 链路边挂，不占挂载名额）、
    未被技术分流排除（非技术/残句/豁免）、非商务语义条款、非残句。
    """
    if not row.get("technical_clause"):
        return False
    if row.get("status") == "rejected":
        return False
    if row.get("merged_into"):
        return False
    if row.get("section_kind") in NON_SERVICE_SECTION_KINDS:
        return False
    if not scoring_volume_allows_mount(row):
        return False
    if row.get("requirement_type") in NON_MOUNT_REQUIREMENT_TYPES:
        return False
    if row.get("clause_role") == "rejection_constraint":
        return False
    if row.get("clause_fragment"):
        return False
    from icg.domain.technical_clause_cleaning import row_excluded_from_technical
    if row_excluded_from_technical(row):
        return False
    from icg.domain.technical_constraint_context import is_business_clause
    if is_business_clause(row):
        return False
    return True


def mount_candidates(workflow: dict) -> list[dict]:
    """当前工作流全部可挂载条款（目录校验、未挂载池、质量规则、uncovered 的共同分母）。"""
    files = workflow.get("files") or {}
    retired = {str(fid) for fid, file in files.items() if isinstance(file, dict) and file.get("superseded_by")} if isinstance(files, dict) else set()
    return [row for row in (workflow.get("requirements") or {}).values()
            if is_mount_candidate(row) and str((row.get("source") or {}).get("file_id") or row.get("file_id") or "") not in retired]


def linked_requirement_ids(headings: list[dict]) -> set[str]:
    """目录节点上全部挂载引用：requirement_id + requirement_ids + mount_ids + constraint_ids。
    评分点引用（score_refs）与挂载集同构，不重复计。"""
    linked: set[str] = set()
    for item in headings or []:
        if not isinstance(item, dict):
            continue
        for key in ("requirement_id",):
            value = item.get(key)
            if value:
                linked.add(str(value))
        for key in ("requirement_ids", "mount_ids", "constraint_ids"):
            for rid in item.get(key) or []:
                if rid:
                    linked.add(str(rid))
    return linked


def primary_requirement_ids(headings: list[dict]) -> set[str]:
    """实际正文叶的主响应义务；约束、形式节与辅助引用不得冒充主挂载。"""
    primary: set[str] = set()
    items = headings or []
    for position, item in enumerate(items):
        is_leaf = position + 1 >= len(items) or int(items[position + 1].get("level") or 1) <= int(item.get("level") or 1)
        if not is_leaf or str(item.get("rendering_genre") or "narrative") in ("commitment_letter", "deviation_table"):
            continue
        primary.update(str(rid) for rid in (item.get("requirement_ids") or []) if rid)
        if item.get("requirement_id"):
            primary.add(str(item["requirement_id"]))
    return primary

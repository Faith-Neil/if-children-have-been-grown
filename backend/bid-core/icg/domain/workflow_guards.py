# 为什么有这个文件：工作流状态机的统一守卫与读时派生口径（ISSUE-083 PR-3）。
# 它解决什么问题：目录确认、写作方案确认与整卷生成必须共用同一条「解析已确认」前置门禁；
# 存量工作流不做批量迁移，读取侧用派生值表达真实可用状态。

from __future__ import annotations

from typing import Any

from icg.domain.domain import DomainError


def parse_confirmed(workflow: dict[str, Any] | None) -> bool:
    return bool((workflow or {}).get("parse_confirmed"))


def require_parse_confirmed(workflow: dict[str, Any] | None) -> None:
    """解析未确认时禁止确认目录/写作方案或启动技术分册整卷生成。"""
    if not parse_confirmed(workflow):
        raise DomainError(409, "PARSE_NOT_CONFIRMED", "请先确认解析结果，再确认写作大纲或生成技术分册。")


def plan_confirmed_effective(workflow: dict[str, Any] | None) -> bool:
    """存量数据读时派生：parse_confirmed=false 时历史 plan_confirmed=true 不再有效。"""
    return parse_confirmed(workflow) and bool((workflow or {}).get("plan_confirmed"))

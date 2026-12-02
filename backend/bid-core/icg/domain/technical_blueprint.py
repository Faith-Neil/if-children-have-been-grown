# 为什么有这个文件：把目录写作卡升级为全书蓝图（角色、主题所有权、点题矩阵与章节记忆）。
from __future__ import annotations

import re
from typing import Any

THEMES: dict[str, dict[str, Any]] = {
    "inspection": {"label": "巡检计划与执行", "keywords": ["巡检", "健康检查", "月度巡检", "季度巡检"]},
    "incident": {"label": "应急响应与故障处置", "keywords": ["应急", "故障", "抢修", "恢复", "演练", "预案"]},
    "sla": {"label": "SLA响应与时限承诺", "keywords": ["SLA", "响应", "到场", "到达", "修复", "7×24"]},
    "monitoring": {"label": "监控告警体系", "keywords": ["监控", "告警", "预警"]},
    "architecture": {"label": "系统架构与部署", "keywords": ["架构", "部署", "拓扑", "设计", "配置"]},
    "team": {"label": "团队配置与资质", "keywords": ["团队", "人员", "项目经理", "工程师", "驻场", "组织"]},
    "quality": {"label": "质量保障与考核", "keywords": ["质量", "考核", "验收", "满意度"]},
    "security": {"label": "安全管理与合规", "keywords": ["安全", "保密", "权限", "审计", "等保"]},
    "backup": {"label": "备份恢复与容灾", "keywords": ["备份", "容灾", "恢复", "切换"]},
    "training": {"label": "培训与知识转移", "keywords": ["培训", "移交", "知识转移"]},
    "service_mode": {"label": "服务模式与覆盖", "keywords": ["远程", "驻场", "现场", "服务模式"]},
    "patch": {"label": "补丁升级与变更", "keywords": ["补丁", "升级", "变更"]},
    "asset": {"label": "资产台账与配置管理", "keywords": ["资产", "台账", "配置"]},
}
GENERIC_COMPANY_WORDS = {"诊断", "分析", "审核", "优化", "监控", "知识库", "自动化", "可视化", "平台"}
SECTION_ROLES = ("overview", "core_solution", "support_process", "assurance")


def classify_section_role(title: str, path: str = "", order_index: int = 0) -> str:
    blob = f"{path} {title}"
    if re.search(r"理解|总体|概述|架构|方案总述|需求分析", blob):
        return "overview"
    if re.search(r"应急|故障|巡检|运维|维保|数据库|中间件|操作系统|网络|备份|容灾|实施|部署", blob):
        return "core_solution"
    if re.search(r"培训|移交|文档|沟通|汇报|变更|流程", blob):
        return "support_process"
    if re.search(r"质量|考核|验收|保障|安全|保密|风险", blob):
        return "assurance"
    return "core_solution" if order_index else "overview"


def point_themes(text: str) -> list[str]:
    blob = str(text or "")
    return [key for key, item in THEMES.items() if any(word in blob for word in item["keywords"])]


def assign_owned_themes(leaves: list[dict], tasks: dict | None = None) -> dict[str, list[str]]:
    """每个主题只给首个标题/要点明确匹配的叶子；其余章节只点题，不重复展开。"""
    claimed: set[str] = set()
    result: dict[str, list[str]] = {}
    for leaf in leaves or []:
        key = str(leaf.get("task_id") or leaf.get("number") or leaf.get("title") or "")
        task = (tasks or {}).get(str(leaf.get("task_id") or ""), {})
        blob = " ".join([str(leaf.get("title") or ""), str(leaf.get("path") or ""), " ".join(str(x) for x in task.get("response_points") or [])])
        owned = [theme for theme in point_themes(blob) if theme not in claimed]
        claimed.update(owned)
        result[key] = owned
    return result


def own_and_cross_points(points: list[str], owned: list[str], theme_owner: dict[str, str] | None = None) -> tuple[list[str], list[str]]:
    owned_set = set(owned)
    own: list[str] = []
    cross: list[str] = []
    for point in points or []:
        themes = point_themes(str(point))
        if themes and owned_set.intersection(themes):
            own.append(str(point))
        elif themes:
            cross.append(str(point))
        else:
            own.append(str(point))
    return own, cross


def enhance_blueprint(entry: dict, leaf: dict, *, order_index: int = 0) -> dict:
    out = dict(entry or {})
    title = str(leaf.get("title") or out.get("title") or "")
    key = str(leaf.get("task_id") or leaf.get("number") or title)
    path = str(leaf.get("path") or "")
    out.setdefault("role", classify_section_role(title, path, order_index))
    out.setdefault("owned_themes", [])
    out.setdefault("word_target", {"normal": 700, "brief": 420, "core": 1100}.get(out.get("weight") or out.get("size"), 700))
    return out


def update_chapter_memory(memory: dict, title: str, body: str, entry: dict | None = None) -> dict:
    text = str(body or "")
    blob = str(title or "") + "\n" + text
    row = memory.setdefault(str(title)[:80], {})
    service = re.search(r"服务期[^\n。；]{0,20}\d+\s*(?:年|个月|月|天)|合同期[^\n。；]{0,20}\d+\s*(?:年|个月|月)", blob)
    if service and "service_period" not in row:
        row["service_period"] = service.group(0)[:80]
    sla = re.search(r"\d+(?:\.\d+)?\s*(?:分钟|小时)\s*内?\s*(?:到达|到场|响应)", blob)
    if sla and "sla_promise" not in row:
        row["sla_promise"] = sla.group(0)[:80]
    owned = [THEMES[key]["label"] for key in (entry or {}).get("owned_themes") or [] if key in THEMES]
    if owned:
        row["themes"] = owned
    numbers = re.findall(r"\d+(?:\.\d+)?\s*(?:分钟|小时|次|人|名|台|套|%|年|个月)", blob)[:8]
    if numbers:
        row["metrics"] = sorted(set(numbers))[:8]
    return memory


def render_memory(memory: dict | None, *, max_items: int = 6) -> str:
    lines: list[str] = []
    for title, row in list((memory or {}).items())[-max_items:]:
        if not isinstance(row, dict):
            continue
        parts = []
        if row.get("service_period"):
            parts.append("服务期=" + str(row["service_period"]))
        if row.get("sla_promise"):
            parts.append("SLA=" + str(row["sla_promise"]))
        if row.get("themes"):
            parts.append("主题=" + "、".join(row["themes"][:3]))
        if parts:
            lines.append(f"{title}：" + "；".join(parts))
    return "\n".join(lines) or "（无）"


def outline_theme_warnings(headings: list[dict], tasks: dict | None = None) -> list[str]:
    titles = [str(item.get("title") or "") for item in headings or []]
    hits: dict[str, list[str]] = {}
    for title in titles:
        for key, item in THEMES.items():
            if any(word in title for word in item["keywords"]):
                hits.setdefault(key, []).append(title)
    warnings = []
    for key, names in hits.items():
        if len(names) > 1:
            warnings.append(f"目录主题可能重复：{THEMES[key]['label']}出现于「{'」「'.join(names[:4])}」，请确认是否主动分章或合并")
    return warnings[:4]

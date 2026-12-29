# 为什么有这个文件：把确认目录升级为全书写作蓝图，并从已写正文提取顺序滚动记忆。
# 它解决什么问题：整卷写作时主题重复展开、跨章口径漂移、表格反复复制；这里用确定性规则分配主题所有权、
# 生成跨节承接上下文，不额外调用模型，也不改变需求挂载与覆盖视图真相源。
from __future__ import annotations

import re
from typing import Any

THEMES: dict[str, dict[str, Any]] = {
    "inspection": {"label": "巡检", "keywords": ["巡检", "健康检查"], "tableable": True},
    "incident": {"label": "故障应急", "keywords": ["故障", "应急", "抢修", "演练", "恢复"], "tableable": True},
    "sla": {"label": "SLA响应", "keywords": ["响应", "到场", "到达", "时限", "SLA", "7×24", "服务级别"], "tableable": True},
    "change": {"label": "变更升级", "keywords": ["变更", "配置", "发布", "升级", "补丁"], "tableable": False},
    "backup": {"label": "备份容灾", "keywords": ["备份", "容灾", "数据管理"], "tableable": False},
    "security": {"label": "安全合规", "keywords": ["安全", "加固", "漏洞", "权限", "等保"], "tableable": False},
    "training": {"label": "培训转移", "keywords": ["培训", "知识转移"], "tableable": True},
    "staffing": {"label": "人员团队", "keywords": ["人员", "团队", "岗位", "驻场", "项目经理"], "tableable": True},
    "delivery": {"label": "交付验收", "keywords": ["交付", "验收", "成果", "文档"], "tableable": True},
    "monitoring": {"label": "监控告警", "keywords": ["监控", "告警"], "tableable": False},
    "communication": {"label": "沟通汇报", "keywords": ["沟通", "汇报", "例会"], "tableable": False},
    "quality": {"label": "质量考核", "keywords": ["考核", "质量", "满意度"], "tableable": False},
}
TABLEABLE_THEMES = {key for key, item in THEMES.items() if item.get("tableable")}
GENERIC_COMPANY_WORDS = {"诊断", "分析", "审核", "优化", "监控", "知识库", "自动化", "可视化", "平台"}
SECTION_ROLES = ("overview", "delivery_acceptance", "compliance", "governance", "core_solution")
RESERVE_RATIO = 0.15
CHARS_PER_PAGE = 700
COMMITMENT_WORD_BUDGET = {"min_words": 400, "target_words": 650, "max_words": 900}
DEVIATION_WORD_BUDGET = {"min_words": 0, "target_words": 0, "max_words": 0}

_COMMITMENT_PATTERNS: tuple[tuple[str, str], ...] = (
    ("service_period", r"(?:服务期|服务期限|合同期|维保期|运维期)[^\n。；]{0,20}\d+\s*(?:年|个月|月|天|日)"),
    ("sla_response", r"\d+(?:\.\d+)?\s*(?:分钟|小时)\s*内?\s*(?:电话)?响应"),
    ("onsite_arrival", r"\d+(?:\.\d+)?\s*(?:分钟|小时)\s*内?\s*(?:到达现场|到场|到达)"),
    ("inspection_frequency", r"每(?:日|周|月|季度|年)[^\n。；]{0,18}巡检|巡检[^\n。；]{0,18}每(?:日|周|月|季度|年)"),
    ("training_frequency", r"培训[^\n。；]{0,30}(?:每年|/年)\s*\d+\s*次|(?:每年|/年)\s*\d+\s*次[^\n。；]{0,20}培训"),
    ("log_retention", r"日志[^\n。；]{0,20}(?:留存|保存)[^\n。；]{0,12}\d+\s*(?:年|个月|月|天|日)"),
    ("availability_target", r"可用(?:率|性)[^\n。；]{0,12}\d+(?:\.\d+)?\s*%"),
    ("on_site_staff", r"驻场[^\n。；]{0,20}\d+\s*(?:人|名)"),
    ("team_size", r"(?:团队|项目组|运维人员|服务人员|技术人员)[^\n。；]{0,10}(?:共|合计|配置|投入)?\s*\d+\s*(?:人|名)"),
    ("service_mode", r"远程为主|驻场为主|现场为辅|远程支持为主|7\s*[×xX*]\s*24[^\n。；]{0,12}远程"),
)


def leaf_key(leaf: dict) -> str:
    return str(leaf.get("task_id") or leaf.get("requirement_id") or leaf.get("number") or leaf.get("title") or "")


def _theme_count(text: str, theme: str) -> int:
    blob = str(text or "")
    return sum(blob.count(word) for word in THEMES.get(theme, {}).get("keywords") or [])


def point_themes(text: str) -> list[str]:
    blob = str(text or "")
    return [key for key, item in THEMES.items() if any(word in blob for word in item["keywords"])]


def _best_point_theme(point: str) -> str:
    best = ""
    best_count = 0
    for key in THEMES:
        count = _theme_count(point, key)
        if count > best_count:
            best = key
            best_count = count
    return best


def classify_section_role(title: str, path: str = "", order_index: int = 0) -> str:
    blob = f"{path} {title}"
    if order_index == 0 or re.search(r"概述|理解|总体|背景|架构", blob):
        return "overview"
    if re.search(r"交付|验收|成果", blob):
        return "delivery_acceptance"
    if re.search(r"保密|合规|知识产权|廉洁|承诺", blob):
        return "compliance"
    if re.search(r"团队|人员|组织|考核|质量|沟通", blob):
        return "governance"
    return "core_solution"


def _rows_iter(rows: Any) -> list[dict]:
    if isinstance(rows, dict):
        return [row for row in rows.values() if isinstance(row, dict)]
    return [row for row in rows or [] if isinstance(row, dict)]


def _scoring_prompt_line(row: dict) -> str:
    """把当前节挂载评分行还原成「评分项＋分值＋完整得分条件」的确定性提示文本。"""
    item = str(row.get("score_item") or "").strip()
    if not item:
        return ""
    score = row.get("score")
    score_text = ""
    if isinstance(score, (int, float)) and score > 0:
        score_text = f"{score:g}分"
    else:
        raw_score = str(score or "").strip()
        if raw_score:
            score_text = raw_score if raw_score.endswith("分") else raw_score + "分"
    criteria = re.sub(r"\s+", " ", str(row.get("criteria") or "")).strip()
    head = item + (f"（{score_text}）" if score_text else "")
    return head + (f"：{criteria}" if criteria else "")


def _leaf_task_and_points(leaf: dict, rows: Any, tasks: dict | None) -> tuple[dict, list[str], list[str]]:
    task = (tasks or {}).get(str(leaf.get("task_id") or "")) if leaf.get("task_id") else None
    if not isinstance(task, dict):
        task = {}
    points = [str(point).strip() for point in task.get("response_points") or [] if str(point or "").strip()]
    scoring_lines: list[str] = []
    req_ids = list(task.get("requirement_ids") or leaf.get("requirement_ids") or [])
    if not req_ids and leaf.get("requirement_id"):
        req_ids = [leaf.get("requirement_id")]
    row_map = rows if isinstance(rows, dict) else {str(row.get("id")): row for row in _rows_iter(rows)}
    for rid in req_ids:
        row = row_map.get(str(rid)) or {}
        text = str(row.get("score_item") or "").strip()
        if text and text not in points:
            points.append(text)
        scoring_line = _scoring_prompt_line(row)
        if scoring_line and scoring_line not in scoring_lines:
            scoring_lines.append(scoring_line)
    return task, points, scoring_lines


def _row_map(rows: Any) -> dict[str, dict]:
    if isinstance(rows, dict):
        return {str(key): row for key, row in rows.items() if isinstance(row, dict)}
    return {str(row.get("id")): row for row in _rows_iter(rows) if row.get("id")}


def _leaf_req_ids(leaf: dict, task: dict | None) -> list[str]:
    req_ids = list((task or {}).get("requirement_ids") or leaf.get("requirement_ids") or [])
    if not req_ids and leaf.get("requirement_id"):
        req_ids = [leaf.get("requirement_id")]
    return [str(rid) for rid in req_ids if rid]


def _positive_float(value: Any) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return float(value)
    return 0.0


def _leaf_raw_score(leaf: dict, task: dict | None, req_ids: list[str], row_map: dict[str, dict]) -> float:
    explicit = _positive_float(leaf.get("score_weight")) or _positive_float((task or {}).get("score_weight"))
    if explicit:
        return explicit
    total = 0.0
    for rid in req_ids:
        score = (row_map.get(rid) or {}).get("score")
        if isinstance(score, (int, float)) and not isinstance(score, bool) and score > 0:
            total += float(score)
    return total


def _workflow_pages(workflow: dict | None) -> list[str]:
    files = ((workflow or {}).get("files") or {})
    records = files.values() if isinstance(files, dict) else files
    pages: list[str] = []
    for record in records or []:
        if not isinstance(record, dict):
            continue
        for page in record.get("pages") or []:
            pages.append(str(page.get("text") if isinstance(page, dict) else page or ""))
    return pages


def _form_get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _workflow_form_rows(workflow: dict | None) -> list[Any]:
    rows = list((workflow or {}).get("form_requirements") or [])
    if rows:
        return rows
    nested = (workflow or {}).get("form_template_extract") or {}
    if isinstance(nested, dict):
        return list(nested.get("form_requirements") or [])
    return []


def _find_form_requirement(workflow: dict | None, template_id: Any, genre: str = "") -> Any:
    wanted = str(template_id or "")
    rows = _workflow_form_rows(workflow)
    if wanted:
        for form in rows:
            if str(_form_get(form, "template_id", "") or _form_get(form, "id", "") or "") == wanted:
                return form
    for form in rows:
        if genre and str(_form_get(form, "genre", "") or "") == genre:
            return form
    return None


def _form_prompt_payload(form: Any) -> dict[str, Any]:
    if form is None:
        return {}
    rules = _form_get(form, "fill_rules", {}) or {}
    payload = {
        "template_id": str(_form_get(form, "template_id", "") or _form_get(form, "id", "") or ""),
        "title": str(_form_get(form, "title", "") or ""),
        "salutation": str(_form_get(form, "salutation", "") or ""),
        "body_mandates": [str(item) for item in (_form_get(form, "body_mandates", []) or []) if str(item or "").strip()],
        "closing_phrase": str(_form_get(form, "closing_phrase", "") or ""),
        "signature_block": [str(item) for item in (_form_get(form, "signature_block", []) or []) if str(item or "").strip()] if isinstance(_form_get(form, "signature_block", []), list) else _form_get(form, "signature_block", {}) or {},
        "seal_rule": _form_get(form, "seal_rule", {}) or {},
    }
    if isinstance(rules, dict) and rules.get("scope_mode"):
        payload["scope_mode"] = str(rules.get("scope_mode") or "")
    return {key: value for key, value in payload.items() if value not in (None, "", [], {})}


_TECH_PAGE_LIMIT = re.compile(r"(?:技术(?:标书|标|分册|部分|方案)|技术投标文件)[^。\n]{0,25}(?:不超过|不得超过|控制在|限制在)\s*(\d{1,4})\s*页")
_TECH_PAGE_LIMIT_ALT = re.compile(r"(?:不超过|不得超过|控制在|限制在)\s*(\d{1,4})\s*页[^。\n]{0,14}(?:技术标书|技术标|技术分册|技术部分)")


def _explicit_capacity(workflow: dict | None) -> tuple[int, int]:
    """读取结构化字数/页数上限；返回 (total_words, page_cap)，未知为 0。"""
    wf = workflow or {}
    for key in ("technical_word_cap", "word_cap", "target_total_words", "total_words"):
        value = wf.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            return int(value), 0
    for key in ("technical_page_cap", "page_cap", "max_pages", "technical_max_pages", "technical_page_limit"):
        value = wf.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            return 0, int(value)
    return 0, 0


def _tender_page_cap(workflow: dict | None) -> int:
    """通用识别技术卷页数硬上限；只命中明确限定技术卷语境的句子，避免误读 PDF 解析限制。"""
    for page in _workflow_pages(workflow):
        for pattern in (_TECH_PAGE_LIMIT, _TECH_PAGE_LIMIT_ALT):
            match = pattern.search(page)
            if match:
                return int(match.group(1))
    return 0


def assign_word_budgets(
    infos: list[dict], rows: Any, tasks: dict | None,
    *, total_words: int | None = None, page_cap: int | None = None, workflow: dict | None = None,
) -> tuple[dict[str, dict[str, int]], dict[str, Any]]:
    """15% 版式余量后的「65% 分值权重 + 35% 平方根条款密度」篇幅分配。"""
    row_map = _row_map(rows)
    for info in infos:
        leaf = info.get("leaf") or {}
        task = (tasks or {}).get(str(leaf.get("task_id") or "")) if leaf.get("task_id") else None
        req_ids = _leaf_req_ids(leaf, task if isinstance(task, dict) else {})
        info["req_ids"] = req_ids
        info["req_count"] = max(1, len(req_ids))
        info["leaf_score"] = _leaf_raw_score(leaf, task if isinstance(task, dict) else {}, req_ids, row_map)
    explicit_total = sum(info.get("leaf_score") or 0.0 for info in infos)
    for info in infos:
        leaf = info.get("leaf") or {}
        explicit = _positive_float(leaf.get("score_weight"))
        if explicit:
            info["score_weight"] = round(explicit, 2)
        elif info.get("leaf_score") and explicit_total:
            info["score_weight"] = round(float(info["leaf_score"]) * 100.0 / explicit_total, 2)
        else:
            info["score_weight"] = None

    narrative = [
        info for info in infos
        if str((info.get("leaf") or {}).get("rendering_genre") or "narrative") not in ("commitment_letter", "deviation_table")
    ]
    commitments = [info for info in infos if str((info.get("leaf") or {}).get("rendering_genre") or "") == "commitment_letter"]
    deviations = [info for info in infos if str((info.get("leaf") or {}).get("rendering_genre") or "") == "deviation_table"]
    budgets: dict[str, dict[str, int]] = {}
    for info in commitments:
        budgets[info["key"]] = dict(COMMITMENT_WORD_BUDGET)
    for info in deviations:
        budgets[info["key"]] = dict(DEVIATION_WORD_BUDGET)

    explicit_words, explicit_pages = _explicit_capacity(workflow)
    cap_words = int(total_words or explicit_words or 0)
    cap_pages = int(page_cap or explicit_pages or _tender_page_cap(workflow) or 0)
    if not cap_words and cap_pages:
        cap_words = cap_pages * CHARS_PER_PAGE
    capacity_source = "explicit" if cap_words else "baseline"
    capacity = ((workflow or {}).get("plan_validation") or {}).get("capacity") or {}
    fitted = bool(capacity.get("passed"))
    min_targets: list[int] = []
    if fitted:
        import math
        from icg.domain.outline_capacity import minimum_response_chars
        for info in narrative:
            floor = 80 + sum(minimum_response_chars(row_map.get(rid) or {}) for rid in info["req_ids"])
            min_targets.append(int(math.ceil(floor / 50) * 50))
    if not cap_words:
        cap_words = max(1, len(narrative)) * 1600 + len(commitments) * COMMITMENT_WORD_BUDGET["target_words"]
        if fitted:
            min_targets = [max(800, floor) for floor in min_targets]
            cap_words = max(cap_words, int(math.ceil((sum(min_targets) + len(commitments) * COMMITMENT_WORD_BUDGET["target_words"]) / (1 - RESERVE_RATIO))))
    usable = int(round(cap_words * (1 - RESERVE_RATIO)))
    fixed = len(commitments) * COMMITMENT_WORD_BUDGET["target_words"]
    remaining = max(0, usable - fixed)

    count = max(1, len(narrative))
    score_weights: list[float] = []
    density_weights: list[float] = []
    for info in narrative:
        score = float(info.get("leaf_score") or 0.0)
        if score <= 0:
            score = 0.35 / count
        score_weights.append(score)
        density_weights.append((max(1, int(info.get("req_count") or 1))) ** 0.5)
    score_total = max(1.0, sum(score_weights))
    density_total = max(1e-9, sum(density_weights))
    combined: list[float] = []
    for index, info in enumerate(narrative):
        s_i = score_weights[index] / score_total
        d_i = density_weights[index] / density_total
        combined.append(0.65 * s_i + 0.35 * d_i)
    combined_total = sum(combined) or 1.0
    targets: list[int] = []
    for index, info in enumerate(narrative):
        weight = combined[index] / combined_total
        target = int(round((remaining * weight) / 50.0)) * 50
        targets.append(max(800, min(3200, target)))
    # 容量硬约束：800 字保底在页数硬上限过紧时会让总目标静默突破可用总量。
    # 超量时按比例下调并以 50 步进确定性微调，保证全部叙述节目标之和严格不超出
    # remaining；压缩/冲突事实显式落审计，绝不静默下发超出页数上限的预算。
    compressed = False
    conflict = False
    if fitted:
        targets = [max(target, floor) for target, floor in zip(targets, min_targets)]
    raw_total = sum(targets)
    if fitted and targets and raw_total > remaining:
        compressed = True
        while sum(targets) > remaining:
            candidates = [i for i, target in enumerate(targets) if target > min_targets[i]]
            if not candidates:
                conflict = True
                break
            position = max(candidates, key=lambda i: (targets[i] - min_targets[i], -i))
            targets[position] -= 50
    elif targets and raw_total > remaining:
        compressed = True
        if remaining >= len(targets) * 50:
            scale = remaining / raw_total
            targets = [max(50, int(round((target * scale) / 50.0)) * 50) for target in targets]
            guard = len(targets) * 64 + 8
            while sum(targets) > remaining and guard > 0:
                guard -= 1
                position = max(range(len(targets)), key=lambda i: (targets[i], -i))
                if targets[position] <= 50:
                    break
                targets[position] -= 50
            if sum(targets) > remaining:
                conflict = True
        else:
            # 每节 50 字下限都装不下的极端硬上限：保留下限但显式标冲突，绝不假装可行。
            conflict = True
            targets = [50 for _ in targets]
    for index, info in enumerate(narrative):
        target = targets[index]
        budgets[info["key"]] = {
            "min_words": int(round(target * 0.8)),
            "target_words": target,
            "max_words": int(round(target * 1.15)),
        }
    audit = {
        "reserve_ratio": RESERVE_RATIO,
        "capacity_source": capacity_source,
        "total_words": cap_words,
        "page_cap": cap_pages,
        "usable_words": usable,
        "narrative_words": remaining,
        "commitment_words": fixed,
    }
    if compressed:
        audit["budget_constrained"] = True
        audit["compression"] = {
            "before_words": raw_total,
            "after_words": sum(targets),
            "capacity_words": remaining,
        }
    if conflict:
        audit["budget_conflict"] = True
    return budgets, audit


def build_document_blueprint(
    leaves: list[dict], rows: Any, tasks: dict | None,
    *, total_words: int | None = None, page_cap: int | None = None, workflow: dict | None = None,
) -> dict[str, Any]:
    """按目录全量构建全书蓝图：角色、主题所有权、必答/承接要点、表格建议与前后邻。"""
    leaves = list(leaves or [])
    infos: list[dict[str, Any]] = []
    scores: dict[str, dict[str, int]] = {}
    for index, leaf in enumerate(leaves):
        key = leaf_key(leaf)
        title = str(leaf.get("title") or "")
        number = str(leaf.get("number") or "")
        task, points, scoring_lines = _leaf_task_and_points(leaf, rows, tasks)
        per_theme: dict[str, int] = {}
        for theme in THEMES:
            title_hits = _theme_count(title, theme)
            point_hit_count = sum(1 for point in points if _theme_count(point, theme))
            score = 3 * title_hits + min(3, point_hit_count)
            if score:
                per_theme[theme] = score
        scores[key] = per_theme
        infos.append({
            "key": key, "leaf": leaf, "task": task, "number": number, "title": title, "points": points,
            "scoring_lines": scoring_lines,
            "role": classify_section_role(title, str(leaf.get("path") or ""), index),
            "order_index": index,
        })

    budgets, budget_audit = assign_word_budgets(
        infos, rows, tasks, total_words=total_words, page_cap=page_cap, workflow=workflow,
    )

    owners: dict[str, str] = {}
    for theme in THEMES:
        best_key = ""
        best_score = 0
        for info in infos:
            score = scores[info["key"]].get(theme, 0)
            if score > best_score:
                best_key = info["key"]
                best_score = score
        if best_key and best_score >= 2:
            owners[theme] = best_key

    sections: dict[str, dict[str, Any]] = {}
    for index, info in enumerate(infos):
        key = info["key"]
        owned = [theme for theme, owner in owners.items() if owner == key]
        own_points: list[str] = []
        cross_points: list[dict[str, str]] = []
        # Theme ownership controls shared mechanism exposition, not obligation
        # ownership. Actual primary mount points stay in *their* leaf prompt.
        # Only unbound legacy/auxiliary point text may be handed off across leaves.
        has_primary = bool(_leaf_req_ids(info["leaf"], info["task"]))
        for point in info["points"]:
            theme = _best_point_theme(point)
            owner = owners.get(theme, "")
            if has_primary or not theme or not owner or owner == key:
                if point not in own_points:
                    own_points.append(point)
            else:
                owner_info = sections.get(owner) or next((item for item in infos if item["key"] == owner), {})
                cross_points.append({
                    "point": point,
                    "theme": theme,
                    "owner_key": owner,
                    "owner_number": str(owner_info.get("number") or ""),
                    "owner_title": str(owner_info.get("title") or ""),
                })
        table_theme = ""
        table_allowed = False
        for theme in owned:
            if theme not in TABLEABLE_THEMES:
                continue
            related = sum(1 for point in info["points"] if _theme_count(point, theme))
            if related >= 2 or _theme_count(info["title"], theme):
                table_theme = theme
                table_allowed = True
                break
        leaf = info.get("leaf") or {}
        task = info.get("task") or {}
        rendering_genre = str(leaf.get("rendering_genre") or task.get("rendering_genre") or "narrative")
        form_template_id = leaf.get("form_template_id") or task.get("form_template_id")
        form_payload = {}
        if rendering_genre in ("commitment_letter", "deviation_table"):
            form_payload = _form_prompt_payload(_find_form_requirement(workflow, form_template_id, rendering_genre))
        budget = dict(budgets.get(key) or {})
        sections[key] = {
            "number": info["number"], "title": info["title"], "role": info["role"],
            "owned_themes": owned, "own_points": list(own_points), "cross_points": list(cross_points),
            "scoring_lines": list(info.get("scoring_lines") or []),
            "rendering_genre": rendering_genre,
            "form_template_id": form_template_id,
            "form_requirement": form_payload or None,
            "scoring_item_id": leaf.get("scoring_item_id") or task.get("scoring_item_id"),
            "required_phrases": list(leaf.get("required_phrases") or task.get("required_phrases") or []),
            "grading_rubric": leaf.get("grading_rubric") if leaf.get("grading_rubric") not in (None, "", [], {}) else task.get("grading_rubric"),
            "score_weight": info.get("score_weight"),
            "word_budget": budget or None,
            "target_words": budget.get("target_words"),
            "word_target": budget.get("target_words"),
            "table": {"allowed": table_allowed, "theme": table_theme},
            "prev": infos[index - 1]["key"] if index else "",
            "next": infos[index + 1]["key"] if index + 1 < len(infos) else "",
        }

    # 主题拥有者导入他节挂载的同主题要点，保证每条评分/要求至少有一处展开作答；挂载关系不变。
    for key, entry in sections.items():
        owned = set(entry.get("owned_themes") or [])
        if not owned:
            continue
        imported = list(entry.get("own_points") or [])
        for other_key, other in sections.items():
            if other_key == key or len(imported) >= 6:
                continue
            for cross in other.get("cross_points") or []:
                if len(imported) >= 6:
                    break
                if cross.get("theme") in owned and cross.get("point") and cross["point"] not in imported:
                    imported.append(cross["point"])
        # 只限制“跨节导入”的数量；本节直接挂载的原始要点不因 6 条导入上限被截丢。
        entry["own_points"] = imported

    # 确认式移交不变量：只有负责节最终必答列表真实保留该要点，原节才改为承接；
    # 负责节满员或被截断时，要点回到原节必答，绝不出现“两头落空”。
    for source_key, source in sections.items():
        confirmed_cross: list[dict[str, str]] = []
        for cross in source.get("cross_points") or []:
            point = str(cross.get("point") or "").strip()
            owner_entry = sections.get(str(cross.get("owner_key") or "")) or {}
            owner_points = [str(item or "").strip() for item in owner_entry.get("own_points") or []]
            if point and point in owner_points:
                confirmed_cross.append(cross)
            elif point and point not in [str(item or "").strip() for item in source.get("own_points") or []]:
                source.setdefault("own_points", []).append(point)
        source["cross_points"] = confirmed_cross

    return {
        "version": 1,
        "budget": budget_audit,
        "themes": {
            theme: {"label": THEMES[theme]["label"], "owner": owner}
            for theme, owner in owners.items()
        },
        "sections": sections,
    }


# ---- 顺序滚动记忆 ----

def _first_sentence(text: str, limit: int = 80) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    match = re.search(r"^(.{8,120}?[。！？])", value)
    return (match.group(1) if match else value)[:limit].strip()


def _natural_blocks(body: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []
    def flush() -> None:
        if not current:
            return
        text = " ".join(current).strip()
        current.clear()
        if len(re.sub(r"[\s\W_]+", "", text)) >= 20:
            blocks.append(text)
    for raw in str(body or "").splitlines():
        line = raw.strip()
        structural = (
            line.startswith(("#", ">", "|")) or bool(re.match(r"^(?:[-*+•]|\d+[.)、])\s+", line))
        )
        if not line:
            flush()
            continue
        if structural:
            flush()
            continue
        current.append(line)
    flush()
    return blocks


def _table_signature(header: str) -> str:
    cells = [re.sub(r"\s+", "", cell) for cell in str(header or "").strip().strip("|").split("|")]
    return "|".join(cell for cell in cells if cell)


def _table_theme(signature: str) -> str:
    for key in THEMES:
        if _theme_count(signature, key):
            return key
    return ""


def extract_section_memory(heading: dict, body: str) -> dict[str, Any]:
    """从一节正文提取跨章衔接记忆；纯确定性提取，不调用模型。"""
    text = str(body or "")
    blocks = _natural_blocks(text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    tables: list[dict[str, str]] = []
    for index, line in enumerate(lines):
        if line.startswith("|") and index + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[index + 1]):
            signature = _table_signature(line)
            if signature and all(item.get("signature") != signature for item in tables):
                tables.append({"signature": signature, "theme": _table_theme(signature)})
    themes: list[str] = []
    title = str(heading.get("title") or "")
    detect_text = title + "。" + text
    # ISSUE-069 T03：概述/总体架构节只是全书导引，正文词频≥2 不代表已详述该主题——
    # 否则记忆块会告诉后续主责节「前文已详述：巡检」导致其不再展开（重庆中烟实证）。
    overview = bool(re.search(r"概述|总体|项目理解|服务架构|背景综述|总体架构", title))
    for key in THEMES:
        if overview:
            hit = _theme_count(title, key) >= 1 or any(item.get("theme") == key for item in tables)
        else:
            hit = _theme_count(detect_text, key) >= 2 or any(item.get("theme") == key for item in tables)
        if hit:
            themes.append(key)
    commitments: dict[str, str] = {}
    for key, pattern in _COMMITMENT_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            commitments[key] = re.sub(r"\s+", "", match.group(0))[:80]
    return {
        "number": str(heading.get("number") or ""),
        "title": str(heading.get("title") or ""),
        "lead": _first_sentence(blocks[0] if blocks else ""),
        "tail": _first_sentence(blocks[-1] if blocks else ""),
        "themes_written": themes,
        "tables": tables[:4],
        "commitments": commitments,
    }


def build_memories_from_content(content: str, outline: dict, exclude_keys: list[str] | set[str] | tuple[str, ...] | None = None) -> dict[str, dict[str, Any]]:
    """单节/多节重生成时，从当前正文重建其他所有节的记忆（前后都保留）。"""
    from icg.domain.technical_volume import outline_heading_markers, section_body
    excluded = set(exclude_keys or [])
    markers = outline_heading_markers(outline or {})
    memories: dict[str, dict[str, Any]] = {}
    for item in (outline or {}).get("headings") or []:
        if not (item.get("task_id") or item.get("requirement_id")):
            continue
        key = leaf_key(item)
        if key in excluded:
            continue
        body = section_body(content or "", str(item.get("number") or ""), str(item.get("title") or ""), markers)
        if len(str(body or "").strip()) >= 20 and str(body).strip() not in ("待补", "（待补）"):
            memories[key] = extract_section_memory(item, body)
    return memories


def render_memory_block(memories: dict[str, dict[str, Any]] | list[dict[str, Any]] | None, current_key: str = "", blueprint: dict | None = None) -> str:
    """渲染注入 Prompt 的滚动记忆块；总长不超过 700 字，优先保留上一节衔接。"""
    if isinstance(memories, dict):
        ordered = [(key, value) for key, value in memories.items() if isinstance(value, dict)]
    else:
        ordered = [(str((value or {}).get("number") or (value or {}).get("title") or index), value) for index, value in enumerate(memories or []) if isinstance(value, dict)]
    if not ordered:
        return ""
    keys = [key for key, _ in ordered]
    current_index = keys.index(current_key) if current_key in keys else len(ordered)
    before = ordered[:current_index] if current_key in keys else ordered
    if not before:
        return ""
    _previous_key, previous = before[-1]
    lines: list[str] = []
    if previous.get("tail"):
        lines.append(f"上一节衔接：{previous.get('number')} {previous.get('title')}——{previous.get('tail')}")
    # ISSUE-069 T03：严禁输出「巡检（1）」类 label（编号）机器记号——该记号会被模型逐字誊抄
    # 进正文（重庆中烟实证）；同主题跨节只列一次；表格只作定性提示，管道签名不进 prompt。
    theme_labels: list[str] = []
    table_themes: set[str] = set()
    for _key, memory in before:
        for theme in memory.get("themes_written") or []:
            label = THEMES.get(theme, {}).get("label") or theme
            if label not in theme_labels:
                theme_labels.append(label)
            if any(item.get("theme") == theme and item.get("signature") for item in memory.get("tables") or []):
                table_themes.add(label)
    if theme_labels:
        note = "前文已详述的主题：" + "、".join(theme_labels[:8]) + "。"
        if table_themes:
            note += "其中 " + "、".join(sorted(table_themes)) + " 的表格前文已给出。"
        note += "这些主题的步骤与表格本节不重复展开，需要时一句承接即可。"
        lines.append(note)
    commitments: list[str] = []
    seen_values: set[str] = set()
    for _key, memory in before:
        for value in (memory.get("commitments") or {}).values():
            clean = str(value or "").strip()
            if clean and clean not in seen_values:
                seen_values.add(clean)
                commitments.append(clean)
    if commitments:
        lines.append("前文已确立的口径：" + "；".join(commitments[:10]))
    text = "\n".join(lines)
    # 截断优先级：先删数值口径尾部，再删主题尾部，上一节衔接始终保留。
    while len(text) > 700 and len(commitments) > 4:
        commitments = commitments[:-1]
        if commitments:
            lines[-1:] = ["前文已确立的口径：" + "；".join(commitments)]
        else:
            lines[-1:] = []
        text = "\n".join(lines)
    while len(text) > 700 and len(theme_items) > 3:
        theme_items = theme_items[:-1]
        lines[1:2] = ["前文已详述（本节不再重写步骤和表格，需要时一句承接）：" + "；".join(theme_items)]
        text = "\n".join(lines)
    return text[:700].rstrip()


# ---- 目录主题撞车告警 ----

def outline_theme_collisions(headings: list[dict]) -> list[str]:
    """同一主题被 2 个以上叶子标题命中时给出非阻断目录告警。"""
    hits: dict[str, list[dict]] = {}
    for item in headings or []:
        if not (item.get("task_id") or item.get("requirement_id")):
            continue
        title = str(item.get("title") or "")
        for theme in THEMES:
            if _theme_count(title, theme):
                hits.setdefault(theme, []).append(item)
    warnings: list[str] = []
    for theme, items in hits.items():
        if len(items) < 2:
            continue
        distinct_scoring = {str(item.get("scoring_item_id") or "") for item in items if item.get("scoring_item_id")}
        if len(distinct_scoring) >= 2:
            continue
        refs = "、".join(str(item.get("number") or item.get("title") or "") for item in items[:5])
        warnings.append(f"主题重复：{THEMES[theme]['label']}（{refs}），建议合并为一节")
    return warnings[:6]


def attach_outline_warnings(check: dict, headings: list[dict]) -> dict:
    """把主题撞车提示挂到 plan_validation.warnings；绝不进入 issues，也不改变 passed。"""
    warnings = outline_theme_collisions(headings)
    if warnings:
        check["warnings"] = warnings
    elif "warnings" in check:
        check.pop("warnings", None)
    return check


# ---- 兼容包装：供过渡期和既有调用使用 ----

def assign_owned_themes(leaves: list[dict], tasks: dict | None = None) -> dict[str, list[str]]:
    document = build_document_blueprint(leaves, {}, tasks or {})
    return {key: list(entry.get("owned_themes") or []) for key, entry in (document.get("sections") or {}).items()}


def own_and_cross_points(points: list[str], owned: list[str], theme_owner: dict[str, str] | None = None) -> tuple[list[str], list[str]]:
    owned_set = set(owned or [])
    own: list[str] = []
    cross: list[str] = []
    for point in points or []:
        theme = _best_point_theme(str(point))
        if not theme or theme in owned_set:
            own.append(str(point))
        else:
            cross.append(str(point))
    return own, cross


# ---------------------------------------------------------------- 分值加权篇幅预算（ISSUE-079）
# 按本节挂载评分项分值占全卷技术总分的权重计算差异化目标字数：
# 高分大项深展开、低分/辅助节精炼收口，不再每节同质注水。
# 设合理上下限防止极端分值导致篇幅失衡。
SCORE_BUDGET_MIN_WORDS = 600
SCORE_BUDGET_MAX_WORDS = 3200
SCORE_BUDGET_BASE_WORDS = 900


def score_weighted_word_target(section_score: float, total_score: float, *, default: int = 1600) -> tuple[int, float]:
    """返回 (目标字数, 权重百分比)。无分值信息时回退默认字数。"""
    if not total_score or total_score <= 0 or not section_score or section_score <= 0:
        return default, 0.0
    weight = min(1.0, section_score / total_score)
    # 预算 = 基准 + 权重线性放大到上限；权重 100% 时达 MAX。
    words = SCORE_BUDGET_BASE_WORDS + int((SCORE_BUDGET_MAX_WORDS - SCORE_BUDGET_BASE_WORDS) * weight)
    words = max(SCORE_BUDGET_MIN_WORDS, min(SCORE_BUDGET_MAX_WORDS, words))
    return words, round(weight * 100, 1)


def enhance_blueprint(entry: dict, leaf: dict, *, order_index: int = 0) -> dict:
    out = dict(entry or {})
    title = str(leaf.get("title") or out.get("title") or "")
    out.setdefault("role", classify_section_role(title, str(leaf.get("path") or ""), order_index))
    out.setdefault("owned_themes", [])
    out.setdefault("word_target", {"normal": 1600, "brief": 900, "core": 2600}.get(out.get("weight"), 1600))
    # ISSUE-079 分值加权篇幅预算：挂载评分项分值占比驱动差异化目标字数。
    scoring_lines = list(out.get("scoring_lines") or [])
    section_score = 0.0
    total_score = 0.0
    for line in scoring_lines:
        if isinstance(line, dict):
            try:
                section_score += float(line.get("score") or 0)
            except (TypeError, ValueError):
                pass
    if isinstance(leaf.get("_total_technical_score"), (int, float)):
        total_score = float(leaf.get("_total_technical_score") or 0)
    if not total_score and isinstance(out.get("_total_technical_score"), (int, float)):
        total_score = float(out.get("_total_technical_score") or 0)
    if section_score > 0 and total_score > 0:
        words, weight_pct = score_weighted_word_target(section_score, total_score, default=int(out.get("word_target") or 1600))
        out["word_target"] = words
        out["target_words"] = words
        out["score_weight"] = weight_pct
    elif "target_words" not in out:
        out["target_words"] = int(out.get("word_target") or 1600)
    return out


def update_chapter_memory(memory: dict, title: str, body: str, entry: dict | None = None) -> dict:
    key = str(title or "")[:80]
    memory[key] = extract_section_memory({"number": key, "title": title}, body)
    return memory


def render_memory(memory: dict | None, *, max_items: int = 6) -> str:
    return render_memory_block(memory or {}) or "（无）"


def outline_theme_warnings(headings: list[dict], tasks: dict | None = None) -> list[str]:
    return outline_theme_collisions(headings)

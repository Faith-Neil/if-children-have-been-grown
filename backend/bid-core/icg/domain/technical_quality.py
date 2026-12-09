# 为什么有这个文件：技术分册全文质量八条规则抽检（最短路径验收硬门槛）。
# 它解决什么问题：生成后标「需核对」可见警告，不恢复矩阵确认闸门，不挡内部稿导出。

from __future__ import annotations

import re
from typing import Any

HEADING = re.compile(r"^(\d+(?:\.\d+)*)\s+(\S.*)$")
TABLE_LINE = re.compile(r"^\|.+\|$")
COMMERCIAL = re.compile(r"报价|投标保证金|营业执照|资质证书|业绩证明|开标一览")


def _leaves(outline: dict) -> list[dict]:
    # 与生成侧 technical_volume._leaves 同口径：task_id 或 requirement_id 任一存在即为叶子，
    # 防止仅挂 task_id 的叶子被生成却永远不进质检覆盖。
    return [item for item in outline.get("headings") or [] if item.get("task_id") or item.get("requirement_id")]


def _linked_ids(headings: list[dict]) -> set[str]:
    # ISSUE-076 T02：挂载集合判定委托 technical_scope 唯一口径。
    from icg.domain.technical_scope import linked_requirement_ids
    return linked_requirement_ids(headings)


def _body_pending(body: str) -> bool:
    text = (body or "").strip()
    return not text or text == "待补" or len(text) < 40


def _markers(outline: dict):
    from icg.domain.technical_volume import outline_heading_markers

    return outline_heading_markers(outline)


def _section_body(content: str, number: str, title: str, markers=None) -> str:
    from icg.domain.technical_volume import section_body

    return section_body(content, number, title, markers)


def _clauses(workflow: dict) -> dict[str, dict]:
    """质量统计只覆盖生效技术条款；非技术/碎片过滤与近重复合并条款不进入挂载口径。"""
    excluded = {"non_technical", "fragment", "fragment_filtered"}
    return {
        row["id"]: row
        for row in (workflow.get("requirements") or {}).values()
        if row.get("technical_clause") and row.get("status") != "rejected"
        and not row.get("merged_into")
        and str(row.get("requirement_scope") or "") not in excluded
    }


def _leaf_key(workflow: dict, leaf: dict) -> str:
    explicit = str(leaf.get("task_id") or "").strip()
    if explicit:
        return explicit
    title = str(leaf.get("title") or "")
    for key, task in (workflow.get("response_tasks") or {}).items():
        if isinstance(task, dict) and str(task.get("title") or "") == title:
            return str(key)
    return str(leaf.get("requirement_id") or title)


def _hit(workflow: dict, leaf: dict, reason: str, hint: str) -> dict:
    return {"task_id": _leaf_key(workflow, leaf), "outline_number": str(leaf.get("number") or ""),
            "outline_title": str(leaf.get("title") or ""), "reason": reason, "rewrite_hint": hint}


_FAKE_NAMES = ("张伟", "李娜", "王强", "刘洋", "陈晨", "赵莉", "吴涛", "周婷")
_AI_CERTIFICATION = re.compile(r"无任何虚构与夸大|不引用历史项目[、，].*不编造|不编造人员数量或能力参数")


def _broken_table_lines(body: str) -> list[str]:
    lines = [line.strip() for line in str(body or "").splitlines() if line.strip()]
    bad: list[str] = []
    for index, line in enumerate(lines):
        if "⎮" in line or "｜" in line or (line.startswith("|") and not line.endswith("|")):
            bad.append(line[:60])
        elif line.startswith("|") and index + 1 < len(lines) and lines[index + 1].startswith(("1.", "2.", "3.")):
            bad.append(line[:60])
    return bad


def _subheading_numbering_issues(body: str, chapter_number: str) -> list[str]:
    parent = str(chapter_number or "").split(".")[0]
    if not parent.isdigit():
        return []
    lines = str(body or "").splitlines()
    seen: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        stripped = line.strip()
        match = re.match(r"^(?:#{1,6}\s*)?(\d+(?:\.\d+)*)[.、]?\s+(\S.{0,42})$", stripped)
        if not match:
            continue
        bounded = (index == 0 or not lines[index - 1].strip()) and (index + 1 == len(lines) or not lines[index + 1].strip())
        if bounded:
            seen.append((int(match.group(1).split(".")[-1]), match.group(1)))
    issues: list[str] = []
    last = 0
    for value, number in seen:
        if "." not in number and int(parent) > 1:
            issues.append(f"第{parent}章子标题重启为{number}")
        elif value <= last:
            issues.append(f"子标题编号重复或乱序：{number}")
        last = max(last, value)
    return issues


def _fake_name_hits(body: str) -> list[str]:
    hits: list[str] = []
    for line in str(body or "").splitlines():
        names = [name for name in _FAKE_NAMES if name in line]
        if len(set(names)) >= 3:
            hits.append("、".join(dict.fromkeys(names)))
    return hits


def _metric_mentions(body: str) -> dict[str, str]:
    text = str(body or "")
    found: dict[str, str] = {}
    patterns = (
        ("training_per_year", r"(?:每年|/年)\s*(\d+)\s*次[^\n。；]{0,12}培训|培训[^\n。；]{0,20}(?:每年|/年)\s*(\d+)\s*次"),
        ("availability_percent", r"可用(?:率|性)[^\n。；]{0,12}(\d+(?:\.\d+)?)\s*%"),
    )
    for key, pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            found[key] = next((group for group in match.groups() if group), "")
    retention = re.search(r"日志[^\n。；]{0,24}(?:留存|保存)[^\n。；\d]{0,14}(\d+)\s*(天|日|个月|月|年)", text)
    if retention:
        value = int(retention.group(1))
        unit = retention.group(2)
        days = value * 365 if unit == "年" else value * 30 if unit in ("个月", "月") else value
        found["log_retention_years"] = f"{days}天"
    return found


def _workflow_source_corpus(workflow: dict) -> str:
    """全局事实表、招标文件/技术规范书与已登记人员信息的可查文本底座。"""
    parts: list[str] = []
    for key in ("global_fact_sheet_snapshot", "global_fact_sheet"):
        sheet = workflow.get(key)
        if isinstance(sheet, dict):
            parts.extend(str(value) for value in sheet.values() if isinstance(value, (str, int, float)))
    for fact in (workflow.get("facts") or {}).values() if isinstance(workflow.get("facts") or {}, dict) else []:
        if isinstance(fact, dict):
            parts.append(str(fact.get("value") or ""))
    for entry in workflow.get("proposed_staff") or []:
        if isinstance(entry, dict):
            parts.extend(str(entry.get(key) or "") for key in ("name", "role", "person_id"))
    for record in (workflow.get("files") or {}).values():
        if not isinstance(record, dict):
            continue
        for page in record.get("pages") or []:
            parts.append(page if isinstance(page, str) else str((page or {}).get("text") or ""))
    for extra_key in ("materials_corpus", "knowledge_corpus", "company_materials_text"):
        value = workflow.get(extra_key)
        if isinstance(value, str):
            parts.append(value)
    return "\n".join(parts)


def _person_role_name_mentions(body: str) -> list[str]:
    names: list[str] = []
    for match in re.finditer(r"(?:项目负责人|项目经理)(?:为|是|由|：|:)?\s*([\u4e00-\u9fff]{2,3})(?=负责|主持|统筹|，|。|\s|$)", str(body or "")):
        name = match.group(1)
        if name in ("待人工", "人工补", "拟派", "一名", "暂无", "待定"):
            continue
        if name not in names:
            names.append(name)
    return names


def _unverified_contract_or_case_tokens(body: str) -> list[str]:
    text = str(body or "")
    tokens: list[str] = []
    for match in re.finditer(r"\b(?!CVE-)[A-Z]{2,8}(?:-[A-Z0-9]{2,10}){2,}\b", text):
        token = match.group(0)
        if token not in tokens:
            tokens.append(token)
    for match in re.finditer(r"(?:19|20)\d{2}\s*年[^\n。；]{0,24}(?:故障案例|历史案例|项目业绩|合同|验收)|(?:故障案例|历史案例|项目业绩|合同|验收)[^\n。；]{0,24}(?:19|20)\d{2}\s*年", text):
        year = re.search(r"(?:19|20)\d{2}", match.group(0))
        token = (year.group(0) + "年") if year else match.group(0)[:20]
        if token not in tokens:
            tokens.append(token)
    return tokens


def _norm_text(text: str) -> str:
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", str(text or "")).lower()


def _bigrams(text: str) -> set[str]:
    value = _norm_text(text)
    return {value[index:index + 2] for index in range(max(0, len(value) - 1))}


def _jaccard(left: set[str], right: set[str]) -> float:
    return len(left & right) / len(left | right) if left and right else 0.0


def _quality_paragraphs(body: str, *, min_chars: int = 80) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    def flush() -> None:
        if current:
            text = "".join(current).strip()
            if len(_norm_text(text)) >= min_chars:
                parts.append(text)
        current.clear()
    for raw in str(body or "").splitlines():
        line = raw.strip()
        structural = line.startswith(("|", "#", ">")) or bool(re.match(r"^(?:[-*+•]|\d+[.)、])\s+", line))
        if not line or structural:
            flush()
        else:
            current.append(line)
    flush()
    return parts


def _quality_table_signatures(body: str) -> list[str]:
    lines = [line.strip() for line in str(body or "").splitlines() if line.strip()]
    signatures: list[str] = []
    for index, line in enumerate(lines):
        if line.startswith("|") and index + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[index + 1]):
            cells = [re.sub(r"\s+", "", cell) for cell in line.strip("|").split("|") if cell.strip()]
            signature = "|".join(sorted(cells))
            if signature and signature not in signatures:
                signatures.append(signature)
    return signatures


def _same_section_duplicate(body: str) -> bool:
    paragraphs = _quality_paragraphs(body, min_chars=60)
    if len(paragraphs) < 2:
        return False
    first = _bigrams(paragraphs[0])
    text = str(body or "")
    tail = text[int(len(text) * 0.4):]
    return bool(tail.strip()) and _jaccard(first, _bigrams(tail)) >= 0.5


def _list_pileup(body: str) -> bool:
    lines = [line.strip() for line in str(body or "").splitlines() if line.strip()]
    non_table = [line for line in lines if not line.startswith("|")]
    if len(_norm_text(body)) < 600 or len(non_table) < 5:
        return False
    listed = sum(1 for line in non_table if re.match(r"^(?:[-*+•]|\d+[.)、])\s+", line))
    return listed / max(1, len(non_table)) >= 0.85 and len(_quality_paragraphs(body, min_chars=60)) <= 1


def evaluate_quality(workflow: dict, content: str) -> dict[str, Any]:
    """返回八条抽检结果；failed 的规则会把相关节标需核对。"""
    outline = workflow.get("technical_outline") or {}
    headings = list(outline.get("headings") or [])
    leaves = _leaves(outline)
    rows = _clauses(workflow)
    linked = _linked_ids(headings)
    markers = _markers(outline)
    from icg.domain.technical_scope import mount_candidates
    missing = [row for row in mount_candidates(workflow) if str(row.get("id") or "") not in linked]
    scoring = [row for row in rows.values() if row.get("section_kind") == "scoring"]
    levels = [int(item.get("level") or 0) for item in headings]
    depth_ok = all(1 <= level <= 4 for level in levels) if levels else False
    has_l1 = any(level == 1 for level in levels)
    outline_only = bool(leaves) and all(
        _body_pending(_section_body(content, leaf.get("number") or "", leaf.get("title") or "", markers))
        for leaf in leaves
    )
    scoring_thin = []
    thin_open_close = []
    tables = 0
    commercial_noise = []
    project_touch = []
    hits_by_rule: dict[int, list[dict]] = {i: [] for i in range(1, 9)}
    verifier_titles: list[str] = []
    slogan_titles: list[str] = []
    metric_titles: list[str] = []
    format_titles: list[str] = []
    fake_name_titles: list[str] = []
    ai_tail_titles: list[str] = []
    numbering_titles: list[str] = []
    metric_mentions_by_leaf: list[tuple[dict, dict[str, str]]] = []
    person_name_sections: dict[str, list[dict]] = {}
    source_corpus = _workflow_source_corpus(workflow)
    section_bodies: list[tuple[dict, str]] = []
    if not outline_only:
        for leaf in leaves:
            section_bodies.append((leaf, _section_body(content, leaf.get("number") or "", leaf.get("title") or "", markers)))
    if not outline_only:
        for leaf in leaves:
            row = rows.get(leaf.get("requirement_id") or "")
            if not row or row.get("section_kind") != "scoring":
                continue
            body = _section_body(content, leaf.get("number") or "", leaf.get("title") or "", markers)
            if len(body) < 40 or body.strip() in ("待补", "需要核对"):
                scoring_thin.append(leaf.get("title") or row.get("text") or "")
                hits_by_rule[2].append(_hit(workflow, leaf, "评分点正文为空或过短，无法证明得分能力", "补写实施对象、步骤、人员、工具、频次、交付物和验收证据。"))
        for leaf in leaves:
            body = _section_body(content, leaf.get("number") or "", leaf.get("title") or "", markers)
            title = leaf.get("title") or ""
            if not body or body.strip() == "待补":
                thin_open_close.append(title)
                hits_by_rule[5].append(_hit(workflow, leaf, "正文为空或只有占位符", "补写服务目标、实施步骤、交付物和收束总结。"))
                continue
            lines = [line.strip() for line in body.splitlines() if line.strip()]
            metric_mentions_by_leaf.append((leaf, _metric_mentions(body)))
            broken = _broken_table_lines(body)
            if broken:
                format_titles.append(title)
                hits_by_rule[5].append(_hit(workflow, leaf, "表格语法破损：" + broken[0], "修复为标准ASCII竖线单行表格，补充分隔行；单元格多要点用中文分号连接。"))
            numbering = _subheading_numbering_issues(body, str(leaf.get("number") or ""))
            if numbering:
                numbering_titles.append(title)
                hits_by_rule[5].append(_hit(workflow, leaf, numbering[0], "按章内出现顺序重排为连续 N.1/N.2 子标题，保留目录确认标题与普通步骤列表。"))
            from icg.domain.export_sanitizer import find_format_defects
            defects = find_format_defects(body)
            if _same_section_duplicate(body):
                defects.append("疑似同节两份正文：后段与首段高度重复")
            if defects:
                if title not in format_titles:
                    format_titles.append(title)
                for defect in defects[:3]:
                    hits_by_rule[5].append(_hit(workflow, leaf, defect, "按导出格式红线修复正文；占位符不得静默替换，须按事实改写或标[待人工补充]。"))
            fake_names = _fake_name_hits(body)
            if fake_names:
                fake_name_titles.append(title)
                hits_by_rule[8].append(_hit(workflow, leaf, "疑似虚拟人名集群：" + fake_names[0], "删除编造姓名；改用岗位角色编号，缺失姓名/证书号标[待人工补充]。"))
            for person_name in _person_role_name_mentions(body):
                person_name_sections.setdefault(person_name, []).append(leaf)
            unverified = [token for token in _unverified_contract_or_case_tokens(body) if token not in source_corpus]
            if unverified:
                fake_name_titles.append(title)
                hits_by_rule[8].append(_hit(workflow, leaf, "疑似伪造历史合同编号/未证实历史案例日期：" + unverified[0], "请人工核验资料库中的真实合同、验收证明与案例日期；无法核验时保留[待人工补充]占位，不得写成既成事实。"))
            if _AI_CERTIFICATION.search(body):
                ai_tail_titles.append(title)
                hits_by_rule[8].append(_hit(workflow, leaf, "存在AI自证式元声明尾句", "删除自证套话，章末改写为可执行交付物清单或闭环验收口径。"))
            if len(lines) < 3:
                thin_open_close.append(title)
                hits_by_rule[5].append(_hit(workflow, leaf, "缺少开篇—措施—收束结构", "按目标、步骤、表格/交付物、验收总结的次序补足段落。"))
            tables += sum(1 for line in lines if TABLE_LINE.match(line))
            if COMMERCIAL.search(body) and not COMMERCIAL.search(title):
                commercial_noise.append(title)
                hits_by_rule[8].append(_hit(workflow, leaf, "技术小节混入报价、保证金或资质等商务材料", "删除商务材料罗列，改写为该条款要求的技术措施和实施证据。"))
            row = rows.get(leaf.get("requirement_id") or "") or {}
            clause = str(row.get("text") or "")
            if clause and clause[:4] not in body and "本项目" not in body and "招标" not in body:
                project_touch.append(title)
                hit = _hit(workflow, leaf, "正文没有回扣本项招标条款或项目场景", "在开篇明确本项目对象、现场边界、服务期限和验收口径，并引用对应招标要求。")
                hits_by_rule[3].append(hit)
                hits_by_rule[6].append(dict(hit))
            if re.search(r"完全满足|全力配合|保质保量|一流水平|优质服务", body):
                slogan_titles.append(title)
                hits_by_rule[6].append(_hit(workflow, leaf, "存在空泛承诺口号，缺少可核查做法", "把口号替换为责任人、响应时限、操作步骤、频次和交付记录。"))
            if row.get("section_kind") == "scoring" and body and not re.search(r"\d+(?:\.\d+)?\s*(?:分钟|小时|天|日|周|个月|月|年|次|台|套|人|名|%|％)|每(?:日|周|月|季度|年)", body):
                metric_titles.append(title)
                hits_by_rule[6].append(_hit(workflow, leaf, "评分点缺少可量化指标", "补充频次、时限、人数、次数、可用性或交付周期等量化指标，并与事实表一致。"))
    if not outline_only:
        for person_name, sections in person_name_sections.items():
            unique: list[dict] = []
            for leaf in sections:
                if leaf not in unique:
                    unique.append(leaf)
            # 已登记在全局事实表、招标文件/规范书或已登记人员信息中的姓名一律放行。
            if len(unique) >= 3 and person_name not in source_corpus:
                for leaf in unique[:8]:
                    title = leaf.get("title") or ""
                    if title not in fake_name_titles:
                        fake_name_titles.append(title)
                    hits_by_rule[8].append(_hit(workflow, leaf, "高频未登记人名：" + person_name, "同一项目负责人/项目经理姓名跨多节出现但未在全局事实表、招标文件或企业资料库登记；请改用岗位角色或标[待人工补充：项目负责人姓名]。"))
    conflict_titles: list[str] = []
    if not outline_only:
        metric_names = {"training_per_year": "培训次数/年", "log_retention_years": "日志留存期", "availability_percent": "可用率"}
        for metric, label in metric_names.items():
            by_value: dict[str, list[dict]] = {}
            for leaf, mentions in metric_mentions_by_leaf:
                value = mentions.get(metric)
                if value:
                    by_value.setdefault(value, []).append(leaf)
            if len(by_value) > 1:
                for leaf in [item for items in by_value.values() for item in items][:8]:
                    conflict_titles.append(leaf.get("title") or "")
                    hit = _hit(workflow, leaf, f"跨章核心数值冲突：{label}出现" + "/".join(sorted(by_value, key=lambda item: float(re.sub(r"[^0-9.]", "", item) or 0))), "统一以全书写作账本和全局事实表锁定口径为准，非主责章节只做跨章引用。")
                    hits_by_rule[6].append(dict(hit))
                    hits_by_rule[8].append(dict(hit))
    verify_map: dict[str, list[str]] = {}
    try:
        from icg.domain.technical_verifier import effective_verify_warnings
        verify_map = effective_verify_warnings(workflow, content, outline)
    except Exception:
        verify = workflow.get("technical_verify") or {}
        if isinstance(verify, dict):
            for key, values in (verify.get("sections") or {}).items():
                verify_map[str(key)] = [str(item) for item in (values or [])]
        for key, task in (workflow.get("response_tasks") or {}).items():
            if isinstance(task, dict) and task.get("verify_warnings"):
                verify_map.setdefault(str(key), []).extend(str(item) for item in task.get("verify_warnings") or [])
    if verify_map and not outline_only:
        for leaf in leaves:
            key = _leaf_key(workflow, leaf)
            warnings = verify_map.get(key) or []
            if not warnings:
                continue
            title = leaf.get("title") or ""
            verifier_titles.append(title)
            hit = _hit(workflow, leaf, "；".join(warnings[:3]), "逐条核对核验警示：统一事实表期限/SLA/质保口径，删除外项目实体或改成经批准名称。")
            hits_by_rule[3].append(dict(hit))
            hits_by_rule[6].append(dict(hit))
            hits_by_rule[8].append(dict(hit))
    gentle_hits: list[dict] = []
    if not outline_only:
        signature_leaves: dict[str, list[dict]] = {}
        for leaf, body in section_bodies:
            if _list_pileup(body):
                hit = _hit(workflow, leaf, "列表堆砌：自然段论述不足，可能不像完整投标章节", "把并列清单改写为总起、执行论述和自然收束；列表只保留确需枚举的内容。")
                hit["severity"] = "hint"
                gentle_hits.append(hit)
            for signature in _quality_table_signatures(body):
                cells = set(signature.split("|"))
                matched = None
                for existing in signature_leaves:
                    existing_cells = set(existing.split("|"))
                    if _jaccard(cells, existing_cells) >= 0.8:
                        matched = existing
                        break
                signature_leaves.setdefault(matched or signature, []).append(leaf)
        for _signature, owners in signature_leaves.items():
            unique: list[dict] = []
            for leaf in owners:
                if leaf not in unique:
                    unique.append(leaf)
            for leaf in unique[2:8]:
                hit = _hit(workflow, leaf, "同质表结构已在多个小节复用，建议核查是否重复造表", "保留主题主责章节的表格，其余章节用一句承接并改写为本节执行动作。")
                hit["severity"] = "hint"
                gentle_hits.append(hit)
        paragraphs: list[tuple[dict, str, set[str]]] = []
        for leaf, body in section_bodies:
            for paragraph in _quality_paragraphs(body, min_chars=80)[:20]:
                paragraphs.append((leaf, paragraph, _bigrams(paragraph)))
        flagged: set[tuple[str, str]] = set()
        for left_index in range(len(paragraphs)):
            left_leaf, left_text, left_grams = paragraphs[left_index]
            for right_index in range(left_index + 1, len(paragraphs)):
                right_leaf, right_text, right_grams = paragraphs[right_index]
                if left_leaf is right_leaf or _leaf_key(workflow, left_leaf) == _leaf_key(workflow, right_leaf):
                    continue
                if _jaccard(left_grams, right_grams) >= 0.7:
                    marker = (_leaf_key(workflow, right_leaf), _norm_text(right_text)[:40])
                    if marker not in flagged:
                        flagged.add(marker)
                        hit = _hit(workflow, right_leaf, "跨节高相似段落：与他节表述重复度高", "保留主题主责章节论述，本节改为一句承接并补写本职责独有的执行细节。")
                        hit["severity"] = "hint"
                        gentle_hits.append(hit)
                    break
    hits_by_rule[6].extend(gentle_hits)

    defer = "待生成正文后再检"
    rules = [
        {
            "id": 1, "name": "大纲覆盖与一一响应",
            "passed": not missing and bool(leaves),
            "detail": f"未挂目录条款 {len(missing)} 条" if missing else "挂接完整",
        },
        {
            "id": 2, "name": "评分得分点有实质段落",
            "passed": True if outline_only else not scoring_thin,
            "detail": defer if outline_only else (
                ("薄弱：" + "、".join(scoring_thin[:5])) if scoring_thin else (
                    "无评分叶子" if not scoring else "得分点已写")),
        },
        {
            "id": 3, "name": "结合客户实际",
            "passed": True if outline_only else not (project_touch or verifier_titles),
            "detail": defer if outline_only else (
                ("缺结合：" + "、".join(project_touch[:5])) if project_touch else (
                    ("核验警示：" + "、".join(verifier_titles[:5])) if verifier_titles else "已体现项目结合")),
        },
        {
            "id": 4, "name": "目录层级 1～4 合理",
            "passed": depth_ok and has_l1 and bool(headings),
            "detail": "层级合法" if depth_ok and has_l1 else "层级缺失或越界",
        },
        {
            "id": 5, "name": "开收与图文总结",
            "passed": True if outline_only else (not thin_open_close and not format_titles and not numbering_titles and tables >= max(1, len(leaves) // 4)),
            "detail": defer if outline_only else f"薄弱节 {len(thin_open_close)} · 表格行 {tables}" + (f" · 格式/编号问题 {len(format_titles) + len(numbering_titles)}" if format_titles or numbering_titles else ""),
        },
        {
            "id": 6, "name": "措施可落到招标场景",
            "passed": True if outline_only else not (project_touch or verifier_titles or slogan_titles or metric_titles),
            "detail": defer if outline_only else (
                ("偏套话：" + "、".join(project_touch[:5])) if project_touch else
                (("口号/指标/核验警示：" + "、".join((slogan_titles + metric_titles + verifier_titles)[:5]))
                 if (slogan_titles or metric_titles or verifier_titles) else
                 ("可落地；温和提示 " + str(len(gentle_hits)) + " 条" if gentle_hits else "可落地"))
            ),
        },
        {
            "id": 7, "name": "规范书条款体现",
            "passed": not [row for row in missing if row.get("section_kind") == "spec"],
            "detail": "规范书映射无大面积缺口" if not [row for row in missing if row.get("section_kind") == "spec"] else "规范书条款未进目录",
        },
        {
            "id": 8, "name": "扣住项目核心",
            "passed": True if outline_only else not (commercial_noise or verifier_titles or fake_name_titles or ai_tail_titles or conflict_titles),
            "detail": defer if outline_only else (
                ("商务灌水：" + "、".join(commercial_noise[:5])) if commercial_noise else (
                    ("核验警示：" + "、".join(verifier_titles[:5])) if verifier_titles else "未跑题")),
        },
    ]
    suggestions = {
        1: "逐条核对技术条款、评分点与规范书条款的目录挂载；未挂载项先补目录位置，再生成响应正文。",
        2: "为每个评分点补写对象、动作、资源、频次、量化指标、交付物和验收证据。",
        3: "围绕本项目业主、现场现状、服务边界和验收约束重写；删除外项目实体并统一事实口径。",
        4: "调整目录层级到 1～4 级，保留至少一个一级章节。",
        5: "补齐开篇目标、实施步骤、收尾总结；复杂措施用表格呈现职责、频次、时限和交付物。",
        6: "删除口号化表述，补量化指标和可执行动作；核对跨章节期限、SLA、质保、人数承诺一致。",
        7: "把规范书逐条映射到技术规格响应目录，参数、配置、兼容性与验收指标逐条明示。",
        8: "聚焦本标核心技术要求，剔除商务材料和串标残留，优先处理核验器列出的冲突。",
    }
    missing_hits = [
        {"task_id": "", "outline_number": "", "outline_title": str(row.get("text") or row.get("id") or "")[:80],
         "reason": "技术条款未挂载到目录", "rewrite_hint": "在目录中新增或挂载对应小节，确保每条技术条款有明确响应位置。"}
        for row in missing
    ]
    spec_missing = [row for row in missing if row.get("section_kind") == "spec"]
    spec_hits = [
        {"task_id": "", "outline_number": "", "outline_title": str(row.get("text") or row.get("id") or "")[:80],
         "reason": "规范书条款未进目录", "rewrite_hint": "把规范书条款挂载到技术规格响应小节，并在正文中逐条回应参数。"}
        for row in spec_missing
    ]
    body_pending_rules = {2, 3, 5, 6, 8}
    for rule in rules:
        rid = int(rule["id"])
        pending = outline_only and rid in body_pending_rules
        rule["status"] = "pending" if pending else ("warning" if not rule["passed"] else "passed")
        rule["checked"] = not pending
        rule["suggestion"] = suggestions.get(rid, "")
        hits = hits_by_rule.get(rid) or []
        if rid == 1:
            hits = missing_hits
        elif rid == 7:
            hits = spec_hits
        deduped: list[dict] = []
        seen_hits: set[tuple[str, str, str]] = set()
        for item in hits:
            marker = (str(item.get("task_id") or ""), str(item.get("outline_title") or ""), str(item.get("reason") or ""))
            if marker not in seen_hits:
                seen_hits.add(marker)
                deduped.append(item)
        rule["affected_sections"] = deduped[:20]
    failed = [rule for rule in rules if not rule["passed"]]
    review_titles = sorted({*scoring_thin, *thin_open_close, *project_touch, *commercial_noise, *verifier_titles, *slogan_titles, *metric_titles, *format_titles, *fake_name_titles, *ai_tail_titles, *numbering_titles, *conflict_titles})
    return {
        "rules": rules,
        "passed": not failed,
        "failed_count": len(failed),
        "review_titles": review_titles,
        "warning": ("质量八条未全部通过：" + "；".join(f"{r['id']}.{r['name']}" for r in failed)) if failed else "",
        "total_count": 8,
        "covered_count": sum(1 for rule in rules if rule.get("checked")),
        "passed_count": sum(1 for rule in rules if rule.get("status") == "passed"),
        "warning_count": sum(1 for rule in rules if rule.get("status") == "warning"),
    }


def apply_quality_markers(content: str, review_titles: list[str], outline: dict) -> str:
    """给需核对的叶子节末尾补「需要核对」标记（已有则不重复）。"""
    if not review_titles:
        return content
    wanted = set(review_titles)
    lines = (content or "").splitlines()
    out: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        matched = HEADING.match(line.strip())
        out.append(line)
        index += 1
        if not matched:
            continue
        number, title = matched.group(1), matched.group(2).strip()
        leaf = next((item for item in _leaves(outline) if item.get("title") == title and item.get("number") == number), None)
        body_lines: list[str] = []
        while index < len(lines) and lines[index].strip() not in _markers(outline):
            body_lines.append(lines[index])
            index += 1
        out.extend(body_lines)
        if leaf and title in wanted and "需要核对" not in body_lines:
            out.append("需要核对")
    return "\n".join(out).rstrip() + ("\n" if content else "")

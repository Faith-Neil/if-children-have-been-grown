# 为什么有这个文件：把招标要求整理成技术需求、评分规则、废标三张清单（tender_digest）。
# 它解决什么问题：目录编排、覆盖视图和正文约束共用同一份带编号、可追溯原文的清单。
from __future__ import annotations

import re
from typing import Any

NON_SERVICE_SECTION_KINDS = frozenset({"business", "qualification"})


def scoring_volume_for_row(row: dict) -> str:
    """评分来源三分流读时兼容：scoring_volume 优先，存量行按通用公式/分区语义推断。

    requirements.volume 是投标分册路由（只有 technical/business），不能混入 price；
    这里绝不把它当作评分来源分类，避免价格行因归商务卷而丢失 price 事实。
    """
    explicit = str(row.get("scoring_volume") or "")
    if explicit in {"technical", "business", "price"} and (row.get("section_kind") == "scoring" or row.get("score_item")):
        # 评分行仍要重新识别价格公式，防止存量 technical 遮盖 price。
        from icg.domain.scoring_table import scoring_volume
        inferred = scoring_volume(
            str(row.get("score_item") or row.get("text") or ""), str(row.get("criteria") or ""),
            str(row.get("category") or ""), str((row.get("source") or {}).get("quote") or row.get("text") or ""),
            str(row.get("part_name") or ""),
        )
        return explicit if explicit != "technical" or inferred == "technical" else inferred
    from icg.domain.scoring_table import scoring_volume
    return scoring_volume(
        str(row.get("score_item") or row.get("text") or ""), str(row.get("criteria") or ""),
        str(row.get("category") or ""), str((row.get("source") or {}).get("quote") or row.get("text") or ""),
        str(row.get("part_name") or ""),
    )


def scoring_response_mode(row: dict) -> str:
    explicit = str(row.get("response_mode") or "")
    if explicit in {"narrative", "evidentiary", "hybrid"}:
        return explicit
    from icg.domain.scoring_table import infer_response_mode
    return infer_response_mode(
        str(row.get("score_item") or row.get("text") or ""), str(row.get("criteria") or ""), scoring_volume_for_row(row),
    )


def _rows(workflow: dict) -> list[dict]:
    """可进技术卷三张清单的条款。商务/资格/格式包装条款只留在商务卷或风险提示，
    不得作为技术目录必须挂载的 T/S 输入。清洗分流（ISSUE-060）落盘的
    non_technical / fragment_filtered 同样拦截，审计原因可区分。"""
    from icg.domain.technical_constraint_context import row_is_non_tech
    from icg.domain.technical_clause_cleaning import SCOPE_FRAGMENT, SCOPE_NON_TECHNICAL

    rows = []
    intercepted = []
    files = workflow.get("files") if isinstance(workflow.get("files"), dict) else {}
    for row in (workflow.get("requirements") or {}).values():
        source_file = str((row.get("source") or {}).get("file_id") or row.get("file_id") or "")
        if source_file and isinstance(files.get(source_file), dict) and files[source_file].get("superseded_by"):
            continue  # 旧版废止文件抽出的评分/条款不得重新进入新 digest 与大纲。
        # merged_into 短条款按统一合并契约排除（与 technical_matrix / 目录校验 / 未挂载池同口径）：
        # 被并入的条款由保留它的完整句代表，不再作为独立的目录输入或评分点出现。
        if (not row.get("technical_clause") or row.get("status") == "rejected"
                or row.get("merged_into") or row.get("section_kind") in NON_SERVICE_SECTION_KINDS):
            continue
        if (row.get("section_kind") == "scoring" or row.get("score_item")) and scoring_volume_for_row(row) != "technical":
            intercepted.append({
                "requirement_id": row.get("id"),
                "text": str(row.get("extracted_summary") or row.get("text") or "")[:120],
                "reason": "scoring_volume_" + scoring_volume_for_row(row),
                "category": "scoring_volume",
            })
            continue
        # Devin Review 修复4：整条豁免（未要求驻场不含本条类）派生行不得获得 T/S 编号、
        # 不得进入模型目录规划输入——与 _mountable_clauses 同一豁免口径；矩阵中保留行供审计。
        if row.get("service_conditional_exempted"):
            intercepted.append({
                "requirement_id": row.get("id"),
                "text": str(row.get("extracted_summary") or row.get("text") or "")[:120],
                "reason": "service_conditional_exempted",
                "category": "conditional_exemption",
            })
            continue
        scope = str(row.get("requirement_scope") or "")
        # ISSUE-084 §3.1：评分行的 scoring_volume 是结构证据裁决（分区标签/列语义），
        # 优先级高于关键词清洗——评分标准里 merely 提及「须提供承诺函/盖章」的技术评分行
        # 会被关键词清洗误判 non_technical(commitment)，但承诺函约束已由 remarks_constraints
        # 桥接进 form_requirements，评分行本身仍是技术评分项。fragment（残句）拦截不受影响。
        scoring_structural_technical = bool(
            (row.get("section_kind") == "scoring" or row.get("score_item"))
            and scoring_volume_for_row(row) == "technical"
        )
        if scope in (SCOPE_NON_TECHNICAL, SCOPE_FRAGMENT) and not (scope == SCOPE_NON_TECHNICAL and scoring_structural_technical):
            intercepted.append({
                "requirement_id": row.get("id"),
                "text": str(row.get("extracted_summary") or row.get("text") or "")[:120],
                "reason": "fragment" if scope == SCOPE_FRAGMENT else "non_technical",
                "category": str(row.get("non_tech_category") or ""),
            })
            continue
        if row_is_non_tech(row) and not scoring_structural_technical:
            intercepted.append({
                "requirement_id": row.get("id"),
                "text": str(row.get("extracted_summary") or row.get("text") or "")[:120],
                "reason": "business_or_packaging",
            })
            continue
        rows.append(row)
    if intercepted:
        workflow["business_intercepted_requirements"] = intercepted
    else:
        workflow.pop("business_intercepted_requirements", None)
    return rows


def _page(row: dict) -> int | None:
    source = row.get("source") or {}
    return source.get("page") or row.get("page")


def _file_id(row: dict) -> str:
    return str((row.get("source") or {}).get("file_id") or "")


def _chunk_id(row: dict) -> str:
    return str((row.get("source") or {}).get("chunk_id") or "")


def _quote(row: dict) -> str:
    return str((row.get("source") or {}).get("quote") or row.get("text") or "")[:400]


def triage_rejection_item(item: dict | str) -> str:
    """废标/否决项五类分流：技术红线 / 商务 / 资格 / 格式 / 未分类。

    判定复用 technical_clause_cleaning 的非技术类目与投标人技术义务正则；
    混合句中确有投标人侧可执行技术义务时优先保留为 tech_redline。
    """
    if isinstance(item, dict):
        text = " ".join(str(part or "") for part in (item.get("text"), item.get("quote")))
        explicit = str(item.get("category") or "").strip()
    else:
        text = str(item or "")
        explicit = ""
    if explicit in {"tech_redline", "business", "qualification", "format", "unclassified"}:
        return explicit
    from icg.domain.technical_clause_cleaning import (
        _BIDDER_OBLIGATION,
        _has_executable_technical_obligation,
        _has_technical_obligation,
        non_tech_category,
    )
    if _has_executable_technical_obligation(text) and _BIDDER_OBLIGATION.search(text):
        return "tech_redline"
    category = non_tech_category(text)
    if category == "qualification":
        return "qualification"
    if category in {"format", "format_sample"}:
        return "format"
    if category:
        return "business"
    if _has_technical_obligation(text):
        return "tech_redline"
    # 否决清单的上下文已经表明这是否决/无效后果；服务方案、技术方案、运维保障等
    # 方案类对象即使缺少「投标人须」主语，也仍是技术红线。资格证照门槛则在
    # 非技术规则漏判时兜底归入 qualification，不进入技术大纲。
    if re.search(r"营业执照|资格证|资质证书|认证证书|社保缴纳|纳税证明|审计报告|财务报告", text):
        return "qualification"
    if re.search(r"(?:服务|技术|实施|运维|应急|巡检|保障)(?:方案|措施|计划)|方案.{0,8}(?:投标无效|无效投标|否决|废标)", text):
        return "tech_redline"
    return "unclassified"


def _rejections(workflow: dict) -> list[dict]:
    sidecar = workflow.get("technical_sidecars") or {}
    items = [item for item in sidecar.get("rejection_items") or [] if isinstance(item, dict)]
    seen = {str(item.get("quote") or "").strip() for item in items}
    for line in sidecar.get("rejection_lines") or []:
        text = str(line or "").strip()
        if text and text not in seen:
            seen.add(text)
            items.append({"text": text[:80], "quote": text, "page": None, "file_id": "", "chunk_id": "", "category": ""})
    return items


def parse_score_table_row(row: dict) -> tuple[str, float | None, str]:
    """从 Markdown/管道表格原文回补评分项名称、分值与评分细则。

    真实招标评分表常见形态：`2 | 服务方案，合计30分 …… | 30分 | 100分`。
    模型抽取可能把同一行拆成多个碎片且丢失 score_item/criteria，目录与正文必须
    以表格原文为唯一评分依据，不能让模型自行发明权重或计算系数。
    """
    quote = str((row.get("source") or {}).get("quote") or "")
    cells = [part.strip() for part in quote.split("|") if part.strip()]
    if len(cells) < 3 or not cells[0].strip().isdigit():
        return (str(row.get("score_item") or "").strip(), row.get("score"), str(row.get("criteria") or "").strip())
    body = cells[1]
    score: float | None = None
    import re
    if len(cells) >= 3:
        matched = re.fullmatch(r"(\d+(?:\.\d+)?)\s*分?", cells[-2])
        if matched:
            score = float(matched.group(1))
    # ISSUE-084 终验 P0-3：项名与「合计N分＋明细后缀」拆分统一走 scoring_table 规范器，
    # 拼接格变体与干净标题行得到同一规范项名，双源去重才有共同身份。
    from icg.domain.scoring_table import split_scoring_item_text
    name, detail = split_scoring_item_text(body)
    if not name:
        name = str(row.get("score_item") or "").strip()
    criteria = detail or str(row.get("criteria") or "").strip()
    return name, score if score is not None else row.get("score"), criteria


def recover_scoring_table_rows(workflow: dict) -> list[dict]:
    """从已解析招标文件全文中回补漏抽的评分表整行（ISSUE-076 通用化）。

    旧实现硬编码「方案服务评分表/商务资质评分表」样本标题做段落切片，属单样本过拟合。
    通用口径：只在命中评标/评分章节词（SCORING_SECTION_HINT）的页内，
    回补 `序号 | 内容 | 分值 | 满分` 形态的管道行；另并入列感知解析（scoring_table）
    命中的行。回补行只作为评分清单事实，不伪造 requirement_id。
    """
    recovered: list[dict] = []
    import re
    from icg.domain.scoring_table import SCORING_SECTION_HINT, parse_scoring_tables
    all_pages: list[str] = []
    for file in (workflow.get("files") or {}).values():
        if isinstance(file, dict) and file.get("superseded_by"):
            continue  # 已废止旧版招标文件不得把旧评分项重新灌入新大纲。
        pages = file.get("pages") or []
        for page in pages:
            text = (page.get("text") or "") if isinstance(page, dict) else str(page)
            all_pages.append(text)
            if not SCORING_SECTION_HINT.search(text):
                continue
            for line in text.splitlines():
                if not re.match(r"^\s*\d+\s*\|", line):
                    continue
                fake = {"id": "", "text": line.strip(), "section_kind": "scoring", "source": {"quote": line.strip()}}
                name, score, criteria = parse_score_table_row(fake)
                if name and score is not None:
                    fake.update({"score_item": name, "score": score, "criteria": criteria})
                    volume = scoring_volume_for_row(fake)
                    if volume == "technical":
                        fake["scoring_volume"] = volume
                        fake["response_mode"] = scoring_response_mode(fake)
                        recovered.append(fake)
    # 列感知解析命中的行同样作为回补候选（表头变体/跨页续表形态）。
    # 去重按规范项名键：拼接格变体与干净标题行是同一评分项，不重复回补。
    from icg.domain.scoring_table import scoring_item_key
    table_rows, _audit = parse_scoring_tables(all_pages)
    known = {scoring_item_key(str(row.get("score_item") or "")) for row in recovered}
    for scoring_row in table_rows:
        row_key = scoring_item_key(scoring_row.item)
        if not row_key or row_key in known or scoring_row.volume != "technical":
            continue
        known.add(row_key)
        recovered.append({
            "id": "", "text": scoring_row.item, "section_kind": "scoring",
            "score_item": scoring_row.item, "score": scoring_row.score, "criteria": scoring_row.criteria,
            "scoring_volume": scoring_row.volume, "response_mode": scoring_row.response_mode,
            "parent_summary": scoring_row.parent_summary, "sub_items": scoring_row.sub_items,
            "required_phrases": scoring_row.required_phrases, "remarks_constraints": scoring_row.remarks_constraints,
            "cross_references": scoring_row.cross_references, "evidence_format": scoring_row.evidence_format,
            "grading_rubric": scoring_row.grading_rubric,
            "source": {"quote": scoring_row.quote or scoring_row.item, "page": scoring_row.page},
        })
    return recovered


def is_score_table_row(row: dict) -> bool:
    """只把真正来自评分表的行归入 S 清单。

    真实数据中 `section_kind` 会在评分章节后持续漂移，导致大量技术服务条款被误标 scoring。
    评分表行的硬特征是管道表 `序号 | 评审因素 | 分值 | 满分`，已经抽到明确
    score_item+score，或携带 score_point=True 的无分值业务得分要点。
    """
    quote = str((row.get("source") or {}).get("quote") or "")
    import re
    if re.match(r"^\s*\d+\s*\|.+\|.+\|", quote) and "分" in quote:
        return True
    if row.get("score_point") is True:
        return bool(str(row.get("score_item") or "").strip() and (quote or (row.get("source") or {}).get("page")))
    return bool(str(row.get("score_item") or "").strip() and row.get("score") is not None)


def _valid_score_value(value: Any) -> bool:
    if value in (None, ""):
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def _merge_scoring_group(group: dict, source: dict, quote: str) -> None:
    """同一评分项双源并存时并为一个规范项：空缺互补、细则取更完整者、五件套并集，
    绝不整源丢弃 criteria/points/来源证据（ISSUE-084 终验 P0-3）。"""
    if group.get("score") is None and source.get("score") is not None:
        group["score"] = source.get("score")
    new_criteria = str(source.get("criteria") or "")
    old_criteria = str(group.get("criteria") or "")
    if not old_criteria.strip() and new_criteria.strip():
        group["criteria"] = new_criteria
    elif len(new_criteria) > len(old_criteria) + 40:
        group["criteria"] = new_criteria
    if not str(group.get("quote") or "").strip() and quote.strip():
        group["quote"] = quote
    for pack_key in ("parent_summary", "sub_items", "required_phrases", "remarks_constraints",
                     "cross_references", "evidence_format", "grading_rubric"):
        value = source.get(pack_key)
        if value in (None, "", [], {}):
            continue
        existing = group.get(pack_key)
        if existing in (None, "", [], {}):
            group[pack_key] = value
        elif pack_key == "sub_items" and isinstance(existing, list) and len(value) > len(existing):
            group[pack_key] = value
        elif pack_key in ("required_phrases", "evidence_format") and isinstance(existing, list):
            merged = list(existing)
            for piece in value:
                if piece not in merged:
                    merged.append(piece)
            group[pack_key] = merged
        elif pack_key in ("remarks_constraints", "cross_references") and isinstance(existing, list):
            merged = list(existing)
            for piece in value:
                if piece not in merged:
                    merged.append(piece)
            group[pack_key] = merged


def build_digest(workflow: dict) -> dict[str, Any]:
    """三张清单。编号按出现顺序：T-01、S-01（得分要点 S-01-1）、R-01；要求行回写 digest_id。"""
    from icg.domain.technical_clause_cleaning import clean_technical_requirements
    from icg.domain.scoring_table import canonical_scoring_item, scoring_item_key

    # 清洗分流幂等重跑：残句补全/过滤与非技术标记在进清单前落定（ISSUE-060）。
    clean_technical_requirements(workflow)
    tech: list[dict] = []
    groups: dict[tuple[str, str], dict] = {}
    for row in _rows(workflow):
        if row.get("section_kind") == "scoring" and is_score_table_row(row):
            if row.get("score_point") is True and _valid_score_value(row.get("score")):
                # 带已核验总分的代表行优先于子要点标记；同一行不得既是代表行又是 score_point。
                row["score_point"] = False
            if row.get("score_point") is True:
                # 仅无分值业务要点清除历史污染分值；代表行总分不得清空。
                row["score"] = None
            else:
                parsed_name, parsed_score, parsed_criteria = parse_score_table_row(row)
                if parsed_name and not row.get("score_item"):
                    row["score_item"] = parsed_name
                if parsed_score is not None and row.get("score") is None:
                    row["score"] = parsed_score
                if parsed_criteria and not row.get("criteria"):
                    row["criteria"] = parsed_criteria
            name = str(row.get("score_item") or row.get("text") or "").strip()
            volume = scoring_volume_for_row(row)
            # ISSUE-084 终验 P0-3：分组键用 (volume, 规范项名键)——拼接格变体与干净标题行
            # 归并同一规范项；volume 分卷隔离，技术/商务同名评分项绝不互吞。
            group_key = (volume, scoring_item_key(name))
            group = groups.get(group_key)
            if group is None:
                group = {
                    "id": f"S-{len(groups) + 1:02d}", "item": canonical_scoring_item(name) or name, "score": row.get("score"),
                    "criteria": str(row.get("criteria") or ""), "quote": _quote(row),
                    "volume": volume, "response_mode": scoring_response_mode(row),
                    "page": _page(row), "file_id": _file_id(row), "chunk_id": _chunk_id(row), "points": [],
                }
                groups[group_key] = group
            else:
                _merge_scoring_group(group, row, _quote(row))
            # ISSUE-084 §3.1/§7.1：评分五件套随组落清单——镜像大纲排节、目视锚定与
            # 红线台核验直接消费 tender_digest.scoring[*]；同组多行合并时空缺互补，绝不覆盖。
            for pack_key in ("parent_summary", "sub_items", "required_phrases", "remarks_constraints",
                             "cross_references", "evidence_format", "grading_rubric"):
                value = row.get(pack_key)
                if value not in (None, "", [], {}) and group.get(pack_key) in (None, "", [], {}):
                    group[pack_key] = value
            point_id = f"{group['id']}-{len(group['points']) + 1}"
            group["points"].append({
                "id": point_id, "text": str(row.get("text") or ""), "requirement_id": row["id"],
                "quote": _quote(row), "page": _page(row), "chunk_id": _chunk_id(row),
            })
            row["digest_id"] = point_id
            continue
        digest_id = f"T-{len(tech) + 1:02d}"
        tech.append({
            "id": digest_id, "text": str(row.get("extracted_summary") or row.get("text") or ""),
            "quote": _quote(row), "page": _page(row), "file_id": _file_id(row), "chunk_id": _chunk_id(row),
            "requirement_id": row["id"],
            "star": bool(row.get("star") or row.get("is_rejection_criterion")),
        })
        row["digest_id"] = digest_id
    # 评分表整行回补：抽条器漏掉的评分项仍进入 scoring 清单，保证 30/30/20/20 不缺项。
    # 双源同项（规范键相同）不再复制新组，而是把回补行的细则/五件套并进既有规范项。
    from icg.domain.scoring_table import canonical_scoring_item, scoring_item_key
    for recovered in recover_scoring_table_rows(workflow):
        name = str(recovered.get("score_item") or "")
        if not name:
            continue
        group_key = (scoring_volume_for_row(recovered), scoring_item_key(name))
        existing = groups.get(group_key)
        if existing is not None:
            _merge_scoring_group(existing, recovered, _quote(recovered))
            continue
        group = {
            "id": f"S-{len(groups) + 1:02d}", "item": canonical_scoring_item(name) or name, "score": recovered.get("score"),
            "criteria": str(recovered.get("criteria") or ""), "quote": _quote(recovered),
            "volume": scoring_volume_for_row(recovered), "response_mode": scoring_response_mode(recovered),
            "page": _page(recovered), "file_id": _file_id(recovered), "chunk_id": _chunk_id(recovered), "points": [],
        }
        for pack_key in ("parent_summary", "sub_items", "required_phrases", "remarks_constraints",
                         "cross_references", "evidence_format", "grading_rubric"):
            value = recovered.get(pack_key)
            if value not in (None, "", [], {}):
                group[pack_key] = value
        groups[group_key] = group
    rejection = [
        {
            "id": f"R-{index:02d}", "text": str(item.get("text") or item.get("quote") or "")[:80],
            "quote": str(item.get("quote") or "")[:400], "page": item.get("page"),
            "file_id": str(item.get("file_id") or ""), "chunk_id": str(item.get("chunk_id") or ""),
            "category": item.get("category") or "",
            "triage": triage_rejection_item(item),
        }
        for index, item in enumerate(_rejections(workflow), start=1)
    ]
    used_model = bool((workflow.get("technical_extract_model") or {}).get("used"))
    digest = {
        "source": "model" if used_model else "rule",
        "tech": tech,
        "scoring": list(groups.values()),
        "rejection": rejection,
    }
    workflow["tender_digest"] = digest
    # ISSUE-084 §3.1：评分备注形式约束闭环——S 编号建成后回填 form_requirements.linked_scoring_ids。
    try:
        from icg.domain.form_template_extract import link_scoring_form_ids
        link_scoring_form_ids(workflow)
    except Exception as exc:  # 回填是增量增强不阻塞主链路，但异常必须显式落审计，绝不吞错。
        audit = workflow.setdefault("form_extract_audit", {})
        audit["link_scoring_error"] = f"{type(exc).__name__}: {str(exc).strip()[:160]}"
    return digest


def digest_index(digest: dict) -> dict[str, list[str]]:
    """清单编号 → 要求行 id。S-01 指整项全部得分要点。"""
    index: dict[str, list[str]] = {}
    for item in digest.get("tech") or []:
        index[item["id"]] = [item["requirement_id"]]
    for group in digest.get("scoring") or []:
        index[group["id"]] = [point["requirement_id"] for point in group["points"]]
        for point in group["points"]:
            index[point["id"]] = [point["requirement_id"]]
    return index


def rejection_lines(workflow: dict | None, *, limit: int | None = None, technical_only: bool = True) -> list[str]:
    digest = (workflow or {}).get("tender_digest") or {}
    items = list(digest.get("rejection") or [])
    if technical_only:
        items = [item for item in items if str(item.get("triage") or "unclassified") == "tech_redline"]
    return [
        f"{item['id']} {item['text']}" for item in items[:limit] if item.get("text")
    ]


def scoring_criteria(rows: list[dict]) -> list[str]:
    found: list[str] = []
    for row in rows:
        name = str(row.get("score_item") or "").strip()
        if not name or row.get("section_kind") != "scoring":
            continue
        if row.get("score_point") is True and not _valid_score_value(row.get("score")):
            continue
        score = row.get("score")
        criteria = str(row.get("criteria") or "").strip()
        line = name + (f"（{score:g} 分）" if isinstance(score, (int, float)) else "") + (f"：{criteria[:160]}" if criteria else "")
        if line not in found:
            found.append(line)
    return found

# 为什么有这个文件：维护技术服务方案全书唯一的「全局项目事实表（Global Fact Sheet）」结构化 JSON。
# 它解决什么问题：分段并发写长标书时，前后章节容易出现工期、质保期、SLA、项目经理或投标产品型号口径打架；
# 在解析阶段自动汇总初稿、目录确认阶段供人工核对并冻结快照，作为每一节 Prompt 与后置核验的唯一事实基准。

from __future__ import annotations

import re
from typing import Any

from icg.domain.domain import iso_time

FACT_SHEET_FIELDS = (
    "project_name",
    "client_name",
    "service_period",
    "warranty_period",
    "sla_response",
    "on_site_staff",
    "project_manager",
    "tech_route",
)

# 三层真相源结构化扩展（dict 类型，键值均为短文本）：
# sla_terms —— 合同与 SLA 硬参数分级（如 fault_response=15分钟/onsite_level1=40分钟/fix_level1=24小时/onsite_level2=2小时/dba_service_period=6个月）
# asset_profile —— 甲方真实资产画像（device_inventory/核心系统/数据库分布等，严禁编造）
# scoring_decisions —— 评分加分项决策（月度巡检/延保月数/重保驻场次数等）
FACT_SHEET_DICT_FIELDS = ("sla_terms", "asset_profile", "scoring_decisions")

# 四层结构化扩展（list[dict]）：多服务模块周期、异构资产明细、评分表逐项真实规则。
FACT_SHEET_LIST_FIELDS = ("service_modules", "asset_inventory", "scoring_rules")

# ---- ISSUE-083 PR-2 §5.1：事实来源结构化 ----
# 事实条目支持结构化对象 {"value","source_kind","source_ref","period_type"}；
# 旧字符串形态在读取时一律经 fact_value 包装为 {"value": 旧值, "source_kind": "legacy"}，不做批量库迁移。
FACT_OBJECT_KEYS = ("value", "source_kind", "source_ref", "period_type")
FACT_SOURCE_KINDS = frozenset({"tender_clause", "ledger", "manual", "model_candidate", "scoring_row", "legacy"})
# L2 Prompt 事实块允许的口径来源（§4.3）：评分行与模型候选一律不进入写作 Prompt 事实块。
PROMPT_FACT_SOURCES = frozenset({"tender_clause", "ledger", "manual", "legacy"})
PERIOD_ROLES = frozenset({"service_period", "warranty_period", "warranty_extension", "plan_deadline", "delivery_deadline"})


def fact_value(raw: Any) -> str:
    """结构化事实对象或旧字符串形态的取值读取；dict 取 .value，其余按字符串。"""
    if isinstance(raw, dict):
        return str(raw.get("value") or "").strip()
    return str(raw or "").strip()


def fact_source(raw: Any) -> dict[str, str]:
    """结构化事实对象的来源信息读取；旧字符串包装为 legacy。"""
    if isinstance(raw, dict):
        return {
            "value": str(raw.get("value") or "").strip(),
            "source_kind": str(raw.get("source_kind") or "legacy").strip() or "legacy",
            "source_ref": str(raw.get("source_ref") or "").strip(),
            "period_type": str(raw.get("period_type") or "").strip(),
        }
    text = str(raw or "").strip()
    return {"value": text, "source_kind": "legacy" if text else "", "source_ref": "", "period_type": ""}


def fact_object(value: Any, source_kind: str = "", source_ref: str = "", period_type: str = "") -> dict[str, str]:
    return {
        "value": str(value or "").strip(),
        "source_kind": source_kind if source_kind in FACT_SOURCE_KINDS else (source_kind or "legacy"),
        "source_ref": str(source_ref or "")[:120],
        "period_type": period_type if period_type in PERIOD_ROLES else "",
    }


_SCORING_TABLE_ROW = re.compile(r"^\s*\d+\s*\|.+\|.+\|")
_SCORING_WORDS = re.compile(r"评分|评审因素|评审项|评审标准|分值|满分|得分|评标|打分|加分项")


_PLAIN_NUMBER_CELL = re.compile(r"^\d+(?:\.\d+)?$")
_EXPLICIT_SCORE_SEMANTICS = re.compile(r"\d+(?:\.\d+)?\s*分(?!钟)|满分|得分|分值|权重|占比|加分")


def is_scoring_row_text(text: Any) -> bool:
    """评分表行文本判定：显式分值/权重语义，或「序号列之外还有独立裸数字分值列」的管道行。

    服务时限/技术规范表常见首列也是序号裸数字；仅凭 ≥3 列和首列序号不得判为评分行。
    命中评分表行的文本标记 source_kind=scoring_row，禁止进入事实表取值（§5.1/E4：
    「服务方案 10 分」类评分行绝不能成为 SLA/服务期口径）。
    """
    blob = str(text or "").strip()
    if not blob:
        return False
    if "|" in blob:
        cells = [cell.strip() for cell in blob.strip("|").split("|") if cell.strip()]
        if len(cells) >= 3:
            if any(_EXPLICIT_SCORE_SEMANTICS.search(cell) for cell in cells):
                return True
            numeric_indexes = [index for index, cell in enumerate(cells) if _PLAIN_NUMBER_CELL.fullmatch(cell)]
            descriptive = any(
                not _PLAIN_NUMBER_CELL.fullmatch(cell) and len(re.sub(r"[^一-鿿A-Za-z]", "", cell)) >= 2
                for cell in cells
            )
            # 评分表常见形态：首列序号 + 中/后列独立裸数字分值 + 文本评审要求。
            # 若裸数字只在首列，它只是序号（如服务时限表），绝不构成评分语义。
            if descriptive and any(index > 0 for index in numeric_indexes):
                return True
        if _SCORING_TABLE_ROW.match(blob) and "分" in blob:
            return True
    if _SCORING_WORDS.search(blob) and re.search(r"\d+(?:\.\d+)?\s*分", blob):
        return True
    return False


# 周期语义角色判定（§5.1/S12）：延保、预案/方案期限、交付时限与服务期/质保期分角色，
# 跨角色不得互报冲突。顺序即优先级：延保/期限类先判，普通服务期/质保期兜底。
_PERIOD_ROLE_RULES: tuple[tuple[str, re.Pattern], ...] = (
    ("warranty_extension", re.compile(r"延保|延长(?:的)?(?:质保|保修|维保|服务期)|续保|延续(?:保修|维保)")),
    ("plan_deadline", re.compile(
        r"(?:\d+|[零一二两三四五六七八九十]+)\s*(?:个工作日|工作日|小时|天|日|周|个月|月)\s*内[^。；]{0,24}"
        r"(?:制定|编制|提交|报送|出具|上报|完成)")),
    ("delivery_deadline", re.compile(
        r"(?:交付|到货|供货|上线|开通|部署|割接|验收)[^。；]{0,20}\d+\s*(?:个工作日|工作日|天|日|周|个月|月)"
        r"|\d+\s*(?:个工作日|工作日|天|日|周|个月|月)\s*内[^。；]{0,16}(?:交付|到货|上线|开通|验收)")),
    ("warranty_period", re.compile(r"质保期|保修期|免费维保期|质保|保修")),
    ("service_period", re.compile(r"服务期限|服务期|运维期|维保期|合同期|履约期|工期|项目周期")),
)


def classify_period_role(sentence: Any) -> str:
    """返回时间句的周期语义角色；无时间含义或非周期语境返回空串。"""
    blob = str(sentence or "")
    for role, pattern in _PERIOD_ROLE_RULES:
        if pattern.search(blob):
            return role
    return ""


def _tender_corpus(workflow: dict | None) -> str:
    files = (workflow or {}).get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    parts: list[str] = []
    for record in records or []:
        if not isinstance(record, dict) or record.get("file_role") not in ("tender", "tech_spec"):
            continue
        if record.get("superseded_by"):
            # 终修 #1：已废止（被新版替代）文件不再进入事实表取值语料。
            continue
        for page in record.get("pages") or []:
            parts.append(str(page.get("text") if isinstance(page, dict) else page or ""))
    return "\n".join(parts)


def _traceable_in_corpus(value: str, corpus: str) -> bool:
    """模型候选可溯源判定：值中至少一个连续 ≥8 字片段能在招标原文中找到。"""
    compact_value = re.sub(r"\s+", "", str(value or ""))
    compact_corpus = re.sub(r"\s+", "", str(corpus or ""))
    if len(compact_value) < 8 or not compact_corpus:
        return False
    return any(compact_value[index:index + 8] in compact_corpus for index in range(len(compact_value) - 7))


def _first_nonempty(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _fact_lookup(workflow: dict, keys: tuple[str, ...]) -> str:
    facts = workflow.get("facts") or {}
    items = facts.values() if isinstance(facts, dict) else facts
    for item in items:
        if not isinstance(item, dict) or item.get("status") == "rejected":
            continue
        if str(item.get("key") or "").strip() in keys:
            val = str(item.get("value") or "").strip()
            if val:
                return val
    return ""


def _staff_manager(state: Any, workflow: dict) -> str:
    staff = workflow.get("proposed_staff") or []
    library = getattr(state, "library", {}) if state is not None else {}
    for entry in staff:
        if not isinstance(entry, dict):
            continue
        role = str(entry.get("role") or "")
        if "项目经理" in role or "项目负责人" in role or entry.get("is_key_person"):
            person = library.get(entry.get("person_id") or "") or {}
            name = str(person.get("name") or entry.get("name") or "").strip()
            if name:
                return name
    return ""


def _clean_list_rows(raw: Any) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    if not isinstance(raw, list):
        return rows
    for item in raw[:80]:
        if not isinstance(item, dict):
            continue
        clean = {
            str(key)[:60]: str(value)[:240]
            for key, value in item.items()
            if str(key).strip() and str(value).strip()
        }
        if clean:
            rows.append(clean)
    return rows


def build_global_fact_sheet(state: Any, project_id: str, workflow: dict) -> dict[str, Any]:
    """汇总当前项目的全局事实表：人工保存字段优先，其余从模型读标事实、通用事实与拟派团队自动补齐。"""
    stored = dict(workflow.get("global_fact_sheet") or {})
    tech_facts = workflow.get("technical_facts") or {}
    promises = workflow.get("technical_promises") or {}
    project = (getattr(state, "projects", {}) or {}).get(project_id)
    project_title = getattr(project, "name", "") if project is not None else ""
    # ISSUE-083 PR-2 §5.1：来源级审计——评分行命中只进审计，不进取值。
    fact_audit = workflow.setdefault("fact_source_audit", [])
    rejected_scoring: list[str] = []

    def _reject_scoring(label: str, text: str) -> None:
        clip = str(text or "")[:80]
        item = {"field": label, "rejected": clip, "reason": "scoring_row"}
        if item not in rejected_scoring:
            rejected_scoring.append(item)
        if clip and clip not in [str(x.get("rejected") or "") for x in fact_audit[-40:]]:
            fact_audit.append({"kind": "scoring_row", "field": label, "text": clip})

    auto_models: list[str] = []
    for raw in tech_facts.get("目标型号") or []:
        clean = str(raw or "").strip()
        if clean and clean not in auto_models:
            auto_models.append(clean)

    has_custom_models = "target_models" in stored and isinstance(stored.get("target_models"), list)
    target_models = [
        str(m).strip() for m in (stored.get("target_models") if has_custom_models else auto_models) if str(m).strip()
    ]

    from icg.domain.technical_fact_prefill import extract_service_profile, extract_tech_stack
    from icg.domain.technical_model_extract import _meaningful

    prefill = extract_service_profile(workflow)
    # ISSUE-076：角色锚定身份优先——technical_identity 按业主/代理标签与句式锚定打分，
    # 不再可能被公告首页先出现的招标代理机构锁死。模型 who 候选仅在无锚定结果且
    # 不命中强代理特征时兜底；项目理解（模型 what）命中代理服务费特征时禁用。
    from icg.domain.tender_identity import AGENCY_STRONG, PROJECT_VALUE_BAD, identity_warnings
    identity = workflow.get("technical_identity") or {}
    identity_client = str(identity.get("client_name") or "").strip()
    identity_project = str(identity.get("project_name") or "").strip()
    model_who_fallback = ""
    for candidate in list(tech_facts.get("客户名候选") or []):
        clean = str(candidate or "").strip()
        if clean and not AGENCY_STRONG.search(clean):
            model_who_fallback = clean
            break
    # 旧缓存兼容：ISSUE-076 前解析落盘的「客户名」未做角色复核，仅在非强代理特征时兜底。
    legacy_client = str(tech_facts.get("客户名") or "").strip()
    if legacy_client and AGENCY_STRONG.search(legacy_client):
        legacy_client = ""
    project_understanding = str(tech_facts.get("项目理解") or "").strip()
    if project_understanding and PROJECT_VALUE_BAD.search(project_understanding):
        project_understanding = ""
    auto_values = {
        "project_name": _first_nonempty(
            identity_project,
            _fact_lookup(workflow, ("项目名称", "采购项目名称", "招标项目名称", "project_name")),
            project_understanding,
            project_title,
        ),
        "client_name": _first_nonempty(
            identity_client,
            model_who_fallback,
            legacy_client,
            _fact_lookup(workflow, ("采购人", "招标人", "业主", "采购单位", "客户名称", "customer_name")),
        ),
        "service_period": _first_nonempty(
            tech_facts.get("服务期"),
            _fact_lookup(workflow, ("服务期", "工期", "维保期", "服务期限", "交付期")),
        ),
        "warranty_period": _first_nonempty(
            tech_facts.get("质保期"),
            _fact_lookup(workflow, ("质保期", "免费维保期", "保修期")),
        ),
        "on_site_staff": _first_nonempty(
            tech_facts.get("驻场要求"),
            _fact_lookup(workflow, ("驻场人数", "驻场要求", "驻场服务")),
            prefill.get("service_mode_snippets"),
        ),
        "project_manager": _first_nonempty(
            _staff_manager(state, workflow),
            tech_facts.get("团队要求"),
        ),
        "tech_route": "、".join(extract_tech_stack(workflow)),
    }
    # ISSUE-083 PR-2 §5.1/S6：SLA 严格按来源优先级取值——
    # metric_slots.sla_slots（招标原句级解析）→ 冻结账本 → 人工 → 过评分行过滤且原文
    # 可溯源 ≥8 字的模型候选；评分表行永远不得成为 SLA 口径。
    corpus = _tender_corpus(workflow)

    def _sla_auto() -> tuple[str, str, str]:
        sentences = [
            str(item or "").strip()
            for item in list(prefill.get("sla_sentences") or [])
            if str(item or "").strip()
        ]
        try:
            from icg.domain.metric_slots import sla_slots
            slot_sentences = [sentence for sentence in sentences if sla_slots(sentence)]
        except Exception:
            slot_sentences = []
        # 终修 #1：先在整列表上剔除评分行/评分加分条件，再取前 3 句拼接——
        # 严禁在跳过评分行后仍拼接未过滤原列表的 [:3]。
        obligation_sentences: list[str] = []
        for sentence in slot_sentences:
            if is_scoring_row_text(sentence):
                _reject_scoring("sla_response", sentence)
                continue
            obligation_sentences.append(sentence)
        if obligation_sentences:
            return "；".join(obligation_sentences[:3])[:300], "tender_clause", "tender_pages"
        ledger = (workflow.get("technical_facts") or {}).get("commitment_ledger") or {}
        sla_values: list[str] = []
        for entry in ledger.get("entries") or []:
            if not isinstance(entry, dict) or not str(entry.get("commitment_key") or "").startswith("sla"):
                continue
            value = str(entry.get("frozen_value") or (entry.get("tender_baseline") or {}).get("value") or "").strip()
            if value and value not in sla_values:
                sla_values.append(value)
        if sla_values:
            return "；".join(sla_values[:3])[:300], "ledger", "commitment_ledger"
        for candidate in (
            tech_facts.get("响应时限"),
            promises.get("响应时限"),
            _fact_lookup(workflow, ("响应时限", "故障响应", "服务响应")),
        ):
            text = str(candidate or "").strip()
            if not text:
                continue
            if is_scoring_row_text(text):
                _reject_scoring("sla_response", text)
                continue
            if _traceable_in_corpus(text, corpus):
                return text[:300], "model_candidate", "model_extract"
        prefill_sla = str(prefill.get("sla_response") or "").strip()
        if prefill_sla and not is_scoring_row_text(prefill_sla):
            return prefill_sla[:300], "tender_clause", "tender_pages"
        return "", "", ""

    _PERIOD_FIELD = {"service_period": "service_period", "warranty_period": "warranty_period"}
    auto_sla, sla_kind, sla_ref = _sla_auto()
    auto_objects: dict[str, dict[str, str]] = {}
    for key, value in auto_values.items():
        if not _meaningful(value):
            continue
        if is_scoring_row_text(value):
            _reject_scoring(key, value)
            continue
        kind = "model_candidate" if str(value) == str(tech_facts.get(key) or "") or (
            key == "service_period" and str(value) == str(tech_facts.get("服务期") or "")
        ) else "tender_clause"
        auto_objects[key] = fact_object(value, kind, "auto_extract", _PERIOD_FIELD.get(key, ""))
    if auto_sla:
        auto_objects["sla_response"] = fact_object(auto_sla, sla_kind, sla_ref)

    sheet: dict[str, Any] = {}
    fact_sources: dict[str, dict[str, str]] = {}
    for key in FACT_SHEET_FIELDS:
        manual_obj = fact_source(stored.get(key)) if key in stored and stored[key] is not None else {}
        manual = str(manual_obj.get("value") or "").strip()
        if manual and is_scoring_row_text(manual):
            _reject_scoring(key, manual)
            manual = ""
        chosen: dict[str, str] = {}
        if manual:
            chosen = fact_object(
                manual,
                manual_obj.get("source_kind") if manual_obj.get("source_kind") in FACT_SOURCE_KINDS and manual_obj.get("source_kind") != "scoring_row" else "manual",
                manual_obj.get("source_ref") or "manual",
                manual_obj.get("period_type") or _PERIOD_FIELD.get(key, ""),
            )
        elif auto_objects.get(key, {}).get("value"):
            chosen = auto_objects[key]
        if chosen.get("value"):
            # 事实值保持标量兼容全部存量消费者；结构化来源进 fact_sources 平行映射。
            sheet[key] = chosen["value"]
            fact_sources[key] = chosen
        else:
            sheet[key] = ""
    if fact_sources:
        sheet["fact_sources"] = fact_sources
    sheet["target_models"] = target_models
    for field in FACT_SHEET_DICT_FIELDS:
        raw = stored.get(field)
        if isinstance(raw, dict):
            clean = {str(k)[:60]: str(val)[:160] for k, val in raw.items() if str(k).strip() and str(val).strip()}
            if clean:
                sheet[field] = clean
    # ISSUE-069：业务系统介绍自动并入资产画像（人工已填键优先），保证 overview 节稳定拿到
    # 在途系统/跟踪平台等甲方真实系统概况；抽不到就留空，严禁编造。
    try:
        from icg.domain.technical_fact_prefill import extract_business_systems
        biz = extract_business_systems(workflow)
    except Exception:
        biz = {}
    auto_asset: dict[str, str] = {}
    if biz.get("systems"):
        auto_asset["业务系统"] = "、".join(str(x) for x in list(biz.get("systems") or [])[:8])[:160]
    if biz.get("quantifiers"):
        auto_asset["量化指标"] = "、".join(str(x) for x in list(biz.get("quantifiers") or [])[:8])[:160]
    if auto_asset:
        existing = dict(sheet.get("asset_profile") or {})
        merged = dict(auto_asset)
        merged.update(existing)  # 人工/已存键优先
        sheet["asset_profile"] = merged
    for field in FACT_SHEET_LIST_FIELDS:
        rows = _clean_list_rows(stored.get(field))
        if rows:
            sheet[field] = rows
    snapshot = workflow.get("global_fact_sheet_snapshot")
    sheet["frozen_at"] = snapshot.get("frozen_at") if isinstance(snapshot, dict) else None
    # ISSUE-076：身份派生只读字段——代理机构名与人工复核警示随事实表上浮前端，
    # 不进 update_global_fact_sheet 人工白名单（不可手工编辑，由解析驱动刷新）。
    sheet["agency_name"] = str(identity.get("agency_name") or "").strip()
    warnings = identity_warnings(fact_value(sheet.get("client_name")), fact_value(sheet.get("project_name")), identity)
    sheet["identity_warnings"] = warnings
    # ISSUE-076 T04：SLA 槽位为只读派生视图，供核验器、账本与前端展示统一消费；
    # 不进人工更新白名单，避免手工篡改后与招标原文口径脱节。
    try:
        from icg.domain.metric_slots import cadence_slots, headcount_slots, sla_slots
        source_sentences = {str(item or "").strip() for item in list(prefill.get("sla_sentences") or []) if str(item or "").strip()}
        sla_sources: list[str] = []
        for item in list(prefill.get("sla_sentences") or []) + [fact_value(sheet.get("sla_response"))]:
            text = str(item or "").strip()
            if text and text not in sla_sources:
                sla_sources.append(text)
        for value in (sheet.get("sla_terms") or {}).values():
            text = str(value or "").strip()
            if text and text not in sla_sources:
                sla_sources.append(text)
        source_slots = sla_slots("。".join(item for item in sla_sources if item in source_sentences), source_context=True)
        other_slots = sla_slots("。".join(item for item in sla_sources if item not in source_sentences))
        # A fact-sheet summary can repeat a source clause, stripped of its context.
        # Preserve the source-derived scope and avoid duplicating its partial shadow.
        identities = {(slot.dimension, slot.value.low, slot.value.high, slot.value.unit) for slot in source_slots if slot.severity != "unknown"}
        other_slots = [slot for slot in other_slots if slot.severity != "unknown" or (slot.dimension, slot.value.low, slot.value.high, slot.value.unit) not in identities]
        slots = source_slots + other_slots + headcount_slots(fact_value(sheet.get("on_site_staff"))) + cadence_slots("；".join(str(x) for x in (sheet.get("scoring_decisions") or {}).values()))
        sheet["sla_slots"] = [
            {
                "kind": slot.kind, "dimension": slot.dimension, "severity": slot.severity,
                "scope": slot.scope, "direction": slot.normalized_direction(), "raw": slot.quote,
                "value": {"low": slot.value.low, "high": slot.value.high, "unit": slot.value.unit, "raw": slot.value.raw},
            }
            for slot in slots
        ]
    except Exception:
        sheet["sla_slots"] = []
    ledger = (workflow.get("technical_facts") or {}).get("commitment_ledger")
    if isinstance(ledger, dict) and ledger.get("entries"):
        sheet["commitment_ledger"] = {"entries": list(ledger.get("entries") or []), "frozen_at": ledger.get("frozen_at"), "version": ledger.get("version")}
    return sheet



def update_global_fact_sheet(state: Any, project_id: str, workflow: dict, patch: dict[str, Any]) -> dict[str, Any]:
    """保存人工核对/修改后的全局项目事实表。修改后若与已冻结快照不同，标记快照更新。"""
    current = dict(workflow.get("global_fact_sheet") or {})
    period_field = {"service_period": "service_period", "warranty_period": "warranty_period"}
    for key in FACT_SHEET_FIELDS:
        if key in patch and patch[key] is not None:
            incoming = patch[key]
            if isinstance(incoming, dict):
                # 结构化对象 PATCH（§5.1）：显式来源保留，未标来源按人工。
                src = fact_source(incoming)
                kind = src.get("source_kind") or "manual"
                current[key] = {
                    "value": src["value"][:300],
                    "source_kind": kind if kind in FACT_SOURCE_KINDS and kind != "scoring_row" else "manual",
                    "source_ref": src.get("source_ref") or "manual",
                    "period_type": src.get("period_type") or period_field.get(key, ""),
                }
            else:
                previous = fact_source(current.get(key))
                current[key] = {
                    "value": str(incoming).strip()[:300],
                    "source_kind": "manual",
                    "source_ref": "manual",
                    "period_type": previous.get("period_type") or period_field.get(key, ""),
                }
    if "target_models" in patch and patch["target_models"] is not None:
        raw_models = patch["target_models"]
        if isinstance(raw_models, str):
            items = [part.strip() for part in raw_models.replace("，", ",").split(",")]
        elif isinstance(raw_models, list):
            items = [str(part).strip() for part in raw_models]
        else:
            items = []
        current["target_models"] = [item[:120] for item in items if item][:30]
    for field in FACT_SHEET_DICT_FIELDS:
        if field in patch and isinstance(patch[field], dict):
            current[field] = {
                str(k)[:60]: str(val)[:160]
                for k, val in patch[field].items()
                if str(k).strip() and str(val).strip()
            }
    for field in FACT_SHEET_LIST_FIELDS:
        if field in patch and patch[field] is not None:
            current[field] = _clean_list_rows(patch[field])
    workflow["global_fact_sheet"] = current
    # 目录确认后的冻结快照不是永久缓存：人工更新事实表时必须同步刷新，
    # 否则后续分节生成会继续读取旧快照，结构化 service_modules/scoring_rules 无法注入。
    if isinstance(workflow.get("global_fact_sheet_snapshot"), dict):
        workflow["global_fact_sheet_snapshot"].update(current)
        # 快照的 fact_sources 平行映射必须同步人工修订，否则槽位/账本来源会
        # 盖过人工值，prompt_fact_sheet_json 读到旧口径。
        snap_sources = workflow["global_fact_sheet_snapshot"].get("fact_sources")
        if isinstance(snap_sources, dict):
            for key in FACT_SHEET_FIELDS:
                if key in patch and patch[key] is not None and isinstance(current.get(key), dict):
                    snap_sources[key] = dict(current[key])
    workflow.pop("technical_verify", None)
    workflow.pop("technical_deviation_llm_cache", None)
    for task in (workflow.get("response_tasks") or {}).values():
        if isinstance(task, dict):
            task.pop("verify_body_hash", None)
    return build_global_fact_sheet(state, project_id, workflow)


def freeze_global_fact_sheet(state: Any, project_id: str, workflow: dict, *, now: float) -> dict[str, Any]:
    """目录确认时冻结一份全书事实基准快照，供分节生成与后置一致性核验读取。"""
    sheet = build_global_fact_sheet(state, project_id, workflow)
    stamped = iso_time(now)
    snapshot = {**sheet, "frozen_at": stamped}
    workflow["global_fact_sheet_snapshot"] = snapshot
    return snapshot


def prompt_fact_sheet_json(workflow: dict | None, *, state: Any = None, project_id: str = "") -> dict[str, Any]:
    """返回注入单节生成 Prompt 的精简全局事实字典（优先用确认冻结快照，去掉空值与内部时间戳）。"""
    wf = workflow or {}
    raw = wf.get("global_fact_sheet_snapshot")
    if not isinstance(raw, dict):
        raw = build_global_fact_sheet(state, project_id, wf)
    out: dict[str, Any] = {}
    live: dict[str, Any] = {}
    fact_meta: dict[str, dict[str, str]] = {}
    raw_sources = raw.get("fact_sources") if isinstance(raw.get("fact_sources"), dict) else {}
    for key in FACT_SHEET_FIELDS:
        source = fact_source(raw_sources.get(key) or raw.get(key))
        val = str(source.get("value") or "").strip()
        if key in ("tech_route", "sla_response", "on_site_staff"):
            from icg.domain.technical_model_extract import _meaningful
            if not _meaningful(val):
                if not live:
                    live = build_global_fact_sheet(state, project_id, wf)
                val = fact_value(live.get(key))
                live_sources = live.get("fact_sources") if isinstance(live.get("fact_sources"), dict) else {}
                source = fact_source(live_sources.get(key) or live.get(key))
        if val:
            out[key] = val
            fact_meta[key] = {k: source.get(k) or "" for k in ("source_kind", "source_ref", "period_type")}
    if fact_meta:
        out["fact_meta"] = fact_meta
    models = [str(m).strip() for m in (raw.get("target_models") or []) if str(m).strip()]
    if models:
        out["target_models"] = models
    for field in FACT_SHEET_DICT_FIELDS:
        raw_dict = raw.get(field)
        if isinstance(raw_dict, dict) and raw_dict:
            out[field] = dict(raw_dict)
    for field in FACT_SHEET_LIST_FIELDS:
        rows = _clean_list_rows(raw.get(field))
        if rows:
            out[field] = rows
    if isinstance(raw.get("sla_slots"), list) and raw.get("sla_slots"):
        out["sla_slots"] = list(raw.get("sla_slots") or [])
    # commitment_ledger 是写前动态冻结账本，不沿用 global_fact_sheet_snapshot 的旧副本；
    # 其余事实字段仍保持确认快照语义。人工改表后重新冻结的值必须立即进入 Prompt。
    ledger = (wf.get("technical_facts") or {}).get("commitment_ledger")
    if isinstance(ledger, dict) and ledger.get("entries"):
        out["commitment_ledger"] = {"entries": list(ledger.get("entries") or []), "frozen_at": ledger.get("frozen_at"), "version": ledger.get("version")}
    from datetime import datetime
    # 生成期当前年份是反过时日程硬约束：2026 年项目不得排 2024/2025 重保计划。
    out["current_year"] = str(datetime.now().year)
    return out

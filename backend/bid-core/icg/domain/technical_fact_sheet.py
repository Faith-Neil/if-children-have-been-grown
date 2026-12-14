# 为什么有这个文件：维护技术服务方案全书唯一的「全局项目事实表（Global Fact Sheet）」结构化 JSON。
# 它解决什么问题：分段并发写长标书时，前后章节容易出现工期、质保期、SLA、项目经理或投标产品型号口径打架；
# 在解析阶段自动汇总初稿、目录确认阶段供人工核对并冻结快照，作为每一节 Prompt 与后置核验的唯一事实基准。

from __future__ import annotations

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

    def _first_meaningful_nonempty(*values: Any) -> str:
        for value in values:
            text = str(value or "").strip()
            if text and _meaningful(text):
                return text
        return ""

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
        "sla_response": _first_meaningful_nonempty(
            tech_facts.get("响应时限"),
            promises.get("响应时限"),
            _fact_lookup(workflow, ("响应时限", "故障响应", "服务响应")),
            prefill.get("sla_response"),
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

    sheet: dict[str, Any] = {}
    for key in FACT_SHEET_FIELDS:
        manual = str(stored.get(key) or "").strip() if key in stored and stored[key] is not None else ""
        auto = auto_values[key] if _meaningful(auto_values[key]) else ""
        sheet[key] = manual or auto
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
    warnings = identity_warnings(sheet.get("client_name") or "", sheet.get("project_name") or "", identity)
    sheet["identity_warnings"] = warnings
    # ISSUE-076 T04：SLA 槽位为只读派生视图，供核验器、账本与前端展示统一消费；
    # 不进人工更新白名单，避免手工篡改后与招标原文口径脱节。
    try:
        from icg.domain.metric_slots import cadence_slots, headcount_slots, sla_slots
        sla_sources: list[str] = []
        for item in list(prefill.get("sla_sentences") or []) + [sheet.get("sla_response") or ""]:
            text = str(item or "").strip()
            if text and text not in sla_sources:
                sla_sources.append(text)
        for value in (sheet.get("sla_terms") or {}).values():
            text = str(value or "").strip()
            if text and text not in sla_sources:
                sla_sources.append(text)
        slots = sla_slots("。".join(sla_sources)) + headcount_slots(sheet.get("on_site_staff") or "") + cadence_slots("；".join(str(x) for x in (sheet.get("scoring_decisions") or {}).values()))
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
    for key in FACT_SHEET_FIELDS:
        if key in patch and patch[key] is not None:
            current[key] = str(patch[key]).strip()[:300]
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
    for key in FACT_SHEET_FIELDS:
        val = str(raw.get(key) or "").strip()
        if key in ("tech_route", "sla_response", "on_site_staff"):
            from icg.domain.technical_model_extract import _meaningful
            if not _meaningful(val):
                if not live:
                    live = build_global_fact_sheet(state, project_id, wf)
                val = str(live.get(key) or "").strip()
        if val:
            out[key] = val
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

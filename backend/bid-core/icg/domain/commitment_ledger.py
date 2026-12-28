# 为什么有这个文件：把招标硬指标、矩阵历史证据与人工事实表冻结成全书唯一承诺账本。
# 它解决什么问题：各章节不得各自发明 SLA、人数、频次、质保或交付口径；证据缺失显式进入人工补录闭环。

from __future__ import annotations

import hashlib
import re
from typing import Any

from icg.domain.domain import DomainError, iso_time

# ISSUE-083 PR-2 §5.3：承诺分级 T0～T3。
# T0 招标强制 / T1 已登记可承诺 / T2 增值承诺（未拍板写 [待商务确认]，拍板转 T1）/
# T3 法律资金类（模型不得生成，正文出现即阻断，只允许来自招标原文）。
COMMITMENT_TIERS = frozenset({"T0", "T1", "T2", "T3"})


def _entry_tier(category: str, stance: str, manual: str, baseline: str) -> str:
    """冻结条目自动分级：招标硬要求 T0；已登记（人工/可追溯历史）T1；
    超出招标的让利类承诺 T2；T3 永不自动产生（法律措辞只允许来自招标原文）。"""
    if stance == "exceed" and not manual:
        return "T2"
    if manual:
        return "T1"
    if category == "redline" or stance in ("comply", "missing_evidence"):
        return "T0"
    return "T1"

_PRIVATE_FACT = re.compile(r"姓名|履历|简历|业绩|合同|证书|资质|案例|社保|职称|项目经理|负责人|原厂授权|自研平台|认证资质")
_NUMERIC = re.compile(r"\d+(?:\.\d+)?\s*(?:分钟|小时|天|日|周|个月|月|年|人|名|次|台|套|%|％)")
# 量化门槛判定：sla/headcount/frequency 类目必须有明确数字阈值或周期量级才成立，
# 否则「数据备份与恢复检测」「提供运维技术培训」这类普通功能/伴随服务条款会被误归。
_QUANTIFIED = re.compile(
    r"\d+(?:\.\d+)?\s*(?:分钟|小时|天|日|周|个月|月|年|人|名|次|台|套|%|％)"
    r"|7\s*[×xX\*]\s*24|24\s*小时|每(?:日|天|周|月|季度|半年|年|满)"
)
# 招标原文留空/待填的量化指标（如「不少于（　）人」「__名」）：企业档案缺失时必须
# 标 missing_evidence，防止模型跨章各自编造人数或 SLA。
_BLANK_QUANTITY = re.compile(r"[（(][\s　_＿—-]*[)）]\s*(?:人|名|分钟|小时|天|日|个月|月|年)|_＿—{2,}\s*(?:人|名|分钟|小时|天|日|年)|不少于[\s　_＿]{1,4}(?:人|名)")


def _compact(text: Any) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _classification(text: str, row: dict) -> tuple[str, str]:
    blob = _compact(text)
    if row.get("is_rejection_criterion") or str(row.get("importance") or "").lower() in ("star", "disqualification") or row.get("star"):
        return "redline", "redline." + _digest(blob)
    quantified = bool(_QUANTIFIED.search(blob) or _BLANK_QUANTITY.search(blob))
    if quantified and re.search(r"严重|重大|一级|紧急", blob) and re.search(r"恢复|修复|排除故障", blob):
        return "sla", "sla.recovery.severe"
    if quantified and re.search(r"恢复|修复|排除故障", blob):
        return "sla", "sla.recovery.general"
    if quantified and re.search(r"到场|到达现场|现场到达|抵达现场", blob):
        return "sla", "sla.arrival"
    if quantified and re.search(r"响应|应答|受理", blob) and re.search(r"分钟|小时|7×24|24小时", blob):
        return "sla", "sla.response"
    if re.search(r"驻场", blob) and (re.search(r"人数|\d+\s*(?:人|名)", blob) or _BLANK_QUANTITY.search(blob)):
        return "headcount", "headcount.onsite"
    if quantified and re.search(r"团队|人员|人数|\d+\s*(?:人|名)", blob) and not _PRIVATE_FACT.search(blob):
        return "headcount", "headcount.total"
    if quantified and re.search(r"巡检|巡查", blob) and re.search(r"每|频次|次", blob):
        return "frequency", "frequency.inspection"
    if quantified and re.search(r"备份", blob) and re.search(r"每|频次|次", blob):
        return "frequency", "frequency.backup"
    if quantified and re.search(r"演练|演习", blob) and re.search(r"每|频次|次", blob):
        return "frequency", "frequency.drill"
    if re.search(r"质保|保修|维保期|免费保修", blob):
        return "warranty", "warranty.period"
    if re.search(r"服务期|工期|履约期|合同期", blob):
        return "technical_spec", "service_duration." + _digest(blob)
    if re.search(r"交付|完工|供货|上线|验收", blob) and re.search(r"日内|天内|月内|期限|工期", blob):
        return "deliverable", "delivery_deadline." + _digest(blob)
    if _PRIVATE_FACT.search(blob):
        return "qualification_or_case", "qualification_or_case." + _digest(blob)
    if re.search(r"报告|方案|文档|成果|台账|记录|手册", blob):
        return "deliverable", "deliverable." + _digest(blob)
    return "technical_spec", "technical_spec." + _digest(blob)


def _baseline(text: str) -> str:
    compact = re.sub(r"\s+", "", str(text or "")).strip("。；;，,")
    match = _NUMERIC.search(compact)
    if match:
        start = max(0, match.start() - 12)
        end = min(len(compact), match.end() + 8)
        return compact[start:end][:120]
    return compact[:120]


def _sla_slot_payloads(*texts: str) -> list[dict[str, Any]]:
    """冻结时从源句完整上下文派生 SLA 槽位；严重度不能只靠截断 baseline 重新猜。"""
    try:
        from icg.domain.metric_slots import prefer_specific_severity, sla_slots
    except Exception:
        return []
    slots = []
    for text in texts:
        slots.extend(sla_slots(str(text or "")))
    return [
        {
            "kind": slot.kind,
            "dimension": slot.dimension,
            "severity": slot.severity,
            "scope": slot.scope,
            "direction": slot.normalized_direction(),
            "raw": slot.quote,
            "value": {"low": slot.value.low, "high": slot.value.high, "unit": slot.value.unit, "raw": slot.value.raw},
        }
        for slot in prefer_specific_severity(slots)
    ]


def _manual_value(family: str, key: str, sheet: dict) -> str:
    from icg.domain.technical_fact_sheet import fact_source
    sources = sheet.get("fact_sources") or {}

    def confirmed(field: str, raw: Any) -> str:
        fact = fact_source(sources.get(field) or raw)
        return str(fact.get("value") or "") if fact.get("source_kind") in ("manual", "legacy") else ""

    scalars = {"sla.response": "sla_response", "warranty.period": "warranty_period"}
    if key in scalars and confirmed(scalars[key], sheet.get(scalars[key])):
        return confirmed(scalars[key], sheet.get(scalars[key]))
    if key == "service_duration" or key.startswith("service_duration."):
        if confirmed("service_period", sheet.get("service_period")):
            return confirmed("service_period", sheet.get("service_period"))
    if key == "headcount.onsite" and confirmed("on_site_staff", sheet.get("on_site_staff")):
        return confirmed("on_site_staff", sheet.get("on_site_staff"))
    terms = sheet.get("sla_terms") if isinstance(sheet.get("sla_terms"), dict) else {}
    return confirmed(key, terms.get(key))



def _history_exceeds(baseline: str, quote: str) -> bool:
    """只在可比较指标槽严格更优时采纳历史正偏离；不可比一律 comply。"""
    if not baseline or not quote:
        return False
    try:
        from icg.domain.metric_slots import compare, sla_slots
    except Exception:
        return False
    base_slots = sla_slots(baseline)
    history_slots = sla_slots(quote)
    if not base_slots or not history_slots:
        return False
    for base in base_slots:
        candidates = [slot for slot in history_slots if slot.dimension == base.dimension]
        if not candidates or not any(compare(base, slot) == "stricter" for slot in candidates):
            return False
    return True


def _owner_chapter(workflow: dict, rid: str) -> str:
    """归属落到实际生成节（叶子任务 ID 优先）；堆在父级章 ID 会让全章每节都拿到同一份承诺列表。"""
    for task in (workflow.get("response_tasks") or {}).values():
        if not isinstance(task, dict) or rid not in [str(x) for x in (task.get("requirement_ids") or [])]:
            continue
        return str(task.get("task_id") or task.get("outline_number") or task.get("chapter_id") or "")
    outline = workflow.get("technical_outline") or {}
    for heading in outline.get("headings") or []:
        if rid in [str(x) for x in (heading.get("requirement_ids") or [])]:
            return str(heading.get("task_id") or heading.get("number") or heading.get("chapter_id") or "")
    return ""


def _company_evidence(workflow: dict, sheet: dict, text: str, *, row: dict | None = None,
                      materials: Any = None) -> bool:
    """Only registered enterprise records or validated, requirement-bound evidence support a qualification."""
    from icg.domain.evidence_gate import _cert_token_set, _external_org_holder
    linked_ids = {str(item) for item in ((row or {}).get("evidence_ids") or [])}
    material_items = getattr(materials, "material_items", []) or []
    company_aliases = getattr(materials, "company_aliases", []) or []
    blob = _compact(text)
    groups = []
    if re.search(r"项目经理|负责人|人员|团队|姓名|履历|社保", blob):
        groups.append((("staff_registry", "proposed_staff"), r"项目经理|负责人|人员|团队|姓名|履历|社保|工程师", False))
    if re.search(r"业绩|合同|案例", blob):
        groups.append((("case_registry",), r"业绩|合同|案例|实施项目", False))
    if re.search(r"证书|资质|职称|认证|授权", blob):
        groups.append((("certificate_library",), r"证书|资质|职称|认证|授权", True))
    if not groups:
        return False

    def records(value):
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
        if isinstance(value, dict):
            return [value] if any(k in value for k in ("name", "title", "content", "value", "key")) else [x for x in value.values() if isinstance(x, dict)]
        return []

    for keys, pattern, cert in groups:
        candidates = [item for k in keys for item in records(workflow.get(k))]
        candidates.extend(item for item in records(workflow.get("facts")) if item.get("status") == "confirmed" and item.get("source_kind") in ("manual", "company_profile", "enterprise_registry"))
        eligible = False
        if cert:
            # The production library lives in state, not workflow. Reuse only the
            # already-validated per-project material view, and only certificates bound
            # to this requirement; a linked ID or a matching arbitrary snippet is not proof.
            cert_tokens = _cert_token_set(text)
            from icg.domain.technical_volume import _core_response_match
            for item in material_items:
                if (str(item.get("id") or "") not in linked_ids
                        or item.get("type") not in {"certificate", "qualification"}
                        or str(item.get("source_tier") or "") != "own"
                        or _external_org_holder(str(item.get("holder") or ""), company_aliases)):
                    continue
                raw = str(item.get("text") or "")
                # Named schemes/levels must match exactly; generic qualifications
                # still require a corresponding business object rather than merely a certificate label.
                if ((cert_tokens <= _cert_token_set(raw)) if cert_tokens
                        else bool(re.search(pattern, raw) and _core_response_match(text, raw))):
                    eligible = True
                    break
        for item in candidates:
            if eligible:
                break
            if str(item.get("status") or "confirmed") not in ("confirmed", "approved", "active", "valid") or item.get("source_kind") in ("tender_clause", "scoring_row", "model_candidate") or str(item.get("source_tier") or "own") != "own":
                continue
            raw = " ".join(str(item.get(k) or "") for k in ("key", "title", "name", "content", "value", "certificate_name", "certificate", "role", "position", "person_name", "project_name", "description"))
            certs = _cert_token_set(text) if cert else set()
            if (certs <= _cert_token_set(raw)) if certs else bool(re.search(pattern, raw)):
                eligible = True
                break
        if not eligible:
            return False
    return True



def entries_from_workflow(workflow: dict, *, materials: Any = None) -> list[dict[str, Any]]:
    sheet = workflow.get("global_fact_sheet_snapshot") or workflow.get("global_fact_sheet") or {}
    rows = []
    for row in (workflow.get("requirements") or {}).values():
        if not isinstance(row, dict) or row.get("merged_into") or not row.get("technical_clause"):
            continue
        if row.get("superseded_by") or str(row.get("effective_status") or "") == "superseded":
            # 终修 #1：已替代/废止条款不再进入账本——重冻也不会带回旧版义务。
            continue
        if str(row.get("requirement_scope") or "") in ("non_technical", "fragment_filtered"):
            continue
        text = str(row.get("extracted_summary") or row.get("text") or "").strip()
        if not text:
            continue
        rows.append(row)
    entries: list[dict[str, Any]] = []
    used: dict[str, int] = {}
    for row in rows:
        rid = str(row.get("id") or "")
        text = str(row.get("extracted_summary") or row.get("text") or "").strip()
        category, key = _classification(text, row)
        count = used.get(key, 0)
        used[key] = count + 1
        if count:
            key = f"{key}.{count + 1}"
        baseline = _baseline(text)
        source = row.get("source") or {}
        manual = _manual_value(category, key, sheet)
        quote = str(row.get("history_quote") or "").strip()
        history_exceed = _history_exceeds(baseline, quote)
        needs_private = category == "qualification_or_case" or bool(_PRIVATE_FACT.search(_compact(text)))
        has_company = _company_evidence(workflow, sheet, text, row=row, materials=materials)
        if manual:
            frozen = manual
            evidence_status = "company_profile"
            stance = "exceed" if history_exceed and manual != baseline else "comply"
        elif _BLANK_QUANTITY.search(text):
            # 原文留空待填的量化指标：即使企业资料存在也不得替它猜一个数。
            frozen = baseline
            evidence_status = "missing_evidence"
            stance = "missing_evidence"
        elif needs_private and not has_company:
            frozen = baseline
            evidence_status = "missing_evidence"
            stance = "missing_evidence"
        elif needs_private and has_company:
            frozen = baseline
            evidence_status = "company_profile"
            stance = "comply"
        elif history_exceed:
            frozen = _baseline(quote) or baseline
            evidence_status = "history_backed"
            stance = "exceed"
        else:
            frozen = baseline
            evidence_status = "tender_only"
            stance = "comply"
        entry = {
            "commitment_key": key,
            "category": category,
            "tender_baseline": {"value": baseline, "page": source.get("page"), "quote": str(source.get("quote") or "")[:240]},
            "frozen_value": frozen,
            "stance": stance,
            "tier": _entry_tier(category, stance, manual, baseline),
            "evidence_status": evidence_status,
            "owner_chapter_id": _owner_chapter(workflow, rid),
            "source_requirement_ids": [rid] if rid else [],
        }
        if category == "sla":
            metric_slots = _sla_slot_payloads(
                str(source.get("quote") or ""), str(row.get("extracted_summary") or ""), text
            )
            if metric_slots:
                entry["metric_slots"] = metric_slots
        entries.append(entry)
    # 已拍板决策跨重冻结保留（终修 #3）：approve 与 reject 连同审批记录一并续存，
    # 但严格绑定「稳定条款身份 + 归一化承诺值 + 有效依据」——承诺值或招标依据
    # 发生变化时绝不沿用旧批准/旧拒绝，重新判级并要求重新拍板。
    def _norm_value(value: object) -> str:
        import re as _re
        return _re.sub(r"\s+", "", str(value or ""))

    previous_entries = (
        ((workflow.get("technical_facts") or {}).get("commitment_ledger") or {}).get("entries") or []
    )
    decided = [
        item for item in previous_entries
        if isinstance(item, dict) and str(item.get("decision") or "") in ("approve", "reject")
    ]

    def _source_ids(item: dict) -> set[str]:
        return {str(value) for value in (item.get("source_requirement_ids") or []) if str(value)}

    def _same_identity(prior: dict, entry: dict) -> bool:
        prior_ids = _source_ids(prior)
        entry_ids = _source_ids(entry)
        if prior_ids and entry_ids:
            # 条款位置/重排序号会漂移，稳定来源条款 ID 不会；同值同类的另一条承诺
            # 绝不因 key 前缀相同而继承第一条的批准/拒绝。
            return bool(prior_ids & entry_ids)
        # 旧数据缺 source_requirement_ids 时才退回 commitment_key 兼容匹配。
        if not prior_ids or not entry_ids:
            return str(prior.get("commitment_key") or "") == str(entry.get("commitment_key") or "")
        return False

    def _same_decision_basis(prior: dict, entry: dict) -> bool:
        prior_baseline = str((prior.get("tender_baseline") or {}).get("value") or "")
        entry_baseline = str((entry.get("tender_baseline") or {}).get("value") or "")
        return (
            _norm_value(prior.get("frozen_value")) == _norm_value(entry.get("frozen_value"))
            and _norm_value(prior_baseline) == _norm_value(entry_baseline)
            and _same_identity(prior, entry)
        )

    for entry in entries:
        candidates = [item for item in decided if _same_decision_basis(item, entry)]
        if not candidates:
            continue
        prior = next(
            (item for item in candidates if str(item.get("commitment_key") or "") == str(entry.get("commitment_key") or "")),
            candidates[0],
        )
        for field in ("decision", "decision_note", "approved_by", "approved_at"):
            if prior.get(field):
                entry[field] = prior[field]
        if str(prior.get("decision") or "") == "approve":
            entry["tier"] = "T1"
    return entries


def freeze_commitment_ledger(workflow: dict, *, now: float | None = None, materials: Any = None) -> dict[str, Any]:
    """后台自动重算并冻结承诺账本；人工事实表值在每次重冻结时优先。"""
    entries = entries_from_workflow(workflow, materials=materials)
    facts = workflow.setdefault("technical_facts", {})
    previous = facts.get("commitment_ledger") if isinstance(facts.get("commitment_ledger"), dict) else {}
    stamp = iso_time(now) if now is not None else str(previous.get("frozen_at") or iso_time(0))
    ledger = {
        "entries": entries,
        "frozen_at": stamp,
        "version": int(previous.get("version") or 0) + 1,
        "source": "automatic_pre_write_freeze",
    }
    facts["commitment_ledger"] = ledger
    return ledger


def ledger_entries(workflow: dict | None) -> list[dict[str, Any]]:
    facts = (workflow or {}).get("technical_facts") or {}
    ledger = facts.get("commitment_ledger") or {}
    out: list[dict[str, Any]] = []
    for item in ledger.get("entries") or []:
        if not isinstance(item, dict):
            continue
        entry = dict(item)
        # 读时兼容缺省 T1（§7.3 向后兼容：不做批量库迁移）。
        if str(entry.get("tier") or "") not in COMMITMENT_TIERS:
            entry["tier"] = "T1"
        out.append(entry)
    return out


def find_entry(workflow: dict | None, entry_id: str) -> dict[str, Any] | None:
    for entry in ledger_entries(workflow):
        if str(entry.get("commitment_key") or "") == str(entry_id or ""):
            return entry
    return None


def t2_pending_workflow(workflow: dict | None) -> list[dict[str, Any]]:
    """未拍板的 T2 增值承诺（已 approved_by/decision=approve 的不计）。"""
    out: list[dict[str, Any]] = []
    for entry in ledger_entries(workflow):
        if str(entry.get("tier") or "T1") != "T2" or entry.get("approved_by"):
            continue
        out.append({"entry_id": str(entry.get("commitment_key") or ""),
                    "excerpt": str(entry.get("frozen_value") or "")[:60]})
    return out


def apply_decision(workflow: dict, entry_id: str, decision: str, note: str, user: Any, *, now: float | None = None) -> dict[str, Any]:
    """商务拍板：T2 approve → 转 T1；reject → 保留条目但标记拒绝（正文只出提示不承诺）。
    账本版本 +1 触发 distilled_ledger_version 失效重算。返回更新后的条目。"""
    facts = workflow.setdefault("technical_facts", {})
    ledger = facts.setdefault("commitment_ledger", {"entries": [], "version": 0})
    entries = ledger.get("entries") or []
    target = None
    for item in entries:
        if isinstance(item, dict) and str(item.get("commitment_key") or "") == str(entry_id or ""):
            target = item
            break
    if target is None:
        raise DomainError(404, "NOT_FOUND", "未找到该承诺账本条目。")
    tier = str(target.get("tier") or "T1")
    if tier == "T3":
        raise DomainError(409, "COMMITMENT_DECISION_REQUIRED", "法律/资金类承诺不可在线拍板，须按招标文件与法务流程线下确认。")
    if tier not in ("T1", "T2"):
        raise DomainError(422, "VALIDATION_ERROR", "该承诺条目当前级别不支持拍板。")
    if decision == "approve" and tier == "T1":
        # T1 已登记可承诺；幂等允许重复批准留痕。
        pass
    target["decision"] = decision
    target["decision_note"] = str(note or "")[:500]
    target["approved_by"] = getattr(getattr(user, "user", user), "id", "") or str(getattr(user, "id", "") or "")
    target["approved_at"] = iso_time(now)
    if decision == "approve":
        target["tier"] = "T1"
    elif decision == "reject" and tier == "T2":
        target["tier"] = "T2"
        target["decision"] = "reject"
    ledger["version"] = int(ledger.get("version") or 0) + 1
    return target


class CommitmentLedgerMixin:
    """承诺账本拍板领域编排 Mixin（ISSUE-083 PR-2 §5.3）。"""

    def decide_commitment(self, principal: Any, project_id: str, entry_id: str, payload: dict,
                          expected: str | None, key: str | None) -> dict[str, Any]:
        decision = str(payload.get("decision") or "").strip()
        if decision not in ("approve", "reject"):
            raise DomainError(422, "VALIDATION_ERROR", "decision 仅支持 approve|reject。")
        note = str(payload.get("note") or "").strip()

        def operation(state, project, workflow):
            from icg.domain.project_access import lead, is_platform_super, normalize_role
            # 仅项目负责人或商务角色（公司管理员）可调拍板接口。
            allowed = (
                lead(state, project_id, principal.user.id)
                or normalize_role(principal.user.role) == "company_admin"
                or is_platform_super(principal.user)
            )
            if not allowed:
                raise DomainError(403, "FORBIDDEN", "承诺拍板仅限项目负责人或商务角色办理。")
            entry = apply_decision(
                workflow, entry_id, decision, note, principal, now=self.demo._now()
            )
            version = int(((workflow.get("technical_facts") or {}).get("commitment_ledger") or {}).get("version") or 0)
            self._audit(
                state, principal, project_id, "commitment.decision",
                {"entry_id": entry_id, "decision": decision, "tier": entry.get("tier"), "ledger_version": version},
            )
            return {"entry": entry, "ledger_version": version}

        return self._write(principal, project_id, f"commitment.decision:{entry_id}", payload, expected, key, operation)


def partition_for_section(entries: list[dict[str, Any]], section_keys: set[str], limit: int = 12) -> tuple[list[dict], list[dict]]:
    owned = [item for item in entries if str(item.get("owner_chapter_id") or "") in section_keys]
    owned_keys = {str(item.get("commitment_key") or "") for item in owned}
    referenced = [item for item in entries if str(item.get("commitment_key") or "") not in owned_keys]
    return owned, referenced[:limit]

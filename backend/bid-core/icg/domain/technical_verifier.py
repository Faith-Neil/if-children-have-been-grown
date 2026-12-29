# 为什么有这个文件：单节正文落盘前/落盘后的后置自动化核验器（TV-M0-T26）。
# 它解决什么问题：本地模型分节写长标书容易把历史标书里的旧甲方名、旧型号抄进新正文（串标），或让工期/SLA/质保期
# 与全局事实表打架，以及高分评分点只喊口号没有实质落地举措；这里把四类风险扫成按节警示，汇入覆盖视图 confirm_reasons，
# 绝不静默把有问题的正文标成合规。

from __future__ import annotations

import json
import re
from typing import Any

from icg.domain.writing_knowledge_prompt import allowed_identity_names, foreign_entity_names

_COMMITMENT = re.compile(
    r"(\d+(?:\.\d+)?)\s*(分钟|小时|个工作日|工作日|自然日|天|日|周|个月|月|年|人|名|次|台|套|%|％)"
)
_SLOGAN = re.compile(r"完全满足招标|全力配合|完全响应|保质保量|优质服务|一流水平")
_GAP_MARKER = re.compile(r"待确认|待人工补充|待补")

# 指标词 → 事实表字段。同一指标在正文不同小节取值不一致、或与事实表不一致，都算冲突。
_FACT_METRICS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("service_period", ("服务期限", "服务期", "维保期", "运维期", "工期"), "服务期限"),
    ("warranty_period", ("质保期", "免费维保期", "保修期"), "质保期"),
    # ISSUE-069 T04：补「严重故障」——重庆中烟实证 30 分钟 vs 15 分钟跨章冲突漏检，
    # 旧关键词「故障响应」作为连续子串匹配不到「严重故障30分钟内响应」的分离形态。
    ("sla_response", ("响应时限", "故障响应", "严重故障", "SLA"), "SLA响应"),
    ("on_site_staff", ("驻场人数", "驻场人员", "驻场"), "驻场人数"),
    # 人员变更报备时限（5 工作日 vs 7 工作日类跨章冲突）与巡检频次（每年N次类）。
    ("personnel_reporting", ("人员更换", "人员变更", "人员报备"), "人员变更报备"),
    ("patrol_frequency", ("巡检频次", "巡检频率", "巡检"), "巡检频次"),
)

# 跨节数字冲突检查的指标词（事实表查不到时也横向互查）
_CROSS_METRICS: tuple[tuple[str, str], ...] = tuple(
    (kw, label) for _field, kws, label in _FACT_METRICS for kw in kws[:3]
)

# 指标词的兼容单位：真机验收发现窗口内无关数字（驻场句里的30分钟、服务期句里的7×24小时）被误抓为承诺值，
# 造成大量核验假阳性。服务期/质保只认日历单位，SLA 只认分钟/小时，驻场只认人/名。
_CALENDAR_UNITS = frozenset({"个月", "月", "年", "周", "天", "日", "自然日", "工作日", "个工作日"})
_METRIC_FIELD_UNITS: dict[str, frozenset[str]] = {
    "service_period": _CALENDAR_UNITS,
    "warranty_period": _CALENDAR_UNITS,
    "sla_response": frozenset({"分钟", "小时"}),
    "on_site_staff": frozenset({"人", "名"}),
    "personnel_reporting": frozenset({"个工作日", "工作日", "天", "自然日"}),
    "patrol_frequency": frozenset({"次"}),
}
_KEYWORD_FIELD: dict[str, str] = {kw: field for field, kws, _label in _FACT_METRICS for kw in kws}

# 国家部委、监管机构与标准制定组织白名单：正文引用其规范/标准属合规引用，不算外项目实体残留。
# 只放国家级标准引用常名；省市级委办局仍可能是旧甲方，不在此列。
_VERIFY_ORG_ALLOWLIST = (
    "国务院", "工业和信息化部", "财政部", "发展改革委", "中国人民银行", "银保监会", "金融监管总局",
    "证监会", "国家卫健委", "卫生健康委员会", "国家税务总局", "国家邮政局", "国家药监局",
    "国家医保局", "国家统计局", "国家能源局", "国家数据局", "国家档案局", "国家保密局",
    "国家密码管理局", "国家市场监督管理总局", "国家标准化管理委员会", "中国质量认证中心",
    "国家信息中心", "中国信息安全测评中心",
)

# 实体名只出现在“严禁出现XX/符合XX要求/经核查无冲突”这类自否定或合规引用句中时不报警
_NEGATED_CONTEXT = re.compile(
    r"不(?:得|应|需|允许|再|会)(?:出现|包含|引用|照抄|提及|使用)|严禁|禁止|"
    r"经核查|核查(?:一致|通过)|无冲突|未发现(?:冲突|问题|异常|残留)|符合(?:要求|标准|规范|招标)"
)
# 最终警示文本自否定兜底：含“经核查/无冲突”等表述的条目不得进入 verify_warnings
_SELF_NEGATED = re.compile(r"经核查|无冲突|未发现冲突")


def _shares_org_suffix(name: str, allowed: set[str]) -> bool:
    """匹配段与放行身份共享 ≥4 字后缀（如"大数据局"承接"星河市大数据局"）时视为同一机构的简称引用。"""
    for ident in allowed:
        ident = str(ident or "").strip()
        if len(ident) < 4:
            continue
        for cut in range(4, min(len(name), len(ident)) + 1):
            if name.endswith(ident[-cut:]) and ident.endswith(ident[-cut:]):
                return True
    return False


def _verify_org_allowed(name: str) -> bool:
    return any(token in name for token in _VERIFY_ORG_ALLOWLIST)


def _name_only_in_negated_context(body: str, name: str) -> bool:
    """该实体名在正文中的每次出现都落在自否定/合规引用句里时为 True，不报警。"""
    occurrences = list(re.finditer(re.escape(name), body))
    if not occurrences:
        return False
    for match in occurrences:
        seg_start = max(body.rfind(c, 0, match.start()) for c in "。；;\n") + 1
        tail_ends = [body.find(c, match.end()) for c in "。；;\n"]
        seg_end = min((e for e in tail_ends if e >= 0), default=len(body))
        if not _NEGATED_CONTEXT.search(body[seg_start:seg_end]):
            return False
    return True


def _metric_commitments(text: str, keyword: str, window: int = 24) -> set[str]:
    """指标词附近窗口内的数字承诺（如 服务期限3年 / 响应不超过30分钟）。
    按指标兼容单位过滤：驻场句旁的30分钟、服务期句旁的24小时不再误抓为承诺值。"""
    allowed_units = _METRIC_FIELD_UNITS.get(_KEYWORD_FIELD.get(keyword, ""), frozenset())
    found: set[str] = set()
    blob = str(text or "")
    for match in re.finditer(re.escape(keyword), blob):
        seg = blob[match.end():match.end() + window]
        for num, unit in _COMMITMENT.findall(seg):
            if not allowed_units or unit in allowed_units or _UNIT_SYNONYMS.get(unit, unit) in allowed_units:
                found.add(_norm_commitment(num, unit))
        seg_back = blob[max(0, match.start() - window):match.start()]
        for num, unit in _COMMITMENT.findall(seg_back):
            if not allowed_units or unit in allowed_units or _UNIT_SYNONYMS.get(unit, unit) in allowed_units:
                found.add(_norm_commitment(num, unit))
    return found


# 量词同义归一：驻场 2名/2人/2位 是同一承诺；分钟/分、小时/钟头同理。
# 真机验收假阳性：正文取2名与事实表驻场2人被误报冲突。
_UNIT_SYNONYMS = {"名": "人", "位": "人", "个": "人", "分": "分钟", "钟头": "小时", "％": "%"}


def _norm_commitment(num: str, unit: str) -> str:
    return f"{num}{_UNIT_SYNONYMS.get(unit, unit)}"


def _sheet_commitments(value: str, field: str = "") -> set[str]:
    allowed_units = _METRIC_FIELD_UNITS.get(field, frozenset())
    return {
        _norm_commitment(num, unit)
        for num, unit in _COMMITMENT.findall(str(value or ""))
        if not allowed_units or unit in allowed_units or _UNIT_SYNONYMS.get(unit, unit) in allowed_units
    }


def _keyword_windows(text: str, keyword: str, window: int = 36) -> list[str]:
    blob = str(text or "")
    return [
        blob[max(0, match.start() - window): min(len(blob), match.end() + window)]
        for match in re.finditer(re.escape(keyword), blob)
    ]


def _period_slot(text: str, dimension: str):
    from icg.domain.metric_slots import Slot, parse_interval
    interval = parse_interval(text, "period")
    if interval is None:
        return None
    direction = "lower" if interval.high is None else "exact"
    return Slot("period", dimension, "general", interval, text, direction=direction)


def _period_body_slots(body: str, keyword: str, dimension: str) -> list:
    """按关键词就近抽取服务期/质保期数值，避免同句前一个期限串扰。

    ISSUE-083 PR-2 §5.1：只收与本节比对同周期角色的句子——
    「3 个月延保」（warranty_extension）与「两个月内制定预案」（plan_deadline）
    不再被当成服务期/质保期冲突。
    """
    from icg.domain.technical_fact_sheet import classify_period_role
    blob = str(body or "")
    out: list = []
    units = r"个工作日|工作日|自然日|周|个月|月|年|天|日"
    number = r"(?:\d+(?:\.\d+)?|[零一二两三四五六七八九十]+)"
    value_re = re.compile(r"(?:不少于|不低于|至少|以上|不超过|以内|至多|最多)?\s*" + number + r"(?:\s*[-–—~～至]\s*" + number + r")?\s*(?:" + units + r")")
    for hit in re.finditer(re.escape(keyword), blob):
        start = max(blob.rfind(c, 0, hit.start()) for c in ("。", "；", ";", chr(10))) + 1
        ends = [blob.find(c, hit.end()) for c in ("。", "；", ";", chr(10))]
        end = min((pos for pos in ends if pos >= 0), default=len(blob))
        sentence = blob[start:end]
        role = classify_period_role(sentence)
        if role and role != dimension:
            continue
        rel = hit.start() - start
        forward: list[tuple[int, str]] = []
        backward: list[tuple[int, str]] = []
        for match in value_re.finditer(sentence):
            if match.start() >= rel:
                forward.append((match.start() - rel, match.group(0)))
            else:
                backward.append((rel - match.end(), match.group(0)))
        candidates = forward or backward
        if candidates:
            _distance, raw = min(candidates, key=lambda item: item[0])
            slot = _period_slot(raw, dimension)
            if slot is not None:
                out.append(slot)
    return out


def _period_fact_conflicts(body: str, sheet: dict[str, Any]) -> list[str]:
    """服务期/质保期单位感知比较：精确值按 exact，不少于/至少按下限型。"""
    from icg.domain.metric_slots import compare
    warnings: list[str] = []
    for field, keywords, label in (("service_period", _FACT_METRICS[0][1], "服务期限"), ("warranty_period", _FACT_METRICS[1][1], "质保期")):
        fact_val = str(sheet.get(field) or "").strip()
        fact_slot = _period_slot(fact_val, field)
        if not fact_val or fact_slot is None:
            continue
        seen: set[tuple[float | None, float | None, str]] = set()
        for keyword in keywords:
            for body_slot in _period_body_slots(body, keyword, field):
                marker = (body_slot.value.low, body_slot.value.high, body_slot.value.unit)
                if marker in seen:
                    continue
                seen.add(marker)
                verdict = compare(fact_slot, body_slot)
                if verdict in {"weaker", "disjoint"}:
                    raw = body_slot.value.raw or str(body_slot.value.value or "")
                    warnings.append(f"与全局事实表冲突：{label}正文取{raw}，事实表为{fact_val[:40]}")
                    break
            if any(label in item for item in warnings):
                break
    return warnings


def _fact_conflicts(body: str, sheet: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    for field, keywords, label in _FACT_METRICS:
        if field in ("service_period", "warranty_period"):
            continue
        fact_val = str(sheet.get(field) or "").strip()
        if not fact_val:
            continue
        fact_nums = _sheet_commitments(fact_val, field)
        if not fact_nums:
            continue
        for kw in keywords:
            body_nums = _metric_commitments(body, kw)
            clashing = sorted(n for n in body_nums if n not in fact_nums)
            if clashing:
                warnings.append(f"与全局事实表冲突：{label}正文取{'、'.join(clashing[:3])}，事实表为{fact_val[:40]}")
                break
    return warnings


def _minutes(num: str, unit: str) -> int:
    value = int(float(num))
    return value * 60 if unit == "小时" else value


def _sla_expectations(sheet: dict[str, Any]) -> dict[str, dict[str, int]]:
    """从当前项目 Global Fact Sheet 的 sla_response 动态解析分级 SLA，不写死任何项目数字。"""
    text = str(sheet.get("sla_response") or "")
    expected: dict[str, dict[str, int]] = {}
    for level in ("一级故障", "二级故障", "三级故障"):
        start = text.find(level)
        if start < 0:
            continue
        ends = [text.find(other, start + len(level)) for other in ("一级故障", "二级故障", "三级故障")]
        end = min((x for x in ends if x > start), default=len(text))
        segment = text[start:end]
        item: dict[str, int] = {}
        match = re.search(r"(\d+(?:\.\d+)?)\s*(分钟|小时)\s*(?:内)?(?:到达现场|到场)", segment)
        if match:
            item["onsite_minutes"] = _minutes(match.group(1), match.group(2))
        match = re.search(r"(\d+(?:\.\d+)?)\s*(分钟|小时)\s*(?:内)?(?:完成)?修复", segment)
        if match:
            item["repair_minutes"] = _minutes(match.group(1), match.group(2))
        match = re.search(r"(\d+(?:\.\d+)?)\s*(分钟|小时)\s*(?:内)?(?:电话)?响应", segment)
        if match:
            item["response_minutes"] = _minutes(match.group(1), match.group(2))
        if item:
            expected[level] = item
    return expected


def _sla_fact_conflicts(body: str, sheet: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    expected = _sla_expectations(sheet)
    for level, want in expected.items():
        onsite = want.get("onsite_minutes")
        if onsite:
            for match in re.finditer(level + r"[^。；\n]{0,36}?(\d+(?:\.\d+)?)\s*(分钟|小时)\s*(?:内)?(?:到达现场|到场)", body):
                got = _minutes(match.group(1), match.group(2))
                if got > onsite:
                    warnings.append(f"与全局事实表冲突：{level}到场正文取{got}分钟，事实表为{onsite}分钟")
                    break
        repair = want.get("repair_minutes")
        if repair:
            for match in re.finditer(level + r"[^。；\n]{0,42}?(\d+(?:\.\d+)?)\s*(分钟|小时)\s*(?:内)?(?:完成)?修复", body):
                got = _minutes(match.group(1), match.group(2))
                if got > repair:
                    warnings.append(f"与全局事实表冲突：{level}修复正文取{got}分钟，事实表为{repair}分钟")
                    break
        response = want.get("response_minutes")
        if response:
            for match in re.finditer(level + r"[^。；\n]{0,36}?(\d+(?:\.\d+)?)\s*(分钟|小时)\s*(?:内)?(?:电话)?响应", body):
                got = _minutes(match.group(1), match.group(2))
                if got > response:
                    warnings.append(f"与全局事实表冲突：{level}响应正文取{got}分钟，事实表为{response}分钟")
                    break
    return warnings


def _sla_internal_targets(body: str, sheet: dict[str, Any]) -> list[str]:
    """兼容存量核验语义：同一节已存在劣于招标的 SLA 冲突时，提示其中更严目标需全书统一。

    全书一致且仅更严时不产生该提示，避免覆盖视图刷屏；跨节不一致由槽位互查单独报警。
    """
    warnings: list[str] = []
    expected = _sla_expectations(sheet)
    labels = {"onsite_minutes": ("到场", "到达现场|到场"), "repair_minutes": ("修复", "(?:完成)?修复"), "response_minutes": ("响应", "(?:电话)?响应")}
    for level, want in expected.items():
        for field, (label, action) in labels.items():
            required = want.get(field)
            if not required:
                continue
            pattern = level + r"[^。；" + chr(10) + r"]{0,42}?(\d+(?:\.\d+)?)\s*(分钟|小时)\s*(?:内)?(?:" + action + r")"
            for match in re.finditer(pattern, body):
                got = _minutes(match.group(1), match.group(2))
                if got < required:
                    warnings.append(f"内部响应目标：{level}{label}正文取{got}分钟，严于招标硬承诺{required}分钟，后续章节须保持一致")
                    break
    return warnings


def _asset_total(sheet: dict[str, Any]) -> int | None:
    rows = sheet.get("asset_inventory") or []
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and "合计" in str(row.get("category") or ""):
                match = re.search(r"(\d+)\s*套", str(row.get("subtotal") or ""))
                if match:
                    return int(match.group(1))
    profile = str((sheet.get("asset_profile") or {}).get("databases") or "")
    match = re.search(r"(\d+)\s*套", profile)
    return int(match.group(1)) if match else None


def _team_mentions(body: str) -> set[int]:
    """提取正文明确陈述的团队总人数；驻场人数不再混入总人数维度。"""
    from icg.domain.metric_slots import headcount_slots
    return {
        int(slot.value.low or 0)
        for slot in headcount_slots(body)
        if slot.dimension == "total_team_size" and slot.value.low
    }


def _headcount_section_conflicts(body: str) -> list[str]:
    """节内人数维度矛盾：驻场大于总人数，或把总人数表述为全部驻场。"""
    from icg.domain.metric_slots import headcount_slots
    slots = headcount_slots(body)
    totals = {int(slot.value.low or 0) for slot in slots if slot.dimension == "total_team_size" and slot.value.low}
    onsite = {int(slot.value.low or 0) for slot in slots if slot.dimension == "onsite_staff_count" and slot.value.low}
    warnings: list[str] = []
    if totals and onsite and max(onsite) > min(totals):
        warnings.append(f"人数口径冲突：驻场人数{max(onsite)}人超过团队总人数{min(totals)}人")
    if re.search(r"(?:团队|项目组|共|合计|总计)?\s*\d+\s*[人名]?\s*(?:全部|均|全都)?驻场", str(body or "")) and totals & onsite:
        warnings.append("人数口径冲突：团队总人数被表述为全部驻场")
    return warnings


def _team_capacity_conflicts(body: str, sheet: dict[str, Any]) -> list[str]:
    """按当前项目资产总量动态校验「人数×每人负责套数」是否覆盖资产，不写死人数或资产数。"""
    total = _asset_total(sheet)
    if not total:
        return []
    warnings: list[str] = []
    for match in re.finditer(r"每人负责\s*(\d+)\s*套", body):
        per = int(match.group(1))
        for staff in sorted(_team_mentions(body)):
            if staff and staff * per < total:
                warnings.append(f"团队配置容量冲突：{staff}人×每人{per}套仅覆盖{staff * per}套，低于资产总量{total}套")
                return warnings
    return warnings


def _case_year_conflicts(body: str, sheet: dict[str, Any]) -> list[str]:
    """从评分事实动态读取案例年限；正文出现不同年限时报警。"""
    blob = json.dumps({k: sheet.get(k) for k in ("scoring_rules", "scoring_decisions")}, ensure_ascii=False)
    expected = sorted(set(re.findall(r"近[一二三四五六七八九十两三四五]年", blob)))
    if not expected:
        return []
    want = expected[0]
    warnings: list[str] = []
    for match in re.finditer(r"近[一二三四五六七八九十两三四五]年[^。；\n]{0,24}(?:案例|证明材料|数据库问题)", body):
        if not match.group(0).startswith(want):
            warnings.append(f"与全局事实表冲突：案例年限正文取{match.group(0)[:12]}，事实表为{want}")
            break
    return warnings


# ---- ISSUE-079 封板：轻量防造假提示（只 warning，不篡改正文） ----
# 常见测试合成姓名一旦出现在人员配置/拟派人员语境，模型大概率在填“看起来像真人”的占位人名。
# 这不是身份事实判定，只要求人工复核；真实人员材料仍由人工在编辑台确认。
_AI_PLACEHOLDER_NAMES = ("张伟", "李娜", "王磊", "陈婷", "张三", "李四", "王五", "王芳", "刘洋", "陈杰", "杨静", "赵敏")
_PERSONNEL_CONTEXT = re.compile(
    r"人员配置|拟派|拟任|项目团队|团队成员|项目经理|技术负责人|运维工程师|实施工程师|姓名|岗位|人员表|驻场人员|服务团队"
)
_YEAR_TEXT = re.compile(r"(?:19|20)\d{2}\s*年")
_YEAR_STRONG_ACHIEVEMENT = re.compile(
    r"曾为|已为|曾在|承接|中标|通过验收|获得[^，。；]{0,10}(?:好评|认可)|成功案例|项目业绩|"
    r"客户[^，。；]{0,6}(?:好评|认可)|故障率[^，。；]{0,8}(?:下降|降低)|满意度[^，。；]{0,8}(?:提升|达到)|"
    r"已完成|完成[^，。；]{0,20}(?:验收|交付|割接|实施|运维)"
)
_YEAR_SERVICE_CLAIM = re.compile(r"(?:为|向)[^，。；]{1,30}提供[^，。；]{0,30}(?:服务|运维|实施)")
_YEAR_ACHIEVEMENT = re.compile(r"(?:" + _YEAR_STRONG_ACHIEVEMENT.pattern + r")|(?:" + _YEAR_SERVICE_CLAIM.pattern + r")")
_CURRENT_PROJECT_COMMITMENT = re.compile(r"本项目|服务期限|服务期|合同期限|合同期|工期|履约期|自(?:\s*(?:19|20)\d{2}\s*年|合同签订|项目启动)")
_CURRENT_CLIENT_TARGET = re.compile(r"(?:为|向)(?:招标人|采购人|甲方|业主)")
_ORGANIZATION_TOKEN = re.compile(r"[一-鿿]{2,12}(?:医院|银行|公司|集团|局|中心|大学|学院|单位)")


def _fake_person_name_warnings(body: str, evidence_text: str = "") -> list[str]:
    """人员语境中的未登记姓名提示人工复核；不维护样本姓名黑名单。"""
    from icg.domain.personnel_name_guard import personnel_name_warning
    warning = personnel_name_warning(body, evidence_text)
    return [warning] if warning else []


def _material_corpus(workflow: dict | None) -> str:
    """项目材料轻量语料：招标/技术规范原文、事实表与企业/项目材料字段。

    仅用于“是否有佐证”的提示判断，不把历史标书检索切片自动当成正式业绩证据。
    """
    wf = workflow or {}
    parts: list[str] = []
    files = wf.get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    for record in records or []:
        if not isinstance(record, dict):
            continue
        for page in record.get("pages") or []:
            parts.append(str(page.get("text") if isinstance(page, dict) else page or ""))
    for key in (
        "global_fact_sheet", "global_fact_sheet_snapshot", "technical_facts", "facts",
        "enterprise_materials", "project_materials", "company_materials", "materials", "library",
    ):
        value = wf.get(key)
        if not value:
            continue
        if isinstance(value, str):
            parts.append(value)
        else:
            try:
                parts.append(json.dumps(value, ensure_ascii=False, default=str))
            except (TypeError, ValueError):
                parts.append(str(value))
    return "\n".join(parts)


def _achievement_supported(sentence: str, corpus: str) -> bool:
    """年份战绩是否能在项目材料中找到同一年份且内容相近的佐证。"""
    compact_sentence = re.sub(r"\s+", "", str(sentence or ""))
    compact_corpus = re.sub(r"\s+", "", str(corpus or ""))
    years = [re.sub(r"\s+", "", item) for item in _YEAR_TEXT.findall(compact_sentence)]
    if not years or not compact_corpus:
        return False
    if len(compact_sentence) >= 12 and compact_sentence[:30] in compact_corpus:
        return True
    organizations = _ORGANIZATION_TOKEN.findall(compact_sentence)
    compact_claim = re.sub(r"(?:19|20)\d{2}\s*年", "", compact_sentence)
    compact_claim = re.sub(r"[，。；：:、（）()【】\[\]|%％]", "", compact_claim)
    grams = {
        compact_claim[index:index + 4]
        for index in range(0, max(0, len(compact_claim) - 3))
        if len(compact_claim[index:index + 4]) == 4
        and not any(token in compact_claim[index:index + 4] for token in ("提供", "服务", "运维", "客户", "项目", "曾为", "已为"))
    }
    for year in sorted(set(years)):
        if year not in compact_corpus:
            return False
        year_supported = False
        for occurrence in re.finditer(re.escape(year), compact_corpus):
            window = compact_corpus[max(0, occurrence.start() - 40):occurrence.end() + 90]
            if any(org and org in window for org in organizations):
                year_supported = True
                break
            if any(gram in window for gram in grams):
                year_supported = True
                break
        if not year_supported:
            return False
    return True


def _year_achievement_sentences(body: str) -> list[str]:
    out: list[str] = []
    for raw in re.split(r"(?<=[。；;])|\n+", str(body or "")):
        sentence = raw.strip()
        if len(sentence) < 8 or not _YEAR_TEXT.search(sentence):
            continue
        if _YEAR_STRONG_ACHIEVEMENT.search(sentence):
            if not _CURRENT_PROJECT_COMMITMENT.search(sentence):
                out.append(sentence)
            continue
        # 「2023年为某医院提供运维服务」也算过往战绩；但本项目服务期/履约期承诺
        # 或“为招标人提供服务”的本标履行句式不属于客户战绩，不误报。
        if (_YEAR_SERVICE_CLAIM.search(sentence) and _ORGANIZATION_TOKEN.search(sentence)
                and not _CURRENT_PROJECT_COMMITMENT.search(sentence)
                and not _CURRENT_CLIENT_TARGET.search(sentence)):
            out.append(sentence)
    return out


def _fabrication_warnings(body: str, workflow: dict | None) -> list[str]:
    """编造类判定统一下沉 Evidence Gate（ISSUE-083 PR-2 §5.2，单轨）——
    假人名与无佐证过往战绩的判定源是 `evidence_gate.scan_body`，本函数只做映射。"""
    from icg.domain.evidence_gate import achievement_hits, person_name_hits
    warnings: list[str] = []
    for hit in person_name_hits(body, workflow=workflow)[:1]:
        warnings.append(str(hit.get("message") or ""))
    for hit in achievement_hits(body, workflow=workflow)[:1]:
        clip = str(hit.get("excerpt") or "")[:36]
        warnings.append(f"疑似虚构过往战绩：{clip}未在项目材料中找到佐证，请人工复核")
    return warnings


def _scoring_gaps(body: str, rows: list[dict]) -> list[str]:
    """挂载评分点实质响应核验：要求原文的关键词在正文里完全缺席、或正文只剩口号时给警示。"""
    warnings: list[str] = []
    text = str(body or "")
    thin = len(re.sub(r"\s|待确认|待补", "", text)) < 60
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if row.get("section_kind") != "scoring" and not row.get("score_item"):
            continue
        source = str(row.get("extracted_summary") or row.get("text") or "").strip()
        if not source:
            continue
        tokens = [tok for tok in re.findall(r"[\u4e00-\u9fff]{4,}|[A-Za-z0-9\-]{3,}", source) if tok not in ("本项目",)]
        # 真机误报修正：长中文连续串（如"每月提交巡检报告"）正文里插一字即整串不中。
        # 切为 4 字片段，任一片段命中即视为有实质响应痕迹——本核验只抓"完全缺席/空喊口号"。
        phrases: list[str] = []
        for tok in tokens[:6]:
            if len(tok) > 4 and all("一" <= ch <= "鿿" for ch in tok):
                phrases.extend(tok[i:i + 4] for i in range(0, len(tok), 4) if len(tok[i:i + 4]) >= 2)
            else:
                phrases.append(tok)
        hit = any(ph in text for ph in phrases)
        if not hit:
            # 表格化/改写式响应常把同一义务拆成“数据库巡检 + 每月 + 巡检记录”，
            # 不会原样命中 4 字片段。这里只补充二元片段覆盖率，识别“核心对象/动作
            # 已实质出现”的情形；完全缺席或只蹭到孤立泛词仍保持警示。
            compact_source = re.sub(r"[^一-鿿A-Za-z0-9]+", "", source)
            bigrams = {compact_source[index:index + 2] for index in range(max(0, len(compact_source) - 1))}
            meaningful_set = {gram for gram in bigrams if gram not in {"本项目", "项目", "要求", "应当", "需要"}}
            meaningful = sorted(meaningful_set, key=lambda gram: compact_source.find(gram))
            if meaningful:
                # 只能在“单个响应单元”内印证核心对象与动作同时出现：普通正文按句，
                # 表格按整行（保留分列写法）。绝不允许把散落在整节无关句子里的二字碎片跨句拼凑计分。
                def response_units(value: str) -> list[str]:
                    units: list[str] = []
                    for raw in str(value or "").splitlines():
                        line = raw.strip()
                        if not line:
                            continue
                        if line.startswith("|") and line.endswith("|"):
                            units.append(line)
                            continue
                        parts = [part.strip() for part in re.split(r"(?<=[。；;！？!?])", line) if part.strip()]
                        units.extend(parts or [line])
                    return units

                positions = {gram: compact_source.find(gram) for gram in meaningful}
                required_span = min(4, max(2, len(compact_source)))
                unit_hit = False
                for unit in response_units(text):
                    matched = [positions[gram] for gram in meaningful if gram in unit]
                    if len(set(matched)) < 2:
                        continue
                    overlap = len(set(matched))
                    span = max(matched) - min(matched) + 2
                    if overlap >= 2 and span >= required_span and overlap / len(meaningful_set) >= 0.3:
                        unit_hit = True
                        break
                hit = unit_hit
        if not hit or thin:
            clip = source[:30] + ("…" if len(source) > 30 else "")
            warnings.append(f"评分点疑似未实质响应：{clip}")
            break
    if _SLOGAN.search(text) and thin:
        warnings.append("疑似空泛承诺：有口号缺落地举措")
    return warnings


def _registered_stack_corpus(workflow: dict) -> str:
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    parts = [str((prompt_fact_sheet_json(workflow) or {}).get("tech_route") or "")]
    files = (workflow or {}).get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    for record in records:
        if isinstance(record, dict) and record.get("file_role") in ("tender", "tech_spec"):
            parts.extend(str(page.get("text") if isinstance(page, dict) else page or "") for page in record.get("pages") or [])
    return "\n".join(parts).lower()


def _stack_warnings(body: str, workflow: dict, section: dict | None = None) -> list[str]:
    from icg.domain.technical_fact_prefill import find_stack_terms, registered_stack, split_stack_token, stack_entailed, unregistered_version
    registered = registered_stack(workflow)
    unknown: list[str] = []
    bad_versions: list[str] = []
    for token in find_stack_terms(body):
        if not stack_entailed(token, registered):
            unknown.append(token)
        elif unregistered_version(token, registered):
            canonical, version = split_stack_token(token)
            known = "、".join(sorted(registered.get(canonical) or []))
            bad_versions.append(f"{canonical}{version}（已登记{known}）")
    warnings: list[str] = []
    if unknown:
        warnings.append("出现本标未登记技术栈：" + "、".join(unknown[:6]))
    if bad_versions:
        warnings.append("出现未登记软件版本号：" + "、".join(bad_versions[:6]))
    if section:
        from icg.domain.technical_rag_consume import _product_target, _product_markers
        entry = {"title": section.get("title"), "path": section.get("path"),
                 "own_points": [str(r.get("text") or r.get("extracted_summary") or "") for r in section.get("rows") or []]}
        target, vocabulary = _product_target(entry, workflow)
        foreign = _product_markers(body, vocabulary) - target
        if target and foreign:
            warnings.append("疑似跨章节产品事实：" + "、".join(sorted(foreign)[:6]))
    return warnings


# ---- ISSUE-069 T04：条款号引用双检测（虚构引用 + 真条号张冠李戴） ----
_CLAUSE_REF = re.compile(r"(?:招标文件)?第?(\d{1,2}(?:\.\d{1,2}){1,3})条")
_CLAUSE_NO_IN_TEXT = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d{1,2}){1,3})(?![\d.])")
_CLAUSE_TOPICS: dict[str, tuple[str, ...]] = {
    "保密": ("保密", "秘密", "外泄", "泄露"),
    "巡检": ("巡检", "健康检查", "巡查"),
    "知识产权": ("知识产权", "侵权", "著作权", "专利"),
    "培训": ("培训", "知识转移"),
    "故障": ("故障", "应急", "抢修"),
    "备份": ("备份", "容灾"),
}


def _tender_clause_texts(workflow: dict | None) -> dict[str, str]:
    """全书真实编号条款集合：扫描 tender/tech_spec 全部原文页的 2–4 级条号锚点。"""
    out: dict[str, str] = {}
    files = (workflow or {}).get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    for record in records or []:
        if not isinstance(record, dict) or record.get("file_role") not in ("tender", "tech_spec"):
            continue
        for page in record.get("pages") or []:
            text = str(page.get("text") if isinstance(page, dict) else page or "")
            for line in text.splitlines():
                for match in re.finditer(r"^\s*(\d{1,2}(?:\.\d{1,2}){1,3})(?=[\s、.．条款])", line):
                    no = match.group(1)
                    if no not in out:
                        out[no] = line.strip()[:200]
                for match in re.finditer(r"第?(\d{1,2}(?:\.\d{1,2}){1,3})条", line):
                    no = match.group(1)
                    if no not in out:
                        out[no] = line.strip()[:200]
    # 解析条款 text/quote 作为补充语料；仍不限制旧工作流形状。
    for row in ((workflow or {}).get("requirements") or {}).values():
        if not isinstance(row, dict):
            continue
        blob = f"{row.get('text') or ''} {(row.get('source') or {}).get('quote') or ''}"
        for match in _CLAUSE_NO_IN_TEXT.finditer(blob):
            no = match.group(1)
            if match.start() <= 12 and no not in out:
                out[no] = blob.strip()[:200]
    return out


def _clause_exists(no: str, clause_texts: dict[str, str]) -> bool:
    """自身、父级前缀或任一子项存在都视为真实条号，避免页内层级拆行误报。"""
    if no in clause_texts:
        return True
    parts = no.split(".")
    for cut in range(2, len(parts)):
        if ".".join(parts[:cut]) in clause_texts:
            return True
    prefix = no + "."
    return any(key.startswith(prefix) for key in clause_texts)


def _topics_in(text: str) -> set[str]:
    return {topic for topic, words in _CLAUSE_TOPICS.items() if any(word in text for word in words)}


def _clause_reference_warnings(body: str, clause_texts: dict[str, str]) -> list[str]:
    """正文引用招标条款号的双检测：
    1) 条号在全书真实条款集合中不存在 → 疑似虚构引用；
    2) 条号存在但引用句主题与条号原文主题冲突 → 疑似张冠李戴（错配）。
    无编号条款语料时跳过存在性检查，绝不误报。
    """
    warnings: list[str] = []
    if not body:
        return warnings
    sentences = re.split(r"(?<=[。；;])|\n+", str(body or ""))
    for sentence in sentences:
        for match in _CLAUSE_REF.finditer(sentence):
            no = match.group(1)
            if clause_texts and not _clause_exists(no, clause_texts):
                warnings.append(f"疑似虚构条款引用：招标文件{no}条在招标原文中不存在")
                continue
            original = clause_texts.get(no) or ""
            if not original:
                continue
            ref_topics = _topics_in(sentence)
            src_topics = _topics_in(original)
            conflict = [topic for topic in ref_topics if topic not in src_topics]
            if conflict and src_topics and not any(topic in src_topics for topic in ref_topics):
                warnings.append(f"疑似条款引用错配：招标文件{no}条原文不涉及{'、'.join(sorted(conflict))}")
    return warnings



def _leak_warnings(body: str, workflow: dict) -> list[str]:
    """知识库匿名消费泄露核验：内部标签、脱敏占位词、非通用资料标题不得进正文。"""
    from icg.domain.knowledge_anonymize import DESENSITIZED_PLACEHOLDERS, known_kb_titles
    warnings: list[str] = []
    text = str(body or "")
    if re.search(r"\[kb-|【(?:参考实践|故障处置参考|同类服务参考)\s*\d+】|本标切片|知识库|历史标书|素材库|根据检索", text):
        warnings.append("疑似内部知识库标签残留：正文含检索/句柄/内部块名")
    for token in DESENSITIZED_PLACEHOLDERS:
        if token and token in text:
            warnings.append(f"疑似脱敏占位词残留：{token}")
            break
    for title in known_kb_titles(workflow):
        if title and title in text:
            warnings.append(f"疑似知识库资料标题泄露：{title[:30]}")
            break
    return warnings


def _cross_domain_warnings(body: str, workflow: dict) -> list[str]:
    """正文异行业业务词提示；本标已出现的词不算外来语境。"""
    try:
        from icg.domain.industry_profile import foreign_domain_terms, project_profile
        profile = project_profile(workflow)
        terms = foreign_domain_terms(body, profile)
    except Exception:
        return []
    if not terms:
        return []
    return [f"疑似跨行业业务词残留：{'、'.join(terms[:4])}"]

def verify_sections(workflow: dict | None, sections: list[dict]) -> dict[str, Any]:
    """对 sections=[{key,title,body,task,rows}] 做后置核验。

    返回 {"sections": {key: [warnings]}, "summary": {"checked": n, "warned": m, "warnings": total}}。
    警示不是阻断：覆盖视图按 confirm_reasons 提示人工复核，不把核验失败静默标合规。
    """
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json

    wf = workflow or {}
    clause_texts = _tender_clause_texts(wf)
    sheet = prompt_fact_sheet_json(wf)
    allowed = allowed_identity_names(wf)
    per_section: dict[str, list[str]] = {}

    # 第一遍：节内检查（外实体串标、事实表冲突、评分点实质响应）
    for sec in sections:
        key = str(sec.get("key") or "")
        body = str(sec.get("body") or "")
        warnings: list[str] = []
        if not body.strip() or body.strip() in ("待补", "（待补）"):
            warnings.append("正文为空或仅有占位符")
            per_section[key] = warnings
            continue
        foreign = [
            name for name in foreign_entity_names([body], allowed)
            if not _verify_org_allowed(name) and not _name_only_in_negated_context(body, name)
            and not _shares_org_suffix(name, allowed)
        ]
        for name in foreign[:3]:
            warnings.append(f"疑似外项目实体残留：{name}")
        warnings.extend(_fabrication_warnings(body, wf))
        warnings.extend(_fact_conflicts(body, sheet))
        warnings.extend(_period_fact_conflicts(body, sheet))
        sla_conflicts = _sla_fact_conflicts(body, sheet)
        warnings.extend(sla_conflicts)
        if sla_conflicts:
            warnings.extend(_sla_internal_targets(body, sheet))
        warnings.extend(_headcount_section_conflicts(body))
        warnings.extend(_team_capacity_conflicts(body, sheet))
        warnings.extend(_case_year_conflicts(body, sheet))
        warnings.extend(_stack_warnings(body, wf, sec))
        warnings.extend(_scoring_gaps(body, sec.get("rows") or []))
        warnings.extend(_clause_reference_warnings(body, clause_texts))
        warnings.extend(_leak_warnings(body, wf))
        warnings.extend(_cross_domain_warnings(body, wf))
        per_section[key] = [w for w in warnings if not _SELF_NEGATED.search(w)]

    # 第二遍：跨节同一指标数字口径互查（SLA、服务期、质保等前后矛盾）
    # ISSUE-079 纠偏：SLA 响应/驻场人数/巡检频次已由下方 dimension+severity 槽位互查精确覆盖
    # （响应 vs 到场 vs 恢复、总人数 vs 驻场人数、年度 vs 日常巡检分维度比较）。
    # 旧的关键词窗口粗查不分维度，会把「2小时到场」与「24小时恢复」、「12人团队」与「8人驻场」
    # 误报为冲突，此处将其排除，仅保留槽位未覆盖的指标（服务期/质保/人员变更报备）。
    _SLOT_COVERED_KEYWORDS = frozenset({"响应时限", "故障响应", "严重故障", "SLA", "驻场人数", "驻场人员", "驻场", "巡检频次", "巡检频率", "巡检"})
    metric_map: dict[str, dict[str, set[str]]] = {}
    for sec in sections:
        key = str(sec.get("key") or "")
        body = str(sec.get("body") or "")
        for kw, label in _CROSS_METRICS:
            if kw in _SLOT_COVERED_KEYWORDS:
                continue
            nums = _metric_commitments(body, kw)
            if nums:
                metric_map.setdefault(label, {})[key] = nums
    for label, by_key in metric_map.items():
        if len(by_key) < 2:
            continue
        all_nums: set[str] = set().union(*by_key.values())
        if len(all_nums) < 2:
            continue
        for key, nums in by_key.items():
            others = sorted(all_nums - nums)
            if others:
                per_section.setdefault(key, []).append(
                    f"跨节口径冲突：{label}本节取{'、'.join(sorted(nums)[:2])}，他节出现{'、'.join(others[:2])}"
                )

    # 跨节槽位互查：SLA 同维度同严重度、频次同维度、人数同维度才比较；
    # 全书统一且严于招标的内部目标不报警，只有口径分裂才报警。
    from icg.domain.metric_slots import cadence_slots, compare, format_interval, headcount_slots, interval_sort_key, memoized_sla_slots

    def _slot_value(slot) -> tuple[float | None, float | None, str]:
        return (slot.value.low, slot.value.high, slot.value.unit)

    sla_map: dict[tuple[str, str], dict[str, dict[tuple[float | None, float | None, str], object]]] = {}
    cadence_map: dict[str, dict[str, dict[tuple[float | None, float | None, str], object]]] = {}
    headcount_map: dict[str, dict[str, set[int]]] = {}

    def _cross_section_sla_slot(slot):
        """SLA 点值在跨节口径中按截止时限上界比较；`30分钟`/`30分钟内`/`不超过30分钟` 同形。"""
        value = slot.value
        if value.low is not None and value.low == value.high and float(value.low) > 0:
            from dataclasses import replace
            return replace(slot, value=replace(value, low=0.0))
        return slot

    for sec in sections:
        key = str(sec.get("key") or "")
        body = str(sec.get("body") or "")
        for raw_slot in memoized_sla_slots(body):
            slot = _cross_section_sla_slot(raw_slot)
            group = (slot.dimension, slot.severity)
            sla_map.setdefault(group, {}).setdefault(key, {})[_slot_value(slot)] = slot
        for slot in cadence_slots(body):
            cadence_map.setdefault(slot.dimension, {}).setdefault(key, {})[_slot_value(slot)] = slot
        for slot in headcount_slots(body):
            if slot.value.low:
                headcount_map.setdefault(slot.dimension, {}).setdefault(key, set()).add(int(slot.value.low))

    def _slot_conflicts(by_key: dict[str, dict[tuple[float | None, float | None, str], object]]) -> dict[str, tuple[list[object], list[object]]]:
        """与 redline_board._collect_numeric_conflicts 同口径：双向 compare 任一非 ok 才是真冲突。"""
        out: dict[str, tuple[list[object], list[object]]] = {}
        for key, local_map in by_key.items():
            other_map: dict[tuple[float | None, float | None, str], object] = {}
            for other_key, slots in by_key.items():
                if other_key == key:
                    continue
                for identity, slot in slots.items():
                    other_map.setdefault(identity, slot)
            bad_local: dict[tuple[float | None, float | None, str], object] = {}
            bad_other: dict[tuple[float | None, float | None, str], object] = {}
            for local_identity, local_slot in local_map.items():
                for other_identity, other_slot in other_map.items():
                    if compare(local_slot, other_slot) != "ok" or compare(other_slot, local_slot) != "ok":
                        bad_local[local_identity] = local_slot
                        bad_other[other_identity] = other_slot
            if bad_local:
                out[key] = (list(bad_local.values()), list(bad_other.values()))
        return out

    sla_labels = {"response": "SLA响应", "arrival": "故障到场", "recovery": "故障恢复"}
    severity_labels = {"critical": "严重/一级", "major": "二级", "minor": "一般/三级", "general": "通用"}
    for (dimension, severity), by_key in sla_map.items():
        if len(by_key) < 2:
            continue
        for key, (local_slots, other_slots) in _slot_conflicts(by_key).items():
            label = f"{severity_labels.get(severity, severity)}{sla_labels.get(dimension, dimension)}"
            local_values = sorted((slot.value for slot in local_slots), key=interval_sort_key)
            other_values = sorted((slot.value for slot in other_slots), key=interval_sort_key)
            local = "、".join(format_interval(v) for v in local_values[:2])
            other = "、".join(format_interval(v) for v in other_values[:2])
            per_section.setdefault(key, []).append(f"跨节口径冲突：{label}本节取{local}，他节出现{other}")

    cadence_labels = {"inspection": "巡检频次", "backup": "备份频次", "drill": "演练频次"}
    for dimension, by_key in cadence_map.items():
        if len(by_key) < 2:
            continue
        for key, (local_slots, other_slots) in _slot_conflicts(by_key).items():
            local_values = sorted((slot.value for slot in local_slots), key=interval_sort_key)
            other_values = sorted((slot.value for slot in other_slots), key=interval_sort_key)
            local = "、".join(format_interval(v) for v in local_values[:2])
            other = "、".join(format_interval(v) for v in other_values[:2])
            per_section.setdefault(key, []).append(f"跨节口径冲突：{cadence_labels.get(dimension, dimension)}本节取{local}，他节出现{other}")

    headcount_labels = {"total_team_size": "团队人数", "onsite_staff_count": "驻场人数"}
    for dimension, by_key in headcount_map.items():
        all_values = set().union(*by_key.values()) if by_key else set()
        if len(all_values) < 2:
            continue
        for key, values in by_key.items():
            others = sorted(all_values - values)
            if others:
                per_section.setdefault(key, []).append(
                    f"跨节口径冲突：{headcount_labels.get(dimension, dimension)}本节取{'、'.join(str(x) for x in sorted(values)[:2])}，他节出现{'、'.join(str(x) for x in others[:2])}"
                )

    warned = sum(1 for warns in per_section.values() if warns)
    total = sum(len(warns) for warns in per_section.values())
    return {
        "sections": per_section,
        "summary": {"checked": len(sections), "warned": warned, "warnings": total},
    }



def _leaf_verify_key(leaf: dict) -> str:
    return str(leaf.get("task_id") or leaf.get("requirement_id") or leaf.get("number") or leaf.get("key") or leaf.get("id") or "")


def _rows_for_leaf(workflow: dict, leaf: dict) -> list[dict]:
    requirements = (workflow or {}).get("requirements") or {}
    tasks = (workflow or {}).get("response_tasks") or {}
    task = tasks.get(str(leaf.get("task_id") or "")) if leaf.get("task_id") else None
    req_ids = list((task or {}).get("requirement_ids") or leaf.get("requirement_ids") or [])
    if not req_ids and leaf.get("requirement_id"):
        req_ids = [leaf.get("requirement_id")]
    return [requirements[rid] for rid in req_ids if rid in requirements]


def _verification_sections(workflow: dict, content: str, outline: dict) -> list[dict]:
    from icg.domain.technical_volume import section_body, outline_heading_markers
    from icg.domain.technical_volume import _leaves, _breadcrumb

    markers = outline_heading_markers(outline)
    sections: list[dict] = []
    for leaf in _leaves(outline):
        key = _leaf_verify_key(leaf)
        body = section_body(content or "", leaf.get("number") or "", leaf.get("title") or "", markers)
        sections.append({
            "key": key,
            "title": leaf.get("title") or "",
            "path": _breadcrumb(leaf, outline),
            "body": body,
            "rows": _rows_for_leaf(workflow, leaf),
        })
    return sections


def refresh_verification(workflow: dict, content: str, outline: dict) -> dict[str, Any]:
    """写时用最新正文全量刷新后置核验，并统一 technical_verify 形状。

    顶层保留 checked/warned/warnings 兼容旧调用，同时嵌套 summary/sections 供新调用读取；
    成功刷新会清除上一轮 error，失败由调用方显式写入 error，严禁静默吞错。
    """
    workflow = workflow or {}
    outline = outline or workflow.get("technical_outline") or {}
    sections = _verification_sections(workflow, content or "", outline)
    verified = verify_sections(workflow, sections)
    by_key = {str(k): list(v or []) for k, v in (verified.get("sections") or {}).items()}
    tasks = workflow.get("response_tasks") or {}
    bodies = {str(sec.get("key")): str(sec.get("body") or "") for sec in sections}
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    fact_sheet = prompt_fact_sheet_json(workflow)
    for key, values in by_key.items():
        task = tasks.get(key)
        if isinstance(task, dict):
            task["verify_warnings"] = list(values or [])
            task["verify_body_hash"] = _verify_cache_hash(bodies.get(key) or "", fact_sheet)
    summary = dict(verified.get("summary") or {})
    workflow["technical_verify"] = {**summary, "summary": summary, "sections": by_key}
    workflow["technical_verify"].pop("error", None)
    return workflow["technical_verify"]


def _body_hash(body: str) -> str:
    import hashlib
    return hashlib.sha256(str(body or "").encode("utf-8")).hexdigest()


def _verify_cache_hash(body: str, fact_sheet: dict | None) -> str:
    """核验缓存键：正文哈希 + 规范化事实表摘要，事实表改动后旧告警不得滞留。"""
    import hashlib
    import json
    blob = json.dumps(fact_sheet or {}, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":"))
    sheet_digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    return hashlib.sha256((str(body or "") + "\n--fact-sheet--\n" + sheet_digest).encode("utf-8")).hexdigest()


def effective_verify_warnings(workflow: dict, content: str, outline: dict) -> dict[str, list[str]]:
    """读时按正文哈希懒刷新警示；任一节过期即全书重算，保证跨节互查不失真。

    懒刷新不写回落盘；返回前始终排除人工消警，消警原文仍留在 dismissed_warnings 审计。
    """
    workflow = workflow or {}
    outline = outline or workflow.get("technical_outline") or {}
    tasks = workflow.get("response_tasks") or {}
    stored = workflow.get("technical_verify") or {}
    stored_sections = stored.get("sections") if isinstance(stored, dict) else {}
    sections = _verification_sections(workflow, content or "", outline)
    out: dict[str, list[str]] = {}
    stale = False
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    fact_sheet = prompt_fact_sheet_json(workflow)
    for sec in sections:
        key = str(sec.get("key") or "")
        task = tasks.get(key) if isinstance(tasks, dict) else None
        saved_hash = str((task or {}).get("verify_body_hash") or "")
        if saved_hash != _verify_cache_hash(str(sec.get("body") or ""), fact_sheet) or key not in (stored_sections or {}):
            stale = True
            break
    if stale:
        fresh = verify_sections(workflow, sections).get("sections") or {}
        for sec in sections:
            key = str(sec.get("key") or "")
            out[key] = [str(item) for item in fresh.get(key) or []]
    else:
        for sec in sections:
            key = str(sec.get("key") or "")
            out[key] = [str(item) for item in (stored_sections or {}).get(key) or []]
    for key, values in list(out.items()):
        task = tasks.get(key) if isinstance(tasks, dict) else None
        dismissed = set((task or {}).get("dismissed_warnings") or [])
        out[key] = [item for item in values if item not in dismissed]
    return out

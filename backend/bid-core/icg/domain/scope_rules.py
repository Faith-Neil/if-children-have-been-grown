# 为什么有这个文件：实现 PRD v1.8 §5.8.1 / §5.8.3 的 R29 本公司查重与 R30 超范围响应（APP-M2-T235～T237）。
# 它解决什么问题：
# R29：正文与本公司近 N 个月历史标书、同期在编的其他标书、“仅供参考”资料逐字比对，
#      去掉空格标点后连续 dup_min_chars 个字相同记一处重复；招标原文、注明出处的段落、英文/数字术语与命令不算。
#      只在全文检查运行（不进章节循环与分册检查）；与“仅供参考”资料重复给警告，其余给提示。只比文本，不调模型。
# R30：①非增值、非系统章节里找不到对应招标条款的段落给警告；②招标未要求的额外数值承诺（时限、次数、人数、比例、期限
#      在条款原文、招标文件、SLA 招标值与已确认事实中都找不到）给警告，须项目负责人逐条确认；增值章节只豁免①不豁免②。
#      章节循环里的②由 chapter_loop 按同一判定直接转人工（EXTRA_COMMITMENT）。

from __future__ import annotations

import re
import time
from datetime import date, datetime, timezone
from typing import Any, Iterable, NamedTuple

# ---------------------------------------------------------------------------
# 文本归一与指纹
# ---------------------------------------------------------------------------

_SPACE_PUNCT = re.compile(r"[\s\u3000，。、；：？！“”‘’（）【】《》〈〉「」『』—…·,.;:?!'\"()\[\]{}<>|\-_*#=~`^]+")
# 平台基础术语白名单：英文/数字串（产品名、命令、参数、错误码、标准号，如 MySQL、ALTER SYSTEM、TLS1.2、GB/T 22239）
_ASCII_TERM = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._/:+\-]*")
_VARIABLE = re.compile(r"\{\{[^}]*\}\}|\[(?:证|片)(?::[^\]]*)?\]")
_CITED = re.compile(r"(出处|引自|摘自|来源)\s*[:：]")
BREAK = "\u0000"


def normalize(text: str, extra_terms: Iterable[str] = ()) -> str:
    """去掉变量、空格与标点；白名单术语替换为断点，使其不参与连续相同字符计数。"""
    value = _VARIABLE.sub(BREAK, text or "")
    for term in sorted({t for t in extra_terms if t}, key=len, reverse=True):
        value = value.replace(term, BREAK)
    value = _ASCII_TERM.sub(BREAK, value)
    return _SPACE_PUNCT.sub("", value)


def grams(value: str, n: int) -> set[str]:
    out: set[str] = set()
    for segment in value.split(BREAK):
        for i in range(len(segment) - n + 1):
            out.add(segment[i:i + n])
    return out


def duplicate_runs(value: str, n: int, index: dict[str, int], excluded: set[str]) -> tuple[int, list[tuple[str, set[int]]]]:
    """返回 (重复字数, [(重复片段, 命中来源下标集合)])。片段由相邻命中的 n 字窗口合并而成。"""
    runs: list[tuple[str, set[int]]] = []
    covered = 0
    for segment in value.split(BREAK):
        i, length = 0, len(segment)
        while i <= length - n:
            gram = segment[i:i + n]
            if gram in index and gram not in excluded:
                start, sources, j = i, {index[gram]}, i + 1
                while j <= length - n and segment[j:j + n] in index and segment[j:j + n] not in excluded:
                    sources.add(index[segment[j:j + n]])
                    j += 1
                end = j - 1 + n
                runs.append((segment[start:end], sources))
                covered += end - start
                i = end
            else:
                i += 1
    return covered, runs


def paragraphs_of(content: str) -> list[str]:
    return [p for p in (content or "").split("\n")]


def _skippable(paragraph: str) -> bool:
    text = paragraph.strip()
    return (not text or text.startswith("#") or text.startswith("|") or bool(_CITED.search(text)))


def _parse_date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _months_between(earlier: date, later: date) -> int:
    return (later.year - earlier.year) * 12 + (later.month - earlier.month) - (1 if later.day < earlier.day else 0)


def dup_settings(state: Any, company_id: str) -> dict[str, Any]:
    stored = ((getattr(state, "service_stores", {}) or {}).get("company_settings") or {}).get(company_id) or {}
    if hasattr(stored, "model_dump"):
        stored = stored.model_dump()
    custom = stored.get("custom_settings") or {}
    scopes = custom.get("dup_scopes") or {}
    return {
        "min_chars": max(4, int(stored.get("dup_min_chars") or 8)),
        "history_months": max(1, int(stored.get("dup_history_months") or 24)),
        "whitelist": [str(t) for t in custom.get("dup_whitelist") or [] if str(t).strip()],
        "history": scopes.get("history", True) is not False,
        "in_progress": scopes.get("in_progress", True) is not False,
        "reference": scopes.get("reference", True) is not False,
    }


_CLOSED_PROJECT_STATUS = {"submitted", "won", "lost", "closed", "archived", "已递交", "中标", "未中标"}


def tender_text(workflow: dict) -> str:
    parts = []
    for record in (workflow.get("files") or {}).values():
        pages = record.get("pages")
        if isinstance(pages, list):
            parts.extend(str(p) for p in pages)
        elif record.get("content"):
            parts.append(str(record["content"]))
    parts.extend(str(r.get("text", "")) for r in (workflow.get("requirements") or {}).values())
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# R29 本公司查重
# ---------------------------------------------------------------------------

def check_r29(state: Any, project: Any, workflow: dict, volume: str = "all", now_ts: float | None = None):
    from .compliance_rules import ComplianceRuleIssue, ComplianceRuleResult
    from .domain import new_id

    title = "本公司查重"
    from .project_access import project_volumes
    full_text = volume == "all" or tuple(project_volumes(state, project.id)) == (volume,)  # 只写技术标：技术分册即全文
    if not full_text:
        return ComplianceRuleResult(rule_id="R29", title=title, severity="info", passed=True,
                                    finding_summary="本公司查重只在全文检查和导出前运行，不在分册检查中运行。",
                                    suggestion="运行全文检查时比对。", issues=[], details={"skipped": "volume_check"})
    settings = dup_settings(state, project.company_id)
    n = settings["min_chars"]
    today = datetime.fromtimestamp(now_ts if now_ts is not None else time.time(), tz=timezone.utc).date()

    sources: list[dict] = []
    if settings["history"] or settings["reference"]:
        for item in state.library.values():
            if item.get("company_id") != project.company_id or not str(item.get("content") or "").strip():
                continue
            if item.get("type") == "history" and settings["history"]:
                submitted = _parse_date(item.get("submitted_on"))
                if submitted is not None and _months_between(submitted, today) > settings["history_months"]:
                    continue
                sources.append({"kind": "history", "id": item["id"], "name": item.get("name", ""),
                                "submitted_on": item.get("submitted_on"), "text": item["content"],
                                "note": "" if submitted else "递交日期未登记，按在比对年限内处理"})
            elif item.get("source_tier") == "reference" and settings["reference"]:
                sources.append({"kind": "reference", "id": item["id"], "name": item.get("name", ""), "text": item["content"]})
    if settings["in_progress"]:
        for other in state.projects.values():
            if (other.id == project.id or other.company_id != project.company_id or getattr(other, "is_archived", False)
                    or str(getattr(other, "status", "")).lower() in _CLOSED_PROJECT_STATUS):
                continue
            text = "\n".join(c.content or "" for c in state.chapters.values() if c.project_id == other.id)
            if text.strip():
                sources.append({"kind": "in_progress", "id": other.id, "name": other.name, "text": text})

    index: dict[str, int] = {}
    for position, source in enumerate(sources):
        for paragraph in paragraphs_of(source["text"]):
            for gram in grams(normalize(paragraph, settings["whitelist"]), n):
                current = index.get(gram)
                # 同一片段既出现在“仅供参考”资料又出现在历史标书时，按更严重的“仅供参考”报
                if current is None or (sources[current]["kind"] != "reference" and source["kind"] == "reference"):
                    index[gram] = position
    excluded = grams(normalize(tender_text(workflow), settings["whitelist"]), n)

    issues = []
    total_chars = dup_chars = 0
    chapters = [c for c in state.chapters.values() if c.project_id == project.id]
    for chapter in chapters:
        for paragraph_index, paragraph in enumerate(paragraphs_of(chapter.content)):
            normalized = normalize(paragraph, settings["whitelist"])
            if _skippable(paragraph):
                continue
            total_chars += len(normalized.replace(BREAK, ""))
            covered, runs = duplicate_runs(normalized, n, index, excluded)
            if not runs:
                continue
            dup_chars += covered
            hit = sorted({i for _, s in runs for i in s})
            kinds = {sources[i]["kind"] for i in hit}
            severity = "warning" if "reference" in kinds else "info"
            targets = [{"kind": sources[i]["kind"], "id": sources[i]["id"], "name": sources[i]["name"],
                        "submitted_on": sources[i].get("submitted_on"), "note": sources[i].get("note", "")} for i in hit]
            label = {"reference": "“仅供参考”资料", "history": "本公司历史标书", "in_progress": "本公司在编标书"}
            names = "、".join(f"{label[t['kind']]}《{t['name']}》" for t in targets[:3])
            length = max(1, len(normalized.replace(BREAK, "")))
            issues.append(ComplianceRuleIssue(
                id=new_id("issue"), rule_id="R29", code="COMPANY_DUPLICATE_TEXT", severity=severity,
                message=f"《{chapter.title}》第 {paragraph_index + 1} 段与{names}重复 {covered} 字（占本段 {round(covered * 100 / length)}%）。",
                chapter_id=chapter.id,
                details={"paragraph_index": paragraph_index, "quote": paragraph.strip()[:120],
                         "fragments": [text for text, _ in runs][:5], "dup_char_count": covered,
                         "targets": targets, "dup_params_snapshot": {k: settings[k] for k in ("min_chars", "history_months")}},
            ).to_dict())
    passed = not issues
    worst = "warning" if any(i["severity"] == "warning" for i in issues) else "info"
    return ComplianceRuleResult(
        rule_id="R29", title=title, severity="info" if passed else worst, passed=passed,
        finding_summary=("未发现与本公司历史标书、在编标书或“仅供参考”资料的连续重复。" if passed else
                         f"{len(issues)} 个段落存在连续 {n} 字以上重复，全文重复 {dup_chars} 字。"),
        suggestion=("" if passed else "局部改写重复段落，或换用方案片段的替代版本；与“仅供参考”资料重复须项目负责人填写理由放行。"),
        issues=[i for i in issues],
        details={"compared_sources": len(sources), "min_chars": n, "history_months": settings["history_months"],
                 "dup_chars": dup_chars, "total_chars": total_chars,
                 "full_text_ratio": round(dup_chars / total_chars, 4) if total_chars else 0.0},
    )


# ---------------------------------------------------------------------------
# R30 超范围响应
# ---------------------------------------------------------------------------

_NUMBER_UNIT = re.compile(
    r"(?<![0-9.])(\d+(?:\.\d+)?)\s*(毫秒|秒|分钟|小时|个工作日|工作日|自然日|天|日|周|个月|月|年|次|人|名|台|套|%|％|课时)")
_UNIT_NORMAL = {"个工作日": "工作日", "自然日": "日", "天": "日", "个月": "月", "名": "人", "％": "%"}
# 数字后面跟这些字说明不是承诺（日期、章节号、产品型号）
_NON_COMMITMENT_AFTER = re.compile(r"^(?:月\d|年\d|年度|年版|月份|日\d)")
_YEAR = re.compile(r"^(19|20)\d\d$")


class NumericCommitment(NamedTuple):
    value: str
    unit: str
    raw: str
    semantic: str
    start: int
    end: int


_HARD_PROMISE = re.compile(r"承诺|保证|保障.*达到|确保.*达到|赔偿|不少于|不低于|不超过|最长|最短|须在|必须在|免费|对外(?:承诺|保证)")
_ENGINEERING = re.compile(r"阈值|告警|水位|CPU|内存|磁盘|存储空间|使用率|利用率|缓存|队列|连接池|采样|重试|轮询|超时参数|慢查询|锁等待|日志保留|监控指标|负载|压测|配置项|可配置|参考值|示例", re.I)
_EXAMPLE = re.compile(r"示例|例如|举例|假设|模拟|样例|仅供参考|参考值")
_BACKGROUND = re.compile(r"历史平均|过往记录|背景数据|现状|既有|招标原文|采购要求|上年度")
_SLA = re.compile(r"SLA|RTO|响应|受理|应答|到场|抵达|恢复(?:服务|业务|系统|运行)?|排除故障|故障修复", re.I)
_STAFF = re.compile(r"驻场|驻点|人员|人数|团队|工程师|项目经理|项目负责人|技术负责人|技术主管|技术员|人力|派遣|工作人员")
_WARRANTY = re.compile(r"质保|保修|维保期|保固")
_DURATION = re.compile(r"服务期|服务期限|工期|履约期|服务周期|交付|交货|完工|上线|验收|驻场|驻点")
_FREQUENCY = re.compile(r"巡检|巡查|培训|演练|备份|会议|回访|报告|检查|服务|考核|驻场|驻点|每(?:日|天|周|月|季(?:度)?|半年|年)|次\s*/(?:日|天|周|月|季(?:度)?|半年|年)")
_PERCENT_COMMITMENT = re.compile(r"可用率|可用性|满意度|成功率|通过率|达成率|合格率|修复率|履约率|完成率|赔偿|违约")


def _number_semantic(context: str, unit: str) -> str:
    hard = bool(_HARD_PROMISE.search(context))
    # Comparators are commitments only in a delivery/metric context, not simply
    # when attached to any engineering parameter. Explicit conditional examples
    # remain references unless the same sentence promises an external result.
    explicit_reference = bool(_EXAMPLE.search(context) or re.search(r"建议|可配置|(?:配置|参数|技术|工程)参考|供参考|按实际(?:情况|配置)|内部(?:目标|参考)", context))
    if explicit_reference and not re.search(r"承诺|保证|赔偿|须在|必须|免费|对外|履约", context):
        hard = False
    bounded = bool(re.search(r"≤|≥|[<>]=?|以内|内(?:响应|恢复|闭环|完成)|不超过|不少于|不低于", context))
    if unit in ("毫秒", "秒", "分钟", "小时", "工作日", "日", "周", "月", "年"):
        if re.search(r"日志(?:存储|留存|保留|归档)|(?:保留|留存|存储)日志", context) and (hard or (bounded and not explicit_reference)):
            return "retention"
        if re.search(r"闭环|结案", context) and (hard or (bounded and not explicit_reference)):
            return "closure"
        if re.search(r"RTO", context, re.I) and (hard or not explicit_reference):
            return "rto"
        if re.search(r"响应(?:时间|时延)|查询(?:时间|时延)|系统(?:时延|延迟)|延迟|时延", context) and (hard or (bounded and not explicit_reference)):
            # Performance latency is not a fault-response SLA.
            if not re.search(r"故障|报修|服务请求|到场|恢复", context):
                return "latency"
    if unit == "人" and _STAFF.search(context):
        return "staff"
    if unit in ("台", "套") and re.search(r"资产|设备|主机|服务器|存储|交换机|路由器|数据库|系统", context):
        return "asset_quantity"
    if re.search(r"培训|授课", context) and unit in ("小时", "日", "工作日", "周", "月", "年") and not _SLA.search(context) and not _WARRANTY.search(context):
        return "training_duration"
    if _WARRANTY.search(context) and unit in ("日", "工作日", "周", "月", "年"):
        return "warranty"
    if unit in ("毫秒", "秒", "分钟", "小时", "工作日", "日", "周", "月", "年"):
        if _DURATION.search(context) and not _SLA.search(context):
            return "duration"
        if _SLA.search(context):
            if explicit_reference and not hard and not re.search(r"履约|服务承诺|必须|须在", context):
                return "engineering_reference"
            if _ENGINEERING.search(context) and not hard and not re.search(r"SLA|服务响应|故障响应|到场|抵达|故障恢复|业务恢复", context, re.I):
                return "engineering_reference"
            if _EXAMPLE.search(context) and not hard and not re.search(r"履约|服务承诺|必须|须在", context):
                return "engineering_reference"
            return "sla"
    if unit == "%" and _PERCENT_COMMITMENT.search(context):
        return "performance"
    if unit in ("次", "课时") and _FREQUENCY.search(context):
        if _ENGINEERING.search(context) and not hard and not re.search(r"每(?:日|天|周|月|季度|年)|定期", context):
            return "engineering_reference"
        return "frequency"
    if re.search(r"赔偿|违约|罚款", context):
        return "commercial"
    if _ENGINEERING.search(context) and not hard and not re.search(r"对外承诺|履约承诺|SLA", context, re.I):
        return "engineering_reference"
    if (_EXAMPLE.search(context) or _BACKGROUND.search(context)) and not hard:
        return "background"
    return "other_commitment" if hard else "unknown"


_PERIOD_ROLE = (
    ("warranty", re.compile(r"(?:质保|保修|保固|维保)(?:服务期限|服务期|期限|期|服务)?")),
    ("duration", re.compile(r"服务期限|服务期|服务周期|工期|履约期|交付|交货|完工|上线|验收|驻场|驻点")),
)
_PERIOD_COORDINATOR = re.compile(r"且|并|以及|同时|另外|另行|或|及|和|与")


def _near_period_role(left: str, right: str) -> str:
    """For mixed unpunctuated obligations, bind each quantity to its nearest role.

    A label between another quantity and this one is a possible local label; a
    label beyond a competing number belongs to that other quantity. Coordination
    words penalize an attachment across the joined obligation. Prefix wins ties.
    """
    previous = list(_NUMBER_UNIT.finditer(left))
    if previous:
        left = left[previous[-1].end():]
    next_number = _NUMBER_UNIT.search(right)
    if next_number:
        right = right[:next_number.start()]
    candidates = []

    def labels(text: str):
        # "质保服务期" is one warranty role, not a nested generic service period.
        warranty_spans = [match.span() for match in _PERIOD_ROLE[0][1].finditer(text)]
        for role, pattern in _PERIOD_ROLE:
            for match in pattern.finditer(text):
                if role == "duration" and any(match.start() < end and start < match.end() for start, end in warranty_spans):
                    continue
                yield role, match

    for role, match in labels(left):
        gap = left[match.end():]
        candidates.append((bool(_PERIOD_COORDINATOR.search(gap)), len(gap), 0, role))
    for role, match in labels(right):
        gap = right[:match.start()]
        candidates.append((bool(_PERIOD_COORDINATOR.search(gap)), len(gap), 1, role))
    return min(candidates)[-1] if candidates else ""


def numeric_commitments(text: str, *, admission_sla: bool = False) -> list[NumericCommitment]:
    """Keep original offsets and distinguish actual promises from engineering references.

    The generation SLA admission also understands the shared metric parser's Chinese
    numerals. Keep ordinary R30 extraction's existing public number vocabulary.
    """
    raw = str(text or "")
    clean = _VARIABLE.sub(lambda m: " " * len(m.group(0)), raw)
    clean = re.sub(r"\[(?:待人工补充|待商务确认|资质占位符|标:)[^\]]*\]", lambda m: " " * len(m.group(0)), clean)
    found = []
    pattern = _NUMBER_UNIT
    if admission_sla:
        from icg.domain.metric_slots import _NUM, _CN_NUM
        # Arabic numbers can follow 一 in ordinary prose (“统一60分钟”), while
        # Chinese tokens must not be partial suffixes of mixed numeral runs.
        cn = re.escape("".join(_CN_NUM))
        boundary = r"(?:(?<![0-9.])(?=\d)|(?<![0-9." + cn + r"])(?=[" + cn + r"]))"
        pattern = re.compile(boundary + r"(" + _NUM + r")\s*"
                             r"(毫秒|秒|ms(?![A-Za-z])|s(?![A-Za-z])|分钟|小时|钟头|个工作日|工作日|自然日|天|日|周|个月|月|年|次|人|名|台|套|%|％|课时)")
    for match in pattern.finditer(clean):
        value, unit = match.group(1), match.group(2)
        if unit == "年" and _YEAR.match(value):
            continue
        if _NON_COMMITMENT_AFTER.match(clean[match.end(1):match.end(1) + 3].lstrip()):
            continue
        prefix, suffix = clean[:match.start()], clean[match.end():]
        left = re.split(r"[。；;，,！？!?\n|]", prefix)[-1]
        right = re.split(r"[。；;，,！？!?\n|]", suffix, maxsplit=1)[0]
        context = left[-36:] + match.group(0) + right[:36]
        if not (left + right).strip() or re.fullmatch(r"\s*(?:≤|≥|[<>]=?|不超过|不少于|不低于|最多|至少)?\s*(?:以内|以上|以下)?\s*", left + right):
            cells = prefix.rsplit("\n", 1)[-1].split("|")
            if len(cells) >= 2 and not _NUMBER_UNIT.search(cells[-2]):
                context = cells[-2].strip() + " " + context
        normalized_unit = _UNIT_NORMAL.get(unit, unit)
        if unit in ("钟头", "ms", "s"):
            normalized_unit = {"钟头": "小时", "ms": "毫秒", "s": "秒"}[unit]
        semantic = _number_semantic(context, normalized_unit)
        if admission_sla:
            # Admission only: do not change R30's public classification semantics.
            # A combined clause can specify both a warranty and service period.
            if (normalized_unit in ("日", "工作日", "周", "月", "年")
                    and semantic in ("warranty", "duration")
                    and _WARRANTY.search(context) and _DURATION.search(context)):
                semantic = _near_period_role(left[-36:], right[:36]) or semantic
            # SLA_DIMENSIONS also covers incident reports, patch implementation and
            # remediation plans; their exact slot/grade is checked by sla_context.
            if semantic in ("unknown", "other_commitment") and normalized_unit in ("毫秒", "秒", "分钟", "小时", "工作日", "日"):
                from icg.domain.metric_slots import SLA_DIMENSIONS
                if any(word in context for words in SLA_DIMENSIONS.values() for word in words):
                    semantic = "sla"
        normalized_value = value.rstrip("0").rstrip(".") if "." in value else value
        if admission_sla and not re.fullmatch(r"\d+(?:\.\d+)?", value):
            from icg.domain.metric_slots import _num
            number = _num(value)
            if number is None:
                continue
            normalized_value = f"{number:g}"
        found.append(NumericCommitment(normalized_value, normalized_unit, raw[match.start():match.end()], semantic, match.start(), match.end()))
    return found


def commitments_in(text: str, *, include_reference: bool = False) -> list[tuple[str, str, str]]:
    return [(item.value, item.unit, item.raw) for item in numeric_commitments(text)
            if include_reference or item.semantic not in ("engineering_reference", "background")]


def tender_number_basis(state: Any, project: Any, workflow: dict) -> set[tuple[str, str]]:
    """招标依据中出现过的（数值, 单位）：条款原文与响应依据、招标文件全文、SLA 招标值、已确认项目事实。"""
    basis = {(v, u) for v, u, _ in commitments_in(tender_text(workflow))}
    for fact in (workflow.get("facts") or {}).values():
        if fact.get("status") == "confirmed":
            basis |= {(v, u) for v, u, _ in commitments_in(str(fact.get("value", "")))}
    try:
        from .sla import public_sla
        for row in public_sla(state, project.id).get("rows", []):
            if row.get("requirement_id") or row.get("tender_required_value") not in (None, ""):
                for key, unit_key in (("tender_required_value", "tender_unit"), ("project_value", "project_unit")):
                    value = row.get(key)
                    if value not in (None, ""):
                        basis |= {(v, u) for v, u, _ in commitments_in(f"{value}{row.get(unit_key) or ''}")}
    except Exception:  # SLA 未建立时只按条款与事实判定
        pass
    return basis


def _value_added(workflow: dict, chapter_id: str) -> bool:
    meta = (workflow.get("outline_plans") or {}).get(chapter_id) or {}
    plan = ((workflow.get("writing_plan") or {}).get("chapters") or {}).get(chapter_id) or {}
    return bool(meta.get("value_added") or plan.get("value_added") or meta.get("chapter_type") == "value_added")


def _system_chapter(workflow: dict, chapter: Any) -> bool:
    # Only a recorded, deterministic, unchanged system-generated result is
    # exempt. Titles such as “系统架构” and inferred/explicit type labels are
    # not proof of exemption. Changed or unrecorded text is always inspected.
    record = (workflow.get("system_chapters") or {}).get(chapter.id)
    return bool(isinstance(record, dict) and record.get("fingerprint")
                and record.get("kind") in ("review_index", "proof_list")
                and record.get("content") == (chapter.content or ""))


def _bigrams(text: str) -> set[str]:
    value = normalize(text).replace(BREAK, "")
    return {value[i:i + 2] for i in range(len(value) - 1)}


def check_r30(state: Any, project: Any, workflow: dict, volume: str = "all"):
    from .compliance_rules import ComplianceRuleIssue, ComplianceRuleResult
    from .domain import new_id

    basis = tender_number_basis(state, project, workflow)
    from .technical_volume import evaluate_generated_claims
    from .evidence_gate import enterprise_materials_view
    from hashlib import sha256
    requirements = list((workflow.get("requirements") or {}).values())
    issues = []
    checked = 0
    checked_chars = 0
    candidates = 0
    claim_findings = 0
    scans = []
    materials = None
    for chapter in state.chapters.values():
        if chapter.project_id != project.id or (volume != "all" and chapter.volume != volume):
            continue
        content = chapter.content or ""
        if not content.strip():
            scans.append({"chapter_id": chapter.id, "status": "skipped", "reason": "empty_body"})
            continue
        if all(not line.strip() or re.match(r"^\s*#{1,6}\s+[^\n]+$", line) for line in content.splitlines()):
            scans.append({"chapter_id": chapter.id, "status": "skipped", "reason": "heading_only"})
            continue
        if _system_chapter(workflow, chapter):
            scans.append({"chapter_id": chapter.id, "status": "skipped", "reason": "verified_system_generated"})
            continue
        checked += 1
        scan = {"chapter_id": chapter.id, "status": "scanned", "chars": len(content),
                "body_hash": sha256(content.encode("utf-8")).hexdigest()}
        scans.append(scan)
        checked_chars += len(content)
        paragraphs = paragraphs_of(content)
        value_added = _value_added(workflow, chapter.id)
        recorded = (workflow.get("system_chapters") or {}).get(chapter.id) or {}
        deterministic_response = bool(recorded.get("fingerprint") and recorded.get("content") == content)
        rows = [r for r in requirements if r.get("chapter_id") == chapter.id and r.get("status") != "rejected"]
        row_grams: set[str] = set()
        for row in rows:
            row_grams |= _bigrams(f"{row.get('text', '')}{row.get('response', '')}{row.get('confirmed_response', '')}")
        body = [i for i, p in enumerate(paragraphs) if p.strip() and not p.strip().startswith(("#", "|"))]
        # ① 无对应条款的段落（增值章节豁免）。章节开头概述、结尾总结、过渡短句对应本节整体。
        if not value_added and not deterministic_response:
            if not rows and body:
                issues.append(ComplianceRuleIssue(
                    id=new_id("issue"), rule_id="R30", code="SCOPE_CHAPTER_WITHOUT_CLAUSE", severity="warning",
                    message=f"《{chapter.title}》没有对应的招标条款；若为增值内容，请在写作方案中标为增值章节。",
                    chapter_id=chapter.id, details={"paragraph_count": len(body)}).to_dict())
            elif rows:
                for i in body[1:-1] if len(body) > 2 else []:
                    text = paragraphs[i].strip()
                    own = _bigrams(text)
                    if len(own) < 15:
                        continue  # 过渡短句
                    overlap = len(own & row_grams) / len(own)
                    # Literal overlap is not proof that an engineering method is out of scope.
                    # Only an explicit obligation merits a paragraph scope warning.
                    if overlap < 0.12 and _HARD_PROMISE.search(text) and any(
                        item.semantic in ("sla", "staff", "warranty", "duration", "training_duration", "performance", "commercial", "other_commitment")
                        for item in numeric_commitments(text, admission_sla=True)):
                        issues.append(ComplianceRuleIssue(
                            id=new_id("issue"), rule_id="R30", code="SCOPE_PARAGRAPH_WITHOUT_CLAUSE", severity="warning",
                            message=f"《{chapter.title}》第 {i + 1} 段找不到对应的招标条款，可能是超范围内容。",
                            chapter_id=chapter.id,
                            details={"paragraph_index": i, "quote": text[:120], "overlap": round(overlap, 3)}).to_dict())
        # ② 额外数值承诺（增值章节同样检查）
        # Scan the complete body once, preserving verified tender-table column context.
        try:
            if materials is None:
                materials = enterprise_materials_view(state, project.id, workflow)
            findings = evaluate_generated_claims(content, rows, workflow, materials, diagnostics=scan)
        except Exception as exc:
            # No raw exception/log/secret and no false green.
            scan.update(status="error", reason=type(exc).__name__)
            issues.append(ComplianceRuleIssue(
                id=new_id("issue"), rule_id="R30", code="CLAIM_CHECK_INCOMPLETE", severity="blocker",
                message=f"《{chapter.title}》事实承诺核验未完成，请重新检查。",
                chapter_id=chapter.id, details={"error_type": type(exc).__name__}).to_dict())
            continue
        pending_pattern = re.compile(r"\[待商务确认[^\]\n]*\]")
        pending = list(pending_pattern.finditer(content))
        scan["pending_claims"] = len(pending)
        scan["findings"] = len(findings) + len(pending)
        candidates += scan["numeric_candidates"]
        claim_findings += scan["findings"]
        offset = 0
        for i, paragraph in enumerate(paragraphs):
            end = offset + len(paragraph)
            local = [f for f in findings if offset <= f["span"][0] < end]
            extra = [("", "", f["excerpt"]) for f in local
                     if f.get("semantic") not in ("private_capability", "private_contact", "commercial_claim", "payment_schedule", "warranty_minimum_gap")]
            commercial = [f["excerpt"] for f in local if f.get("semantic") == "commercial_claim"]
            schedules = [f for f in local if f.get("semantic") == "payment_schedule"]
            warranty_gaps = [f for f in local if f.get("semantic") == "warranty_minimum_gap"]
            contacts = [f for f in local if f.get("semantic") == "private_contact"]
            capabilities = [f for f in local if f.get("semantic") == "private_capability"]
            pending_local = [m for m in pending if offset <= m.start() < end]
            offset = end + 1
            if pending_local:
                issues.append(ComplianceRuleIssue(
                    id=new_id("issue"), rule_id="R30", code="CLAIM_CONFIRMATION_PENDING", severity="blocker",
                    message=f"《{chapter.title}》仍有待确认的履约承诺，不能视为核验通过。",
                    chapter_id=chapter.id, details={"paragraph_index": i, "quote": paragraph.strip(),
                        "spans": [list(m.span()) for m in pending_local]}).to_dict())
            for capability in capabilities:
                issues.append(ComplianceRuleIssue(
                    id=new_id("issue"), rule_id="R30", code="PRIVATE_CAPABILITY_UNVERIFIED", severity="warning",
                    message=f"《{chapter.title}》存在缺少有效本公司材料支持的企业能力断言。",
                    chapter_id=chapter.id, details={"paragraph_index": i, "quote": capability["sentence"],
                        "span": capability["span"]}).to_dict())
            for contact in contacts:
                issues.append(ComplianceRuleIssue(
                    id=new_id("issue"), rule_id="R30", code="PRIVATE_CONTACT_UNVERIFIED", severity="warning",
                    message=f"《{chapter.title}》存在没有企业材料支持的服务联系方式。",
                    chapter_id=chapter.id, details={"paragraph_index": i, "quote": contact["sentence"],
                        "span": contact["span"]}).to_dict())
            for gap in warranty_gaps:
                issues.append(ComplianceRuleIssue(
                    id=new_id("issue"), rule_id="R30", code="WARRANTY_MINIMUM_UNANSWERED", severity="warning",
                    message=f"《{chapter.title}》尚未明确响应招标最低质保期限。",
                    chapter_id=chapter.id, requirement_id=gap.get("requirement_id"),
                    details={"paragraph_index": i, "quote": gap["sentence"],
                             "source_quote": gap["excerpt"], "expected": gap["expected"]}).to_dict())
            for schedule in schedules:
                issues.append(ComplianceRuleIssue(
                    id=new_id("issue"), rule_id="R30", code="PAYMENT_SCHEDULE_CONFLICT", severity="blocker",
                    message=f"《{chapter.title}》{schedule['message']}",
                    chapter_id=chapter.id, details={"paragraph_index": i, "quote": schedule["sentence"],
                        "span": schedule["span"], "status": schedule["status"], "expected_events": schedule["expected_events"],
                        "observed_events": schedule["observed_events"]}).to_dict())
            if commercial:
                issues.append(ComplianceRuleIssue(
                    id=new_id("issue"), rule_id="R30", code="EXTRA_COMMERCIAL_COMMITMENT", severity="warning",
                    message=f"《{chapter.title}》第 {i + 1} 段增加了未获依据的商务责任：{'、'.join(dict.fromkeys(commercial))}。",
                    chapter_id=chapter.id, details={"paragraph_index": i, "quote": paragraph.strip(),
                                                    "values": list(dict.fromkeys(commercial)), "value_added_chapter": value_added,
                                                    "claims": [{"span": f["span"], "sentence": f["sentence"], "semantic": f["semantic"]}
                                                               for f in local if f.get("semantic") == "commercial_claim"]}).to_dict())
            if not extra:
                continue
            seen = []
            for v, u, raw in extra:
                if raw not in seen:
                    seen.append(raw)
            issues.append(ComplianceRuleIssue(
                id=new_id("issue"), rule_id="R30", code="EXTRA_NUMERIC_COMMITMENT", severity="warning",
                message=f"《{chapter.title}》第 {i + 1} 段承诺了招标未要求的数值：{'、'.join(seen[:5])}；须项目负责人逐条确认保留或删除。",
                chapter_id=chapter.id,
                details={"paragraph_index": i, "quote": paragraph.strip(), "values": seen,
                         "claims": [{"span": f["span"], "sentence": f["sentence"], "semantic": f["semantic"]}
                                    for f in local if f.get("semantic") not in ("private_capability", "private_contact", "commercial_claim", "payment_schedule", "warranty_minimum_gap")],
                         "value_added_chapter": value_added}).to_dict())
    status = "incomplete" if any(s["status"] == "error" for s in scans) else ("complete" if checked else "not_applicable")
    passed = status == "complete" and not issues
    worst = "blocker" if any(i["severity"] == "blocker" for i in issues) else "warning" if issues else "info"
    return ComplianceRuleResult(
        rule_id="R30", title="超范围响应", severity=worst, passed=passed,
        finding_summary=("未发现无条款段落或招标未要求的数值承诺。" if passed else
                         ("没有可核验的正文，不适用本次承诺核验。" if status == "not_applicable" else
                          "事实承诺核验未完整执行。" if status == "incomplete" else f"发现 {len(issues)} 处超范围响应。")),
        suggestion=("" if passed or status == "not_applicable" else "删除与招标无关的内容；额外数值承诺由项目负责人逐条确认保留（填写理由）或删除。"),
        issues=issues, details={"checked_chapters": sum(s["status"] == "scanned" for s in scans),
            "attempted_chapters": checked, "tender_number_basis": len(basis),
            "scan_status": status, "rules_version": "claim-v1",
            "analyzed_chars": sum(s.get("chars", 0) for s in scans if s["status"] == "scanned"),
            "attempted_chars": checked_chars,
            "numeric_candidates": candidates, "claim_findings": claim_findings, "chapter_scans": scans},
    )

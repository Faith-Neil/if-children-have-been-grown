# 为什么有这个文件：把 SLA、人数、周期频次等量化承诺解析成可比较的通用槽位。
# 它解决什么问题：核验器不能再用“数字不等即冲突”的粗糙逻辑，必须按维度、严重度和比较方向判断。
from __future__ import annotations

import re
import threading
from dataclasses import dataclass

SLA_DIMENSIONS = {
    "response": ("响应", "受理", "回应", "电话支持"),
    "arrival": ("到场", "到达现场", "到达", "赶到", "上门"),
    "recovery": ("恢复", "解决", "修复", "排除", "处理完毕"),
    "patch": ("漏洞修补", "漏洞修复", "修补漏洞", "修复漏洞", "补丁实施", "实施补丁", "安装补丁", "补丁安装", "打补丁"),
    "remediation_plan": ("修复方案", "解决方案", "制定方案"),
    "incident_report": ("提交事故报告", "提交故障报告", "提交RCA报告", "提交 RCA 报告", "提交根因分析报告", "完成根因分析", "提交事故/RCA报告"),

}
SEVERITY = {
    "critical": ("一级", "严重", "重大", "紧急", "特急", "P1"),
    "major": ("二级", "较大", "较严重", "P2"),
    "minor": ("三级", "四级", "一般", "普通", "轻微", "P3", "P4"),
}
DIRECTIONS = {
    "response": "upper", "arrival": "upper", "recovery": "upper",
    "patch": "upper", "remediation_plan": "upper", "incident_report": "upper",
    "log_retention": "lower", "total_team_size": "lower", "onsite_staff_count": "lower",
    "inspection": "lower", "backup": "lower", "drill": "lower",
    "service_period": "lower", "warranty_period": "lower",
}
_CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
_NUM = r"(?:\d+(?:\.\d+)?|[零一二两三四五六七八九十]+)"


@dataclass(frozen=True)
class Interval:
    low: float | None
    high: float | None
    unit: str
    raw: str = ""

    @property
    def value(self) -> float | None:
        return self.high if self.low == self.high else None


@dataclass(frozen=True)
class Slot:
    kind: str
    dimension: str
    severity: str
    value: Interval
    quote: str
    scope: str = ""
    direction: str = ""

    def normalized_direction(self) -> str:
        return self.direction or DIRECTIONS.get(self.dimension, "interval")


def _num(text: str) -> float | None:
    value = str(text or "").strip()
    if not value:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        return float(value)
    if value in _CN_NUM:
        return float(_CN_NUM[value])
    if value.startswith("十") and len(value) == 2 and value[1] in _CN_NUM:
        return float(10 + _CN_NUM[value[1]])
    if len(value) == 2 and value[0] in _CN_NUM and value[1] == "十":
        return float(_CN_NUM[value[0]] * 10)
    if len(value) == 3 and value[1] == "十" and value[0] in _CN_NUM and value[2] in _CN_NUM:
        return float(_CN_NUM[value[0]] * 10 + _CN_NUM[value[2]])
    return None


def _duration_unit(unit: str) -> tuple[float, str] | None:
    table = {
        "分钟": (1.0, "minute"), "分": (1.0, "minute"), "小时": (60.0, "minute"), "钟头": (60.0, "minute"),
        "个工作日": (1440.0, "minute"), "工作日": (1440.0, "minute"), "自然日": (1440.0, "minute"), "天": (1440.0, "minute"), "日": (1440.0, "minute"),
    }
    return table.get(unit)


def _period_unit(unit: str) -> tuple[float, str] | None:
    table = {"天": (1.0, "day"), "日": (1.0, "day"), "工作日": (1.0, "day"), "周": (7.0, "day"), "个月": (30.0, "day"), "月": (30.0, "day"), "年": (365.0, "day")}
    return table.get(unit)


def _bounded(low_text: str, high_text: str | None, factor: float, unit: str, raw: str, lower_bound: bool = False, upper_bound: bool = False) -> Interval | None:
    low = _num(low_text)
    high = _num(high_text or low_text)
    if low is None or high is None:
        return None
    low *= factor
    high *= factor
    if upper_bound:
        return Interval(0.0, high, unit, raw)
    if lower_bound:
        return Interval(low, None, unit, raw)
    return Interval(min(low, high), max(low, high), unit, raw)


def parse_interval(text: str, unit_class: str = "duration") -> Interval | None:
    """解析单值、区间与不少于/不超过表达；单位归一为 minute/day/person/per_year。"""
    value = str(text or "").strip()
    if not value:
        return None
    # 7×24/5×8/7天*24小时是服务时间窗口，不是响应/到场/恢复时限。
    if re.search(r"\d+\s*(?:天\s*)?[×xX*]\s*\d+\s*小时", value):
        value = re.sub(r"\d+\s*(?:天\s*)?[×xX*]\s*\d+\s*小时", "", value)
        if not re.search(r"\d+(?:\.\d+)?\s*(?:分钟|分|小时|钟头|工作日|自然日|天|日)", value):
            return None
    if unit_class == "frequency":
        return parse_frequency(value)
    if unit_class == "person":
        match = re.search(_NUM + r"\s*(?:[-–—~～至]\s*" + _NUM + r"\s*)?(?:人|名|位)", value)
        if not match:
            return None
        nums = re.findall(_NUM, match.group(0))[:2]
        return _bounded(nums[0], nums[1] if len(nums) > 1 else None, 1.0, "person", match.group(0))
    converter = _duration_unit if unit_class == "duration" else _period_unit
    units = "分钟|分|小时|钟头|个工作日|工作日|自然日|天|日" if unit_class == "duration" else "个工作日|工作日|自然日|周|个月|月|年|天|日"
    pattern = re.compile(
        r"(不少于|不低于|至少|以上|不超过|以内|至多|最多)?\s*(" + _NUM + r")\s*(?:[-–—~～至]\s*(" + _NUM + r"))?\s*(" + units + r")"
    )
    match = pattern.search(value)
    if not match:
        return None
    converted = converter(match.group(4))
    if not converted:
        return None
    factor, unit = converted
    qualifier = match.group(1) or ""
    return _bounded(
        match.group(2), match.group(3), factor, unit, match.group(0),
        lower_bound=qualifier in {"不少于", "不低于", "至少", "以上"},
        upper_bound=qualifier in {"不超过", "以内", "至多", "最多"},
    )


def parse_frequency(text: str) -> Interval | None:
    """把每日/每周/每月/每年 N 次归一为次/年；支持每年1-2次区间。"""
    value = str(text or "")
    match = re.search(r"每(日|天|周|月|季度|半年|年)\s*(" + _NUM + r")\s*(?:[-–—~～至]\s*(" + _NUM + r"))?\s*次", value)
    if match:
        base = {"日": 365.0, "天": 365.0, "周": 52.0, "月": 12.0, "季度": 4.0, "半年": 2.0, "年": 1.0}[match.group(1)]
        low = _num(match.group(2))
        high = _num(match.group(3) or match.group(2))
        if low is None or high is None:
            return None
        return Interval(low * base, high * base, "per_year", match.group(0))
    match = re.search(r"每(日|天|周|月|季度|半年|年)[^。；，,]{0,12}?(" + _NUM + r")?\s*次", value)
    if match:
        base = {"日": 365.0, "天": 365.0, "周": 52.0, "月": 12.0, "季度": 4.0, "半年": 2.0, "年": 1.0}[match.group(1)]
        count = _num(match.group(2) or "一")
        if count is not None:
            return Interval(count * base, count * base, "per_year", match.group(0))
    match = re.search(r"(" + _NUM + r")\s*(?:[-–—~～至]\s*(" + _NUM + r"))?\s*次\s*/\s*(日|天|周|月|季度|半年|年)", value)
    if match:
        base = {"日": 365.0, "天": 365.0, "周": 52.0, "月": 12.0, "季度": 4.0, "半年": 2.0, "年": 1.0}[match.group(3)]
        low = _num(match.group(1)); high = _num(match.group(2) or match.group(1))
        if low is not None and high is not None:
            return Interval(low * base, high * base, "per_year", match.group(0))
    return None


def _severity(text: str) -> str:
    if re.search(r"所有(?:级别|等级)?的?(?:故障|事件)|各(?:级|级别|等级|类)的?(?:故障|事件)|任意(?:等级)?的?(?:故障|事件)|不分(?:等级|级别)|全部(?:等级|级别)(?:故障|事件)|全等级", text):
        return "general"
    for severity, words in SEVERITY.items():
        if any(word in text for word in words):
            return severity
    return "unknown"


def _dimension(text: str, table: dict[str, tuple[str, ...]]) -> str:
    for dimension, words in table.items():
        if any(word in text for word in words):
            return dimension
    return ""


def _clauses(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[。；;])|\n+|，|,", str(text or "")) if part.strip()]


def _duration_dedup_calendar(value: Interval) -> str:
    """Preserve distinct calendar evidence without changing the minute comparison axis.

    工作日 is a business-calendar duration, while hours/natural days are elapsed.
    Consumers needing semantic SLA comparison can interpret the retained raw unit.
    """
    return "business_day" if "工作日" in value.raw else "elapsed"


def sla_slots(text: str, *, source_context: bool = False) -> list[Slot]:
    """抽取严重度 × 响应/到场/恢复 SLA 槽位。

    同一句内可以出现多个动作与多个时长（如「30分钟内响应并于2小时内到场」）：
    每个时长只按字符邻近关系绑定一个动作，禁止跨越其他动作边界复用同一时间。
    """
    out: list[Slot] = []
    seen: set[tuple[str, str, float | None, float | None, str, str]] = set()
    duration_units = r"分钟|分|小时|钟头|个工作日|工作日|自然日|天|日"
    duration_re = re.compile(
        r"(?:不少于|不低于|至少|以上|不超过|以内|至多|最多)?\s*"
        + _NUM + r"\s*(?:[-–—~～至]\s*" + _NUM + r")?\s*(?:" + duration_units + r")"
    )
    sentences = [part.strip() for part in re.split(r"(?<=[。；;])|" + chr(10) + r"+", str(text or "")) if part.strip()]
    section_severity = "unknown"
    for sentence in sentences:
        # Explicit standalone headings/local labels are a reliable context for the
        # following indented/line-wrapped obligations until the next section.
        heading = bool(re.match(r"^(?:#{1,6}\s+|\d+(?:\.\d+){1,5}\s+)", sentence))
        label = len(sentence) <= 14 and bool(re.fullmatch(r"(?:一级|二级|三级|四级|重大|严重|一般|P[1-4])(?:故障|事件)?[：:]?", sentence))
        if heading or label:
            section_severity = _severity(sentence)
        inherited = section_severity
        # Only a complete source obligation with its unqualified service trigger can
        # establish a common baseline. A generated/truncated bare duration remains unknown.
        if source_context and inherited == "unknown" and _severity(sentence) == "unknown" and re.search(
            r"(?:接到|收到|受理)(?:[^。；;，,|]{0,10}?)(?:报修|故障通知|服务请求|故障报告|告警|通知)", sentence
        ):
            inherited = "general"
        # 表格管道符是硬单元格边界：纯时长单元格不得隔着 `|` 盲绑相邻单元格的动作词；
        # severity 仍按行内单元格顺序继承，保留「一级故障 | … | 40分钟到场」的等级上下文。
        parts = [part.strip() for part in re.split(r"，|,|、|\|", sentence) if part.strip()]
        # ISSUE-084 封板 P1：严格的「单动作/指标标签列 + 单时长值列」键值双列行
        # （如 `| 响应时限 | 30分钟 |`）按结构化语义提取——跨绑禁令针对的是多列矩阵里
        # 纯时长格盲绑相邻动作词，而键值双列的动作-时长对应关系是表格本身的显式结构。
        # 仅当恰好两格、动作格无任何时长且时长格无任何动作词时成立；三列及以上、
        # 或两格各自已含动作+时长的行（电话响应15分钟 | 40分钟内到达现场）绝不跨绑。
        if "|" in sentence:
            cells = [cell.strip() for cell in sentence.strip().strip("|").split("|") if cell.strip()]
            if len(cells) == 2:
                all_words = [word for words in SLA_DIMENSIONS.values() for word in words]

                def _has_action(cell: str) -> bool:
                    return any(word in cell for word in all_words)

                def _has_duration(cell: str) -> bool:
                    return duration_re.search(cell) is not None

                first, second = cells
                if _has_action(first) and not _has_duration(first) and _has_duration(second) and not _has_action(second):
                    parts.append(first + second)
                elif _has_action(second) and not _has_duration(second) and _has_duration(first) and not _has_action(first):
                    parts.append(second + first)
        for part in parts:
            detected = _severity(part)
            if detected != "unknown":
                inherited = detected
            severity = inherited
            actions: list[dict[str, object]] = []
            occupied: list[tuple[int, int]] = []
            word_items: list[tuple[int, str, str]] = []
            for dimension, words in SLA_DIMENSIONS.items():
                for word in words:
                    word_items.append((len(word), word, dimension))
            for _length, word, dimension in sorted(word_items, reverse=True):
                for hit in re.finditer(re.escape(word), part):
                    recovery_followup = False
                    if dimension == "recovery":
                        after = part[hit.end():]
                        if after.startswith("方案"):
                            continue
                        followup = re.match(r"^\s*(?:完毕|完成|成功)?\s*之?后", after)
                        # 「恢复后的系统」是名词修饰语，不是带履约时限的动作，
                        # 也不是时长与后续真正动作之间的边界。
                        if followup and re.match(r"^\s*的", after[followup.end():]):
                            continue
                        # 「8小时内恢复后进入监控」仍保留真实恢复动作，只准向前
                        # 取时长；恢复后的独立监控/报告时距不能反绑到恢复。
                        recovery_followup = bool(followup)
                        # A recovery action modifies the outage itself, not a patch/report or plan.
                        if re.search(r"(?:漏洞|补丁)\s*$", part[max(0, hit.start()-8):hit.start()]):
                            dimension_for_hit = "patch"
                        else:
                            dimension_for_hit = dimension
                    else:
                        dimension_for_hit = dimension
                    span = (hit.start(), hit.end())
                    if any(not (span[1] <= used[0] or span[0] >= used[1]) for used in occupied):
                        continue
                    occupied.append(span)
                    actions.append({"start": hit.start(), "end": hit.end(), "dimension": dimension_for_hit, "word": word,
                                    "recovery_followup": recovery_followup})
            actions.sort(key=lambda item: int(item["start"]))
            if not actions:
                continue
            durations: list[dict[str, object]] = []
            for hit in duration_re.finditer(part):
                prefix = part[max(0, hit.start() - 8):hit.start()]
                suffix = part[hit.end():]
                if re.search(r"\d+\s*(?:天\s*)?[×xX*]\s*$", prefix):
                    continue
                if not re.match(r"\s*(?:之?内|以内)", suffix) and (
                    re.search(r"(?:每天|每日|全天|每周|每月)\s*$", prefix)
                    or re.match(r"\s*(?:不间断|连续)?(?:值守|在线|服务(?:覆盖)?|支持(?:服务)?|热线)", suffix)
                ):
                    continue
                interval = parse_interval(hit.group(0), "duration")
                if interval is not None:
                    durations.append({"start": hit.start(), "end": hit.end(), "interval": interval, "raw": hit.group(0)})
            candidates: list[tuple[int, int, int, int]] = []
            for duration_index, duration in enumerate(durations):
                ds, de = int(duration["start"]), int(duration["end"])
                for action_index, action in enumerate(actions):
                    astart, aend = int(action["start"]), int(action["end"])
                    if de <= astart:
                        distance = astart - de
                    elif aend <= ds:
                        distance = ds - aend
                    else:
                        distance = 0
                    if distance <= 16:
                        between = part[de:astart] if de <= astart else part[aend:ds]
                        raw_duration = str(duration["raw"])
                        explicit_forward = de <= astart and bool(re.match(r"\s*(?:之?内|以内)", between))
                        if action["recovery_followup"] and not explicit_forward:
                            continue
                        explicit_backward = aend <= ds and (
                            bool(re.search(r"不超过|至多|最多|限于", raw_duration))
                            or bool(re.search(r"(?:时限|时间|不超过|至多|最多|限于)\s*$", between))
                        )
                        # Explicit syntax outranks mere distance, e.g. immediately phone support
                        # followed by 40 minutes to site. Never bind across another action token.
                        if any(
                            int(other["start"]) >= min(de, aend)
                            and int(other["end"]) <= max(ds, astart)
                            for i, other in enumerate(actions) if i != action_index
                        ):
                            continue
                        priority = 0 if explicit_forward or explicit_backward else 1
                        candidates.append((priority, distance, duration_index, action_index))
            used_durations: set[int] = set()
            used_actions: set[int] = set()
            for _priority, _distance, duration_index, action_index in sorted(candidates):
                if duration_index in used_durations or action_index in used_actions:
                    continue
                used_durations.add(duration_index)
                used_actions.add(action_index)
                duration = durations[duration_index]
                action = actions[action_index]
                interval = duration["interval"]
                assert isinstance(interval, Interval)
                dimension = str(action["dimension"])
                key = (dimension, severity, interval.low, interval.high, interval.unit, _duration_dedup_calendar(interval))
                if key in seen:
                    continue
                seen.add(key)
                left = min(int(duration["start"]), int(action["start"]))
                right = max(int(duration["end"]), int(action["end"]))
                quote = part
                out.append(Slot("sla", dimension, severity, interval, quote.strip(), direction="upper"))
    return out


def prefer_specific_severity(slots: list[Slot]) -> list[Slot]:
    """同一义务被完整句/截断片段重复解析时，显式等级优先于 general 影子槽位。"""
    def identity(slot: Slot) -> tuple[str, float | None, float | None, str, str]:
        return (slot.dimension, slot.value.low, slot.value.high, slot.value.unit, _duration_dedup_calendar(slot.value))
    value_keys = {identity(slot) for slot in slots if slot.severity not in {"general", "unknown"}}
    out: list[Slot] = []
    seen: set[tuple[str, float | None, float | None, str, str, str]] = set()
    for slot in slots:
        value_key = identity(slot)
        if slot.severity == "unknown" and value_key in value_keys:
            continue
        key = (*value_key, slot.severity)
        if key in seen:
            continue
        seen.add(key)
        out.append(slot)
    return out


# 节级记忆化（ISSUE-083 PR-3 §6.4）：同一节正文哈希重复读取时复用不可变 Slot 结果。
# 键只放摘要，缓存对象仍是进程内临时态；正文任一字节变化都会换键，判定结果绝不复用旧值。
_MEMOIZED_SLA_SLOTS: dict[str, tuple[Slot, ...]] = {}
_MEMOIZED_SLA_LOCK = threading.RLock()
_MEMOIZED_SLA_LIMIT = 256


def memoized_sla_slots(text: str) -> list[Slot]:
    """按 section_body_hash 记忆化 sla_slots；返回新 list，调用方不得改写 Slot 本体。"""
    import hashlib
    normalized = str(text or "").strip()
    key = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    with _MEMOIZED_SLA_LOCK:
        if key in _MEMOIZED_SLA_SLOTS:
            _MEMOIZED_SLA_SLOTS[key] = _MEMOIZED_SLA_SLOTS.pop(key)
            return list(_MEMOIZED_SLA_SLOTS[key])
    slots = tuple(sla_slots(normalized))
    with _MEMOIZED_SLA_LOCK:
        _MEMOIZED_SLA_SLOTS[key] = slots
        while len(_MEMOIZED_SLA_SLOTS) > _MEMOIZED_SLA_LIMIT:
            _MEMOIZED_SLA_SLOTS.pop(next(iter(_MEMOIZED_SLA_SLOTS)))
    return list(slots)


def headcount_slots(text: str) -> list[Slot]:
    """抽取团队总人数与驻场人数；通用人员配置表按岗位/人数列求和。"""
    out: list[Slot] = []
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    consumed_rows: set[int] = set()
    for index, line in enumerate(lines):
        if "|" not in line:
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        header = line + (lines[index - 1] if index else "")
        labelled_header = re.search(r"岗位|角色|职务", header) and re.search(r"人数|数量", header)
        compact_row = bool(
            len(cells) >= 2
            and re.search(r"(?:工程师|经理|总监|专员|顾问|主管|负责人|人员)", cells[0] or "")
            and re.fullmatch(r"\d+", cells[1] or "")
        )
        if not labelled_header and not compact_row:
            continue
        if compact_row:
            total = int(cells[1])
            consumed_rows.add(index)
        else:
            total = 0
            for row_index in range(index + 1, len(lines)):
                row = lines[row_index]
                if "|" not in row:
                    break
                row_cells = [cell.strip() for cell in row.strip("|").split("|")]
                number = next((cell for cell in row_cells[1:] if re.fullmatch(r"\d+", cell)), "")
                if not number:
                    break
                total += int(number)
                consumed_rows.add(row_index)
        if total:
            interval = Interval(float(total), float(total), "person", line)
            out.append(Slot("headcount", "total_team_size", "general", interval, line, direction="lower"))
    for index, line in enumerate(lines):
        if index in consumed_rows:
            continue
        for part in re.split(r"[，,。；;]", line):
            interval = parse_interval(part, "person")
            if interval is None:
                continue
            if re.search(r"驻场|现场值守|常驻|驻点|现场服务人员", part):
                dimension = "onsite_staff_count"
            elif re.search(r"团队|项目组|共|合计|总计|配备|组建", part):
                dimension = "total_team_size"
            else:
                continue
            out.append(Slot("headcount", dimension, "general", interval, part, direction="lower"))
    for match in re.finditer(r"项目总监\s*[+＋]\s*(\d+)\s*[人名]", str(text or "")):
        total = int(match.group(1)) + 1
        out.append(Slot("headcount", "total_team_size", "general", Interval(float(total), float(total), "person", match.group(0)), match.group(0), direction="lower"))
    return out


def cadence_slots(text: str) -> list[Slot]:
    table = {"inspection": ("巡检", "健康检查"), "backup": ("备份",), "drill": ("演练", "应急演练")}
    out: list[Slot] = []
    for clause in _clauses(text):
        dimension = _dimension(clause, table)
        if not dimension:
            continue
        interval = parse_frequency(clause)
        if interval is not None:
            out.append(Slot("cadence", dimension, "general", interval, clause, direction=("interval" if interval.low != interval.high else "lower")))
    return out


def _same_interval(left: Interval, right: Interval) -> bool:
    return left.unit == right.unit and left.low == right.low and left.high == right.high


def _inside(body: Interval, fact: Interval) -> bool:
    if fact.low is not None:
        if body.low is None or body.low < fact.low:
            return False
    if fact.high is not None:
        if body.high is None or body.high > fact.high:
            return False
    return True


def interval_sort_key(value: Interval | tuple[float | None, float | None, str]) -> tuple[str, int, float, int, float]:
    """无界区间可安全全序排序的键；绝不直接比较 float 与 None。"""
    if isinstance(value, Interval):
        low, high, unit = value.low, value.high, value.unit
    else:
        low, high, unit = value
    return (
        str(unit or ""),
        0 if low is not None else 1,
        float(low) if low is not None else 0.0,
        0 if high is not None else 1,
        float(high) if high is not None else 0.0,
    )


def format_interval(value: Interval | tuple[float | None, float | None, str]) -> str:
    """统一有界/无界区间展示，供跨节警示读取。"""
    if isinstance(value, Interval):
        low, high, unit = value.low, value.high, value.unit
    else:
        low, high, unit = value

    def number(item: float | None) -> str:
        if item is None:
            return ""
        return str(int(item)) if float(item).is_integer() else str(item)

    if low is not None and high is not None and low == high:
        return f"{number(low)}{unit}"
    if low is not None and high is None:
        return f"不少于{number(low)}{unit}"
    if low is None and high is not None:
        return f"不超过{number(high)}{unit}"
    if low is not None and high is not None:
        return f"{number(low)}-{number(high)}{unit}"
    return f"不限{unit}"


def compare(fact: Slot, body: Slot) -> str:
    """比较招标事实槽位与正文承诺槽位：ok/stricter/weaker/disjoint。"""
    if fact.dimension != body.dimension or fact.value.unit != body.value.unit or (fact.scope and body.scope and fact.scope != body.scope):
        return "disjoint"
    if fact.severity != body.severity and fact.severity != "general" and body.severity != "general":
        return "disjoint"
    left, right = fact.value, body.value
    if _same_interval(left, right):
        return "ok"

    def point_inside(container: Interval, point: Interval) -> bool:
        singleton = point.low is not None and point.high is not None and point.low == point.high
        return singleton and _inside(point, container)

    direction = fact.normalized_direction()
    if direction == "upper" and fact.kind == "sla":
        # Compare guaranteed maximums, not interval intersection.
        fact_high = left.high if left.high is not None else left.low
        body_high = right.high if right.high is not None else right.low
        if fact_high is not None and body_high is not None:
            return "stricter" if body_high < fact_high else "weaker" if body_high > fact_high else "ok"
    if point_inside(left, right) or point_inside(right, left):
        return "ok"
    if direction == "exact":
        if right.low == left.low and right.high is None:
            return "ok"
        return "ok" if _same_interval(left, right) else "disjoint"
    if direction == "interval":
        return "ok" if _inside(right, left) else "disjoint"
    fact_value = left.high if left.high is not None else left.low
    body_high = right.high if right.high is not None else right.low
    body_low = right.low if right.low is not None else right.high
    if fact_value is None or body_high is None or body_low is None:
        return "disjoint"
    if direction == "upper":
        if body_high < fact_value:
            return "stricter"
        if body_low > fact_value:
            return "weaker"
        return "ok"
    if direction == "lower":
        if body_low > fact_value:
            return "stricter"
        if body_high < fact_value:
            return "weaker"
        return "ok"
    return "ok" if _inside(right, left) else "disjoint"

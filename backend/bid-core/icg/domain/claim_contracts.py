"""Read-only, occurrence-bound business claim checks.

No generated prose is accepted as its own authority. The structured payment
check intentionally requires an unambiguous clock/order and never synthesizes
missing obligations. The caller owns any presentation or repair.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re
from typing import Iterable


@dataclass(frozen=True)
class PaymentEvent:
    period_kind: str
    number: int
    percentage: Decimal
    span: tuple[int, int]


_CN_ORDINAL = dict(zip("一二三四五六七八九", range(1, 10)))
_EVENT = re.compile(r"(?:(?:第\s*)?([一二三四1234])\s*季度|(?i:Q)([1-4])\b|第\s*([一二三四五六七八九1-9])\s*期)")
_PERCENT = re.compile(r"(?<![\d.])([+＋\-−－]?\s*\d+(?:\.\d+)?)\s*[%％]")
_PAYMENT_WORD = re.compile(r"付款|支付|款项|合同价款|合同款|合同金额|付清|支付比例|结算")
_MONETARY_OBJECT = re.compile(r"合同(?:价款|款|金额|总价)|结算金额|项目款|款项|价款|服务费|总额")
_PAYMENT_LABEL = r"(?:分期付款|付款计划|付款方式|付款安排|付款比例|付款条件|支付计划|支付方式|支付安排|支付比例|支付条件|付款节点|结算方式|结算条件|结算计划)"
_PAYMENT_HEADING = re.compile(_PAYMENT_LABEL)
# Lexical mentions can establish a monetary context, but only a genuine
# heading/leading field label declares a complete plan or a new schedule.
# Match on the original string so a sliced prose fragment cannot become a
# synthetic sentence start.
_HEADING_NUMBER = r"(?:[0-9]+(?:\.[0-9]+)*(?:[.、）)][ \t]*|[ \t]+)|[一二三四五六七八九十]+[、.][ \t]*)?"
_PLAN_TITLE = _HEADING_NUMBER + r"(?:\*\*)?(?:合同|项目)?" + _PAYMENT_LABEL + r"(?:\*\*)?"
_PLAN_HEADING = re.compile(
    r"(?m)(?:^[ \t]*#{1,6}[ \t]+" + _PLAN_TITLE + r"[^\n]*(?=\n|$)"
    r"|(?:^|(?<=[。；;！？!?]))[ \t]*" + _PLAN_TITLE + r"[ \t]*(?=[:：]|$))"
)
_OTHER_PERCENT = re.compile(r"可用率|可用性|成功率|满意度|完成率|通过率|故障率|利用率|阈值|得分率|准确率|准确度|准确性|及时率|差错率")
_SETTLEMENT_RATE = re.compile(r"结算率")


def _is_table_line(line: str) -> bool:
    # Leading/trailing pipes are optional in Markdown table rows.
    return bool(re.search(r"(?<!\\)\|", line))


def _ordinal(raw: str) -> int:
    return int(raw) if raw.isdecimal() else _CN_ORDINAL[raw]


def payment_events(text: str) -> list[PaymentEvent]:
    """Recognize explicit payment period and ratio in the same bounded event.

    Contiguous table rows may inherit a nearby payment heading. No anonymous
    percentage, uptime figure or number in another quarter can authorize an
    event. Ambiguous cells with two percentages are left unresolved.
    """
    value = str(text or "")
    hits = list(_EVENT.finditer(value))
    events: list[PaymentEvent] = []
    for index, hit in enumerate(hits):
        next_start = hits[index + 1].start() if index + 1 < len(hits) else len(value)
        tail = value[hit.end():min(next_start, hit.end() + 100)]
        tail = re.split(r"[。；;\n]", tail, maxsplit=1)[0]
        percentages = list(_PERCENT.finditer(tail))
        if len(percentages) != 1 or _OTHER_PERCENT.search(tail):
            continue
        before = value[max(0, hit.start() - 72):hit.start()]
        local = re.split(r"[。；;\n]", before)[-1]
        # Bare settlement rate can be an operational quality metric. Only an
        # explicit monetary object establishes that it describes money paid.
        if _SETTLEMENT_RATE.search(tail) and not _MONETARY_OBJECT.search(local + tail):
            continue
        active = bool(_PAYMENT_WORD.search(local + tail) or _PAYMENT_HEADING.search(before))
        # In a multi-row table, payment labels belong to the active contiguous
        # table header, not an arbitrary preceding section or an unrelated column.
        if not active and "|" in local + tail:
            line_start = value.rfind("\n", 0, hit.start()) + 1
            table_lines = []
            for line in reversed(value[:line_start].splitlines()):
                if not _is_table_line(line):
                    break
                table_lines.append(line)
            active = any(_PAYMENT_HEADING.search(line) for line in table_lines)
        # Within a sequence of explicit payment events, identical structural
        # period labels share the payment subject until a sentence boundary.
        if not active and events:
            previous = events[-1]
            between = value[previous.span[1]:hit.start()]
            active = len(between) < 28 and not re.search(r"[。\n]", between)
        if not active:
            continue
        ratio = percentages[0]
        numeral = next(raw for raw in hit.groups() if raw)
        # Preserve explicit signs (including typographic minus) rather than
        # accidentally turning a negative source or draft ratio positive.
        signed_ratio = ratio.group(1).lstrip()
        # «第一季度 - 25%» is a spaced ASCII field separator immediately
        # after the period label. Without spaces on both sides, or with a
        # typographic minus, retain the actual negative sign.
        before_ratio = tail[:ratio.start()]
        if (re.match(r"-[ \t]+", signed_ratio) and before_ratio
                and not before_ratio.strip() and before_ratio[-1] in " \t"):
            signed_ratio = signed_ratio[1:]
        percentage = Decimal(re.sub(r"\s+", "", signed_ratio).translate(str.maketrans("＋−－", "+--")))
        events.append(PaymentEvent("installment" if hit.group(3) else "quarter",
            _ordinal(numeral), percentage, (hit.start(), hit.end() + ratio.end())))
    return events


def _complete_vector(events: list[PaymentEvent]) -> tuple[str, tuple[tuple[int, Decimal], ...]] | None:
    """A source plan is complete when its own ordered events total exactly 100%.

    Calendar quarters are labels, not a compulsory four-payment year. A source
    may legitimately pay once, or pay during only two or three quarters; it may
    also skip a quarter. Installments remain sequential from first to last.
    """
    if not events:
        return None
    kind = events[0].period_kind
    if any(e.period_kind != kind or not 0 <= e.percentage <= 100 for e in events):
        return None
    vector = tuple((e.number, e.percentage) for e in events)
    periods = [number for number, _ in vector]
    if periods != sorted(set(periods)) or sum(p for _, p in vector) != 100:
        return None
    if kind == "installment" and periods != list(range(1, len(vector) + 1)):
        return None
    return kind, vector


def _line_start(text: str, offset: int) -> int:
    return text.rfind("\n", 0, offset) + 1


def _same_table(text: str, first: PaymentEvent, second: PaymentEvent) -> bool:
    """Table rows stay in a single schedule until an actual table boundary."""
    start = _line_start(text, first.span[0])
    end = text.find("\n", second.span[0])
    if end < 0:
        end = len(text)
    lines = text[start:end].splitlines()
    return bool(lines) and all(_is_table_line(line) for line in lines)


def _has_table_plan_header(text: str, event: PaymentEvent) -> bool:
    start = _line_start(text, event.span[0])
    line_end = text.find("\n", start)
    if line_end < 0:
        line_end = len(text)
    if not _is_table_line(text[start:line_end]):
        return False
    lines = []
    for line in reversed(text[:start].splitlines()):
        if not _is_table_line(line):
            break
        lines.append(line)
    # The active table's first row, not a prose mention in a preceding data
    # row, supplies its declared payment column.
    return bool(lines) and bool(_PAYMENT_HEADING.search(lines[-1]))


def _payment_groups(text: str, events: list[PaymentEvent]) -> list[list[PaymentEvent]]:
    """Separate genuinely repeated plans, not duplicate or reversed events.

    A new explicit plan heading is a boundary. A restarted ordinal after a
    complete schedule and a paragraph boundary can also be a new plan. Merely
    encountering a second period 1 (or changing period kind) in the same plan
    must not silently split an invalid vector into authorized individual events.
    """
    groups: list[list[PaymentEvent]] = []
    current: list[PaymentEvent] = []
    for event in events:
        if current:
            previous = current[-1]
            between = text[previous.span[1]:event.span[0]]
            same_table = _same_table(text, previous, event)
            heading = bool(_PLAN_HEADING.search(text, previous.span[1], event.span[0])) and not same_table
            restarted = (not same_table and event.number == current[0].number
                         and event.period_kind == current[0].period_kind
                         and _complete_vector(current) is not None and re.search(r"\n[ \t]*\n", between))
            if heading or restarted:
                groups.append(current)
                current = []
        current.append(event)
    if current:
        groups.append(current)
    return groups


def payment_findings(body: str, source_texts: Iterable[str], protected: list[tuple[int, int]] = ()) -> list[dict]:
    """Compare each explicit draft payment plan to one verified source vector."""
    vectors = set()
    source_events: dict[tuple[str, int], set[Decimal]] = {}
    for text in source_texts:
        parsed = payment_events(text)
        for event in parsed:
            source_events.setdefault((event.period_kind, event.number), set()).add(event.percentage)
        for events in _payment_groups(text, parsed):
            complete = _complete_vector(events)
            if complete is not None:
                vectors.add(complete)
    # Multiple distinct source vectors, or no complete one, are not authorization.
    expected_kind, expected = next(iter(vectors)) if len(vectors) == 1 else ("", ())
    # A contradictory partial authoritative row must not silently disappear
    # merely because another source contains a complete vector.
    expected_events = {(expected_kind, number): {percentage} for number, percentage in expected}
    # A further event beyond the complete 100% vector, including a conflicting
    # period kind, also makes the authoritative schedule ambiguous. This
    # evaluator supports only one unambiguous active payment plan; independently
    # scoped schedules require explicit source scope, not a guessed allocation.
    ambiguous_source = len(vectors) > 1 or (bool(expected) and source_events != expected_events)
    if ambiguous_source:
        expected_kind, expected = "", ()
    draft = [event for event in payment_events(body)
             if not any(a <= event.span[0] and event.span[1] <= b for a, b in protected)]
    findings = []
    previous_end = 0
    for plan in _payment_groups(body, draft):
        periods = tuple((event.number, event.percentage) for event in plan)
        same_kind = bool(expected_kind) and all(event.period_kind == expected_kind for event in plan)
        start, end = plan[0].span[0], plan[-1].span[1]
        context_start = max(previous_end, start - 120)
        previous_end = end
        complete_plan = (len(plan) >= 3 or bool(_PLAN_HEADING.search(body, context_start, end))
                         or _has_table_plan_header(body, plan[0]) or _complete_vector(plan) is not None)
        # Even a partial list must retain the source order and contain each
        # explicitly asserted event at most once.
        ordered_unique = len(plan) == len({e.number for e in plan}) and [e.number for e in plan] == sorted(e.number for e in plan)
        if expected:
            # A partial event is still a real contractual assertion. "第一期"
            # cannot inherit the amount of "第一季度" merely because both are 1.
            wrong_value = not same_kind or any(dict(expected).get(event.number) != event.percentage for event in plan)
        else:
            wrong_value = any(source_events.get((event.period_kind, event.number)) != {event.percentage} for event in plan)
        wrong_value = wrong_value or any(not 0 <= event.percentage <= 100 for event in plan)
        wrong_vector = ((complete_plan and (not same_kind or periods != expected))
                        or not ordered_unique or ambiguous_source)
        if not (wrong_value or wrong_vector):
            continue
        findings.append({"span": [start, end], "excerpt": body[start:end], "semantic": "payment_schedule",
             "status": "conflict" if expected else "missing_evidence", "replacement": None,
             "expected_events": [{"period_kind": expected_kind, "period": q, **({"quarter": q} if expected_kind == "quarter" else {}),
                                  "percentage": str(p)} for q, p in expected],
             "observed_events": [{"period_kind": e.period_kind, "period": e.number,
                                  "percentage": str(e.percentage), "span": list(e.span)} for e in plan],
             "message": ("付款事件与招标原文不一致；须保留各付款节点及比例，不得合并、遗漏或改写。"
                         if expected else "缺少唯一完整的付款计划依据，须人工核对各付款节点。")})
    return findings


def complete_statement(body: str, span: list[int]) -> str:
    """Return exact containing sentence/cell/row, without clipping its evidence."""
    start, end = span
    # Preserve the whole table row, not a bare numeric cell.
    line_start = body.rfind("\n", 0, start) + 1
    line_end = body.find("\n", end)
    line_end = len(body) if line_end == -1 else line_end
    if "|" in body[line_start:line_end]:
        return body[line_start:line_end].strip()
    left = max(body.rfind(mark, line_start, start) for mark in "。；;！？!?")
    right_pos = [body.find(mark, end, line_end) for mark in "。；;！？!?"]
    right = min((p for p in right_pos if p >= 0), default=line_end - 1) + 1
    return body[max(line_start, left + 1):right].strip()

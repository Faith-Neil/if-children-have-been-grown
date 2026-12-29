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
_PAYMENT_WORD = re.compile(r"付款|支付|款项|合同价款|合同金额|付清|支付比例|结算")
_PAYMENT_HEADING = re.compile(r"(?:分期付款|付款计划|付款方式|付款安排|付款比例|付款条件|支付计划|支付方式|支付安排|支付比例|支付条件|付款节点|结算方式|结算条件|结算计划)")
_OTHER_PERCENT = re.compile(r"可用率|可用性|成功率|满意度|完成率|通过率|故障率|利用率|阈值|得分率")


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
        active = bool(_PAYMENT_WORD.search(local + tail) or _PAYMENT_HEADING.search(before))
        # In a multi-row table, payment labels belong to the active contiguous
        # table header, not an arbitrary preceding section or an unrelated column.
        if not active and "|" in local + tail:
            line_start = value.rfind("\n", 0, hit.start()) + 1
            table_lines = []
            for line in reversed(value[:line_start].splitlines()):
                if not line.lstrip().startswith("|"):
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
        percentage = Decimal(re.sub(r"\s+", "", ratio.group(1)).translate(str.maketrans("＋−－", "+--")))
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


def _payment_groups(text: str, events: list[PaymentEvent]) -> list[list[PaymentEvent]]:
    """Separate genuinely repeated plans, not duplicate or reversed events.

    A new explicit plan heading is a boundary. A restarted ordinal after a
    complete schedule and a sentence/line boundary is also a new plan. Merely
    encountering a second period 1 (or changing period kind) in the same plan
    must not silently split an invalid vector into authorized individual events.
    """
    groups: list[list[PaymentEvent]] = []
    current: list[PaymentEvent] = []
    for event in events:
        if current:
            previous = current[-1]
            between = text[previous.span[1]:event.span[0]]
            heading = bool(_PAYMENT_HEADING.search(between))
            # A repeated payment column label in successive table rows is not
            # proof of a new plan; a genuine separate heading is.
            heading = heading and not re.search(r"(?m)^\s*\|", between)
            restarted = (event.number == current[0].number and event.period_kind == current[0].period_kind
                         and _complete_vector(current) is not None and re.search(r"[。；;\n]", between))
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
        context = body[max(previous_end, start - 40):end]
        previous_end = end
        complete_plan = len(plan) >= 3 or bool(_PAYMENT_HEADING.search(context)) or _complete_vector(plan) is not None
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

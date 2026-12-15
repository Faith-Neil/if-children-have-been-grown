# 为什么有这个文件：废标红线“是否已实质回应”的跨行业结构化覆盖判定。
# 它解决什么问题：避免把命中任意四字中文片段当作响应，同时识别义务主体、动作、英文指标、版本型号、频次周期与量化区间。

from __future__ import annotations

import re

from icg.domain.metric_slots import parse_frequency

_ACTION_SYNONYMS: dict[str, tuple[str, ...]] = {
    "恢复": ("恢复", "修复", "解决", "排除"),
    "响应": ("响应", "应答", "受理", "回应"),
    "到场": ("到达现场", "到场", "到达", "抵达", "上门"),
    "排查": ("排查", "检查"),
    "备份": ("备份",),
    "加密": ("加密",),
    "交付": ("交付", "提交", "出具"),
    "兼容": ("兼容", "适配"),
    "覆盖": ("覆盖",),
    "巡检": ("巡检", "巡查"),
    "培训": ("培训",),
    "安装": ("安装", "部署"),
    "调试": ("调试",),
    "验收": ("验收",),
    "升级": ("升级",),
    "迁移": ("迁移",),
    "监控": ("监控", "监测"),
    "维护": ("维护", "维保", "维修", "保养"),
    "演练": ("演练", "演习"),
    "测试": ("测试", "检测"),
    "记录": ("记录", "留档", "台账"),
    "报告": ("报告", "报表"),
    "整改": ("整改",),
    "更换": ("更换",),
    "保密": ("保密",),
    "防护": ("防护", "保护"),
    "隔离": ("隔离",),
    "支持": ("支持",),
    "实施": ("实施", "执行"),
    "完成": ("完成",),
}
_ACTION_WORDS = sorted({word for words in _ACTION_SYNONYMS.values() for word in words}, key=len, reverse=True)
_QUANT_UNIT = r"分钟|小时|钟头|分|个工作日|工作日|自然日|周|个月|月|年|天|日|人|名|次|台|套|项|%|％|TB|GB|MB"
_QUANT = re.compile(
    r"(?P<qual>不少于|不低于|至少|以上|不超过|不大于|不得超过|不超|至多|最多|≤|<=|≥|>=)?\s*"
    r"(?P<first>\d+(?:\.\d+)?)\s*(?:(?P<firstunit>" + _QUANT_UNIT + r")\s*)?(?:(?:[-–—~～至])\s*(?P<second>\d+(?:\.\d+)?))?\s*(?P<unit>" + _QUANT_UNIT + r")",
    re.IGNORECASE,
)
_SERVICE_WINDOW = re.compile(r"(\d+)\s*(?:天\s*)?[×xX*]\s*(\d+)\s*小时")
_STANDARD = re.compile(
    r"(?<![A-Za-z0-9])(?:ISO/IEC|ISO|IEC|GB/T|GB)\s*[-/]?\s*\d+(?:[-.]\d+)*(?:\s*[:：]\s*\d{4})?(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_ALNUM_MODEL = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{1,}[-_]?\d+[A-Za-z0-9]*(?![A-Za-z0-9])")
_ASCII_ABBR = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{2,}(?![A-Za-z0-9])")
_MODAL_OR_LIMIT = re.compile(
    r"投标人|供应商|承包人|服务商|须|必须|应当|需要|不少于|不低于|至少|以上|不超过|不大于|不得超过|至多|最多|以内|每(?:日|天|周|月|季度|半年|年)"
)
_CONTINUOUS_SERVICE = re.compile(r"全天候|全年无休|全时无休")
_CLAUSE_SPLIT = re.compile(r"[。！？!?\n；;，,]")


def coverage_compact(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff×]+", "", str(text or "").upper())


def clean_obligation(text: str) -> str:
    value = str(text or "").strip()
    value = re.sub(r"^★?\s*\d+(?:\.\d+)*[、.．\s]*", "", value)
    value = re.sub(r"(?:若|如|否则)?不满足[^。；，,]{0,16}(?:作废标处理|否决投标|投标无效)", "", value)
    for phrase in ("否决其投标", "投标无效", "作废标处理", "按废标处理", "视为无效投标", "废标条件"):
        value = value.replace(phrase, "")
    value = re.sub(r"\s+", "", value).strip("，,。；;：: ")
    for _round in range(3):
        stripped = re.sub(r"^(?:投标人|供应商|承包人|服务商)?(?:须|应|应当|必须|需要|确保|保证)", "", value)
        if stripped == value:
            break
        value = stripped
    action_prefix = "|".join(re.escape(word) for word in _ACTION_WORDS)
    value = re.sub(r"^未(?=" + action_prefix + r")", "", value)
    return value


def action_hits(text: str) -> list[dict]:
    hits: list[dict] = []
    occupied: list[tuple[int, int]] = []
    items: list[tuple[int, str, str]] = []
    for canonical, words in _ACTION_SYNONYMS.items():
        for word in words:
            items.append((len(word), word, canonical))
    for _length, word, canonical in sorted(items, reverse=True):
        for match in re.finditer(re.escape(word), text):
            span = (match.start(), match.end())
            if any(not (span[1] <= used[0] or span[0] >= used[1]) for used in occupied):
                continue
            occupied.append(span)
            hits.append({"start": match.start(), "end": match.end(), "word": word, "canonical": canonical})
            break
    hits.sort(key=lambda item: int(item["start"]))
    return hits


def _identifier_key(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z]+", "", str(text or "").upper())


def feature_tokens(text: str) -> list[dict]:
    """提取标准、型号与技术缩写；只按完整标识符相等，不做短型号子串命中。"""
    found: list[dict] = []
    occupied: list[tuple[int, int]] = []

    def add(kind: str, match: re.Match) -> None:
        span = (match.start(), match.end())
        if any(not (span[1] <= used[0] or span[0] >= used[1]) for used in occupied):
            return
        key = _identifier_key(match.group(0))
        if not key:
            return
        occupied.append(span)
        if not any(item["key"] == key for item in found):
            found.append({"kind": kind, "key": key, "raw": match.group(0)})

    for match in _STANDARD.finditer(text or ""):
        add("standard", match)
    for match in _ALNUM_MODEL.finditer(text or ""):
        add("model", match)
    for match in _ASCII_ABBR.finditer(text or ""):
        add("abbr", match)
    return found


def _token_keys(text: str) -> set[str]:
    return {str(item.get("key") or "") for item in feature_tokens(text)}


def _unit_class(unit: str) -> dict | None:
    lower = unit.lower()
    if lower in ("分钟", "分"):
        return {"kind": "duration", "factor": 1.0}
    if lower in ("小时", "钟头"):
        return {"kind": "duration", "factor": 60.0}
    if lower in ("个工作日", "工作日", "自然日", "天", "日"):
        return {"kind": "duration", "factor": 1440.0}
    if lower == "周":
        return {"kind": "duration", "factor": 10080.0}
    if lower in ("个月", "月"):
        return {"kind": "duration", "factor": 43200.0}
    if lower == "年":
        return {"kind": "duration", "factor": 525600.0}
    if lower in ("人", "名"):
        return {"kind": "people", "factor": 1.0}
    if lower == "次":
        return {"kind": "frequency", "factor": 1.0}
    if lower in ("台", "套", "项"):
        return {"kind": "count", "factor": 1.0}
    if lower in ("%", "％"):
        return {"kind": "ratio", "factor": 1.0}
    if lower == "tb":
        return {"kind": "storage", "factor": 1024.0}
    if lower == "gb":
        return {"kind": "storage", "factor": 1.0}
    if lower == "mb":
        return {"kind": "storage", "factor": 1 / 1024}
    return None


def _nearest_action(text: str, start: int, end: int) -> str:
    ranked: list[tuple[int, int, str, int]] = []
    for hit in action_hits(text):
        hit_start = int(hit["start"])
        hit_end = int(hit["end"])
        if hit_end <= start:
            distance = start - hit_end
        elif hit_start >= end:
            distance = hit_start - end
        else:
            distance = 0
        ranked.append((distance, hit_start, str(hit["canonical"]), hit_end))
    if not ranked:
        return ""
    ranked.sort(key=lambda item: (item[0], item[1]))
    _distance, _hit_start, canonical, _hit_end = ranked[0]
    if canonical == "完成":
        for next_distance, _next_start, next_canonical, _next_end in ranked[1:]:
            if next_canonical != "完成" and next_distance <= 6:
                return next_canonical
    return canonical


def _quantity_subject(text: str, start: int, end: int, action: str) -> str:
    if not action:
        return ""
    bounds = "。！？!?；;，," + chr(10)
    left = max(text.rfind(mark, 0, start) for mark in bounds) + 1
    right_positions = [text.find(mark, end) for mark in bounds if text.find(mark, end) >= 0]
    right = min(right_positions) if right_positions else len(text)
    segment = text[left:right]
    hits = [hit for hit in action_hits(segment) if str(hit["canonical"]) == action]
    if not hits:
        return ""
    rel_start = start - left
    rel_end = end - left

    def distance(hit: dict) -> int:
        hit_start = int(hit["start"])
        hit_end = int(hit["end"])
        if hit_end <= rel_start:
            return rel_start - hit_end
        if hit_start >= rel_end:
            return hit_start - rel_end
        return 0

    hit = sorted(hits, key=lambda item: (distance(item), int(item["start"])))[0]
    prefix = segment[:int(hit["start"])]
    prefix = _SERVICE_WINDOW.sub("", prefix)
    prefix = _QUANT.sub("", prefix)
    prefix = _MODAL_OR_LIMIT.sub("", prefix)
    prefix = re.sub(r"[\d\s×xX*]+", "", prefix)
    prefix = prefix.strip("，,。；;：:与和及并对为的了后内中在 ")
    return prefix[-12:] if len(prefix) >= 2 else ""


def quantities(text: str, exclude_negated: bool = False) -> list[dict]:
    """提取带方向的量化承诺区间：上界 [0,v]、下界 [v,∞)、范围 [a,b]、点值 [v,v]。"""
    value = str(text or "")
    out: list[dict] = []
    masked = _SERVICE_WINDOW.sub(lambda match: " " * len(match.group(0)), value)
    last_quantity_end = 0
    for match in _QUANT.finditer(masked):
        unit = match.group("unit")
        first_unit = match.group("firstunit")
        first = _unit_class(unit)
        if first is None:
            continue
        first_meta = _unit_class(first_unit) if first_unit else None
        endpoint_factor = 1.0
        if first_unit and first_meta is not None and first_meta["kind"] == first["kind"] and first_meta["factor"] != first["factor"]:
            # “30分钟至2小时”两端可独立带单位；统一换算到后一个单位的基准。
            endpoint_factor = float(first_meta["factor"]) / float(first["factor"])
        elif first_unit and first_unit.lower() != unit.lower():
            continue
        prefix = masked[max(0, match.start() - 10):match.start()]
        suffix = masked[match.end():match.end() + 6]
        context = prefix + suffix
        bounds = "。！？!?；;，," + chr(10)
        clause_start = max(masked.rfind(mark, 0, match.start()) for mark in bounds) + 1
        local_prefix = masked[max(clause_start, last_quantity_end):match.start()]
        local_suffix = masked[match.end():match.end() + 4]
        if unit == "次" and re.search(r"每(?:日|天|周|月|季度|半年|年)|次\s*/", context):
            last_quantity_end = match.end()
            continue
        kind = first["kind"]
        scale = float(first["factor"])
        low_value = float(match.group("first")) * endpoint_factor
        high_value = float(match.group("second") or match.group("first"))
        low = low_value * scale
        high = high_value * scale
        if match.group("second") and low > high:
            last_quantity_end = match.end()
            continue
        qualifier = (match.group("qual") or "") + local_prefix + local_suffix
        if match.group("second"):
            direction = "range"
        elif (re.search(r"不超过|不大于|不得超过|不超|至多|最多|以内|≤|<=", qualifier) or local_suffix.startswith("内")
                or ("超过" in qualifier and local_suffix.startswith("未"))):
            low, high, direction = 0.0, low, "upper"
        elif re.search(r"不少于|不低于|至少|以上|≥|>=", qualifier):
            high, direction = None, "lower"
        else:
            direction = "exact"
        action = _nearest_action(masked, match.start(), match.end())
        clause_end_candidates = [masked.find(mark, match.end()) for mark in bounds if masked.find(mark, match.end()) >= 0]
        clause_end = min(clause_end_candidates) if clause_end_candidates else len(masked)
        clause_text = masked[clause_start:clause_end]
        positive_timeout = re.search(r"超时(?:告警|预警|提醒|升级)|不超时|避免超时|防止超时", clause_text)
        negated_context = re.search(r"未完成|未能|无法在|未在|(?<!不)超时(?!告警|预警|提醒|升级)", clause_text) and not positive_timeout
        if exclude_negated and negated_context:
            last_quantity_end = match.end()
            continue
        out.append({
            "kind": kind,
            "value": low,
            "low": low,
            "high": high,
            "direction": direction,
            "raw": match.group(0),
            "start": match.start(),
            "end": match.end(),
            "action": action,
            "subject": _quantity_subject(masked, match.start(), match.end(), action),
        })
        last_quantity_end = match.end()
    return out


def quantity_ok(required: dict, actual: dict) -> bool:
    """正文承诺区间必须完全包含于条款允许区间。"""
    if required.get("kind") != actual.get("kind"):
        return False
    for item in (required, actual):
        item_low = item.get("low"); item_high = item.get("high")
        if item_low is not None and item_high is not None and float(item_low) > float(item_high):
            return False
    req_low = float(required.get("low") if required.get("low") is not None else 0.0)
    req_high = required.get("high")
    got_low = actual.get("low")
    got_high = actual.get("high")
    if got_low is None or float(got_low) < req_low - 1e-9:
        return False
    if req_high is None:
        return True
    if got_high is None:
        return False
    return float(got_high) <= float(req_high) + 1e-9


def _period_weight(raw: str) -> tuple[str, float] | None:
    compact = str(raw or "")
    match = re.search(r"每(日|天|周|月|季度|半年|年)|/(日|天|周|月|季度|半年|年)", compact)
    if not match:
        return None
    label = match.group(1) or match.group(2)
    weights = {"日": 1.0, "天": 1.0, "周": 7.0, "月": 30.0, "季度": 90.0, "半年": 180.0, "年": 365.0}
    return label, weights[label]


def frequencies(text: str) -> list[dict]:
    """用 metric_slots.parse_frequency 提取频次，并保留原周期粒度。"""
    out: list[dict] = []
    for clause in [part.strip() for part in _CLAUSE_SPLIT.split(str(text or "")) if part.strip()]:
        interval = parse_frequency(clause)
        if interval is None or interval.low is None:
            continue
        period = _period_weight(interval.raw or clause) or _period_weight(clause)
        raw = interval.raw or clause
        start = clause.find(raw)
        if start < 0:
            start = 0
        end = start + len(raw)
        action = _nearest_action(clause, start, end)
        out.append({
            "kind": "frequency",
            "low": float(interval.low),
            "high": float(interval.high) if interval.high is not None else None,
            "period": period[0] if period else "",
            "period_days": period[1] if period else None,
            "raw": raw,
            "action": action,
            "subject": _quantity_subject(clause, start, end, action),
        })
    return out


def frequency_ok(required: dict, actual: dict) -> bool:
    """高频可以覆盖低频；更长周期即使年总次数相同，也不能覆盖短周期义务。"""
    req_period = required.get("period_days")
    got_period = actual.get("period_days")
    if req_period and got_period and float(got_period) > float(req_period) + 1e-9:
        return False
    if float(actual.get("low") or 0.0) < float(required.get("low") or 0.0) - 1e-9:
        return False
    req_high = required.get("high")
    got_high = actual.get("high")
    if req_high is not None and req_high != required.get("low"):
        if got_high is None or float(got_high) > float(req_high) + 1e-9:
            return False
    return True


def _strip_actions(text: str) -> str:
    value = str(text or "")
    for word in _ACTION_WORDS:
        value = value.replace(word, "")
    return value


def _subject_fallback(clean: str, actions: list[str], tokens: list[dict]) -> str:
    work = _QUANT.sub("", clean)
    work = _STANDARD.sub("", work)
    work = re.sub(r"(?<![A-Za-z0-9])[A-Za-z]{1,}[-_]?\d+[A-Za-z0-9]*(?![A-Za-z0-9])|(?<![A-Za-z0-9])[A-Za-z]{2,}(?![A-Za-z0-9])", "", work)
    work = _strip_actions(work)
    work = _MODAL_OR_LIMIT.sub("", work)
    work = re.sub(r"[×xX*]\d+|\d+[×xX*]", "", work)
    work = work.strip("，,。；;：:与和及并对为的 ")
    work = re.sub(r"(?:在|处于)?(?:之间|范围内|区间)$", "", work)
    work = re.sub(r"(?:时间|时限|期限|工期|比例|人数|数量|频次|频率|能力|水平)$", "", work)
    if len(work) >= 2:
        return work[-12:]
    if actions:
        return actions[0]
    return str(tokens[0].get("raw") or "") if tokens else ""


def constraint_features(constraint: str) -> dict:
    clean = clean_obligation(constraint)
    hits = action_hits(clean)
    actions: list[str] = []
    for hit in hits:
        canonical = str(hit["canonical"])
        if canonical not in actions:
            actions.append(canonical)
    tokens = feature_tokens(constraint)
    subject = ""
    if hits:
        prefix = clean[:int(hits[0]["start"])]
        prefix = _SERVICE_WINDOW.sub("", prefix)
        prefix = _QUANT.sub("", prefix)
        prefix = _MODAL_OR_LIMIT.sub("", prefix)
        prefix = prefix.strip("，,。；;：:与和及并对为的 ")
        prefix = re.sub(r"(?:在|处于)?(?:之间|范围内|区间)$", "", prefix)
        prefix = re.sub(r"(?:时间|时限|期限|工期|比例|人数|数量|频次|频率|能力|水平)$", "", prefix)
        if len(prefix) >= 2 and not re.fullmatch(r"[\d×xX*小时分钟天日周月年]+", prefix):
            subject = prefix[-12:]
    if not subject:
        subject = _subject_fallback(clean, actions, tokens)
    quantity_items = quantities(constraint)
    frequency_items = frequencies(constraint)
    reliable = bool(
        len(clean) >= 4
        and (actions or tokens or frequency_items or (subject and quantity_items))
    )
    return {
        "clean": clean,
        "subject": subject,
        "actions": actions,
        "tokens": tokens,
        "quantities": quantity_items,
        "frequencies": frequency_items,
        "windows": [{"first": int(a), "second": int(b)} for a, b in _SERVICE_WINDOW.findall(constraint or "")],
        "reliable": reliable,
    }


def _longest_common(left: str, right: str) -> int:
    for size in range(min(len(left), len(right)), 0, -1):
        for start in range(0, len(left) - size + 1):
            if left[start:start + size] in right:
                return size
    return 0


def _subject_matches(subject: str, evidence: str) -> bool:
    needle = coverage_compact(subject)
    haystack = coverage_compact(evidence)
    if not needle:
        return False
    if needle in haystack:
        return True
    if len(needle) < 4:
        return False
    grams = {needle[index:index + 2] for index in range(len(needle) - 1)}
    overlap = sum(1 for gram in grams if gram in haystack) / len(grams)
    return overlap >= 0.6 and _longest_common(needle, haystack) >= 3


def subject_matches(subject: str, evidence: str) -> bool:
    return _subject_matches(subject, evidence)


def _window_matches(required: dict, evidence: str) -> bool:
    explicit = [
        {"first": int(first), "second": int(second)}
        for first, second in _SERVICE_WINDOW.findall(evidence or "")
    ]
    if explicit:
        return any(
            item["first"] >= int(required["first"]) and item["second"] >= int(required["second"])
            for item in explicit
        )
    return bool(_CONTINUOUS_SERVICE.search(evidence or ""))


def _evidence_clauses(evidence: str) -> list[str]:
    return [part.strip() for part in _CLAUSE_SPLIT.split(str(evidence or "")) if part.strip()]


def _implicit_subject_prefix(clause: str) -> bool:
    hits = action_hits(clause)
    if not hits:
        return False
    prefix = clause[:int(hits[0]["start"])]
    prefix = _SERVICE_WINDOW.sub("", prefix)
    prefix = _QUANT.sub("", prefix)
    prefix = _MODAL_OR_LIMIT.sub("", prefix)
    prefix = re.sub(r"[\d\s×xX*小时分钟天日周月年]+", "", prefix)
    prefix = prefix.strip("，,。；;：:与和及并对为的了后内中在 ")
    return len(prefix) < 2


def _quantity_scope_matches(features: dict, clause: str) -> bool:
    actions = list(features.get("actions") or [])
    if actions:
        if not any(
            word in clause
            for canonical in actions
            for word in _ACTION_SYNONYMS.get(canonical, (canonical,))
        ):
            return False
        return True
    subject = str(features.get("subject") or "")
    return bool(subject and _subject_matches(subject, clause))


def _quantities_covered(features: dict, evidence: str) -> bool:
    clauses = _evidence_clauses(evidence)
    scoped = [clause for clause in clauses if _quantity_scope_matches(features, clause)]
    for required in features.get("quantities") or []:
        matched = False
        for clause in scoped:
            required_subject = str(required.get("subject") or "")
            if required_subject and not _subject_matches(required_subject, clause) and not _implicit_subject_prefix(clause):
                continue
            actual_items = quantities(clause, exclude_negated=True)
            if required.get("action"):
                actual_items = [item for item in actual_items if item.get("action") == required.get("action")]
            if any(quantity_ok(required, actual) for actual in actual_items):
                matched = True
                break
        if not matched:
            return False
    return True


def _frequencies_covered(features: dict, evidence: str) -> bool:
    clauses = _evidence_clauses(evidence)
    scoped = [clause for clause in clauses if _quantity_scope_matches(features, clause)]
    for required in features.get("frequencies") or []:
        matched = False
        for clause in scoped:
            required_subject = str(required.get("subject") or "")
            if required_subject and not _subject_matches(required_subject, clause) and not _implicit_subject_prefix(clause):
                continue
            actual_items = frequencies(clause)
            if required.get("action"):
                actual_items = [item for item in actual_items if item.get("action") == required.get("action")]
            if any(frequency_ok(required, actual) for actual in actual_items):
                matched = True
                break
        if not matched:
            return False
    return True


def evidence_covers(features: dict, evidence: str) -> bool:
    evidence_keys = _token_keys(evidence)
    for token in features.get("tokens") or []:
        if str(token.get("key") or "") not in evidence_keys:
            return False
    actions = list(features.get("actions") or [])
    tokens = list(features.get("tokens") or [])
    if features.get("subject") and not actions and not tokens and not _subject_matches(str(features["subject"]), evidence):
        return False
    for canonical in actions:
        if not any(word in evidence for word in _ACTION_SYNONYMS.get(canonical, (canonical,))):
            return False
    for window in features.get("windows") or []:
        if not _window_matches(window, evidence):
            return False
    if not _frequencies_covered(features, evidence):
        return False
    return _quantities_covered(features, evidence)


def evidence_windows(body: str, sentence_splitter) -> list[str]:
    sentences = [item.strip() for item in sentence_splitter.findall(body or "") if item.strip()]
    windows = list(sentences)
    for index in range(len(sentences) - 1):
        windows.append(sentences[index] + "；" + sentences[index + 1])
    return windows


def constraint_addressed(constraint: str, body: str, sentence_splitter) -> bool:
    features = constraint_features(constraint)
    if not features.get("reliable"):
        return False
    return any(evidence_covers(features, window) for window in evidence_windows(body, sentence_splitter))

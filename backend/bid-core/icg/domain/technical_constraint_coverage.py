# 为什么有这个文件：废标红线“是否已实质回应”的跨行业结构化覆盖判定。
# 它解决什么问题：避免把命中任意四字中文片段当作响应，同时识别义务主体、动作、英文指标与量化门槛。

from __future__ import annotations

import re

_ACTION_SYNONYMS: dict[str, tuple[str, ...]] = {
    "恢复": ("恢复", "修复", "解决", "排除"),
    "响应": ("响应", "应答", "受理", "回应"),
    "到场": ("到达现场", "到场", "到达", "抵达", "上门"),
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
_QUANT = re.compile(r"(\d+(?:\.\d+)?)\s*(" + _QUANT_UNIT + r")", re.IGNORECASE)
_SERVICE_WINDOW = re.compile(r"(\d+)\s*[×xX*]\s*(\d+)\s*小时")
_MODEL_PHRASE = re.compile(r"(?<![A-Za-z0-9])(?:ISO/IEC|ISO|IEC|GB/T|GB)\s*[-/]?\s*\d+(?:[-.]\d+)?(?![A-Za-z0-9])", re.IGNORECASE)
_ALNUM_MODEL = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{1,}[-_]?\d+[A-Za-z0-9]*(?![A-Za-z0-9])")
_ASCII_ABBR = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{2,}(?![A-Za-z0-9])")
_MODAL_OR_LIMIT = re.compile(
    r"投标人|供应商|承包人|服务商|须|必须|应当|需要|不少于|不低于|至少|以上|不超过|不大于|不得超过|至多|最多|以内|每[日天周月季度年]"
)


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


def feature_tokens(text: str) -> list[str]:
    found: list[str] = []
    models = [coverage_compact(match.group(0)) for match in _MODEL_PHRASE.finditer(text or "")]
    for token in models:
        if token and token not in found:
            found.append(token)
    for match in _ALNUM_MODEL.finditer(text or ""):
        token = coverage_compact(match.group(0))
        if token and token not in found:
            found.append(token)
    for match in _ASCII_ABBR.finditer(text or ""):
        token = coverage_compact(match.group(0))
        if not token or any(token in model for model in models):
            continue
        if token not in found:
            found.append(token)
    return found


def _unit_class(number: str, unit: str) -> dict | None:
    try:
        value = float(number)
    except (TypeError, ValueError):
        return None
    lower = unit.lower()
    if lower in ("分钟", "分"):
        return {"kind": "duration", "value": value}
    if lower in ("小时", "钟头"):
        return {"kind": "duration", "value": value * 60}
    if lower in ("个工作日", "工作日", "自然日", "天", "日"):
        return {"kind": "duration", "value": value * 1440}
    if lower == "周":
        return {"kind": "duration", "value": value * 10080}
    if lower in ("个月", "月"):
        return {"kind": "duration", "value": value * 43200}
    if lower == "年":
        return {"kind": "duration", "value": value * 525600}
    if lower in ("人", "名"):
        return {"kind": "people", "value": value}
    if lower == "次":
        return {"kind": "frequency", "value": value}
    if lower in ("台", "套", "项"):
        return {"kind": "count", "value": value}
    if lower in ("%", "％"):
        return {"kind": "ratio", "value": value}
    if lower == "tb":
        return {"kind": "storage", "value": value * 1024}
    if lower == "gb":
        return {"kind": "storage", "value": value}
    if lower == "mb":
        return {"kind": "storage", "value": value / 1024}
    return None


def quantities(text: str) -> list[dict]:
    value = str(text or "")
    out: list[dict] = []
    masked = _SERVICE_WINDOW.sub(lambda match: " " * len(match.group(0)), value)
    for match in _QUANT.finditer(masked):
        item = _unit_class(match.group(1), match.group(2))
        if item is None:
            continue
        prefix = masked[max(0, match.start() - 10):match.start()]
        suffix = masked[match.end():match.end() + 6]
        context = prefix + suffix
        if re.search(r"不超过|不大于|不得超过|不超|至多|最多|以内|以内完成|≤|<=", context):
            direction = "upper"
        elif re.search(r"不少于|不低于|至少|以上|≥|>=", context):
            direction = "lower"
        elif item["kind"] == "duration":
            direction = "upper"
        else:
            direction = "lower"
        item["direction"] = direction
        item["raw"] = match.group(0)
        out.append(item)
    return out


def quantity_ok(required: dict, actual: dict) -> bool:
    if required.get("kind") != actual.get("kind"):
        return False
    req = float(required.get("value") or 0)
    got = float(actual.get("value") or 0)
    if str(required.get("direction") or "") == "upper":
        return got <= req + 1e-9
    return got >= req - 1e-9


def _strip_actions(text: str) -> str:
    value = str(text or "")
    for word in _ACTION_WORDS:
        value = value.replace(word, "")
    return value


def _subject_fallback(clean: str, actions: list[str], tokens: list[str]) -> str:
    work = _QUANT.sub("", clean)
    work = _MODEL_PHRASE.sub("", work)
    work = re.sub(r"[A-Za-z]{2,}[-_]?\d+[A-Za-z0-9]*|\b[A-Za-z]{2,}\b", "", work)
    work = _strip_actions(work)
    work = _MODAL_OR_LIMIT.sub("", work)
    work = re.sub(r"[×xX*]\d+|\d+[×xX*]", "", work)
    work = work.strip("，,。；;：:与和及并对为的 ")
    work = re.sub(r"(?:时间|时限|期限|工期|比例|人数|数量|频次|频率|能力|水平)$", "", work)
    if len(work) >= 2:
        return work[-12:]
    if actions:
        return actions[0]
    return tokens[0] if tokens else ""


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
        prefix = re.sub(r"(?:时间|时限|期限|工期|比例|人数|数量|频次|频率|能力|水平)$", "", prefix)
        if len(prefix) >= 2 and not re.fullmatch(r"[\d×xX*小时分钟天日周月年]+", prefix):
            subject = prefix[-12:]
    if not subject:
        subject = _subject_fallback(clean, actions, tokens)
    reliable = bool(len(clean) >= 4 and (actions or tokens) and (subject or tokens))
    return {
        "clean": clean,
        "subject": subject,
        "actions": actions,
        "tokens": tokens,
        "quantities": quantities(constraint),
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
    compact = coverage_compact(evidence)
    if f"{required['first']}×{required['second']}" in compact:
        return True
    if required["second"] == 24:
        return bool(re.search(r"全天候|每天\s*24\s*小时|24\s*小时(?:不间断|连续)?", evidence))
    return False


def evidence_covers(features: dict, evidence: str) -> bool:
    compact = coverage_compact(evidence)
    for token in features.get("tokens") or []:
        if coverage_compact(token) not in compact:
            return False
    if features.get("subject") and not _subject_matches(str(features["subject"]), evidence):
        return False
    for canonical in features.get("actions") or []:
        if not any(word in evidence for word in _ACTION_SYNONYMS.get(canonical, (canonical,))):
            return False
    for window in features.get("windows") or []:
        if not _window_matches(window, evidence):
            return False
    required_quantities = list(features.get("quantities") or [])
    if required_quantities:
        actual = quantities(evidence)
        for required in required_quantities:
            if not any(quantity_ok(required, item) for item in actual):
                return False
    return True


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

# 为什么有这个文件：用三张清单两阶段调用模型拟 1～4 级目录（ISSUE-060 / TV-M0-T32）。
# 它解决什么问题：
# 1. 真实模型环境下禁止静默规则兜底——阶段一生成章节骨架，阶段二把全部有效 T/S 编号
#    按语义全量均衡挂载到骨架叶子；重试仍失败必须明确上浮失败原因，不得偷塞通用规则目录；
# 2. 彻底移除「每章最多 9 条、剩余倾倒其他服务承诺」的硬编码截断：漏挂编号只进未挂载池
#    （目录确认 409 闸门可查）或明确失败，绝不倒进兜底章；
# 3. 目录失败/超时记录兼容真实适配器 Timeout/timeout 异常类型与 cause 链。

from __future__ import annotations

import json
import math
import re
from typing import Any

from icg.domain.domain import new_id
from icg.domain.technical_digest import build_digest, digest_index
from icg.infra.openai_model import SKELETON_CALL
from icg.infra.safe_diagnostics import safe_exception

# 阶段一：只规划章节骨架。高分评分项须独立成章/节；禁用兜底章名。
SKELETON_SYSTEM = (
    "你在为技术服务方案设计章节目录骨架。只输出 JSON："
    '{"nodes":[{"level":1,"title":"章节名"}]}。'
    "level 为 1～3，按阅读顺序排列，不跳级，不输出挂载内容。title 是不超过 16 字的章节名，"
    "不抄条款原文，不带编号，不带「第N章」「第N节」。"
    "依据技术需求清单与评分规则清单的分值权重设计骨架：高分评分项（尤其 15 分以上）应独立成章或设专节；"
    "服务内容按主题分章，叶子节数量与要点规模匹配，不要把所有要点挤进少数几章。"
    "当技术条款数达到40条及以上时，优先规划主章+明确二级子节的两级清晰结构；避免只挂1条非核心条款的空心章节，语义相近且挂载数不超过1的叶子应合并。"
    "禁止使用「其他服务承诺」「其他服务」「其他」「综合」这类兜底章名。"
    "废标清单 R 只作红线，不单独成章。联合体、转包分包、投标文件份数、报名材料、资格条件、"
    "投标有效期、保证金、报价、格式装订等商务/资格/格式条款不得写成技术目录章节。"
    "若给出编制顺序，一级标题按它排。禁止编造清单外的服务和指标。"
    "首个叶子节为项目理解与总体服务架构，是全书唯一的背景综述；"
    "同一主题优先成章；密集主题允许按来源子主题拆出多个实施小节，不得合并互不相关的强制要点；"
    "常规运维类目录叶子节总数宜为10～14个，条款特别多时可适当增加。"
)
# 阶段二：把全部清单编号挂到骨架叶子。全量、均衡、不重复、不遗漏。
MOUNT_SYSTEM = (
    "你在为技术服务方案目录挂载响应要点。只输出 JSON："
    '{"mounts":[{"node":"1.2","refs":["T-01","T-02"]}]}。'
    "node 必须是目录骨架里叶子节点的编号；refs 是挂到该叶子的清单编号。"
    "清单编号含技术编号（T-xx）与评分要点编号（S-xx-y），二者一样处理："
    "每个编号必须且只能挂到一个叶子节点，按语义挂到最匹配的章节，一个都不许遗漏。"
    "高分评分要点必须挂到对应的核心技术章节；各叶子挂载数量按语义容量均衡分布，"
    "单个叶子挂载不超过清单总数的四分之一，严禁把大量编号集中堆进同一节。"
    "示例中的编号只是格式示范，严禁照抄；只能使用清单里真实存在的编号。禁止编造清单外的编号。"
    "服务模式类要点（远程运维、驻场值守、临时现场服务、服务方式）须挂到服务模式或总体服务架构节，"
    "不得挂进巡检、故障应急、备份恢复等实施工序节。"
)
FALLBACK_TITLE = "其他服务承诺"
BANNED_CHAPTER_TITLES = frozenset({"其他服务承诺", "其他服务", "其他", "综合", "综合服务"})
MODEL_FAILED = "模型两阶段目录规划失败"
MAX_ATTEMPTS = 3  # 1 次首调 + 最多 2 次自动重试（ISSUE-060 AC-05）
MIN_MOUNT_RATIO = 0.6  # 阶段二全量挂载的最低接受比例；残余漏挂进未挂载池而非兜底章
MAX_LEAF_SHARE = 0.5  # 叶子数 3～7 时的单叶挂载占比上限；≥8 叶收紧到 0.25（见 leaf_share_cap）


def leaf_share_cap(leaf_count: int) -> float:
    """单叶挂载占比上限随叶子规模收紧：叶子越多越不允许堆叠。
    ≥8 叶时上限 25%（重庆中烟实证：14 节规模下 1.2 一节堆 66 条占满 50% 上限，
    其余 6 节各只挂 1 条）；3～7 叶维持 50%；不足 3 叶不强制。"""
    if leaf_count >= 8:
        return 0.25
    if leaf_count >= 3:
        return MAX_LEAF_SHARE
    return 1.0
TITLE_LIMIT = 18


# ---------------------------------------------------------------- 错误与超时识别
def error_is_timeout(exc: BaseException | None) -> bool:
    """真实适配器超时识别，共享 technical_model_extract 的 cause 链实现。"""
    from icg.domain.technical_model_extract import error_is_timeout as shared

    return shared(exc)


def _error_detail(exc: BaseException) -> dict[str, Any]:
    chain: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(chain) < 4:
        seen.add(id(current))
        chain.append(type(current).__name__)
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return {
        "type": type(exc).__name__,
        "message": safe_exception(exc)[:200],
        "timeout": error_is_timeout(exc),
        "chain": chain,
    }


def _raw_output_excerpt(raw: str, limit: int = 500) -> str:
    """Fixed schema-key counts only; never persist model values or arbitrary keys.

    Malformed JSON can still expose recognized keys and parsing position, which
    is enough to distinguish malformed skeleton/mounts from a missing field.
    """
    blob = str(raw or "").strip()
    if not blob:
        return ""
    keys = ("nodes", "outline", "mounts", "level", "title", "node", "refs", "number")
    counts = {key: len(re.findall(r'"' + key + r'"\s*:', blob)) for key in keys}
    known = ", ".join(f"{key}={count}" for key, count in counts.items() if count)
    if known or blob.startswith(("{", "[", "```")):
        try:
            json.loads(blob)
            parse = "valid_json"
        except (ValueError, RecursionError) as exc:
            parse = f"json_error_pos={getattr(exc, 'pos', 0)}"
        return f"{parse}; chars={len(blob)}; schema_keys: {known or '(none)'}"[:limit]
    # Legacy opaque free-text diagnostic shape without leaking even short
    # words, punctuation, Chinese fragments, or numeric values.
    return " ".join("<token>" for _ in blob.split()[:limit // 8 + 1])[:limit]


# ---------------------------------------------------------------- 输入组装
def _scoring_weight_lines(digest: dict) -> list[str]:
    lines: list[str] = []
    for group in digest.get("scoring") or []:
        score = f"（{group['score']:g} 分）" if isinstance(group.get("score"), (int, float)) else ""
        lines.append(f"{group['id']} {group['item']}{score}：{str(group.get('criteria') or '')[:120]}")
    return lines


def skeleton_user(workflow: dict, digest: dict) -> str:
    """阶段一输入：项目语境 + 三张清单（带评分权重）。"""
    facts = workflow.get("technical_facts") or {}
    order = ((workflow.get("technical_sidecars") or {}).get("format_lines") or [])[:12]
    lines = [f"项目：{facts.get('客户名') or ''} {facts.get('项目理解') or ''}".strip()]
    if order:
        lines.append("编制顺序：" + "；".join(str(item) for item in order))
    lines.append("技术需求清单：")
    lines += [f"{item['id']} {item['text']}" for item in digest.get("tech") or []] or ["（无）"]
    lines.append("评分规则清单：")
    scoring_lines = _scoring_weight_lines(digest)
    if scoring_lines:
        lines += scoring_lines
        for group in digest.get("scoring") or []:
            lines += [f"  {point['id']} {point['text']}" for point in group["points"]]
    else:
        lines.append("（无）")
    return "\n".join(lines)


MOUNT_BATCH_SIZE = 22  # 阶段二分批挂载：单批 20～25 条，超出分批后统一合并与均衡校验
MOUNT_BATCH_THRESHOLD = 25


def mount_user(workflow: dict, digest: dict, skeleton: list[dict], feedback: str = "",
               only_refs: set[str] | None = None, batch_note: str = "") -> str:
    """阶段二输入：带编号的骨架叶子 + 有效 T/S 编号清单。
    only_refs 用于分批挂载：只列本批编号，避免长清单在小模型上下文里溢出失真。"""
    lines = ["目录骨架（只能挂到叶子节点编号）："]
    for node in skeleton:
        leaf = "（叶子）" if node.get("leaf") else ""
        lines.append(f"{node['number']} {node['title']}{leaf}")
    tech_items = [item for item in digest.get("tech") or []
                  if only_refs is None or item["id"] in only_refs]
    lines.append("技术需求清单（必须全部挂载）：")
    lines += [f"{item['id']} {item['text']}" for item in tech_items] or ["（无）"]
    lines.append("评分要点清单（必须全部挂载）：")
    point_lines: list[str] = []
    for group in digest.get("scoring") or []:
        score = f"（{group['score']:g} 分）" if isinstance(group.get("score"), (int, float)) else ""
        for point in group["points"]:
            if only_refs is not None and point["id"] not in only_refs:
                continue
            point_lines.append(f"{point['id']} {point['text']} 〔{group['item']}{score}〕")
    lines += point_lines or ["（无）"]
    if batch_note:
        lines.append(batch_note)
    if feedback:
        lines.append(feedback)
    return "\n".join(lines)


# ---------------------------------------------------------------- JSON 修复
def _strip_fence(raw: str) -> str:
    text = (raw or "").strip()
    if "```" not in text:
        return text
    body = text.split("```", 2)[1]
    stripped = body.lstrip()
    if stripped[:4].lower() == "json" and (len(stripped) == 4 or stripped[4] in "\r\n \t"):
        return stripped[4:]
    return body


def _strip_js_comments(raw: str) -> str:
    out: list[str] = []
    index = 0
    in_string = False
    escaped = False
    while index < len(raw):
        char = raw[index]
        if in_string:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if char == "/" and index + 1 < len(raw) and raw[index + 1] == "/":
            while index < len(raw) and raw[index] not in "\r\n":
                index += 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _json_openers(text: str) -> list[str]:
    stack: list[str] = []
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            stack.append(char)
        elif char in "]}" and stack:
            stack.pop()
    return stack


def _repair_truncated_json(candidate: str) -> dict:
    """真实模型在 max_tokens/长输出边界常把合法 JSON 数组尾部截断。只在完整对象边界
    截断并补齐未闭合括号；绝不补写任何业务字段或编号。"""
    positions = [match.start() for match in re.finditer(r"}", candidate)]
    for position in reversed(positions):
        prefix = candidate[:position + 1].rstrip().rstrip(",")
        stack = _json_openers(prefix)
        if not stack or len(stack) > 4:
            continue
        closing = "".join("}" if opener == "{" else "]" for opener in reversed(stack))
        for text in (prefix + closing, re.sub(r",\s*([}\]])", r"\1", prefix + closing)):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict):
                return data
    return {}


def repair_json_payload(raw: str) -> dict:
    """JSON 修复：剥围栏/注释、截取对象体、去尾逗号；再修复被 max_tokens 截断的合法前缀。"""
    body = _strip_js_comments(_strip_fence(str(raw or "")))
    start, end = body.find("{"), body.rfind("}")
    if start < 0:
        return {}
    candidate = body[start:end + 1] if end >= 0 else body[start:]
    for text in (candidate, re.sub(r",\s*([}\]])", r"\1", candidate)):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    return _repair_truncated_json(candidate)


# ---------------------------------------------------------------- 骨架校验
def _clean_title(raw: Any) -> str:
    from icg.domain.technical_response_plan import short_chapter_title

    text = str(raw or "").strip()
    if not re.match(r"^\d+\s*[×xX*]", text):
        # 服务时段/规格前缀（7×24/12×5/2×GPU）不是章节编号，整体豁免；
        # 编号仅在紧跟合法章节分隔符（空白/、/.)）时剥离，避免误裁「1.2倍速」类量值。
        text = re.sub(r"^\d+(?:\.\d+)*(?!\.\d)(?=[\s、.．])\s*", "", text)
        text = re.sub(r"^[一二三四五六七八九十]+[、.．]\s*", "", text)
    text = re.sub(r"^第[\d一二三四五六七八九十百]+[章节篇][、.．\s]*", "", text).strip()
    return short_chapter_title(text) if len(text) > TITLE_LIMIT else text


def _normalize_skeleton(raw_nodes: Any) -> list[dict]:
    """骨架结构校验与轻量修复：不跳级、标题非空、禁兜底章名。返回带 leaf 标记的编号骨架。"""
    out: list[dict] = []
    for node in raw_nodes if isinstance(raw_nodes, list) else []:
        if not isinstance(node, dict):
            continue
        title = _clean_title(node.get("title"))
        if not title or title in BANNED_CHAPTER_TITLES:
            continue
        try:
            level = int(node.get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        level = 1 if not out else max(1, min(level, out[-1]["level"] + 1, 4))
        out.append({"level": level, "title": title})
    if len(out) < 1:
        return []
    return _number_skeleton(out)


def _number_skeleton(nodes: list[dict]) -> list[dict]:
    """按阅读顺序重排 1～4 级编号并重算 leaf；裁剪空节点后必须复用同一逻辑。"""
    out = [dict(node) for node in nodes]
    counters = [0, 0, 0, 0]
    for position, node in enumerate(out):
        level = int(node["level"])
        counters[level - 1] += 1
        for deeper in range(level, 4):
            counters[deeper] = 0
        node["number"] = ".".join(str(value) for value in counters[:level])
        node["leaf"] = position + 1 >= len(out) or int(out[position + 1]["level"]) <= level
    return out


# ---------------------------------------------------------------- 挂载校验
def _expand_refs(refs: Any, index: dict[str, list[str]]) -> list[str]:
    """模型可用组号或点号作答；去重/覆盖率之前统一把组号展开为点号。"""
    found: list[str] = []

    def add(key: str) -> None:
        if key in index and key not in found:
            found.append(key)

    raw_refs = refs if isinstance(refs, list) else [refs] if refs else []
    for ref in raw_refs:
        key = re.sub(r"\s", "", str(ref).upper())
        if key not in index:
            continue
        point_keys: list[str] = []
        if re.fullmatch(r"S-\d+", key):
            prefix = key + "-"
            point_keys = sorted(
                (candidate for candidate in index if candidate.startswith(prefix) and candidate[len(prefix):].isdigit()),
                key=lambda candidate: int(candidate[len(prefix):]),
            )
        if point_keys:
            for point_key in point_keys:
                add(point_key)
        else:
            add(key)
    return found


def _first_leaf_descendant(skeleton: list[dict], number: str) -> str:
    """非叶子节点编号 → 其首个叶子后代编号；找不到（编号不存在或本身已是叶子）返回空串。
    模型把编号挂到父节点时自动下推，保证「父节点绝不兼作叶子任务」的结构不变量。"""
    position = next((index for index, node in enumerate(skeleton) if node.get("number") == number), None)
    if position is None:
        return ""
    base_level = int(skeleton[position].get("level") or 1)
    for node in skeleton[position + 1:]:
        level = int(node.get("level") or 1)
        if level <= base_level:
            break
        if node.get("leaf"):
            return str(node.get("number") or "")
    return ""


def _normalize_mounts(raw_mounts: Any, skeleton: list[dict], index: dict[str, list[str]]) -> tuple[dict[str, list[str]], list[str]]:
    """返回 叶子编号 → 清单编号 映射与无效条目原因。每条编号只保留首次挂载。
    挂到非叶子父节点的编号自动下推到首个叶子后代（结构不变量：父节点绝不兼作叶子任务）；
    只有编号在骨架里完全不存在（连下推目标都没有）才记 non_leaf_node 问题。"""
    leaf_numbers = {node["number"] for node in skeleton if node.get("leaf")}
    leaf_titles = {node["title"]: node["number"] for node in skeleton if node.get("leaf")}
    all_numbers = {node["number"] for node in skeleton}
    mounts: dict[str, list[str]] = {}
    used: set[str] = set()
    problems: list[str] = []
    duplicate_refs: set[str] = set()
    for entry in raw_mounts if isinstance(raw_mounts, list) else []:
        if not isinstance(entry, dict):
            continue
        key = re.sub(r"\s", "", str(entry.get("node") or entry.get("number") or ""))
        if key not in leaf_numbers:
            title_key = str(entry.get("node") or entry.get("title") or "").strip()
            key = leaf_titles.get(title_key) or key  # 标题查不到时保留原编号，供父节点下推判断
        if key not in leaf_numbers and key in all_numbers:
            key = _first_leaf_descendant(skeleton, key)
        if key not in leaf_numbers:
            if entry.get("refs"):
                problems.append("non_leaf_node")
            continue
        refs: list[str] = []
        raw_refs = entry.get("refs")
        for raw_ref in raw_refs if isinstance(raw_refs, list) else [raw_refs]:
            for ref in _expand_refs(raw_ref, index):
                if ref in used:
                    duplicate_refs.add(ref)
                    continue
                used.add(ref)
                refs.append(ref)
        if not refs:
            continue
        bucket = mounts.setdefault(key, [])
        for ref in refs:
            if ref not in bucket:
                bucket.append(ref)
    if duplicate_refs:
        problems.append("duplicate_refs:" + "、".join(sorted(duplicate_refs)))
    return mounts, sorted(set(problems))


def narrative_digest(workflow: dict, digest: dict) -> dict:
    """Only mounted narrative obligations enter the plan, not the all-volume score catalog."""
    from icg.domain.technical_scope import mount_candidates
    from icg.domain.scoring_mirror_outline import technical_scoring_items

    rows = workflow.get("requirements") or {}
    mountable = {str(row["id"]) for row in mount_candidates(workflow) if row.get("id")}

    def eligible(ref: dict) -> bool:
        rid = str(ref.get("requirement_id") or "")
        return not rid or rid not in rows or rid in mountable

    groups = []
    for item in technical_scoring_items(digest):
        item.pop("_source_order", None)
        item["points"] = [point for point in item.get("points") or [] if eligible(point)]
        groups.append(item)
    return {**digest, "tech": [item for item in digest.get("tech") or [] if eligible(item)], "scoring": groups}


def _expected_refs(digest: dict) -> list[str]:
    expected = [item["id"] for item in digest.get("tech") or []]
    for group in digest.get("scoring") or []:
        expected += [point["id"] for point in group["points"]]
    return expected


def _ref_weights(digest: dict) -> dict[str, float]:
    """挂载候选择优权重。技术条款为 1；评分点按分值加权，避免模型为了凑 T 编号
    而牺牲 60/30/15 分核心评分项。权重只用于在多次模型输出之间仲裁，不改变清单事实。"""
    weights = {item["id"]: 1.0 for item in digest.get("tech") or []}
    for group in digest.get("scoring") or []:
        score = group.get("score") if isinstance(group.get("score"), (int, float)) else 0
        weight = 1.0 + float(score) / 5.0
        weights[group["id"]] = weight
        for point in group.get("points") or []:
            weights[point["id"]] = weight
    return weights


def _mount_score(mounts: dict[str, list[str]], weights: dict[str, float]) -> tuple[float, int]:
    refs = {ref for refs in mounts.values() for ref in refs}
    return sum(weights.get(ref, 1.0) for ref in refs), len(refs)


def _mount_quality(mounts: dict[str, list[str]], weights: dict[str, float]) -> tuple[float, int, float]:
    """字典序质量键：先最大化已覆盖要求权重，再最大化挂载数量；
    集中度（取负）只作为同等覆盖下的平局决胜项。

    不能把集中度做成减法罚分：罚分会让合并搜索在容量内“有空位却主动放弃补齐”，
    把本可自动挂载的要求丢进人工补挂池。集中倾倒由单节容量硬约束拦截，不靠罚分。"""
    total, count = _mount_score(mounts, weights)
    leaf_weights = [sum(weights.get(ref, 1.0) for ref in refs) for refs in mounts.values()]
    concentration = max(leaf_weights, default=0.0)
    return total, count, -concentration


def _merge_missing_mounts(
    best: dict[str, list[str]], candidates: list[dict[str, list[str]]], expected: list[str],
    weights: dict[str, float] | None = None, max_leaf_count: int | None = None,
) -> dict[str, list[str]]:
    """多次模型输出都是候选证据；缺项保留其在各候选中的所有有效叶子位置。

    合并不是“见第一个位置就填”：有容量约束时用小型回溯搜索选择不超限的位置。
    若某缺项在当前容量下无法安全补齐，它留在未挂载池；绝不为了形式全覆盖把单叶
    推回集中倾倒，也不因此否定本身合格的基底候选。
    """
    merged = {node: list(refs) for node, refs in best.items()}
    mounted = {ref for refs in merged.values() for ref in refs}
    missing = [ref for ref in expected if ref not in mounted]
    if not missing:
        return merged

    positions: dict[str, list[str]] = {}
    for candidate in candidates:
        for node, refs in candidate.items():
            for ref in refs:
                if ref in expected and ref in missing and node not in positions.setdefault(ref, []):
                    positions[ref].append(node)
    # 无容量约束时按候选质量顺序补齐，兼容旧调用；这仍保留所有位置的去重语义。
    if max_leaf_count is None:
        for ref in missing:
            node = (positions.get(ref) or [None])[0]
            if node:
                merged.setdefault(node, []).append(ref)
        return merged

    weights = weights or {ref: 1.0 for ref in expected}
    searchable = [ref for ref in missing if positions.get(ref)]
    # 位置最少的缺项先搜索，尽早暴露容量冲突；同位次保持 expected 顺序保证确定性。
    searchable.sort(key=lambda ref: (len(positions[ref]), expected.index(ref)))
    counts = {node: len(refs) for node, refs in merged.items()}
    best_merged: dict[str, list[str]] | None = None
    best_key: tuple[float, int, float] | None = None
    budget = 100000

    def consider() -> None:
        nonlocal best_merged, best_key
        key = _mount_quality(merged, weights)
        if best_key is None or key > best_key:
            best_key = key
            best_merged = {node: list(refs) for node, refs in merged.items()}

    def search(index: int) -> bool:
        """返回是否还应继续；budget 耗尽时保留当前最优并停止。"""
        nonlocal budget
        if budget <= 0:
            return False
        budget -= 1
        if index >= len(searchable):
            consider()
            return True
        ref = searchable[index]
        # 优先尝试当前挂载数少、且在候选中出现更早的位置；同分时保持确定性。
        choices = sorted(positions[ref], key=lambda node: (counts.get(node, 0), positions[ref].index(node)))
        for node in choices:
            if counts.get(node, 0) >= max_leaf_count:
                continue
            merged.setdefault(node, []).append(ref)
            counts[node] = counts.get(node, 0) + 1
            continuing = search(index + 1)
            merged[node].pop()
            counts[node] -= 1
            if not continuing:
                return False
        # 合规容量放不下时允许该缺项留在未挂载池；这比整体失败或超限倾倒更安全。
        return search(index + 1)

    search(0)
    return best_merged if best_merged is not None else merged


def prune_empty_skeleton(
    skeleton: list[dict], mounts: dict[str, list[str]],
) -> tuple[list[dict], dict[str, list[str]]]:
    """裁掉无挂载空叶子及因此变空的父节点，并同步重编号与 mounts 键。
    空叶子不进入可生成目录，避免整卷生成写入「待补」占位正文。"""
    keep: set[int] = set()
    for index, node in enumerate(skeleton):
        if not node.get("leaf") or not mounts.get(node.get("number")):
            continue
        keep.add(index)
        floor = int(node.get("level") or 1)
        for parent in range(index - 1, -1, -1):
            level = int(skeleton[parent].get("level") or 1)
            if level < floor:
                keep.add(parent)
                floor = level
                if floor == 1:
                    break
    ordered = sorted(keep)
    if not ordered:
        return [], {}
    renumbered = _number_skeleton([
        {"level": skeleton[index]["level"], "title": skeleton[index]["title"]}
        for index in ordered
    ])
    number_map: dict[str, str] = {}
    for position, index in enumerate(ordered):
        number_map[str(skeleton[index].get("number") or "")] = renumbered[position]["number"]
    remapped: dict[str, list[str]] = {}
    for node, refs in mounts.items():
        new_node = number_map.get(node)
        if new_node and refs:
            remapped[new_node] = list(refs)
    return renumbered, remapped


def _max_leaf_share(mounts: dict[str, list[str]], expected_count: int) -> float:
    return max((len(refs) for refs in mounts.values()), default=0) / max(1, expected_count)


def _discrete_share_limit(expected_count: int, cap: float) -> int:
    """离散可行单叶上限：少量编号的合法分配不可能满足比例上限时（如 1 条编号
    必然 100% 集中于某一叶），按 ceil 换算为可数上限且至少允许 1 条。"""
    return max(1, math.ceil(max(0, expected_count) * cap))


def _select_merged_mounts(
    candidates: list[dict[str, list[str]]], expected: list[str], weights: dict[str, float], leaf_count: int,
    *, discrete_share_cap: bool = False,
) -> dict[str, list[str]] | None:
    """重试耗尽后在多次模型输出间仲裁。合并只在集中度门槛内接受；
    合并会把某叶推回倾倒状态时，宁可换平衡候选或显式失败，也不产出失真目录。"""
    ordered = sorted(candidates, key=lambda item: _mount_quality(item, weights), reverse=True)
    best: dict[str, list[str]] | None = None
    best_key: tuple[float, int, float] | None = None
    cap = leaf_share_cap(leaf_count)
    enforce_share = cap < 1.0
    if enforce_share and discrete_share_cap:
        max_leaf_count = _discrete_share_limit(len(expected), cap)
    else:
        max_leaf_count = max(1, int(len(expected) * cap)) if enforce_share else None
    min_mounted = len(expected) * MIN_MOUNT_RATIO
    for base in ordered:
        merged = _merge_missing_mounts(base, ordered, expected, weights, max_leaf_count)
        if enforce_share:
            if discrete_share_cap:
                if max((len(refs) for refs in merged.values()), default=0) > _discrete_share_limit(len(expected), cap):
                    continue
            elif _max_leaf_share(merged, len(expected)) > cap:
                continue
        key = _mount_quality(merged, weights)
        if key[1] < min_mounted:
            # 覆盖率硬门槛：淘汰超限基底后，宁可显式失败也绝不返回低覆盖目录。
            continue
        if best_key is None or key > best_key:
            best, best_key = merged, key
    return best


def _digest_text(digest: dict, ref: str) -> str:
    for item in digest.get("tech") or []:
        if item["id"] == ref:
            return str(item.get("text") or "")
    for group in digest.get("scoring") or []:
        if group["id"] == ref:
            return str(group.get("item") or "")
        for point in group["points"]:
            if point["id"] == ref:
                return str(point.get("text") or "")
    return ""


# ---------------------------------------------------------------- 树构建与出参
def _points_for_refs(refs: list[str], digest: dict, index: dict[str, list[str]]) -> tuple[list[dict], list[str]]:
    """挂载编号 → 确定性响应要点（逐条 1:1，文本取清单原文，不编造）；组级编号展开到得分要点。"""
    points: list[dict] = []
    requirement_ids: list[str] = []
    for ref in refs:
        rids = list(index.get(ref) or [])
        if not rids:
            continue
        expanded = [ref]
        # 组级 S-xx 展开到点级，保证每个得分要点单独成条可追溯。
        for group in digest.get("scoring") or []:
            if group["id"] == ref and group["points"]:
                expanded = [point["id"] for point in group["points"]]
                break
        for leaf_ref in expanded:
            text = _digest_text(digest, leaf_ref)
            if text:
                points.append({"text": text, "refs": [leaf_ref]})
            for rid in index.get(leaf_ref) or []:
                if rid not in requirement_ids:
                    requirement_ids.append(rid)
    return points, requirement_ids


def build_from_mounts(workflow: dict, digest: dict, skeleton: list[dict], mounts: dict[str, list[str]]) -> dict[str, Any]:
    """骨架 + 全量挂载 → 目录任务/标题。漏挂编号只进校验与未挂载池，绝不倾倒兜底章。"""
    from icg.domain.technical_response_plan import validate_plan

    digest = narrative_digest(workflow, digest)
    index = digest_index(digest)
    expected = _expected_refs(digest)
    normalized_mounts: dict[str, list[str]] = {}
    owner_by_rid: dict[str, str] = {}
    seen_refs: set[str] = set()
    leaf_numbers = {node["number"] for node in skeleton if node.get("leaf") and
                    str(node.get("rendering_genre") or "narrative") not in ("commitment_letter", "deviation_table")}
    for number, refs in mounts.items():
        if number not in leaf_numbers:
            continue
        for ref in refs:
            for key in _expand_refs(ref, index):
                if key in seen_refs:
                    continue
                rids = index.get(key) or []
                owners = {owner_by_rid[rid] for rid in rids if rid in owner_by_rid}
                if len(owners) > 1:
                    continue  # conflicting group cannot pretend to be a single response
                destination = next(iter(owners), number)
                normalized_mounts.setdefault(destination, []).append(key)
                seen_refs.add(key)
                for rid in rids:
                    owner_by_rid[rid] = destination
    mounts = normalized_mounts
    reqs = workflow.get("requirements") or {}
    rejection_ids = [
        row["id"] for row in reqs.values()
        if row.get("is_rejection_criterion") and row.get("technical_clause")
        and row.get("requirement_type") != "qualification" and row.get("status") != "rejected"
    ]
    headings: list[dict] = []
    tasks: list[dict] = []
    metadata_keys = (
        "rendering_genre", "form_template_id", "scoring_item_id", "score_weight", "word_budget",
        "required_phrases", "grading_rubric", "requirement_anchor_id", "requirement_anchor_root", "requirement_anchor_binding_title",
        "secondary_scoring_item_ids",
    )
    for node in skeleton:
        heading = {"level": node["level"], "number": node["number"], "title": node["title"]}
        for key in metadata_keys:
            if node.get(key) not in (None, "", [], {}):
                heading[key] = node.get(key)
        if node.get("leaf"):
            refs = mounts.get(node["number"]) or []
            points, rids = _points_for_refs(refs, digest, index)
            task_id = new_id("task")
            heading.update({
                "requirement_id": rids[0] if rids else None, "task_id": task_id,
                "requirement_ids": rids, "mount_ids": list(rids),
                "score_refs": [rid for rid in rids if (reqs.get(rid) or {}).get("section_kind") == "scoring"],
                "constraint_ids": [], "points": points,
            })
            task = {
                "task_id": task_id, "title": node["title"], "theme": node["title"],
                "requirement_ids": rids, "response_strategy": "point_by_point",
                "response_points": [point["text"] for point in points],
                "digest_refs": sorted({ref for point in points for ref in point["refs"] if ref}),
                "rejection_requirement_ids": list(rejection_ids), "constraint_ids": [],
                "generation_status": "pending", "response_status": "not_started",
                "verification_status": "unchecked", "outline_number": node["number"], "chapter_id": None,
            }
            for key in metadata_keys:
                if node.get(key) not in (None, "", [], {}):
                    task[key] = node.get(key)
            tasks.append(task)
        headings.append(heading)
    # ISSUE-076 T02：初始编目确定性自动兜底挂载——模型挂载后残余合法条款按语义/词面/主题
    # 打分归入最匹配叶子（标注 mount_origin=auto），在 validate_plan 之前消除未挂载残余。
    from icg.domain.outline_auto_mount import auto_mount_remaining
    mountable_headings = [
        heading for heading in headings
        if str(heading.get("rendering_genre") or "narrative") not in ("commitment_letter", "deviation_table")
    ]
    auto = auto_mount_remaining(workflow, mountable_headings, tasks, for_capacity_reflow=True)
    from icg.domain.outline_capacity import fit_capacity
    headings, tasks, capacity = fit_capacity(workflow, headings, tasks, digest)
    from icg.domain.technical_scope import primary_requirement_ids
    actual_rids = primary_requirement_ids(headings)
    actual_refs = {ref for task in tasks for ref in task.get("digest_refs") or []}
    missing_refs = [ref for ref in expected if ref not in actual_refs and (
        not index.get(ref) or not set(index[ref]) <= actual_rids
    )]
    rows = [
        row for row in reqs.values()
        if row.get("technical_clause") and row.get("status") != "rejected" and not row.get("merged_into")
    ]
    validation_tasks = [
        task for task in tasks
        if task.get("requirement_ids") or (
            not task.get("scoring_item_id")
            and str(task.get("rendering_genre") or "narrative") not in ("commitment_letter", "deviation_table")
        )
    ]
    check = validate_plan(rows, validation_tasks, headings)
    # Auto-assignment diagnostics follow renumbered *actual* leaf locations.
    numbers_by_rid = {rid: heading["number"] for heading in headings for rid in heading.get("requirement_ids") or []}
    check["auto_mounted"] = [{**entry, "leaf_number": numbers_by_rid.get(entry["rid"], entry["leaf_number"])} for entry in auto["mounted"]]
    check["capacity"] = capacity
    if not capacity["passed"]:
        check["issues"] = list(check.get("issues") or []) + ["目录挂载容量不可行，需拆分或修正超长原始条款"]
        check["passed"] = False
    if auto["unplaced"]:
        check["auto_unplaced"] = auto["unplaced"]
    from icg.domain.technical_blueprint import attach_outline_warnings
    check = attach_outline_warnings(check, headings)
    check["unmounted_digest_refs"] = missing_refs
    check["patched_requirement_ids"] = []
    if missing_refs:
        check["passed"] = False
        check["issues"] = list(check.get("issues") or []) + [
            f"{len(missing_refs)} 条清单编号未挂载，保留在未挂载池"
        ]
    return {"tasks": tasks, "headings": headings, "validation": check}


# ---------------------------------------------------------------- 模型调用与重试
def _call_json(model: Any, system: str, user: str, profile: Any = None) -> str:
    from icg.infra.openai_model import TREE_CALL, call_with_profile

    return str(call_with_profile(model.suggest, system, user, profile=profile or TREE_CALL) or "")


def _failure_record(stage: str, attempts: int, detail: dict[str, Any] | None, invalid: bool, raw_excerpt: str = "") -> dict[str, Any]:
    record = {
        "stage": stage,
        "attempts": attempts,
        "invalid_output": invalid,
        "timeout": bool((detail or {}).get("timeout")),
        "type": (detail or {}).get("type") or "",
        "message": (detail or {}).get("message") or "",
        "chain": (detail or {}).get("chain") or [],
        "raw_output_excerpt": str(raw_excerpt or "")[:500],
    }
    return record


def _stage_skeleton(workflow: dict, digest: dict, model: Any) -> tuple[list[dict], dict[str, Any] | None]:
    user = skeleton_user(workflow, digest)
    last_error: dict[str, Any] | None = None
    invalid = False
    last_raw = ""
    diagnostics: list[dict[str, Any]] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        audit = {
            "stage": "skeleton", "round": attempt, "batch_index": None,
            "missing_refs": [], "duplicate_refs": [], "overloaded_leaves": {},
            "coverage_ratio": 0.0, "raw_output_excerpt": "",
        }
        diagnostics.append(audit)
        try:
            raw = _call_json(model, SKELETON_SYSTEM, user, profile=SKELETON_CALL)
            last_raw = raw
            audit["raw_output_excerpt"] = _raw_output_excerpt(raw)
        except Exception as exc:
            last_raw = ""
            last_error = _error_detail(exc)
            audit["error"] = last_error
            continue
        payload = repair_json_payload(raw)
        skeleton = _normalize_skeleton(payload.get("nodes") or payload.get("outline") or [])
        if skeleton:
            return skeleton, None
        invalid = True
        last_error = None
    failure = _failure_record("skeleton", MAX_ATTEMPTS, last_error, invalid, _raw_output_excerpt(last_raw))
    failure["diagnostics"] = diagnostics
    return [], failure


def _mount_batches(expected: list[str]) -> list[list[str]]:
    """待挂载编号超过阈值时按 20～25 条分批；不超过时单批即全量。"""
    if len(expected) <= MOUNT_BATCH_THRESHOLD:
        return [list(expected)]
    return [expected[index:index + MOUNT_BATCH_SIZE] for index in range(0, len(expected), MOUNT_BATCH_SIZE)]


def _stage_mount(
    workflow: dict, digest: dict, model: Any, skeleton: list[dict], index: dict[str, list[str]],
    *, discrete_share_cap: bool = False, fit_capacity: bool = False,
) -> tuple[dict[str, list[str]], dict[str, Any] | None]:
    expected = list(dict.fromkeys(_expected_refs(digest)))
    if not expected:
        return {}, None
    batches = _mount_batches(expected)
    leaf_count = sum(1 for node in skeleton if node.get("leaf"))
    cap = leaf_share_cap(leaf_count)
    limit = _discrete_share_limit(len(expected), cap) if discrete_share_cap else max(1, math.floor(len(expected) * cap))
    diagnostics: list[dict[str, Any]] = []
    candidates: list[dict[str, list[str]]] = []
    last_error: dict[str, Any] | None = None
    last_excerpt = ""

    def overloaded(mounts: dict[str, list[str]]) -> dict[str, int]:
        return {node: len(refs) for node, refs in mounts.items() if len(refs) > limit}

    def merge(target: dict[str, list[str]], incoming: dict[str, list[str]]) -> None:
        assigned = {ref for refs in target.values() for ref in refs}
        for node, refs in incoming.items():
            fresh = [ref for ref in refs if ref not in assigned]
            if fresh:
                target.setdefault(node, []).extend(fresh)
                assigned.update(fresh)

    def request(refs: list[str], round_no: int, batch_index: int | None, phase: str,
                feedback: str = "") -> tuple[dict[str, list[str]], list[str], list[str]]:
        nonlocal last_error, last_excerpt
        user = mount_user(workflow, digest, skeleton, only_refs=set(refs), feedback=feedback,
                          batch_note=f"本批只挂载本批列出的 {len(refs)} 条编号。")
        last_error = None
        last_excerpt = ""
        problems: list[str] = []
        mounts: dict[str, list[str]] = {}
        try:
            raw = _call_json(model, MOUNT_SYSTEM, user)
            last_excerpt = _raw_output_excerpt(raw)
            payload = repair_json_payload(raw)
            entries = payload.get("mounts") or payload.get("nodes")
            allowed = set(refs)
            bounded_index = {key: value for key, value in index.items()
                             if key in allowed or any(ref in allowed for ref in _expand_refs(key, index))}
            mounts, problems = _normalize_mounts(entries, skeleton, bounded_index)
            used_refs = {key for keys in mounts.values() for key in keys}
            if not mounts:
                problems.append("no_valid_mounts")
            for entry in entries if isinstance(entries, list) else []:
                if not isinstance(entry, dict):
                    continue
                raw_refs = entry.get("refs")
                for ref in raw_refs if isinstance(raw_refs, list) else [raw_refs] if raw_refs else []:
                    if not _expand_refs(ref, bounded_index):
                        problems.append("unknown_or_out_of_batch_ref")
        except Exception as exc:
            last_error = _error_detail(exc)
            problems.append("model_call_failed")
            used_refs = set()
        missing = [ref for ref in refs if ref not in used_refs]
        duplicates = sorted({ref for problem in problems if problem.startswith("duplicate_refs:")
                             for ref in problem.split(":", 1)[1].split("、")})
        diagnostics.append({
            "stage": "mount", "round": round_no, "batch_index": batch_index, "phase": phase,
            "missing_refs": missing, "duplicate_refs": duplicates, "overloaded_leaves": overloaded(mounts),
            "coverage_ratio": len(used_refs) / len(refs), "raw_output_excerpt": last_excerpt,
            "problems": sorted(set(problems)), "error": last_error,
        })
        return mounts, missing, problems

    feedback = ""
    checkpoint: dict[str, list[str]] = {}
    for round_no in range(1, MAX_ATTEMPTS + 1):
        # A valid assignment belongs to its source batch, not a random rerun.
        # Retain successful semantic work across attempts and only request
        # still unresolved refs. Capacity reflow happens deterministically on
        # the complete set afterwards.
        combined: dict[str, list[str]] = {node: refs[:] for node, refs in checkpoint.items()} if fit_capacity else {}
        done = {ref for refs in combined.values() for ref in refs}
        pending_batches = [[ref for ref in batch if ref not in done] for batch in batches]
        for batch_index, batch in enumerate(pending_batches, start=1):
            if not batch:
                continue
            mounts, missing, problems = request(batch, round_no, batch_index, "batch", feedback)
            if len(batches) > 1 and (missing or problems):
                # Keep valid assignments. Invalid entries can only displace refs from this batch.
                retry_refs = missing or batch
                guidance = {
                    "non_leaf_node": "输出中的节点不存在，请使用骨架已有叶子编号",
                    "no_valid_mounts": "没有可接受的挂载，请输出 JSON mounts 数组",
                    "unknown_or_out_of_batch_ref": "输出中含非法或本批以外的编号",
                    "model_call_failed": "上一请求没有可用回包，请按本批清单重试",
                }
                reasons = "；".join(
                    "重复挂载 " + item.split(":", 1)[1] if item.startswith("duplicate_refs:") else guidance[item]
                    for item in dict.fromkeys(problems)
                )
                correction = f"本批错误：{reasons or '遗漏编号'}。待修复编号：{'、'.join(retry_refs)}。"
                repaired, _, retry_problems = request(retry_refs, round_no, batch_index, "batch_retry", correction)
                if missing:
                    merge(mounts, repaired)
                elif repaired and not retry_problems:
                    mounts = repaired
            merge(combined, mounts)
        mounted = {ref for refs in combined.values() for ref in refs}
        missing = [ref for ref in expected if ref not in mounted]
        if missing and len(missing) <= max(2, min(6, len(expected) // 10)):
            patch, _, _ = request(
                missing, round_no, None, "tail",
                "主体挂载已经完成。只补挂以下未挂载编号：" + "、".join(missing),
            )
            merge(combined, patch)

        excess = overloaded(combined)
        if fit_capacity and not missing:
            # Semantic assignment is complete. Re-running the same model against
            # an inherently inadequate fixed skeleton cannot solve feasibility;
            # the actual plan is expanded and checked in build_from_mounts.
            diagnostics.append({"stage": "mount", "round": round_no, "phase": "capacity_reflow",
                                "batch_index": None, "missing_refs": [], "duplicate_refs": [],
                                "overloaded_leaves": excess, "coverage_ratio": 1.0, "raw_output_excerpt": ""})
            return combined, None
        if fit_capacity:
            checkpoint = {node: refs[:] for node, refs in combined.items()}
        if excess and not fit_capacity:
            moving = [ref for node in excess for ref in combined[node]]
            retained = {node: refs[:] for node, refs in combined.items() if node not in excess}
            redistribution = (
                f"以下超载叶子必须局部重平衡：{excess}。每一叶最多 {limit} 条。"
                f"其余叶子保留的既有挂载数：{ {node: len(refs) for node, refs in retained.items()} }。"
                "只能重分配本次列出的编号，不动其他编号。"
            )
            for offset, batch in enumerate(_mount_batches(moving), start=1):
                occupancy = {node: len(refs) for node, refs in retained.items()}
                patch, _, _ = request(batch, round_no, offset, "rebalance", redistribution
                                      + f"计入本轮已修复各批后的实时占用：{occupancy}。")
                merge(retained, patch)
            restored = {ref for refs in retained.values() for ref in refs}
            if all(ref in restored for ref in moving) and not overloaded(retained):
                combined = retained

        mounted = {ref for refs in combined.values() for ref in refs}
        missing = [ref for ref in expected if ref not in mounted]
        excess = overloaded(combined)
        diagnostics.append({
            "stage": "mount", "round": round_no, "batch_index": None, "phase": "round",
            "missing_refs": missing, "duplicate_refs": [], "overloaded_leaves": excess,
            "coverage_ratio": len(mounted) / len(expected), "raw_output_excerpt": "",
        })
        if combined:
            candidates.append(combined)
        if not missing and not excess:
            return combined, None
        feedback = f"上轮遗留：遗漏编号 {'、'.join(missing)}，超载叶子 {excess}。请按本批清单重跑挂载。"

    if candidates:
        if fit_capacity:
            ordered = sorted(candidates, key=lambda item: _mount_quality(item, _ref_weights(digest)), reverse=True)
            merged = _merge_missing_mounts(ordered[0], ordered, expected)
            if {ref for bucket in merged.values() for ref in bucket} == set(expected):
                return merged, None
        merged = _select_merged_mounts(
            candidates, expected, _ref_weights(digest), leaf_count, discrete_share_cap=discrete_share_cap,
        )
        if merged is not None:
            return merged, None
    failure = _failure_record("mount", MAX_ATTEMPTS, last_error, True, last_excerpt)
    failure["diagnostics"] = diagnostics
    return {}, failure


def outline_two_stage(workflow: dict, digest: dict, model: Any) -> dict[str, Any] | None:
    """两阶段模型目录规划。任何阶段重试耗尽仍失败返回 None，失败细节写入 workflow['_outline_model_error']。"""
    workflow.pop("_outline_model_error", None)
    skeleton, failure = _stage_skeleton(workflow, digest, model)
    if not skeleton:
        workflow["_outline_model_error"] = failure
        return None
    index = digest_index(digest)
    mounts, failure = _stage_mount(workflow, digest, model, skeleton, index, fit_capacity=True)
    if failure is not None:
        workflow["_outline_model_error"] = failure
        return None
    skeleton, mounts = prune_empty_skeleton(skeleton, mounts)
    if not skeleton:
        workflow["_outline_model_error"] = _failure_record("mount", MAX_ATTEMPTS, None, True)
        return None
    return build_from_mounts(workflow, digest, skeleton, mounts)


def _failure_reason(record: dict[str, Any] | None) -> str:
    if not record:
        return f"{MODEL_FAILED}。"
    if record.get("stage") == "anchors":
        return "显性原文需求清单尚未完整核验或挂载，请核对清单、来源和目录。旧稿仅供参考。"
    if record.get("stage") == "capacity":
        return "目录容量校验失败：挂载数或必答输入超出单节可行预算。请核对原始条款和目录，旧稿仅供参考。"
    stage = "章节骨架" if record.get("stage") == "skeleton" else "要点挂载"
    if record.get("timeout"):
        cause = "模型调用超时"
    elif record.get("invalid_output") and not record.get("type"):
        cause = "模型输出无法解析或不合法"
    elif record.get("type"):
        cause = f"{record['type']}: {record['message']}"[:120]
    else:
        cause = "模型输出不完整"
    retries = max(0, int(record.get("attempts") or 1) - 1)
    return (
        f"{MODEL_FAILED}（{stage}阶段：{cause}，已自动重试 {retries} 次）。"
        "未生成可用目录，请检查模型服务后点击「重新生成目录」。"
    )


def _failed_plan(workflow: dict, failure: dict[str, Any] | None, selection: dict | None = None,
                 requested_mode: str | None = None) -> dict[str, Any]:
    # Keep the visible tree for reference. It cannot be confirmed while this failure is active.
    # Requested mode is diagnostics; actual mode remains the mode that produced the retained tree.
    failure = dict(failure or {})
    if selection:
        failure.update({"requested_mode": requested_mode, "selected_mode": selection.get("outline_mode"),
                        "selection_reason": selection.get("outline_mode_reason")})
    workflow["plan_confirmed"] = False
    workflow["outline_source"] = workflow.get("outline_source") or ""
    workflow["tree_model_failed"] = True
    workflow["outline_reason"] = _failure_reason(failure)
    workflow["outline_model_error"] = failure or {}
    validation = {"passed": False, "issues": [workflow["outline_reason"]]}
    workflow["plan_validation"] = validation
    return {"tasks": [], "headings": [], "validation": validation}


def plan_technical_outline(workflow: dict, model: Any = None) -> dict[str, Any]:
    """主路径：三张清单 → 模型两阶段拟目录。

    没有可用本地模型时（仅解析期草稿）回落规则目录；模型可用但规划失败时绝不静默
    塞入通用规则目录——返回空 plan，失败原因写 workflow，由编排层仅记录错误供前端重试。
    """
    from icg.domain.technical_model_extract import usable_local_model
    from icg.domain.technical_response_plan import apply_response_plan

    digest = narrative_digest(workflow, build_digest(workflow))
    if model is None:
        model = workflow.get("tree_model")
    from icg.domain.scoring_mirror_outline import build_scoring_mirror_tree, select_outline_mode
    requested_mode = workflow.get("outline_mode_preference") or workflow.get("requested_outline_mode")
    selection = select_outline_mode(workflow, requested_mode, digest=digest)
    def failed(failure: dict | None) -> dict:
        return _failed_plan(workflow, failure, selection, requested_mode)

    def finish(plan: dict) -> dict:
        validation = plan.get("validation") or {}
        audit = validation.get("anchor_audit") or {}
        if audit and not audit.get("passed"):
            return failed({"stage": "anchors", "anchor_audit": audit})
        capacity = validation.get("capacity")
        if isinstance(capacity, dict) and not capacity.get("passed"):
            return failed({"stage": "capacity", "capacity": capacity, "message": "挂载/必答预算不可行"})
        if selection.get("requirement_mirror") and not validation.get("passed"):
            return failed({"stage": "anchors", "anchor_audit": audit,
                           "unmounted_digest_refs": validation.get("unmounted_digest_refs") or [],
                           "unmapped_requirement_ids": validation.get("unmapped_requirement_ids") or []})
        workflow["outline_mode"] = selection["outline_mode"]
        workflow["outline_mode_reason"] = selection["outline_mode_reason"]
        return plan

    if selection.get("unresolved_anchor_ids"):
        return failed({"stage": "anchors", "unresolved_anchor_ids": selection["unresolved_anchor_ids"]})
    if model is not None and not usable_local_model(model) and not (
        selection.get("requirement_mirror") and selection["outline_mode"] == "topic"
    ):
        failure = _failure_record("skeleton", 0, {"type": "ModelUnavailable", "message": "本地目录模型不可用"}, False)
        failure["diagnostics"] = []
        return failed(failure)
    if selection["outline_mode"] == "scoring_mirror":
        # 评分镜像的骨架由评分表确定性锁定，不要求模型可用；模型只用于 T-xx 归类，
        # 无模型时 build_from_mounts 的确定性自动挂载仍保证目录可先进入人工确认闸门。
        plan = build_scoring_mirror_tree(workflow, digest, model)
        mirror_failure = workflow.pop("scoring_mirror_mount_fallback", None)
        if mirror_failure:
            return failed(mirror_failure)
        if plan.get("headings"):
            plan = finish(plan)
            if not plan.get("headings"):
                return plan
            workflow.pop("_outline_model_error", None)
            workflow.pop("outline_model_error", None)
            workflow["response_tasks"] = {task["task_id"]: task for task in plan["tasks"]}
            workflow["plan_validation"] = plan["validation"]
            workflow["outline_source"] = "scoring_mirror"
            workflow["tree_model_failed"] = False
            workflow["outline_reason"] = ""
            return plan
        return failed({"stage": "mount", "type": "NoScoringMirrorPlan", "message": "评分镜像未形成可用目录"})
    if selection.get("requirement_mirror"):
        # Explicit service/function list is a locked source-backed skeleton,
        # even when the old client labels this branch "topic".
        from icg.domain.requirement_mirror_outline import build_requirement_mirror
        plan, failure = build_requirement_mirror(workflow, digest,
                                                  model if model is not None and usable_local_model(model) else None)
        if failure or not plan or not plan.get("headings"):
            return failed(failure or {"stage": "anchors"})
        plan = finish(plan)
        if not plan.get("headings"):
            return plan
        workflow.pop("_outline_model_error", None)
        workflow.pop("outline_model_error", None)
        workflow["response_tasks"] = {task["task_id"]: task for task in plan["tasks"]}
        workflow["plan_validation"] = plan["validation"]
        workflow["outline_source"] = "requirement_mirror"
        workflow["tree_model_failed"] = False
        workflow["outline_reason"] = ""
        return plan
    if model is None:
        return finish(apply_response_plan(workflow, model=None))
    plan = outline_two_stage(workflow, digest, model)
    if plan is None or not plan.get("headings"):
        return failed(workflow.pop("_outline_model_error", None))
    plan = finish(plan)
    if not plan.get("headings"):
        return plan
    workflow.pop("_outline_model_error", None)
    workflow.pop("outline_model_error", None)
    workflow["response_tasks"] = {task["task_id"]: task for task in plan["tasks"]}
    workflow["plan_validation"] = plan["validation"]
    workflow["outline_source"] = "model"
    workflow["tree_model_failed"] = False
    workflow["outline_reason"] = ""
    return plan

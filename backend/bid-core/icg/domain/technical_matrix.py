# 为什么有这个文件：技术分册的矩阵响应从历史标书取做法。
# 它解决什么问题：历史做法要和本次招标条款比较。高于要求是正偏离，低于要求是负偏离，正好符合才是无偏离。

from __future__ import annotations

import json
import re
from typing import Any, Callable

from icg.domain.domain import DomainError

BOOK = re.compile(r"《[^》]{2,40}》")
JUDGMENT = re.compile(r"\{.*\}", re.S)
KINDS = {
    "无偏离": ("comply", "none"),
    "正偏离": ("exceed", "positive"),
    "负偏离": ("deviate", "negative"),
}
JUDGE_SYSTEM = (
    "你只判断历史做法相对本次招标条款是更高、更低，还是正好符合。"
    "只输出一行 JSON：{\"deviation\":\"无偏离|正偏离|负偏离\",\"reason\":\"...\"}。"
    "高于招标要求是正偏离，低于招标要求是负偏离，正好符合才是无偏离。"
    "正偏离要写明优在哪一项、优多少。负偏离要写明哪一项做不到。"
    "不要编造项目名称、报价、人员和证书。"
)
_search_fn: Callable[[str], list[dict]] | None = None
_draft_fn: Callable[[str], str] | None = None
_judge_fn: Callable[[str, str], dict] | None = None


def bind_history_search(fn: Callable[[str], list[dict]] | None):
    global _search_fn
    previous = _search_fn
    _search_fn = fn
    return previous


def reset_history_search(previous) -> None:
    global _search_fn
    _search_fn = previous


def bind_history_draft(fn: Callable[[str], str] | None):
    global _draft_fn
    previous = _draft_fn
    _draft_fn = fn
    return previous


def reset_history_draft(previous) -> None:
    global _draft_fn
    _draft_fn = previous


def bind_deviation_judge(fn: Callable[[str, str], dict] | None):
    global _judge_fn
    previous = _judge_fn
    _judge_fn = fn
    return previous


def reset_deviation_judge(previous) -> None:
    global _judge_fn
    _judge_fn = previous


def visible_quote(quote: str, clause: str) -> str:
    """去掉本次条款里没有的其他项目名称。数字留给偏离判断。"""

    def book(match: re.Match[str]) -> str:
        return match.group(0) if match.group(0) in clause else ""

    return re.sub(r"\s+", " ", BOOK.sub(book, quote or "")).strip()


def parse_judgment(text: str) -> dict:
    matched = JUDGMENT.search(text or "")
    if matched is None:
        raise ValueError("模型没有给出偏离判断")
    data = json.loads(matched.group(0))
    deviation = str(data.get("deviation") or "")
    if deviation not in KINDS:
        raise ValueError("偏离判断只能是无偏离、正偏离或负偏离")
    return {"deviation": deviation, "reason": str(data.get("reason") or "").strip()}


def judge_deviation(clause: str, quote: str, model: Any = None) -> dict:
    """有注入的判断时用注入结果。否则只把条款和历史做法交给本地模型。"""
    if _judge_fn is not None:
        return parse_judgment(json.dumps(_judge_fn(clause, quote), ensure_ascii=False))
    if model is None or not getattr(model, "is_real_model", False) or getattr(model, "is_local", False) is False:
        raise RuntimeError("没有本地模型，不能判断历史做法是否偏离")
    from icg.infra.openai_model import AuditIoLabel, JSON_CALL, call_with_profile, is_public_model_url

    url = getattr(model, "base_url", "") or ""
    if url and is_public_model_url(url):
        raise RuntimeError("本地部署已打开，公网地址不能判断偏离")
    payload = f"本次招标条款：{clause}\n历史做法：{quote}"
    with AuditIoLabel("DEVIATION"):
        return parse_judgment(call_with_profile(model.suggest, JUDGE_SYSTEM, payload, profile=JSON_CALL))


def local_draft(clause: str) -> str:
    """没有接通本地模型时的替身。只复述本次条款，不写其他项目。"""
    return f"无偏离。按本次招标文件响应「{clause}」。"


def _fail(row: dict, origin: str) -> None:
    row.update(response="", response_type=None, deviation_type=None, response_origin=origin,
               history_filename="", history_quote="", status="pending")


def _hit_source(item: dict) -> str:
    return str(item.get("source") or "history")


def _material_sources(hits: list[dict]) -> list[dict]:
    return [
        {"filename": str(item.get("filename") or ""), "quote": str(item.get("quote") or "")}
        for item in hits
        if _hit_source(item) == "materials"
    ]


def _best_history_hit(hits: list[dict]) -> dict | None:
    history = [item for item in hits if _hit_source(item) == "history"]
    if not history:
        return None
    history.sort(key=lambda item: float(item.get("score") or 0), reverse=True)
    return history[0]


def _pick_history_quote(chunks: list[dict], clause: str) -> tuple[str, str] | None:
    """从本节检索结果里取最高分历史片段，供偏离判断。"""
    from icg.domain.technical_rag import retrieved_chunk_dataset_kind

    history = [item for item in chunks if retrieved_chunk_dataset_kind(item) == "history"]
    if not history:
        return None
    history.sort(key=lambda item: float(item.get("score") or 0), reverse=True)
    best = history[0]
    filename = str(best.get("name") or best.get("filename") or "")
    quote = visible_quote(str(best.get("content") or best.get("quote") or ""), clause)
    if not quote.strip():
        return None
    return filename, quote


def _excluded_from_deviation(row: dict) -> bool:
    """非技术/残句过滤条款绝不参与偏离判定：它们不构成真实技术能力缺口（ISSUE-060）。

    row_is_non_tech 的文本兜底只适用于技术流水线行（technical_clause）：双册项目的商务/资格行
    本来就不带该标记，它们是响应矩阵的合法对象，必须照常检索填写，否则会误伤矩阵覆盖率。
    """
    from icg.domain.technical_clause_cleaning import row_excluded_from_technical
    from icg.domain.technical_constraint_context import row_is_non_tech

    if row_excluded_from_technical(row):
        return True
    return bool(row.get("technical_clause")) and row_is_non_tech(row)


def deviate_section_rows(req_rows: list[dict], chunks: list[dict], model: Any) -> dict[str, str]:
    """本节偏离判定。已有 response_type 的行保留；否则对历史命中判偏离。调用方必须接着进入 write_section。"""
    response_types: dict[str, str] = {}
    for row in req_rows:
        rid = str(row.get("id") or "")
        if not rid:
            continue
        if _excluded_from_deviation(row):
            continue
        if row.get("response_type"):
            response_types[rid] = str(row["response_type"])
            continue
        picked = _pick_history_quote(chunks, str(row.get("text") or ""))
        if picked is None:
            continue
        filename, quote = picked
        _apply_history(row, str(row.get("text") or ""), filename, quote, model)
        if row.get("response_type"):
            response_types[rid] = str(row["response_type"])
    return response_types


def _write_history(row: dict, clause: str, filename: str, quote: str, judgment: dict) -> None:
    kind, deviation_type = KINDS[judgment["deviation"]]
    reason = judgment["reason"]
    if kind != "comply" and not reason:
        _fail(row, "draft_failed")
        row.update(history_filename=filename, history_quote=quote)
        return
    response = f"{judgment['deviation']}。{reason}" if reason else f"无偏离。按本次招标文件响应「{clause}」。"
    row.update(
        response=response,
        response_type=kind,
        deviation_type=deviation_type,
        deviation_reason=reason if kind != "comply" else "",
        response_origin="history",
        history_filename=filename,
        history_quote=quote,
        status="pending",
    )


def _apply_history(row: dict, clause: str, filename: str, quote: str, model: Any) -> None:
    try:
        judgment = judge_deviation(clause, quote, model)
    except Exception:
        _fail(row, "draft_failed")
        row.update(history_filename=filename, history_quote=quote)
        return
    _write_history(row, clause, filename, quote, judgment)


def _task_groups(workflow: dict, rows: list[dict]) -> list[list[dict]]:
    """同一响应任务的条款共享一次偏离判断。没有任务的条款仍各判一次。"""
    stored = workflow.get("response_tasks") or {}
    ordered = list(stored.values()) if isinstance(stored, dict) else list(stored)
    by_id: dict[str, dict] = {}
    for row in rows:
        rid = str(row.get("id") or "")
        if rid and rid not in by_id:
            by_id[rid] = row
    groups: list[list[dict]] = []
    seen: set[int] = set()
    for task in ordered:
        if not isinstance(task, dict):
            continue
        members: list[dict] = []
        for rid in task.get("requirement_ids") or []:
            row = by_id.get(str(rid))
            if row is None or id(row) in seen:
                continue
            seen.add(id(row))
            members.append(row)
        if members:
            groups.append(members)
    for row in rows:
        if id(row) not in seen:
            groups.append([row])
    return groups


def _best_task_quote(pending: list[tuple[dict, str, list[dict], dict | None]]) -> tuple[str, str, str] | None:
    chosen: tuple[float, str, str, str] | None = None
    for _row, clause, _materials, hit in pending:
        if not hit:
            continue
        quote = visible_quote(str(hit.get("quote") or ""), clause)
        if not quote.strip():
            continue
        score = float(hit.get("score") or 0)
        if chosen is None or score > chosen[0]:
            chosen = (score, str(hit.get("filename") or ""), quote, clause)
    if chosen is None:
        return None
    return chosen[1], chosen[2], chosen[3]


def effective_response_present(row: dict, chapter_content: str | None = None, *, force_substantive: bool = False) -> bool:
    """响应有效性单一口径（Devin Review 修复2）：合规检查、实时定稿、导出门禁共享。

    1. 矩阵 response 非空且无待补占位 → 有效；
    2. awaiting_generation 且属 technical_clause 的行：响应由本标正文单向提炼（SSOT），
       仅当其挂载章节的正文已生成有效内容（非空、非占位、长度达标）才视为有效——
       正文未生成时没有可提炼的真源，必须继续拦截；
    3. 其余空响应一律无效。
    """
    resp = str(row.get("response") or "").strip()
    if resp and "待补" not in resp:
        return True
    if row.get("response_origin") == "awaiting_generation" and row.get("technical_clause"):
        body = str(chapter_content or "").strip()
        # 有效性口径按「非空、非占位」：正文即便简短，只要是真实承诺内容即视为可提炼真源。
        if not body or "待补" in body or "待人工补充" in body or "待确认" in body:
            return False
        # Devin Review 二轮修复4：星号/关键条款还须实质匹配——章节正文中必须存在与
        # 当前条款匹配的承诺单元（复用偏离提炼的命中判定）；仅章节非空或兜底文本不算。
        # 此处只读核验，不回写 row.response（提炼回填由导出链SSOT负责）。
        # Devin Review 封板修复2：R28 等规则对未标星关键技术指标行同样要求逐条实质匹配，
        # 由调用方以 force_substantive 强制开启，不得以整章非空放行。
        if force_substantive or _is_critical_row(row):
            return _chapter_content_matches_clause(row, body)
        return True
    return False


def distilled_response_fragment(row: dict, chapter_content: str | None) -> str:
    """提炼条款在章节正文中的实质响应片段（复用偏离提炼命中判定）；无匹配返回空串。

    Devin Review 封板修复2：R28 的指标/负偏离校验必须作用在该片段上，
    而不是读 awaiting 态下本就为空的 row.response。
    """
    body = str(chapter_content or "").strip()
    if not body or "待补" in body or "待人工补充" in body or "待确认" in body:
        return ""
    try:
        from icg.domain.technical_volume import _match_response_unit, _response_units, complete_clause_text
    except ImportError:
        return ""
    clause = complete_clause_text(row)
    if not clause.strip():
        return ""
    return _match_response_unit(clause, _response_units(body)) or ""


def _is_critical_row(row: dict) -> bool:
    """星号/关键条款判定——与 check_orchestrator / 定稿门禁同一口径。"""
    try:
        from icg.domain.check_orchestrator import CheckOrchestratorMixin
        if CheckOrchestratorMixin._is_critical_requirement(row):
            return True
    except ImportError:
        pass
    return str(row.get("importance") or "").lower() in ("star", "disqualification") or bool(row.get("star"))


def _chapter_content_matches_clause(row: dict, body: str) -> bool:
    """复用 technical_volume 的正文提炼命中判定：条款在章节正文中有实质响应单元才算有效。"""
    try:
        from icg.domain.technical_volume import _match_response_unit, _response_units, complete_clause_text
    except ImportError:  # 防御：模块重构期导入失败时按未匹配从严处理
        return False
    clause = complete_clause_text(row)
    if not clause.strip():
        return False
    units = _response_units(body)
    if not units:
        return False
    return bool(_match_response_unit(clause, units))


def fill_technical_responses(state: Any, workflow: dict, *, model: Any = None, search: Callable[[str], list[dict]] | None = None) -> None:
    """抽出条款后用知识库检索填写响应。没有命中就留空，不写成无偏离。"""
    rows = [row for row in workflow.get("requirements", {}).values() if not row.get("merged_into")]
    if not rows:
        workflow["technical_retrieval"] = "done"
        return
    del state
    search = _search_fn or search
    workflow["technical_retrieval"] = "running"
    try:
        for group in _task_groups(workflow, rows):
            pending: list[tuple[dict, str, list[dict], dict | None]] = []
            for row in group:
                if row.get("response_type"):
                    continue
                if _excluded_from_deviation(row):
                    # 非技术/残句条款不检索、不判偏离，绝不可写成负偏离（ISSUE-060 假负偏离加固）。
                    continue
                clause = row.get("text") or ""
                try:
                    hits = list(search(clause) if search else [])
                except Exception:
                    _fail(row, "retrieval_failed")
                    continue
                pending.append((row, clause, _material_sources(hits), _best_history_hit(hits)))
            picked = _best_task_quote(pending)
            judgment = None
            judge_failed = False
            filename, quote = "", ""
            if picked is not None:
                filename, quote, source_clause = picked
                try:
                    judgment = judge_deviation(source_clause, quote, model)
                except Exception:
                    judge_failed = True
            for row, clause, materials, _hit in pending:
                # ISSUE-069 T04（裁决A）：矩阵停自动填充——历史标书命中只沉淀 material_sources
                # 候选与相关性下限校验结果，response/response_type 留空标 awaiting_generation，
                # 待本标正文生成后经 technical_deviation_llm 单向提炼偏离表，根除「历史做法中
                # …正/负偏离」的编造对比（AGENTS.md 红线：严禁跨标串味与编造依据）。
                if str(row.get("response") or "").strip() or row.get("response_type"):
                    if materials and not row.get("material_sources"):
                        row["material_sources"] = materials
                    continue
                if materials:
                    row["material_sources"] = materials
                # Devin Review 修复1：awaiting_generation 仅限 technical_clause 行——只有它们有
                # 技术正文 SSOT 提炼路径；双分册普通/资格行（无 technical_clause）若同置空 awaiting
                # 将无处可去（编辑接口拒手写响应、合规仍拦截），形成死锁。非技术行走人工选择
                # 响应方式 + 系统中性生成（patch_requirement），不编造历史做法。
                if row.get("technical_clause") and (
                    not str(row.get("response_origin") or "").strip() or row.get("response_origin") == "history"
                ):
                    row["response_origin"] = "awaiting_generation"
    finally:
        workflow["technical_retrieval"] = "done"


def guard_technical_confirm(workflow: dict, row: dict, *, batch: bool) -> None:
    """可选「标为已确认」时的校验。生成正文与导出不再依赖矩阵确认闸门。"""
    if not row.get("technical_clause"):
        return
    if workflow.get("technical_retrieval") == "running":
        raise DomainError(409, "REQUIREMENT_NOT_READY", "历史标书还在检索，稍后再标确认。")
    origin = row.get("response_origin") or ""
    if origin in ("retrieval_failed", "draft_failed", "no_evidence"):
        raise DomainError(409, "REQUIREMENT_NOT_READY", "没有检索依据、检索失败或拟写失败的条款不能标为已确认。",
                          {"requirement_ids": [row["id"]]})
    # ISSUE-069 T04 契约演进：awaiting_generation 行的响应本来就该在正文生成后单向提炼回填，
    # 「标为已确认」确认的是条款分流归属而非响应内容，不再被空响应拦截；
    # 人工清空已有响应（非 awaiting 态）仍按原门禁拦截。
    if not str(row.get("response") or "").strip() and origin != "awaiting_generation":
        raise DomainError(409, "REQUIREMENT_NOT_READY", "清空的响应不能标为已确认。", {"requirement_ids": [row["id"]]})
    from icg.domain.matrix import response_type
    if batch and (origin not in ("history", "generation_distilled", "awaiting_generation") or response_type(row) not in ("comply", "")):
        raise DomainError(409, "REQUIREMENT_NOT_READY", "没有历史做法的条款，以及正偏离、偏离，须逐条核对后再标确认。",
                          {"requirement_ids": [row["id"]]})

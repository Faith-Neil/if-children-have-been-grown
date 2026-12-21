# 为什么有这个文件：在技术方案单节检索前执行「检索意图拆解与多路 Query 生成」（TV-M0-T25）。
# 它解决什么问题：直接拿干巴巴的章节标题同时去搜历史标书和资料库，既搜不出产品特定型号的原生能力，也捞不到故障报错案例；
# 这里基于「章节面包屑 + 挂载评分点 + 全局目标产品型号」生成面向历史库（搜写法）与资料三子库（搜产品参数/运维SOP/故障预案）
# 的差异化 Query 及 RAGFlow metadata_condition 过滤条件；真实本地模型可用时支持结构化拆解，超时或离线毫秒级回落确定性规则。

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any

from icg.domain.text_normalization import collapse_cjk_spaces

SECTION_TYPE_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("架构", "总体", "设计"), "technical_architecture"),
    (("安全", "保密", "加密", "等保"), "data_security"),
    (("网络", "防火墙", "链路"), "network_security"),
    (("部署", "安装", "上线", "割切", "迁移"), "deployment"),
    (("实施", "进度", "计划", "交付"), "implementation"),
    (("培训", "移交", "知识转移"), "training"),
    (("应急", "故障", "抢修", "宕机", "恢复", "切换", "演练"), "emergency_plan"),
    (("质量", "验收", "考核"), "quality_assurance"),
    (("团队", "人员", "驻场", "组织"), "project_team"),
    (("巡检", "运维", "维保", "监控", "值守", "备份", "补丁", "优化", "SLA", "服务"), "operation_maintenance"),
)

QUERY_PLAN_SYSTEM = (
    "你是招投标知识库检索规划器。根据待写章节路径、挂载评分要点和目标产品型号，输出严格 JSON（不要思考过程和解释）："
    '{"section_type":"operation_maintenance","tender_query":"…","history_queries":["…"],'
    '"product_queries":["…"],"manual_queries":["…"],"fault_case_queries":["…"]}。'
    "规则：1. 严禁把招标原文整句照抄进 query，每条 query 用 3～6 个高区分度专业词（不超过 50 字），且必须保留目标型号与核心业务/技术锚点词（如 Oracle、数据库维保），严禁泛化成「高可用架构设计」这类无锚点抽象词；"
    "2. history_queries 偏宏观方案架构与服务话术；"
    "3. product_queries 聚焦目标型号的原生功能、冗余架构与技术指标；"
    "4. manual_queries 聚焦标准操作 SOP、巡检周期与升级回滚步骤；"
    "5. fault_case_queries 聚焦典型故障场景、根因定位与应急处置闭环。"
)


@dataclass
class SectionQueryPlan:
    section_type: str
    tender_query: str
    history_queries: list[str] = field(default_factory=list)
    product_queries: list[str] = field(default_factory=list)
    manual_queries: list[str] = field(default_factory=list)
    fault_case_queries: list[str] = field(default_factory=list)
    history_metadata_condition: dict[str, Any] | None = None
    product_metadata_condition: dict[str, Any] | None = None
    manual_metadata_condition: dict[str, Any] | None = None
    fault_metadata_condition: dict[str, Any] | None = None
    source: str = "rule"
    # 检索审计用调试信息：被净化丢弃的条款词等，不落正文不落库。
    debug: dict[str, Any] = field(default_factory=dict)


# 通用运维/工程动作锚点词表已数据化到 taxonomy/tech_vocab.json（ISSUE-083 S7：消除品牌/领域硬编码）。
def _scan_domain_anchors(*texts: str) -> list[str]:
    from icg.domain.taxonomy_data import tech_vocab_anchors
    blob = " ".join(str(t or "") for t in texts)
    return [w for w in tech_vocab_anchors() if w in blob][:3]


# 小节标题带明确故障/应急意图时优先归 emergency_plan，不被「安全/网络」等泛关键词截胡
#（如「网络故障应急预案」）。要点文本不参与：故障案例路由严禁被要点内容改写节类型。
_EMERGENCY_TITLE_RE = re.compile(r"应急|故障|抢修|宕机|演练|容灾|灾难|救援|RTO|RPO")
# 蓝图 owned_themes 主题键 → 参与节类型判定的文本（incident 主题即故障应急意图）。
_THEME_TYPE_WORDS = {"incident": "故障 应急"}


def _type_hints(blob: str) -> str:
    for keywords, sec_type in SECTION_TYPE_HINTS:
        if any(kw in blob for kw in keywords):
            return sec_type
    return "operation_maintenance"


def section_type_for(title: str, *, owned_themes: list[str] | None = None) -> str:
    """故障案例路由与蓝图案例配额共用的节类型判定：
    仅依据当前小节标题与蓝图 owned_themes，要点文本与祖先章标题一律不参与。"""
    title = collapse_cjk_spaces(title)
    if _EMERGENCY_TITLE_RE.search(title):
        return "emergency_plan"
    theme_words = " ".join(_THEME_TYPE_WORDS.get(str(t), str(t)) for t in (owned_themes or []))
    return _type_hints(f"{title or ''} {theme_words}")


def infer_section_type(title: str, points: list[str] | None = None) -> str:
    title = collapse_cjk_spaces(title)
    points = [collapse_cjk_spaces(point) for point in (points or [])]
    blob = f"{title or ''} {' '.join(points or [])}"
    return _type_hints(blob)


_SCORE_VALUE_RE = re.compile(r"\d+(?:\.\d+)?\s*分")
_SCORE_HEADER_RE = re.compile(r"评分|评审|得分|分值|满分|评标|打分")


def is_scoring_point_text(text: str) -> bool:
    """要点文本是否像评分表行（分值 + 评分语境），与技术 digest.is_score_table_row 互补。"""
    blob = str(text or "")
    return bool(_SCORE_VALUE_RE.search(blob) and _SCORE_HEADER_RE.search(blob))


def scoring_item_name(text: str) -> str:
    """评分行只保留评分项名称：剥离分值与评审说明（§3.4 评分行剥离）。"""
    raw = str(text or "").strip()
    # 管道表形态「序号 | 评分项 | 说明 | 分值」：逐段剥离编号/分值/评审说明，取评分项段。
    if "|" in raw or "｜" in raw:
        parts = [p.strip() for p in re.split(r"[|｜⎮]", raw) if p.strip()]
        if parts and re.fullmatch(r"\d+", parts[0]):
            parts = parts[1:]
        kept = [p for p in parts if not _SCORE_VALUE_RE.search(p) and not _SCORE_HEADER_RE.search(p)]
        if kept:
            return kept[0][:60]
        return ""
    blob = re.sub(r"[\s|｜⎮]+", " ", raw)
    blob = _SCORE_VALUE_RE.sub(" ", blob)
    # 评分说明词（评分标准/评审细则等）起即截断，只留评分项名称。
    head_hit = _SCORE_HEADER_RE.search(blob)
    if head_hit:
        blob = blob[: head_hit.start()]
    for sep in ("，", ",", "；", ";", "：", ":", "。"):
        head, _, _rest = blob.partition(sep)
        if head.strip():
            blob = head.strip()
            break
    return re.sub(r"\s+", " ", blob).strip(" ，,；;：:。")


def clean_retrieval_points(points: list[str] | None) -> tuple[list[str], list[dict[str, str]]]:
    """§3.4 query 净化：丢弃资格审查/商务/格式条款要点；评分表行剥离分值细则只留评分项名称。

    返回 (保留要点, dropped_terms 审计)。保留通用技术动作词，不过滤含独立技术义务的混合句
    （non_tech_category 自身的豁免规则不变）。
    """
    from icg.domain.technical_clause_cleaning import non_tech_category
    kept: list[str] = []
    dropped: list[dict[str, str]] = []
    for raw in points or []:
        text = str(raw or "").strip()
        if not text:
            continue
        category = non_tech_category(text)
        if category:
            dropped.append({"term": text[:80], "reason": category})
            continue
        if is_scoring_point_text(text):
            name = scoring_item_name(text)
            dropped.append({"term": text[:80], "reason": "scoring_row"})
            if name and not is_scoring_point_text(name):
                kept.append(name)
            continue
        kept.append(text)
    return kept, dropped


def _pin_anchor_terms(queries: list[str], anchors: list[str]) -> list[str]:
    """模型/规则拆解的 query 若丢失核心业务/技术锚点词（型号、行业词），确定性补齐。
    真机实证：30B 模型把 history query 泛化成"高可用架构设计"导致可复用文档分数跌破阈值。"""
    pinned: list[str] = []
    for q in queries or []:
        text = str(q or "").strip()
        missing = [a for a in anchors if a and a not in text]
        if missing and text:
            text = f"{' '.join(missing[:2])} {text}".strip()
        pinned.append(text[:80])
    return pinned


def _anchor_terms(target_models: list[str] | None, workflow_project_words: list[str] | None = None) -> list[str]:
    """核心锚点词：目标型号 token + 项目业务词（数据库/维保/一体机/DBA/运维等行业词）。"""
    anchors: list[str] = []
    for m in (target_models or [])[:2]:
        token = str(m).strip()
        if token:
            anchors.append(token)
    for w in (workflow_project_words or [])[:3]:
        if w and w not in anchors:
            anchors.append(w)
    return anchors[:4]


def _clean_phrase(text: str, limit: int = 24) -> str:
    cleaned = collapse_cjk_spaces(str(text or "").strip())
    cleaned = re.sub(r"^[★\d.\s、．（）()]+", "", cleaned)
    cleaned = re.sub(r"[，,。；;：:！!？?|｜]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()[:limit]


def _build_metadata_conditions(
    section_type: str, target_models: list[str],
) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    # 历史标书的排他（not_reusable / buyer_requirement）由检索回收后应用侧确定性执行
    # （technical_rag._filter_history_hits）：真机实测 RAGFlow 1.0 负向算子 not is 行为不可靠
    # （缺字段文档被误排、命中不一致），安全底线类过滤不得依赖检索端。此处不再下发负向条件。
    history_cond: dict[str, Any] = {"logic": "and", "conditions": []}

    clean_models = [str(m).strip() for m in target_models if str(m).strip()]
    if not clean_models:
        return history_cond, None, None, None

    if len(clean_models) == 1:
        m = clean_models[0]
        prod_cond: dict[str, Any] | None = {
            "logic": "and",
            "conditions": [{"name": "model", "comparison_operator": "is", "value": m}],
        }
        fault_cond: dict[str, Any] | None = {
            "logic": "and",
            "conditions": [{"name": "product_model", "comparison_operator": "is", "value": m}],
        }
    else:
        prod_cond = {
            "logic": "or",
            "conditions": [{"name": "model", "comparison_operator": "is", "value": m} for m in clean_models[:5]],
        }
        fault_cond = {
            "logic": "or",
            "conditions": [{"name": "product_model", "comparison_operator": "is", "value": m} for m in clean_models[:5]],
        }
    return history_cond, prod_cond, None, fault_cond


def _rule_plan(
    title: str,
    *,
    breadcrumb: str = "",
    points: list[str] | None = None,
    target_models: list[str] | None = None,
    tech_stack: list[str] | None = None,
    themes: list[str] | None = None,
) -> SectionQueryPlan:
    from icg.domain.technical_rag import extract_search_keywords, section_query

    kept_points, dropped_terms = clean_retrieval_points(points)
    pts = [str(p).strip() for p in kept_points][:3]
    models = [str(m).strip() for m in (target_models or []) if str(m).strip()][:3]
    sec_type = infer_section_type(f"{breadcrumb} {title}", pts)
    base_q = section_query(title, points=pts[:2])
    model_prefix = " ".join(models[:2])
    keywords = extract_search_keywords("\n".join([title or "", *pts]), max_terms=8)
    core = " ".join(keywords)[:60].strip() or base_q

    def prefixed(query: str) -> str:
        return " ".join(part for part in [model_prefix, query] if part).strip()[:80]

    theme_prefix = " ".join(str(x) for x in (themes or [])[:2] if str(x).strip())
    title_keywords = extract_search_keywords(str(title or ""), max_terms=6)
    title_core = " ".join(title_keywords)[:60].strip() or str(title or "").strip() or base_q
    history_q = " ".join(part for part in [theme_prefix, title_core] if part).strip()[:80]
    stack_prefix = " ".join(str(x) for x in (tech_stack or [])[:2] if str(x).strip()) or model_prefix
    theme_core = " ".join(part for part in [theme_prefix, core] if part).strip()[:60] or core
    product_q = " ".join(part for part in [stack_prefix, theme_core] if part).strip()[:80]
    manual_q = " ".join(part for part in [stack_prefix, theme_core] if part).strip()[:80] or prefixed(core)
    fault_terms = extract_search_keywords("\n".join([title or "", pts[0] if pts else "", "故障 案例 处置"]), max_terms=6)
    fault_q = prefixed(" ".join(fault_terms)[:60].strip() or core)
    tender_q = base_q

    h_cond, p_cond, m_cond, f_cond = _build_metadata_conditions(sec_type, models)
    return SectionQueryPlan(
        section_type=sec_type,
        tender_query=tender_q or base_q,
        history_queries=list(dict.fromkeys(q for q in [history_q, base_q] if q))[:2],
        product_queries=[product_q or base_q],
        manual_queries=[manual_q or base_q],
        fault_case_queries=[fault_q or base_q],
        history_metadata_condition=h_cond,
        product_metadata_condition=p_cond,
        manual_metadata_condition=m_cond,
        fault_metadata_condition=f_cond,
        source="rule",
        debug={"dropped_terms": dropped_terms},
    )


def _parse_json_obj(raw: str) -> dict[str, Any]:
    text = str(raw or "").strip()
    if "```" in text:
        parts = text.split("```")
        if len(parts) >= 2:
            fenced = parts[1]
            text = fenced[4:] if fenced.startswith("json") else fenced
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        obj = json.loads(text[start:end + 1])
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        return {}


def _list_of_queries(raw: Any, fallback: list[str]) -> list[str]:
    if isinstance(raw, str) and raw.strip():
        return [raw.strip()[:80]]
    if isinstance(raw, list):
        kept = [str(item).strip()[:80] for item in raw if str(item or "").strip()]
        if kept:
            return kept[:2]
    return fallback


def plan_section_queries(
    title: str,
    *,
    breadcrumb: str = "",
    points: list[str] | None = None,
    target_models: list[str] | None = None,
    tech_stack: list[str] | None = None,
    themes: list[str] | None = None,
    model: Any = None,
    use_llm: bool | None = None,
) -> SectionQueryPlan:
    """拆解单节多库检索计划。默认对真实 OpenAICompatibleModelProvider 启用轻量模型拆解，替身/单测自动走规则拆解。"""
    fallback = _rule_plan(title, breadcrumb=breadcrumb, points=points, target_models=target_models, tech_stack=tech_stack, themes=themes)
    if use_llm is None:
        from icg.infra.openai_model import OpenAICompatibleModelProvider
        use_llm = isinstance(model, OpenAICompatibleModelProvider)
    if not use_llm or model is None or not callable(getattr(model, "suggest", None)):
        return fallback

    from icg.infra.openai_model import EXTRACT_CALL, call_with_profile

    clean_points, _ = clean_retrieval_points(points)
    pts = [_clean_phrase(p, 30) for p in clean_points if _clean_phrase(p, 30)][:4]
    models = [str(m).strip() for m in (target_models or []) if str(m).strip()][:5]
    user_prompt = "\n".join([
        f"章节路径：{breadcrumb or title}",
        f"当前小节：{title}",
        "挂载要点：" + ("；".join(pts) if pts else "（无）"),
        "目标产品型号：" + ("、".join(models) if models else "（未指定）"),
    ])
    try:
        raw = call_with_profile(model.suggest, QUERY_PLAN_SYSTEM, user_prompt, profile=EXTRACT_CALL)
        parsed = _parse_json_obj(str(raw or ""))
    except Exception:
        return fallback
    if not parsed:
        return fallback

    sec_type = str(parsed.get("section_type") or fallback.section_type).strip() or fallback.section_type
    h_cond, p_cond, m_cond, f_cond = _build_metadata_conditions(sec_type, models)
    # 锚点固定：型号 token + 语境领域词，缺失即补齐（真机实证模型会把 query 泛化成无锚点抽象词）
    anchors = _anchor_terms(models) + _scan_domain_anchors(breadcrumb, title, " ".join(points or []))
    return SectionQueryPlan(
        section_type=sec_type,
        tender_query=str(parsed.get("tender_query") or fallback.tender_query).strip()[:80] or fallback.tender_query,
        history_queries=_pin_anchor_terms(_list_of_queries(parsed.get("history_queries"), fallback.history_queries), anchors),
        product_queries=_list_of_queries(parsed.get("product_queries"), fallback.product_queries),
        manual_queries=_list_of_queries(parsed.get("manual_queries"), fallback.manual_queries),
        fault_case_queries=_list_of_queries(parsed.get("fault_case_queries"), fallback.fault_case_queries),
        history_metadata_condition=h_cond,
        product_metadata_condition=p_cond,
        manual_metadata_condition=m_cond,
        fault_metadata_condition=f_cond,
        source="model",
        debug={"dropped_terms": list((fallback.debug or {}).get("dropped_terms") or [])},
    )

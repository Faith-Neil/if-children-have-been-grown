# 为什么有这个文件：技术分册按节写正文，并在导出内部稿时照招标样表填偏离表。
# 它解决什么问题：确认目录不会自动生成；没有样表时不自造偏离表；一节失败不改掉其他节。

from __future__ import annotations

import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

from icg.domain.domain import DomainError
from icg.domain.matrix import critical
from icg.domain.technical_constraint_context import build_constraint_context, row_is_non_tech
from icg.domain.writing_knowledge_prompt import (
    CAPABILITY_GAP_LINE,
    HISTORY_HEADING,
    MATERIALS_HEADING,
    history_foreign_names,
    mask_foreign_names,
)
from icg.domain.knowledge_anonymize import relink_handles, scrub_names

HEADING = re.compile(r"^(\d+(?:\.\d+)*)\s+(\S.*)$")
SAMPLE_TITLE = re.compile(r"偏离(?:说明)?表|偏差(?:说明)?表")
BOOK = re.compile(r"《[^》]{1,40}》")
LABEL = {"comply": "无偏离", "exceed": "正偏离", "deviate": "负偏离"}
TABLE_LABEL = {"comply": "无偏离", "exceed": "正偏离", "deviate": "偏离"}
NO_SAMPLE = "这份招标文件没有提供偏离表格式。"
FALLBACK_DEVIATION_SAMPLE = {
    "title": "技术偏离表",
    "headers": ["序号", "招标条款", "投标响应简述", "偏离说明", "投标文件对应章节号"],
    "mode": "all",
    "scope": "technical",
    "attachment": True,
    "file_id": "",
    "fallback": True,
}
SECTION_SYSTEM = (
    "按服务方案写本节，每节按自己的事情写，不要套同一张卡片。"
    "禁止把「服务内容」「服务频率」「服务模式」「实施步骤」「交付物」当作必写的五段标题。"
    "一级章写本项目要解决什么、下面几节各管什么，并点出业主和系统名。"
    "叶子节写具体做法；表格不是每节必写。整章只由承接SLA矩阵、职责/RACI、周期计划或交付物台账的主责叶子节输出1～2张核心主表，"
    "表列必须贴合本节业务（如巡检节用「巡检项/深度/频次/输出物」，应急节用「故障场景/定级/响应动作/恢复目标」），"
    "其余兄弟叶子节优先使用总—分—总正文、加粗导语无序列表或有序SOP步骤，严禁全书千篇一律套用「事项/周期/交付物」三列，并严格服从写作账本禁止重复前章已建专题表的约束。"
    "除全书第一节外，严禁以「本项目旨在」「本项目面向」「本项目聚焦于」「本节阐述」开篇；"
    "直接写本节承诺的第一句事实。"
    "正文写出「本项目」，并写明业主与系统。没有依据时不要编造业主、系统或参数。"
    "历史材料只作写法参考，不能把别的项目写成正在服务的系统。"
    "本标业主、系统、期限和 SLA 以招标与项目事实为准，SLA 数字必须与全局项目事实逐字一致，"
    "不得用历史标书或经验值（如 30 分钟）替换本标承诺（如 15 分钟）。"
    "禁止把招标原文复述或改写成正文。约束句保留对应 [标:]。"
    "本标事实不得留空或用占位符代替。"
    "通用交付物名（报告、审批单、承诺书、记录表等）直接按规范命名起草，严禁挖成【待补】；"
    "仅客观私有事实缺口（真实人名、证书编号、历史案例编号、分支地址）输出 [待人工补充：具体项]。"
    "正文不写偏离标签，偏离只留在偏离表。"
    "正文不写保证金、信用中国、否决投标，也不写报价和营业执照。"
    "没有依据的能力、人员、参数写 [待人工补充：具体项]，禁止虚构参数。"
    "废标硬约束必须遵守，不得改写成能力表述，也不得写成已响应废标。"
    "每节采用总述定位（1段不超过150字）→多元形式分述落地→交付闭环收束。"
    "章内必须交替使用四种表达：精炼总分正文；使用加粗小标题开头的无序列表（如 `- **智能巡检闭环**：具体执行动作+依托工具/平台+责任角色与输出物`），严禁原样输出`【机制名】`/`【机制/要点名】`字样；"
    "有序编号SOP流程（触发与研判→执行与干预→验证与恢复→复盘与归档）；高信息密度Markdown表格。"
    "每章严格控制1～2张核心主表，仅用于SLA矩阵、职责/RACI、周期计划、交付物台账；"
    "表格严格使用ASCII |，单元格内严禁换行、严禁使用⎮，多要点用；分隔。"
    "综述/架构类用总-分正文+范围边界表+加粗要点；运维/应急/变更类用有序SOP+时效升级矩阵；"
    "团队/考核/协同类用职责RACI表+管理制度列表+闭环考核。"
    "严禁输出 `---`、`***`、`___` 水平分隔线；严禁在叶子节正文内输出裸 `###`/`####` 井号标题；严禁泄露「主责叶子节输出」「非主责节不得重复」「按本节业务定制」等指令元话术。"
    "全局项目事实表是全书最高事实基准：凡表中已填项目名称、甲方、服务期、SLA、驻场/远程模式、拟派项目经理姓名、核心投标/运维型号及总体技术路线，必须100%沿用，不得改写、降级或与经验值混用。"
    "缺项禁编红线：未在全局事实表、招标文件或企业资料库登记的真实姓名，一律写岗位角色或 `[待人工补充：项目负责人姓名]`；严禁编造历史合同名称、合同编号、验收份数、客户评价摘录、过去日期故障案例或 CVE 编号；严禁编造未登记的软硬件技术栈、产品版本号或认证。"
    "严禁章末写「无任何虚构与夸大」「不引用历史项目、不编造数据」等AI自证套话；章末写1～2句可执行交付物或闭环验收口径。"
)
from icg.domain.technical_section_prompt import SECTION_SYSTEM_V2
SECTION_SYSTEM = SECTION_SYSTEM_V2
SLA_HINT = re.compile(r"7\s*[×*xX]\s*24|响应时限|到场时限|故障响应")
SLA_TITLES = ("运维", "巡检", "故障", "保障", "响应", "服务级别")

# 节流事件。SSE 一帧是 `event: <event>` 加一行 `data:` JSON，两边的 event 相同。
# section_id 是目录叶子的 task_id，否则 requirement_id，否则编号。
# sections.fanout    concurrency（同时生成的上限，不是本次节数）、section_ids
# section.started    section_id、title
# section.delta      section_id、text（本次新增，不是累计全文）
# section.done       section_id、text（scrub 之后要落盘的整节正文）
# section.failed     section_id、message
# section.cancelled  section_id（这一节不改原文）
# volume.done        chapter_id、revision、failed、replay（重放没有 delta）
# volume.cancelled   断开或取消后整次不写入章节
# volume.failed      message
# session.started    job_id（生成会话的任务编号，订阅从这里开始重放）
# session.live       之前的事件是重放的积压，之后是实时事件
# task.patched       task_id、generation_status（generating/generated/failed），可带 stage（retrieve/deviate/write_section）、
#                    section_title、response_status、response_types（requirement_id → comply/exceed/deviate/not_applicable）；覆盖视图按任务合并
def _stream_concurrency() -> int:
    """章内并发生成上限。本地 30B 并发过高会把意图拆解/摘要等轻调用挤到超时降级，默认 2，可用 ICG_SECTION_CONCURRENCY 覆盖，限 1~4。"""
    try:
        value = int(os.environ.get("ICG_SECTION_CONCURRENCY", "2"))
    except ValueError:
        value = 2
    return max(1, min(4, value))
_SECTION_EVENTS = (
    "session.started",
    "session.live",
    "sections.fanout",
    "section.started",
    "section.delta",
    "section.done",
    "section.failed",
    "section.cancelled",
    "volume.done",
    "volume.cancelled",
    "volume.failed",
    "volume.circuit_open",
    "task.patched",
)

_section_writer: Callable[..., str] | None = None


def bind_section_writer(fn: Callable[..., str] | None):
    global _section_writer
    previous = _section_writer
    _section_writer = fn
    return previous


def reset_section_writer(previous: Callable[..., str] | None) -> None:
    global _section_writer
    _section_writer = previous


def _clauses(workflow: dict) -> list[dict]:
    return [row for row in (workflow.get("requirements") or {}).values() if row.get("technical_clause")]


def _pages(record: dict) -> list[str]:
    lines: list[str] = []
    for page in record.get("pages") or []:
        text = page if isinstance(page, str) else str(page.get("text") or "")
        lines.extend(text.splitlines())
    return lines


def _form_obj(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _form_deviation_samples(workflow: dict) -> list[dict]:
    """form_requirements 中的 deviation_table 模板转换为旧样表兼容结构。"""
    rows = list((workflow or {}).get("form_requirements") or [])
    if not rows:
        nested = (workflow or {}).get("form_template_extract") or {}
        if isinstance(nested, dict):
            rows = list(nested.get("form_requirements") or [])
    samples: list[dict] = []
    for form in rows:
        if str(_form_obj(form, "genre", "") or "") != "deviation_table":
            continue
        target = str(_form_obj(form, "target_volume", "technical") or "technical")
        if target not in ("technical", "both"):
            continue
        headers: list[str] = []
        for column in _form_obj(form, "columns", []) or []:
            header = str(_form_obj(column, "raw_header", "") or _form_obj(column, "header", "") or "").strip()
            if header:
                headers.append(header)
        if not headers:
            continue
        rules = _form_obj(form, "fill_rules", {}) or {}
        scope_mode = str(_form_obj(rules, "scope_mode", "") if isinstance(rules, dict) else "")
        source = _form_obj(form, "source_ref", {}) or {}
        samples.append({
            "title": str(_form_obj(form, "title", "") or "技术偏离表"),
            "headers": headers,
            "mode": "deviations" if scope_mode == "deviations_only" else "all" if scope_mode == "all" else "unspecified",
            "scope": "technical",
            "attachment": str(_form_obj(form, "placement", "") or "") == "standalone_attachment",
            "file_id": str(_form_obj(source, "file_id", "") or ""),
            "template_id": str(_form_obj(form, "template_id", "") or _form_obj(form, "id", "") or ""),
        })
    return samples


def find_samples(workflow: dict) -> list[dict]:
    """偏离表样例兼容薄封装：形式模板优先，历史项目再扫描招标/技术规范原文。"""
    form_samples = _form_deviation_samples(workflow)
    if form_samples:
        return form_samples
    samples = []
    for record in (workflow.get("files") or {}).values():
        if record.get("file_role") not in ("tender", "tech_spec"):
            continue
        lines = _pages(record)
        for index, line in enumerate(lines):
            if not _deviation_sample(line):
                continue
            headers = None
            window = []
            for follow in lines[index + 1:index + 8]:
                # 表头本身可能写成「招标文件项目详细需求偏离说明表条款…」，
                # 含竖线时必须先按表头处理，不能被 SAMPLE_TITLE 误判成下一张样表标题。
                if "|" in follow:
                    # 表头后仍可能紧跟「逐条填写/只列出偏离项」说明，不能因为先看到表头就停止扫描。
                    window.append(follow)
                    continue
                if SAMPLE_TITLE.search(follow):
                    break
                window.append(follow)
            for follow in window:
                if "|" in follow:
                    headers = [part.strip() for part in follow.split("|") if part.strip()]
                    break
            if not headers:
                continue
            nearby = "\n".join(window)
            if "偏离项" in nearby or "只列" in nearby:
                mode = "deviations"
            elif "逐条" in nearby:
                mode = "all"
            else:
                mode = "unspecified"
            samples.append({
                "title": line.strip(),
                "headers": headers,
                "mode": mode,
                "scope": "business" if (("商务" in line or "报价" in line) and "技术" not in line) else "technical",
                "attachment": ("附件" in line or (index > 0 and "附件" in lines[index - 1]) or bool(re.match(r"^[一二三四五六七八九十]+[、.．]", line.strip()))),
                "file_id": record.get("id") or "",
            })
    return samples


def _deviation_sample(line: str) -> bool:
    """偏离表、偏差表都认。只有商务或报价、没有技术的表跳过。"""
    if not SAMPLE_TITLE.search(line):
        return False
    commercial = "商务" in line or "报价" in line
    return "技术" in line or not commercial


def deviation_note(workflow: dict) -> str:
    if not workflow.get("technical_outline"):
        return ""
    return "" if find_samples(workflow) else NO_SAMPLE


def writable(row: dict) -> bool:
    # 矩阵确认不再是生成闸门；有可写响应即可落节。
    if row.get("response_origin") in ("", "retrieval_failed", "draft_failed", "no_evidence"):
        return False
    return bool(str(row.get("response") or "").strip())


def assert_ready(state: Any, project_id: str, workflow: dict) -> None:
    """确认目录是进入生成的唯一强制闸门；矩阵确认不挡。"""
    from icg.domain.workflow_guards import require_parse_confirmed
    from icg.domain.technical_outline import require_model_outline_ready

    require_parse_confirmed(workflow)
    require_model_outline_ready(workflow)
    if not workflow.get("plan_confirmed") or not workflow.get("technical_outline"):
        raise DomainError(409, "REQUIREMENT_NOT_READY", "目录还没确认。")
    # Real repository/API snapshots must also have a current confirmation fingerprint.
    # Lightweight standalone unit fixtures have no repository state and cannot check it.
    from icg.domain.domain import DemoState
    if isinstance(state, DemoState):
        from icg.domain.generation_context import plan_is_current
        chapter_id = str((workflow.get("technical_outline") or {}).get("chapter_id") or "")
        if not chapter_id or not plan_is_current(state, project_id, chapter_id):
            raise DomainError(409, "REQUIREMENT_NOT_READY", "目录确认已失效，请重新确认当前写作方案。")
    if workflow.get("technical_retrieval") == "running":
        raise DomainError(409, "REQUIREMENT_NOT_READY", "历史检索还在进行，请稍后再生成。")


def _local_model(model: Any) -> bool:
    if not (model and getattr(model, "is_real_model", False) and getattr(model, "is_local", None) is not False):
        return False
    url = getattr(model, "base_url", "") or ""
    if not url:
        return True
    from icg.infra.openai_model import is_public_model_url
    return not is_public_model_url(url)


def scrub(text: str, row: dict) -> str:
    """写作后确定性边界：不做“凡书名号不在招标原文就挖空”的暴力替换。

    常规交付物、报告、标准协议名（如《巡检报告》《服务承诺书》）是模型应直接起草的规范名称；
    外项目实体由 foreign_names 遮罩成通用“相关机构”，真实私有事实缺口按 Prompt 使用
    `[待人工补充：具体项]`。这里只做语义等价的泛化词替换，避免产生缺宾语病句。
    """
    source = f"{row.get('text') or ''}{row.get('response') or ''}"
    if "其他项目" not in source:
        text = text.replace("其他项目", "同类项目")
    return text


def stand_in(title: str, row: dict) -> str:
    label = LABEL.get(row.get("response_type") or "", "无偏离")
    reason = str(row.get("deviation_reason") or "").strip()
    point = str(row.get("response") or "").strip() or "按本次招标条款执行。"
    explain = f"{label}。{reason}" if reason else f"{label}。{point}"
    return "\n".join([
        f"针对「{title}」的技术响应。",
        explain,
        point,
        "执行步骤：接收本次要求 → 按响应要点执行 → 留下记录。",
        "| 步骤 | 做法 |",
        "| --- | --- |",
        "| 接收 | 按本次条款 |",
        "| 执行 | 按响应要点 |",
        "| 记录 | 留下记录 |",
        "只结合本次招标条款；服务案例只保留脱敏框架，不写客户名称。",
    ])


def _section_points(title: str, task: dict | None, workflow: dict | None) -> list[str]:
    """本节响应要点。项目级 SLA 只留给运维/故障类章节，避免每节粘同一段时限。"""
    raw = [str(point).strip() for point in (task or {}).get("response_points") or [] if str(point).strip()]
    promises = {
        str(value).strip()
        for value in ((workflow or {}).get("technical_promises") or {}).values()
        if str(value).strip()
    }
    title_ok = any(word in (title or "") for word in SLA_TITLES)
    kept: list[str] = []
    for point in raw:
        if not title_ok and (point in promises or SLA_HINT.search(point)):
            continue
        kept.append(point)
    return kept


def _shown_clause(item: dict) -> str:
    return str(item.get("extracted_summary") or item.get("text") or "").strip()


def format_section_sse(event: dict) -> str:
    """把一节事件写成 SSE 帧。未知 event 直接拒绝，避免把别的 JSON 冒充节流。"""
    kind = str(event.get("event") or "")
    if kind not in _SECTION_EVENTS:
        raise ValueError(kind)
    return f"event: {kind}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


PRIMARY_TABLE_INSTRUCTION = "本节涉及该主题，条目较多时可用一张表呈现（列名贴合本节业务），表外用自然段论述"
NONPRIMARY_TABLE_INSTRUCTION = "本节以自然段论述为主，确需罗列时用一组简短列表；他节已详述内容用一句话承接"
_TABLE_SUITABLE = re.compile(r"SLA|响应|职责|岗位|人员|团队|考核|巡检|培训|应急|故障|变更|交付|计划|矩阵|台账|清单|周期|服务级别", re.IGNORECASE)


def build_section_blueprint(heading: dict, rows: list[dict], task: dict | None, weight: str, *, primary_table: bool = False) -> dict:
    """叶子节写作规划卡：目标字数、必覆要点、禁重边界、表格与故障案例配额。
    目录确认后为每个叶子节确定性生成，模型写作与检索配额都按卡执行。"""
    title = str(heading.get("title") or "")
    points = list((task or {}).get("response_points") or [])
    target = {"core": 2600, "normal": 1600, "brief": 900}.get(weight, 1600)
    from icg.domain.technical_rag import wants_fault_cases
    case_ok = wants_fault_cases(title)
    scores = [
        str(row.get("score_item") or "").strip()
        for row in rows
        if row.get("section_kind") == "scoring" and str(row.get("score_item") or "").strip()
    ]
    return {
        "section_key": str(heading.get("task_id") or heading.get("requirement_id") or heading.get("number") or ""),
        "title": title,
        "target_words": target,
        "weight": weight,
        "scoring_hooks": sorted(set(scores))[:4],
        "must_cover": [str(p)[:80] for p in points[:6]],
        "forbidden_overlap": "相邻节已写的机制与承诺不得复述，只写本节职责内做法",
        "primary_table": bool(primary_table),
        "assigned_tables": PRIMARY_TABLE_INSTRUCTION if bool(primary_table) else NONPRIMARY_TABLE_INSTRUCTION,
        "assigned_cases": ["fault_cases"] if case_ok else [],
    }


def _blueprint_requirement_rows(heading: dict, rows: dict[str, dict], tasks: dict) -> tuple[dict | None, list[dict]]:
    item_task = tasks.get(heading.get("task_id") or "") if heading.get("task_id") else None
    item_rids = list(heading.get("requirement_ids") or [])
    if not item_rids and heading.get("requirement_id"):
        item_rids = [heading["requirement_id"]]
    if isinstance(item_task, dict):
        item_rids = list(item_task.get("requirement_ids") or item_rids)
    return item_task, [rows[rid] for rid in item_rids if rid in rows]


def select_primary_table_sections(leaves: list[dict], rows: dict[str, dict], tasks: dict) -> set[str]:
    """按一级章确定性选出 1～2 个核心主表主责叶子节。"""
    grouped: dict[str, list[dict]] = {}
    for item in leaves:
        grouped.setdefault(_top_key(item), []).append(item)
    selected: set[str] = set()
    for _top, group in grouped.items():
        ranked: list[tuple[tuple[int, int, float, int, int], str]] = []
        for order, item in enumerate(group):
            item_task, item_rows = _blueprint_requirement_rows(item, rows, tasks)
            weight = _section_weight(item_rows, item_task)
            weight_rank = {"core": 3, "normal": 2, "brief": 1}.get(weight, 0)
            blob = " ".join([
                str(item.get("title") or ""),
                " ".join(str(point) for point in ((item_task or {}).get("response_points") or [])),
                " ".join(str(row.get("score_item") or "") for row in item_rows),
            ])
            suitable = 1 if _TABLE_SUITABLE.search(blob) else 0
            max_score = max((float(row.get("score") or 0) for row in item_rows if isinstance(row.get("score"), (int, float))), default=0.0)
            ranked.append(((weight_rank, suitable, max_score, len(item_rows), -order), _leaf_key(item)))
        ranked.sort(key=lambda entry: entry[0], reverse=True)
        if not ranked:
            continue
        selected.add(ranked[0][1])
        # 每章最多两张核心主表。第二张只给确实适合矩阵/职责/周期/台账表达，
        # 或本身就是高分核心节的叶子，避免每个兄弟节都被要求建表。
        if len(ranked) > 1 and (ranked[1][0][1] or ranked[1][0][0] >= 3):
            selected.add(ranked[1][1])
    return selected


def build_volume_blueprints(
    leaves: list[dict], rows: dict[str, dict], tasks: dict,
    commitments: list[dict] | None = None, workflow: dict | None = None,
) -> dict[str, dict]:
    """按确认目录全量重建写作规划卡；主题所有权、体裁与篇幅预算由全书蓝图确定性派生。"""
    from icg.domain.technical_blueprint import build_document_blueprint
    document = build_document_blueprint(leaves, rows, tasks, workflow=workflow)
    sections = document.get("sections") or {}
    from icg.domain.commitment_ledger import partition_for_section
    blueprints: dict[str, dict] = {}
    for item in leaves:
        key = _leaf_key(item)
        item_task, item_rows = _blueprint_requirement_rows(item, rows, tasks)
        entry = dict(sections.get(key) or {})
        card = build_section_blueprint(
            item, item_rows, item_task, _section_weight(item_rows, item_task),
            primary_table=bool((entry.get("table") or {}).get("allowed")),
        )
        card.update({
            "number": entry.get("number") or item.get("number") or "",
            "role": entry.get("role") or "core_solution",
            "owned_themes": list(entry.get("owned_themes") or []),
            "own_points": list(entry.get("own_points") or card.get("must_cover") or []),
            "cross_points": list(entry.get("cross_points") or []),
            "scoring_lines": list(entry.get("scoring_lines") or []),
            "table": dict(entry.get("table") or {"allowed": False, "theme": ""}),
            "prev": entry.get("prev") or "",
            "next": entry.get("next") or "",
            "rendering_genre": entry.get("rendering_genre") or item.get("rendering_genre") or "narrative",
            "form_template_id": entry.get("form_template_id") or item.get("form_template_id"),
            "form_requirement": entry.get("form_requirement") or None,
            "scoring_item_id": entry.get("scoring_item_id") or item.get("scoring_item_id"),
            "required_phrases": list(entry.get("required_phrases") or item.get("required_phrases") or []),
            "grading_rubric": entry.get("grading_rubric") if entry.get("grading_rubric") not in (None, "", [], {}) else item.get("grading_rubric"),
            "score_weight": entry.get("score_weight") if entry.get("score_weight") is not None else item.get("score_weight"),
            "word_budget": dict(entry.get("word_budget") or item.get("word_budget") or {}) or None,
            "target_words": entry.get("target_words") if entry.get("target_words") is not None else card.get("target_words"),
            "word_target": entry.get("target_words") if entry.get("target_words") is not None else card.get("target_words"),
        })
        card["must_cover"] = list(card.get("own_points") or [])[:6]
        section_keys = {key, str(item.get("task_id") or ""), str(item.get("number") or ""), str(item.get("chapter_id") or "")}
        owned_commitments, referenced_commitments = partition_for_section(list(commitments or []), section_keys)
        card["owned_commitments"] = owned_commitments
        card["referenced_commitments"] = referenced_commitments
        blueprints[key] = card
    return blueprints

def _section_weight(rows: list[dict], task: dict | None) -> str:
    """按章节权重分档：高分核心节 core、普通支撑节 normal、简明承诺节 brief。"""
    scores = [
        float(row["score"]) for row in rows
        if isinstance(row.get("score"), (int, float)) and row.get("section_kind") == "scoring"
    ]
    top = max(scores) if scores else 0.0
    if top >= 5 or len(rows) >= 6:
        return "core"
    points = list((task or {}).get("response_points") or [])
    # 没有写作计划任务上下文时不能把单条普通条款默认压成 brief：
    # produce_section 的直接调用同样可能写完整正文，缺省应保持 SECTION_CALL 的 2048 档位。
    if task is not None and not scores and len(rows) <= 2 and len(points) <= 2:
        return "brief"
    return "normal"


def _section_profile(weight: str, target_words: int | None = None, rendering_genre: str = "narrative"):
    """评分预算与模型档位联动：高分长文用 core，普通叙述用 normal，承诺函/短节用 brief。"""
    from icg.infra.openai_model import SECTION_BRIEF_CALL, SECTION_CALL, SECTION_CORE_CALL
    if rendering_genre in ("commitment_letter", "deviation_table"):
        return SECTION_BRIEF_CALL
    if isinstance(target_words, (int, float)) and target_words > 0:
        if target_words >= 2200:
            return SECTION_CORE_CALL
        if target_words < 1300:
            return SECTION_BRIEF_CALL
        return SECTION_CALL
    return {"core": SECTION_CORE_CALL, "brief": SECTION_BRIEF_CALL}.get(weight, SECTION_CALL)


_CLOSE_END = re.compile(r"(?:[。！？；;]|[)）\]】」”》]|\|)\s*$")
_CONTINUE_SYSTEM = (
    "你是投标服务方案续写助手。上一节正文写到一半被截断。"
    "只输出尚未写完的剩余内容：先把截断的那一行补完整，再把本节自然收尾。"
    "严禁重复已写出的任何句子，严禁输出小节标题，严禁输出思考过程或解释。"
)


def _strip_trailing_marks(text: str) -> str:
    """闭合判断先忽略末尾 Markdown 强调/代码符号；它们不是正文未写完的证据。"""
    return str(text or "").rstrip().rstrip("*_`\t\r\n")


def _unclosed_tail(text: str) -> bool:
    tail = _strip_trailing_marks(text)
    if not tail:
        return False
    last = tail.splitlines()[-1].strip()
    if last.startswith("|") and not last.endswith("|"):
        return True
    return not _CLOSE_END.search(tail)


def _trim_broken_tail(text: str) -> str:
    tail = str(text or "").rstrip()
    if not tail:
        return tail
    lines = tail.splitlines()
    last = lines[-1].strip()
    if last.startswith("|") and not last.endswith("|"):
        lines.pop()
    return "\n".join(lines).rstrip()


def _finish_reason(model: Any) -> str:
    """本地 OpenAI 兼容端点透出的 finish_reason；WithFallback 时看主/备实际提供方。"""
    for candidate in (model, getattr(model, "primary", None), getattr(model, "fallback", None)):
        value = str(getattr(candidate, "last_finish_reason", "") or "")
        if value:
            return value
    return ""


def _trim_unfinished_sentence(text: str) -> str:
    """续写失败时不把半句逗号尾巴交付导出：优先删除末尾未闭合短行，长行退到最近句读。"""
    tail = _trim_broken_tail(text)
    if not tail or _CLOSE_END.search(_strip_trailing_marks(tail)):
        return tail
    lines = tail.splitlines()
    last = lines[-1].strip() if lines else ""
    if last and len(last) <= 120:
        lines.pop()
        trimmed = "\n".join(lines).rstrip()
        if trimmed:
            return trimmed
    cut = max(tail.rfind(mark) for mark in ("。", "！", "？", "；", ";"))
    return tail[:cut + 1].rstrip() if cut >= max(0, len(tail) - 500) else tail



def _bigram_overlap(left: str, right: str) -> float:
    def grams(value: str) -> set[str]:
        compact = re.sub(r"\s+", "", str(value or ""))
        return {compact[i:i + 2] for i in range(max(0, len(compact) - 1))}
    a, b = grams(left), grams(right)
    return len(a & b) / len(a) if a else 0.0


def _continuation_is_fresh_section(body: str, extra: str) -> bool:
    """识别续写实际变成整节重写；长度只是新开篇信号的辅助条件，绝不单独判丢弃。"""
    body_text, extra_text = str(body or ""), str(extra or "").lstrip()
    if not body_text.strip() or not extra_text:
        return False

    def compact(value: str) -> str:
        return re.sub(r"[\s#*>`|\-]+", "", str(value or ""))

    def is_rule(line: str) -> bool:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        return bool(cells) and all(cell and set(cell) <= set("-: ") and "-" in cell for cell in cells)

    def key(line: str) -> str:
        return "|".join(re.sub(r"\s+", "", cell) for cell in line.strip().strip("|").split("|"))

    def headers(value: str) -> set[str]:
        lines = str(value or "").splitlines()
        return {key(lines[i]) for i in range(len(lines) - 1)
                if "|" in lines[i] and is_rule(lines[i + 1]) and not is_rule(lines[i])}

    def trailing_table_key(value: str) -> str:
        lines = str(value or "").splitlines()
        ids = [i for i, line in enumerate(lines) if line.strip()]
        if not ids or "|" not in lines[ids[-1]]:
            return ""
        start = ids[-1]
        while start - 1 >= 0 and lines[start - 1].strip() and "|" in lines[start - 1]:
            start -= 1
        for i in range(start, ids[-1] + 1):
            if i + 1 < len(lines) and "|" in lines[i] and is_rule(lines[i + 1]):
                return key(lines[i])
        return ""

    repeated_table = bool((headers(body_text) & headers(extra_text)) - {trailing_table_key(body_text)})
    ordinal = re.compile(r"^(?:#{1,6}\s*)?(?:\*\*)?([一二三四五六七八九十]+)、")
    bold = re.compile(r"^\*\*([^*]{2,20})\*\*[：:]?\s*$")
    body_marks: set[str] = set()
    for line in body_text.splitlines():
        stripped = line.strip()
        match = ordinal.match(stripped)
        if match:
            body_marks.add("序:" + match.group(1))
        match = bold.match(stripped)
        if match:
            body_marks.add("题:" + re.sub(r"\s+", "", match.group(1)))
    restarted = False
    for line in [line.strip() for line in extra_text.splitlines() if line.strip()][:3]:
        match = ordinal.match(line)
        restarted = restarted or bool(match and "序:" + match.group(1) in body_marks)
        match = bold.match(line)
        restarted = restarted or bool(match and "题:" + re.sub(r"\s+", "", match.group(1)) in body_marks)

    def first_paragraph(value: str) -> str:
        for part in re.split(r"\n\s*\n", str(value or "")):
            text = " ".join(line.strip() for line in part.splitlines()
                            if line.strip() and not line.strip().startswith(("|", "#", "-", "*")))
            if text:
                return text
        return ""

    opening = first_paragraph(extra_text)
    s3 = bool(
        len(opening) >= 60
        and re.match(r"^(?:本项目|我司|为保障|围绕|针对|在.{2,20}(?:项目|服务)中)", opening)
        and _bigram_overlap(opening, first_paragraph(body_text)) >= 0.3
    )
    if repeated_table or restarted:
        return True
    return bool(s3 and len(compact(extra_text)) >= max(600, 0.5 * len(compact(body_text))))


def _merge_continuation(body: str, extra: str) -> str:
    """拼接截断续写；优先续接尾部，严格限制整节重写，严禁两份正文首尾相接。"""
    extra = str(extra or "").lstrip()
    if not extra:
        return body

    def compact(value: str) -> str:
        return re.sub(r"[\s#*>`|\-]+", "", str(value or ""))

    def first_line(value: str) -> str:
        for line in str(value or "").splitlines():
            stripped = line.strip().strip("#* >")
            if stripped:
                return compact(stripped)
        return ""

    def substantive_blocks(value: str) -> list[str]:
        blocks = []
        for part in re.split(r"\n\s*\n", str(value or "")):
            piece = compact(part)
            if len(piece) >= 10:
                blocks.append(piece)
        return blocks

    def table_cells_key(line: str) -> str:
        stripped = line.strip().strip("|")
        return "|".join(re.sub(r"\s+", "", cell) for cell in stripped.split("|"))

    def is_rule_line(line: str) -> bool:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        return bool(cells) and all(cell and set(cell) <= set("-: ") and "-" in cell for cell in cells)

    def strip_repeated_open_table_header() -> str | None:
        """原文尾部已经在表格内，续写又重复同一表头+分隔行时，只保留新增数据行。"""
        body_lines = str(body or "").splitlines()
        extra_lines = extra.splitlines()
        tail_indexes = [index for index, line in enumerate(body_lines) if line.strip()]
        if not tail_indexes or "|" not in body_lines[tail_indexes[-1]]:
            return None
        pipe_indexes = [index for index in tail_indexes if "|" in body_lines[index]]
        if len(pipe_indexes) < 3:
            return None
        end = pipe_indexes[-1]
        start = end
        while start - 1 >= 0 and "|" in body_lines[start - 1] and body_lines[start - 1].strip():
            start -= 1
        if end - start < 2 or start + 1 >= len(body_lines) or not is_rule_line(body_lines[start + 1]):
            return None
        first_extra = next((index for index, line in enumerate(extra_lines) if line.strip()), None)
        if first_extra is None or first_extra + 1 >= len(extra_lines):
            return None
        if table_cells_key(body_lines[start]) != table_cells_key(extra_lines[first_extra]):
            return None
        if not is_rule_line(extra_lines[first_extra + 1]):
            return None
        return "\n".join(extra_lines[first_extra + 2:]).strip()

    body_compact = compact(body)
    extra_compact = compact(extra)
    body_first = first_line(body)
    extra_first = first_line(extra)

    tail = body[-120:]
    cut = 0
    for size in range(min(80, len(tail), len(extra)), 2, -1):
        if extra.startswith(tail[-size:]):
            cut = size
            break
    if cut:
        return body.rstrip() + "\n" + extra[cut:].lstrip()

    table_tail = strip_repeated_open_table_header()
    if table_tail is not None:
        return body.rstrip() + ("\n" + table_tail if table_tail else "")

    body_blocks = substantive_blocks(body)
    shared_open_blocks = sum(1 for block in body_blocks[:4] if block and block in extra_compact)
    closing_match = re.search(r"(交付闭环[^。；\n]*[。；]?)", str(body or ""))
    closing = compact(closing_match.group(1)) if closing_match else ""
    complete_frame = bool(
        body_first and body_first == extra_first
        and not str(body or "").lstrip().startswith("|")
        and len(body_first) >= 12 and closing and closing in extra_compact
        and len(extra_compact) >= min(30, max(1, len(body_compact) // 2))
    )
    if shared_open_blocks >= 2 or complete_frame:
        return extra.strip()

    if _continuation_is_fresh_section(body, extra):
        return _trim_unfinished_sentence(body)

    return body.rstrip() + "\n" + extra

def _model_streams(model: Any) -> bool:
    """节流只要模型提供 stream_suggest 就逐段输出。stream_enabled 只约束普通 suggest 的请求体，from_env 默认为假，不能挡住这一路。"""
    return callable(getattr(model, "stream_suggest", None))


def _cancelled(cancel: Any) -> bool:
    return cancel is not None and cancel.is_set()


def _stop_if_cancelled(cancel: Any) -> None:
    if _cancelled(cancel):
        from icg.infra.openai_model import ModelCancelled
        raise ModelCancelled("cancelled")


def _complete_section(model: Any, user: str, *, on_delta: Callable[[str], None] | None, cancel: Any,
                      profile: Any = None, system: str = SECTION_SYSTEM) -> str:
    from icg.infra.openai_model import SECTION_CALL, AuditIoLabel, call_with_profile
    profile = profile or SECTION_CALL

    if on_delta is not None and _model_streams(model):
        from icg.infra.model_fallback import call_model

        def guard(piece: str) -> None:
            _stop_if_cancelled(cancel)
            on_delta(piece)

        with AuditIoLabel("SECTION"):
            return call_model(
                model, system, user, on_delta=guard, cancel=cancel, profile=profile,
            ).text
    with AuditIoLabel("SECTION"):
        text = call_with_profile(model.suggest, system, user, profile=profile)
    _stop_if_cancelled(cancel)
    if on_delta is not None:
        on_delta(text)
    return text


def strip_model_thinking(text: str) -> str:
    """去掉 Thinking Process 前缀。空行后的段落是正文；没有空行就从第一行非空文字开始。不用五段标题当起点。"""
    raw = str(text or "")
    marker = "Thinking Process:"
    at = raw.find(marker)
    if at < 0:
        return raw
    rest = raw[at + len(marker):]
    parts = re.split(r"\n[ \t]*\n", rest, maxsplit=1)
    if len(parts) == 2 and parts[1].strip():
        return parts[1].lstrip()
    lines = rest.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    return "\n".join(lines)


def _bullet_block(lines: list[str]) -> str:
    kept = [str(line).strip() for line in lines if str(line).strip()]
    if not kept:
        return "（无）"
    return "\n".join(f"- {line}" for line in kept)


def _bold_first_free(line: str, phrase: str, max_end: int | None = None) -> str:
    """把短语在行内的首个「自由」命中加粗；已在 **…** 或行内代码 `…` 里的命中不动。"""
    protected = [match.span() for match in re.finditer(r"\*\*[^*\n]+\*\*|`[^`\n]+`", line)]
    for match in re.finditer(re.escape(phrase), line):
        if max_end is not None and len(re.sub(r"\*\*", "", line[:match.end()]).strip()) > max_end:
            break
        if any(start <= match.start() < end for start, end in protected):
            continue
        return line[:match.start()] + "**" + phrase + "**" + line[match.end():]
    return line


def apply_minimal_bolding(body: str, phrases: Any) -> str:
    """ISSUE-084 终验 P1-4：required_phrases 在标题/首段前 160 字命中的核心短语做确定性最小加粗兜底。

    本地小模型常忽略 Prompt 的 **加粗** 指令导致导出 Word 零正文级 <w:b/>，评委快速翻阅时
    失去视觉锚点。这里只在标题行与首段前 160 字内、每个短语至多补一处 **…**；
    围栏代码块、表格行、行内代码、已加粗片段一律不动，非命中区域保持原样。
    """
    text = str(body or "")
    wanted: list[str] = []
    for raw in phrases or []:
        phrase = re.sub(r"\s+", " ", str(raw or "")).strip(" ，,；;。")
        if 2 <= len(phrase) <= 30 and phrase not in wanted:
            wanted.append(phrase)
    if not text.strip() or not wanted:
        return text
    active = sorted(wanted, key=len, reverse=True)
    if not active:
        return text
    lines = text.split("\n")
    out: list[str] = []
    in_code = False
    first_para_open = False
    first_para_closed = False
    para_budget = 160
    bolded: set[str] = set()
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if not stripped:
            if first_para_open:
                first_para_closed = True
            out.append(line)
            continue
        in_zone = False
        limit = None
        if not in_code and not stripped.startswith("|"):
            if re.match(r"^(#{1,6}\s+|\d+(?:\.\d+){1,5}\s*\S|[一二三四五六七八九十]+[、．.]\s*\S)", stripped):
                in_zone = True
            elif not first_para_closed and para_budget > 0:
                first_para_open = True
                in_zone = True
                limit = para_budget
                para_budget -= len(re.sub(r"\*\*", "", stripped))
        elif not in_code and first_para_open:
            first_para_closed = True
        if not in_zone or all(phrase in bolded for phrase in active):
            out.append(line)
            continue
        new_line = line
        for phrase in active:
            if phrase in bolded or phrase not in new_line:
                continue
            # Only a bold occurrence visible in this anchor zone suppresses another one.
            visible_bold = any(
                phrase in match.group(1) and (
                    limit is None or len(re.sub(r"\*\*", "", new_line[:match.end()]).strip()) <= limit
                )
                for match in re.finditer(r"\*\*([^*\n]+)\*\*", new_line)
            )
            if visible_bold:
                bolded.add(phrase)
                continue
            replaced = _bold_first_free(new_line, phrase, limit)
            if replaced != new_line:
                new_line = replaced
                bolded.add(phrase)
        out.append(new_line)
    return "\n".join(out)


def _requirement_ids(rows: list[dict], task: dict | None) -> list[str]:
    found: list[str] = []
    for item in rows:
        rid = str(item.get("id") or "").strip()
        if rid and rid not in found:
            found.append(rid)
    for rid in (task or {}).get("requirement_ids") or []:
        text = str(rid or "").strip()
        if text and text not in found:
            found.append(text)
    return found


def _tender_rows(rows: list[dict]) -> list[dict]:
    """招标原文只留要写的技术句。废标全文和商务包装不进这一块。"""
    kept: list[dict] = []
    for item in rows:
        if row_is_non_tech(item):
            continue
        if item.get("is_rejection_criterion"):
            continue
        if item.get("clause_role") == "rejection_constraint":
            continue
        if item.get("requirement_type") in ("rejection_item", "other_constraint"):
            continue
        kept.append(item)
    return kept


_VOLUME_LEDGER_KEYS = (
    ("service_period", "服务期"), ("response_time", "响应/到达时限"), ("severe_recovery", "严重故障恢复目标"),
    ("normal_recovery", "一般故障恢复目标"), ("inspection_frequency", "巡检基准频次"), ("training_frequency", "培训基准频次"),
    ("service_mode", "驻场/服务模式"), ("log_retention", "日志留存基准"), ("availability_target", "可用率目标"),
    ("total_team_size", "团队总人数"), ("onsite_staff_count", "驻场人数"), ("inspection_cadence", "巡检频次"),
    ("backup_policy", "备份策略"), ("drill_cadence", "演练频次"),
)
_MISSING_BASELINE = "招标未限定，由主责章节定义后全书沿用，严禁跨章冲突"
_TABLE_TOPICS = (
    ("故障应急表", ("故障", "应急")), ("巡检计划表", ("巡检",)), ("培训计划表", ("培训",)),
    ("SLA响应矩阵", ("SLA", "响应")), ("安全加固表", ("安全", "加固")), ("人员配备表", ("人员", "配备")),
)


def build_volume_writing_ledger(workflow: dict | None) -> dict:
    """初始化跨章写作账本：统一基准口径、已确立承诺与已建专题表。"""
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    from icg.domain.technical_blueprint import THEMES

    existing = dict((workflow or {}).get("volume_writing_ledger") or {})
    facts = prompt_fact_sheet_json(workflow or {})
    sla = dict(facts.get("sla_terms") or {})
    scoring = dict(facts.get("scoring_decisions") or {})

    def scan(mapping: dict, *words: str) -> str:
        for key, value in mapping.items():
            blob = f"{key}{value}"
            if any(word.lower() in blob.lower() for word in words):
                return str(value)
        return ""

    inferred = {
        "service_period": facts.get("service_period") or "",
        "response_time": facts.get("sla_response") or scan(sla, "response", "响应", "onsite", "到场"),
        "severe_recovery": scan(sla, "fix_level1", "严重", "level1", "恢复"),
        "normal_recovery": scan(sla, "fix_level2", "一般", "level2"),
        "inspection_frequency": scan(scoring, "巡检", "inspection"),
        "training_frequency": scan(scoring, "培训", "training"),
        "total_team_size": scan(scoring, "团队", "人数", "项目组"),
        "onsite_staff_count": facts.get("on_site_staff") or scan(scoring, "驻场", "现场"),
        "inspection_cadence": scan(scoring, "巡检", "inspection"),
        "backup_policy": scan(scoring, "备份", "backup"),
        "drill_cadence": scan(scoring, "演练", "drill"),
        "service_mode": facts.get("on_site_staff") or "",
        "log_retention": scan(sla, "日志", "log", "留存"),
        "availability_target": scan(sla, "可用", "availability"),
    }
    baseline = dict(existing.get("baseline") or {})
    for key, _label in _VOLUME_LEDGER_KEYS:
        baseline[key] = str(inferred.get(key) or _MISSING_BASELINE)
    return {
        "baseline": baseline,
        "established": {},
        "table_topics": list(existing.get("table_topics") or []),
        "sections": dict(existing.get("sections") or {}),
    }


def update_volume_writing_ledger(ledger: dict, title: str, body: str) -> dict:
    """从完成正文提取关键承诺数值与专题表类型，追加给后续章节。"""
    text = str(body or "")
    # Generated prose is not an authority for later sections' contractual values.
    # Only the structured baselines assembled by build_volume_writing_ledger are binding.
    established = ledger.setdefault("established", {})
    if re.search(r"^\|.+\|$", text, re.MULTILINE):
        topics = ledger.setdefault("table_topics", [])
        for label, words in _TABLE_TOPICS:
            if all(word in str(title or "") + text[:1200] for word in words) and label not in topics:
                topics.append(label)
    ledger.setdefault("sections", {})[str(title or "")[:80]] = {
        "commitments": dict(established), "tables": list(ledger.get("table_topics") or []),
    }
    return ledger


def volume_ledger_prompt(workflow: dict | None) -> str:
    """生成注入单节 User Prompt 的跨章写作账本块；只渲染真实口径，占位合并为一行。"""
    ledger = (workflow or {}).get("volume_writing_ledger")
    if not isinstance(ledger, dict):
        return "（无）"
    labels = dict(_VOLUME_LEDGER_KEYS)
    baseline = ledger.get("baseline") or {}
    lines: list[str] = []
    real_lines = [
        f"- {labels[key]}：{baseline.get(key)}"
        for key, _label in _VOLUME_LEDGER_KEYS
        if str(baseline.get(key) or "").strip()
    ]
    if real_lines:
        lines.append("招标硬承诺（全书统一基准口径，严禁跨章冲突）：")
        lines.extend(real_lines)
        missing_count = sum(1 for key, _label in _VOLUME_LEDGER_KEYS if not str(baseline.get(key) or "").strip())
        if missing_count:
            lines.append("其余口径由首次写到的小节确定，后文沿用。")
    established = ledger.get("established") or {}
    if established:
        lines.append("内部响应目标（前序章节首次锁定，后文沿用；严于招标时不得误认为招标硬承诺）：" + "；".join(f"{labels.get(key, key)}={value}" for key, value in list(established.items())[:10]))
    topics = list(ledger.get("table_topics") or [])
    if topics:
        lines.append("前序章节已详述并建表专题：" + "、".join(topics))
        lines.append("确需提及前序表格时用1句话承接，把篇幅留给本节独有执行细则。")
    return "\n".join(lines) if lines else "（无）"


def _section_user(title: str, rows: list[dict], task: dict | None, workflow: dict | None,
                  knowledge: str, *, path: str = "", neighbors: str = "",
                  running_summary: str = "", memory_block: str = "",
                  knowledge_blocks: dict[str, str] | None = None) -> str:
    """构建 Prompt v2；保留旧签名入口，旧 knowledge 字符串作为参考资料块兼容。"""
    from icg.domain.technical_section_prompt import build_section_prompt
    wf = workflow or {}
    key = str((task or {}).get("task_id") or "")
    document = wf.get("document_blueprint") or {}
    entry = ((document.get("sections") or {}).get(key) or {}) if isinstance(document, dict) else {}
    if not entry:
        entry = dict((wf.get("writing_blueprints") or {}).get(key) or {})
    from icg.domain.technical_rag_consume import _product_target, _product_markers
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    section_points = [*list((task or {}).get("response_points") or []), *(str(r.get("text") or r.get("extracted_summary") or "") for r in rows)]
    target, vocab = _product_target({"title": title, "own_points": section_points, "path": path}, wf)
    facts = dict(prompt_fact_sheet_json(wf) or {})
    if "tech_route" in facts:
        facts["tech_route"] = "、".join(term.strip() for term in re.split(r"[,，、;；/]+", str(facts["tech_route"] or ""))
                                      if _product_markers(term, target) and not _product_markers(term, vocab) - target)
    if "target_models" in facts:
        facts["target_models"] = [m for m in facts["target_models"] or [] if _product_markers(str(m), target)]
    if isinstance(facts.get("fact_meta"), dict):
        facts["fact_meta"] = {k: v for k, v in facts["fact_meta"].items() if k not in ("tech_route", "target_models")}
    graded = build_constraint_context(rows, workflow, task)
    memory = str(memory_block or "").strip()
    ledger_memory = volume_ledger_prompt(workflow)
    if ledger_memory != "（无）" and ledger_memory not in memory:
        memory = (memory + "\n" if memory else "") + ledger_memory
    if running_summary and running_summary not in memory:
        memory = (memory + "\n" if memory else "") + "章节摘要：" + running_summary
    memory = "\n".join(line for line in memory.splitlines() if not _product_markers(line, vocab) - target)
    blocks = knowledge_blocks if knowledge_blocks is not None else ({"参考资料": knowledge} if str(knowledge or "").strip() else {})
    prompt, audit = build_section_prompt(
        title, rows, task, workflow, blocks,
        entry=entry, memory_block=memory, path=path, fact_sheet=facts,
        constraint_groups={"project": list(graded.project), "section": list(graded.section)},
    )
    # Audit the text actually present after the final prompt budget, not just selected candidates.
    from icg.domain.knowledge_anonymize import _HANDLE_RE
    consumed = {}
    for block in blocks.values():
        raw = str(block or "")
        handles = list(_HANDLE_RE.finditer(raw))
        for index, handle in enumerate(handles):
            label = handle.group(0)
            excerpt = raw[handle.end():handles[index + 1].start() if index + 1 < len(handles) else len(raw)].strip()
            at = prompt.find(label)
            actual = prompt[at + len(label):].lstrip() if at >= 0 else ""
            retained = 0
            for expected, observed in zip(excerpt, actual):
                if expected != observed:
                    break
                retained += 1
            consumed[label] = {"retained_chars": retained, "original_chars": len(excerpt),
                               "status": "full" if retained and retained == len(excerpt) else "partial" if retained else "not_rendered"}
    audit["consumed_handles"] = consumed
    if isinstance(workflow, dict):
        workflow.setdefault("_prompt_budgets", {})[key or title] = audit
    return prompt

def is_model_infra_failure(exc: BaseException) -> bool:
    """沿异常 cause 链判定是否为模型基础设施故障（transport 断连 / timeout 超时）。

    流式与非流式调用在重试耗尽后统一包装为普通 ModelCallError 上浮，底层
    RetryableModelError 只存在于 __cause__ 链；仅凭顶层类型判定会让熔断器对
    服务器宕机（ReadError）彻底失聪。连续超时同样视为服务降级证据。
    """
    from icg.infra.openai_model import RetryableModelError

    seen: BaseException | None = exc
    depth = 0
    while seen is not None and depth < 6:
        if isinstance(seen, RetryableModelError):
            text = str(seen).lower()
            if "transport" in text or "timeout" in text:
                return True
        nxt = seen.__cause__ or (None if seen.__suppress_context__ else seen.__context__)
        if nxt is seen:
            break
        seen = nxt
        depth += 1
    return False


_COMMITMENT_LABEL = {
    "sla": "服务时限", "staff": "人员配置", "duration": "服务期限",
    "warranty": "质保期限", "performance": "履约指标", "commercial": "商务责任",
    "other_commitment": "履约数值", "training_duration": "培训时长", "frequency": "服务频次", "asset_quantity": "资产数量",
    "retention": "日志留存期限", "closure": "处置闭环期限", "latency": "性能时延", "rto": "恢复时间目标",
}
_PRIVATE_CAPABILITY_CLAIM = re.compile(
    r"(?:已(?:经|正式)?(?:获得|取得|通过|持有|具备|拥有|获|有)|具备|持有|拥有|取得|获得|获)"
    r"[^。；;，,|\n]{0,12}?(?:原厂(?:服务|产品|技术)?授权|自研(?:运维(?:支撑|管理)?|技术(?:支持)?)?(?:平台|系统|产品|工具)|(?:专业|服务|实施|运维|行业|企业)资质)"
    r"|(?:我司|我公司|本公司|我方|本单位)(?:已)?(?:采用|依托|使用|拥有)?(?:自主)?自研(?:运维(?:支撑|管理)?|技术(?:支持)?)?(?:平台|系统|产品|工具)"
    r"|(?:金牌|银牌|铜牌|钻石|白金|铂金|一级|二级|核心|高级|战略|官方|独家)(?:授权)?(?:经销商|代理商|合作伙伴|服务商)"
)


_COMMERCIAL_CLAIM = re.compile(
    r"(?:免费(?:提供|赠送|更换)(?:备机|备件|设备|培训|许可证|授权)|"
    r"终身免费(?:维保|维护|质保|升级)|无条件(?:赔偿|退换|退款)|无限次(?:上门|培训|维修|服务)|"
    r"逾期[^。；;，,|\n]{0,10}?(?:视为|默认为)(?:默认)?(?:通过|合格|接受|完成验收|验收通过)|"
    r"到期[^。；;，,|\n]{0,10}?(?:视为|默认为)(?:默认)?(?:通过|合格|接受|完成验收|验收通过))"
)


_HOTLINE_CLAIM = re.compile(
    r"(?:服务热线|服务电话|技术支持热线|值班电话|报修热线|咨询热线|联系电话|客服电话)"
    r"\s*(?:为|是|：|:)?\s*"
    r"(?P<number>(?:400[-－ ]?\d{3}[-－ ]?\d{4}|800[-－ ]?\d{3}[-－ ]?\d{4}|0\d{2,3}[-－ ]?\d{7,8}|1[3-9]\d{9}))(?!\d)"
)


def _verified_hotline_numbers(workflow: dict, materials: str) -> set[str]:
    from icg.domain.evidence_gate import EvidenceMaterials, _external_org_holder
    texts = []
    if isinstance(materials, EvidenceMaterials):
        for item in materials.material_items:
            if item.get("source_tier") != "own" or item.get("type") in ("history", "snippet") or _external_org_holder(str(item.get("holder") or ""), materials.company_aliases):
                continue
            texts.append(str(item.get("text") or ""))
    for fact in (workflow.get("facts") or {}).values():
        if isinstance(fact, dict) and fact.get("status") == "confirmed" and fact.get("source_kind") in ("company_profile", "manual", "manual_confirmed", "approved_commitment") and not re.search(r"采购人|招标人|招标代理|业主", str(fact.get("key") or "")):
            texts.append(str(fact.get("key") or "") + "：" + str(fact.get("value") or ""))
    return {re.sub(r"\D", "", match.group("number")) for text in texts for match in _HOTLINE_CLAIM.finditer(text)}


_CAPABILITY_PREFIX = re.compile(r"^(?:(?:我司|我公司|本公司|我方|本单位)(?:已)?(?:采用|依托|使用|拥有)?(?:自主)?(?=自研)|(?:已(?:经|正式)?)?(?:获得|取得|通过|持有|具备|拥有|获|有))")
_CAPABILITY_NON_EVIDENCE = re.compile(
    r"招标|采购|要求|须|应当|需|待|拟|计划|假设|历史|曾经|过往|示例|模板|样本|空白|申请|不具备|未取得|未获得|无授权|不持有|失效|过期|合作方|其他公司"
)


def _verified_capability_evidence(workflow: dict, materials: str) -> list[tuple[str, str]]:
    """Only confirmed own qualification/product records, never untyped prompt snippets."""
    from icg.domain.evidence_gate import EvidenceMaterials, _external_org_holder
    evidence: list[tuple[str, str]] = []
    aliases = list(getattr(materials, "company_aliases", []) or [])
    if isinstance(materials, EvidenceMaterials):
        # enterprise_materials_view has already checked tenant, confirmation, expiry and
        # mount eligibility. A history/snippet entry is still not capacity evidence.
        for item in materials.material_items:
            lines = str(item.get("text") or "").splitlines()
            if (
                item.get("source_tier") != "own" or _external_org_holder(str(item.get("holder") or ""), aliases)
                or not any(line.strip() in ("qualification", "product") for line in lines[:3])
            ):
                continue
            evidence.append((lines[0] if lines else "", "\n".join(lines[2:])))
    for field in ("certificate_library", "registered_products", "product_registry"):
        raw = workflow.get(field) or []
        if isinstance(raw, dict):
            raw = [raw] if any(key in raw for key in ("name", "title", "content", "status")) else list(raw.values())
        if not isinstance(raw, (list, tuple)):
            continue
        for item in raw:
            if not isinstance(item, dict) or str(item.get("status") or "") not in ("confirmed", "approved", "active", "valid"):
                continue
            if (str(item.get("source_tier") or "own") != "own"
                    or str(item.get("source_kind") or "") in ("tender_clause", "scoring_row", "model_candidate", "history")
                    or str(item.get("type") or "") in ("history", "snippet")
                    or _external_org_holder(str(item.get("holder_name") or item.get("holder") or ""), aliases)):
                continue
            from datetime import date
            expiry = str(item.get("valid_to") or item.get("expires_at") or item.get("expiry_date") or "")[:10]
            if expiry:
                try:
                    if date.fromisoformat(expiry) < date.today():
                        continue
                except ValueError:
                    continue
            title = str(item.get("name") or item.get("title") or item.get("certificate_name") or "")
            evidence.append((title, " ".join(str(item.get(k) or "") for k in ("content", "description", "value"))))
    return evidence


def _capability_supported(capability: str, evidence: list[tuple[str, str]], *, context: str = "", workflow: dict | None = None) -> bool:
    capability = re.sub(r"\s+", "", capability)
    if not capability:
        return False
    from icg.domain.technical_rag_consume import _product_target, _product_markers
    _, vocabulary = _product_target({}, workflow)
    claimed_products = _product_markers(context, vocabulary)
    for title, content in evidence:
        if claimed_products - _product_markers(title + " " + content, vocabulary):
            continue
        # Specific title can be primary evidence for an authorization letter, actual
        # qualification certificate or registered self-developed product.
        clean_title = re.sub(r"\s+", "", title)
        if (capability in clean_title and not _CAPABILITY_NON_EVIDENCE.search(clean_title)
                and (re.search(r"授权书|授权证明|资质证书|资质证明|登记证书|登记证明", clean_title)
                     or clean_title == capability or re.search(r"(?:经销商|代理商|合作伙伴|服务商)(?:证书|资格证明|授权证明)$", clean_title))):
            return True
        # Otherwise require an affirmative statement, not mere mention of the desired
        # certificate or product in a requirement/reference/negative sentence.
        for sentence in re.split(r"[。；;，,\n]", content):
            if _CAPABILITY_NON_EVIDENCE.search(sentence):
                continue
            for claimed in _PRIVATE_CAPABILITY_CLAIM.finditer(sentence):
                normalized = re.sub(r"\s+", "", _CAPABILITY_PREFIX.sub("", claimed.group(0)))
                if normalized == capability:
                    return True
    return False


def evaluate_generated_claims(body: str, rows: list[dict], workflow: dict | None,
                              materials: str = "", *, diagnostics: dict | None = None) -> list[dict]:
    """Read-only shared claim evaluator. Source/approval precedes repair; spans bind original text."""
    from icg.domain.commitment_ledger import ledger_entries
    from icg.domain.claim_contracts import payment_findings, complete_statement
    from icg.domain.scope_rules import numeric_commitments
    from icg.domain.technical_fact_sheet import is_scoring_row_text, prompt_fact_sheet_json
    from icg.domain.evidence_gate import _verified_tender_spans, _in_protected
    # Fact-sheet construction currently appends provenance/prefill diagnostics.
    # A read-only check must never mutate the active snapshot, even if legacy
    # fact fields need live derivation. Isolate only those mutable audit fields.
    from copy import deepcopy
    wf = dict(workflow or {})
    for audit_key in ("fact_source_audit", "fact_prefill_audit"):
        if audit_key in wf:
            wf[audit_key] = deepcopy(wf[audit_key])
    from icg.domain.metric_slots import parse_interval, sla_slots, SLA_DIMENSIONS, _NUM, _num, _severity
    allowed = set()
    allowed_commercial = set()
    allowed_sla: set[tuple] = set()
    source_texts: list[str] = []

    def elapsed_key(raw: str):
        """Shared duration parser; working days stay in a distinct calendar domain."""
        interval = parse_interval(raw, "duration")
        if interval is not None:
            amount = interval.high if interval.high is not None else interval.low
            if amount is None:
                return None
            # metric_slots normalizes workdays as minutes for comparison. This local
            # admission cannot assert equivalence to elapsed hours without a calendar.
            if "工作日" in raw:
                # Compatible if shared parser later represents workdays directly.
                return ("workday", round(amount / 1440 if interval.unit == "minute" else amount, 8))
            return (interval.unit, round(amount, 8))
        # Existing scope scanner supports seconds/milliseconds, which the shared
        # parser does not yet expose. Preserve their existing precise elapsed scale.
        short = re.fullmatch("(" + _NUM + r")\s*(毫秒|秒|ms|s)", str(raw or ""))
        if short:
            amount = _num(short.group(1))
            if amount is not None:
                return ("minute", round(amount / (60000 if short.group(2) in ("毫秒", "ms") else 60), 8))
        return None

    def sla_context(text, item, items, *, source=False, forced_dimension="", forced_grade=""):
        number = elapsed_key(item.raw)
        if number is None:
            return None
        # Bind one number at a time to its action/grade using the shared parser.
        # Mask other quantities without changing clause structure or heading context.
        masked = text
        for other in sorted(items, key=lambda value: value.start, reverse=True):
            if other.start == item.start:
                continue
            masked = masked[:other.start] + (" " * (other.end - other.start)) + masked[other.end:]
        # Share the parser's action/grade semantics even for seconds/milliseconds:
        # express them as equivalent fractional minutes before parsing the sentence.
        # Do not reintroduce a raw keyword action when the shared parser has
        # intentionally rejected an attributive or follow-up recovery phrase.
        if item.unit in ("秒", "毫秒") and number[0] == "minute":
            duration = f"{number[1]:.8f}".rstrip("0").rstrip(".") + "分钟"
            masked = masked[:item.start] + duration + masked[item.end:]
        matches = [slot for slot in sla_slots(masked, source_context=source)
                   if elapsed_key(slot.value.raw) == number]
        if len(matches) == 1:
            slot = matches[0]
            return (number, slot.dimension, slot.severity)
        # Scalar facts may not repeat the action. Only these action-less scalars
        # can inherit the field dimension; an ambiguous source clause must never
        # borrow another action or grade from the ledger row.
        clause = re.split(r"[。；;，,！？!?\n|]", text[:item.start])[-1] + item.raw + re.split(r"[。；;，,！？!?\n|]", text[item.end:], maxsplit=1)[0]
        dimensions = {dimension for dimension, words in SLA_DIMENSIONS.items() if any(word in clause for word in words)}
        if not dimensions and forced_dimension in SLA_DIMENSIONS:
            return (number, forced_dimension, forced_grade or "unknown")
        return None

    def supported_sla(candidate):
        if candidate is None:
            return False
        number, dimension, severity = candidate
        return any(
            value == number and source_dimension == dimension
            # Bare authoritative facts and complete unqualified obligations can
            # support the same action at unspecified severity, but never borrow
            # the numeric value from a different explicit fault grade.
            and (source_grade == severity or source_grade == "general")
            for value, source_dimension, source_grade in allowed_sla
        )

    def number_context(text, item):
        prefix, suffix = text[:item.start], text[item.end:]
        left = re.split(r"[。；;，,！？!?\n|]", prefix)[-1][-40:]
        right = re.split(r"[。；;，,！？!?\n|]", suffix, maxsplit=1)[0][:40]
        if not (left + right).strip() or re.fullmatch(r"\s*(?:≤|≥|[<>]=?|不超过|不少于|不低于|最多|至少)?\s*(?:以内|以上|以下)?\s*", left + right):
            cells = prefix.rsplit("\n", 1)[-1].split("|")
            if len(cells) >= 2:
                left = cells[-2].strip()[-40:] + " " + left
        return left + item.raw + right

    def _claim_relation(text, item):
        left = re.split(r"[。；;，,！？!?\n|]", text[:item.start])[-1][-12:]
        right = re.split(r"[。；;，,！？!?\n|]", text[item.end:], maxsplit=1)[0][:8]
        if re.search(r"(?:不少于|不低于|至少|≥|>=)\s*$", left) or re.match(r"\s*(?:以上|起)", right):
            return "lower"
        if re.search(r"(?:不超过|不多于|至多|最多|≤|<=)\s*$", left) or re.match(r"\s*(?:以内|以下)", right):
            return "upper"
        return "exact"

    def supported_quantity(key):
        if key in allowed:
            return True
        number, semantic, role = key
        if semantic not in ("warranty", "duration", "frequency", "training_duration", "retention", "closure", "latency", "rto") or not isinstance(role, str):
            return False
        # The source can express a limit while the bid chooses exactly that
        # verified value. Neither opposite limits nor unauthorized extra values pass.
        if not role.endswith("exact"):
            return False
        prefix = role[:-len("exact")]
        return (number, semantic, prefix + "lower") in allowed or (number, semantic, prefix + "upper") in allowed

    def quantity_key(text, item, semantic, forced_role=""):
        context = number_context(text, item)
        role = ""
        if semantic == "staff":
            # Explicit role names and on-site/total placement are not interchangeable.
            staff_roles = (
                ("manager", r"项目经理|项目负责人"), ("technical_lead", r"技术负责人|技术主管"),
                ("onsite", r"驻场|驻点|现场(?:人员|工程师)"), ("remote", r"远程(?:人员|工程师)|后方(?:人员|工程师)"),
                ("total", r"总人数|合计|总计|团队|项目组|人员配置|人员总数|共计"),
            )
            start = context.find(item.raw)
            candidates = []
            for label, words in staff_roles:
                for match in re.finditer(words, context):
                    distance = min(abs(start - match.end()), abs(start + len(item.raw) - match.start()))
                    candidates.append((distance, match.start() > start, label))
            role = min(candidates)[2] if candidates else ""
            role = role or forced_role or "staff"
            site = re.search(r"(?:站点|机房|园区|区域)\s*[:：]?\s*([A-Za-z][A-Za-z0-9_-]{0,15})", context)
            if site:
                role += ":site:" + site.group(1).lower()
        elif semantic == "frequency":
            # Action and cadence are independent dimensions; same count in a
            # different service activity or period is not supporting evidence.
            action_patterns = (
                ("驻场", r"驻场|驻点|现场(?:技术)?(?:服务|支持|值守)"),
                ("培训", r"培训|授课"), ("巡检", r"巡检|巡查|健康检查"),
                ("演练", r"演练"), ("备份", r"备份"), ("会议", r"会议"),
                ("回访", r"回访"), ("报告", r"报告"),
                ("检查", r"检查"), ("考核", r"考核"),
            )
            role = next((label for label, pattern in action_patterns if re.search(pattern, context)), "")
            cadence = re.search(r"(?:每|/)\s*(日|天|周|月|季(?:度)?|半年|年|次)", context)
            period = cadence.group(1) if cadence else ""
            period = {"日": "天", "季": "季度"}.get(period, period)
            role += ":" + period
            # Exact numeric confirmation never replaces a stronger or weaker
            # comparator with the opposite relation (e.g. 最多 vs 不少于).
            compare = _claim_relation(text, item)
            role += ":" + compare
        elif semantic == "asset_quantity":
            from icg.domain.technical_rag_consume import _product_target, _product_markers
            _, vocab = _product_target({}, wf)
            role = tuple(sorted(_product_markers(context, vocab))) or next(
                (label for label in ("数据库", "服务器", "存储", "交换机", "路由器", "设备", "系统", "主机") if label in context), "")
        if semantic in ("warranty", "duration"):
            if item.unit in ("月", "年"):
                # Calendar months/years are comparable, unlike approximating
                # working days by 24 hours or months by 30 days.
                return ((float(item.value) * (12 if item.unit == "年" else 1), "calendar_month"), semantic, role + _claim_relation(text, item))
            role += _claim_relation(text, item)
        if semantic in ("training_duration", "retention", "closure", "latency", "rto"):
            normalized = elapsed_key(item.raw)
            if normalized is not None:
                role += _claim_relation(text, item)
                return (normalized, semantic, role)
        return ((item.value, item.unit), semantic, role)

    def add(text, forced="", forced_dimension="", forced_grade="", *, only_sla=False, forced_role=""):
        text = str(text or "")
        if not only_sla:
            allowed_commercial.update(match.group(0) for match in _COMMERCIAL_CLAIM.finditer(text))
        items = numeric_commitments(text, admission_sla=True)
        has_sla = False
        for item in items:
            semantic = item.semantic
            if forced:
                # Typed scalar fields can supply a missing role, not change an
                # explicitly different role (e.g. 服务期 into 质保期).
                if semantic in ("unknown", "other_commitment"):
                    semantic = forced
                elif semantic != forced:
                    continue
            if only_sla and semantic != "sla":
                continue
            if semantic == "sla":
                candidate = sla_context(text, item, items, source=True,
                                        forced_dimension=forced_dimension, forced_grade=forced_grade)
                if candidate is not None:
                    has_sla = True
                    allowed_sla.add(candidate)
            elif semantic in _COMMITMENT_LABEL:
                allowed.add(quantity_key(text, item, semantic, forced_role))
        return has_sla

    def matching_scalar_quote(quote: str, baseline_value: str) -> bool:
        # A bare typed SLA scalar may use its key when the source contains exactly
        # that same duration and no named action or conflicting numeric role.
        # Do not fall back from any quote mentioning an actual different action.
        if any(word in quote for words in SLA_DIMENSIONS.values() for word in words):
            return False
        quote_items = numeric_commitments(quote, admission_sla=True)
        value_items = numeric_commitments(baseline_value, admission_sla=True)
        if len(quote_items) != 1 or len(value_items) != 1:
            return False
        if quote_items[0].semantic not in ("unknown", "other_commitment", "sla"):
            return False
        if value_items[0].semantic not in ("unknown", "other_commitment", "sla"):
            return False
        number = elapsed_key(quote_items[0].raw)
        return number is not None and number == elapsed_key(value_items[0].raw)

    reqs = {**(wf.get("requirements") or {}), **{str(row.get("id") or i): row for i, row in enumerate(rows or [])}}
    for row in reqs.values():
        if not isinstance(row, dict) or row.get("superseded_by") or row.get("merged_into") or row.get("status") == "rejected" or row.get("out_of_scope") or row.get("effective_status") in ("superseded", "invalid", "inactive"):
            continue
        if row.get("score_item") or row.get("is_bonus") or str(row.get("category") or "") == "scoring":
            continue
        value = str(row.get("text") or row.get("extracted_summary") or "")
        if not is_scoring_row_text(value):
            add(value)
            source_texts.append(value)
    for record in (wf.get("files") or {}).values():
        if not isinstance(record, dict) or record.get("superseded_by") or str(record.get("file_role") or "tender") not in ("tender", "tech_spec", "clarification", "addendum"):
            continue
        from icg.domain.technical_fact_prefill import _strip_format_zones
        pages = [str(page.get("text") if isinstance(page, dict) else page or "") for page in record.get("pages") or []]
        clean_pages = _strip_format_zones(pages)
        source_texts.append("\n".join(clean_pages))
        for page in clean_pages:
            for line in page.splitlines():
                if not is_scoring_row_text(line):
                    add(line)
    for entry in ledger_entries(wf):
        if entry.get("stance") == "missing_evidence" or entry.get("evidence_status") == "missing_evidence" or entry.get("decision") == "reject":
            continue
        category = str(entry.get("category") or "")
        forced = {"sla": "sla", "headcount": "staff", "warranty": "warranty"}.get(category, "")
        if category == "qualification_or_case":
            continue
        baseline = entry.get("tender_baseline") or {}
        commitment = str(entry.get("commitment_key") or "").split(".")
        dimension = commitment[1] if len(commitment) > 1 and commitment[0] == "sla" else ""
        grade = commitment[2] if len(commitment) > 2 and commitment[2] in ("general", "critical", "major", "minor", "unknown") else ""
        quote = str(baseline.get("quote") or "")
        baseline_value = str(baseline.get("value") or "")
        # Non-SLA quantities come from the clause-specific baseline, not the wider
        # source quote (which may include adjacent obligations with different roles).
        # For actual SLA slots, the full quote provides action/grade context; extract
        # these independently of the enclosing ledger category, with no forced role.
        quote_has_sla = False
        if quote and not is_scoring_row_text(quote):
            quote_has_sla = add(quote, only_sla=True)
        if category != "sla" or not quote:
            add(baseline_value, forced, dimension, grade)
        elif (not quote_has_sla and dimension in SLA_DIMENSIONS and not is_scoring_row_text(quote)
              and matching_scalar_quote(quote, baseline_value)):
            quote_grade = _severity(quote)
            if not grade or quote_grade in ("unknown", grade):
                add(baseline_value, forced, dimension, grade if quote_grade == "unknown" else quote_grade)
        if str(entry.get("tier") or "T1") in ("T0", "T1"):
            frozen = str(entry.get("frozen_value") or "")
            # A clipped duplicate SLA baseline must not re-introduce its lost
            # grade when a complete quote was available.
            if category != "sla" or not quote or re.sub(r"\s+", "", frozen) != re.sub(r"\s+", "", baseline_value):
                add(frozen, forced, dimension, grade)
    fields = {"sla_response": "sla", "on_site_staff": "staff", "service_period": "duration", "warranty_period": "warranty"}
    sheet = prompt_fact_sheet_json(wf)
    for field, semantic in fields.items():
        source = ((sheet.get("fact_meta") or {}).get(field) or {}).get("source_kind")
        # Ledger-derived fact-sheet scalars fold multiple actions/grades into a
        # display value. They are not an independent source; the structured ledger
        # above has already admitted each verified numeric slot with its own role.
        if source not in ("scoring_row", "model_candidate", "ledger"):
            add(sheet.get(field), semantic, "response" if field == "sla_response" else "", forced_role="onsite" if field == "on_site_staff" else "")
    for fact in (wf.get("facts") or {}).values():
        if isinstance(fact, dict) and fact.get("status") == "confirmed" and fact.get("source_kind") not in ("scoring_row", "model_candidate"):
            add(str(fact.get("key") or "") + " " + str(fact.get("value") or ""))

    findings = []
    protected = _verified_tender_spans(body, wf)
    body_items = numeric_commitments(body, admission_sla=True)
    supported_numeric = protected_numeric = 0
    for item in body_items:
        if item.semantic not in _COMMITMENT_LABEL:
            continue
        if _in_protected(protected, item.start, item.end):
            protected_numeric += 1
            continue
        if item.semantic == "sla":
            if supported_sla(sla_context(body, item, body_items)):
                supported_numeric += 1
                continue
        elif supported_quantity(quantity_key(body, item, item.semantic)):
            supported_numeric += 1
            continue
        finding = {"span": [item.start, item.end], "excerpt": item.raw, "semantic": item.semantic,
                   "replacement": f"[待商务确认：{_COMMITMENT_LABEL[item.semantic]}]"}
        if item.semantic in ("retention", "closure", "rto", "latency"):
            # Keep the explicit target inspectable in the original candidate.
            # The shared compliance check will flag it for approval; replacing the
            # value in place would erase the very evidence needed for R30.
            finding["replacement"] = None
        elif item.semantic == "frequency":
            left = re.search(r"(?:每\s*(?:日|天|周|月|季(?:度)?|半年|年)\s*(?:不少于|不低于|至少|不超过|至多|最多)?\s*)$", body[:item.start])
            right = re.match(r"\s*/\s*(?:日|天|周|月|季(?:度)?|半年|年)", body[item.end:])
            if left or right:
                finding["repair_span"] = [left.start() if left else item.start, item.end + (right.end() if right else 0)]
        findings.append(finding)
    if diagnostics is not None:
        from hashlib import sha256
        diagnostics.update(numeric_candidates=len(body_items), supported_numeric=supported_numeric,
            protected_numeric=protected_numeric, reference_numeric=sum(item.semantic in ("engineering_reference", "background") for item in body_items),
            unresolved_numeric=sum(item.semantic not in _COMMITMENT_LABEL and item.semantic not in ("engineering_reference", "background") for item in body_items),
            unsupported_numeric=len(findings),
            source_basis_hash=sha256(repr((sorted(map(repr, allowed)), sorted(map(repr, allowed_sla)),
                                           sorted(allowed_commercial), source_texts)).encode("utf-8")).hexdigest())
    # Absence of a warranty minimum in the chapter/section that owns this
    # explicit mandatory obligation is a gap, not support inferred from a
    # generic service period. Require a clear source bound and local ownership.
    if body.strip():
        verified_warranty_keys = {quantity_key(body, item, "warranty") for item in body_items
                                  if item.semantic == "warranty" and not _in_protected(protected, item.start, item.end)}
        for row in rows or []:
            if not isinstance(row, dict) or row.get("status") == "rejected" or row.get("superseded_by") or row.get("merged_into") or row.get("out_of_scope") or row.get("score_item") or row.get("category") == "scoring":
                continue
            source = str(row.get("text") or "")
            for item in numeric_commitments(source, admission_sla=True):
                if item.semantic != "warranty" or _claim_relation(source, item) != "lower":
                    continue
                quantity, semantic, role = quantity_key(source, item, "warranty")
                if (quantity, semantic, role) in verified_warranty_keys or (quantity, semantic, role.removesuffix("lower") + "exact") in verified_warranty_keys:
                    continue
                # Keep the original text unchanged. The reviewer must make the
                # actual promise and can see the source requirement identity.
                findings.append({"span": [len(body) - len(body.lstrip()), min(len(body), len(body) - len(body.lstrip()) + len(body.lstrip().splitlines()[0]))],
                    "excerpt": source, "semantic": "warranty_minimum_gap", "status": "conflict",
                    "requirement_id": row.get("id"), "expected": item.raw, "replacement": None,
                    "message": "招标明确最低质保期限，当前响应未完整体现该义务。"})
    for match in _COMMERCIAL_CLAIM.finditer(body):
        prefix = re.split(r"[。；;，,\n|]", body[:match.start()])[-1]
        if _in_protected(protected, *match.span()) or re.search(r"(?:不|并不|未|无)\s*$", prefix):
            continue
        if match.group(0) not in allowed_commercial and not any(
                max(match.start(), f["span"][0]) < min(match.end(), f["span"][1]) for f in findings):
            findings.append({"span": list(match.span()), "excerpt": match.group(0), "semantic": "commercial_claim",
                             "replacement": "[待商务确认：商务责任]"})
    evidence = _verified_capability_evidence(wf, materials)
    for match in _PRIVATE_CAPABILITY_CLAIM.finditer(body):
        if _in_protected(protected, *match.span()):
            continue
        phrase = match.group(0)
        capability = _CAPABILITY_PREFIX.sub("", phrase)
        left = re.split(r"[。；;，,！？!?\n|]", body[:match.start()])[-1]
        right = re.split(r"[。；;，,！？!?\n|]", body[match.end():], maxsplit=1)[0]
        context = left + phrase + right
        # Only negation attached to the assertion itself is exempt; an unrelated
        # negative statement elsewhere in the sentence is not proof or exemption.
        if re.search(r"(?:尚未|未|不|并非|不是|没有|不属于)(?:获得|取得|具备|持有|成为|属于|是)?\s*$", left):
            continue
        if _capability_supported(capability, evidence, context=context, workflow=wf):
            continue
        findings.append({"span": list(match.span()), "excerpt": phrase, "semantic": "private_capability",
                         "replacement": "[待人工补充：企业资质或能力材料]"})
    hotline_numbers = _verified_hotline_numbers(wf, materials)
    for match in _HOTLINE_CLAIM.finditer(body):
        number = re.sub(r"\D", "", match.group("number"))
        if _in_protected(protected, *match.span()) or number in hotline_numbers:
            continue
        left = re.split(r"[。；;，,！？!?\n|]", body[:match.start()])[-1]
        if re.search(r"(?:招标人|采购人|业主|招标代理机构)(?:的|公布的)?\s*$", left):
            # A purchaser contact is not a bidder-private service capability.
            continue
        start, end = match.span("number")
        findings.append({"span": [start, end], "excerpt": body[start:end], "semantic": "private_contact",
                         "status": "missing_evidence", "replacement": "[待人工补充：企业联系方式]"})
    findings.extend(payment_findings(body, source_texts, protected))
    for finding in findings:
        finding.setdefault("status", "missing_evidence" if finding["semantic"] == "private_capability" else "unsupported")
        finding["sentence"] = complete_statement(body, finding["span"])
    return findings


def _admit_generated_facts(body: str, rows: list[dict], workflow: dict | None,
                           materials: str) -> tuple[str, list[dict]]:
    """Repair only the candidate, never the committed body or structured plan."""
    findings = evaluate_generated_claims(body, rows, workflow, materials)
    for finding in sorted(findings, key=lambda item: item.get("repair_span", item["span"])[0], reverse=True):
        # Full-vector conflicts retain the original plan and are blocking check
        # findings. A model must not synthesize a missing payment event.
        if finding.get("replacement") is None:
            continue
        start, end = finding.get("repair_span", finding["span"])
        body = body[:start] + finding["replacement"] + body[end:]
    return body, findings


def produce_section(title: str, row: dict, model: Any, *, knowledge: str = "",
                    task: dict | None = None, requirements: list[dict] | None = None,
                    workflow: dict | None = None, on_delta: Callable[[str], None] | None = None,
                    cancel: Any = None, foreign_names: list[str] | None = None,
                    path: str = "", neighbors: str = "", running_summary: str = "",
                    chapter_number: str = "", section_number: str = "", memory_block: str = "",
                    knowledge_blocks: dict[str, str] | None = None,
                    materials: str = "") -> str:
    rows = requirements or ([row] if row else [])
    primary = rows[0] if rows else (row or {})
    emitted = False
    key = str((task or {}).get("task_id") or "")
    document = (workflow or {}).get("document_blueprint") or {}
    blueprint_entry: dict = ((document.get("sections") or {}).get(key) or {}) if isinstance(document, dict) else {}
    if not blueprint_entry:
        blueprint_entry = (((workflow or {}).get("writing_blueprints") or {}).get(key) or {})
    if _section_writer is not None:
        text = _section_writer(title, primary)
    elif _local_model(model):
        user = _section_user(
            title, rows, task, workflow, knowledge,
            path=path, neighbors=neighbors, running_summary=running_summary,
            memory_block=memory_block, knowledge_blocks=knowledge_blocks,
        )
        weight = _section_weight(rows, task)
        target_words = blueprint_entry.get("target_words") or blueprint_entry.get("word_target")
        if not target_words and isinstance(blueprint_entry.get("word_budget"), dict):
            target_words = blueprint_entry["word_budget"].get("target_words")
        rendering_genre = str(blueprint_entry.get("rendering_genre") or (task or {}).get("rendering_genre") or "narrative")
        profile = _section_profile(weight, target_words=target_words, rendering_genre=rendering_genre)
        from icg.domain.section_selfheal import bidder_self_name
        from icg.domain.technical_section_prompt import section_system_for_genre
        system_prompt = section_system_for_genre(bidder_self_name(workflow), rendering_genre)
        text = _complete_section(model, user, on_delta=on_delta, cancel=cancel, profile=profile, system=system_prompt)
        emitted = on_delta is not None
        reason = _finish_reason(model)
        if reason == "length":
            truncated = True
        elif reason == "stop":
            truncated = False
            text = _trim_broken_tail(text)
        else:
            truncated = _unclosed_tail(text)
        if truncated and not _cancelled(cancel):
            base = _trim_broken_tail(text)
            continue_user = (
                "本节标题：" + title + "\n\n以下是被截断的正文末尾，请从这里接着写完：\n\n" + base[-600:]
            )
            try:
                from icg.infra.openai_model import SECTION_BRIEF_CALL
                extra = _complete_section(model, continue_user, on_delta=None, cancel=cancel, profile=SECTION_BRIEF_CALL, system=_CONTINUE_SYSTEM)
                extra = strip_model_thinking(extra)
                if not str(extra or "").strip():
                    raise RuntimeError("empty continuation")
                text = _merge_continuation(base, extra)
            except Exception:
                text = _trim_unfinished_sentence(base)
    else:
        text = stand_in(title, primary)
        if rows and len(rows) > 1:
            extra = "\n".join(
                f"针对「{clip}」：按招标要求落实并保留记录。"
                for item in rows[1:3]
                for clip in [str(item.get("extracted_summary") or item.get("text") or "")[:40]]
            )
            text = f"{text}\n\n{extra}".strip()
        has_company = HISTORY_HEADING in (knowledge or "") or MATERIALS_HEADING in (knowledge or "")
        if has_company:
            text = f"{text}\n\n（已参考企业历史标书或权威资料，正式证据仍须可追溯。）"
        else:
            text = f"{text}\n\n[待人工补充：企业能力依据] 本节能力参数须人工核对，不得用招标原文代替。"
    if on_delta is not None and not emitted:
        _stop_if_cancelled(cancel)
        on_delta(text)
    text = scrub(str(text or ""), primary)
    if foreign_names:
        text = scrub_names(text, foreign_names)
    text = strip_model_thinking(text)
    from icg.domain.export_sanitizer import normalize_written_markdown, renumber_embedded_subheadings, strip_duplicate_title
    text = strip_duplicate_title(text, title)
    text = normalize_written_markdown(text, chapter_number=chapter_number)
    # ISSUE-084 终验 P1-5 纵深防御：内嵌子标题是模型硬编码文本，normalize_written_markdown 只覆盖
    # 章级（非点号）编号修正且对点号叶子节完全禁用；这里按所属节全号对「节号+一级」深度的
    # 内嵌编号标题做确定性归一化重编，消除跨章错号/跳号/倒挂，无论模型从哪个上下文抄错编号。
    text = renumber_embedded_subheadings(text, section_number or chapter_number)
    # ISSUE-083 PR-2 §4.4：L3 写后静默自愈（自称统一/机械前缀/表格占位/伪标题），
    # 紧接着 Evidence Gate mode="heal" 的可自愈处置；结果写 task.evidence_gate。
    try:
        from icg.domain.section_selfheal import heal_section_body
        text, selfheal_report = heal_section_body(text, workflow=workflow)
        if isinstance(task, dict) and selfheal_report.get("changed"):
            task.setdefault("section_selfheal", selfheal_report)
    except Exception as exc:
        import logging
        from icg.infra.safe_diagnostics import safe_exception
        logging.getLogger(__name__).error("section self-heal failed: %s", safe_exception(exc))
        if isinstance(task, dict):
            task["section_selfheal"] = {"error": type(exc).__name__}
    try:
        from icg.domain.evidence_gate import run_heal
        text, gate_report = run_heal(text, workflow=workflow, task=task, materials=materials)
        if isinstance(task, dict):
            task["evidence_gate"] = gate_report
    except Exception as exc:
        import logging
        from icg.infra.safe_diagnostics import safe_exception
        logging.getLogger(__name__).error("section evidence gate failed: %s", safe_exception(exc))
        raise
    text, admission = _admit_generated_facts(text, rows, workflow, materials)
    if isinstance(task, dict) and admission:
        task.setdefault("evidence_gate", {})["fact_admission"] = admission
    # ISSUE-084 终验 P1-4：确定性最小加粗兜底放在全部自愈/门禁之后、返回之前，
    # 避免加粗标记干扰上游规则匹配；蓝图中无 required_phrases 时原文不动。
    anchor_phrases: list[str] = []
    if isinstance(blueprint_entry, dict):
        for raw in blueprint_entry.get("required_phrases") or []:
            cleaned = str(raw or "").strip()
            if cleaned and cleaned not in anchor_phrases:
                anchor_phrases.append(cleaned)
    for item in ([] if isinstance(blueprint_entry, dict) and blueprint_entry.get("scoring_item_id") else rows):
        if not isinstance(item, dict):
            continue
        for raw in item.get("required_phrases") or []:
            cleaned = str(raw or "").strip()
            if cleaned and cleaned not in anchor_phrases:
                anchor_phrases.append(cleaned)
    if anchor_phrases:
        text = apply_minimal_bolding(text, anchor_phrases)
    if len(str(text or "").strip()) < 40:
        raise RuntimeError("本节不完整")
    return text


def _leaves(outline: dict) -> list[dict]:
    """按确认目录顺序取挂有任务或条款的叶子节点。"""
    return [
        heading for heading in outline.get("headings") or []
        if heading.get("task_id") or heading.get("requirement_id")
    ]


def outline_heading_markers(outline: dict) -> frozenset:
    """已确认目录的真实标题行集合（`{number} {title}`）。章节正文边界只能以它们为准：
    成功节正文里内嵌的编号小标题（如 `1.1.1 巡检步骤`）不是目录标题行，绝不能当成节边界截断。"""
    return frozenset(
        normalize_heading_line(f"{item.get('number')} {item.get('title')}")
        for item in outline.get("headings") or []
        if item.get("number") and item.get("title")
    )


def _replace_paired(pattern: str, text: str, flags: int = 0) -> str:
    """只剥离成对格式符，未闭合的单字面值原样保留。"""
    compiled = re.compile(pattern, flags)
    previous = None
    current = text
    while previous != current:
        previous = current
        current = compiled.sub(lambda match: match.group(1), current)
    return current


def strip_paired_inline_marks(text: str) -> str:
    """剥离成对行内 Markdown 与编辑台下划线标签，保留脚注等单星字面值。"""
    cleaned = str(text or "")
    # 编辑台 paper-markdown 输出 <u>…</u>，并可能与 <strong>/<b> 嵌套；只剥离成对标签。
    for tag in ("u", "strong", "b", "em", "i"):
        cleaned = _replace_paired(r"<" + tag + r"\s*>(.*?)</" + tag + r"\s*>", cleaned, re.IGNORECASE | re.DOTALL)
    cleaned = _replace_paired(r"\*\*([^*]+)\*\*", cleaned)
    cleaned = _replace_paired(r"__([^_]+)__", cleaned)
    cleaned = _replace_paired(r"~~([^~]+)~~", cleaned)
    cleaned = _replace_paired(r"`([^`]+)`", cleaned)
    # 单星只承认真正的左右成对：右侧不能再紧跟另一个星号；单独的脚注星号保留。
    cleaned = _replace_paired(r"(?<!\*)\*([^*\n]+)\*(?!\*)", cleaned)
    return cleaned


def normalize_heading_line(line: str) -> str:
    """去掉成对 Markdown/HTML 装饰符后的标题比对键；目录标题与正文行都先过这里。"""
    text = str(line or "").strip()
    text = re.sub(r"^#+\s*", "", text)
    text = strip_paired_inline_marks(text)
    return " ".join(text.split())


def _boundary(line: str, markers: frozenset | None) -> bool:
    normalized = normalize_heading_line(line)
    if markers:
        return normalized in markers
    return bool(HEADING.match(normalized))


def section_body(content: str, number: str, title: str, markers: frozenset | None = None) -> str:
    lines = (content or "").splitlines()
    marker = f"{number} {title}"
    start = next((index + 1 for index, line in enumerate(lines) if normalize_heading_line(line) == normalize_heading_line(marker)), None)
    if start is None:
        return ""
    end = next((index for index in range(start, len(lines)) if _boundary(lines[index], markers)), len(lines))
    kept = [line for line in lines[start:end] if line.strip() != "需要核对"]
    return "\n".join(kept).strip()


def section_body_for(content: str, outline: dict, heading: dict) -> str:
    """按大纲标题行切取节正文的统一薄封装（ISSUE-083）：内部固定传入
    `outline_heading_markers(outline)`，节正文以编号小标题（如 1.1.1）开头时
    不再被误作节边界截空。所有按大纲切节的调用方统一走此封装，
    禁止再直接调用不带 markers 的 `section_body`。"""
    try:
        spans = ordered_outline_spans(content, outline)
    except DomainError as error:
        if (error.details or {}).get("reason") == "outline_boundary_ambiguous":
            return ""  # Never attribute an ambiguous complete heading to one arbitrary section.
        # Existing callers may pass incomplete snippets (e.g. outline
        # migration and internal previews). Preserve their compatibility; scoped
        # mutations must instead call the strict ordered resolver directly.
        return section_body(content, str(heading.get("number") or ""), str(heading.get("title") or ""),
                            outline_heading_markers(outline))
    key = normalize_heading_line(f"{heading.get('number')} {heading.get('title')}")
    return _ordered_section_body(content, heading, spans) if key in spans else ""


def replace_section_body(content: str, number: str, title: str, body: str, markers: frozenset | None = None) -> str:
    """把 content 中 `{number} {title}` 一节的正文原位替换为 body（与 _assemble 同版式：
    标题行 + 正文行 + 空行）。找不到该标题行时原样返回，绝不拼错位置覆盖别节。
    传入 markers（已确认目录真实标题行）时按目录边界截断，正文内嵌编号小标题不再误作节边界。"""
    lines = (content or "").splitlines()
    marker = f"{number} {title}"
    start = next((index for index, line in enumerate(lines) if normalize_heading_line(line) == normalize_heading_line(marker)), None)
    if start is None:
        return content or ""
    end = next((index for index in range(start + 1, len(lines)) if _boundary(lines[index], markers)), len(lines))
    replacement = [marker]
    body_lines = [line for line in str(body or "").splitlines()]
    replacement.extend(body_lines)
    replacement.append("")
    merged = lines[:start] + replacement + lines[end:]
    return "\n".join(merged)



def ordered_outline_spans(content: str, outline: dict) -> dict[str, tuple[int, int, int]]:
    """Resolve one unique embedding of the complete confirmed outline in the source.

    A body line can look exactly like a heading. It is only a boundary when it
    belongs to the ordered outline, not merely its unordered marker set.
    Earliest and latest ordered embeddings coincide iff the embedding is unique.
    """
    from bisect import bisect_left, bisect_right

    keys = [normalize_heading_line(f"{item.get('number')} {item.get('title')}")
            for item in outline.get("headings") or [] if item.get("number") and item.get("title")]
    failure = "当前正文目录标题缺失、顺序不一致或存在歧义，请核对目录与正文后再生成。"
    if not keys:
        raise DomainError(409, "REQUIREMENT_NOT_READY", failure, {"reason": "outline_boundary_missing"})
    if len(set(keys)) != len(keys):
        raise DomainError(409, "REQUIREMENT_NOT_READY", failure, {"reason": "outline_boundary_ambiguous"})
    positions: dict[str, list[int]] = {key: [] for key in keys}
    ends: dict[int, int] = {}
    offset = 0
    for line in content.splitlines(keepends=True):
        key = normalize_heading_line(line)
        if key in positions:
            positions[key].append(offset)
            ends[offset] = offset + len(line)
        offset += len(line)

    earliest: list[int] = []
    previous = -1
    for key in keys:
        hits = positions[key]
        index = bisect_right(hits, previous)
        if index == len(hits):
            raise DomainError(409, "REQUIREMENT_NOT_READY", failure, {"reason": "outline_boundary_missing"})
        previous = hits[index]
        earliest.append(previous)

    following = len(content) + 1
    for key, first in zip(reversed(keys), reversed(earliest)):
        hits = positions[key]
        index = bisect_left(hits, following) - 1
        if index < 0 or hits[index] != first:
            raise DomainError(409, "REQUIREMENT_NOT_READY", failure, {"reason": "outline_boundary_ambiguous"})
        following = first
    return {
        key: (start, ends[start], earliest[index + 1] if index + 1 < len(earliest) else len(content))
        for index, (key, start) in enumerate(zip(keys, earliest))
    }


def _ordered_section_body(content: str, item: dict, spans: dict[str, tuple[int, int, int]]) -> str:
    key = normalize_heading_line(f"{item.get('number')} {item.get('title')}")
    _, start, end = spans[key]
    kept = [line for line in content[start:end].splitlines() if line.strip() != "需要核对"]
    return "\n".join(kept).strip()


def replace_section_body_preserving_source(content: str, number: str, title: str, body: str, outline: dict) -> str:
    """Generation splice only into a unique ordered heading, preserving all other bytes."""
    marker = normalize_heading_line(f"{number} {title}")
    spans = ordered_outline_spans(content, outline)
    if marker not in spans:
        raise DomainError(409, "REQUIREMENT_NOT_READY", "所选小节标题已不在当前正文，请核对目录与正文后再生成。")
    heading_start, body_start, end = spans[marker]
    heading = content[heading_start:body_start]
    eol = "\r\n" if heading.endswith("\r\n") else "\n"
    prefix = content[:body_start]
    if not prefix.endswith(("\n", "\r")):
        prefix += eol
    suffix = content[end:]
    replacement = eol.join(str(body or "").splitlines())
    if suffix:
        replacement += eol * 2
    elif content.endswith(("\n", "\r")):
        replacement += eol
    merged = prefix + replacement + suffix
    # The generated body must not introduce a new ambiguous/out-of-order boundary.
    ordered_outline_spans(merged, outline)
    return merged


def inconsistent(body: str, row: dict) -> bool:
    if not body.strip() or body.strip() == "待补":
        return False
    label = LABEL.get(row.get("response_type") or "")
    if not label:
        return False
    head = body.split("服务目标", 1)[0]
    names = [name for name in ("无偏离", "正偏离", "负偏离") if name in head]
    if any(name != label for name in names) or label not in names:
        return True
    source = f"{row.get('text') or ''} {row.get('response') or ''} {row.get('deviation_reason') or ''}"
    source_numbers = set(re.findall(r"\d+", source))
    body_numbers = [number for number in re.findall(r"\d+", body) if int(number) >= 10]
    extras = [number for number in body_numbers if number not in source_numbers]
    return len(set(body_numbers)) >= 2 and len(set(extras)) >= 1


def review_titles(workflow: dict, content: str) -> list[str]:
    outline = workflow.get("technical_outline") or {}
    rows = {row.get("id"): row for row in _clauses(workflow)}
    found = []
    markers = outline_heading_markers(outline)
    for heading in _leaves(outline):
        row = rows.get(heading.get("requirement_id"))
        body = section_body(content, heading.get("number") or "", heading.get("title") or "", markers)
        if row and inconsistent(body, row):
            found.append(heading.get("title") or "")
    return found


def _leaf_key(heading: dict) -> str:
    return str(heading.get("task_id") or heading.get("requirement_id") or heading.get("number") or "")


def _top_key(heading: dict) -> str:
    """一级章归属键：编号首段（1.2.3 → 1）。无编号退回节键。"""
    number = str(heading.get("number") or "").strip()
    return number.split(".")[0] if number else _leaf_key(heading)


def _breadcrumb(heading: dict, outline: dict) -> str:
    """完整章节面包屑：按编号前缀逐级拼（如 第四章 售后服务方案 / 4.2 故障分级）。"""
    number = str(heading.get("number") or "").strip()
    if not number:
        return str(heading.get("title") or "")
    by_number = {str(h.get("number") or ""): h for h in outline.get("headings") or []}
    parts: list[str] = []
    segs = number.split(".")
    for index in range(1, len(segs) + 1):
        ancestor = by_number.get(".".join(segs[:index]))
        if ancestor:
            parts.append(f"{ancestor.get('number')} {ancestor.get('title')}".strip())
    return " / ".join(parts) if parts else str(heading.get("title") or "")


def _neighbors(heading: dict, leaves: list[dict]) -> str:
    """相邻叶子节标题，用于提示本节不要重复前后节已写内容。"""
    key = _leaf_key(heading)
    keys = [_leaf_key(item) for item in leaves]
    try:
        index = keys.index(key)
    except ValueError:
        return ""
    parts: list[str] = []
    if index > 0:
        parts.append(f"上节「{leaves[index - 1].get('title') or ''}」")
    if index < len(leaves) - 1:
        parts.append(f"下节「{leaves[index + 1].get('title') or ''}」")
    return "，".join(parts)


_COMMIT_LINE = re.compile(r"每|响应|SLA|承诺|巡检|备份|驻场|时限|到场|演练|备件|升级|恢复|切换|值守")
_RUNNING_SUMMARY_CAP = 150


# 摘要套话过滤：开篇过渡句不含事实要点，不得进 running_summary。
_SUMMARY_BOILERPLATE = re.compile(
    r"^(本项目旨在|本项目为|本项目面向|本节阐述|本节聚焦|针对本项目|针对本次|我司将|本项目需解决|本章|综上所述|为了更好地)"
)
# 事实要点行：含具体数字承诺或工具/机制/团队名词的行优先。
_SUMMARY_FACT_LINE = re.compile(r"\d|SLA|响应|巡检|备份|驻场|演练|恢复|切换|值守|工具|平台|机制|团队|分工|流程|演练")
_SUMMARY_STRIP_PREFIX = re.compile(r"^(本项目|我们|我司)(将|会|需|拟)?")


def _chapter_running_summary(group: list[dict], patches: dict[str, dict]) -> str:
    """一级章写完后提炼 ≤150 字的已承诺事实要点摘要，传给后续一级章保持全书口径一致。
    跳过开篇套话，优先含数字承诺/机制名词的紧凑事实行，跨节句级去重。"""
    bits: list[str] = []
    seen: set[str] = set()
    for heading in group:
        patch = patches.get(_leaf_key(heading)) or {}
        body = str(patch.get("body") or "")
        best = ""
        fallback = ""
        for line in body.splitlines():
            raw = line.strip()
            # ISSUE-069 T03：先拦表格行——lstrip 字符集含 | 会把行首管道吃掉，
            # 绕过 startswith("|") 跳过逻辑，表格碎片（含数字）反被优先选为章节摘要。
            if raw.startswith("|"):
                continue
            text = raw.lstrip("-*#> ").strip()
            if len(text) < 8 or text.startswith(("|", "#", "（", "【")):
                continue
            if re.match(r"^\d+(\.\d+)*\s*\S{0,10}$", text):
                continue
            if not _COMMIT_LINE.search(text):
                continue
            if _SUMMARY_BOILERPLATE.match(text):
                continue
            # 截到句读，保留紧凑要点
            cut = re.split(r"[。；;]", text)[0].strip()
            if len(cut) < 8:
                continue
            if not fallback:
                fallback = cut
            if _SUMMARY_FACT_LINE.search(cut) and re.search(r"\d", cut):
                best = cut
                break
        pick = best or fallback
        if pick and pick not in seen:
            seen.add(pick)
            bits.append(pick[:46])
        if len(bits) >= 3:
            break
    return "；".join(bits)[:_RUNNING_SUMMARY_CAP]


def select_section(headings: list[dict], section: str) -> list[dict]:
    """section 先按节键（任务编号）匹配，同名小节不会被一起重写；匹配不到再按标题。"""
    by_key = [item for item in headings if _leaf_key(item) == section]
    return by_key or [item for item in headings if item.get("title") == section]


def preamble(content: str, outline: dict) -> str:
    """第一个目录标题之前的引言；正文里还没有目录标题时返回空串。"""
    first = next(iter(outline.get("headings") or []), None)
    if not first:
        return ""
    marker = f"{first.get('number')} {first.get('title')}"
    lines = (content or "").splitlines()
    index = next((i for i, line in enumerate(lines) if normalize_heading_line(line) == normalize_heading_line(marker)), None)
    return "\n".join(lines[:index]).strip() if index else ""


def _assemble(outline: dict, bodies: dict[str, str], reviews: set[str]) -> str:
    lines: list[str] = []
    for heading in outline.get("headings") or []:
        lines.append(f"{heading['number']} {heading['title']}")
        key = _leaf_key(heading)
        if key and (heading.get("task_id") or heading.get("requirement_id")):
            body = bodies.get(key) or "待补"
            lines.append(body)
            if key in reviews and "需要核对" not in body.splitlines():
                lines.append("需要核对")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _merge_current_rag_audits(previous: list[dict], latest: list[dict], outline: dict) -> list[dict]:
    """Keep at most one audit per current outline leaf, including untouched sections."""
    leaves = list(_leaves(outline))
    current = {str(leaf.get("task_id") or _leaf_key(leaf)): leaf for leaf in leaves
               if leaf.get("task_id") or _leaf_key(leaf)}
    by_title = {}
    for key, leaf in current.items():
        title = str(leaf.get("title") or "")
        by_title[title] = key if title and title not in by_title else None
    merged = {}
    for item in [*(previous or []), *(latest or [])]:
        if not isinstance(item, dict):
            continue
        key = str(item.get("task_id") or item.get("section_key") or by_title.get(str(item.get("section") or "")) or "")
        if key in current:
            merged[key] = item
    return [merged[key] for key in current if key in merged]


def _apply_one(patch: dict, bodies: dict[str, str], failed: list[str], audits: list[dict]) -> None:
    if patch.get("cancelled"):
        if patch.get("audit"):
            audits.append(patch["audit"])
        return
    if patch.get("audit") is not None:
        audits.append(patch["audit"])
    if patch.get("skipped") or patch.get("failed"):
        if patch.get("failed"):
            failed.append(patch["title"])
            if not bodies.get(patch["key"]):
                bodies[patch["key"]] = patch["body"]
        else:
            if (patch.get("audit") or {}).get("skipped") == "no_requirement":
                failed.append(patch["title"])
            bodies[patch["key"]] = patch["body"]
    else:
        bodies[patch["key"]] = patch["body"]
    task = patch.get("task")
    if isinstance(task, dict) and patch.get("task_patch"):
        task.update(patch["task_patch"])


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _deviation_template_for_heading(workflow: dict, heading: dict) -> Any:
    template_id = str(heading.get("form_template_id") or "")
    rows = list((workflow or {}).get("form_requirements") or [])
    if not rows:
        nested = (workflow or {}).get("form_template_extract") or {}
        if isinstance(nested, dict):
            rows = list(nested.get("form_requirements") or [])
    for form in rows:
        if str(_form_obj(form, "template_id", "") or _form_obj(form, "id", "") or "") == template_id:
            return form
    for form in rows:
        if str(_form_obj(form, "genre", "") or "") == "deviation_table" and str(_form_obj(form, "target_volume", "technical") or "technical") in ("technical", "both"):
            return form
    return None


def render_deferred_deviation_sections(workflow: dict, content: str, outline: dict, *, model: Any = None, target_keys: set[str] | None = None) -> tuple[dict[str, str], list[dict]]:
    """偏离表节绕过自由写作；deviation_renderer 未合入时自动回退既有 markdown_table。"""
    try:
        from icg.domain.deviation_renderer import render_deviation_section_markdown, template_from_legacy_sample
    except ImportError:
        render_deviation_section_markdown = None
        template_from_legacy_sample = None
    rendered: dict[str, str] = {}
    audits: list[dict] = []
    samples = find_samples(workflow)
    for heading in _leaves(outline):
        if str(heading.get("rendering_genre") or "narrative") != "deviation_table":
            continue
        key = _leaf_key(heading)
        if target_keys is not None and key not in target_keys:
            continue
        template = _deviation_template_for_heading(workflow, heading)
        if template is None and samples:
            template = template_from_legacy_sample(samples[0]) if template_from_legacy_sample is not None else samples[0]
        mode = "deterministic"
        try:
            if render_deviation_section_markdown is not None:
                if template is None:
                    template = {
                        "template_id": str(heading.get("form_template_id") or ""),
                        "title": str(heading.get("title") or "技术偏离表"),
                        "columns": [],
                    }
                body = render_deviation_section_markdown(workflow, content, template, model=model)
            else:
                mode = "legacy_markdown_table"
                sample = next(
                    (item for item in samples if str(item.get("template_id") or "") == str(heading.get("form_template_id") or "")),
                    samples[0] if samples else None,
                )
                body = markdown_table(sample, workflow, content=content, model=model) if sample else ""
        except Exception as exc:
            body = ""
            from icg.infra.safe_diagnostics import safe_exception
            audits.append({"section": str(heading.get("title") or ""), "task_id": heading.get("task_id"), "deviation_render_error": safe_exception(exc)[:160]})
        if not str(body or "").strip():
            body = "[待人工补充：偏离表模板列结构未能识别，请按招标文件样表人工编制]"
        rendered[key] = body
        audits.append({
            "section": str(heading.get("title") or ""), "task_id": heading.get("task_id"),
            "deviation_renderer": mode, "form_template_id": str(heading.get("form_template_id") or ""),
        })
    return rendered, audits



def _retrieve_one(heading: dict, rows: dict, tasks: dict, model: Any, workflow: dict, knowledge_base: Any,
                  company_id: str, plan_ctx: dict | None = None) -> dict:
    """纯检索准备：可后台预取；不写 workflow、不发事件、不消费用量账本。"""
    from icg.domain.technical_rag import retrieve_raw_for_section, section_query
    key = _leaf_key(heading)
    title = heading.get("title") or ""
    task = tasks.get(heading.get("task_id") or "") if heading.get("task_id") else None
    req_ids = list(heading.get("requirement_ids") or [])
    if not req_ids and heading.get("requirement_id"):
        req_ids = [heading["requirement_id"]]
    if task:
        req_ids = list(task.get("requirement_ids") or req_ids)
    req_rows = [rows[rid] for rid in req_ids if rid in rows]
    primary = req_rows[0] if req_rows else rows.get(heading.get("requirement_id"))
    genre = str(heading.get("rendering_genre") or (task or {}).get("rendering_genre") or "narrative")
    if primary is None and genre == "commitment_letter":
        # 承诺函是形式模板驱动的写作节，常不挂普通技术条款；为它构造合成主行，
        # 让同一套检索、Prompt、Evidence Gate 与失败审计链路照常运行，绝不误报“未挂接”。
        template_id = str(heading.get("form_template_id") or (task or {}).get("form_template_id") or "")
        form_rows = list((workflow or {}).get("form_requirements") or [])
        if not form_rows:
            nested = (workflow or {}).get("form_template_extract") or {}
            if isinstance(nested, dict):
                form_rows = list(nested.get("form_requirements") or [])
        form = next(
            (item for item in form_rows
             if str(_form_obj(item, "template_id", "") or _form_obj(item, "id", "") or "") == template_id),
            None,
        ) or next((item for item in form_rows if str(_form_obj(item, "genre", "") or "") == "commitment_letter"), None)
        mandates = [str(item) for item in (_form_obj(form, "body_mandates", []) or []) if str(item or "").strip()]
        summary = "；".join(mandates[:4]) or str(_form_obj(form, "title", "") or title)
        primary = {
            "id": "form:" + (template_id or key),
            "text": summary,
            "extracted_summary": summary,
            "response_type": "comply",
            "synthetic_form_row": True,
        }
    scoring_item_id = str(heading.get("scoring_item_id") or (task or {}).get("scoring_item_id") or "")
    if primary is None and scoring_item_id:
        evidence_parts: list[str] = []
        for value in [
            *((task or {}).get("response_points") or []),
            *(heading.get("required_phrases") or (task or {}).get("required_phrases") or []),
        ]:
            text = str(value or "").strip()
            if text and text not in evidence_parts:
                evidence_parts.append(text)
        summary = "；".join(evidence_parts[:5]) or str(title or scoring_item_id)
        primary = {
            "id": "scoring:" + scoring_item_id,
            "text": summary,
            "extracted_summary": summary,
            "score_item": str(title or scoring_item_id),
            "response_type": "comply",
            "synthetic_scoring_row": True,
        }
    if primary is None:
        return {
            "key": key, "title": title, "heading": heading, "task": task, "req_rows": req_rows,
            "primary": None, "chunks": [], "audit": {"section": title, "task_id": key, "skipped": "no_requirement"},
        }
    ctx = plan_ctx or {}
    section_points = list((task or {}).get("response_points") or [])
    scope_points = [str(r.get("text") or r.get("extracted_summary") or "") for r in req_rows]
    query = section_query(title, points=section_points)
    # 预取线程不得回写 workflow。浅拷贝已足够隔离 tender_index / fact_prefill_audit 等顶层懒加载写；
    # 已存在的审计嵌套对象单独复制，避免后台线程与主线程共用可变 dict。
    import copy
    retrieval_workflow = dict(workflow or {})
    if isinstance(retrieval_workflow.get("fact_prefill_audit"), dict):
        retrieval_workflow["fact_prefill_audit"] = copy.deepcopy(retrieval_workflow["fact_prefill_audit"])
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    from icg.domain.technical_blueprint import THEMES
    sheet = prompt_fact_sheet_json(retrieval_workflow)
    tech_stack = [part.strip() for part in re.split(r"[,，、;；/]+", str(sheet.get("tech_route") or "")) if part.strip()][:2]
    blueprint_entry = (((workflow or {}).get("writing_blueprints") or {}).get(key) or ((workflow or {}).get("document_blueprint") or {}).get("sections", {}).get(key) or {})
    theme_labels = [str((THEMES.get(theme) or {}).get("label") or theme) for theme in blueprint_entry.get("owned_themes") or []]
    chunks, rag_audit = retrieve_raw_for_section(
        knowledge_base, company_id, query, retrieval_workflow,
        breadcrumb=ctx.get("path") or "", points=section_points, model=model,
        section_key=key, tech_stack=tech_stack, themes=theme_labels,
        section_title=title, scope_points=scope_points,
    )
    rag_audit["section"] = title
    rag_audit["task_id"] = heading.get("task_id")
    rag_audit["requirement_ids"] = req_ids
    rag_audit["stage"] = "retrieve"
    return {
        "key": key, "title": title, "heading": heading, "task": task, "req_rows": req_rows,
        "primary": primary, "chunks": chunks, "audit": rag_audit, "query": query,
    }


def _draft_one(heading: dict, rows: dict, tasks: dict, model: Any, workflow: dict, knowledge_base: Any,
               company_id: str, emit: Callable[[dict], None] | None, cancel: Any,
               plan_ctx: dict | None = None, retrieved: dict | None = None, materials: str = "") -> dict:
    """写一节。只返回这一节的正文和任务补丁，不改共享的 bodies。"""
    from icg.domain.technical_rag import knowledge_prompt_block, rag_summary, retrieve_for_section, section_query
    from icg.infra.openai_model import ModelCancelled

    key = _leaf_key(heading)
    title = heading.get("title") or ""
    if str(heading.get("rendering_genre") or (tasks.get(str(heading.get("task_id") or "")) or {}).get("rendering_genre") or "narrative") == "deviation_table":
        return {
            "key": key, "title": title, "body": "", "skipped": True,
            "audit": {"section": title, "task_id": heading.get("task_id"), "skipped": "deviation_deferred"},
        }
    if emit is not None and _cancelled(cancel):
        emit({"event": "section.cancelled", "section_id": key})
        return {"key": key, "title": title, "cancelled": True}
    if retrieved is None:
        retrieved = _retrieve_one(heading, rows, tasks, model, workflow, knowledge_base, company_id, plan_ctx)
    key = str(retrieved.get("key") or key)
    title = str(retrieved.get("title") or title)
    heading = retrieved.get("heading") or heading
    task = retrieved.get("task")
    req_ids = list((retrieved.get("audit") or {}).get("requirement_ids") or [])
    req_rows = list(retrieved.get("req_rows") or [])
    primary = retrieved.get("primary")
    if primary is None:
        body = "待补\n【待确认】本节未挂接招标要求。"
        if emit is not None:
            emit({"event": "section.started", "section_id": key, "title": title})
            emit({"event": "section.failed", "section_id": key, "message": "本节未挂接招标要求"})
        return {
            "key": key, "title": title, "body": body, "skipped": True,
            "task": task, "task_patch": {"generation_status": "skipped", "failure_reason": "no_requirement"},
            "audit": dict(retrieved.get("audit") or {"section": title, "task_id": key, "skipped": "no_requirement"}),
        }
    if emit is not None:
        emit({"event": "section.started", "section_id": key, "title": title})
    def patch_task(change: dict | None) -> None:
        if emit is not None and task is not None and change:
            emit({"event": "task.patched", "task_id": heading["task_id"], "section_title": title, **change})

    def response_type_map() -> dict[str, str]:
        return {
            str(row["id"]): str(row["response_type"])
            for row in req_rows
            if row.get("id") and row.get("response_type")
        }

    patch_task({"generation_status": "generating", "stage": "retrieve"})
    ctx = plan_ctx or {}
    chunks = list(retrieved.get("chunks") or [])
    rag_audit = dict(retrieved.get("audit") or {})
    if isinstance(workflow, dict):
        from icg.domain.technical_rag_consume import record_usage, select_for_prompt
        blueprint_for_key = dict(((workflow.get("document_blueprint") or {}).get("sections") or {}).get(key)
                                 or (workflow.get("writing_blueprints") or {}).get(key) or {})
        blueprint_for_key["title"] = title
        blueprint_for_key["path"] = ctx.get("path") or ""
        blueprint_for_key["own_points"] = [*list((task or {}).get("response_points") or []),
                                            *(str(r.get("text") or r.get("extracted_summary") or "") for r in req_rows)]
        usage = workflow.setdefault("rag_usage_ledger", {"version": 1, "chunks": {}})
        from icg.domain.industry_profile import project_profile
        profile = project_profile(workflow)
        selected_chunks, injected_audit = select_for_prompt(
            chunks, section_key=key, entry=blueprint_for_key, usage=usage, workflow=workflow,
            industry_profile=profile,
        )
        chunks = [item for kind in ("tender", "materials", "history") for item in selected_chunks.get(kind) or []]
        workflow["rag_usage_ledger"] = record_usage(usage, key, selected_chunks)
        workflow["rag_injection_usage"] = workflow["rag_usage_ledger"]
        rag_audit["injected_counts"] = {kind: len(selected_chunks.get(kind) or []) for kind in ("tender", "materials", "history")}
        rag_audit["injected"] = injected_audit
    if _cancelled(cancel):
        if emit is not None:
            emit({"event": "section.cancelled", "section_id": key})
        return {"key": key, "title": title, "cancelled": True, "audit": rag_audit}

    from icg.domain.technical_section_stages import forbid_silent_deviate_only

    patch_task({"stage": "deviate", "response_types": response_type_map()})
    forbid_silent_deviate_only("write_section")

    foreign_names = history_foreign_names(chunks, workflow)
    # 合并检索侧在运行时脱敏前检测到的外项目专名（content-only 专名脱敏后在本体检测中不可见），
    # 保证生成正文遮罩名单完整，杜绝跨项目串扰漏网。
    for raw_name in rag_audit.get("foreign_names") or []:
        if raw_name and raw_name not in foreign_names:
            foreign_names.append(raw_name)
    foreign_names.sort(key=len, reverse=True)
    if foreign_names and isinstance(workflow, dict):
        collected = workflow.setdefault("foreign_entity_names", [])
        for name in foreign_names:
            if name not in collected:
                collected.append(name)
    knowledge_blocks: dict[str, str] | None = None
    handle_map: dict[str, dict[str, str]] = {}
    if isinstance(workflow, dict) and workflow.get("rag_usage_ledger"):
        from icg.domain.technical_rag_consume import render_knowledge_blocks_with_handles
        grouped = {"tender": [], "materials": [], "history": []}
        from icg.domain.writing_knowledge_prompt import retrieved_chunk_dataset_kind
        for item in chunks:
            grouped.setdefault(retrieved_chunk_dataset_kind(item), []).append(item)
        knowledge_blocks, handle_map = render_knowledge_blocks_with_handles(grouped, workflow)
        if handle_map:
            rag_audit["handles"] = handle_map
        knowledge = "\n\n".join(knowledge_blocks.get(kind, "") for kind in ("tender", "materials", "history") if knowledge_blocks.get(kind)).strip()
    else:
        knowledge = knowledge_prompt_block(chunks, workflow)

    patch_task({"stage": "write_section", "response_types": response_type_map()})

    def on_delta(piece: str) -> None:
        _stop_if_cancelled(cancel)
        if emit is not None:
            emit({"event": "section.delta", "section_id": key, "text": piece})

    try:
        body = produce_section(
            title, primary, model, knowledge=knowledge, task=task, requirements=req_rows,
            workflow=workflow, on_delta=on_delta if emit is not None else None,
            cancel=cancel if emit is not None else None, foreign_names=foreign_names,
            path=ctx.get("path") or "", neighbors=ctx.get("neighbors") or "",
            running_summary=ctx.get("running_summary") or "",
            # normalize_written_markdown 的章级修正只收非点号章号（点号叶子节交给
            # renumber_embedded_subheadings 按节全号重编，避免叶子内嵌三级号被塌缩成两级）。
            chapter_number=(str(heading.get("number") or "") if "." not in str(heading.get("number") or "") else ""),
            section_number=str(heading.get("number") or ""),
            memory_block=ctx.get("memory_block") or "", knowledge_blocks=knowledge_blocks,
            materials=materials,
        )
    except ModelCancelled:
        if emit is not None:
            emit({"event": "section.cancelled", "section_id": key})
        return {"key": key, "title": title, "cancelled": True, "audit": rag_audit}
    except Exception as exc:
        transport = is_model_infra_failure(exc)
        if emit is not None:
            emit({"event": "section.failed", "section_id": key, "message": "本节生成失败",
                  "transport_error": transport})
        fallback = (
            f"[待人工补充：本节正文]「{title}」自动生成失败，请按下列要求人工补写。\n"
            + "\n".join(f"- {row.get('extracted_summary') or row.get('text') or ''}" for row in req_rows[:8])
        )
        failure_note = ("模型服务连接中断或不可用，请检查模型服务状态后重试。" if transport
                        else "模型生成失败，可单节重试。")
        task_patch = {
            "generation_status": "failed", "response_status": "gap", "rag": rag_summary(rag_audit, searched_at=_now_iso()),
            "failure_reason": failure_note,
        } if task is not None else None
        patch_task(task_patch)
        return {
            "key": key, "title": title, "failed": True, "body": fallback, "audit": rag_audit,
            "task": task, "task_patch": task_patch, "transport_error": transport,
        }
    budget = ((workflow or {}).get("_prompt_budgets") or {}).get(str((task or {}).get("task_id") or key) or title)
    if isinstance(budget, dict):
        consumed = budget.get("consumed_handles") or {}
        actual = {label: dict(item, **(consumed.get(label) or {"status": "not_rendered", "retained_chars": 0}))
                  for label, item in handle_map.items()}
        rag_audit["consumed_handles"] = actual
        rendered = {label: item for label, item in actual.items() if item["retained_chars"] > 0}
        rag_audit["prompt_consumed_counts"] = {"history": sum(item["kind"] == "history" for item in rendered.values()),
                                                 "materials": sum(item["kind"] != "history" for item in rendered.values())}
        handle_map = rendered
        # Correct the cooldown ledger: a budget-dropped slice was not actually used.
        if isinstance(workflow, dict) and "selected_chunks" in locals():
            rendered_ids = {item["source_id"] for item in rendered.values()}
            actual_selected = {kind: ([c for c in values if str(c.get("chunk_id") or c.get("id") or "") in rendered_ids]
                                     if kind != "tender" else values)
                               for kind, values in selected_chunks.items()}
            workflow["rag_usage_ledger"] = record_usage(usage, key, actual_selected)
            workflow["rag_injection_usage"] = workflow["rag_usage_ledger"]
    if handle_map or isinstance(budget, dict):
        body = relink_handles(body, handle_map)
    # ISSUE-079：独立后置去痕器（humanizer pass）——消除模板拼贴重复、中文叠词病句、
    # 星号冒号引导小标题、AI 起承废句与悬空占位；只删机械痕迹，绝不篡改 SLA 数值、
    # 技术栈版本号与表格结构。
    try:
        from icg.domain.text_humanizer import humanize_text
        body = humanize_text(body)
    except Exception:
        pass
    body, final_admission = _admit_generated_facts(body, req_rows, workflow, materials)
    if final_admission and isinstance(task, dict):
        persisted = task.setdefault("evidence_gate", {}).setdefault("fact_admission", [])
        for finding in final_admission:
            identity = tuple(finding.get(field) for field in ("semantic", "excerpt", "sentence", "requirement_id"))
            if not any(identity == tuple(item.get(field) for field in ("semantic", "excerpt", "sentence", "requirement_id")) and finding.get("span") == item.get("span")
                       for item in persisted):
                persisted.append(finding)
    budget = ((workflow or {}).get("_prompt_budgets") or {}).get(str((task or {}).get("task_id") or key) or title)
    if isinstance(budget, dict):
        rag_audit["prompt_budget"] = dict(budget)
    if emit is not None:
        emit({"event": "section.done", "section_id": key, "text": body})
    counts = rag_audit.get("prompt_consumed_counts", rag_audit.get("injected_counts")) or {}
    company_hits = int(counts.get("history") or 0) + int(counts.get("materials") or 0)
    task_patch = {
        "generation_status": "generated",
        "response_status": "generated" if company_hits and not ((task or {}).get("evidence_gate") or {}).get("fact_admission") else "needs_confirm",
        "rag": rag_summary(rag_audit, searched_at=_now_iso()), "failure_reason": "",
        "confirmed_by": None, "confirmed_at": None,
    } if task is not None else None
    patch_task(task_patch)
    return {"key": key, "title": title, "body": body, "audit": rag_audit, "task": task, "task_patch": task_patch}


def rebuild_volume_writing_ledger(workflow: dict, content: str, outline: dict, *, before_index: int | None = None, ordered_spans: dict[str, tuple[int, int, int]] | None = None) -> dict:
    """按当前已提交章节正文实时重建写作账本，避免沿用已被人工删改的旧承诺/旧表记录。"""
    ledger = build_volume_writing_ledger(workflow)
    ledger["established"] = {}
    ledger["table_topics"] = []
    ledger["sections"] = {}
    markers = outline_heading_markers(outline)
    for index, item in enumerate(_leaves(outline)):
        if before_index is not None and index >= before_index:
            break
        body = (_ordered_section_body(content, item, ordered_spans) if ordered_spans is not None
                else section_body(content, item.get("number") or "", item.get("title") or "", markers))
        if len(str(body or "").strip()) >= 20:
            update_volume_writing_ledger(ledger, item.get("title") or "", body)
    return ledger


def _loop_quote(text: str) -> str:
    quote = str(text or "").strip()
    return quote if len(quote) <= 80 else quote[:80] + "…"


def _constraint_loop_findings(workflow: dict) -> list[dict]:
    """把本次整卷约束检查的缺口变成人工队列事实；卷级问题不伪造段落位置。"""
    import hashlib

    check = workflow.get("constraint_check") or {}
    if not isinstance(check, dict) or check.get("status") in (None, "", "passed"):
        return []
    findings: list[dict] = []

    def add(code: str, text: str, message: str, suggestion: str, detail: str = "") -> None:
        line = str(text or "").strip()
        if not line:
            return
        digest = hashlib.sha1(f"{code}|{line}|{detail}".encode("utf-8")).hexdigest()[:12]
        findings.append({
            "fingerprint": f"R31|{code}|V{digest}",
            "code": code, "rule": "R31", "source": "rule", "level": "blocker", "severity": "high",
            "paragraph_index": None, "quote": _loop_quote(line), "message": message, "suggestion": suggestion,
            "route": "direct_human", "human_reason": "STAR_OR_DISQUALIFY", "tokens": [],
            "first_round": 1, "last_round": 1, "fix_count": 0,
        })

    for item in check.get("missing") or []:
        line = str(item.get("text") or "")
        unaddressed = str(item.get("reason") or "") == "unaddressed"
        add(
            "TECH_CONSTRAINT_UNADDRESSED" if unaddressed else "TECH_CONSTRAINT_VIOLATION",
            line,
            "技术废标红线未在整卷正文中形成实质响应" if unaddressed else "正文表述否定、放宽或未实质满足技术废标红线",
            "补充实质响应并复核导出前约束检查。",
            str(item.get("section") or ""),
        )
    for item in check.get("conflicts") or []:
        line = str(item.get("text") or "")
        values = "、".join(str(value) for value in item.get("values") or [])
        add(
            "TECH_CONSTRAINT_CONFLICT", line,
            "同一技术废标红线在不同章节出现互相矛盾的承诺",
            "统一各章节承诺口径后再确认。",
            values,
        )
    return findings


def _relocate_inherited_finding(chapter: Any, issue: dict, finding: dict, previous_loop: dict) -> dict:
    """整卷重生成后只按段落键/唯一摘录重定位；旧行号绝不直接套到新正文。"""
    from icg.domain.chapter_issues import _blocks, locate

    old_index = finding.get("paragraph_index") if isinstance(finding.get("paragraph_index"), int) else None
    prior_basis = issue.get("location_basis") or {}
    basis = {
        "original_paragraph_index": prior_basis.get("original_paragraph_index", old_index),
        "original_paragraph_key": prior_basis.get("original_paragraph_key") or issue.get("paragraph_key") or "",
        "original_quote": prior_basis.get("original_quote") or issue.get("quote") or "",
        "original_loop_no": prior_basis.get("original_loop_no") or issue.get("loop_no") or previous_loop.get("loop_no") or 0,
        "original_checked_revision": prior_basis.get("original_checked_revision") or previous_loop.get("checked_revision") or 0,
        "original_result_revision": prior_basis.get("original_result_revision") or previous_loop.get("result_revision") or 0,
    }
    try:
        blocks = _blocks(chapter)
    except Exception:
        blocks = []
    quote = issue.get("quote") or basis.get("original_quote") or ""
    current_key = issue.get("paragraph_key") or ""
    original_key = basis.get("original_paragraph_key") or ""

    def attempt(key: str) -> tuple[Any, str]:
        try:
            return locate(blocks, key=key or None, quote=quote, line=None, line_trusted=False)
        except Exception:
            return None, "none"

    block, how = attempt(current_key or original_key)
    if not block and current_key and original_key and current_key != original_key:
        block, how = attempt(original_key)
    if block:
        finding["paragraph_index"] = block.get("line_start")
        finding["location_status"] = "relocated"
        basis["method"] = how
        basis["relocated_paragraph_index"] = block.get("line_start")
        basis["relocated_paragraph_key"] = block.get("key") or ""
    else:
        finding["paragraph_index"] = None
        finding["location_status"] = "needs_review"
        basis["method"] = "none"
        note = "整卷重生成后未能定位原段落，待复查"
        if note not in str(finding.get("message") or ""):
            finding["message"] = f"{finding.get('message') or '整卷重新生成前已存在的人工处理问题'}（{note}）"
        finding["suggestion"] = "请人工核对原问题是否仍存在于新正文，不要按旧行号处理。"
    finding["location_basis"] = basis
    return finding


def _record_volume_loop(state: Any, project_id: str, workflow: dict, chapter: Any, actor_id: str = "") -> dict | None:
    """整卷生成完成后登记章节循环事实。

    这里不重跑自动修正循环，也不把生成前已存在的人工问题伪装成已解决；
    既有未闭环问题以原指纹重新带入本次记录，问题处理审计保持连续。
    本次约束检查仍存在的技术红线缺口一并进入队列，禁止把带缺口生成记为全部解决。
    """
    if not str(getattr(chapter, "content", "") or "").strip():
        return None
    from icg.domain.chapter_loop import OPEN_STATUSES, STOP_REASONS, queue_store, record_loop
    from icg.domain.domain import iso_time
    import time

    store = queue_store(workflow)
    previous_loop = (store.get("loops") or {}).get(chapter.id) or {}
    open_issues = [
        issue for issue in (store.get("issues") or {}).values()
        if issue.get("chapter_id") == chapter.id and issue.get("status") in OPEN_STATUSES
    ]
    finding_keys = (
        "code", "rule", "source", "level", "severity", "paragraph_index", "quote", "message",
        "suggestion", "route", "human_reason", "tokens", "first_round", "last_round", "fix_count",
    )
    by_fingerprint: dict[str, dict] = {}
    for issue in open_issues:
        # R31 约束缺口是本次检查结果的事实投影，不能像普通人工问题一样无条件继承；
        # 否则缺口修复后仍被旧队列身份再次带入，永远不可能 resolved。当前检查仍命中时
        # 由 _constraint_loop_findings 以同指纹重新加入，审计连续性不变。
        if str(issue.get("rule") or "") == "R31" or str(issue.get("code") or "").startswith("TECH_CONSTRAINT_"):
            continue
        finding = {key: issue.get(key) for key in finding_keys}
        finding.update({
            "fingerprint": issue.get("fingerprint") or "",
            "code": finding.get("code") or "EXISTING_HUMAN_ISSUE",
            "rule": finding.get("rule") or "R15",
            "source": finding.get("source") or "rule",
            "level": finding.get("level") or "warning",
            "severity": finding.get("severity") or ("high" if finding.get("level") == "blocker" else "medium"),
            "paragraph_index": finding.get("paragraph_index") if isinstance(finding.get("paragraph_index"), int) else None,
            "quote": finding.get("quote") or "",
            "message": finding.get("message") or "整卷重新生成前已存在的人工处理问题",
            "suggestion": finding.get("suggestion") or "请按原问题记录继续处理。",
            "route": finding.get("route") or "direct_human",
            "human_reason": finding.get("human_reason") or "LOOP_STOPPED",
            "tokens": list(finding.get("tokens") or []),
            "first_round": int(finding.get("first_round") or 1),
            "last_round": int(finding.get("last_round") or 1),
            "fix_count": int(finding.get("fix_count") or 0),
        })
        if finding["fingerprint"]:
            by_fingerprint[finding["fingerprint"]] = _relocate_inherited_finding(chapter, issue, finding, previous_loop)
    for finding in _constraint_loop_findings(workflow):
        by_fingerprint.setdefault(finding["fingerprint"], finding)
    findings = list(by_fingerprint.values())
    stop_reason = "NEED_HUMAN" if findings else "ALL_RESOLVED"
    outcome = {
        "issues": findings,
        "rounds": [],
        "max_rounds": 0,
        "stop_reason": stop_reason,
        "stop_reason_label": STOP_REASONS[stop_reason],
        "rolled_back": False,
    }
    ordered = workflow.get("chapter_order") or [item.id for item in state.chapters.values() if getattr(item, "project_id", project_id) == project_id]
    chapter_number = ordered.index(chapter.id) + 1 if chapter.id in ordered else 1
    return record_loop(
        workflow,
        chapter,
        chapter_number,
        outcome,
        actor_id=actor_id or ((workflow.get("writing_plan") or {}).get("confirmed_by") or "system"),
        now_iso=iso_time(time.time()),
        checked_revision=int(getattr(chapter, "revision", 0) or 0),
        kind="technical_volume",
        meta={"task": "technical_volume", "task_label": "技术分册整卷生成", "fixer": "不改动正文"},
    )


def write_volume(state: Any, project_id: str, workflow: dict, section: str | None, model: Any,
                 *, knowledge_base: Any = None, on_event: Callable[[dict], None] | None = None,
                 cancel: Any = None, retry_failed: bool = False, sections: list[str] | None = None,
                 actor_id: str = "") -> dict:
    """按确认目录任务叶子写正文。目录顺序不改。失败的节保留原正文。先检索本标，公司库只作可引用证据，并记审计。
    on_event 收到节流事件。多节同时生成时，进行中的模型调用不超过章内并发上限（ICG_SECTION_CONCURRENCY，默认 2）。
    cancel 置位后，还没写完的节保留原正文。"""
    assert_ready(state, project_id, workflow)
    outline = workflow["technical_outline"]
    chapter = state.chapters.get(outline.get("chapter_id") or "")
    if chapter is None:
        raise DomainError(404, "NOT_FOUND", "没有服务方案这一章。")
    company_id = getattr(state.projects.get(project_id), "company_id", "") or ""
    rows = {row.get("id"): row for row in _clauses(workflow)}
    tasks = workflow.get("response_tasks") or {}
    headings = _leaves(outline)
    if section:
        headings = select_section(headings, section)
        if not headings:
            raise DomainError(404, "NOT_FOUND", "没有这一节。")
    elif sections:
        wanted = {str(item or "").strip() for item in sections if str(item or "").strip()}
        headings = [
            item for item in headings
            if str(item.get("task_id") or "") in wanted or _leaf_key(item) in wanted or str(item.get("title") or "") in wanted
        ]
        if not headings:
            raise DomainError(404, "NOT_FOUND", "没有找到指定的小节。")
    if retry_failed and not section:
        # 只重试失败章节：已成功生成的节保持原样，不重跑、不重复消耗模型配额。
        headings = [
            item for item in headings
            if ((tasks.get(item.get("task_id") or "") or {}).get("generation_status") == "failed")
        ]
        if not headings:
            raise DomainError(409, "NO_FAILED_SECTIONS", "没有失败章节需要重试。")
    current = chapter.content or ""
    scoped = bool(section or sections or retry_failed)
    ordered_spans = ordered_outline_spans(current, outline) if scoped and current.strip() else None
    # 写前自动冻结承诺账本；人工事实表修改由账本构建逻辑优先采用。
    from icg.domain.commitment_ledger import freeze_commitment_ledger, ledger_entries
    # 终修 #4：企业资料视图（矩阵已绑定证据 + 拟派人员 + 适用公司证书/产品材料），
    # 生成期 Evidence Gate 与检查/定稿/导出使用完全一致的资料口径。
    try:
        from icg.domain.evidence_gate import enterprise_materials_view
        gate_materials = enterprise_materials_view(state, project_id, workflow)
    except Exception:
        gate_materials = ""
    freeze_commitment_ledger(workflow, materials=gate_materials)
    # 写作规划卡：按确认目录全量确定性重算。主责表格分配依赖同章兄弟节，
    # 因此不能沿用早期按单节独立推断的旧卡，否则会把“每节必写表”的矛盾指令继续传给模型。
    all_outline_leaves = _leaves(outline)
    blueprints = dict(workflow.get("writing_blueprints") or {})
    blueprints.update(build_volume_blueprints(all_outline_leaves, rows, tasks, ledger_entries(workflow), workflow=workflow))
    from icg.domain.technical_blueprint import build_document_blueprint
    document_blueprint = build_document_blueprint(all_outline_leaves, rows, tasks, workflow=workflow)
    for section_key, card in blueprints.items():
        target = (document_blueprint.get("sections") or {}).get(section_key)
        if isinstance(target, dict):
            target["owned_commitments"] = list(card.get("owned_commitments") or [])
            target["referenced_commitments"] = list(card.get("referenced_commitments") or [])
    workflow["document_blueprint"] = document_blueprint
    workflow["writing_blueprints"] = blueprints
    markers = outline_heading_markers(outline)
    bodies = {
        _leaf_key(item): (_ordered_section_body(current, item, ordered_spans) if ordered_spans is not None
                          else section_body(current, item.get("number") or "", item.get("title") or "", markers))
        for item in _leaves(outline)
    }
    original_bodies = dict(bodies)
    failed: list[str] = []
    audits: list[dict] = []
    emit_lock = threading.Lock()

    def emit(event: dict) -> None:
        if on_event is None:
            return
        with emit_lock:
            on_event(event)

    # 断连熔断（ISSUE-063）：模型服务宕机时每节各自重试只会把任务拖成十几分钟空转。
    # 连续 transport 失败达到上限即开路：剩余节不再发起模型调用，直接如实记失败，
    # 事件流下发明确原因，前端可提示用户检查模型服务后单节/整卷重试。
    circuit_limit = int(os.environ.get("ICG_SECTION_CIRCUIT_LIMIT") or 3)
    breaker = {"consecutive": 0, "open": False, "announced": False, "lock": threading.Lock()}

    def breaker_note(patch: dict) -> None:
        """按节结果推进熔断计数；transport 失败连续累计，任何非传输结果归零。"""
        if patch.get("cancelled"):
            return
        with breaker["lock"]:
            if patch.get("transport_error"):
                breaker["consecutive"] += 1
                if breaker["consecutive"] >= circuit_limit and not breaker["open"]:
                    breaker["open"] = True
                    if not breaker["announced"]:
                        breaker["announced"] = True
                        emit({
                            "event": "volume.circuit_open",
                            "message": f"连续 {breaker['consecutive']} 节模型连接失败，判定模型服务中断或不可用；剩余章节不再重试，请检查模型服务状态后重新生成失败章节。",
                        })
            elif patch.get("body") and not patch.get("failed"):
                breaker["consecutive"] = 0

    def breaker_open() -> bool:
        with breaker["lock"]:
            return bool(breaker["open"])

    def circuit_skip(heading: dict) -> dict:
        """熔断开路后的节：不发模型调用，直接产出诚实失败占位。"""
        key = _leaf_key(heading)
        title = heading.get("title") or ""
        req_ids = list(heading.get("requirement_ids") or [])
        task = tasks.get(heading.get("task_id") or "") if heading.get("task_id") else None
        rows_for_fallback = [rows[rid] for rid in req_ids if rid in rows]
        fallback = (
            f"[待人工补充：本节正文]「{title}」自动生成失败，请按下列要求人工补写。\n"
            + "\n".join(f"- {row.get('extracted_summary') or row.get('text') or ''}" for row in rows_for_fallback[:8])
        )
        emit({"event": "section.failed", "section_id": key,
              "message": "模型服务连接中断或不可用，请检查模型服务状态后重试。", "transport_error": True})
        task_patch = {
            "generation_status": "failed", "response_status": "gap",
            "failure_reason": "模型服务连接中断或不可用，请检查模型服务状态后重试。",
        } if task is not None else None
        if task_patch and emit is not None and heading.get("task_id"):
            emit({"event": "task.patched", "task_id": heading["task_id"], "section_title": title, **task_patch})
        return {
            "key": key, "title": title, "failed": True, "body": fallback,
            "audit": {"section": title, "task_id": heading.get("task_id"), "skipped": "circuit_open"},
            "task": task, "task_patch": task_patch, "transport_error": True,
        }

    write_mode = os.environ.get("ICG_VOLUME_WRITE_MODE", "sequential").strip().lower() or "sequential"
    target_keys = {_leaf_key(item) for item in headings}
    from icg.domain.technical_blueprint import build_memories_from_content, extract_section_memory, render_memory_block
    from icg.domain.technical_rag_consume import usage_without
    if section or sections or retry_failed:
        workflow["rag_usage_ledger"] = usage_without(workflow.get("rag_usage_ledger"), target_keys)
        memories = build_memories_from_content(current, outline, target_keys)
    else:
        workflow["rag_usage_ledger"] = {"version": 1, "chunks": {}}
        memories = {}
    workflow["rag_injection_usage"] = workflow["rag_usage_ledger"]
    workflow["chapter_memory"] = memories
    # 懒加载副作用在主线程先完成：事实预填审计与本标索引属于写卷输入准备；
    # 后续后台预取只读浅拷贝，绝不把检索线程变成隐藏写线程。
    if isinstance(workflow, dict):
        from icg.domain.technical_fact_sheet import build_global_fact_sheet
        from icg.domain.technical_tender_index import build_local_index
        build_global_fact_sheet(state, project_id, workflow)
        if not isinstance(workflow.get("tender_index"), dict):
            build_local_index(workflow)

    if on_event is not None and headings:
        emit({
            "event": "sections.fanout",
            "concurrency": 1 if write_mode != "parallel" else _stream_concurrency(),
            "section_ids": [_leaf_key(item) for item in headings],
        })

    all_leaves = _leaves(outline)
    target_index = {_leaf_key(item): index for index, item in enumerate(headings)}
    prefetch_pool = ThreadPoolExecutor(max_workers=1) if write_mode != "parallel" and headings else None
    prefetch_futures: dict[str, Any] = {}

    def schedule_prefetch(index: int) -> None:
        """只预取原始检索结果；消费、记账、事件和写作全部留在主线程。"""
        if prefetch_pool is None or index >= len(headings) or breaker_open() or _cancelled(cancel):
            return
        item = headings[index]
        key = _leaf_key(item)
        if key in prefetch_futures or str(item.get("rendering_genre") or "narrative") == "deviation_table":
            return
        ctx = {"path": _breadcrumb(item, outline)}
        prefetch_futures[key] = prefetch_pool.submit(
            _retrieve_one, item, rows, tasks, model, workflow, knowledge_base, company_id, ctx,
        )

    def draft(heading: dict, plan_ctx: dict | None = None) -> dict:
        if breaker_open():
            return circuit_skip(heading)
        key = _leaf_key(heading)
        retrieved = None
        future = prefetch_futures.pop(key, None)
        if future is not None:
            retrieved = future.result()
        # 当前节检索一到手就排队下一节纯检索；后续模型写作仍在主线程顺序执行。
        if write_mode != "parallel":
            schedule_prefetch(int(target_index.get(key, -1)) + 1)
        listener = emit if on_event is not None else None
        patch = _draft_one(
            heading, rows, tasks, model, workflow, knowledge_base, company_id, listener, cancel,
            plan_ctx=plan_ctx, retrieved=retrieved, materials=gate_materials,
        )
        breaker_note(patch)
        return patch

    # 一级章间串行 + 章内并发：每完成一个一级章提炼 running_summary 传给后续章节，保证全书口径一致
    groups: list[tuple[str, list[dict]]] = []
    for item in headings:
        top = _top_key(item)
        if groups and groups[-1][0] == top:
            groups[-1][1].append(item)
        else:
            groups.append((top, [item]))

    ordered_leaves = _leaves(outline)
    position_by_key = {_leaf_key(item): pos for pos, item in enumerate(ordered_leaves)}
    target_positions = [position_by_key[_leaf_key(item)] for item in headings if _leaf_key(item) in position_by_key]
    first_target = min(target_positions) if target_positions else 0
    ledger = rebuild_volume_writing_ledger(workflow, current, outline, before_index=first_target, ordered_spans=ordered_spans)
    workflow["volume_writing_ledger"] = ledger
    summaries = dict(workflow.get("chapter_summaries") or {})
    top_order = [top for top, _ in groups]
    stored_parts = [str(summaries.get(top) or "").strip() for top in sorted(summaries, key=lambda k: top_order.index(k) if k in top_order else 99)]

    def _summary_before(top: str) -> str:
        parts: list[str] = []
        for earlier_top, _ in groups:
            if earlier_top == top:
                break
            text = str(summaries.get(earlier_top) or "").strip()
            if text:
                parts.append(text)
        if not parts and stored_parts:
            parts = stored_parts
        return "；".join(parts)[:400]

    patches: list[dict] = []
    for top, group in groups:
        running_summary = _summary_before(top)
        def ctx_for(item: dict) -> dict:
            key = _leaf_key(item)
            return {
                "path": _breadcrumb(item, outline),
                "neighbors": _neighbors(item, all_leaves),
                "running_summary": running_summary,
                "memory_block": render_memory_block(memories, key, document_blueprint),
            }

        if write_mode == "parallel" and on_event is not None and len(group) > 1:
            cap = min(_stream_concurrency(), len(group))
            with ThreadPoolExecutor(max_workers=cap) as pool:
                futures = {pool.submit(draft, item, ctx_for(item)): item for item in group}
                drafted: dict[str, dict] = {}
                for future in as_completed(futures):
                    patch = future.result()
                    drafted[patch["key"]] = patch
            group_patches = [drafted[_leaf_key(item)] for item in group]
        else:
            group_patches = []
            for item in group:
                patch = draft(item, ctx_for(item))
                group_patches.append(patch)
                if patch.get("body") and not patch.get("failed") and not patch.get("cancelled"):
                    update_volume_writing_ledger(ledger, patch.get("title") or "", patch.get("body") or "")
                    workflow["volume_writing_ledger"] = ledger
                    heading_for_memory = next((leaf for leaf in all_leaves if _leaf_key(leaf) == patch.get("key")), item)
                    memories[patch.get("key")] = extract_section_memory(heading_for_memory, patch.get("body") or "")
                    workflow["chapter_memory"] = memories
        patches.extend(group_patches)
        for patch in group_patches:
            if patch.get("body") and not patch.get("failed") and not patch.get("cancelled"):
                update_volume_writing_ledger(ledger, patch.get("title") or "", patch.get("body") or "")
                if patch.get("key") not in memories:
                    heading_for_memory = next((leaf for leaf in all_leaves if _leaf_key(leaf) == patch.get("key")), None)
                    if heading_for_memory is not None:
                        memories[patch.get("key")] = extract_section_memory(heading_for_memory, patch.get("body") or "")
        workflow["volume_writing_ledger"] = ledger
        workflow["chapter_memory"] = memories
        if not section and not sections:
            patch_map = {patch["key"]: patch for patch in group_patches}
            summary = _chapter_running_summary(group, patch_map)
            if summary:
                summaries[top] = summary
    if not section and not sections:
        workflow["chapter_summaries"] = summaries
    for patch in patches:
        _apply_one(patch, bodies, failed, audits)
    # 偏离表必须在叙述节与承诺函正文完成后确定性装配：它单向提炼本标正文 SSOT，
    # 不参与自由写作模型调用。模块未合入时 ImportError 软解耦，目录与生成主流程不受阻。
    # Scope is already resolved for single-section, explicit section list and failed-only requests.
    deviation_headings = [item for item in headings if str(item.get("rendering_genre") or "narrative") == "deviation_table"]
    if deviation_headings:
        intro_for_deviation = preamble(current, outline)
        pre_deviation_content = (f"{intro_for_deviation}\n\n" if intro_for_deviation else "") + _assemble(outline, bodies, set())
        rendered_deviations, deviation_audits = render_deferred_deviation_sections(
            workflow, pre_deviation_content, outline, model=model,
            target_keys={_leaf_key(item) for item in deviation_headings},
        )
        for item in deviation_headings:
            key = _leaf_key(item)
            body = rendered_deviations.get(key)
            if not body:
                continue
            bodies[key] = body
            task = tasks.get(item.get("task_id") or "") if item.get("task_id") else None
            if isinstance(task, dict):
                task.update({
                    "generation_status": "generated",
                    "response_status": "generated",
                    "failure_reason": "",
                })
            emit({"event": "section.done", "section_id": key, "text": body})
        audits.extend(deviation_audits)
    workflow["technical_rag_audit"] = _merge_current_rag_audits(workflow.get("technical_rag_audit") or [], audits, outline)
    if model is not None:
        name = str(
            getattr(model, "display_name", "")
            or getattr(model, "model", "")
            or getattr(model, "name", "")
            or ""
        ).strip()
        if name:
            workflow["writer_model"] = {
                "name": name,
                "is_real": bool(getattr(model, "is_real_model", False) or getattr(model, "is_real", False)),
                "is_local": bool(getattr(model, "is_local", False) or getattr(model, "is_local_model", False)),
            }
    reviews: set[str] = set()
    for item in _leaves(outline):
        ids = list(item.get("requirement_ids") or [])
        if not ids and item.get("requirement_id"):
            ids = [item["requirement_id"]]
        row = rows.get(ids[0]) if ids else None
        if row and inconsistent(bodies.get(_leaf_key(item)) or "", row):
            reviews.add(_leaf_key(item))
    intro = preamble(current, outline)
    if ordered_spans is not None:
        # A partial run must not rebuild other headings/bodies, normalize their layout,
        # or insert whole-volume review markers into an author's unselected text.
        chapter.content = current
        for item in headings:
            key = _leaf_key(item)
            body = bodies.get(key) or ""
            if body == (original_bodies.get(key) or ""):
                continue
            if key in reviews and "需要核对" not in body.splitlines():
                body += "\n需要核对"
            chapter.content = replace_section_body_preserving_source(
                chapter.content, item.get("number") or "", item.get("title") or "", body, outline,
            )
    else:
        chapter.content = (f"{intro}\n\n" if intro else "") + _assemble(outline, bodies, reviews)
    # ISSUE-083 PR-2 §5.4：跨节 SimHash 去重（≥0.78 且 ≥120 字；表格/独立产品名/
    # 专属评分点段不替换；替换写审计日志；数值冲突段交 metric_slots.compare）。
    try:
        from icg.domain.cross_dedupe import dedupe_cross_sections
        # 终修 #6：无论整卷生成还是部分重试，仅本轮「成功生成并应用正文补丁」的节
        # 允许被去重改写；失败（保留旧正文）、取消或跳过的节只作只读参考参与
        # 归属与相似判定，正文逐字节不动。
        key_number = {_leaf_key(item): str(item.get("number") or "").strip() for item in headings}
        editable = {
            key_number.get(str(patch.get("key") or ""), "")
            for patch in patches
            if patch.get("body") and not patch.get("failed") and not patch.get("cancelled")
        }
        editable.discard("")
        chapter.content, dedupe_audit = dedupe_cross_sections(
            chapter.content, outline, workflow=workflow, now_iso=_now_iso(), editable_sections=editable,
            ordered_spans=ordered_outline_spans(chapter.content, outline) if ordered_spans is not None else None)
        if dedupe_audit:
            workflow.setdefault("cross_dedupe_audit", []).extend(dedupe_audit)
    except Exception:
        pass
    # 质量 8 条用户面已退役；底层检测能力由 Evidence Gate/L3 复用，正文不再插入“需要核对”标记。
    workflow.pop("technical_quality", None)
    check_sections = []
    for item in _leaves(outline):
        key = _leaf_key(item)
        task = tasks.get(item.get("task_id") or "") if item.get("task_id") else None
        req_ids = list(item.get("requirement_ids") or [])
        if not req_ids and item.get("requirement_id"):
            req_ids = [item["requirement_id"]]
        if isinstance(task, dict):
            req_ids = list(task.get("requirement_ids") or req_ids)
        check_sections.append({
            "key": key,
            "title": item.get("title") or "",
            "body": bodies.get(key) or "",
            "task": task if isinstance(task, dict) else None,
            "rows": [rows[rid] for rid in req_ids if rid in rows],
        })
    from icg.domain.technical_constraint_check import evaluate_volume
    checked = evaluate_volume(workflow, check_sections)
    workflow["constraint_check"] = {
        "status": checked["status"],
        "missing": checked["missing"],
        "conflicts": checked["conflicts"],
        "notice": checked["notice"],
    }
    from icg.domain.technical_verifier import refresh_verification
    verification_view = refresh_verification(workflow, chapter.content or "", outline)
    verified_sections = verification_view.get("sections") or {}
    for item in check_sections:
        task = item["task"]
        if not isinstance(task, dict):
            continue
        view = checked["sections"].get(item["key"]) or {}
        task["constraint_check"] = {
            "status": view.get("status") or "passed",
            "missing": view.get("missing") or [],
            "conflicts": view.get("conflicts") or [],
            "notice": view.get("notice") or "",
        }
        warnings = verified_sections.get(item["key"]) or []
        if warnings:
            task["verify_warnings"] = warnings
        elif "verify_warnings" in task:
            task.pop("verify_warnings", None)
    # ISSUE-076 T02：以最新正文全量重算 response_type 派生投影（comply/pending_review，
    # 系统永不自动 deviate），覆盖视图不再全空；正文哈希一并刷新供读时一致性判定。
    from icg.domain.technical_response_distill import refresh_distilled_types
    refresh_distilled_types(workflow, chapter.content or "")
    chapter.revision = int(getattr(chapter, "revision", 1) or 1) + 1
    volume_loop = None
    if not section and not sections:
        volume_loop = _record_volume_loop(state, project_id, workflow, chapter, actor_id)
    if not failed and not section and not sections:
        workflow["needs_regeneration"] = [
            item for item in (workflow.get("needs_regeneration") or []) if item != chapter.id
        ]
    if prefetch_pool is not None:
        prefetch_pool.shutdown(wait=False, cancel_futures=True)
    return {
        "task_ids": [item["task_id"] for item in headings if item.get("task_id")],
        "failed": failed,
        "chapter_id": chapter.id,
        "rag_audit": audits,
        "quality": None,
        "constraint_check": workflow.get("constraint_check"),
        # 流式/批量编排先在快照上试写，真正落库在 _apply_technical_volume；
        # 该标记只用于让落盘事务在 live workflow 上补记同一条循环事实。
        "volume_loop_recorded": bool(volume_loop),
    }


_CLAUSE_FRAGMENT_START = re.compile(
    r"^(?:[a-z]{1,4}(?=[\u4e00-\u9fff])|件|为|在|但仍|仅|才能|月|标活动|息中心|质量以|服务中|保障|协商|升级|做相应|加\d)"
)
_CLAUSE_FRAGMENT_END = re.compile(r"(?:\*|内|中|的|、|，|：|;|；)$")


def _plain_text(text: str) -> str:
    from icg.domain.export_sanitizer import normalize_markdown_noise, strip_internal_markers
    out = strip_internal_markers(normalize_markdown_noise(str(text or "")))
    out = out.replace("<br>", " ").replace("\t", " ")
    out = re.sub(r"[`_]+", "", out)
    out = re.sub(r"\s+", " ", out)
    return out.strip()


def _bigrams(text: str) -> set[str]:
    compact = re.sub(r"\s+", "", str(text or ""))
    return {compact[index:index + 2] for index in range(len(compact) - 1)}


def _overlap(query: str, candidate: str) -> float:
    left = _bigrams(query)
    right = _bigrams(candidate)
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


def _sentence_parts(text: str) -> list[str]:
    raw = re.split(r"(?<=[。；;])|\n", str(text or ""))
    return [part.strip() for part in raw if part.strip()]


def _strip_list_prefix(text: str) -> str:
    out = str(text or "").strip()
    out = re.sub(r"^[\s>\-+•●]+", "", out)
    out = re.sub(r"^\|?", "", out).strip()
    out = re.sub(r"^\d+(?:\.\d+)+\s*", "", out)
    out = re.sub(r"^(?:\(?\d+\)?[、.．]|[一二三四五六七八九十]+[、.．]|\([一二三四五六七八九十]+\))\s*", "", out)
    return out.strip()


def _fragmentary_clause(text: str) -> bool:
    value = str(text or "").strip()
    if not value:
        return True
    if len(value) <= 8:
        return True
    return bool(_CLAUSE_FRAGMENT_START.search(value) or _CLAUSE_FRAGMENT_END.search(value))


def complete_clause_text(row: dict) -> str:
    """偏离表条款列的完整句修复：模型抽取有时只保留半句/词片，优先回溯 source.quote
    中与该片段最匹配的完整句子；取不到原文时不编造，保留原片段。
    已通过招标原文校验的清洗补全（fragment_completed）是更高置信度事实，直接使用。"""
    if row.get("fragment_completed") and str(row.get("text") or "").strip():
        return _plain_text(row.get("text"))
    text = _plain_text(row.get("extracted_summary") or row.get("text") or "")
    quote = _plain_text((row.get("source") or {}).get("quote") or "")
    if not quote:
        return text
    candidates = []
    for part in _sentence_parts(quote):
        cleaned = _strip_list_prefix(_plain_text(part.replace("|", " ")))
        if len(cleaned) >= 6 and cleaned not in candidates:
            candidates.append(cleaned)
    if not candidates:
        return text or quote
    probes = [text]
    if len(text) >= 6:
        probes.extend([text[-10:], text[-6:]])
    best = ""
    best_score = -1.0
    for candidate in candidates:
        score = _overlap(text, candidate)
        for probe in probes[1:]:
            if probe and probe in candidate:
                score += 0.35
        if text and text in candidate:
            score += 0.5
        if score > best_score:
            best, best_score = candidate, score
    if _fragmentary_clause(text) and best and best_score >= 0.18:
        return best
    if text and best_score < 0.18:
        return text
    return best or text or quote


# 保留通用停用词契约；业务对象、产品和行业专名不列入停用词。
_TOKEN_STOP = {
    "项目", "服务", "要求", "招标", "投标", "文件", "内容", "提供", "进行",
    "相关", "本方", "甲方", "乙方", "有限公司",
}

# 仅用业务核心词判定是否存在候选证据；通用套话、时间单位、数字不能单独成立。
_CORE_STOP = re.compile(
    r"投标人|供应商|服务商|承包人|招标方|招标人|我司|我方|本公司|我公司|本项目|项目|本节|"
    r"技术要求|服务要求|招标文件|投标文件|要求|提供|进行|相关|能够|必须|应当|需要|确保|"
    r"不少于|不低于|不超过|每季度|每月|每周|每天|每年|小时|分钟|服务|内容|措施|方案|"
    r"一项|一份|一次|一套|一名|一个|按期|持续"
)
_GENERIC_ACTIONS = {"覆盖", "支持", "实施", "完成", "交付", "记录", "报告"}


def _query_tokens(text: str) -> set[str]:
    from icg.domain.technical_constraint_coverage import action_hits, feature_tokens
    clean = _CORE_STOP.sub(" ", str(text or ""))
    # 数值和单位不是业务对象；去掉完整量化跨度，避免“1年质保”被切成“年质保”。
    clean = re.sub(
        r"\d+(?:\.\d+)?\s*(?:个工作日|工作日|自然日|分钟|小时|钟头|个月|周|月|年|天|日|人|名|次|台|套|项|%|％)",
        " ", clean,
    )
    tokens = {str(item["key"]).lower() for item in feature_tokens(clean)}
    for run in re.findall(r"[\u4e00-\u9fff]+", clean):
        if len(run) >= 2 and run not in _TOKEN_STOP:
            tokens.add(run)
        # 仅去掉通用测量属性后缀，不扩成任意两字重合：质保期/质保共享同一业务对象。
        entity = re.sub(r"(?:时限|期限|时间|频次|频率|数量|周期|期)$", "", run)
        if len(entity) >= 2 and entity not in _TOKEN_STOP:
            tokens.add(entity)
        tokens.update(run[i:i + 3] for i in range(len(run) - 2)
                      if run[i:i + 3] not in _TOKEN_STOP)
    tokens.update(
        "action:" + str(hit["canonical"]) for hit in action_hits(clean)
        if hit["canonical"] not in _GENERIC_ACTIONS
    )
    return tokens


def _core_response_match(clause: str, candidate: str) -> bool:
    return bool(_query_tokens(clause) & _query_tokens(candidate))


def _unresolved_response_text(text: str) -> bool:
    """A quote, placeholder, or buyer instruction is not a bidder undertaking."""
    return bool(re.search(
        r"待(?:人工|补充|核验|确认|生成|提供|落实)|尚未|暂无|无法(?:提供|满足|确认|承诺)|"
        r"未能|不(?:予|能|会|具备|提供|承诺|满足|支持)|"
        r"^(?:招标|采购)(?:文件|要求|条款|人|方)|^(?:投标人|供应商|服务商)(?:应|须|需|必须)|"
        r"(?:招标|采购)文件(?:要求|规定|指出)",
        str(text or "").strip(),
    ))


def _response_units(body: str) -> list[dict]:
    """正文候选单元。text 用于匹配，response 用于填表；表格行优先取动作/指标列，
    不把「故障场景」误拼成“我司数据库实例崩溃”这种病句。"""
    units: list[dict] = []
    raw_lines = (body or "").splitlines()
    headers: list[str] = []
    for line_index, raw in enumerate(raw_lines):
        line = raw.strip()
        if not line or line.startswith(("#", "---")) or re.match(r"^\d+(?:\.\d+)*\s+\S{1,30}$", line):
            continue
        if line.startswith("|") and line.endswith("|") and re.match(r"^\|?\s*:?-{2,}", line):
            continue  # keep semantic headers for the following data rows
        if line.startswith("|") and line.endswith("|"):
            # 下一行是 Markdown 表格分隔线时，本行是表头，不得当作响应句。
            next_line = raw_lines[line_index + 1].strip() if line_index + 1 < len(raw_lines) else ""
            if re.match(r"^\|?\s*:?-{2,}", next_line):
                headers = [cell.strip() for cell in line.strip("|").split("|")]
                continue
            raw_cells = [_strip_list_prefix(_plain_text(cell)) for cell in line.strip("|").split("|")]
            # Tender/source/citation columns are neither bidder responses nor evidence of performance.
            response_roles: list[int] = []
            if len(headers) == len(raw_cells):
                forbidden = r"招标|采购要求|技术要求|服务要求|原文|依据来源|证明材料|备注|评分|分值|条款|页码|偏离"
                response_roles = [i for i, h in enumerate(headers) if re.search(r"^响应$|我方响应|投标响应|响应内容|技术响应|投标人响应|应答|实际响应|响应措施|响应说明", h)]
                if response_roles:
                    raw_cells = [raw_cells[i] for i in response_roles]
                else:
                    raw_cells = [c for i, c in enumerate(raw_cells) if not re.search(forbidden, headers[i])]
            cells = [cell for cell in raw_cells if cell and set(cell) != {"-"} and not _unresolved_response_text(cell)]
            headerish = sum(1 for cell in cells if cell in {"故障场景", "响应动作", "恢复目标", "服务内容", "服务要求", "依据来源", "交付物", "评分项", "分值"})
            if len(cells) == 1 and response_roles:
                units.append({"text": cells[0], "response": cells[0], "line_index": line_index, "excerpt": raw})
                continue
            if len(cells) >= 2 and headerish < 2:
                text = "；".join(cells)
                if len(cells) >= 3 and len(cells[0]) <= 42 and re.search(r"故障|异常|场景|崩溃|宕机|旺季|无法|不可", cells[0]):
                    scenario = cells[0] if cells[0].endswith("场景") else cells[0] + "场景"
                    response = f"针对{scenario}，" + "；".join(cells[1:])
                else:
                    response = "；".join(cells)
                units.append({"text": text, "response": response, "line_index": line_index, "excerpt": raw})
            continue
        headers = []
        line = _strip_list_prefix(line)
        for part in _sentence_parts(line):
            text = _strip_list_prefix(part)
            # 冒号结尾只是引导句，响应列不能截成“……：。”。
            if len(text) >= 6 and not _unresolved_response_text(text) and not text.startswith(("（", "【")) and not text.rstrip("。；; ").endswith(("：", ":")):
                units.append({"text": text, "response": text, "line_index": line_index, "excerpt": raw})
    return units

_ANCHOR_PATTERN = re.compile(
    r"一级故障|二级故障|三级故障|巡检|热线|电话|硬件更换|故障硬件|赔偿|人为|驻场|重保|授权函|保密|咨询|每月|季度|40分钟|2小时|15分钟|24小时|DBA|Exadata"
)


def _anchors(text: str) -> set[str]:
    found = set(_ANCHOR_PATTERN.findall(text or ""))
    # 表格定级列常只写“二级/三级”，语义上等同于“二级故障/三级故障”。
    blob = str(text or "")
    for level in ("一级故障", "二级故障", "三级故障"):
        short = level.replace("故障", "")
        if level in found or short in blob:
            found.add(level)
    return found


def _anchor_mismatch(clause: str, candidate: str) -> bool:
    """关键锚点冲突时宁可走条款兜底，也不能把二级违约答成一级违约。"""
    q = _anchors(clause)
    if not q:
        return False
    c = _anchors(candidate)
    for level in ("一级故障", "二级故障", "三级故障"):
        if level in q and level not in c and any(other in c for other in ("一级故障", "二级故障", "三级故障")):
            return True
    strong = {"巡检", "热线", "授权函"}
    if q & strong and not (q & strong & c):
        return True
    # 故障硬件/硬件更换是组合语义：正文常写“硬件故障更换”“备件调度与现场更换”，
    # 不能要求与条款字面完全同序。
    if ("硬件更换" in clause or "故障硬件" in clause) and not (("硬件" in candidate or "部件" in candidate or "备件" in candidate) and "更换" in candidate):
        return True
    # 违约/赔偿与巡检频次是语义锚点，不能被“非人为硬件更换”或错误频次蒙混。
    if "赔偿" in clause and "赔偿" not in candidate:
        return True
    if "违约金" in clause and "违约金" not in candidate and "赔偿" not in candidate:
        return True
    if "人为" in clause and ("人为" not in candidate or "非人为" in candidate):
        return True
    if ("热线" in clause or "电话" in clause) and not ("热线" in candidate or "电话" in candidate or "回电" in candidate):
        return True
    if ("热线" in clause or "电话" in clause) and re.search(r"(?:7\s*[×*xX]\s*24|每周\s*7\s*天|每天\s*24\s*小时|24\s*小时电话)", clause) and not re.search(r"(?:7\s*[×*xX]\s*24|7\s*天.*24\s*小时|24\s*小时.*热线|全天候|热线支持)", candidate):
        return True
    if "咨询" in clause and not re.search(r"咨询|顾问|优化建议|管理建议|改进建议", candidate):
        return True
    if "每季度" in clause and "每季度" not in candidate and "季度" not in candidate:
        return True
    if "每月" in clause and "每月" not in candidate:
        return True
    return False


def _match_response_unit(clause: str, units: list[str]) -> str:
    from icg.domain.technical_response_distill import qualification_requirement
    requires_qualification = qualification_requirement({"text": clause})
    # An exact field-value sentence is legitimate even when removing generic
    # words yields different token lengths (e.g. "期限"/"期限为").
    explicit_field = re.fullmatch(r"([\u4e00-\u9fff]{2,20})[：:]\s*(.+?)[。；;]?", clause.strip())
    if explicit_field:
        field, value = explicit_field.groups()
        spellings = {field + sep + value for sep in ("：", ":", "为", "是")}
        for unit in units:
            plain = _plain_text(unit.get("response") or "").strip("。；; ")
            if _unresolved_response_text(plain):
                continue
            plain = re.sub(r"^(?:本项目|我司|我方|我公司|本公司)", "", plain)
            if plain in spellings:
                return str(unit.get("response") or "")
    q_tokens = _query_tokens(clause)
    q_numbers = set(re.findall(r"\d+(?:\.\d+)?", clause))
    best = ""
    best_score = 0.0
    for unit in units:
        plain = _plain_text(unit.get("response") or unit.get("text") or "")
        if len(plain) < 6 or _unresolved_response_text(plain) or _anchor_mismatch(clause, plain):
            continue
        c_tokens = _query_tokens(plain)
        if not q_tokens & c_tokens:
            continue
        if requires_qualification and not qualification_requirement({"text": plain}):
            continue
        score = _overlap(clause, plain)
        if q_tokens and c_tokens:
            common = q_tokens & c_tokens
            score += min(0.32, 0.08 * len(common))
            if any(len(token) >= 3 for token in common):
                score += 0.08
        c_numbers = set(re.findall(r"\d+(?:\.\d+)?", plain))
        if q_numbers and q_numbers & c_numbers:
            score += 0.12
        # 关键责任动词比“涵盖/覆盖”类总述更能证明精准响应。
        for phrase in ("免费更换", "热线支持", "季度巡检", "授权函", "直接经济损失"):
            if phrase in clause and phrase in plain:
                score += 0.45
        if "免费更换" in clause and "免费更换" not in plain and re.search(r"涵盖|覆盖|包括", plain):
            score -= 0.35
        if re.search(r"\d|SLA|响应|巡检|驻场|到场|恢复|演练|机制|团队|交付|报告", plain):
            score += 0.04
        # 条款已明确故障等级时，混入其他等级的“总起句”不能压倒表格里的单级精准响应。
        q_levels = {level for level in ("一级故障", "二级故障", "三级故障") if level in clause}
        if q_levels:
            other_levels = [level for level in ("一级故障", "二级故障", "三级故障") if level not in q_levels and level in plain]
            score -= 0.22 * len(other_levels)
        if plain.startswith(("本项目针对", "本节", "综上")):
            score -= 0.08
        if score > best_score:
            best, best_score = str(unit.get("response") or plain), score
    return best if best_score >= 0.22 else ""


def _truncate_complete_sentence(text: str, limit: int = 160) -> str:
    """按完整句号/分号边界截断；宁可略长，也不能在词语、编号或引号中间切断。"""
    value = str(text or "")
    if len(value) <= limit:
        return value
    enders = [match.end() for match in re.finditer(r"[。；;！？]", value)]
    inside = [end for end in enders if end <= limit]
    if inside:
        return value[:inside[-1]]
    after = [end for end in enders if end <= limit + 80]
    if after:
        return value[:after[0]]
    return value


def _shape_response_sentence(text: str, clause: str) -> str:
    picked = _strip_list_prefix(_plain_text(text))
    picked = re.sub(r"^(?:特别说明|注|承诺事实声明|项目事实唯一性确认)[:：]?", "", picked).strip()
    if not picked:
        return ""
    if _unresolved_response_text(picked):
        return ""
    picked = re.sub(r"^我司(一|二|三|四|五|六|七|八|九|十)+[、.．]", "我司", picked)
    if picked.endswith(("；", ";")):
        picked = picked[:-1] + "。"
    elif not picked.endswith(("。", "！", "？")):
        picked += "。"
    return picked


def _fallback_clause_response(clause: str) -> str:
    # 没有本标正文证据的应答不是技术响应。
    return "待人工核验（本节正文未找到对应响应）"


def _content_response_detail(content: str, heading: dict, row: dict, markers: frozenset | None = None) -> tuple[str, str]:
    """返回（响应, matched/fallback/unavailable），供兜底池只收集真正未命中的条款。"""
    if heading.get("_unmounted"):
        return "待人工核验（条款尚未分配响应章节）", "unavailable"
    if not content:
        return "待生成后回填", "unavailable"
    number = str(heading.get("number") or "")
    title = str(heading.get("title") or "")
    body = section_body(content, number, title, markers)
    flat_retreat = False
    if not body.strip() or body.strip() == "待补":
        # 区分两类形态（Devin Review 封板修复1）：
        # a) 目标小节标题明确存在但正文为待补/空——真源未生成，禁止回退整章提炼，
        #    直接保持 unavailable，避免拿别节内容冒充本节响应；
        marker = f"{number} {title}".strip()
        section_exists = bool(number) and any(normalize_heading_line(line) == normalize_heading_line(marker) for line in content.splitlines())
        structured = bool(number) and any(_boundary(line, markers) for line in content.splitlines())
        if section_exists or structured:
            return "待生成后回填", "unavailable"
        # b) 无小节结构的扁平正文（编辑台直写/短章）：按整章正文提炼。
        body = content
        flat_retreat = True
    if not body.strip() or body.strip() == "待补":
        return "待生成后回填", "unavailable"
    clause = complete_clause_text(row)
    picked = _match_response_unit(clause, _response_units(body))
    # 章节引用必须与响应同源。本节没命中不能借另一节的句段填进本节。
    if not picked:
        if flat_retreat:
            # 扁平整章回退也未命中实质内容：诚实 unavailable——严禁用
            # 「已制定专项响应措施」兜底模板把未响应条款包装成已响应。
            return "待生成后回填", "unavailable"
        return _fallback_clause_response(clause), "fallback"
    shaped = _shape_response_sentence(picked, clause)
    if shaped:
        return shaped, "matched"
    return _fallback_clause_response(clause), "fallback"


def _content_response(content: str, heading: dict, row: dict, markers: frozenset | None = None) -> str:
    """响应列按“单条条款→本节正文最匹配句/表格行”精准提炼。"""
    return _content_response_detail(content, heading, row, markers)[0]

def _cell(header: str, heading: dict, row: dict, sample: dict, *, content: str = "", response_map: dict[str, str] | None = None, markers: frozenset | None = None) -> str:
    if sample.get("scope") == "technical" and "商务" in header and "技术" not in header:
        return ""
    if "页码" in header or ("章节" in header and ("号" in header or "对应" in header)):
        # 偏离表页码/章节列都指向本标章节号（排版后页码由人工填），
        # 招标文件 source.page 只留在内部响应追溯表，不进偏离表。
        number = str(heading.get("number") or "").strip()
        if not number:
            return ""
        return f"详见第 {number} 节" if "章节" in header else f"详见第 {number} 节（排版后填页码）"
    if "条款" in header or "要求" in header or "规格" in header:
        # 样表条款列常写成「招标文件项目详细需求偏离说明表条款的序号及内容」，
        # 必须先按条款列填充，不能被其中“偏离”两字带偏到偏离列。
        return complete_clause_text(row)
    if "偏离说明" in header:
        if row.get("response_type") == "not_applicable":
            reason = str(row.get("deviation_reason") or "").strip()
            return "不适用" + (f"：{reason}" if reason else "")
        # 五列样表只有合并的「偏离说明」列，不能只写原因而省掉偏离结论；
        # 否则评委看到的是空偏离列。核心项资料不足仍严禁负偏离。
        label = "无偏离" if ((row.get("response_type") or "comply") == "comply" or (critical(row) and row.get("response_type") == "deviate")) else TABLE_LABEL.get(row.get("response_type") or "", "")
        reason = str(row.get("deviation_reason") or "").strip()
        if critical(row) and row.get("response_type") == "deviate":
            return "无偏离（资料缺口，须人工确认）"
        return label + (f"：{reason}" if reason and label != "无偏离" else "")
    if "说明" in header or "理由" in header:
        if critical(row) and row.get("response_type") == "deviate":
            return "资料缺口，按无偏离填报，须人工确认。"
        if row.get("response_type") == "comply":
            return ""
        return str(row.get("deviation_reason") or "")
    if "偏离" in header:
        if row.get("response_type") == "not_applicable":
            return "不适用"
        # 核心实质性条款严禁负偏离：资料不足默认无偏离并附人工确认标记（说明列）
        if critical(row) and row.get("response_type") == "deviate":
            return "无偏离"
        return TABLE_LABEL.get(row.get("response_type") or "comply", "无偏离")
    if "响应" in header or "投标" in header:
        rid = str(row.get("id") or "")
        if response_map and rid in response_map:
            return response_map[rid]
        return _content_response(content, heading, row, markers)
    if "序号" in header:
        return str(heading.get("_table_ordinal") or heading.get("number") or "")
    return str(heading.get("title") or "")


def _deviation_clause_key(text: str, row: dict | None = None) -> str:
    value = re.sub(r"\s+", "", text or "")
    value = re.sub(r"[，。；;：:、（）()\[\]【】“”\"']", "", value)
    value = re.sub(r"^(?:\d+(?:\.\d+)*|[一二三四五六七八九十]+)[、.．]?", "", value)
    # 同一句总起原文常被拆成多个原子服务条款（如若干并列服务事项）。完整句回溯后
    # 这些行的 clause_text 相同，但响应义务并不相同；把行级短文本并入去重键，
    # 只合并“同一原文语境 + 同一原子条款”的真重复，不误删并列要求。
    item = re.sub(r"\s+", "", str((row or {}).get("text") or ""))
    item = re.sub(r"[，。；;：:、（）()\[\]【】“”\"']", "", item)
    if item and item != value:
        return f"{value}#{item}"
    return value


def _is_deviation_ineligible(row: dict, clause: str) -> bool:
    """偏离表只保留可响应的投标服务条款；招标人义务、过渡句、评分低分档不构成响应行。"""
    text = clause.strip()
    if not text:
        return True
    if re.match(r"^(?:招标人|招标方|甲方|业主)(?:不得|应当|须|应)", text) and not re.search(r"(?:投标人|供应商|乙方|服务商)(?:不得|应当|须|应)", text):
        return True
    # 过渡引导句（「……如下表：」「……将覆盖以下服务范围：」等）不是可响应条款——
    # 通用句型判定，严禁硬编码样本原句（ISSUE-076 T02 去过拟合）。
    if re.search(r"(?:如下表|如下)[:：]?$", text) or re.search(r"以下[一-鿿]{0,10}(?:范围|内容|情况|方面)?[:：]?\s*$", text):
        return True
    # 「加N分」档位碎片：通用数字模式，严禁内嵌样本具体分值（ISSUE-076 T02 去过拟合）。
    if re.search(r"加\s*\d+(?:-\d+)?\s*分", text) and not re.search(r"(?:须|必须|应当|应提供|应提交)", text):
        return True
    # 评分表表名、公式与档位碎片不是可响应技术条款；付款协定属于商务条款。
    # 「XX得分」「XX评分表」均为通用评分公式/表名句型，不特指任何样本项目。
    if re.search(r"\bF[123]\b|×\s*A[123]", text) or re.search(r"[一-鿿]{2,8}得分(?![一-鿿])", text):
        return True
    if re.match(r"^\d*[、.．]?\s*[一-鿿]{2,10}评分(?:对照)?表\s*$", text):
        return True
    if re.search(r"含[)）]?[-—~][\d.]+\s*次.*加\s*\d+(?:-\d+)?\s*分", text):
        return True
    if re.search(r"支付情况|支付乙方服务费|付款", text):
        return True
    return False


def _deviation_entries(sample: dict, workflow: dict) -> list[tuple[dict, dict, str]]:
    """偏离表候选条款：统一完成程序条款、不可响应行、状态与标准化条款去重。"""
    outline = workflow.get("technical_outline") or {}
    rows = {row.get("id"): row for row in _clauses(workflow)}
    emitted: set[str] = set()
    emitted_clauses: set[str] = set()
    entries: list[tuple[dict, dict, str]] = []
    from icg.domain.response_finding import obligation_identity
    from icg.domain.technical_constraint_context import row_is_non_tech
    from icg.domain.technical_clause_cleaning import row_excluded_from_technical
    headings = [(heading, list(dict.fromkeys([
        *(heading.get("requirement_ids") or []),
        *([heading["requirement_id"]] if heading.get("requirement_id") else []),
        *(heading.get("constraint_ids") or []),
    ]))) for heading in _leaves(outline)]
    if sample.get("scope") == "technical":
        # A required technical row does not disappear merely because planning failed.
        mounted = {rid for _, ids in headings for rid in ids}
        headings.append(({"_unmounted": True}, [rid for rid in rows if rid not in mounted]))
    for heading, requirement_ids in headings:
        for rid in requirement_ids:
            row = rows.get(rid)
            if row is None or row.get("status") == "rejected" or str(rid) in emitted:
                continue
            clause_text = complete_clause_text(row)
            if sample.get("scope") == "technical" and (row_is_non_tech(row) or row_excluded_from_technical(row)):
                continue
            if sample.get("scope") == "technical" and _is_deviation_ineligible(row, clause_text):
                continue
            if sample.get("mode") == "deviations" and not critical(row) and row.get("response_type") not in ("exceed", "deviate"):
                continue
            physical = obligation_identity(workflow, row)
            # Historical synthetic/legacy rows have no source at all. Keep the
            # legacy semantic dedupe only in that shape; a source-bearing row
            # of uncertain location must remain distinguishable.
            clause_key = (physical if not physical.startswith("row:") or row.get("source")
                          else _deviation_clause_key(clause_text, row))
            if sample.get("scope") == "technical" and clause_key and clause_key in emitted_clauses:
                continue
            emitted.add(str(rid))
            if clause_key:
                emitted_clauses.add(clause_key)
            entries.append((heading, row, clause_text))
    return entries


def table_rows(sample: dict, workflow: dict, *, content: str = "", model: Any = None) -> list[list[str]]:
    from icg.domain.writing_knowledge_prompt import mask_foreign_names
    entries = _deviation_entries(sample, workflow)
    foreign = list(workflow.get("foreign_entity_names") or [])

    # 确定性主干优先；只有正文存在同一业务核心但未成功提炼的条款进入 LLM 兜底池。
    deterministic: dict[str, str] = {}
    fallback_pool: list[dict] = []
    # 偏离表节正文定位必须传目录真实标题行（Devin Review 终板修复2）：
    # 否则 `1.1 巡检安排` 下紧接的内嵌编号小标题 `1.1.1 巡检步骤` 会被误切为节边界，
    # 本节正文被判空并输出「待生成后回填」。
    tr_markers = outline_heading_markers(workflow.get("technical_outline") or {})
    from icg.domain.technical_response_distill import qualification_evidence_pending
    for heading, row, clause_text in entries:
        rid = str(row.get("id") or "")
        if row.get("response_type") == "not_applicable":
            deterministic[rid] = str(row.get("deviation_reason") or "").strip() or "不适用（待人工确认说明）"
            continue
        if qualification_evidence_pending(workflow, row):
            deterministic[rid] = "待人工核验（资质或业绩依据待补）"
            continue
        response, source = _content_response_detail(content, heading, row, tr_markers)
        deterministic[rid] = response
        body = section_body(content, str(heading.get("number") or ""), str(heading.get("title") or ""), tr_markers)
        if source == "fallback" and _core_response_match(clause_text, body):
            fallback_pool.append({
                "id": rid,
                "clause": clause_text,
                "section_key": _leaf_key(heading),
                "section_number": str(heading.get("number") or ""),
                "section_title": str(heading.get("title") or ""),
                "body": body,
                "require_source_grounding": True,
            })

    llm_responses: dict[str, str] = {}
    if fallback_pool and model is not None:
        from icg.domain.technical_deviation_llm import refine_deviation_fallbacks
        llm_responses, audit = refine_deviation_fallbacks(
            model, workflow, content, fallback_pool, max_workers=_stream_concurrency(),
        )
        workflow["technical_deviation_llm_audit"] = audit
    response_map = {**deterministic, **llm_responses}

    filled = []
    for heading, row, _clause_text in entries:
        row_heading = {**heading, "_table_ordinal": len(filled) + 1}
        cells = [
            _cell(header, row_heading, row, sample, content=content, response_map=response_map, markers=tr_markers).replace("|", "／").replace("\n", " ")
            for header in sample["headers"]
        ]
        if foreign:
            cells = [scrub_names(cell, foreign) for cell in cells]
        filled.append(cells)
    return filled


def markdown_table(sample: dict, workflow: dict, *, content: str = "", model: Any = None) -> str:
    headers = sample["headers"]
    lines = [
        f"## {sample['title']}",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in table_rows(sample, workflow, content=content, model=model):
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def chapter_markdown(title: str, content: str) -> str:
    lines = [f"# {title}"]
    for line in (content or "").splitlines():
        matched = HEADING.match(line.strip())
        if matched:
            lines.append(f"{'#' * (matched.group(1).count('.') + 1)} {line.strip()}")
        else:
            lines.append(line)
    return "\n".join(lines)


def _deviation_table_markdown(sample: dict, workflow: dict, *, content: str = "", model: Any = None) -> str:
    """导出偏离表统一入口：PR-3 渲染器可用即接管，不可用时回退既有样表渲染。"""
    try:
        from icg.domain.deviation_renderer import render_deviation_table, template_from_legacy_sample
    except ImportError:
        return markdown_table(sample, workflow, content=content, model=model)
    pseudo_heading = {"form_template_id": sample.get("template_id") or ""}
    template = _deviation_template_for_heading(workflow, pseudo_heading) or template_from_legacy_sample(sample)
    return render_deviation_table(workflow, content, template, model=model)


def _content_heading_level(line: str) -> int:
    """正文行视为节标题时的层级（数字编号或 markdown #）；非标题行为 0。"""
    stripped = line.strip()
    if not stripped:
        return 0
    matched = re.match(r"^(#{1,6})\s+\S", stripped)
    if matched:
        return len(matched.group(1))
    matched = HEADING.match(stripped)
    if matched:
        return str(matched.group(1)).count(".") + 1
    return 0


def _inline_table_already_rendered(sample: dict, content: str, outline: dict | None = None) -> bool:
    """正文对应节内已渲染完整同构表格时才跳过文末重复追加。

    核验必须命中「该表标题节 + 完整解析表头」：仅凭正文任意位置命中前两个列子串，
    会把共享「序号/招标要求」通用列名的无关表格误判为偏离表已渲染，导致必交偏离表丢失。
    节边界以已确认目录为准；节内模型写出的 `## 技术偏离表` 等未入目录小标题不得截断扫描。"""
    headers = [str(header or "").strip() for header in (sample.get("headers") or []) if str(header or "").strip()]
    if len(headers) < 2:
        return False
    title = re.sub(r"[《》\s]", "", str(sample.get("title") or ""))
    if not title:
        return False
    lines = (content or "").splitlines()
    markers = outline_heading_markers(outline or {})
    section_start = -1
    section_level = 0
    for index, line in enumerate(lines):
        level = _content_heading_level(line)
        if not level:
            continue
        heading_text = re.sub(r"[《》\s]", "", line)
        if title in heading_text:
            section_start = index + 1
            section_level = level
            break
    if section_start < 0:
        return False
    for line in lines[section_start:]:
        normalized = normalize_heading_line(line)
        if markers:
            if normalized in markers:
                break
        else:
            level = _content_heading_level(line)
            if level and level <= section_level:
                break
        stripped = line.strip()
        if stripped.startswith("|") and all(header in stripped for header in headers):
            return True
    return False


def export_parts(workflow: dict, title: str, content: str, *, model: Any = None) -> dict:
    """偏离表只在导出时按当时矩阵与最终正文填写，不写回服务方案正文。

    无论招标书是否抽出样表，都稳定产出独立《技术偏离表.docx》；未抽到样表时使用
    标准 5 列兜底模板。正文内嵌偏离表节已由整卷生成渲染时，导出不再重复追加同一张表。
    """
    samples = find_samples(workflow)
    inline = [
        sample for sample in samples
        if not sample["attachment"] and not _inline_table_already_rendered(
            sample, content, workflow.get("technical_outline") or {}
        )
    ]
    attached = [sample for sample in samples if sample["attachment"]]
    if not attached:
        attached = [dict(FALLBACK_DEVIATION_SAMPLE)]
    from icg.domain.export_sanitizer import inject_scoring_scorecard, sanitize_markdown
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    markdown = chapter_markdown(title, content)
    fact_prompt = prompt_fact_sheet_json(workflow)
    markdown = inject_scoring_scorecard(markdown, fact_prompt.get("scoring_rules"))
    if inline:
        markdown += "\n\n" + "\n\n".join(_deviation_table_markdown(sample, workflow, content=content, model=model) for sample in inline)
    attachment = "\n\n".join(_deviation_table_markdown(sample, workflow, content=content, model=model) for sample in attached)
    return {
        "markdown": sanitize_markdown(markdown),
        "attachment": sanitize_markdown(attachment),
        "note": "" if samples else NO_SAMPLE + "已按标准五列模板导出。",
    }

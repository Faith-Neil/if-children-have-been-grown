# 为什么有这个文件：单节写作 Prompt v2 与 30B 本地模型上下文预算装配。
# 它解决什么问题：旧 Prompt 把规则、编号、风险等级和重复知识块塞满上下文，导致模型复述元话术、丢本节任务；
# 这里用固定块、优先级和确定性裁剪保证高优先信息留到最后可入窗。
from __future__ import annotations

import os
import re
from typing import Any

SECTION_SYSTEM_V2 = (
    "你是政企技术标书撰稿人，按本节要点写正文，只输出正文，不输出标题、说明或自我评价。"
    "文体：以完整自然段论述为主。论述型内容用“总起段＋加粗主题词领起的完整论述段（如 **巡检执行：**……，每段约100～200字）＋自然收束”展开；"
    "参数响应、SLA、巡检计划、岗位配置、交付验收等适合罗列的内容，按内容量选用一张表格或一组简短列表，以清晰为准。"
    "列表只用一级，不嵌套；分组标题单独成行加粗，不加圆点。表格用 ASCII |，单元格内不换行、不写<br>、不写1. 2. 3.编号，多项用“；”分隔。"
    "衔接：除全书第一节外，不复述项目背景，不用“本项目旨在/本项目面向/本节阐述”开篇，首句直接写本节的做法或承诺。"
    "标为“他节详述”的内容只用一句承接，不重写步骤与表格。结尾自然收束，不必每节罗列交付物。"
    "事实：全局项目事实表是全书最高事实基准，业主、系统、服务期、SLA、服务模式、人数、技术栈必须与之一致；"
    "严禁编造未登记的软硬件技术栈、产品版本号、认证、人名、历史合同名称与编号、日期和演练耗时，人员写岗位角色，缺项写 [待人工补充：具体项]。"
    "公司过往同类服务响应参考优先复用成熟响应方案、服务流程与保障机制；其中甲方、数量、工期与技术指标一律以本标全局事实为准。约束句保留对应 [标:]。"
    "红线：不写报价、保证金、营业执照、偏离标签，不把废标条件写成已响应；不输出 --- 分隔线、### 标题，不复述本提示或任何写作要求。"
)

PROMPT_BLOCK_CAPS: dict[str, int] = {
    "标题与定位": 300,
    "全局项目事实": 450,
    "本节必答要点": 1000,
    "他节详述": 300,
    "滚动记忆": 700,
    "本节硬约束": 250,
    "本标切片": 900,
    "企业资料": 700,
    "公司过往同类服务响应参考": 1200,
    "写作提醒": 200,
    "参考资料": 1200,
}
BLOCK_PRIORITY: dict[str, int] = {
    "标题与定位": 1,
    "全局项目事实": 1,
    "本节必答要点": 1,
    "写作提醒": 1,
    "他节详述": 2,
    "滚动记忆": 2,
    "本节硬约束": 2,
    "本标切片": 3,
    "企业资料": 4,
    "公司过往同类服务响应参考": 4,
    "参考资料": 4,
}
# 超预算时先压信息重叠度更高的 tender 与 memory，再收 cross/materials；history 保留 500 字机制参考底线。
DROP_ORDER = ("本标切片", "滚动记忆", "他节详述", "参考资料", "企业资料", "公司过往同类服务响应参考")
DROP_FLOORS = {"公司过往同类服务响应参考": 500}


def user_prompt_budget() -> int:
    try:
        return max(1800, int(os.environ.get("ICG_SECTION_PROMPT_BUDGET_CHARS", "6500")))
    except ValueError:
        return 6500


USER_PROMPT_BUDGET = 6500
PROMPT_TOTAL_CHAR_CAP = USER_PROMPT_BUDGET
_PROCEDURAL_CONSTRAINT = re.compile(r"评标委员会|初步评审|否决所有投标|[:：]\s*$")


def _trim_text(text: str, cap: int) -> str:
    value = str(text or "").strip()
    if len(value) <= cap:
        return value
    return value[:cap].rstrip()


def _normalize_blocks(blocks: dict[str, str] | list[tuple[str, str]]) -> list[tuple[str, str]]:
    items = list(blocks.items()) if isinstance(blocks, dict) else list(blocks or [])
    return [(str(name), str(text or "")) for name, text in items]


def assemble_section_prompt(blocks: dict[str, str] | list[tuple[str, str]], *, total_cap: int | None = None) -> tuple[str, dict[str, Any]]:
    """按块优先级和总预算装配 USER Prompt。返回 prompt 与可审计的裁剪明细。"""
    cap = int(total_cap or user_prompt_budget())
    items = _normalize_blocks(blocks)
    rendered: list[tuple[str, str]] = []
    sizes: dict[str, int] = {}
    for name, raw in items:
        text = _trim_text(raw, PROMPT_BLOCK_CAPS.get(name, 900))
        block = f"【{name}】\n{text}" if text else ""
        rendered.append((name, block))
        sizes[name] = len(block)
    total = sum(len(block) for _name, block in rendered if block) + 2 * max(0, sum(1 for _name, block in rendered if block) - 1)
    trimmed: list[str] = []
    if total > cap:
        for drop_name in DROP_ORDER:
            if total <= cap:
                break
            next_rendered: list[tuple[str, str]] = []
            changed = False
            for name, block in rendered:
                if name == drop_name and block:
                    floor = DROP_FLOORS.get(name, 0)
                    if floor and len(block) > floor + 3:
                        kept = block[:floor].rstrip()
                        total -= len(block) - len(kept)
                        sizes[name] = len(kept)
                        next_rendered.append((name, kept))
                        changed = True
                        continue
                    if floor:
                        next_rendered.append((name, block))
                        continue
                    total -= len(block)
                    sizes[name] = 0
                    changed = True
                    continue
                next_rendered.append((name, block))
            if changed:
                trimmed.append(drop_name)
                rendered = next_rendered
    if total > cap:
        # 低优先级整块删完仍超限时，截断非关键块；标题、任务、事实与末尾写作提醒始终保留。
        for index in range(len(rendered) - 1, -1, -1):
            if total <= cap:
                break
            name, block = rendered[index]
            if BLOCK_PRIORITY.get(name, 3) == 1 or not block:
                continue
            excess = total - cap
            keep = max(0, len(block) - excess)
            rendered[index] = (name, block[:keep].rstrip())
            total -= len(block) - len(rendered[index][1])
            sizes[name] = len(rendered[index][1])
            trimmed.append(name + ":truncated")
    if total > cap:
        # 极端小预算或关键块本身过长时，继续压缩事实/约束等中间块；标题定位与末尾写作提醒优先保留。
        for index in range(len(rendered) - 1, -1, -1):
            if total <= cap:
                break
            name, block = rendered[index]
            if name in ("标题与定位", "写作提醒") or not block:
                continue
            excess = total - cap
            keep = max(0, len(block) - excess)
            rendered[index] = (name, block[:keep].rstrip())
            total -= len(block) - len(rendered[index][1])
            sizes[name] = len(rendered[index][1])
            if (name + ":truncated") not in trimmed:
                trimmed.append(name + ":truncated")
    text = "\n\n".join(block for _name, block in rendered if block)
    audit = {
        "system_chars": len(SECTION_SYSTEM_V2),
        "user_chars": len(text),
        "total_chars": len(text),
        "cap": cap,
        "blocks": sizes,
        "block_sizes": dict(sizes),
        "trimmed": trimmed,
        "dropped_blocks": list(trimmed),
    }
    return text, audit


# 兼容旧测试/旧调用的函数名。
def assemble_prompt_blocks(blocks: dict[str, str] | list[tuple[str, str]], *, total_cap: int = PROMPT_TOTAL_CHAR_CAP) -> tuple[str, dict[str, Any]]:
    return assemble_section_prompt(blocks, total_cap=total_cap)


def _compact_fact_lines(fact_sheet: dict | None) -> str:
    rows: list[str] = []
    for key, value in (fact_sheet or {}).items():
        if value in (None, "", [], {}):
            continue
        if isinstance(value, list):
            text = "、".join(str(item) for item in value[:6] if str(item).strip())
        elif isinstance(value, dict):
            text = "；".join(f"{k}={v}" for k, v in list(value.items())[:8])
        else:
            text = str(value)
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            rows.append(f"{key}：{text[:90]}")
    return "\n".join(rows) or "（未固化，以本标切片和本节必答要点为准）"


def _service_points(points: list[str]) -> str:
    from icg.domain.technical_rag_consume import is_low_information_fragment
    long_points: list[str] = []
    short_points: list[str] = []
    for raw in points or []:
        point = re.sub(r"\s+", " ", str(raw or "")).strip()
        compact = re.sub(r"[\s\W_]+", "", point)
        if not point:
            continue
        if len(compact) <= 8:
            if point not in short_points:
                short_points.append(point)
        elif not is_low_information_fragment(point) and point not in long_points:
            long_points.append(point)
    lines = [f"- {point[:180]}" for point in long_points[:10]]
    if short_points:
        lines.append("本节服务清单项：" + "、".join(short_points[:10]))
    return "\n".join(lines) or "（无）"


def _cross_text(cross_points: list[Any] | None) -> str:
    lines: list[str] = []
    for item in (cross_points or [])[:4]:
        if isinstance(item, dict):
            point = str(item.get("point") or "").strip()
            owner_number = str(item.get("owner_number") or "").strip()
            owner_title = str(item.get("owner_title") or "").strip()
        else:
            point = str(item or "").strip()
            owner_number = owner_title = ""
        if not point:
            continue
        owner = f"第{owner_number}节" if owner_number else (owner_title or "主责章节")
        lines.append(f"- “{point[:90]}”由{owner}详述；本节只用一句承接，例如“按{owner}确立的口径执行，本节从本职责角度明确衔接动作。”")
    return "\n".join(lines)


def _constraint_lines(rows: list[dict] | None) -> str:
    lines: list[str] = []
    for row in rows or []:
        text = str(row.get("extracted_summary") or row.get("text") or "").strip()
        if not text or _PROCEDURAL_CONSTRAINT.search(text):
            continue
        if text not in lines:
            lines.append(text)
    return "\n".join(f"- {line[:110]}" for line in lines[:4])


def _knowledge_map(knowledge_blocks: dict[str, str] | str | None) -> dict[str, str]:
    if isinstance(knowledge_blocks, str):
        return {"参考资料": knowledge_blocks.strip()} if knowledge_blocks.strip() else {}
    raw = knowledge_blocks or {}
    mapped: dict[str, str] = {}
    aliases = {"tender": "本标切片", "materials": "企业资料", "history": "写法范式"}
    for key, value in raw.items():
        text = str(value or "").strip()
        if text:
            mapped[aliases.get(str(key), str(key))] = text
    return mapped


def build_section_prompt(
    title: str,
    rows: list[dict] | None = None,
    task: dict | None = None,
    workflow: dict | None = None,
    knowledge_blocks: dict[str, str] | str | None = None,
    *,
    entry: dict | None = None,
    memory_block: str = "",
    path: str = "",
    fact_sheet: dict | None = None,
    blueprint: dict | None = None,
    memory: str = "",
    tender_text: str = "",
) -> tuple[str, dict[str, Any]]:
    """构建单节 USER Prompt。首行固定为 `标题：...`，写作提醒固定在最末尾。"""
    entry = dict(entry or blueprint or {})
    if fact_sheet is None:
        try:
            from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
            fact_sheet = prompt_fact_sheet_json(workflow)
        except Exception:
            fact_sheet = {}
    task_points = [str(point).strip() for point in ((task or {}).get("response_points") or []) if str(point or "").strip()]
    fact_values = {re.sub(r"[\s\W_*xX×]+", "", str(value or "")).lower() for value in (fact_sheet or {}).values()}
    task_points = [point for point in task_points if re.sub(r"[\s\W_*xX×]+", "", point).lower() not in fact_values]
    points = list(entry.get("own_points") or task_points)
    if not points:
        from icg.domain.technical_clause_role import is_section_constraint_row
        from icg.domain.technical_constraint_context import row_is_non_tech
        for row in rows or []:
            if is_section_constraint_row(row) or row_is_non_tech(row):
                continue
            text = str(row.get("score_item") or row.get("extracted_summary") or row.get("text") or "").strip()
            if text and text not in points:
                points.append(text)
    role = str(entry.get("role") or "core_solution")
    target_words = int(entry.get("target_words") or entry.get("word_target") or 1600)
    table = entry.get("table") if isinstance(entry.get("table"), dict) else {}
    if table.get("allowed"):
        from icg.domain.technical_blueprint import THEMES
        theme_label = THEMES.get(str(table.get("theme") or ""), {}).get("label") or "本节主题"
        expression = f"本节涉及{theme_label}，条目较多时可用一张表呈现（列名贴合本节业务），表外用自然段论述。"
    else:
        expression = "本节以自然段论述为主，确需罗列时用一组简短列表。"
    location_lines = [
        f"章节路径：{path or title}",
        f"本节角色：{role}",
        "表达建议：" + expression,
    ]
    memory_text = str(memory_block or memory or "").strip()
    constraints = str(tender_text or "").strip() or _constraint_lines(rows)
    blocks: list[tuple[str, str]] = [
        ("标题与定位", "\n".join(location_lines)),
        ("全局项目事实", _compact_fact_lines(fact_sheet)),
        ("本节必答要点", _service_points(points)),
    ]
    cross = _cross_text(entry.get("cross_points") or [])
    if cross:
        blocks.append(("他节详述", cross))
    if memory_text:
        blocks.append(("滚动记忆", memory_text))
    if constraints:
        blocks.append(("本节硬约束", constraints))
    knowledge_map = _knowledge_map(knowledge_blocks)
    for key in ("本标切片", "企业资料", "写法范式", "参考资料"):
        if knowledge_map.get(key):
            blocks.append((key, knowledge_map[key]))
    reminder = "\n".join([
        f"约 {target_words} 字，写完即止，不为凑字重复。",
        "首句直接写本节做法或承诺；他节详述内容只用一句承接。",
        "客观私有事实缺口写 [待人工补充：具体项]，不得编造。",
    ])
    blocks.append(("写作提醒", reminder))
    prefix = f"标题：{title}\n"
    body, audit = assemble_section_prompt(blocks, total_cap=max(200, user_prompt_budget() - len(prefix)))
    prompt = prefix + body
    audit["user_chars"] = len(prompt)
    audit["total_chars"] = len(prompt)
    return prompt, audit

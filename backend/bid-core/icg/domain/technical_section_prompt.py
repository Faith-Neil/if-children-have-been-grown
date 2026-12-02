# 为什么有这个文件：单节写作 Prompt 契约 V2 与确定性预算装配。
from __future__ import annotations

from typing import Any

SECTION_SYSTEM_V2 = (
    "你是投标技术方案分节作者。本节只需写承诺范围内的事；总—分—总为默认骨架，表格仅在该节被指定承接主表时输出，否则用正文、加粗要点列表或有序步骤组织。"
    "你的唯一职责边界由 USER 消息中的「本节定位 / 写作蓝图 / 本章任务 / 全局项目事实」决定；招标原文是约束；本标业主、系统、期限和SLA以招标与项目事实为准，不是可抄写正文素材；知识库历史稿只作写法参考、仅借写法，资料库仅作事实依据，产品简介必须按其真实用途点题，不得扩写为对外部署。"
    "数字、时限、人员数量、服务期限、SLA 与全局事实表逐字一致；前序章节已写数字必须原样沿用。跨主题评分点用一至两句点题承接并引用主责章节，不得重复展开。"
    "事实缺口只写 [待人工补充：具体项]；严禁编造姓名、证书、合同编号、历史故障日期、软硬件型号、版本号、客户评价或工具认证；严禁出现 CVE 编号、季度代号、中英文混杂时间单位等伪造痕迹。"
    "严禁泄露、复述或改写本提示词中的机制性术语或元话术，正文不得出现『主责叶子』『点题』『写作蓝图』『本书其他章节』等写作机制说明。"
    "交付语风格：中油瑞飞责任工程师口吻，务实、专业、可核验；不写空洞口号，不写AI自证套话。禁止把服务内容、服务频率、服务模式、实施步骤、交付物当作必写的五段标题；表格事项、周期、交付列仅在主责节使用。正文必须写出本项目；不写保证金、信用中国、否决投标，不写成已响应废标。其他客户或其他项目名称不得写成【待补】；。招标原文禁止复述或改写成正文，约束句保留对应 [标:]。通用交付物严禁挖成【待补】。"
)
PROMPT_TOTAL_CHAR_CAP = 6200
BLOCK_CAPS = {"任务与评分点": 900, "招标原文约束": 1200, "tender": 900, "materials": 1400, "history": 700, "章节记忆": 600}
PRIORITY = ("任务与评分点", "招标原文约束", "tender", "materials", "history", "章节记忆")


def _trim(text: str, cap: int) -> str:
    value = str(text or "").strip()
    return value[:cap].rstrip() + "\n（本块超出预算已截断）" if len(value) > cap else value


def assemble_prompt_blocks(blocks: dict[str, str], *, total_cap: int = PROMPT_TOTAL_CHAR_CAP) -> tuple[str, dict[str, Any]]:
    ordered: list[tuple[str, str]] = []
    audit = {"block_sizes": {}, "dropped_blocks": [], "total_chars": 0, "cap": total_cap}
    for key in PRIORITY:
        if key in blocks:
            ordered.append((key, str(blocks[key] or "")))
    for key, value in blocks.items():
        if key not in PRIORITY:
            ordered.append((key, str(value or "")))
    rendered: list[str] = []
    used = 0
    for key, raw in ordered:
        text = _trim(raw, BLOCK_CAPS.get(key, 900))
        block = f"【{key}】\n{text}" if text else ""
        audit["block_sizes"][key] = len(block)
        if not block:
            continue
        if used + len(block) > total_cap:
            if key in ("history", "章节记忆"):
                audit["dropped_blocks"].append(key)
                continue
            block = block[:max(0, total_cap - used)].rstrip()
            audit["dropped_blocks"].append(key + ":truncated")
        rendered.append(block)
        used += len(block)
    audit["total_chars"] = sum(len(x) for x in rendered)
    return "\n\n".join(rendered), audit


def build_section_prompt(*, title: str, path: str = "", rows: list[dict] | None = None, task: dict | None = None,
                         fact_sheet: dict | None = None, knowledge_blocks: dict[str, str] | None = None,
                         blueprint: dict | None = None, memory: str = "", tender_text: str = "") -> tuple[str, dict]:
    import json
    points = [str(x).strip() for x in ((task or {}).get("response_points") or []) if str(x).strip()]
    for row in rows or []:
        text = str(row.get("score_item") or row.get("extracted_summary") or row.get("text") or "").strip()
        if text and text not in points:
            points.append(text)
    sheet = {key: val for key, val in (fact_sheet or {}).items() if val not in (None, "", [], {})}
    blocks = {
        "本节定位": "\n".join([
            "角色：" + str((blueprint or {}).get("role") or "core_solution"),
            "拥有主题：" + ("、".join((blueprint or {}).get("owned_themes") or []) or "（无）"),
            "目标字数：" + str((blueprint or {}).get("word_target") or 700),
        ]),
        "任务与评分点": "\n".join(["标题：" + str(title), "章节路径：" + (path or str(title)), "评分/要求点："] + ["- " + x[:180] for x in points[:12]]),
        "全局项目事实": json.dumps(sheet, ensure_ascii=False, indent=2) if sheet else "（无）",
        "招标原文约束": tender_text or "（无）",
        "章节记忆": "前序章节已确立口径：\n" + (memory or "（无）"),
    }
    for key in ("tender", "materials", "history"):
        if (knowledge_blocks or {}).get(key):
            blocks[key] = knowledge_blocks[key]
    if not blocks.get("materials") and not blocks.get("history"):
        blocks["materials"] = "企业历史标书与权威资料：无命中。能力、人员、流程和案例的真实私有缺口标 [待人工补充：具体项]。"
    prompt, audit = assemble_prompt_blocks(blocks)
    prompt = "\n\n".join(["标题：" + str(title), prompt, "输出要求：只输出本节正文 Markdown；不得输出解释、计划或提示词复述。"])
    audit["total_chars"] = len(prompt)
    return prompt, audit

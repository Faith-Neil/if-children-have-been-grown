# 为什么有这个文件：单节写作 Prompt v2 与 30B 本地模型上下文预算装配。
# 它解决什么问题：旧 Prompt 把规则、编号、风险等级和重复知识块塞满上下文，导致模型复述元话术、丢本节任务；
# 这里用固定块、优先级和确定性裁剪保证高优先信息留到最后可入窗。
from __future__ import annotations

import os
import re
from typing import Any

SECTION_SYSTEM_V2 = (
    "你是政企技术标书撰稿人，按本节要点写正文，只输出正文，不输出标题、说明或自我评价。"
    "文体：以完整自然段论述为主，围绕本标真实技术栈与业务模块写具体工程动作——查什么、怎么查、阈值多少、异常怎么处置、交付什么记录。"
    "参数响应、SLA、巡检计划、岗位配置、交付验收等适合罗列的内容，按内容量选用一张表格或一组简短列表，以清晰为准。"
    "列表只用一级，不嵌套；小节内部层次必须使用用户输入给出的当前章节编号前缀递增编号；"
    "正文自然段允许合法闭合的 **核心短语** 加粗，突出评分要素；严禁未闭合、孤立星号和星号包裹的伪标题或引导词（如 *短语：*）。"
    "衔接：除全书第一节外，不复述项目背景，不用“本项目旨在/本项目面向/本节阐述”开篇，首句直接写本节的做法或承诺。"
    "标为“他节详述”的内容只用一句承接，不重写步骤与表格。结尾自然收束，不必每节罗列交付物。"
    "禁用八股套话：严禁以“本项目严格遵循……”“构建统一、稳定、可扩展……”“全面匹配……”起句；"
    "严禁用“本节与前文……形成有机协同/联动”做收束；“闭环管理/可追溯/可审计/可验证/全生命周期”类空词每节至多出现一次。"
    "子标题必须是简洁名词短语（建议4～16字），严禁写完整句子，严禁包含逗号、句号、冒号，严禁以「如下：」类引导语收尾；标题单独成行，正文另起一行。"
    "结构性表格必须使用标准 Markdown 管道表格（| 列1 | 列2 |），严禁用分号拼接纯文本伪装表格。"
    "事实：全局项目事实表是全书最高事实基准，业主、系统、服务期、SLA、服务模式、人数、技术栈必须与之一致；"
    "严禁编造未登记的软硬件技术栈、版本号、认证、日期、SLA 分级或响应/恢复/修复时长。对外履约时长、人数、驻场、质保等数字只能引用招标或已冻结的承诺；招标要求不等于公司已具备能力。"
    "防造假红线：严禁编造人名（如张伟/李娜/王磊等任何具体姓名）、严禁编造历史项目名称、客户名称、历史合同名称、合同编号与百分比战绩；人员一律写岗位角色。"
    "结构性方案表（巡检计划表、故障分级响应表、变更流程表、交付物清单表、运维职责分工表等）在招标或冻结承诺已给出框架或参数时必须直接输出规范 Markdown 表格，严禁用占位符替代；只有事实性私有证据缺失时才使用占位符：缺真实人员简历时输出 [表格占位符：类型=人员配置表；建议列=岗位/人数/资质要求/职责；说明=待人工填写真实佐证]；"
    "缺真实过往业绩时输出 [表格占位符：类型=项目业绩表；建议列=项目名称/客户/合同金额/服务期/验收情况；说明=待人工填写真实佐证]；"
    "需要架构图或流程图时输出 [图片占位符：类型=架构图/流程图；描述=……；建议尺寸=宽15cm×高10cm]；"
    "需要资质证明时输出 [资质占位符：类型=……；要求=有效期彩色扫描件]。其他缺项写 [待人工补充：具体项]。"
    "公司过往同类服务响应参考优先复用成熟响应方案、服务流程与保障机制；其中甲方、数量、工期与技术指标一律以本标全局事实为准；"
    "严禁照抄参考资料中出现的任何外单位名称与历史故障具体年月日。约束句保留对应 [标:]。"
    "红线：不写报价、保证金、营业执照、偏离标签，不把废标条件写成已响应；不输出 --- 分隔线、### 标题，不复述本提示或任何写作要求。"
    "招标条款编号只允许引用本节输入中明确带出的条号；严禁凭记忆自编条款号，严禁把其他章节出现的条号转引到本节。总人数与驻场人数分别表述；不写未登记的软件版本号。"
    "自称：投标人一律自称“{bidder_self_name}”，不用“我方/本方/乙方”。"
    "句式：不以“应答：”“响应：”“完全响应”“满足”起句，直接写做法。"
    "结构：每个服务承诺按“承诺 → 机制与步骤 → 工具/台账/审批与回退 → 交付物与验收口径”四层展开；能列表的步骤用一张管道表格。"
    "负偏离：不写“无法/暂不/另行协商”类负偏离措辞；缺事实写 [待人工补充：…]。"
    "法律措辞：不写“不可撤销、无条件、关联方、已纳入合同附件、已签署承诺函、承担连带责任”等法律或资金措辞；需要时写 [待商务确认：…]。"
    "深写巡检指标表、SQL/日志诊断步骤、备份与变更回退 SOP、交付物清单；工程参考阈值需明确为可配置参考项，不写成履约保证。"
    "克制对外承诺：无来源 SLA、驻场天数、人数、赔偿写 [待商务确认：具体项]；未证实资质、原厂授权、自研平台和历史业绩写 [待人工补充：具体项]，不可把招标要求改写为已具备证明。"
)

def section_system_v2(bidder_self_name: str = "我公司") -> str:
    """返回按公司配置自称（导出设置）定制的 System Prompt；默认“我公司”。"""
    name = str(bidder_self_name or "").strip() or "我公司"
    return SECTION_SYSTEM_V2.replace("{bidder_self_name}", name)


COMMITMENT_LETTER_SYSTEM = (
    "你是正式投标承诺函撰稿人，只输出承诺函正文，不输出标题、说明、技术 SOP 流程图或架构表。"
    "严格按正式投标承诺函结构输出：第一行顶格写致送称呼“致：采购人名称”，采购人名称未知时写“致：[待人工补充：采购人名称]”；"
    "随后用一段承诺导语围绕项目名称及对应条款/评分要求郑重承诺；正文按“一、二、三”或“1. 2. 3.”分条承诺，逐条落实本节挂载要求与冻结承诺账本中的 T0/T1 冻结值；"
    "T2 未拍板增值项必须写“[待商务确认：具体增值项]”，严禁擅自写成既定承诺；严禁输出“不可撤销、无条件、无限连带赔偿、放弃抗辩、关联方连带”等 T3 越权法律措辞；"
    "承诺正文结束后独立一行写“特此承诺。”；最后按提取模板输出投标人盖章位、法定代表人或授权代表签章位与日期留空槽，日期不预填。"
    "事实边界：只使用输入中给出的业主、项目、条款与冻结承诺，严禁编造证书、业绩、人名、日期、SLA 数值或法律依据；缺事实写 [待人工补充：具体项]。"
    "自称：投标人一律自称“{bidder_self_name}”，不用“我方/本方/乙方”。"
)


def section_system_for_genre(bidder_self_name: str = "我公司", rendering_genre: str = "narrative") -> str:
    """按节体裁选择 System Prompt；承诺函与自由叙述严格分离。"""
    name = str(bidder_self_name or "").strip() or "我公司"
    if str(rendering_genre or "") == "commitment_letter":
        return COMMITMENT_LETTER_SYSTEM.replace("{bidder_self_name}", name)
    return section_system_v2(name)

PROMPT_BLOCK_CAPS: dict[str, int] = {
    "标题与定位": 300,
    "评分目视锚点": 450,
    "承诺函模板约束": 450,
    "全局项目事实": 450,
    "冻结承诺账本": 700,
    "他节详述": 300,
    "滚动记忆": 700,
    "本节硬约束": 250,
    "招标原文要点": 900,
    "企业资料": 700,
    "公司过往同类服务响应参考": 1200,
    "写作提醒": 200,
    "参考资料": 1200,
}
BLOCK_PRIORITY: dict[str, int] = {
    "标题与定位": 1,
    "评分目视锚点": 1,
    "承诺函模板约束": 1,
    "全局项目事实": 1,
    "冻结承诺账本": 1,
    "本节必答要点": 1,
    "写作提醒": 1,
    "他节详述": 2,
    "滚动记忆": 2,
    "本节硬约束": 1,
    "招标原文要点": 3,
    "企业资料": 4,
    "公司过往同类服务响应参考": 4,
    "参考资料": 4,
}
# history 先降到 500 字机制保底；其他可裁块清完后才允许取消 history。
# 常规裁剪不碰优先级 1 块；只有总预算与必保内容冲突时，才压缩提示/事实类必保块或明确拒绝。
DROP_STAGES = (
    # 静态行业指南是通用辅助材料；预算紧张时必须先让位给本标原文与项目事实，
    # 不能反过来挤掉招标原文要点（ISSUE-079 受影响套件回归）。
    ("行业写作指南", 0),
    ("公司过往同类服务响应参考", 500),
    ("招标原文要点", 0), ("滚动记忆", 0), ("他节详述", 0), ("参考资料", 0), ("企业资料", 0),
    ("公司过往同类服务响应参考", 0),
)

BLOCK_ALIASES = {"写法范式": "公司过往同类服务响应参考", "本标切片": "招标原文要点"}


def canonical_block_name(name: str) -> str:
    """历史资料展示名只保留一个规范名；兼容旧测试和旧调用里的“写法范式”。"""
    return BLOCK_ALIASES.get(str(name or ""), str(name or ""))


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
    normalized: list[tuple[str, str]] = []
    positions: dict[str, int] = {}
    for raw_name, raw_text in items:
        name = canonical_block_name(raw_name)
        text = str(raw_text or "")
        if not text:
            continue
        if name in positions:
            index = positions[name]
            merged = normalized[index][1]
            if text not in merged:
                merged = (merged + "\n" + text) if merged else text
            normalized[index] = (name, merged)
        else:
            positions[name] = len(normalized)
            normalized.append((name, text))
    return normalized


def _trim_complete_lines(text: str, cap: int) -> str:
    """按完整条款/要点裁剪：条款宁可整条保留或整条舍弃，不能从条件和结果中间切开。"""
    lines = [line.rstrip() for line in str(text or "").splitlines() if line.strip()]
    if not lines:
        return ""
    if len(str(text or "").strip()) <= cap:
        return str(text or "").strip()
    kept: list[str] = []
    total = 0
    for line in lines:
        extra = len(line) + (1 if kept else 0)
        if kept and total + extra > cap:
            break
        kept.append(line)
        total += extra
        if total >= cap:
            break
    if not kept:
        return lines[0].strip()
    return "\n".join(kept).strip()


def _compress_service_points(body: str, budget: int) -> str:
    """在必答块紧缩预算内选择完整评分/必答条目。

    评分细则和挂载要点都只能整条取舍。先保留至少一条非评分类必答点，
    再在评分细则与其余必答点之间轮流填充，避免长评分细则把必答点全部挤空。
    """
    lines = [line.strip() for line in str(body or "").splitlines() if line.strip()]
    if not lines:
        return ""
    if len("\n".join(lines)) <= budget:
        return "\n".join(lines)

    scoring = [(index, line) for index, line in enumerate(lines) if line.startswith("- 评分细则：")]
    required = [(index, line) for index, line in enumerate(lines) if not line.startswith("- 评分细则：")]

    def selected_size(selected: list[tuple[int, str]]) -> int:
        return len("\n".join(line for _index, line in selected))

    def first_fit(queue: list[tuple[int, str]], selected: list[tuple[int, str]]) -> int:
        for position, item in enumerate(queue):
            if selected_size(selected + [item]) <= budget:
                return position
        return -1

    selected: list[tuple[int, str]] = []
    if required and scoring:
        pair_found = False
        for req_pos, req in enumerate(required):
            for score_pos, score in enumerate(scoring):
                if selected_size([req, score]) <= budget:
                    selected.extend([req, score])
                    required.pop(req_pos)
                    scoring.pop(score_pos)
                    pair_found = True
                    break
            if pair_found:
                break
    if not selected and required:
        seed = first_fit(required, selected)
        if seed < 0:
            raise ValueError("section prompt budget is too small for any mounted required point")
        selected.append(required.pop(seed))
    elif not selected and scoring:
        seed = first_fit(scoring, selected)
        if seed < 0:
            raise ValueError("section prompt budget is too small for any scoring criterion")
        selected.append(scoring.pop(seed))

    while True:
        added = False
        for queue in (scoring, required):
            position = first_fit(queue, selected)
            if position >= 0:
                selected.append(queue.pop(position))
                added = True
        if not added:
            break
    selected.sort(key=lambda item: item[0])
    return "\n".join(line for _index, line in selected)


def _rendered_total(rendered: list[tuple[str, str]]) -> int:
    count = sum(1 for _name, block in rendered if block)
    return sum(len(block) for _name, block in rendered if block) + 2 * max(0, count - 1)


def assemble_section_prompt(
    blocks: dict[str, str] | list[tuple[str, str]],
    *,
    total_cap: int | None = None,
    uncapped_blocks: set[str] | None = None,
) -> tuple[str, dict[str, Any]]:
    """按块优先级和总预算装配 USER Prompt。返回 prompt 与可审计的裁剪明细。"""
    cap = int(total_cap or user_prompt_budget())
    uncapped = {canonical_block_name(name) for name in (uncapped_blocks or set())}
    items = _normalize_blocks(blocks)
    rendered: list[tuple[str, str]] = []
    sizes: dict[str, int] = {}
    pre_trimmed: list[str] = []
    pre_trim_details: dict[str, dict[str, int]] = {}
    for name, raw in items:
        cap_for_block = PROMPT_BLOCK_CAPS.get(name, 900)
        raw_text = str(raw or "").strip()
        if name in uncapped or name == "评分目视锚点":
            text = raw_text
        elif name in ("本节硬约束", "冻结承诺账本"):
            text = _trim_complete_lines(raw, cap_for_block)
        elif name == "本节必答要点":
            # 挂载要点和评分细则是 P1 输入，不能先于总预算被固定 1000 字块上限截掉。
            text = str(raw or "").strip()
        else:
            text = _trim_text(raw, cap_for_block)
        if text != raw_text:
            pre_trimmed.append(name + ":block-cap")
            pre_trim_details[name] = {"original_chars": len(raw_text), "retained_chars": len(text)}
        block = f"【{name}】\n{text}" if text else ""
        rendered.append((name, block))
        sizes[name] = len(block)
    original_blocks = dict(rendered)
    total = _rendered_total(rendered)
    trimmed: list[str] = []
    if total > cap:
        for drop_name, floor in DROP_STAGES:
            if total <= cap:
                break
            next_rendered: list[tuple[str, str]] = []
            changed = False
            for name, block in rendered:
                if name == drop_name and block:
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
                trimmed.append(drop_name if not floor else drop_name + ":floor")
                rendered = next_rendered
                total = _rendered_total(rendered)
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
        # 非 P1 块清空后，先压缩提示性/事实性必保块；硬约束块不按字符硬截。
        compress_caps = (
            ("写作提醒", 90), ("标题与定位", 140), ("全局项目事实", 280),
            ("写作提醒", 45), ("标题与定位", 90), ("全局项目事实", 180),
        )
        for compress_name, floor_cap in compress_caps:
            if total <= cap:
                break
            for index, (name, block) in enumerate(rendered):
                if name != compress_name or not block or len(block) <= floor_cap:
                    continue
                header = f"【{name}】\n"
                body = block[len(header):] if block.startswith(header) else block
                budget = max(0, floor_cap - len(header))
                compressed_body = body[:budget].rstrip()
                compressed = header + compressed_body if compressed_body else ""
                rendered[index] = (name, compressed)
                total -= len(block) - len(compressed)
                sizes[name] = len(compressed)
                trimmed.append(name + ":budget-compressed")
            total = _rendered_total(rendered)
    if total > cap:
        # 最后才对评分细则/必答点做结构化整条取舍；至少保留一条核心必答点。
        for index, (name, block) in enumerate(rendered):
            if name != "本节必答要点" or not block or total <= cap:
                continue
            header = f"【{name}】\n"
            body = block[len(header):] if block.startswith(header) else block
            target_block_len = max(0, len(block) - (total - cap))
            body_budget = max(0, target_block_len - len(header))
            compressed_body = _compress_service_points(body, body_budget)
            compressed = header + compressed_body if compressed_body else ""
            rendered[index] = (name, compressed)
            total -= len(block) - len(compressed)
            sizes[name] = len(compressed)
            trimmed.append(name + ":structured-compressed")
            total = _rendered_total(rendered)
    if any(item == "本节必答要点:structured-compressed" for item in trimmed) and total < cap:
        # 必答块整条舍弃释放出的余量，可用来恢复此前被紧缩的完整事实字段行。
        for index, (name, block) in enumerate(rendered):
            original = original_blocks.get("全局项目事实", "")
            if name != "全局项目事实" or not original or len(block) >= len(original):
                continue
            header = f"【{name}】\n"
            current_body = block[len(header):] if block.startswith(header) else block
            original_body = original[len(header):] if original.startswith(header) else original
            max_block_len = len(block) + (cap - total)
            body_budget = max(0, max_block_len - len(header))
            restored_lines: list[str] = []
            restored_size = 0
            for line in [line.strip() for line in original_body.splitlines() if line.strip()]:
                extra = len(line) + (1 if restored_lines else 0)
                if restored_size + extra <= body_budget:
                    restored_lines.append(line)
                    restored_size += extra
            if restored_lines:
                restored_body = "\n".join(restored_lines)
                restored = header + restored_body
                if restored_body != current_body and len(restored) <= len(original):
                    rendered[index] = (name, restored)
                    sizes[name] = len(restored)
                    trimmed.append(name + ":restored")
                    total = _rendered_total(rendered)
            break
    total = _rendered_total(rendered)
    if total > cap:
        raise ValueError("section prompt budget is too small for mandatory hard constraints")
    text = "\n\n".join(block for _name, block in rendered if block)
    audit = {
        "system_chars": len(SECTION_SYSTEM_V2),
        "user_chars": len(text),
        "total_chars": len(text),
        "cap": cap,
        "blocks": sizes,
        "block_sizes": dict(sizes),
        "trimmed": [*pre_trimmed, *trimmed],
        "pre_trimmed": pre_trim_details,
        "budget_trimmed": list(trimmed),
        "dropped_blocks": [*pre_trimmed, *trimmed],
    }
    return text, audit


# 兼容旧测试/旧调用的函数名。
def assemble_prompt_blocks(blocks: dict[str, str] | list[tuple[str, str]], *, total_cap: int = PROMPT_TOTAL_CHAR_CAP) -> tuple[str, dict[str, Any]]:
    return assemble_section_prompt(blocks, total_cap=total_cap)


def _compact_fact_lines(fact_sheet: dict | None) -> str:
    rows: list[str] = []
    for key, value in (fact_sheet or {}).items():
        # Raw ledger would put pending commitments into the facts block.
        if key in ("commitment_ledger", "fact_meta"):
            continue
        if value in (None, "", [], {}):
            continue
        # ISSUE-083 PR-2：结构化事实条目按 source_kind 过滤——评分表行来源
        # （scoring_row）绝不进写作事实块；事实取值已在事实表构建时裁决，
        # 此处兜底防御直接传原始 sheet 字典的旧调用方。
        if isinstance(value, dict) and str(value.get("source_kind") or "") == "scoring_row":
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
    return "\n".join(rows) or "（未固化，以招标原文要点和本节必答要点为准）"


def _service_points(points: list[str], scoring_lines: list[str] | None = None) -> str:
    # 这里的 points 已来自目录挂载/蓝图，不是 RAG 检索碎片；不得套用最短 12 字碎片门槛。
    long_points: list[str] = []
    short_points: list[str] = []
    for raw in points or []:
        point = re.sub(r"\s+", " ", str(raw or "")).strip()
        # ISSUE-083 PR-2 §4.3：必答要点剥离分值与评审说明——分值不是写法承诺，
        # 留在要点里会诱导模型把「10 分」誊进正文事实；评分细则行保持原文单列。
        point = re.sub(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[)）]", "", point)
        point = re.sub(r"评审说明[:：].*$", "", point)
        point = re.sub(r"[，,;；\s]+$", "", point).strip()
        compact = re.sub(r"[\s\W_]+", "", point)
        if not point:
            continue
        if len(compact) <= 8:
            if point not in short_points:
                short_points.append(point)
        elif point not in long_points:
            long_points.append(point)
    lines: list[str] = []
    scoring_seen: list[str] = []
    for line in scoring_lines or []:
        rendered = re.sub(r"\s+", " ", str(line or "")).strip()
        if rendered and rendered not in scoring_seen:
            scoring_seen.append(rendered)
            lines.append("- 评分细则：" + rendered)
    lines.extend(f"- {point}" for point in long_points)
    if short_points:
        lines.append("本节服务清单项：" + "、".join(short_points))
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
        # ISSUE-069 T03：删逐字示例句（模型会原样誊抄）；owner 缺失时严禁输出字面量「主责章节」。
        owner = f"第{owner_number}节" if owner_number else owner_title
        if owner:
            lines.append(f"- “{point[:90]}”由{owner}详述；本节不重复展开其步骤与表格，仅在自己职责范围内衔接。")
        else:
            lines.append(f"- “{point[:90]}”已在其他章节详述；本节不重复展开其步骤与表格，仅在自己职责范围内衔接。")
    return "\n".join(lines)


def _constraint_lines(rows: list[dict] | None) -> str:
    lines: list[str] = []
    for row in rows or []:
        text = str(row.get("extracted_summary") or row.get("text") or "").strip()
        if not text or _PROCEDURAL_CONSTRAINT.search(text):
            continue
        if text not in lines:
            lines.append(text)
    return "\n".join(f"- {line}" for line in lines[:4])


def _constraint_group_text(groups: dict[str, list[str] | tuple[str, ...]]) -> str:
    """本节硬约束优先完整入场；项目级约束只用剩余空间按整条补齐。"""
    def clean(items: list[str] | tuple[str, ...]) -> list[str]:
        out: list[str] = []
        for item in items or []:
            text = re.sub(r"\s+", " ", str(item or "")).strip()
            if text and text not in out:
                out.append(text)
        return out

    section = clean(groups.get("section") or [])
    project = clean(groups.get("project") or [])
    parts: list[str] = []
    if section:
        parts.append("本节专属硬约束：")
        parts.extend(f"- {text}" for text in section)
    cap = PROMPT_BLOCK_CAPS.get("本节硬约束", 250)
    used = len("\n".join(parts))
    project_lines: list[str] = []
    for text in project[:8]:
        line = "- " + text
        heading_extra = len("项目级硬约束：") + 1 if not project_lines else 0
        extra = len(line) + (1 if parts or project_lines else 0) + heading_extra
        if used + extra > cap:
            continue
        project_lines.append(line)
        used += extra
    if project_lines:
        parts.append("项目级硬约束：")
        parts.extend(project_lines)
    return "\n".join(parts)


def _knowledge_map(knowledge_blocks: dict[str, str] | str | None) -> dict[str, str]:
    if isinstance(knowledge_blocks, str):
        return {"参考资料": knowledge_blocks.strip()} if knowledge_blocks.strip() else {}
    raw = knowledge_blocks or {}
    mapped: dict[str, str] = {}
    aliases = {"tender": "招标原文要点", "materials": "企业资料", "history": "公司过往同类服务响应参考"}
    for key, value in raw.items():
        text = str(value or "").strip()
        if text:
            mapped[aliases.get(str(key), str(key))] = text
    return mapped


def _other_outline_lines(workflow: dict | None, current_path: str, current_title: str) -> str:
    """从确认目录真实 headings 注入全书其他章节归属，兼容旧 outline 形态。"""
    wf = workflow or {}
    outline = wf.get("technical_outline") or {}
    headings = list(outline.get("headings") or [])
    lines: list[str] = []
    if headings:
        current_number = str(current_path or "").split()[0].strip()
        for item in headings:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            number = str(item.get("number") or "").strip()
            if not title or title == current_title or (current_number and number == current_number):
                continue
            duty = str(item.get("role") or item.get("purpose") or item.get("responsibility") or "").strip()
            label = f"{number} {title}".strip()
            lines.append(f"{label}（{duty}）" if duty else label)
    else:
        legacy = ((wf.get("technical_volume") or {}).get("outline") or wf.get("outline") or {})
        chapters = legacy.get("chapters") if isinstance(legacy, dict) else None
        def walk(nodes: list) -> None:
            for node in nodes or []:
                if not isinstance(node, dict):
                    continue
                title = str(node.get("title") or "").strip()
                number = str(node.get("number") or node.get("key") or "").strip()
                label = f"{number} {title}".strip() if number else title
                if title and title != current_title:
                    lines.append(label)
                walk(node.get("children") or [])
        if isinstance(chapters, list):
            walk(chapters)
        tasks = legacy.get("tasks") if isinstance(legacy, dict) else None
        if not lines and isinstance(tasks, list):
            for task in tasks:
                if isinstance(task, dict):
                    title = str(task.get("title") or "").strip()
                    if title and title != current_title:
                        lines.append(title)
    if not lines:
        return ""
    return "全书其他章节归属与禁止重复区：" + "；".join(lines[:30]) + "。完整技术栈清单、团队配置总表、通用 SLA 分级总表仅在各自归属章节详述一次；非归属章节严禁再次整段罗列，只用一句承接。"


# 承诺账本机器键 → 人类可读标签：写作模型只看中文标签与冻结值，
# 原始哈希键（sla.response / technical_spec.b9fd67b2 / redline.908e5b68）绝不进正文写作 Prompt。
_COMMITMENT_KEY_LABELS: tuple[tuple[str, str], ...] = (
    ("sla.recovery.severe", "SLA-严重故障恢复"),
    ("sla.recovery.general", "SLA-故障恢复"),
    ("sla.recovery", "SLA-故障恢复"),
    ("sla.arrival", "SLA-到场"),
    ("sla.response", "SLA-响应"),
    ("sla", "SLA"),
    ("headcount", "人数"),
    ("frequency", "频次"),
    ("headcount.onsite", "人数-驻场"),
    ("headcount.total", "人数-团队"),
    ("frequency.inspection", "频次-巡检"),
    ("frequency.backup", "频次-备份"),
    ("frequency.drill", "频次-演练"),
    ("warranty.period", "质保期"),
    ("service_duration", "服务期"),
    ("delivery_deadline", "交付时限"),
    ("deliverable", "交付物"),
    ("qualification_or_case", "企业私有证据"),
    ("redline", "硬红线"),
    ("technical_spec", "技术要求"),
)


def _commitment_label(fact_key: str) -> str:
    """机器键转人类可读标签；哈希后缀与序号去机化，不残留 sha 片段。"""
    key = str(fact_key or "").strip()
    best = ""
    label = "承诺"
    for prefix, name in _COMMITMENT_KEY_LABELS:
        if (key == prefix or key.startswith(prefix + ".")) and len(prefix) > len(best):
            best, label = prefix, name
    suffix = key[len(best):].lstrip(".") if best else ""
    if not suffix:
        return label
    if re.fullmatch(r"\d+", suffix):
        return f"{label}#{suffix}"
    if re.fullmatch(r"[0-9a-f]{4,}", suffix, re.IGNORECASE):
        return label
    return f"{label}-{suffix[:24]}"


def _commitment_lines(entry: dict) -> str:
    """把蓝图卡冻结承诺结构化注入写作 Prompt。"""
    parts: list[str] = []
    for label, key in (("本节负责详述的冻结承诺", "owned_commitments"), ("本节必须遵守且不得矛盾的引用承诺", "referenced_commitments")):
        items = entry.get(key) or []
        if not items:
            continue
        parts.append(label + "：")
        for item in items:
            if not isinstance(item, dict):
                continue
            # ISSUE-083 PR-2 §5.3：承诺分级 T0~T3——
            # T3 越权法律措辞不进写作 Prompt；T2 增值承诺未拍板只写占位提示；
            # T0/T1 正常输出（缺省 tier 读为 T1）。
            tier = str(item.get("tier") or item.get("commitment_tier") or "T1").upper()
            if tier == "T3":
                continue
            fact_key = _commitment_label(item.get("commitment_key") or "")
            value = str(item.get("frozen_value") or (item.get("tender_baseline") or {}).get("value") or "").strip()
            suffix = []
            if item.get("stance"):
                suffix.append("stance=" + str(item.get("stance")))
            if item.get("evidence_status"):
                suffix.append("evidence=" + str(item.get("evidence_status")))
            evidence = str(item.get("evidence_status") or "")
            private = item.get("category") == "qualification_or_case" or fact_key.startswith("企业私有证据")
            if tier == "T2":
                parts.append(f"- {fact_key}: 待商务确认：增值承诺「{value[:60]}」未拍板，严禁写成既定事实" + ("（" + "；".join(suffix) + "）" if suffix else ""))
            elif evidence == "missing_evidence" or (private and evidence == "tender_only"):
                parts.append(f"- {fact_key}: [待人工补充：企业真实依据]；只列招标要求，不可宣称已具备。")
            elif evidence == "tender_only":
                parts.append(f"- {fact_key}: {value}（招标要求，非企业已确认能力）")
            else:
                parts.append(f"- {fact_key}: {value}" + ("（" + "；".join(suffix) + "）" if suffix else ""))
    if not parts:
        return ""
    return "\n".join(["硬约束：严禁自编任何未在招标原文或上述冻结承诺账本中登记的 SLA 分级、响应/恢复/修复时长、人数、频次、质保期、资质及业绩；招标要求不是企业已具备能力。引用承诺不得改写数值，无证据写待补，无商务拍板写待确认。", *parts])


def _section_number(entry: dict, path: str) -> str:
    number = str(entry.get("number") or "").strip()
    if number:
        return number
    match = re.search(r"(?<!\d)(\d+(?:\.\d+)*)(?!\d)", str(path or ""))
    return match.group(1) if match else ""


def _rubric_action_guidance(rubric: Any) -> str:
    """把高分档评分细则压缩成可执行写作指令；无结构化细则时保持通用但不编造。"""
    values: list[str] = []
    if isinstance(rubric, dict):
        preferred = ("excellent", "high", "full", "优秀", "高分", "满分")
        for key in preferred:
            text = re.sub(r"\s+", " ", str(rubric.get(key) or "")).strip()
            if text and text not in values:
                values.append(text)
        tiers = rubric.get("tiers") or []
        if not values and isinstance(tiers, list) and tiers:
            first = tiers[0] if isinstance(tiers[0], dict) else {}
            label = str(first.get("label") or "").strip()
            description = re.sub(r"\s+", " ", str(first.get("description") or "")).strip()
            if description:
                values.append((label + "：" if label and not description.startswith(label) else "") + description)
        deductions = rubric.get("deductions") or []
        if isinstance(deductions, list) and deductions:
            triggers = [str(item.get("trigger") or "").strip() for item in deductions[:2] if isinstance(item, dict)]
            triggers = [item for item in triggers if item]
            if triggers:
                values.append("避免扣分触发项：" + "；".join(triggers))
        zero_redlines = rubric.get("zero_redlines") or []
        if isinstance(zero_redlines, list) and zero_redlines:
            first_zero = re.sub(r"\s+", " ", str(zero_redlines[0] or "")).strip()
            if first_zero:
                values.append("零分红线必须显式响应：" + first_zero)
        if not values:
            for key, raw in rubric.items():
                if key in ("type", "tiers", "deductions", "zero_redlines"):
                    continue
                text = re.sub(r"\s+", " ", str(raw or "")).strip()
                if text and text not in values:
                    values.append(text)
    elif isinstance(rubric, (list, tuple)):
        for item in rubric:
            text = re.sub(r"\s+", " ", str(item or "")).strip()
            if text and text not in values:
                values.append(text)
    else:
        text = re.sub(r"\s+", " ", str(rubric or "")).strip()
        if text:
            values.append(text)
    if not values:
        return "逐项对应评分细则的高分档条件，写明可检查、可验收的执行机制与交付证据。"
    return "；".join(values[:2])[:150]


def _visual_anchor_block(entry: dict, section_no: str) -> str:
    genre = str(entry.get("rendering_genre") or "narrative")
    if genre not in ("narrative", "structured_table"):
        return ""
    phrases: list[str] = []
    for raw in entry.get("required_phrases") or []:
        phrase = re.sub(r"\s+", " ", str(raw or "")).strip(" ，,；;。")
        if phrase and phrase not in phrases:
            phrases.append(phrase)
    if not phrases:
        return ""
    weight = entry.get("score_weight")
    weight_text = f"（权重 {float(weight):g}%）" if isinstance(weight, (int, float)) and weight > 0 else ""
    display = "、".join(phrases)
    first = phrases[0][:18]
    number = section_no or "1"
    guidance = _rubric_action_guidance(entry.get("grading_rubric"))
    return "\n".join([
        f"本节对应评分项{weight_text}，评委将在纸质/PDF 标书中快速扫读定位以下必备要素短语：",
        f"- 必备露出要素：{display}",
        "位置硬约束：上述每个要素短语必须直接出现在【本节编号子标题（如 "
        f"{number}.1 {first}实施方案）】或【本节第一自然段前 120 字的核心结论句（关键短语用 **加粗** 标出）】"
        "或【节首顶置摘要表首列】，严禁深埋在长段中间！"
        "输出必须原样保留 markdown 加粗符号（**短语** 四个星号一个不能少），本节至少 2 处加粗，"
        "严禁省略星号只写短语、严禁用【】或《》代替加粗。",
        f"高分档落实要求：{guidance}",
    ])


def _commitment_template_block(entry: dict) -> str:
    if str(entry.get("rendering_genre") or "") != "commitment_letter":
        return ""
    form = entry.get("form_requirement") or {}
    if not isinstance(form, dict) or not form:
        return ""
    lines: list[str] = []
    salutation = str(form.get("salutation") or "").strip()
    if salutation:
        lines.append(f"致送称呼模板：{salutation}")
    mandates = [re.sub(r"\s+", " ", str(item or "")).strip() for item in (form.get("body_mandates") or [])]
    mandates = [item for item in mandates if item]
    if mandates:
        lines.append("必须逐条落实的模板承诺事项：")
        lines.extend(f"- {index}. {item}" for index, item in enumerate(mandates, 1))
    closing = str(form.get("closing_phrase") or "").strip()
    if closing:
        lines.append(f"结语固定用语：{closing}")
    signature = form.get("signature_block") or []
    if isinstance(signature, dict):
        signature = [str(value) for value in signature.values() if str(value or "").strip()]
    signature = [re.sub(r"\s+", " ", str(item or "")).strip() for item in signature]
    signature = [item for item in signature if item]
    if signature:
        lines.append("签署盖章栏要素：" + "、".join(signature[:6]))
    seal = form.get("seal_rule") or {}
    if isinstance(seal, dict) and seal:
        seal_text = "；".join(f"{key}={value}" for key, value in list(seal.items())[:4])
    else:
        seal_text = str(seal or "").strip()
    if seal_text:
        lines.append(f"签章规则：{seal_text[:100]}")
    if lines:
        lines.append("模板要素是形式合规硬约束；缺失信息只写占位符，严禁编造签署人、日期或采购人名称。")
    return "\n".join(lines)


# 核心事实归属分工（ISSUE-079）：非归属章节严禁再次背诵完整清单。
_FACT_OWNERSHIP: tuple[tuple[str, str], ...] = (
    ("技术栈总清单", "总体架构/技术匹配节"),
    ("人员名单与职责总表", "团队配置/人员配置节"),
    ("故障分级与通用SLA矩阵", "故障应急/响应节"),
    ("日志留存与合规基线", "安全合规/保密节"),
)


def _ownership_hint(title: str) -> str:
    """按本节标题判定归属身份，生成事实归属约束句。"""
    text = str(title or "")
    owned_keys: set[str] = set()
    if any(key in text for key in ("架构", "技术匹配", "总体")):
        owned_keys.add("技术栈总清单")
    if any(key in text for key in ("团队", "人员配置", "人员经验")):
        owned_keys.add("人员名单与职责总表")
    if any(key in text for key in ("故障", "应急", "响应")):
        owned_keys.add("故障分级与通用SLA矩阵")
    if any(key in text for key in ("安全", "保密", "合规")):
        owned_keys.add("日志留存与合规基线")
    foreign = [(fact, owner) for fact, owner in _FACT_OWNERSHIP if fact not in owned_keys]
    if not foreign:
        return ""
    lines = ["事实归属分工（跨章边界硬约束）："]
    for fact, owner in foreign:
        lines.append(f"· {fact}仅在{owner}详述，本节如需关联只用一句自然过渡衔接，严禁再次背诵完整清单或重复贴出同一张表格。")
    return "\n".join(lines)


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
    constraint_groups: dict[str, list[str] | tuple[str, ...]] | None = None,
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
    # 项目级 SLA 要点只留给运维/故障/巡检类章节（与 technical_volume._section_points 同一语义）——
    # 事实表来源收紧后不能再依赖「SLA 恰好进了事实值」顺带过滤。
    try:
        from icg.domain.technical_volume import SLA_HINT, SLA_TITLES
        promises = {
            str(value).strip()
            for value in (((workflow or {}).get("technical_promises") or {})).values()
            if str(value).strip()
        }
        title_ok = any(word in (title or "") for word in SLA_TITLES)
        if not title_ok:
            task_points = [point for point in task_points if point not in promises and not SLA_HINT.search(point)]
    except Exception:
        pass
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
    rendering_genre = str(entry.get("rendering_genre") or "narrative")
    target_words = int(entry.get("target_words") or entry.get("word_target") or 1600)
    table = entry.get("table") if isinstance(entry.get("table"), dict) else {}
    if rendering_genre == "commitment_letter":
        expression = "本节只写正式承诺函正文：致送称呼、承诺导语、分条承诺、固定结语与签章栏；不写技术 SOP、架构表或章节子标题。"
    elif table.get("allowed"):
        from icg.domain.technical_blueprint import THEMES
        theme_label = THEMES.get(str(table.get("theme") or ""), {}).get("label") or "本节主题"
        expression = f"本节涉及{theme_label}，条目较多时可用一张表呈现（列名贴合本节业务），表外用自然段论述。"
    else:
        expression = "本节以自然段论述为主，确需罗列时用一组简短列表。"
    score_weight = entry.get("score_weight")
    if isinstance(score_weight, (int, float)) and score_weight > 0:
        budget_hint = f"本节篇幅预算约{target_words}字（按本节评分权重{score_weight:g}%差异化分配：高分大项深展开、低分辅助节精炼收口）。"
    else:
        budget_hint = f"本节篇幅预算约{target_words}字。"
    location_lines = [
        f"章节路径：{path or title}",
        f"本节角色：{role}",
        "表达建议：" + expression,
        budget_hint,
    ]
    memory_text = str(memory_block or memory or "").strip()
    if constraint_groups:
        constraints = _constraint_group_text(constraint_groups) or "（无）"
    else:
        constraints = str(tender_text or "").strip() or _constraint_lines(rows) or "（无）"
    other_outline = _other_outline_lines(workflow, path, title)
    ownership = _ownership_hint(title)
    industry_block = ""
    try:
        from icg.domain.industry_writing_guide import detect_industry, render_guide_block
        tender_corpus = str(tender_text or "")
        if not tender_corpus.strip():
            files = ((workflow or {}).get("files") or {})
            records = files.values() if isinstance(files, dict) else files
            chunks: list[str] = []
            for record in records:
                if isinstance(record, dict) and record.get("file_role") in ("tender", "tech_spec"):
                    for page in (record.get("pages") or [])[:6]:
                        chunks.append(str(page.get("text") if isinstance(page, dict) else page or ""))
            tender_corpus = "\n".join(chunks)
        industry_block = render_guide_block(
            detect_industry(tender_corpus),
            section_title=str(title or ""),
            section_role=role,
        )
    except Exception:
        industry_block = ""
    # tech_route 只在总体架构/技术匹配主责节及确需技术栈操作的节注入；
    # 报告沟通、人员配置、通用承诺、服务制度类节不再反复喂完整技术栈清单。
    if isinstance(fact_sheet, dict) and str(fact_sheet.get("tech_route") or "").strip():
        title_text = str(title or "")
        _NON_STACK = re.compile(r"报告|汇报|沟通|人员|团队|岗位|承诺|制度|培训|保障|管理措施|服务管理")
        _STACK_OP = re.compile(r"架构|总体|技术|系统|平台|网络|安全|数据库|中间件|运维|巡检|监控|备份|迁移|部署|割接|故障")
        if _NON_STACK.search(title_text) and not _STACK_OP.search(title_text):
            fact_sheet = {key: value for key, value in fact_sheet.items() if key != "tech_route"}
    section_no = _section_number(entry, path)
    if section_no and rendering_genre != "commitment_letter":
        location_lines.append(f"编号规则：当前节编号为 {section_no}；如需子标题，必须严格从 {section_no}.1、{section_no}.2 递增，严禁照抄其他章节编号。")
    positioning = "\n".join(location_lines)
    if other_outline:
        positioning += "\n" + other_outline
    if ownership:
        positioning += "\n" + ownership
    # Topic mode carries mounted scoring references, not necessarily a single
    # scoring_item_id. Resolve those same atoms used by the redline verifier.
    from icg.domain.redline_board import _scoring_context_for_heading
    context = _scoring_context_for_heading(workflow or {}, {**(task or {}), **entry})
    if context:
        entry["required_phrases"] = list(dict.fromkeys([*(entry.get("required_phrases") or []), *context.get("phrases", [])]))
    visual_anchor = _visual_anchor_block(entry, section_no)
    blocks: list[tuple[str, str]] = [
        ("标题与定位", positioning),
        ("行业写作指南", industry_block or "（无）"),
        ("全局项目事实", _compact_fact_lines(fact_sheet)),
        ("本节必答要点", _service_points(points, list(entry.get("scoring_lines") or []))),
    ]
    if visual_anchor:
        blocks.append(("评分目视锚点", visual_anchor))
    letter_template = _commitment_template_block(entry)
    if letter_template:
        blocks.append(("承诺函模板约束", letter_template))
    commitment_block = _commitment_lines(entry)
    if commitment_block:
        blocks.append(("冻结承诺账本", commitment_block))
    cross = _cross_text(entry.get("cross_points") or [])
    if cross:
        blocks.append(("他节详述", cross))
    if memory_text:
        blocks.append(("滚动记忆", memory_text))
    if constraints:
        blocks.append(("本节硬约束", constraints))
    knowledge_map = _knowledge_map(knowledge_blocks)
    for key in ("招标原文要点", "企业资料", "公司过往同类服务响应参考", "参考资料"):
        if knowledge_map.get(key):
            blocks.append((key, knowledge_map[key]))
    reminder = "\n".join([
        f"约 {target_words} 字，写完即止，不为凑字重复。",
        "首句直接写本节做法或承诺；他节详述内容只用一句承接。",
        "客观私有事实缺口写 [待人工补充：具体项]，不得编造。",
    ])
    blocks.append(("写作提醒", reminder))
    prefix = f"标题：{title}\n"
    body, audit = assemble_section_prompt(
        blocks,
        total_cap=max(200, user_prompt_budget() - len(prefix)),
        uncapped_blocks={"本节硬约束"} if constraint_groups else None,
    )
    # RC4 fitted outlines must preserve every allocated mandatory point. A
    # conservative planning estimate is not authorization to drop actual inputs.
    plan = (workflow or {}).get("technical_outline") or {}
    validation = (workflow or {}).get("plan_validation") or plan.get("validation") or {}
    capacity = validation.get("capacity") or {}
    if capacity.get("passed") and "本节必答要点:structured-compressed" in audit.get("trimmed", []):
        raise ValueError("章节必答要点超出提示预算，请调整目录挂载后重新生成")
    prompt = prefix + body
    audit["user_chars"] = len(prompt)
    audit["total_chars"] = len(prompt)
    return prompt, audit

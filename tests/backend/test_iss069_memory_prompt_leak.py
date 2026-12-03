# 为什么有这个文件：ISSUE-069 T03 定向回归——蓝图/滚动记忆机器记号与 prompt 回声泄漏封死。
# 实证（重庆中烟生成稿）：正文出现「巡检（1）」「按第9节确立的口径执行」「主责章节」
# 「不额外承诺」「相关流程与表格已在前文详述，本节不再重复」等机器记号与指令回声。
from __future__ import annotations

import re

from icg.domain.technical_blueprint import extract_section_memory, render_memory_block
from icg.domain.technical_section_prompt import _cross_text
from icg.domain.export_sanitizer import is_meta_commentary_sentence, normalize_written_markdown


def _memory(number: str, title: str, themes: list[str], tables: list[dict] | None = None) -> dict:
    return {
        "number": number, "title": title, "lead": "", "tail": "收尾句",
        "themes_written": themes, "tables": tables or [], "commitments": {},
    }


def test_memory_block_has_no_label_number_machine_tokens():
    memories = {
        "1.1": _memory("1.1", "项目理解", ["inspection", "incident"]),
        "1.2": _memory("1.2", "巡检方案", ["inspection"], [{"theme": "inspection", "signature": "系统巡检|每年一次"}]),
    }
    block = render_memory_block(memories, "2.1")
    assert block, "记忆块应有内容"
    # 严禁 label（n）机器记号：巡检（1）、故障应急（1.1）类括号编号一概不得出现
    assert not re.search(r"[\u4e00-\u9fffA-Za-z]+（\d", block), block
    assert "（1）" not in block
    # 表格签名管道串不得原样进 prompt
    assert "|" not in block, block


def test_memory_block_dedupes_same_theme_across_sections():
    memories = {
        "1.1": _memory("1.1", "项目理解", ["inspection"]),
        "1.2": _memory("1.2", "巡检方案", ["inspection"]),
    }
    block = render_memory_block(memories, "2.1")
    label = "巡检"
    assert block.count(label) <= 2, f"同主题不得反复罗列：{block}"


def test_overview_section_does_not_claim_theme_by_word_frequency():
    """第 1 节概述正文多次提到巡检/故障不等于已详述该主题。"""
    heading = {"number": "1.1", "title": "项目理解与总体服务架构"}
    body = "本项目巡检工作与故障应急机制贯穿服务全程。巡检安排详见后续章节，故障应急流程也在后续展开。我们将做好巡检与故障应急。"
    memory = extract_section_memory(heading, body)
    assert "inspection" not in memory["themes_written"], memory["themes_written"]
    assert "incident" not in memory["themes_written"], memory["themes_written"]


def test_owner_section_still_marks_theme():
    """主责节（标题命中主题词）仍正常标记 theme，不误伤。"""
    heading = {"number": "2.1", "title": "系统巡检方案"}
    body = "巡检频次为每年一次。巡检内容覆盖系统健康检查。"
    memory = extract_section_memory(heading, body)
    assert "inspection" in memory["themes_written"], memory["themes_written"]


def test_cross_text_has_no_verbatim_example_or_owner_placeholder():
    items = [{"point": "巡检频次口径", "owner_number": "3", "owner_title": "巡检方案"}]
    text = _cross_text(items)
    assert "例如" not in text, text
    assert "按第" not in text, text
    # owner 缺失时严禁出现字面量「主责章节」
    text_no_owner = _cross_text([{"point": "SLA 口径", "owner_number": "", "owner_title": ""}])
    assert "主责章节" not in text_no_owner, text_no_owner


def test_meta_strong_catches_echo_phrases():
    echoes = [
        "本节由主责章节详述。",
        "我司不额外承诺未列入的资源。",
        "不新增资源承诺，杜绝任何形式的超额承诺。",
        "相关流程与表格已在前文详述，本节不再重复。",
    ]
    for sentence in echoes:
        assert is_meta_commentary_sentence(sentence), sentence


def test_normalize_written_markdown_strips_echo_lines():
    body = "本节说明巡检安排。\n相关流程与表格已在前文详述，本节不再重复。\n巡检频次为每年一次。\n"
    cleaned = normalize_written_markdown(body)
    assert "已在前文详述" not in cleaned
    assert "巡检频次为每年一次" in cleaned, "合法业务句严禁误删"


def test_running_summary_skips_table_rows():
    """表格行首的 | 不得被 lstrip 吃掉后绕过跳过逻辑（污染放大回路实证）。"""
    import sys
    sys.path.insert(0, "backend/bid-core")
    from icg.domain.technical_volume import _chapter_running_summary
    body = (
        "本章建立完整的巡检服务体系，覆盖日常检查与应急响应。\n"
        "| 系统巡检 | 每年一次 | 健康检查 | 巡检（1） |\n"
        "| --- | --- | --- | --- |\n"
        "我司承诺严重故障30分钟内响应处置。\n"
    )
    group = [{"number": "1.1", "title": "巡检", "task_id": "t1"}]
    patches = {"t1": {"body": body}}
    summary = _chapter_running_summary(group, patches)
    assert "巡检（1）" not in summary, summary
    assert "|" not in summary, summary


def test_section_system_forbids_memorized_clause_numbers():
    from icg.domain.technical_section_prompt import SECTION_SYSTEM_V2
    assert "条款号" in SECTION_SYSTEM_V2 or "条号" in SECTION_SYSTEM_V2, "系统提示须含条款号引用禁令"

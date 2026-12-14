# 为什么有这个文件：ISSUE-079 Commit 2 写作引擎升级的通用合成回归。
# 覆盖 other_outline 注入、事实归属分工、分值加权篇幅预算、行业指南匹配、
# 三类结构化占位符约束、假人名/假业绩禁用约束与 humanizer 去痕。
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.text_humanizer import humanize_text, humanize_chapters
from icg.domain.industry_writing_guide import detect_industry, industry_guide, render_guide_block
from icg.domain.technical_blueprint import score_weighted_word_target, enhance_blueprint
from icg.domain.technical_section_prompt import (
    SECTION_SYSTEM_V2, _other_outline_lines, _ownership_hint, build_section_prompt,
)


# ---------------------------------------------------------------- humanizer 去痕
def test_humanizer_removes_template_collage():
    text = "巡检执行：**每年；2小时内到达现场；巡检执行：**按照既定巡检计划开展。"
    out = humanize_text(text)
    assert "巡检执行：**每年" not in out or out.count("巡检执行") < text.count("巡检执行")


def test_humanizer_fixes_reduplication():
    text = "服务团队团队具备扎实的运维能力。"
    out = humanize_text(text)
    assert "团队团队" not in out
    assert "服务团队" in out


def test_humanizer_normalizes_star_headings():
    text = "*巡检执行：*" + chr(10) + "按照计划执行。" + chr(10) + "**服务方案：**" + chr(10) + "内容如下。"
    out = humanize_text(text)
    assert "**" not in out
    assert "*巡检执行" not in out


def test_humanizer_removes_dangling_placeholder():
    text = "本节按要求执行。[待人工补充：具体项]"
    out = humanize_text(text)
    assert "[待人工补充" not in out


def test_humanizer_preserves_structured_placeholders():
    text = "[表格占位符：类型=人员配置表；建议列=岗位/人数；说明=待人工填写真实佐证]"
    out = humanize_text(text)
    assert "[表格占位符" in out  # 三类结构化占位符必须保留


def test_humanizer_preserves_facts():
    text = "故障响应时间30分钟内，2小时内到达现场；严重故障24小时内恢复。技术栈：Oracle 11g、Redis 2.8.17。"
    out = humanize_text(text)
    assert "30分钟" in out and "2小时" in out and "24小时" in out
    assert "Oracle 11g" in out and "Redis 2.8.17" in out


def test_humanizer_preserves_substantive_compliance_opener():
    """句首套话含具体标准/等级/指标时，实质合规承诺不得整句删除。"""
    out = humanize_text("本项目严格遵循等保三级要求。")
    assert "等保三级" in out
    out = humanize_text("本项目严格遵循GB/T 22239-2019及ITSS运行维护标准。")
    assert "GB/T 22239-2019" in out
    assert "ITSS" in out


def test_humanizer_still_removes_empty_compliance_opener():
    """无具体标准、法规、等级或指标的纯空洞起手套话仍被清洗。"""
    out = humanize_text("本项目严格遵循相关标准与规范。\n正文保留。")
    assert "本项目严格遵循相关标准与规范" not in out
    assert "正文保留" in out


def test_humanize_chapters_stats():
    chapters = [{"content": "服务团队团队进驻。"}, {"content": "正常内容无需修改。"}]
    stats = humanize_chapters(chapters)
    assert stats["sections"] == 2
    assert stats["changed"] >= 1


# ---------------------------------------------------------------- 行业指南
def test_detect_industry_it_ops():
    assert detect_industry("本项目为应用系统运维服务，含数据库巡检、故障响应、备份恢复") == "it_ops"


def test_detect_industry_fallback_general():
    assert detect_industry("办公用品采购项目") == "general"


def test_render_guide_block_offline():
    block = render_guide_block("it_ops")
    assert "巡检" in block
    assert "术语风格" in block


# ---------------------------------------------------------------- 分值加权篇幅预算
def test_score_weighted_word_target_monotonic():
    low, _ = score_weighted_word_target(2.0, 40.0)
    high, _ = score_weighted_word_target(20.0, 40.0)
    assert high > low
    assert 600 <= low <= 3200
    assert 600 <= high <= 3200


def test_score_weighted_zero_fallback():
    words, weight = score_weighted_word_target(0, 0, default=1600)
    assert words == 1600 and weight == 0.0


def test_enhance_blueprint_applies_score_budget():
    entry = {"scoring_lines": [{"score": 12.0}], "_total_technical_score": 30.0}
    leaf = {"title": "服务方案完整性与针对性"}
    out = enhance_blueprint(entry, leaf)
    assert out["score_weight"] == 40.0
    assert out["target_words"] > 900


# ---------------------------------------------------------------- other_outline 与事实归属
def test_other_outline_excludes_current():
    workflow = {"technical_volume": {"outline": {"chapters": [
        {"title": "项目理解", "number": "1"},
        {"title": "服务方案", "number": "2", "children": [{"title": "巡检安排", "number": "2.1"}]},
    ]}}}
    out = _other_outline_lines(workflow, "", "巡检安排")
    assert "巡检安排" not in out
    assert "项目理解" in out


def test_ownership_hint_foreign_constraint():
    hint = _ownership_hint("巡检安排")
    assert "事实归属" in hint
    assert "严禁再次背诵" in hint
    owner_hint = _ownership_hint("故障应急响应")
    assert "人员名单" in owner_hint or "技术栈" in owner_hint


# ---------------------------------------------------------------- Prompt 去 AI 味约束
def test_system_prompt_bans_star_headings():
    assert "严禁使用 *短语：*" in SECTION_SYSTEM_V2 or "星号包裹" in SECTION_SYSTEM_V2


def test_system_prompt_bans_ai_cliches():
    assert "有机协同" in SECTION_SYSTEM_V2
    assert "本项目严格遵循" in SECTION_SYSTEM_V2


def test_system_prompt_structured_placeholders():
    assert "表格占位符" in SECTION_SYSTEM_V2
    assert "图片占位符" in SECTION_SYSTEM_V2
    assert "资质占位符" in SECTION_SYSTEM_V2


def test_system_prompt_bans_fake_names():
    assert "严禁编造人名" in SECTION_SYSTEM_V2


def test_build_section_prompt_injects_outline():
    workflow = {"technical_volume": {"outline": {"chapters": [{"title": "其他章节", "number": "9"}]}}}
    prompt, _audit = build_section_prompt("巡检安排", workflow=workflow, entry={"own_points": ["每日巡检"]})
    assert "其他章节" in prompt
    assert "事实归属" in prompt
    assert "篇幅预算" in prompt


def test_humanizer_preserves_tiered_response_labels():
    """分级响应标签不是重复拼贴，不得从公共后缀开始误并。"""
    text = "一级响应时限：30分钟；二级响应时限：2小时。"
    assert humanize_text(text) == text


def test_humanizer_removes_real_duplicate_collage_after_boundary():
    text = "巡检执行：每年；2小时内到达现场；巡检执行：按照既定巡检计划开展。"
    out = humanize_text(text)
    assert out.count("巡检执行：") == 1
    assert "按照既定巡检计划开展" in out


def test_humanizer_preserves_sla_after_opening_cliche():
    out = humanize_text("我们将构建统一、稳定、可扩展的监控平台，严重故障须在2小时内恢复。")
    assert "严重故障须在2小时内恢复" in out
    assert "2小时" in out


def test_humanizer_removes_empty_opening_cliche():
    out = humanize_text("我们将构建统一、稳定、可扩展的监控平台。" + chr(10) + "正文保留。")
    assert "构建统一、稳定、可扩展" not in out
    assert "正文保留" in out


def test_humanizer_preserves_named_manual_gap_but_removes_generic_placeholder():
    named = "版本地址为[待人工补充：实际监控接口地址]，由运维主管确认。"
    assert humanize_text(named) == named
    out = humanize_text("本节按要求执行。[待人工补充：具体项]")
    assert "[待人工补充" not in out


def test_humanizer_preserves_times_and_ipv6_addresses():
    """时刻与 IPv6 冒号分段不是中文自然语言引导标签，严禁被模板去重截断。"""
    time_text = "22:00开始执行全量备份，运维工程师须在变更单记录快照编号并确认两地备份均已校验，保留回滚点；22:30开始切换生产流量。"
    assert humanize_text(time_text) == time_text
    ipv6_text = "2001:db8::1接入网关，2001:db8::2接入备用网关。"
    out = humanize_text(ipv6_text)
    assert "2001:db8::1" in out
    assert "2001:db8::2" in out


def test_humanizer_preserves_substantive_prefix_before_separator():
    out = humanize_text("本项目严格遵循ISO 27001，核心业务故障须在2小时内恢复。")
    assert "ISO 27001" in out
    assert "2小时内恢复" in out

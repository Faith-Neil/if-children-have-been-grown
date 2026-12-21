# ISSUE-083 PR-2 §4.4：L3 自愈自称统一/机械前缀/工程标识符保护（合成数据）。
from icg.domain.section_selfheal import bidder_self_name, heal_section_body


def test_mechanical_prefix_removed():
    body = "我方应答：完全响应。建立巡检台账。\n响应：满足招标要求。其余内容。"
    out, report = heal_section_body(body)
    assert "应答：" not in out and "完全响应" not in out
    assert "响应：" not in out
    assert report["actions"]["mechanical_prefix"] >= 1


def test_self_name_unified_default_and_configured():
    out, _ = heal_section_body("我方建立台账，本公司负责调度。")
    assert "我方" not in out and "本公司" not in out and out.count("我公司") == 2
    out2, _ = heal_section_body("我方建立台账。", bidder_name="我司")
    assert out2.startswith("我司建立台账")
    wf = {"export_settings": {"bidder_self_name": "投标人"}}
    out3, _ = heal_section_body("我方建立台账。", workflow=wf)
    assert out3.startswith("投标人建立台账")


def test_tender_quote_and_quoted_text_protected():
    body = "[标: 我方承诺不可撤销] 我方负责实施。「本公司既往业绩」甲方要求。"
    out, _ = heal_section_body(body)
    assert "[标: 我方承诺不可撤销]" in out  # 引文不改
    assert "「本公司既往业绩」" in out      # 引号内原文不改
    assert "我方负责实施" not in out       # 正文自称已统一


def test_legal_engineering_identifiers_preserved():
    # 拍板边界修正 #1：L3 严禁一刀切删全大写英文+下划线/sql\w+。
    body = "我方调用 MON_GET_DATABASE 采集 HADR_STATE，处理 SQL0964C 报错，参考 APT_CONFIG_FILE 参数。"
    out, _ = heal_section_body(body)
    for token in ("MON_GET_DATABASE", "HADR_STATE", "SQL0964C", "APT_CONFIG_FILE"):
        assert token in out


def test_pseudo_heading_demoted_with_period():
    body = "正常段。\n#### 2.1.1 本节按季度对数据库做巡检并形成完整报告。"
    out, report = heal_section_body(body)
    assert "####" not in out
    assert out.rstrip().endswith("。")


def test_table_placeholder_cell_collapsed():
    body = "| 项目 | 内容 |\n|---|---|\n| 人员 | 待补充：后续由商务与人力共同确认具体名单与到岗安排并补齐 |"
    out, report = heal_section_body(body)
    assert "[待人工补充]" in out
    assert "待补充：后续由商务与人力共同确认" not in out


def test_bidder_self_name_default():
    assert bidder_self_name({}) == "我公司"
    assert bidder_self_name({"export_settings": {"bidder_self_name": "投标人"}}) == "投标人"

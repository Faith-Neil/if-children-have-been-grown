# ISSUE-079 Commit 3：导出清星号与核验器纠偏通用合成回归。
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.export_sanitizer import strip_literal_stars, sanitize_body
from icg.domain.technical_verifier import verify_sections


def test_strip_literal_stars_spans():
    out = strip_literal_stars("本节按*服务方案*执行，参考**系统覆盖与技术匹配：**要求。")
    assert "*服务方案*" not in out
    assert "**系统覆盖与技术匹配：**" in out


def test_strip_literal_stars_heading_lines():
    out = strip_literal_stars("*巡检执行：*" + chr(10) + "内容。")
    assert "*" not in out
    assert "巡检执行" in out


def test_strip_literal_stars_preserves_multiplication():
    out = strip_literal_stars("提供7*24小时监控，5*8小时驻场。")
    assert "7*24" in out
    assert "5*8" in out


def test_sanitize_body_preserves_inline_legal_bold_and_strips_pseudo_heading():
    out = sanitize_body("**加粗小标题：**" + chr(10) + "正文*强调*并保留**核心短语**。", title="x")
    assert "**加粗小标题：**" not in out
    assert "加粗小标题：" in out
    assert "*强调*" not in out
    assert "**核心短语**" in out


def test_cross_metrics_exclude_slot_covered():
    # 槽位覆盖的关键词不再进入旧式粗查，避免跨维度误报
    from icg.domain import technical_verifier as tv
    src = open(tv.__file__, encoding="utf-8").read()
    assert "_SLOT_COVERED_KEYWORDS" in src
    assert "驻场" in src.split("_SLOT_COVERED_KEYWORDS")[1][:200]


def test_verifier_warns_fake_person_name_and_unsupported_year_achievement():
    workflow = {"files": {"f": {"file_role": "tender", "pages": [{"text": "本项目服务期限12个月。"}]}}}
    body = (
        "| 岗位 | 姓名 | 学历 |\n| --- | --- | --- |\n| 项目经理 | 张伟 | 本科 |\n| 运维 | 李娜 | 本科 |\n"
        "2023年曾为白云医院提供核心系统运维服务，客户满意度达99%。"
    )
    warnings = verify_sections(workflow, [{"key": "s", "body": body, "rows": []}])["sections"]["s"]
    assert any("疑似 AI 占位假人名" in item and "张伟" in item and "李娜" in item for item in warnings)
    assert any("疑似虚构过往战绩" in item and "人工复核" in item for item in warnings)


def test_verifier_structured_placeholder_and_material_supported_achievement_not_false_positive():
    evidence = "2023年曾为白云医院提供核心系统运维服务，客户满意度达99%。"
    workflow = {"materials": [{"content": evidence}]}
    body = "[表格占位符：类型=人员配置表；建议列=岗位/人数；说明=待人工填写真实佐证]\n" + evidence
    warnings = verify_sections(workflow, [{"key": "s", "body": body, "rows": []}])["sections"]["s"]
    assert not any("疑似 AI 占位假人名" in item for item in warnings)
    assert not any("疑似虚构过往战绩" in item for item in warnings)

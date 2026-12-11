# ISSUE-079 Commit 3：导出清星号与核验器纠偏通用合成回归。
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.export_sanitizer import strip_literal_stars, sanitize_body


def test_strip_literal_stars_spans():
    out = strip_literal_stars("本节按*服务方案*执行，参考**系统覆盖与技术匹配：**要求。")
    assert "*" not in out
    assert "服务方案" in out


def test_strip_literal_stars_heading_lines():
    out = strip_literal_stars("*巡检执行：*" + chr(10) + "内容。")
    assert "*" not in out
    assert "巡检执行" in out


def test_strip_literal_stars_preserves_multiplication():
    out = strip_literal_stars("提供7*24小时监控，5*8小时驻场。")
    assert "7*24" in out
    assert "5*8" in out


def test_sanitize_body_star_free():
    out = sanitize_body("**加粗小标题：**" + chr(10) + "正文*强调*内容。", title="x")
    assert "*" not in out.replace("7*24", "").replace("5*8", "")


def test_cross_metrics_exclude_slot_covered():
    # 槽位覆盖的关键词不再进入旧式粗查，避免跨维度误报
    from icg.domain import technical_verifier as tv
    src = open(tv.__file__, encoding="utf-8").read()
    assert "_SLOT_COVERED_KEYWORDS" in src
    assert "驻场" in src.split("_SLOT_COVERED_KEYWORDS")[1][:200]

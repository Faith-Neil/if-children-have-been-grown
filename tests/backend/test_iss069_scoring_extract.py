# 为什么有这个文件：锁定 ISSUE-069 T01 评分表头状态机抽取、完整性门禁与业务系统介绍结构化。
import sys
sys.path.insert(0, __file__.replace("tests\backend\test_iss069_scoring_extract.py", "backend\bid-core").replace("tests/backend/test_iss069_scoring_extract.py", "backend/bid-core"))

from icg.domain.technical_clause_extract import extract_scoring_rows, extract_technical_clauses, EXTRACTOR_VERSION
from icg.domain.technical_fact_prefill import extract_business_systems

# 重庆中烟评标办法前附表真实形态（第 26-27 页合成页证）：数据行无评分关键词。
CQ_SCORING_PAGE = """
2.2.4 评标办法前附表
| 条款号 | 评分因素 | 评分标准 |
| --- | --- | --- |
| 2.2.4(1) | 技术部分（30分） | 服务方案对所投标运维信息系统的理解（4分） | 评标委员会根据投标人对系统整体情况、业务模块功能理解的详尽程度独立评审，0-4分 |
| 服务方案（14分） | 运维服务方案 | 横向对比 |
| 日常巡检方案（0-2分） | 方案详尽合理得0-2分 |
| 故障应急处理方案（0-2分） | 方案详尽合理得0-2分 |
| 重要时期（两会）安全保障方案（0-2分） | 方案针对性强的得0-2分 |
| 服务承诺（5分） | 投标人承诺在服务过程中对应用系统原数据、原代码进行排错性修改的，得5分 |
| 服务质量保证措施（7分） | 独立评审 |
| 服务规范措施（0-1分） | 措施完善得0-1分 |
| 服务单据规范（0-2分） | 单据齐全得0-2分 |
| 2.2.4(2) | 商务部分（20分） | 人员配置（4分） | 项目经理资质 |
| 企业业绩（6分） | 每提供一个合同得2分 |
"""

CQ_BUSINESS_PAGES = [
    "第五章 运维项目情况介绍\n一、运维项目情况介绍\n工商卷烟物流在途信息系统为乙方运维对象，覆盖车辆与货物在途监控。",
    "跟踪平台负责车辆位置采集与回放。\n数据采集系统负责末端数据汇聚。",
    "运维任务：保障在途系统每月流量30MB/月以内的数据传输稳定。",
    "运维内容：每年度5个以内接口开发配合，含联调与上线支持。\n二、运维服务要求\n投标人应提供完整服务方案。",
]


def test_scoring_rows_extracted_without_scoring_keywords_in_data_rows():
    rows = extract_scoring_rows([CQ_SCORING_PAGE])
    items = [r for r in rows if r.kind == "scoring"]
    texts = "；".join(r.text for r in items)
    assert "系统" in texts and "理解" in texts
    assert "服务承诺" in texts or "原代码" in texts
    assert "两会" in texts
    scores = {(r.extra.get("score_item") or ""): r.extra.get("score") for r in items}
    assert any(v == 4.0 for v in scores.values()), scores
    assert any(v == 5.0 for v in scores.values()), scores


def test_hierarchical_parent_children_with_parent_context():
    rows = extract_scoring_rows([CQ_SCORING_PAGE])
    children = [r for r in rows if "两会" in (r.extra.get("score_item") or "") + r.text]
    assert children, "两会子项必须抽出"
    child = children[0]
    assert child.extra.get("score") == 2.0
    assert "服务方案" in (child.extra.get("score_item") or "")
    parents = [r for r in rows if r.extra.get("scoring_group")]
    assert any((p.extra.get("score") or 0) == 14.0 for p in parents), "14分父项须为分组行"
    quality = [r for r in rows if "服务单据规范" in r.text]
    assert quality and quality[0].extra.get("score") == 2.0


def test_business_part_rows_carry_business_volume_not_dropped():
    """ISSUE-084 终验 P0-2：无分值列评分表让位状态机后，商务分区行不得整行丢失——
    人员配置/企业业绩携带 volume=business 完整保留，技术挂载由下游 volume 门禁拦截。"""
    rows = extract_scoring_rows([CQ_SCORING_PAGE])
    staffing = [row for row in rows if "人员配置" in row.text]
    assert staffing, "商务分区评分行不得解析即丢"
    assert all(row.extra.get("volume") == "business" for row in staffing)
    performance = [row for row in rows if "企业业绩" in row.text]
    assert performance, "客观业绩行在商务分区同样保留"
    assert all(row.extra.get("volume") == "business" for row in performance)
    technical = [row for row in rows if row.extra.get("volume") in (None, "", "technical")]
    assert not any("企业业绩" in row.text or "人员配置" in row.text for row in technical)


def test_review_method_patterns_count_as_scoring_rows():
    rows = extract_scoring_rows([CQ_SCORING_PAGE])
    assert any("得5分" in (r.extra.get("criteria") or "") + r.text or "得 5 分" in r.text or r.extra.get("score") == 5.0 for r in rows)


def test_objective_price_and_qualification_rows_carry_price_volume_not_dropped():
    """ISSUE-084 终验 P0-2：客观报价/资质行不再解析即丢，携带准确 volume 保留给评标索引；
    技术评分行集合绝不包含它们。"""
    page = "评分表\n| 价格部分（30分） | 投标报价得分 | 满足要求且价格最低得满分30分 |\n| 资质证书（5分） | 每提供一个证书得1分 |"
    rows = extract_scoring_rows([page])
    technical = [row for row in rows if row.extra.get("volume") in (None, "", "technical")]
    assert not any("投标报价" in r.text or "资质" in r.text for r in technical)
    kept = [row for row in rows if "投标报价" in row.text or "资质" in row.text]
    assert kept and all(row.extra.get("volume") == "price" for row in kept), [
        (row.text, row.extra.get("volume")) for row in rows
    ]


def test_kept_fallback_no_longer_marks_everything_scoring():
    clauses = extract_technical_clauses(["3.1 乙方应提供数据库巡检服务，每日检查实例状态。"])
    assert clauses
    assert all(c.kind != "scoring" for c in clauses if "巡检" in c.text)


def test_extractor_version_exposed():
    assert EXTRACTOR_VERSION >= "tech-extract-2"


def test_business_systems_capture_cross_page_tables_and_quantifiers():
    wf = {"files": {"f": {"file_role": "tender", "pages": CQ_BUSINESS_PAGES}}, "technical_facts": {}}
    result = extract_business_systems(wf)
    names = result.get("systems") or []
    assert any("在途" in name and "系统" in name for name in names), names
    assert any("跟踪平台" in name for name in names), names
    assert any("数据采集系统" in name for name in names), names
    quant = result.get("quantifiers") or []
    assert any("30" in q and "MB" in q for q in quant), quant
    assert any("5" in q and "接口" in q for q in quant), quant


def test_generic_system_words_not_collected():
    wf = {"files": {"f": {"file_role": "tender", "pages": ["一、情况介绍\n投标人应提供信息系统运维平台支持服务。"]}}, "technical_facts": {}}
    result = extract_business_systems(wf)
    names = result.get("systems") or []
    assert not any(name in ("信息系统", "运维平台") for name in names)

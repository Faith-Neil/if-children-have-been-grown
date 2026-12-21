# 为什么有这个文件：核对 ISSUE-083 §3.4/S8 检索 query 净化。
# 它解决什么问题：资格审查/商务/格式条款与评分表分值细则不得进入检索词；丢弃词进 debug 可审计。
from __future__ import annotations

from icg.domain.technical_query_plan import (
    clean_retrieval_points, is_scoring_point_text, plan_section_queries, scoring_item_name,
)
from icg.domain.technical_rag import section_query


def test_qualification_clause_dropped_from_query():
    points = [
        "投标人须具有良好的商业信誉和健全的财务会计制度，提供近三年审计报告",
        "投标人须提供营业执照副本、社保缴纳证明",
        "每月对数据库进行健康巡检并输出巡检报告",
    ]
    kept, dropped = clean_retrieval_points(points)
    assert kept == ["每月对数据库进行健康巡检并输出巡检报告"]
    assert len(dropped) == 2
    query = section_query("数据库巡检", points=points)
    assert "商业信誉" not in query and "财务会计" not in query and "审计报告" not in query
    assert "营业执照" not in query and "社保" not in query


def test_business_and_format_clauses_dropped():
    points = [
        "投标保证金金额为合同总金额的百分之二",
        "投标文件应按第五章格式编写并装订成册",
        "对中间件进行版本升级与补丁管理",
    ]
    kept, dropped = clean_retrieval_points(points)
    assert kept == ["对中间件进行版本升级与补丁管理"]
    reasons = {d["reason"] for d in dropped}
    assert reasons  # 商务/格式类被识别
    query = section_query("中间件升级", points=points)
    assert "保证金" not in query and "装订" not in query and "格式" not in query


def test_scoring_row_stripped_to_item_name():
    text = "1 | 服务方案 | 投标人须提供详细的服务方案 | 10分 | 方案完整性评审"
    assert is_scoring_point_text(text)
    name = scoring_item_name(text)
    assert "10分" not in name and "评审" not in name
    kept, dropped = clean_retrieval_points([text])
    assert len(dropped) == 1 and dropped[0]["reason"] == "scoring_row"
    if kept:
        assert "分" not in kept[0]


def test_scoring_points_do_not_leak_score_into_plan():
    plan = plan_section_queries(
        "服务方案",
        points=["服务方案 10分 评分标准：响应时效与完整性", "数据库巡检要求"],
        use_llm=False,
    )
    assert plan.debug.get("dropped_terms")
    assert plan.debug["dropped_terms"][0]["reason"] == "scoring_row"
    blob = " ".join(plan.history_queries + plan.product_queries + plan.manual_queries)
    assert "10分" not in blob and "评分标准" not in blob


def test_dropped_terms_audited():
    points = ["资格审查要求：投标人须提供纳税证明", "数据库备份策略"]
    _kept, dropped = clean_retrieval_points(points)
    assert dropped and dropped[0]["term"].startswith("资格审查")
    plan = plan_section_queries("备份策略", points=points, use_llm=False)
    assert any("资格" in str(d.get("term") or "") for d in plan.debug.get("dropped_terms") or [])

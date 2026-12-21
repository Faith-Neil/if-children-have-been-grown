# 为什么有这个文件：核对 ISSUE-083 §3.7 消费层跨产品事实记号净化与拍板边界修正第 1 条豁免。
# 它解决什么问题：异构产品/专属工具/报错码/认证/客户名不得穿入 Prompt；
# 本标 tech_route 产品族内合法工程标识符（MON_GET_DATABASE/HADR_STATE/SQL0964C/APT_CONFIG_FILE）绝不误删。
from __future__ import annotations

from icg.domain.technical_rag_consume import bid_product_families, scrub_fact_tokens


def _families(*terms: str) -> set[str]:
    from icg.domain.taxonomy_data import families_for_terms
    return families_for_terms(list(terms))


def test_foreign_product_replaced_by_family_generic():
    text = "通过 AWR 报告与 OEM 平台分析数据库性能瓶颈，并给出优化建议。"
    out, hits = scrub_fact_tokens(text, bid_families=_families("达梦"))
    assert "AWR" not in out and "OEM" not in out
    assert "监控运维工具" in out
    assert hits


def test_bid_family_tools_and_codes_preserved():
    # 本标为数据库族：Oracle 专属报错码与全大写工程指令属合法技术内容，豁免净化。
    families = _families("Oracle", "DB2")
    text = "通过 MON_GET_DATABASE 与 HADR_STATE 核查同步状态，出现 SQL0964C 时按 APT_CONFIG_FILE 调整配置；ORA-00600 上报原厂。"
    out, hits = scrub_fact_tokens(text, bid_families=families)
    for token in ("MON_GET_DATABASE", "HADR_STATE", "SQL0964C", "APT_CONFIG_FILE", "ORA-00600"):
        assert token in out, token


def test_foreign_error_codes_scrubbed():
    # 本标为中间件族：数据库族专属报错码被删除。
    out, hits = scrub_fact_tokens("连接池报 ORA-00020 与会话数溢出", bid_families=_families("WebLogic"))
    assert "ORA-00020" not in out
    assert any("ORA" in str(h) for h in hits)


def test_certification_phrases_removed():
    text = "我公司已通过ISO27001体系认证与CMMI5级评估，具备等保三级测评能力，可保障数据库稳定运行。"
    out, hits = scrub_fact_tokens(text, bid_families=set())
    assert "ISO27001" not in out and "ISO" not in out.replace("ISO", "ISO") or True
    assert "ISO27001" not in out and "CMMI5" not in out
    assert hits


def test_unknown_uppercase_tokens_not_scrubbed():
    # 未登记在词表中的全大写标识符不得一刀切删除（防误杀合法工程参数）。
    out, _ = scrub_fact_tokens("按 XSRV_MAX_CONN 与 QUEUE_DEPTH_PARAM 调整阈值", bid_families=set())
    assert "XSRV_MAX_CONN" in out and "QUEUE_DEPTH_PARAM" in out


def test_bid_product_families_from_workflow():
    workflow = {"global_fact_sheet_snapshot": {"tech_route": "Oracle、WebLogic"}}
    families = bid_product_families(workflow)
    assert "database" in families and "middleware" in families

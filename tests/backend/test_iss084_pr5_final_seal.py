# 为什么有这个文件：ISSUE-084 PR-5 CI/Devin Review 封板缺陷的精准配对回归。
# 它解决什么问题：逐项锁定权重明细表、空行分段信函、评分备注分卷、证据持证主体与授权书边界，
# 防止最后一轮集成修复只修当下样本、在相邻契约上回退。

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.evidence_gate import EvidenceMaterials, certification_hits
from icg.domain.form_template_extract import detect_letter_structure, extract_form_requirements, link_scoring_form_ids, sync_scoring_remark_forms
from icg.domain.scoring_mirror_outline import build_scoring_mirror_tree
from icg.domain.scoring_table import parse_scoring_tables


def test_weight_method_detail_table_survives_while_pure_weight_summary_stays_excluded():
    """配对回归：真正纯汇总表排除；`权重 + 评分方法` 的明细行完整保留。"""
    detail_page = """评标办法
| 评审因素 | 权重 | 评分方法 |
| --- | --- | --- |
| 实施方案 | 10 | 方案完整、职责清晰得满分 |
"""
    rows, _audit = parse_scoring_tables([detail_page])
    assert len(rows) == 1
    assert rows[0].item == "实施方案"
    assert rows[0].score == 10
    assert "方案完整、职责清晰得满分" in rows[0].criteria

    summary_page = """评标办法
| 评分因素 | 权重 |
| --- | --- |
| 技术部分 | 60 |
| 商务部分 | 10 |
| 价格部分 | 30 |
"""
    summary_rows, _summary_audit = parse_scoring_tables([summary_page])
    assert summary_rows == []


def test_blank_line_multiparagraph_letter_registers_once_and_adjacent_letters_stay_separate():
    """配对回归：同一封信空行分段不碎裂；相邻两封独立信函也不拼出第三份。"""
    page = """投标文件格式

交付承诺函

致：采购人

我方承诺按合同约定完成交付，由授权代表签署验收记录。

特此承诺。

投标人（盖章）：
法定代表人签字：
日期：年 月 日

服务承诺函
致：采购人
我方承诺服务期内持续响应并及时处理故障。
特此承诺。
投标人（盖章）：法定代表人签字：日期
"""
    result = extract_form_requirements([page], "f-final-letters")
    letters = [item for item in result["items"] if item["genre"] == "commitment_letter"]
    titles = [str(item.get("title") or "") for item in letters]
    assert len(letters) == 2
    assert any("交付承诺函" in title for title in titles)
    assert any("服务承诺函" in title for title in titles)
    delivery = next(item for item in letters if "交付承诺函" in str(item.get("title") or ""))
    assert any("授权代表签署验收记录" in mandate for mandate in delivery.get("body_mandates") or [])

    salutation_only = extract_form_requirements(["""投标文件格式
致：采购人
我方承诺按周提交巡检记录。

致：采购人
我方承诺故障响应后提交复盘记录。
"""], "f-salutation-letters")
    salutation_letters = [item for item in salutation_only["items"] if item["genre"] == "commitment_letter"]
    assert len(salutation_letters) == 2


class _RemarkClause:
    def __init__(self, *, score_item: str, volume: str, obj: str, text: str):
        self.page = 2
        self.extra = {
            "score_item": score_item,
            "volume": volume,
            "remarks_constraints": [{"kind": "commitment_letter", "object": obj, "text": text}],
        }


def test_scoring_remark_commitment_follows_volume_and_same_named_rows_do_not_cross_link():
    """商务评分行备注归商务卷且不派生技术评分链；同名技术行只链接技术链。"""
    workflow: dict = {}
    sync_scoring_remark_forms(workflow, [
        _RemarkClause(score_item="企业业绩", volume="business", obj="业绩承诺函", text="必须提供业绩承诺函，否则不得分"),
        _RemarkClause(score_item="企业业绩", volume="technical", obj="服务承诺函", text="必须提供服务承诺函，否则不得分"),
    ], "file-remark")

    business = next(item for item in workflow["form_requirements"] if item.get("title") == "业绩承诺函")
    technical = next(item for item in workflow["form_requirements"] if item.get("title") == "服务承诺函")
    assert business["target_volume"] == "business"
    assert business["placement"] == "business_volume"
    assert not business.get("_linked_scoring_keys")
    assert technical["target_volume"] == "technical"
    assert technical["placement"] == "inline_section"
    assert technical.get("_linked_scoring_keys") == ["企业业绩"]

    workflow["tender_digest"] = {"scoring": [
        {"id": "S-B01", "item": "企业业绩", "volume": "business", "response_mode": "evidentiary", "points": []},
        {"id": "S-T01", "item": "企业业绩", "volume": "technical", "response_mode": "narrative", "points": []},
    ]}
    link_scoring_form_ids(workflow)
    assert technical.get("linked_scoring_ids") == ["S-T01"]
    assert not business.get("linked_scoring_ids")

    plan = build_scoring_mirror_tree(workflow, workflow["tender_digest"])
    titles = [str(item.get("title") or "") for item in plan.get("headings") or []]
    assert not any("业绩承诺函" in title for title in titles)


def test_certification_holder_matches_raw_company_name_before_preposition_strip():
    """配对回归：`经纬`首字不是介词剥离对象；原样命中优先，前置介词写法同样放行。"""
    item = {
        "id": "own-cert", "source_tier": "own", "holder": "经纬科技有限公司",
        "text": "经纬科技有限公司持有ISO27001认证。",
    }
    materials = EvidenceMaterials(item["text"], [item], company_aliases=["经纬科技有限公司"])
    assert certification_hits("经纬科技有限公司持有ISO27001认证。", materials=materials) == []
    assert certification_hits("由经纬科技有限公司持有ISO27001认证。", materials=materials) == []


def test_delegation_boundary_distinguishes_bid_agent_from_delivery_commitment():
    """配对回归：承诺函提及授权代表签署验收记录不误杀；行政委托代理书仍排除。"""
    commitment = detect_letter_structure("""交付承诺函
致：采购人
我方承诺按合同约定完成交付，由授权代表签署验收记录。
特此承诺。
投标人（盖章）：法定代表人签字：日期
""")
    assert commitment["is_letter"] is True
    assert commitment["delegation_letter"] is False

    delegation = detect_letter_structure("""委托代理书
致：采购人
我公司授权张三代理本次投标，办理投标、澄清与文件签署事宜。
特此委托。
投标人（盖章）：法定代表人签字：日期
""")
    assert delegation["delegation_letter"] is True

# 为什么有这个文件：锁定 PR #65 Devin Review 六项修复的回归契约。
# 1. 双分册非技术/资格行不再死锁：人工选响应方式后系统中性生成响应，合规检查不误拦；
# 2. volume_finalize 与合规检查共享响应有效性判定：awaiting 关键条款正文未生成仍 409，
#    写完有效正文放行，占位/负偏离继续阻断；
# 3. 评分行落库合并元数据补全：apply_technical_extract → build_digest 双层验证分值与标准不丢；
# 4. build_digest 与挂载池共用豁免过滤：豁免行不进模型目录输入但保留矩阵审计行；
# 5. sanitizer 不误删合法混合承诺句，回声句仍清洗；
# 6. 跨页编号条款豁免尾注不漏检。
from __future__ import annotations

import sys
sys.path.insert(0, __file__.replace("tests\backend\test_iss069_review_fixes.py", "backend\bid-core").replace("tests/backend/test_iss069_review_fixes.py", "backend/bid-core"))

import pytest
from uuid import uuid4

from icg.domain.export_sanitizer import normalize_written_markdown, is_meta_commentary_sentence
from icg.domain.technical_clause_extract import apply_technical_extract
from icg.domain.technical_digest import build_digest
from icg.domain.technical_fact_prefill import extract_service_profile, exempted_conditional_segments
from icg.domain.technical_matrix import effective_response_present

from test_reference_flow import ProjectFlow, login, TENDER, COMMITTED
from fastapi.testclient import TestClient
from icg_demo.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app()) as actual:
        yield actual


def _headers(flow):
    return {**flow.headers, "If-Match": str(flow.state()["revision"]), "Idempotency-Key": str(uuid4())}


# ---------- 修复5：sanitizer 混合承诺句 ----------

def test_fix5_legitimate_boundary_commitment_preserved():
    """合法业务边界澄清（肯定承诺 + 服务范围边界）必须完整保留，绝不为空。"""
    source = "我司每月提交巡检报告，不额外承诺驻场服务。"
    cleaned = normalize_written_markdown(source)
    assert "每月提交巡检报告" in cleaned
    assert "不额外承诺驻场服务" in cleaned


def test_fix5_prompt_echo_still_cleaned():
    """写作/Prompt 回声句（全局项目事实/未列入的资源上下文）仍被清洗。"""
    echo = "本节服务将严格遵循全局项目事实与已确立的SLA，不额外承诺未列入的资源或服务内容。"
    assert is_meta_commentary_sentence(echo)
    cleaned = normalize_written_markdown(echo)
    assert "未列入的资源" not in cleaned
    # 纯防守型否定句首形态（无任何肯定承诺内容）仍是回声残余
    assert is_meta_commentary_sentence("不新增资源承诺，杜绝任何形式的超额承诺。")


# ---------- 修复6：跨页编号条款豁免 ----------

def test_fix6_cross_page_clause_exemption():
    """第 37 页结尾 6.2 驻场条款 + 第 38 页续写排班与豁免尾注：驻场句不进事实表，豁免段检出。"""
    workflow = {"files": {"f1": {"file_role": "tender", "pages": [
        {"text": "6.1 乙方应遵守甲方现场管理制度。\n6.2 乙方须驻场值守，在甲方指定现场安排驻点运维人员。", "page": 37},
        {"text": "乙方应按甲方要求安排排班，值守期间保持通讯畅通。\n（未要求驻场的标段不含本条）\n6.3 乙方应对服务过程中知悉的甲方商业秘密保密。", "page": 38},
    ]}}}
    profile = extract_service_profile(workflow)
    blob = str(profile.get("service_mode_snippets") or "") + str(profile.get("sla_response") or "")
    assert "驻场值守" not in blob
    assert "驻点运维人员" not in blob
    exempted = exempted_conditional_segments(workflow)
    assert exempted, "跨页 6.2 豁免段必须检出"
    joined = "\n".join(exempted)
    assert "驻场值守" in joined or "驻点运维" in joined


# ---------- 修复3+4：评分合并元数据 + digest 豁免过滤 ----------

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


def _extract_workflow(pages, file_id="f1"):
    workflow = {
        "requirements": {},
        "files": {file_id: {"file_role": "tender",
                            "pages": [{"text": page, "page": index + 1} for index, page in enumerate(pages)]}},
    }
    new_ids: set[str] = set()
    apply_technical_extract(workflow, file_id, pages, new_ids, model=None)
    return workflow


def test_fix3_scoring_metadata_survives_apply_and_digest():
    """重庆中烟真实评分页走无模型落库 → build_digest：全部分值与标准进入评分清单。"""
    workflow = _extract_workflow([CQ_SCORING_PAGE])
    digest = build_digest(workflow)
    scoring = digest.get("scoring_items") or digest.get("scoring") or []
    blob = repr(scoring)
    assert "4.0" in blob or "4" in blob, "4分系统理解必须带分值进评分清单"
    assert "5.0" in blob or "得5分" in blob, "5分原数据/原代码承诺必须带分值"
    assert "两会" in blob, "两会重要时期保障子项必须保留"
    assert "服务单据" in blob or "单据" in blob, "质保子项必须保留"
    rows = list(workflow["requirements"].values())
    scored = [r for r in rows if r.get("score") is not None]
    assert scored, "落库行必须带分值元数据"
    assert any((r.get("score") or 0) == 5.0 for r in scored), "5分承诺行落库"
    assert any((r.get("score") or 0) == 2.0 and "两会" in str(r.get("score_item") or "") + str(r.get("text") or "") for r in scored), "两会2分子项独立保留不折叠"
    assert any("原代码" in str(r.get("criteria") or "") + str(r.get("text") or "") for r in rows), "评分标准原文必须保留"


def test_fix3_independent_subitems_not_folded():
    """14分下独立子项不得被宽松包含关系折叠吞并。"""
    workflow = _extract_workflow([CQ_SCORING_PAGE])
    rows = list(workflow["requirements"].values())
    patrol = [r for r in rows if "日常巡检" in str(r.get("score_item") or "") + str(r.get("text") or "")]
    emergency = [r for r in rows if "故障应急" in str(r.get("score_item") or "") + str(r.get("text") or "")]
    assert patrol and emergency, "日常巡检与故障应急两个独立子项都必须存在"


CQ_62 = (
    "6.1 乙方应遵守甲方现场管理制度。\n"
    "6.2 乙方提供 5*8 小时的现场值守服务，在甲方指定现场安排驻点运维人员。\n"
    "（未要求驻场的标段不含本条）\n"
    "6.3 乙方应对服务过程中知悉的甲方商业秘密保密。\n"
    "5.3 乙方提供7×24小时远程运维服务，一般故障2小时内响应。\n"
)


def test_fix4_digest_excludes_exempted_but_matrix_keeps_audit_row():
    """豁免行不进 digest 模型输入清单，但矩阵保留审计行。"""
    workflow = _extract_workflow([CQ_62])
    rows = list(workflow["requirements"].values())
    exempted_rows = [r for r in rows if r.get("service_conditional_exempted")]
    assert exempted_rows, "矩阵必须保留豁免审计行"
    digest = build_digest(workflow)
    blob = repr({key: value for key, value in digest.items() if key != "business_intercepted_requirements"})
    for row in exempted_rows:
        text = str(row.get("extracted_summary") or row.get("text") or "")[:40]
        assert "驻点运维人员" not in blob or text not in blob, "豁免行不得出现在模型目录输入清单"
    intercepted = workflow.get("business_intercepted_requirements") or []
    assert any(item.get("reason") == "service_conditional_exempted" for item in intercepted), "拦截清单须如实标注豁免原因"


# ---------- 修复1+2：双分册主流程与定稿共享判定 ----------

def test_fix1_dual_volume_qualification_row_no_deadlock(client):
    """真实双分册主流程：资格行人工选「满足」后系统中性生成响应，合规检查不因响应空误拦。"""
    flow = ProjectFlow(client)
    flow.reviewed()
    rows = flow.state()["requirements"]
    business = next(r for r in rows if r["volume"] == "business")
    # 资格行不得被置成无处可去的 awaiting_generation 死锁态
    assert business.get("response_origin") != "awaiting_generation", business
    # 人工选响应方式 → 系统按条款本身中性生成（非历史编造）
    result = flow.write("/requirements/" + business["id"], {"response_type": "comply"}, "PATCH")
    row = result["requirement"]
    assert row["response"].strip(), "选满足后响应文本必须生成"
    assert "历史" not in row["response"], "严禁历史做法编造口吻"
    assert row.get("response_origin") == "manual", row
    # 继续走完主流程：挂章节/证据 → confirm_plan → 两册正文 → 合规检查通过
    flow.write("/parse/confirm", {})
    chapters = flow.state()["chapters"]
    evidence = flow.library()
    for req in flow.state()["requirements"]:
        chapter = next(c for c in chapters if c["volume"] == req["volume"])
        flow.write("/requirements/" + req["id"], {"chapter_id": chapter["id"],
                   "evidence_ids": [evidence["id"]] if req["volume"] == "business" else []}, "PATCH")
    flow.confirm_plan({"chapters": [{"id": c["id"], "title": c["title"], "volume": c["volume"]} for c in chapters]})
    for chapter in flow.state()["chapters"]:
        flow.commit(chapter["id"], COMMITTED[chapter["volume"]])
    check = flow.write("/checks", {"volume": "all"})["check"]
    missing = [i for i in check["issues"] if i["code"] == "MATRIX_RESPONSE_MISSING"
               and any(r["id"] == i.get("requirement_id") and r["volume"] == "business" for r in flow.state()["requirements"])]
    assert not missing, f"资格行不得因响应空被误拦：{missing}"


def test_fix2_finalize_shared_response_judgment(client):
    """星号关键条款 awaiting（technical_only 项目才有 SSOT 路径）：
    占位正文时定稿 409 且 blocker 与响应/待补相关；写回有效承诺正文后定稿放行。"""
    from test_technical_only import TechFlow
    from conftest import release_releasable_check_issues

    flow = TechFlow(client).ready()
    technical = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    tech_rows = [r for r in flow.state()["requirements"] if r.get("technical_clause")]
    assert tech_rows and all(r.get("response_origin") == "awaiting_generation" for r in tech_rows), \
        "technical_only 技术行必须带 technical_clause + awaiting_generation（SSOT 提炼路径）"
    # 占位正文覆盖：awaiting 关键条款无可提炼真源，定稿必须 409
    flow.commit(technical["id"], "【待补：巡检方案】")
    check = flow.write("/checks", {"volume": "all"})["check"]
    if not check["passed"]:
        check = release_releasable_check_issues(client, flow.id, check, flow.headers)
    result = client.post(f"{flow.path}/volumes/technical/finalize", json={"check_id": check["id"]}, headers=_headers(flow))
    assert result.status_code == 409, f"占位正文下定稿必须阻断：{result.status_code} {result.text}"
    # 写回有效承诺正文：共享判定放行（正文真源已存在），完整走通定稿链路
    flow.commit(technical["id"], COMMITTED["technical"])
    flow.cross_reviewed("technical")
    check = flow.write("/checks", {"volume": "all"})["check"]
    if not check["passed"]:
        check = release_releasable_check_issues(client, flow.id, check, flow.headers)
    result = client.post(f"{flow.path}/volumes/technical/finalize", json={"check_id": check["id"]}, headers=_headers(flow))
    assert result.status_code == 200, f"有效正文后定稿必须放行：{result.status_code} {result.text}"


def test_fix2_effective_response_unit():
    """共享判定单元语义：response 有效直过；awaiting 需正文真源；其余空响应无效。"""
    assert effective_response_present({"response": "无偏离。按招标要求响应。"})
    assert not effective_response_present({"response": ""})
    assert not effective_response_present({"response": "【待补：响应用】"})
    awaiting = {"response": "", "response_origin": "awaiting_generation", "technical_clause": True}
    assert not effective_response_present(awaiting, "")
    assert not effective_response_present(awaiting, "【待补：方案】")
    assert not effective_response_present(awaiting, "待人工补充：巡检安排")
    assert effective_response_present(awaiting, "我司每月完成巡检并提交报告。")
    # 非技术行无 SSOT 路径：即便 awaiting 字样也不放行（防御性）
    non_tech = {"response": "", "response_origin": "awaiting_generation", "technical_clause": False}
    assert not effective_response_present(non_tech, "任意正文")

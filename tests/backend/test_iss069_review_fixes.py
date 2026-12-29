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

# ---------- 二轮封板：四项边界修复 ----------

def test_r2_fix1_cross_chapter_boundary_not_exempted():
    """跨页续句保留，但结构大标题硬收束：下一章未编号远程运维要求不得被 6.2 豁免连坐。"""
    workflow = {"files": {"f1": {"file_role": "tender", "pages": [
        {"text": "6.1 乙方应遵守甲方现场管理制度。\n6.2 乙方须驻场值守，在甲方指定现场安排驻点运维人员。\n（未要求驻场的标段不含本条）", "page": 37},
        {"text": "第三章 运维服务要求\n乙方提供7×24小时远程运维服务，一般故障2小时内响应并解决。", "page": 38},
    ]}}}
    profile = extract_service_profile(workflow)
    blob = str(profile.get("service_mode_snippets") or "") + str(profile.get("sla_response") or "")
    assert "驻场值守" not in blob, "豁免的 6.2 驻场条款不得进事实表"
    assert "远程运维" in blob, f"下一章远程运维要求不得被豁免连坐：{blob}"
    exempted = exempted_conditional_segments(workflow)
    joined = "\n".join(exempted)
    assert "驻场值守" in joined, "6.2 豁免段仍须检出"
    assert "远程运维" not in joined, "第三章内容不得进入豁免段"


def test_r2_fix1_subitem_continuation_still_crosses_page():
    """普通续段与 (1)/① 子项跨页继续归属当前编号条款（跨页能力不因边界收束丢失）。"""
    workflow = {"files": {"f1": {"file_role": "tender", "pages": [
        {"text": "6.2 乙方提供现场值守服务，在甲方指定现场安排驻点运维人员。", "page": 37},
        {"text": "（1）值守人员须具备相应技能。\n（未要求驻场的标段不含本条）\n6.3 乙方应保密。", "page": 38},
    ]}}}
    exempted = exempted_conditional_segments(workflow)
    joined = "\n".join(exempted)
    assert "驻点运维人员" in joined, "跨页续段+子项仍归属 6.2，整条豁免须覆盖首段"


def test_r2_fix2_manual_response_regenerated_on_edit(client):
    """响应方式/说明变更后 manual 文本同步刷新：偏离→满足后不再按旧偏离阻断。"""
    flow = ProjectFlow(client)
    flow.reviewed()
    row = flow.state()["requirements"][0]
    # 先存「偏离」+说明
    result = flow.write("/requirements/" + row["id"], {"response_type": "deviate", "deviation_reason": "无法按期交付"}, "PATCH")
    first = result["requirement"]
    assert "偏离" in first["response"] and "无法按期交付" in first["response"], first
    assert first.get("response_origin") == "manual"
    # 改为「满足」：manual 文本必须被重新生成，旧偏离口径不得残留
    result = flow.write("/requirements/" + row["id"], {"response_type": "comply"}, "PATCH")
    second = result["requirement"]
    assert "无法按期交付" not in second["response"], f"旧偏离说明必须清除：{second['response']}"
    assert "无偏离" in second["response"], second["response"]
    assert second.get("deviation_type") in (None, "", "none", "comply") or "偏" not in str(second.get("deviation_type")), second
    # 仅改说明也刷新：满足→偏离新说明
    flow.write("/requirements/" + row["id"], {"response_type": "deviate", "deviation_reason": "人员不足"}, "PATCH")
    result = flow.write("/requirements/" + row["id"], {"deviation_reason": "资源排期冲突"}, "PATCH")
    assert "资源排期冲突" in result["requirement"]["response"]
    assert "人员不足" not in result["requirement"]["response"]


def test_r2_fix3_exact_match_prevents_cross_page_hijack():
    """第2页普通条款先占位、第1页精确评分项后出：仅第1页为评分点，第2页不被劫持。"""
    page1 = "评分表\n| 技术部分 | 日常巡检方案（4分） | 方案详尽合理得0-4分 |"
    page2 = "3.1 乙方须在日常巡检方案中提供每月巡检报告，报告须加盖公章。"
    workflow = _extract_workflow([page1, page2])
    rows = list(workflow["requirements"].values())
    scoring_rows = [r for r in rows if r.get("score") is not None or r.get("score_item")]
    assert scoring_rows, "评分项必须落库"
    for r in scoring_rows:
        page = (r.get("source") or {}).get("page")
        assert page == 1, f"评分点页码来源必须为第1页，实际 {page}：{str(r.get('text'))[:30]}"
    page2_rows = [r for r in rows if (r.get("source") or {}).get("page") == 2]
    assert page2_rows, "第2页普通条款必须存在"
    for r in page2_rows:
        assert r.get("score") is None and not r.get("score_item"), \
            f"第2页普通条款不得被误标为评分项：{r.get('score')}/{r.get('score_item')}"
        assert r.get("section_kind") != "scoring", \
            f"第2页普通条款不得被改为评分类：{r.get('section_kind')}"


def test_r2_fix4_critical_clause_requires_substantive_match(client):
    """星号关键条款：章节仅写无关非空正文 → 定稿 409；补写实质承诺后 → 200。"""
    from test_technical_only import TechFlow
    from conftest import release_releasable_check_issues

    flow = TechFlow(client).ready()
    technical = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    # 诚实边界：technical_only 萃取链路会剥离行首 ★（SPEC_LINE 不捕获），存量行为。
    # 本测试聚焦定稿门禁对星号行的实质匹配判定，故经仓储接缝为巡检行补标 star——
    # 与 test_reference_flow.store_retrieved_response 同一测试授权模式。
    patrol = next(r for r in flow.state()["requirements"] if "巡检" in str(r.get("text") or ""))
    repo = client.app.state.service.repository

    def mark_star(state):
        row = state.workflows[flow.id]["requirements"][patrol["id"]]
        row["importance"] = "star"
        state.projects[flow.id].revision += 1
    repo.transaction(mark_star)
    # The changed star requirement is a source change, so the previous plan must be reconfirmed.
    outline = flow.state()["technical_outline"]
    flow.confirm_plan({"scope": "technical", "chapters": [{"id": technical["id"], "title": outline.get("title") or technical["title"], "volume": "technical", "fact_ids": [], "writing_points": ""}], "confirm_outline": True})
    critical = [r for r in flow.state()["requirements"]
                if r.get("technical_clause") and (r.get("importance") == "star" or "★" in str(r.get("text") or "") or r.get("star"))]
    assert critical, "星号关键行必须存在"

    def finalize_status():
        check = flow.write("/checks", {"volume": "all"})["check"]
        if not check["passed"]:
            check = release_releasable_check_issues(client, flow.id, check, flow.headers)
        result = client.post(f"{flow.path}/volumes/technical/finalize", json={"check_id": check["id"]}, headers=_headers(flow))
        return result

    # 非空、非占位但与星号条款（每月巡检报告）无关的正文：必须 409
    flow.commit(technical["id"], "我司提供7×24小时远程故障响应服务，故障发生后2小时内到场处置，全年无休。")
    result = finalize_status()
    assert result.status_code == 409, f"无关正文必须拦截：{result.status_code} {result.text}"
    # 补写针对每月巡检报告的实质承诺：放行
    flow.commit(technical["id"], "我司每月完成系统巡检并提交巡检报告，报告由项目负责人复核后按期交付甲方。")
    flow.cross_reviewed("technical")
    result = finalize_status()
    assert result.status_code == 200, f"实质承诺正文必须放行：{result.status_code} {result.text}"


# ---------- 三轮封板：三项收口修复 ----------

def test_r3_fix1_pending_section_stays_unavailable():
    """目标小节明确存在但正文为待补：禁止回退整章提炼，保持 unavailable/待生成后回填。"""
    from icg.domain.technical_volume import _content_response_detail
    content = (
        "1.1 巡检方案\n"
        "待补\n"
        "\n"
        "1.2 培训方案\n"
        "我司提供完整培训服务，覆盖操作与运维人员。\n"
    )
    row = {"text": "★技术要求：每月完成巡检并提交报告。", "extracted_summary": "", "source": {}}
    text, kind = _content_response_detail(content, {"number": "1.1", "title": "巡检方案"}, row)
    assert kind == "unavailable", f"待补小节不得回退整章冒充已响应：{kind} {text}"
    assert text == "待生成后回填"
    assert "专项响应措施" not in text


def test_r3_fix1_flat_content_unmatched_is_unavailable_not_fallback():
    """扁平正文整章回退也未命中实质内容：必须 unavailable，严禁兜底模板。"""
    from icg.domain.technical_volume import _content_response_detail
    content = "我司提供7×24小时远程故障响应服务，故障发生后2小时内到场处置。"
    row = {"text": "★技术要求：每月完成巡检并提交报告。", "extracted_summary": "", "source": {}}
    text, kind = _content_response_detail(content, {}, row)
    assert kind == "unavailable", f"扁平正文未命中必须 unavailable：{kind} {text}"
    assert "专项响应措施" not in text
    # 对照：扁平正文命中时仍正常提炼
    matched_text, matched_kind = _content_response_detail(
        "我司每月完成系统巡检并提交巡检报告，报告由负责人复核。", {},
        {"text": "★技术要求：每月完成巡检并提交报告。", "extracted_summary": "", "source": {}},
    )
    assert matched_kind == "matched" and "巡检" in matched_text


def _r28_state(chapter_content):
    from types import SimpleNamespace
    chapter = SimpleNamespace(id="ch1", project_id="p1", volume="technical", content=chapter_content)
    state = SimpleNamespace(chapters={"ch1": chapter})
    row = {
        "id": "req-r28", "text": "关键技术指标：数据库故障后须在2小时内恢复服务",
        "volume": "technical", "category": "technical", "technical_clause": True,
        "response": "", "response_origin": "awaiting_generation", "chapter_id": "ch1",
        "status": "confirmed", "source": {},
    }
    workflow = {"requirements": {"req-r28": row}}
    return state, workflow


def test_r3_fix2_r28_unstarred_indicator_requires_substantive_match():
    """未标星关键技术指标条款：无关正文（培训）不得放行——R28 缺失响应阻断。"""
    from icg.domain.compliance_rules import ComplianceRulesEngine
    state, workflow = _r28_state("我司提供完整培训服务，覆盖操作与运维人员，培训每年两次。")
    result = ComplianceRulesEngine._legacy_misaligned_r28(state, None, workflow)
    assert not result.passed, "无关正文必须阻断"
    assert any("未填写具体响应参数" in i["message"] for i in result.issues), result.issues


def test_r3_fix2_r28_fragment_negative_deviation_detected():
    """正文写「4小时内恢复」对条款「2小时内恢复」构成负偏离——作用在提炼片段上。"""
    from icg.domain.compliance_rules import ComplianceRulesEngine
    state, workflow = _r28_state("我司承诺数据库故障后4小时内恢复服务，并提供完整巡检。")
    result = ComplianceRulesEngine._legacy_misaligned_r28(state, None, workflow)
    assert not result.passed, "4小时对2小时必须检出负偏离"
    assert any("负偏离" in i["message"] for i in result.issues), result.issues
    # 正文写「2小时内恢复」：满足条款，通过
    state2, workflow2 = _r28_state("我司承诺数据库故障后2小时内恢复服务，并提供完整巡检。")
    result2 = ComplianceRulesEngine._legacy_misaligned_r28(state2, None, workflow2)
    assert result2.passed, f"2小时内恢复必须通过：{result2.issues}"


def test_r3_fix3_embedded_enumeration_not_structure_boundary():
    """编号条款内嵌「一、人员安排」不切断条款：整条（含首句）仍被豁免。"""
    text = (
        "6.1 乙方应遵守甲方现场管理制度。\n"
        "6.2 乙方应安排驻场工程师负责现场值守。\n"
        "一、人员安排\n"
        "值守人员须具备相应技能与经验。\n"
        "（未要求驻场的标段不含本条）\n"
        "6.3 乙方应对服务过程中知悉的甲方商业秘密保密。\n"
    )
    workflow = {"files": {"f1": {"file_role": "tender", "pages": [{"text": text, "page": 37}]}}}
    exempted = exempted_conditional_segments(workflow)
    joined = "\n".join(exempted)
    assert "驻场工程师" in joined, f"内嵌一、不得切断豁免回溯，首句仍须豁免：{joined}"
    assert "人员安排" in joined
    # 跨章不连坐回归保持：下一章内容不得进入豁免段
    cross = (
        "6.2 乙方须驻场值守。\n（未要求驻场的标段不含本条）\n"
        "第三章 运维服务要求\n"
        "乙方提供7×24小时远程运维服务。\n"
    )
    workflow2 = {"files": {"f1": {"file_role": "tender", "pages": [{"text": cross, "page": 37}]}}}
    joined2 = "\n".join(exempted_conditional_segments(workflow2))
    assert "驻场值守" in joined2 and "远程运维" not in joined2


# ---------- 终板修复1：R28 时限 action 分桶 + 单位族 + 否定保护 ----------

def test_r4_fix1_time_actions_not_cross_compared():
    """时限比较严格按 action 分桶：响应/到场/恢复互不混比。"""
    from icg.domain.compliance_rules import ComplianceRulesEngine as E
    clause = "一级故障须在30分钟内响应，2小时内恢复服务"
    # 双方同写 30分钟响应 + 2小时恢复：通过（无负偏离）
    assert not E._time_bound_negative_deviation_impl(clause, "我司承诺一级故障30分钟内响应，2小时内恢复服务")
    # 恢复改为 4 小时：同 action（recovery）更慢——负偏离
    assert E._time_bound_negative_deviation_impl(clause, "我司承诺一级故障30分钟内响应，4小时内恢复服务")
    # 反方向的响应 4 小时不得拿去和恢复 2 小时混比（响应慢于恢复要求属另一 action，本函数不误报）
    assert not E._time_bound_negative_deviation_impl("须在2小时内恢复服务", "我司承诺4小时内响应，1小时内恢复服务")
    # 正文更快（2小时恢复对4小时要求）不构成负偏离
    assert not E._time_bound_negative_deviation_impl("须在4小时内恢复服务", "我司承诺2小时内恢复服务")


def test_r4_fix1_onsite_within_arrive_compatible():
    """「之内到达现场」兼容识别，到场 action 同族比较。"""
    from icg.domain.compliance_rules import ComplianceRulesEngine as E
    assert E._time_bound_negative_deviation_impl("须在2小时内到场", "我司承诺4小时之内到达现场")
    assert not E._time_bound_negative_deviation_impl("须在2小时内到场", "我司承诺1小时之内到达现场")
    # 「内完成恢复」兼容识别
    assert E._time_bound_negative_deviation_impl("须在2小时内恢复", "我司承诺4小时内完成恢复")


def test_r4_fix1_workday_not_silently_equivalent():
    """招标自然日 vs 正文工作日：天数相同/更大视为不满足，绝不静默放行。"""
    from icg.domain.compliance_rules import ComplianceRulesEngine as E
    assert E._time_bound_negative_deviation_impl("须在2自然日内交付", "我司承诺2个工作日内交付")
    assert E._time_bound_negative_deviation_impl("须在2自然日内交付", "我司承诺3个工作日内交付")
    # 同族自然日正常可比
    assert not E._time_bound_negative_deviation_impl("须在2自然日内交付", "我司承诺2自然日内交付")
    assert E._time_bound_negative_deviation_impl("须在2自然日内交付", "我司承诺3自然日内交付")
    # 双方同为工作日：同族可比
    assert not E._time_bound_negative_deviation_impl("须在5个工作日内交付", "我司承诺5个工作日内交付")
    assert E._time_bound_negative_deviation_impl("须在5个工作日内交付", "我司承诺7个工作日内交付")


def test_r4_fix1_negated_deviation_not_blocked():
    """「不存在实质性负偏离」等明确否定表述不触发阻断；数值承诺仍由数值校验把关。"""
    from icg.domain.compliance_rules import ComplianceRulesEngine
    state, workflow = _r28_state("我司承诺数据库故障后2小时内恢复服务，不存在实质性负偏离。")
    result = ComplianceRulesEngine._legacy_misaligned_r28(state, None, workflow)
    assert result.passed, f"否定表述不得误阻断：{result.issues}"
    # 同句另有明确超时数值承诺：仍由数值校验拦截
    state2, workflow2 = _r28_state("我司承诺数据库故障后4小时内恢复服务，不存在实质性负偏离。")
    result2 = ComplianceRulesEngine._legacy_misaligned_r28(state2, None, workflow2)
    assert not result2.passed, "超时数值承诺必须仍被拦截"
    # 「无实质性负偏离」「无负偏离」形态同样不触发
    for text in ("我司承诺数据库故障后2小时内恢复服务，无实质性负偏离。",
                 "我司承诺数据库故障后2小时内恢复服务，无负偏离。"):
        st, wf = _r28_state(text)
        assert ComplianceRulesEngine._legacy_misaligned_r28(st, None, wf).passed, text


def test_r4_fix1_r28_integration_same_action_pass_and_block():
    """R28 集成三态：同写 30分钟响应+2小时恢复通过；恢复改 4 小时阻断；到场 4 小时对 2 小时要求阻断。"""
    from icg.domain.compliance_rules import ComplianceRulesEngine
    state, workflow = _r28_state("我司承诺数据库故障后30分钟内响应，2小时内恢复服务。")
    # 条款为「2小时内恢复服务」：正文同 action 同时限——通过
    assert ComplianceRulesEngine._legacy_misaligned_r28(state, None, workflow).passed
    state2, workflow2 = _r28_state("我司承诺数据库故障后30分钟内响应，4小时内恢复服务。")
    result2 = ComplianceRulesEngine._legacy_misaligned_r28(state2, None, workflow2)
    assert not result2.passed and any("负偏离" in i["message"] for i in result2.issues), result2.issues
    # 到场场景：条款换写到场要求
    st3, wf3 = _r28_state("我司承诺故障发生后4小时之内到达现场，并每月巡检。")
    wf3["requirements"]["req-r28"]["text"] = "关键技术指标：故障发生后须在2小时内到场"
    result3 = ComplianceRulesEngine._legacy_misaligned_r28(st3, None, wf3)
    assert not result3.passed and any("负偏离" in i["message"] for i in result3.issues), result3.issues


# ---------- 终板修复2：outline_heading_markers 透传，内嵌编号标题不误切空节 ----------

def test_r4_fix2_embedded_subheading_section_distills():
    """`1.1 巡检安排` 下首行即内嵌 `1.1.1 巡检步骤`：节正文不得被判空，正常提炼响应。"""
    from icg.domain.technical_volume import _content_response_detail, outline_heading_markers, section_body
    outline = {"headings": [
        {"number": "1", "title": "运维服务方案"},
        {"number": "1.1", "title": "巡检安排", "requirement_id": "r1"},
        {"number": "1.2", "title": "培训方案", "requirement_id": "r2"},
    ]}
    content = """1 运维服务方案
1.1 巡检安排
1.1.1 巡检步骤
我司承诺每月提交巡检报告，覆盖全部在用系统。
1.2 培训方案
我司提供完整操作培训服务。
"""
    markers = outline_heading_markers(outline)
    # 节正文定位：内嵌 1.1.1 不作边界，1.2 目录标题仍是边界
    body = section_body(content, "1.1", "巡检安排", markers)
    assert "每月提交巡检报告" in body, f"节正文不得为空或被误切：{body!r}"
    assert "培训" not in body, "下一目录标题仍须正确截断"
    heading = {"number": "1.1", "title": "巡检安排", "requirement_id": "r1"}
    row = {"id": "r1", "text": "每月提交巡检报告", "volume": "technical", "response_type": "comply", "status": "confirmed"}
    response, source = _content_response_detail(content, heading, row, markers)
    assert source == "matched", f"内嵌标题节必须实质命中而非待回填：{source}/{response}"
    assert "巡检报告" in response and "待生成后回填" not in response


def test_r4_fix2_table_rows_wiring_uses_outline_markers():
    """接线验证：偏离表 table_rows 全链路使用目录 markers，内嵌编号标题节不再显示待生成后回填。"""
    from icg.domain.technical_volume import table_rows
    workflow = {
        "technical_outline": {"headings": [
            {"number": "1", "title": "运维服务方案"},
            {"number": "1.1", "title": "巡检安排", "requirement_id": "r1"},
            {"number": "1.2", "title": "培训方案", "requirement_id": "r2"},
        ]},
        "requirements": {
            "r1": {"id": "r1", "text": "每月提交巡检报告", "volume": "technical", "technical_clause": True, "response_type": "comply", "status": "confirmed"},
            "r2": {"id": "r2", "text": "提供操作培训", "volume": "technical", "technical_clause": True, "response_type": "comply", "status": "confirmed"},
        },
    }
    content = """1 运维服务方案
1.1 巡检安排
1.1.1 巡检步骤
我司承诺每月提交巡检报告，覆盖全部在用系统。
1.2 培训方案
我司提供完整操作培训服务。
"""
    sample = {"headers": ["序号", "招标文件条款", "偏离", "响应"], "scope": "technical"}
    rows = table_rows(sample, workflow, content=content)
    assert rows, "偏离表必须产出条款行"
    inspection = next(r for r in rows if "巡检报告" in r[1])
    response_cell = inspection[3]
    assert "待生成后回填" not in response_cell, f"巡检行不得显示待生成后回填：{response_cell}"
    assert "巡检报告" in response_cell
    # 既有红线保留：真正待补的小节仍保持 unavailable（不借用他节响应）
    content_pending = """1 运维服务方案
1.1 巡检安排
待补
1.2 培训方案
我司提供完整操作培训服务。
"""
    rows2 = table_rows(sample, workflow, content=content_pending)
    inspection2 = next(r for r in rows2 if "巡检报告" in r[1])
    assert "待生成后回填" in inspection2[3], f"真待补小节仍须待回填，不得借用培训节：{inspection2[3]}"

# 为什么有这个文件：ISSUE-069 T02 定向回归——条件性驻场条款整条级豁免堵漏。
# 实证（重庆中烟五标段）：合同 6.2 条跨两段三句，「（未要求驻场的标段不含本条）」尾注在
# 第二段末尾，按句号切分后主干句「在甲方指定现场安排驻点运维人员」穿透进事实表 on_site
# 承诺并铺遍全书；同时 80 字硬截断把句子截在半句处注入 prompt。
# 边界：第五章真实运维要求（7×24 远程运维、5*8 外 2 小时到场、一般 2h/严重 24h SLA）
# 无豁免标注，严禁被整条级排除误伤。
from __future__ import annotations

from icg.domain.technical_fact_prefill import (
    exempted_conditional_segments,
    extract_service_profile,
    split_numbered_clauses,
)


def _wf(text: str) -> dict:
    return {"files": {"f1": {"file_role": "tender", "pages": [{"text": text, "page": 37}]}}}


# 重庆中烟第 37 页合同 6.2 条真实形态：跨两段三句，尾注在第二段末尾。
CQ_62 = (
    "6.1 乙方应遵守甲方现场管理制度。\n"
    "6.2 乙方提供 5*8 小时的现场值守服务，在甲方指定现场安排驻点运维人员，负责应用系统日常值守与响应。\n"
    "乙方应保证值守人员具备相应技能与经验，人员更换须提前书面报备。\n"
    "（未要求驻场的标段不含本条）\n"
    "6.3 乙方应对服务过程中知悉的甲方商业秘密保密。\n"
)

# 第五章真实运维要求：远程运维+到场 SLA，无任何豁免标注。
CH5_REAL = (
    "5.3 乙方提供7×24小时远程运维服务，5*8小时以外出现故障时2小时内到场处置。\n"
    "一般故障2小时内响应并解决，严重故障24小时内解决。\n"
)


def test_whole_clause_exemption_covers_multi_paragraph_clause():
    """6.2 跨两段三句：尾注在第二段末尾，整条豁免必须回溯覆盖第一段的 5*8 现场值守。"""
    profile = extract_service_profile(_wf(CQ_62))
    blob = profile.get("service_mode_snippets", "") + profile.get("sla_response", "")
    assert "驻点运维人员" not in blob
    assert "现场值守" not in blob
    # 相邻的 6.1/6.3 不受影响条款仍可被正常扫描（保密句不含 SLA/模式词，自然不进）
    audit = _wf(CQ_62)
    extract_service_profile(audit)
    skipped = (audit.get("fact_prefill_audit") or {}).get("skipped_conditional") or []
    assert any("驻点" in item or "值守" in item or "6.2" in item for item in skipped), skipped


def test_real_ch5_remote_service_not_harmed():
    """无豁免标注的第五章真实 7×24 远程运维与到场 SLA 必须保留进事实表。"""
    profile = extract_service_profile(_wf(CH5_REAL))
    assert "远程运维" in profile["service_mode_snippets"]
    assert profile["sla_response"], "2小时内到场 SLA 必须抽出"
    assert "2小时" in profile["sla_response"]


def test_mixed_pages_exemption_scoped_to_clause_only():
    """同一页既有豁免条款又有真实要求：只豁免 6.2 整条，真实远程运维句不连坐。"""
    text = CQ_62 + CH5_REAL
    profile = extract_service_profile(_wf(text))
    assert "远程运维" in profile["service_mode_snippets"]
    assert "驻点运维人员" not in profile["service_mode_snippets"]
    assert "现场值守" not in profile["service_mode_snippets"]


def test_no_half_sentence_truncation():
    """取消 80 字硬截断：收录的服务模式句必须是完整句，不得截在半句中间。"""
    long_clause = (
        "5.4 乙方提供7×24小时远程运维服务，"
        + "通过监控平台对应用系统运行状态进行全天候监测，" * 2
        + "发现异常及时通知甲方。\n"
    )
    profile = extract_service_profile(_wf(long_clause))
    for snippet in profile["service_mode_snippets"].split("；"):
        if not snippet:
            continue
        # 完整句收尾必须是句读或自然结尾，严禁截在「在甲方指定现场安排」类半句
        assert not snippet.endswith(("在", "安排", "，", "、", "对", "通过")), snippet


def test_split_numbered_clauses_segments():
    segments = split_numbered_clauses(CQ_62)
    by_no = {no: seg for no, seg in segments if no}
    assert "6.2" in by_no
    assert "驻点运维人员" in by_no["6.2"]
    assert "未要求驻场的标段不含本条" in by_no["6.2"], "尾注必须与主干同属 6.2 段"
    assert "保密" not in by_no["6.2"], "6.3 内容不得混入 6.2 段"


def test_exempted_segments_surface_for_mount_exclusion():
    segs = exempted_conditional_segments(_wf(CQ_62))
    assert any("驻点运维人员" in seg for seg in segs), segs
    # 真实远程运维页无任何豁免段
    assert exempted_conditional_segments(_wf(CH5_REAL)) == []


def test_conditional_in_sentence_still_skipped():
    """句内条件（如需驻场/视情况）沿用既有逐句排除，不回归。"""
    text = "5.9 如需驻场服务，乙方应另行安排人员。\n5.10 乙方提供7×24小时远程运维服务。\n"
    profile = extract_service_profile(_wf(text))
    assert "如需驻场" not in profile["service_mode_snippets"]
    assert "远程运维" in profile["service_mode_snippets"]


def test_exempted_clause_rows_excluded_from_mounting():
    """挂载联动：豁免条款派生的 requirement 行打标后不进入可挂载池。"""
    import pytest  # noqa: F401
    from icg.domain.technical_clause_extract import apply_technical_extract
    from icg.domain.technical_outline import _mountable_clauses

    workflow = {"requirements": {}}
    pages = [CQ_62 + CH5_REAL]
    apply_technical_extract(workflow, "f1", pages, set())
    exempted = [
        row for row in workflow["requirements"].values()
        if row.get("service_conditional_exempted")
    ]
    assert exempted, "6.2 豁免段派生的条款行必须打标"
    for row in exempted:
        assert "驻" in str(row.get("text") or "") + str((row.get("source") or {}).get("quote") or "") or "值守" in str(row.get("text") or "") + str((row.get("source") or {}).get("quote") or "")
    mountable = _mountable_clauses(workflow)
    for row in exempted:
        assert row not in mountable, "豁免条款行不得进入可挂载池"
    # 真实远程运维条款不连坐：第五章派生行仍可挂载
    remote = [
        row for row in workflow["requirements"].values()
        if "远程运维" in str(row.get("text") or "") + str((row.get("source") or {}).get("quote") or "")
    ]
    if remote:
        assert any(not row.get("service_conditional_exempted") for row in remote)

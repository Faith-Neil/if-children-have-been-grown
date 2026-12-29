# 为什么有这个文件：锁定 ISSUE-077 封板 Review 修复：分值证据归属、混排档位边界、兜底截断降质与人工复核闭环。
# 它解决什么问题：防止 SLA/数量数字冒充评分、给分档位被拆成评分项、部分挽救绕过人工复核、同源重试被旧指纹门禁卡死。
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from icg_demo.main import create_app
from test_reference_flow import login
from test_technical_sources import _docx, _project, _upload


def test_numeric_sla_quantities_and_clause_numbers_are_not_score_evidence():
    from icg.domain.scoring_table import verify_llm_scoring_items

    negative_cases = [
        (["合同条款\n乙方应在2小时内提供故障响应服务。"],
         {"item": "故障响应服务", "score": 2, "criteria": "2小时内响应", "quote": "乙方应在2小时内提供故障响应服务。", "page": 1}),
        (["合同条款\n2. 乙方应在5天内完成备件更换。"],
         {"item": "备件更换", "score": 5, "criteria": "5天内完成", "quote": "2. 乙方应在5天内完成备件更换。", "page": 1}),
        (["合同条款\n乙方应安排5人提供130台设备，存储不少于30MB。"],
         {"item": "设备保障", "score": 30, "criteria": "存储不少于30MB", "quote": "乙方应安排5人提供130台设备，存储不少于30MB。", "page": 1}),
        (["须知摘要\n价格占35%、服务方案占20%。"],
         {"item": "服务方案", "score": 20, "criteria": "服务方案占20%", "quote": "价格占35%、服务方案占20%。", "page": 1}),
        (["合同条款\n乙方预计8分钟内响应。"],
         {"item": "故障响应", "score": 8, "criteria": "8分钟内响应", "quote": "乙方预计8分钟内响应。", "page": 1}),
    ]
    for pages, item in negative_cases:
        accepted, rejected = verify_llm_scoring_items([item], pages)
        assert accepted == []
        assert rejected and rejected[0]["reason"] == "score_not_in_source"

    positive_cases = [
        (["评标办法\n服务方案（4分）：内容完整得4分。"], 4, "服务方案（4分）"),
        (["评标办法\n服务方案：完全满足得5分。"], 5, "服务方案：完全满足得5分。"),
        (["评标办法\n服务方案：按满足程度0-2分。"], 2, "服务方案：按满足程度0-2分。"),
        (["评标办法\n服务方案（2.50分）：内容完整。"], 2.5, "服务方案（2.50分）"),
    ]
    for pages, score, quote in positive_cases:
        accepted, rejected = verify_llm_scoring_items(
            [{"item": "服务方案", "score": score, "criteria": quote, "quote": quote, "page": 1}], pages,
        )
        assert not rejected
        assert accepted and accepted[0].score == float(score)

    table = ["评标办法\n| 序号 | 评分因素 | 评分标准 | 分值 |\n| 1 | 运维方案 | 方案完整 | 20 |"]
    accepted, rejected = verify_llm_scoring_items(
        [{"item": "运维方案", "score": 20, "criteria": "方案完整", "quote": "| 1 | 运维方案 | 方案完整 | 20 |", "page": 1}], table,
    )
    assert not rejected and len(accepted) == 1


def test_mixed_rows_ignore_grade_tiers_bound_next_item_and_require_scoring_area():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    scoring_page = "评标办法\n服务方案（10分）：优秀（10分），良好（8分），一般（5分）。应急保障（6分）：响应及时得6分。"
    rows = extract_scoring_rows([scoring_page])
    assert [(row.text, row.extra.get("score")) for row in rows] == [("服务方案", 10.0), ("应急保障", 6.0)]
    service = rows[0].extra.get("criteria") or ""
    assert "优秀（10分）" in service
    assert "应急保障" not in service

    plain_page = "合同条款\n服务方案（10分）：优秀（10分），良好（8分），一般（5分）。应急保障（6分）：响应及时得6分。"
    assert extract_scoring_rows([plain_page]) == []


def test_mixed_rows_use_real_title_offset_and_continue_scoring_area_across_pages():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    rows = extract_scoring_rows([
        "评标办法\n服务方案（10分）：每月巡检并提交报告 运维保障（8分）：须提供备件。"
    ])
    assert [(row.text, row.extra.get("score")) for row in rows] == [("服务方案", 10.0), ("运维保障", 8.0)]
    assert rows[0].extra.get("criteria") == "每月巡检并提交报告"

    continuation_line = (
        "应急保障（6分）：须提供备件并建立应急响应机制，明确值班安排、处置流程、升级路径和恢复确认要求，"
        "确保重大故障发生时能够持续跟踪并闭环处理。 运维方案（8分）：方案完整且可执行，覆盖巡检、备份、监控、"
        "演练、报告、人员分工与质量控制安排，并说明服务目标、实施步骤、验收方式、风险控制措施和持续改进措施等内容。"
    )
    assert len(continuation_line) > 150
    pages = [
        "评标办法\n服务方案（10分）：优秀（10分），良好（8分），一般（5分）。",
        continuation_line,
        "第四章 合同条款\n运维保障（8分）：须提供备件。",
    ]
    rows = extract_scoring_rows(pages)
    assert [(row.text, row.page, row.extra.get("score")) for row in rows] == [
        ("服务方案", 1, 10.0), ("应急保障", 2, 6.0), ("运维方案", 2, 8.0),
    ]


def test_connected_explicit_score_expressions_verify_and_rule_extract():
    from icg.domain.scoring_table import verify_llm_scoring_items
    from icg.domain.technical_clause_extract import extract_scoring_rows

    cases = [
        ("服务方案：分值为5分，根据方案完整性和可行性综合评审。", "服务方案", 5, "服务方案：分值为5分"),
        ("应急方案：计8分，根据响应能力评审。", "应急方案", 8, "应急方案：计8分"),
        ("运维方案：本项为6分，根据运维覆盖完整性评审。", "运维方案", 6, "运维方案：本项为6分"),
    ]
    for line, item, score, quote in cases:
        pages = [f"评标办法\n{line}"]
        accepted, rejected = verify_llm_scoring_items(
            [{"item": item, "score": score, "criteria": line, "quote": quote, "page": 1}], pages,
        )
        assert not rejected
        assert accepted and accepted[0].score == float(score)
        rows = extract_scoring_rows(pages)
        assert [(row.text, row.extra.get("score")) for row in rows] == [(item, float(score))]


def test_scored_technical_requirement_does_not_end_scoring_area():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    rows = extract_scoring_rows(["\n".join([
        "评标办法",
        "运维方案（8分）：须提供备件并明确保障流程。",
        "技术要求（5分）：提供系统兼容性和可维护性方案。",
        "服务方案（6分）：须提供备件和应急预案。",
    ])])
    assert [(row.text, row.extra.get("score")) for row in rows] == [
        ("运维方案", 8.0), ("技术要求", 5.0), ("服务方案", 6.0),
    ]
    assert rows[1].extra.get("criteria") == "提供系统兼容性和可维护性方案。"


def test_compound_contract_chapter_exits_but_unheaded_continuation_remains():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    continuation = (
        "应急保障（6分）：须提供备件并建立应急响应机制，明确值班安排、处置流程、升级路径和恢复确认要求，"
        "确保重大故障发生时能够持续跟踪并闭环处理。"
    )
    rows = extract_scoring_rows([
        "第三章 评标办法\n服务方案（10分）：根据方案完整性评审。",
        continuation,
        "第四章 合同条款及格式\n履约考核：服务质量（10分）按月验收，应急响应（5分）按超时次数扣减。",
    ])
    assert [(row.text, row.page, row.extra.get("score")) for row in rows] == [
        ("服务方案", 1, 10.0), ("应急保障", 2, 6.0),
    ]

    for heading in ("第四章 合同条款及格式", "第五章 技术需求及规格", "第六章 投标文件格式"):
        rows = extract_scoring_rows([
            "第三章 评标办法\n服务方案（10分）：根据方案完整性评审。",
            f"{heading}\n履约考核：服务质量（10分）按月验收，应急响应（5分）按超时次数扣减。",
        ])
        assert [(row.text, row.extra.get("score")) for row in rows] == [("服务方案", 10.0)]

    rows = extract_scoring_rows([
        "第三章 评标办法\n服务方案（10分）：根据方案完整性评审。",
        "第四章 合同条款及格式 履约考核：服务质量（10分）按月验收，应急响应（5分）按超时次数扣减。",
    ])
    assert [(row.text, row.extra.get("score")) for row in rows] == [("服务方案", 10.0)]


def test_part_total_header_starts_shared_scoring_area_for_mixed_rows():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    rows = extract_scoring_rows([
        "技术部分（30分）\n服务方案（10分）：每月巡检并提交报告 运维保障（8分）：须提供备件。"
    ])
    assert [(row.text, row.extra.get("score")) for row in rows] == [("服务方案", 10.0), ("运维保障", 8.0)]
    assert rows[0].extra.get("criteria") == "每月巡检并提交报告"
    assert rows[1].extra.get("criteria") == "须提供备件。"


def test_spaced_time_units_are_not_connected_score_evidence():
    from icg.domain.scoring_table import verify_llm_scoring_items
    from icg.domain.technical_clause_extract import extract_scoring_rows

    for line in ("服务响应时间：为5分 30秒，超时记录并告警。", "服务响应时间：为5分30秒，超时记录并告警。"):
        pages = [f"合同条款\n{line}"]
        assert extract_scoring_rows(pages) == []
        accepted, rejected = verify_llm_scoring_items(
            [{"item": "服务响应时间", "score": 5, "criteria": "5分30秒", "quote": line, "page": 1}], pages,
        )
        assert accepted == []
        assert rejected and rejected[0]["reason"] == "score_not_in_source"

    positive = "服务方案：分值为5分，根据方案完整性评审。"
    pages = [f"评标办法\n{positive}"]
    accepted, rejected = verify_llm_scoring_items(
        [{"item": "服务方案", "score": 5, "criteria": positive, "quote": "服务方案：分值为5分", "page": 1}], pages,
    )
    assert not rejected and accepted and accepted[0].score == 5.0
    assert [(row.text, row.extra.get("score")) for row in extract_scoring_rows(pages)] == [("服务方案", 5.0)]


def test_project_total_score_wins_over_conditional_per_item_score():
    from icg.domain.scoring_table import verify_llm_scoring_items
    from icg.domain.technical_clause_extract import extract_scoring_rows

    lines = [
        "运维保障：每提供一份演练记录，计2分；分值：10分。",
        "运维保障：分值：10分，每提供一份演练记录计2分。",
        "运维保障：每提供一份演练记录，计2分；满分10分。",
        "运维保障：最高10分，每提供一份演练记录计2分。",
        "（10分）运维保障：每提供一份演练记录，计2分。",
    ]
    for line in lines:
        pages = [f"评标办法\n{line}"]
        rows = extract_scoring_rows(pages)
        assert [(row.text, row.extra.get("score")) for row in rows] == [("运维保障", 10.0)]
        assert "计2分" in (rows[0].extra.get("criteria") or "")
        accepted, rejected = verify_llm_scoring_items(
            [{"item": "运维保障", "score": 10, "criteria": "每提供一份演练记录", "quote": line, "page": 1}], pages,
        )
        assert not rejected
        assert accepted and accepted[0].score == 10.0

    conditional_accepted, conditional_rejected = verify_llm_scoring_items(
        [{"item": "运维保障", "score": 2, "criteria": "每提供一份演练记录", "quote": lines[0], "page": 1}],
        [f"评标办法\n{lines[0]}"],
    )
    assert conditional_accepted == []
    assert conditional_rejected


def test_score_cleaning_preserves_conditional_score_details():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    rows = extract_scoring_rows([
        "评标办法\n服务方案（10分）：每提供一份有效演练报告，计2分，累计不超过10分。"
    ])
    assert [(row.text, row.extra.get("score")) for row in rows] == [("服务方案", 10.0)]
    assert rows[0].extra.get("criteria") == "每提供一份有效演练报告，计2分，累计不超过10分"


def test_scoring_fallback_truncation_is_project_degraded_signal():
    from icg.domain.parse_jobs import completion_for
    from icg.domain.technical_clause_extract import refresh_scoring_extract_gate

    workflow = {
        "files": {"f1": {"id": "f1"}},
        "scoring_extract_files": {"f1": {
            "signal_pages": [1], "table_rows": 0, "scoring_rows": 1,
            "llm_fallback": {"attempted": True, "accepted": 1, "rejected": 0, "error": "json_truncated_recovered", "truncated": True},
        }},
    }
    refresh_scoring_extract_gate(workflow)
    assert workflow["scoring_fallback_truncated"] is True
    assert workflow["scoring_extract_missing"] is False
    assert workflow["scoring_extract_audit"]["scoring_fallback_truncated"] is True

    status, message, error = completion_for(2, 0, {
        "extract_degraded": True, "scoring_fallback_truncated": True,
        "scoring_extract_missing": False, "timeout_count": 0, "pages_read": 1, "chunks_attempted": 1,
    })
    assert status == "completed"
    assert error and error["code"] == "EXTRACT_DEGRADED"
    assert "评分表模型兜底输出被截断，评分项可能不完整，请核对或重新解析" in message


def test_degraded_parse_allows_same_source_retry_manual_confirm_and_clears_parse_gate(monkeypatch):
    with TestClient(create_app()) as api:
        headers = login(api)
        project_id, revision = _project(api, headers)
        text = "\n".join([
            "评标办法",
            "评分标准：技术服务方案（10分），方案完整得10分。",
            "技术服务要求：提供每月数据库巡检并提交报告。",
            "应急响应要求：重大故障及时响应并处置。",
        ])
        uploaded = _upload(api, headers, project_id, revision, "招标.docx", content=_docx(text))
        assert uploaded.status_code == 200, uploaded.text

        import icg.domain.scoring_table as scoring_table
        import icg.domain.technical_model_extract as model_extract

        monkeypatch.setattr(model_extract, "usable_local_model", lambda provider: True)
        monkeypatch.setattr(model_extract, "extract_with_model", lambda pages, provider, on_chunk=None: {
            "items": [], "pages_read": len(pages), "skip_reason": "model returned no items", "timeout_count": 0,
            "chunks_attempted": 1, "extract_degraded": False, "truncated_chunks": 0, "parse_failed_chunks": 0,
            "chunk_failures": [], "scoring_rejected": [], "requirement_count": 0, "scoring_count": 0,
            "rejection_count": 0, "who_candidates": [], "agency": "",
        })
        fallback = {
            "attempted": True,
            "items": [{"item": "技术服务方案", "score": 10, "criteria": "完整得10分", "quote": "技术服务方案（10分），方案完整得10分", "page": 1}],
            "rejected": [], "error": "json_truncated_recovered", "finish_reason": "length",
            "completion_tokens": 3200, "raw_chars": 3200, "truncated": True,
        }
        monkeypatch.setattr(scoring_table, "extract_scoring_with_model", lambda pages, signal_pages, provider, **kwargs: dict(fallback))

        workspace = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        first = api.post(
            f"/api/v1/projects/{project_id}/parse",
            headers={**headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())}, json={},
        )
        assert first.status_code == 200, first.text
        workspace = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        assert workspace["extract_degraded"] is True
        assert workspace["scoring_fallback_truncated"] is True
        assert workspace["parse_confirmed"] is False
        assert any(row.get("score_item") == "技术服务方案" or row.get("text") == "技术服务方案" for row in workspace["requirements"])
        review = api.get(f"/api/v1/projects/{project_id}/parse/review", headers=headers)
        assert review.status_code == 200, review.text
        review_body = review.json()
        assert review_body["parse_confirmed"] is False
        assert review_body["extract_degraded"] is True
        assert review_body["scoring_fallback_truncated"] is True
        assert any("评分表模型兜底输出被截断" in hint for hint in review_body["reparse_hints"])

        retry = api.post(
            f"/api/v1/projects/{project_id}/parse",
            headers={**headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())}, json={},
        )
        assert retry.status_code == 200, retry.text

        workspace = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        for row in workspace["requirements"]:
            if row["status"] == "pending":
                rev = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()["revision"]
                patched = api.patch(
                    f"/api/v1/projects/{project_id}/requirements/{row['id']}",
                    headers={**headers, "If-Match": str(rev), "Idempotency-Key": str(uuid4())},
                    json={"status": "confirmed", "reason": "人工核对降质抽取结果"},
                )
                assert patched.status_code == 200, patched.text
        for fact in api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()["facts"]:
            if fact["status"] == "pending":
                rev = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()["revision"]
                patched = api.patch(
                    f"/api/v1/projects/{project_id}/facts/{fact['id']}",
                    headers={**headers, "If-Match": str(rev), "Idempotency-Key": str(uuid4())},
                    json={"status": "confirmed", "reason": "人工核对"},
                )
                assert patched.status_code == 200, patched.text

        workspace = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        preconfirm_review = api.get(f"/api/v1/projects/{project_id}/parse/review", headers=headers).json()
        assert preconfirm_review["can_confirm"] is True
        assert preconfirm_review["parse_confirmed"] is False
        confirmed = api.post(
            f"/api/v1/projects/{project_id}/parse/confirm",
            headers={**headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())}, json={},
        )
        assert confirmed.status_code == 200, confirmed.text
        workspace = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        assert workspace["parse_confirmed"] is True

        checked = api.post(
            f"/api/v1/projects/{project_id}/checks",
            headers={**headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())},
            json={"volume": "technical"},
        )
        assert checked.status_code == 200, checked.text
        assert "PARSE_NOT_CONFIRMED" not in {issue["code"] for issue in checked.json()["check"]["issues"]}

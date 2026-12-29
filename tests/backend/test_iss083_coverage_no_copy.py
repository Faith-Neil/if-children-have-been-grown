# 为什么有这个文件：锁定 ISSUE-083 PR-3 覆盖行边界。
# 它解决什么问题：任务级核验告警只能进入红线台，不得复制到每一条需求覆盖行。

from icg.domain.technical_response_plan import coverage_rows, confirm_reasons


def test_coverage_rows_never_copy_task_verify_warnings():
    workflow = {
        "requirements": {
            "r1": {"id": "r1", "text": "提供每月巡检服务。", "source": {"page": 3, "filename": "合成招标.txt"}},
        },
        "response_tasks": {
            "t1": {
                "task_id": "t1", "title": "巡检服务", "requirement_ids": ["r1"],
                "generation_status": "generated", "response_status": "needs_confirm",
                "verify_warnings": ["任务级警示：正文缺少量化指标"],
                "dismissed_warnings": [],
            },
        },
    }
    outline = {"headings": [{"number": "1", "title": "巡检服务", "task_id": "t1"}]}

    content = "1 巡检服务\n每月巡检并提交报告。"
    # Legacy unbound warnings must not be projected as current.
    stale = coverage_rows(workflow, outline, content)
    assert "后置核验待复核" not in stale[0]["confirm_reasons"]
    from icg.domain.technical_verifier import _verify_cache_hash
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    warning = workflow["response_tasks"]["t1"]["verify_warnings"][0]
    workflow["response_tasks"]["t1"]["verify_body_hash"] = _verify_cache_hash("每月巡检并提交报告。", prompt_fact_sheet_json(workflow))
    workflow["technical_verify"] = {"sections": {"t1": [warning]}}
    rows = coverage_rows(workflow, outline, content)

    assert len(rows) == 1
    assert rows[0]["verify_warnings"] == []
    # confirm_reasons 仍可说明该节存在任务级复核原因；但它不是行级 verify_warnings 的复制品。
    assert "后置核验待复核" in rows[0]["confirm_reasons"]
    assert "任务级警示" not in "".join(rows[0]["verify_warnings"])


def test_confirm_reasons_has_single_task_argument_and_no_quality_eight_reason():
    task = {
        "generation_status": "generated", "response_status": "needs_confirm",
        "rag": {"status": "empty"}, "constraint_check": {"missing": ["R-01"]},
        "verify_warnings": [], "dismissed_warnings": [],
    }
    reasons = confirm_reasons(task)
    assert "知识库无依据" in reasons
    assert "废标约束待核" in reasons
    assert "质量八条未达标" not in reasons

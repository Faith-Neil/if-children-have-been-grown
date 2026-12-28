import json
import re

from icg.domain import technical_digest_outline as planner
from icg.domain.technical_digest import digest_index


def _invoke(monkeypatch, count, respond, leaf_count=8):
    digest = {
        "tech": [{"id": f"T-{n:02d}", "requirement_id": f"r{n}", "text": "设备检查"} for n in range(1, count + 1)],
        "scoring": [],
    }
    skeleton = [{"number": str(n), "title": f"方案{n}", "leaf": True}
                for n in range(1, leaf_count + 1)]
    calls = []

    def model_call(model, system, user):
        refs = re.findall(r"(?m)^(T-\d+) ", user)
        calls.append(refs)
        return respond(calls, refs, user)

    monkeypatch.setattr(planner, "_call_json", model_call)
    result, failure = planner._stage_mount({}, digest, object(), skeleton, digest_index(digest))
    return result, failure, calls


def _balanced(refs):
    leaves = {}
    for ref in refs:
        number = str((int(ref[2:]) - 1) % 8 + 1)
        leaves.setdefault(number, []).append(ref)
    return json.dumps({"mounts": [{"node": node, "refs": bucket} for node, bucket in leaves.items()]})


def test_retry_targets_failed_batch_without_repeating_successful_batch(monkeypatch):
    def respond(calls, refs, user):
        if len(calls) == 2:
            return '{"mounts": [{"node": "99", "refs": ["T-23"]}]}'
        return _balanced(refs)

    result, failure, calls = _invoke(monkeypatch, 28, respond)
    assert failure is None
    assert [len(refs) for refs in calls] == [22, 6, 6]
    assert calls[1] == calls[2]
    assert sum(map(len, result.values())) == 28


def test_rebalances_only_overloaded_leaf_and_preserves_other_assignments(monkeypatch):
    def respond(calls, refs, user):
        if len(calls) == 1:
            return json.dumps({"mounts": [{"node": "1", "refs": refs[:-1]},
                                          {"node": "8", "refs": refs[-1:]}]})
        assert "超载叶子" in user
        return _balanced(refs)

    result, failure, calls = _invoke(monkeypatch, 8, respond)
    assert failure is None
    assert len(calls) == 2
    assert "T-08" not in calls[1]
    assert result["8"] == ["T-08"]
    assert max(map(len, result.values())) <= 2


def test_tail_request_only_contains_missing_refs(monkeypatch):
    def respond(calls, refs, user):
        return _balanced(refs[:-1] if len(calls) == 1 else refs)

    result, failure, calls = _invoke(monkeypatch, 8, respond)
    assert failure is None
    assert calls[1:] == [["T-08"]]
    assert sum(map(len, result.values())) == 8


def test_mount_failure_reports_each_batch_and_repair(monkeypatch):
    result, failure, calls = _invoke(monkeypatch, 28, lambda *_: "unusable response")
    assert result == {}
    assert failure["stage"] == "mount"
    assert len(calls) == 12
    records = failure["diagnostics"]
    assert len(records) == 15
    assert records[0]["batch_index"] == 1
    assert records[0]["missing_refs"] == calls[0]
    assert records[0]["phase"] == "batch"
    assert records[1]["phase"] == "batch_retry"
    assert records[0]["duplicate_refs"] == []
    assert records[0]["overloaded_leaves"] == {}
    assert records[0]["coverage_ratio"] == 0.0
    assert records[0]["raw_output_excerpt"] == "<token> <token>"


def test_exhausted_model_mount_keeps_previous_tree_only_as_failed_preview(monkeypatch):
    digest = {
        "tech": [{"id": "T-01", "requirement_id": "r1", "text": "设备检查"}],
        "scoring": [],
    }

    class Model:
        is_real_model = True

    monkeypatch.setattr(planner, "build_digest", lambda _workflow: digest)

    def model_call(model, system, user, profile=None):
        if system == planner.SKELETON_SYSTEM:
            return json.dumps({"nodes": [{"level": 1, "title": "设备检查"}]})
        return "{}"

    monkeypatch.setattr(planner, "_call_json", model_call)
    previous = {"headings": [{"title": "已有预览"}]}
    workflow = {"technical_outline": previous, "outline_source": "rule", "outline_mode_preference": "topic"}
    plan = planner.plan_technical_outline(workflow, Model())

    assert plan["headings"] == []
    assert plan["validation"]["passed"] is False
    assert workflow["technical_outline"] is previous
    assert workflow["tree_model_failed"] is True
    assert workflow["outline_model_error"]["stage"] == "mount"
    assert workflow["outline_model_error"]["diagnostics"][0]["missing_refs"] == ["T-01"]

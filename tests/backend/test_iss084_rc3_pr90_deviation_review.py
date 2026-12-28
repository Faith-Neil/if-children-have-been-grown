"""PR #90 review regressions: validated requirement-bound evidence and paired numeric grounding."""

from types import SimpleNamespace

import pytest

from icg.domain.commitment_ledger import freeze_commitment_ledger
from icg.domain.domain import Chapter, DemoState, Project
from icg.domain.evidence_gate import enterprise_materials_view
from icg.domain.technical_outline import confirm_directory
from icg.domain.technical_response_distill import qualification_evidence_pending
from icg.domain.technical_deviation_llm import _grounded_response


def _certificate(**changes):
    return {
        "company_id": "co1", "type": "certificate", "status": "confirmed",
        "source_tier": "own", "name": "ISO 9001 质量管理体系认证证书",
        "content": "本公司持有 ISO9001 认证证书。", "valid_until": "2028-01-01",
        **changes,
    }


def _context(certificate=None, *, linked=("ev1",), extra=None):
    project = Project("p1", "合成项目", "co1")
    project.deadline = "2027-01-01"
    chapter = Chapter("c1", "p1", "技术分册", "technical", "1 质量管理\n")
    workflow = {
        "parse_confirmed": True,
        "requirements": {"r1": {"id": "r1", "technical_clause": True, "status": "confirmed",
                                "text": "投标人须持有ISO9001认证证书", "section_kind": "spec",
                                "chapter_id": "c1", "source": {"file_id": "tender", "page": 1}, "evidence_ids": list(linked)}},
        "response_tasks": {"t1": {"task_id": "t1", "title": "质量管理", "requirement_ids": ["r1"], "response_points": []}},
        "technical_outline": {"chapter_id": "c1", "title": "技术分册", "headings": [
            {"level": 1, "number": "1", "title": "质量管理", "task_id": "t1", "requirement_ids": ["r1"]}]},
        "files": {},
    }
    state = DemoState(chapters={"c1": chapter}, projects={"p1": project},
                      workflows={"p1": workflow}, library={"ev1": certificate or _certificate(), **(extra or {})})
    principal = SimpleNamespace(user=SimpleNamespace(id="u1", name="测试"))
    return state, principal, workflow


def _status(workflow):
    return workflow["technical_facts"]["commitment_ledger"]["entries"][0]["evidence_status"]


def test_confirm_directory_populates_ledger_from_linked_valid_certificate():
    state, principal, workflow = _context()
    confirm_directory(state, principal, "p1", workflow, now=0)
    assert _status(workflow) == "company_profile"
    assert not qualification_evidence_pending(workflow, workflow["requirements"]["r1"])


@pytest.mark.parametrize("certificate,linked,extra", [
    (_certificate(name="ISO27001 信息安全证书", content="本公司持有 ISO27001 认证证书。"), ("ev1",), {"unlinked": _certificate()}),
    (_certificate(valid_until="2026-01-01"), ("ev1",), {}),
    (_certificate(status="pending"), ("ev1",), {}),
    (_certificate(company_id="foreign"), ("ev1",), {}),
    (_certificate(source_tier="reference"), ("ev1",), {}),
    (_certificate(source_tier="partner", partner_entity_id="partner"), ("ev1",), {}),
    (_certificate(type="snippet"), ("ev1",), {}),
    (_certificate(), (), {}),
])
def test_confirmed_ledger_requires_matching_eligible_link(certificate, linked, extra):
    state, principal, workflow = _context(certificate, linked=linked, extra=extra)
    confirm_directory(state, principal, "p1", workflow, now=0)
    assert _status(workflow) == "missing_evidence"
    assert qualification_evidence_pending(workflow, workflow["requirements"]["r1"])


def test_re_freeze_removes_expired_or_revoked_linked_evidence():
    state, _, workflow = _context()
    materials = enterprise_materials_view(state, "p1", workflow)
    freeze_commitment_ledger(workflow, materials=materials)
    assert _status(workflow) == "company_profile"
    state.library["ev1"]["status"] = "rejected"
    materials = enterprise_materials_view(state, "p1", workflow)
    freeze_commitment_ledger(workflow, materials=materials)
    assert _status(workflow) == "missing_evidence"


def test_grounding_rejects_swapped_action_quantities_and_accepts_normalized_units():
    source = "30分钟内响应。2小时内恢复。"
    clause = "故障响应与恢复"
    assert not _grounded_response("我司2小时内响应，30分钟内恢复。", clause, source)
    assert _grounded_response("我司0.5小时内响应，120分钟内恢复。", clause, source)
    assert _grounded_response("我司将在0.5小时内响应，并于120分钟内恢复。", clause, source)
    assert not _grounded_response("我司响应。恢复。30分钟。2小时。", clause, source)


def test_grounding_rejects_swapped_severity_and_business_scope():
    assert not _grounded_response(
        "二级故障30分钟内响应。一级故障2小时内恢复。", "故障响应恢复",
        "一级故障30分钟内响应。二级故障2小时内恢复。",
    )
    source = "核心设备30分钟内响应。备份设备2小时内响应。"
    assert _grounded_response(source, "设备响应", source)
    assert not _grounded_response(
        "备份设备30分钟内响应。核心设备2小时内响应。", "设备响应", source,
    )


def test_generation_refreeze_keeps_valid_link_and_loses_it_after_revocation():
    from icg.domain.technical_volume import write_volume

    class LocalModel:
        is_real_model = True
        is_local = True
        base_url = "http://127.0.0.1:9"

        def suggest(self, system, user, **kwargs):
            return "我公司持有ISO9001认证证书。质量管理采用持续改进流程，执行定期质量审核、问题复核、实施记录和报告归档。"

    class LocalKnowledge:
        def search(self, company_id, query, *, limit=4, kinds=None):
            return [], ""

    state, principal, workflow = _context()
    confirm_directory(state, principal, "p1", workflow, now=0)
    result = write_volume(state, "p1", workflow, "t1", LocalModel(), knowledge_base=LocalKnowledge())
    assert not result["failed"]
    assert _status(workflow) == "company_profile"
    state.library["ev1"]["status"] = "rejected"
    result = write_volume(state, "p1", workflow, "t1", LocalModel(), knowledge_base=LocalKnowledge())
    assert not result["failed"]
    assert _status(workflow) == "missing_evidence"

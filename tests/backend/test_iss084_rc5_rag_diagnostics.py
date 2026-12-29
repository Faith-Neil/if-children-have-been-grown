"""RC5 local-only, synthetic RAG diagnostics; no live RAGFlow calls."""
from types import SimpleNamespace

import pytest

from icg.domain.domain import DemoState
from icg.domain.knowledge_base import KnowledgeBaseService
from icg.domain.redline_board import build_redline_board
from icg.domain.technical_rag import dataset_presence, rag_summary, retrieve_for_section
from icg.domain.technical_rag_consume import _product_scope, select_for_prompt
from icg.infra.memory_repository import MemoryRepository
from icg.infra.ragflow_client import RagflowHttpError, RagflowTimeoutError


def _state():
    state = DemoState()
    state.service_stores["kb_index"] = {
        "synthetic": {
            "datasets": {
                kind: {"dataset_id": f"synthetic-{kind}"}
                for kind in ("history", "products", "manuals", "materials")
            },
            "files": {
                "history": {"dataset_kind": "history", "source_type": "file",
                            "source_id": "h", "key": "history", "item_type": "history",
                            "name": "合成历史稿", "document_id": "h", "revision": 1,
                            "company_id": "synthetic", "status": "synced"},
                "failed": {"dataset_kind": "manuals", "status": "failed"},
                "pending": {"dataset_kind": "manuals", "status": "parsing"},
                "disabled": {"dataset_kind": "manuals", "status": "synced",
                             "document_id": "disabled", "enabled": False},
                "wrong-tenant": {"dataset_kind": "products", "status": "synced",
                                 "document_id": "wrong", "company_id": "other"},
            },
        },
        "other": {"files": {"private": {"dataset_kind": "products", "document_id": "other-doc",
                                       "status": "synced"}}},
    }
    return state


def test_local_registry_counts_do_not_claim_remote_empty_or_healthy():
    status = dataset_presence(_state(), "synthetic")
    observations = status["dataset_observations"]
    assert status["status_source"] == "local_registry"
    assert observations["products"]["local_state"] == "local_no_records"
    assert observations["products"]["local_count"] == 0  # other tenant not counted
    assert observations["manuals"]["local_count"] == 3
    assert observations["manuals"]["local_searchable_count"] == 0
    assert observations["manuals"]["local_failed_count"] == 1
    assert observations["manuals"]["local_pending_count"] == 1
    assert observations["manuals"]["local_disabled_count"] == 1
    assert observations["manuals"]["local_state"] == "local_no_searchable_documents"
    assert observations["history"]["local_state"] == "local_searchable_records"
    assert observations["fault_cases"]["local_state"] == "mapping_missing"
    for observation in observations.values():
        assert observation["source"] == "local_registry" and observation["observed_at"]
        assert observation["remote_status"] == "unverified"
        assert observation["remote_count"] is None
        assert observation["active_chunk_count"] is None


class _NeverRemote:
    def retrieve(self, **kw):
        pytest.fail("local no synced documents must not query remote")

    def list_datasets(self, **kw):
        pytest.fail("nonempty local registry must not silently adopt unrelated documents")


def test_actual_kb_search_local_registry_empty_returns_no_remote_probe():
    # The products route is configured but has no usable locally indexed document.
    # Use the actual search service to prove no remote retrieval occurred.
    state = _state()
    files = state.service_stores["kb_index"]["synthetic"]["files"]
    files.pop("wrong-tenant")
    files["history"]["enabled"] = False
    demo = SimpleNamespace(repository=MemoryRepository(state), _now=lambda: 1_700_000_000)
    kb = KnowledgeBaseService(demo, client_factory=lambda state, company_id: _NeverRemote(), background=False)
    chunks, audit = retrieve_for_section(kb, "synthetic", "巡检", {}, section_title="巡检")
    assert not chunks
    route = next(r for r in audit["routes"] if r["route"] == "products")
    assert route["result_state"] == "local_no_synced_documents"
    assert route["local_observation"]["remote_count"] is None
    assert "local_no_synced_documents:products" in audit["degraded_datasets"]
    assert not any(x.startswith("dataset_empty:") for x in audit["degraded_datasets"])
    assert rag_summary(audit)["datasets_status"]["products"] == "local_no_synced_documents"


def _hit(product, kind, i):
    return SimpleNamespace(source_id=f"source-{i}", name=f"合成资料-{i}",
                           content=f"{product}：检查运行日志、连接状态并记录异常处置。" * 12,
                           score=0.9, dataset_kind=kind, reference_only=kind == "history",
                           document_id=f"doc-{i}", chunk_ids=[f"chunk-{i}"], cite_tag="[片]",
                           meta_fields={"product_name": product} if product else {})


class _RouteKb:
    def __init__(self):
        self.repository = SimpleNamespace(read=_state)
        self.calls = []

    def search(self, company_id, query, *, kinds, limit, **kwargs):
        assert company_id == "synthetic"
        kind = next(iter(kinds))
        self.calls.append(kind)
        if kind == "products":
            return [], "zero hits"
        if kind == "manuals":
            return [_hit("MySQL", kind, 1)], ""
        if kind == "materials":
            raise RagflowHttpError(404, "synthetic-api-secret-canary")
        if kind == "history":
            raise RagflowTimeoutError("synthetic-session-secret-canary")
        raise AssertionError(kind)


def test_mixed_route_outcomes_are_distinct_and_sanitized():
    kb = _RouteKb()
    wf = {"global_fact_sheet_snapshot": {"tech_route": "Oracle"}}
    raw, audit = retrieve_for_section(kb, "synthetic", "巡检", wf, section_title="Oracle巡检")
    assert not raw
    details = {r["route"]: r for r in audit["routes"]}
    assert details["products"]["result_state"] == "no_retrieval_hits"
    assert details["manuals"]["result_state"] == "no_eligible_hits"
    assert details["manuals"]["raw_hits"] == 1
    assert details["manuals"]["post_filter_hits"] == 0
    assert details["manuals"]["product_mismatch_hits"] == 1
    assert details["materials"]["result_state"] == "retrieval_not_found"
    assert "404" in details["materials"]["error_detail"]
    assert details["history"]["result_state"] == "retrieval_timeout"
    assert all(d["elapsed_ms"] >= 0 for d in details.values())
    assert "secret-canary" not in str(audit)
    summary = rag_summary(audit)
    assert summary["status"] == "failed"
    assert summary["datasets_status"]["products"] == "no_retrieval_hits"
    assert summary["datasets_status"]["materials"] == "retrieval_not_found"


def test_rag_gap_redline_labels_actual_cause_not_fake_empty():
    outline = {"headings": [{"number": "1", "title": "巡检", "task_id": "t1", "level": 1}]}
    summary = rag_summary({
        "routes": [
            {"route": "manuals", "status": "empty", "result_state": "local_no_synced_documents"},
            {"route": "products", "status": "filtered_empty", "result_state": "no_eligible_hits"},
            {"route": "materials", "status": "error", "result_state": "retrieval_not_found"},
        ],
        "history_searched": True, "material_searched": True,
    })
    wf = {"response_tasks": {"t1": {"task_id": "t1", "rag": summary}}}
    board = build_redline_board(wf, outline, "1 巡检\n检查设备并记录状态。")
    roots = {g["root_cause_code"]: g for g in board["categories"]["manual_completion"]["groups"]}
    assert "rag_local_registry" in roots and "rag_no_eligible" in roots and "rag_retrieval_failed" in roots
    assert "dataset_empty" not in roots
    assert "404" in roots["rag_retrieval_failed"]["quote"]
    assert "远端库状态尚未核实" in roots["rag_local_registry"]["quote"]


@pytest.mark.parametrize("title", ["日志分析", "深度健康检查", "性能调优", "维修保障"])
def test_shared_product_actions_keep_trusted_scope_and_exclude_other_product(title):
    wf = {"global_fact_sheet_snapshot": {"tech_route": "Oracle、PostgreSQL"}}
    target, _, _reason = _product_scope({"title": title}, wf)
    assert target == {"oracle", "postgresql"}
    chunks = [
        {"dataset_kind": "manuals", "document_id": "o", "chunk_id": "o",
         "content": "Oracle 日志分析和连接状态核对、记录异常处置并归档。"},
        {"dataset_kind": "manuals", "document_id": "p", "chunk_id": "p",
         "content": "PostgreSQL 日志分析和连接状态核对、记录异常处置并归档。"},
        {"dataset_kind": "manuals", "document_id": "m", "chunk_id": "m",
         "content": "MySQL 日志分析和连接状态核对、记录异常处置并归档。"},
    ]
    selected, decisions = select_for_prompt(chunks, section_key="s", entry={"title": title},
                                            usage=None, workflow=wf)
    assert {c["chunk_id"] for c in selected["materials"]} == {"o", "p"}
    by_chunk = {d["source_chunk_id"]: d for d in decisions}
    assert by_chunk["m"]["decision"] == "product_mismatch"
    assert by_chunk["o"]["content_products"] == ["oracle"]
    assert by_chunk["p"]["content_products"] == ["postgresql"]
    assert by_chunk["o"]["document_id"] == "o"


def test_diverse_product_candidates_keep_second_product_within_existing_budget():
    wf = {"global_fact_sheet_snapshot": {"tech_route": "Oracle、PostgreSQL"}}
    chunks = [
        {"dataset_kind": "manuals", "document_id": key, "chunk_id": key,
         "content": f"{product} 日志分析检查运行状态与异常信息，核对记录并归档。" * 80}
        for key, product in (("o1", "Oracle"), ("o2", "Oracle"), ("p", "PostgreSQL"))
    ]
    selected, decisions = select_for_prompt(chunks, section_key="s", entry={"title": "日志分析"},
                                            usage=None, workflow=wf)
    assert [c["chunk_id"] for c in selected["materials"]] == ["o1", "p"]
    assert sum(len(c["content"]) for c in selected["materials"]) <= 700
    assert {tuple(d["content_products"]) for d in decisions if d["decision"] == "used"} == {
        ("oracle",), ("postgresql",)
    }

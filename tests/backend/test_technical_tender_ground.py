# 为什么有这个文件：核对技术分册以本地模型抽挂载，正则只补漏。
# 它解决什么问题：短行正则读不到业主和服务期，挂载上也没有原文页。

from __future__ import annotations

from icg.domain.technical_clause_extract import apply_technical_extract, extract_technical_clauses
from icg.domain.technical_model_extract import clauses_from_model, extract_with_model, miss_patch
from icg.domain.technical_outline import apply_technical_outline

from types import SimpleNamespace

from icg.domain.technical_rag import retrieve_for_section
from icg.domain.technical_tender_index import (
    FORBIDDEN_KINDS,
    index_current_tender,
    project_dataset_suffix,
    retrieve_tender,
)
from icg.domain.writing_knowledge_prompt import TENDER_HEADING, format_retrieved_knowledge_prompt_lines



class _LocalModel:
    is_real_model = True
    is_local = True
    model = "qwen-test"
    base_url = "http://127.0.0.1:11434"

    def suggest(self, system, user):
        assert "读一份招标文件" in system or "JSON" in system
        return """{
          "who": "德阳市人民医院",
          "what": "信息系统运维服务",
          "period": "服务期36个月",
          "sla": "15分钟响应",
          "format_order": ["项目理解", "总体方案"],
          "items": [
            {"role": "response_mount", "text": "数据库巡检", "quote": "提供数据库巡检服务", "kind": "scoring"},
            {"role": "rejection_constraint", "text": "未按格式编制否决", "quote": "未按格式编制的否决其投标", "kind": "spec"}
          ]
        }"""


def _long_pages(count: int) -> list[str]:
    return ["巡检服务" + ("页" * 2400) for _ in range(count)]


class _CountingModel:
    is_real_model = True
    is_local = True
    base_url = "http://127.0.0.1:11434"

    def __init__(self, fail_after: int):
        self.fail_after = fail_after
        self.calls = 0

    def suggest(self, system, user):
        self.calls += 1
        if self.calls > self.fail_after:
            from icg.infra.openai_model import RetryableModelError
            raise RetryableModelError("timeout")
        return """{"items":[{"role":"response_mount","text":"巡检服务","quote":"巡检","kind":"scoring"}]}"""


def test_extract_mass_timeout_is_degraded_and_keeps_read_pages():
    payload = extract_with_model(_long_pages(4), _CountingModel(fail_after=1))
    assert payload["chunks_attempted"] == 4
    assert payload["pages_read"] == 1
    assert payload["timeout_count"] == 3
    assert payload["extract_degraded"] is True
    assert payload["items"]


def test_extract_minority_timeout_is_not_degraded():
    payload = extract_with_model(_long_pages(4), _CountingModel(fail_after=3))
    assert payload["timeout_count"] == 1
    assert payload["pages_read"] == 3
    assert payload["extract_degraded"] is False


def test_apply_extract_records_mass_timeout_on_workflow():
    workflow = {"requirements": {}, "technical_sidecars": {"format_lines": [], "rejection_lines": []}}
    apply_technical_extract(workflow, "f1", _long_pages(4), set(), model=_CountingModel(fail_after=1))
    assert workflow["extract_degraded"] is True
    assert workflow["extract_timeout_count"] == 3
    assert workflow["technical_extract_model"]["pages_read"] == 1
    assert workflow["technical_extract_model"]["timeout_count"] == 3


def test_model_extract_reads_who_and_period_not_only_short_lines():
    pages = [
        "招标人：德阳市人民医院\n采购信息系统运维服务。合同履行期限三十六个日历月。\n"
        "提供数据库巡检服务。\n未按格式编制的否决其投标。"
    ]
    payload = extract_with_model(pages, _LocalModel())
    assert payload["who"] == "德阳市人民医院"
    assert payload["period"] == "服务期36个月"
    texts = [item["text"] for item in payload["items"]]
    assert "数据库巡检" in texts
    roles = {item["text"]: item["role"] for item in payload["items"]}
    assert roles.get("未按格式编制否决") == "rejection_constraint"


def test_regex_only_patches_model_misses():
    model_clauses = clauses_from_model({
        "items": [{"text": "数据库巡检", "quote": "提供数据库巡检服务", "page": 1, "kind": "scoring", "role": "response_mount"}],
    })
    regex = extract_technical_clauses(["提供数据库巡检服务\n故障处理服务\n"])
    patched = miss_patch(regex, model_clauses)
    assert any(item.text == "故障处理" or "故障" in item.text for item in patched)
    assert all(item.extract_source == "regex_patch" for item in patched)
    assert not any("巡检" in item.text for item in patched)


def test_apply_extract_records_model_facts():
    workflow = {"requirements": {}, "technical_sidecars": {"format_lines": [], "rejection_lines": []}}
    apply_technical_extract(workflow, "f1", ["提供数据库巡检服务"], set(), model=_LocalModel())
    assert workflow["technical_facts"]["客户名"] == "德阳市人民医院"
    mounts = [row for row in workflow["requirements"].values() if row.get("extract_source") == "model"]
    assert mounts
    assert mounts[0]["page"] == 1
    assert mounts[0]["source"]["page"] == 1
    assert "未按格式编制" not in {row["text"] for row in workflow["requirements"].values()}
    assert any("否决" in line for line in workflow["technical_sidecars"]["rejection_lines"])
    assert "项目理解" in workflow["technical_sidecars"]["format_lines"]


def test_apply_extract_without_model_stays_on_regex():
    workflow = {"requirements": {}}
    apply_technical_extract(workflow, "f1", ["提供数据库巡检服务\n故障处理服务"], set())
    texts = {row["text"] for row in workflow["requirements"].values()}
    assert any("巡检" in text for text in texts)
    assert any("故障" in text for text in texts)
    assert all(not row.get("extract_source") for row in workflow["requirements"].values())


def test_public_model_does_not_lead_extract():
    class Public:
        is_real_model = True
        is_local = True
        base_url = "https://api.highwayapi.ai/openai"

        def suggest(self, *_args):
            raise AssertionError("公网模型不应读标")

    workflow = {"requirements": {}}
    apply_technical_extract(workflow, "f1", ["提供数据库巡检服务"], set(), model=Public())
    assert "technical_facts" not in workflow
    assert any("巡检" in row["text"] for row in workflow["requirements"].values())


def test_outline_accepts_model_and_drops_it_before_return():
    workflow = {"requirements": {}}
    apply_technical_outline(None, "p", workflow, model=_LocalModel())
    assert "tree_model" not in workflow


def test_apply_extract_accepts_precomputed_payload_without_model_io():
    class Boom(_LocalModel):
        def suggest(self, *_args):
            raise AssertionError("事务内不得再调模型")

    payload = {
        "who": "昆明航空",
        "what": "运维",
        "period": "",
        "sla": "15分钟响应",
        "format_order": [],
        "items": [
            {"role": "response_mount", "text": "须承诺提供7*24小时在线及15分钟响应服务",
             "quote": "须承诺提供7*24小时在线及15分钟响应服务", "page": 5, "kind": "scoring"},
        ],
        "pages_read": 1,
        "skip_reason": "",
    }
    workflow = {"requirements": {}, "technical_sidecars": {"format_lines": [], "rejection_lines": []}}
    apply_technical_extract(
        workflow, "f1", ["须承诺提供7*24小时在线及15分钟响应服务"], set(),
        model=Boom(), model_payload=payload,
    )
    texts = {row["text"] for row in workflow["requirements"].values()}
    assert "须承诺提供7*24小时在线及15分钟响应服务" in texts
    assert workflow["technical_facts"]["客户名"] == "昆明航空"

# --- TR-G2 tender retrieve audits ---
def test_retrieve_for_section_audits_tender_and_company():
    class Hit:
        def __init__(self, kind):
            self.source_id = kind
            self.name = kind
            self.content = "公司库切片"
            self.score = 0.4
            self.dataset_kind = kind
            self.reference_only = kind == "history"
            self.document_id = "d"
            self.chunk_ids = [f"c-{kind}"]
            self.cite_tag = f"[片:{kind}]"

    class Kb:
        def search(self, company_id, query, *, limit=4, kinds=None):
            kind = next(iter(kinds or {"history"}))
            return [Hit(kind)], ""

    workflow = {"files": {"f1": {"pages": ["本标要求数据库巡检每月一次"]}}}
    chunks, audit = retrieve_for_section(Kb(), "alpha", "数据库巡检", workflow)
    assert audit["tender_searched"] is True
    assert audit["tender_hits"] >= 1
    assert audit["tender_dataset"] == "workflow.pages"
    assert audit["history_searched"] is True
    assert audit["material_searched"] is True
    assert audit["history_hits"] == 1
    assert audit["material_hits"] == 1
    kinds = [item.get("dataset_kind") for item in chunks]
    assert kinds[0] == "tender"
    assert "history" in kinds and "materials" in kinds
    prompt = "\n".join(format_retrieved_knowledge_prompt_lines(chunks))
    assert prompt.index(TENDER_HEADING) < prompt.index("公司库切片")


def test_project_dataset_name_stays_off_company_libraries():
    suffix = project_dataset_suffix("proj/1")
    assert suffix == "project-tender-proj-1"
    for kind in ("history", "materials", "library", "snippet"):
        assert kind in FORBIDDEN_KINDS
        assert kind not in suffix


def test_index_uploads_only_project_tender_dataset():
    created: list[tuple[str, str]] = []
    uploaded: list[str] = []

    class Doc:
        id = "doc1"

    class Dataset:
        def __init__(self, dataset_id, name):
            self.id = dataset_id
            self.name = name

    class Client:
        def list_datasets(self, company_id=None, page_size=100):
            return []

        def create_dataset(self, suffix, company_id=None):
            created.append((suffix, company_id))
            return Dataset("ds-tender", f"{company_id}::{suffix}")

        def upload_file(self, dataset_id, filename, blob, mime):
            uploaded.append(dataset_id)
            assert "数据库巡检".encode() in blob
            return Doc()

        def trigger_parse(self, dataset_id, document_ids):
            return None

    class Kb:
        repository = None

        def client_for(self, company_id, state):
            return Client()

    workflow = {"files": {"f1": {"pages": ["数据库巡检每月一次"]}}}
    index = index_current_tender(workflow, kb=Kb(), company_id="alpha", project_id="proj/1")
    assert created == [("project-tender-proj-1", "alpha")]
    assert uploaded == ["ds-tender"]
    assert index["dataset_name"] == "alpha::project-tender-proj-1"
    assert index["backend"] == "ragflow"
    assert "icg-history" not in index["dataset_name"]
    assert "icg-material" not in index["dataset_name"]


def test_empty_pages_skip_upload_and_record_reason():
    class Kb:
        def client_for(self, company_id, state):
            raise AssertionError("empty tender pages must not open a dataset client")

    workflow = {"files": {"f1": {"pages": ["  "]}}}
    index = index_current_tender(workflow, kb=Kb(), company_id="alpha", project_id="p1")
    assert index["chunk_count"] == 0
    assert index["skip_reason"] == "no tender pages"
    hits, audit = retrieve_tender(workflow, "数据库巡检")
    assert hits == []
    assert audit["tender_searched"] is True
    assert audit["skip_reason"] == "no tender pages"


def test_retrieve_refuses_company_dataset_backend():
    workflow = {
        "tender_index": {
            "backend": "history",
            "dataset_name": "alpha::icg-history",
            "chunks": [{"id": "a", "page": 1, "text": "数据库巡检每月一次"}],
        },
    }
    hits, audit = retrieve_tender(workflow, "数据库巡检")
    assert hits == []
    assert audit["tender_searched"] is False
    assert audit["skip_reason"] == "refused company dataset"


def test_rewrite_prompt_includes_tender_slice():
    from icg.domain.selection_rewrite import SelectionRewriteService
    from icg.domain.technical_tender_index import index_current_tender

    class Demo:
        knowledge_base = None

    service = SelectionRewriteService(Demo())
    workflow = {"files": {"f1": {"pages": ["本标要求数据库巡检每月一次并出具报告"]}}}
    index_current_tender(workflow)
    principal = SimpleNamespace(user=SimpleNamespace(id="u1"))
    hits, retrieval = service._retrieve(
        principal, "alpha", "运维保障与巡检", "每月巡检", "", workflow, company_kb=False,
    )
    assert hits and hits[0]["source_type"] == "tender"
    assert hits[0]["cite_tag"].startswith("[标:")
    assert retrieval["tender_hits"] >= 1
    user = SelectionRewriteService._user_content(
        "运维保障与巡检", ["每月巡检"], [], "", "每月巡检", "", "", hits=hits,
    )
    assert "本标优先" in user
    assert hits[0]["cite_tag"] in user
    assert "数据库巡检" in user


def test_editor_context_cites_tender_slices():
    from icg.domain.editor_ai_context import collect_chapter_citations
    from icg.domain.technical_tender_index import index_current_tender

    workflow = {"files": {"f1": {"pages": ["本标要求数据库巡检每月一次"]}}, "requirements": {}}
    index_current_tender(workflow)
    state = SimpleNamespace(workflows={"p1": workflow}, library={})
    project = SimpleNamespace(id="p1", company_id="alpha", name="合成项目")
    citations = collect_chapter_citations(state, project, "c1", query="巡检", knowledge_base_enabled=False)
    assert any(item.get("source_type") == "tender" for item in citations)
    assert any(str(item.get("tag") or "").startswith("[标") for item in citations)


def test_workspace_fields_expose_audit(monkeypatch):
    from icg.domain.technical_outline import workspace_fields
    from icg.domain.workflow_schemas import (
        TechnicalKbStatus,
        TechnicalRagAuditRow,
        TenderIndexStatus,
        WriterModelStatus,
    )

    class Provider:
        display_name = "mock-writer"
        is_real_model = False
        is_local = False

    state = SimpleNamespace(
        projects={"p1": SimpleNamespace(company_id="alpha")},
        chapters={},
        service_stores={"kb_index": {}},
    )
    provider = Provider()
    workflow = {
        "technical_outline": {"chapter_id": "c1", "title": "服务方案", "headings": []},
        "plan_confirmed": True,
        "parse_confirmed": True,
        "technical_rag_audit": [{
            "query": "巡检",
            "section": "技术服务方案",
            "tender_searched": True,
            "tender_hits": 2,
            "history_searched": True,
            "material_searched": True,
            "history_hits": 1,
            "material_hits": 0,
            "tender_dataset": "workflow.pages",
            "skip_reason": "",
            "top": [{"name": "本标第1页", "dataset_kind": "tender", "score": 2}],
        }],
        "tender_index": {
            "backend": "local",
            "dataset_name": "workflow.pages",
            "chunk_count": 3,
            "skip_reason": "",
            "chunks": [{"id": "p1", "text": "招标页正文不应出现在工作区"}],
        },
        "writer_model": {"name": "qwen", "is_real": True, "is_local": True},
    }
    monkeypatch.setattr("icg.domain.technical_sources.technical_only", lambda *args, **kwargs: True)
    state.workflows = {"p1": workflow}
    fields = workspace_fields(state, "p1", workflow)
    assert fields["technical_rag_audit"][0]["tender_hits"] == 2
    assert fields["technical_rag_audit"][0]["query"] == "巡检"
    assert fields["tender_index"]["backend"] == "local"
    assert fields["tender_index"]["chunk_count"] == 3
    assert "chunks" not in fields["tender_index"]
    assert "招标页正文" not in str(fields["tender_index"])
    assert fields["writer_model"]["name"] == "qwen"
    assert fields["technical_kb"]["tender"]["configured"] is True
    assert fields["technical_kb"]["tender"]["name"] == "workflow.pages"
    TechnicalRagAuditRow.model_validate(fields["technical_rag_audit"][0])
    TenderIndexStatus.model_validate(fields["tender_index"])
    WriterModelStatus.model_validate(fields["writer_model"])
    TechnicalKbStatus.model_validate(fields["technical_kb"])

    workflow["writer_model"] = provider
    labeled = workspace_fields(state, "p1", workflow)
    assert labeled["writer_model"] == {"name": "mock-writer", "is_real": False, "is_local": False}
    assert workflow["writer_model"] is provider



def test_retrieve_tender_forces_current_document_ids():
    """同公司 A/B 两标即使共用项目 dataset，检索也必须只带本标 document_id。"""
    from types import SimpleNamespace

    calls = []

    class Client:
        def retrieve(self, **kwargs):
            calls.append(kwargs)
            rows = [
                SimpleNamespace(id="chunk-a", content="A 标数据库巡检条款", similarity=0.9, document_id="doc-a"),
                SimpleNamespace(id="chunk-b", content="B 标数据库巡检条款", similarity=0.95, document_id="doc-b"),
            ]
            allowed = set(kwargs.get("document_ids") or [])
            return SimpleNamespace(chunks=[row for row in rows if row.document_id in allowed])

    class KB:
        repository = None

        @staticmethod
        def client_for(company_id, state=None):
            return Client()

    workflow = {"tender_index": {"backend": "ragflow", "dataset_id": "ds-project", "document_id": "doc-a", "chunks": []}}
    hits, audit = retrieve_tender(workflow, "数据库巡检", kb=KB(), company_id="alpha")
    assert calls and calls[0]["document_ids"] == ["doc-a"]
    assert [hit["document_id"] for hit in hits] == ["doc-a"]
    assert all("B 标" not in hit["content"] for hit in hits)
    assert audit["tender_searched"] is True


def test_retrieve_tender_without_document_id_never_queries_remote():
    """缺 document_id 时不许扫整个 dataset；降级本地索引，从根上避免串标。"""
    class Client:
        def retrieve(self, **kwargs):
            raise AssertionError("remote retrieval must not run")

    class KB:
        repository = None

        @staticmethod
        def client_for(company_id, state=None):
            return Client()

    workflow = {"tender_index": {
        "backend": "ragflow", "dataset_id": "ds-project", "document_id": "",
        "chunks": [{"text": "本标本地索引：数据库巡检每月一次", "page": 3}],
    }}
    hits, audit = retrieve_tender(workflow, "数据库巡检", kb=KB(), company_id="alpha")
    assert hits and "本标本地索引" in hits[0]["content"]
    assert audit["skip_reason"] in ("DomainErrorFreeIsolation", "") or audit["tender_hits"] == len(hits)


def test_regex_patches_only_missing_point_in_shared_source():
    quote = "服务方案应包括巡检计划、应急预案。"
    model = clauses_from_model({
        "items": [{"text": "巡检计划", "quote": quote, "page": 1,
                   "kind": "scoring", "role": "response_mount"}],
    })
    patched = miss_patch(extract_technical_clauses([quote]), model)
    assert [item.text for item in patched] == ["应急预案"]
    assert patched[0].quote == quote

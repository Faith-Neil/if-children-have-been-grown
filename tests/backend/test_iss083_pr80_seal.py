# 为什么有这个文件：锁定 ISSUE-083 PR-3 / PR #80 最终封板的 8 项 Review 修复。
# 它解决什么问题：证书持有人边界、红线台证据/警示/放行口径、整卷循环事实、
# 放行键兼容、评分行分流与分部元数据透传都必须有跨行业合成回归，防止收官后回退。

from types import SimpleNamespace
from uuid import uuid4

import hashlib

from icg.domain.check_orchestrator import release_key, release_key_candidates, release_record_for
from icg.domain.evidence_gate import EvidenceMaterials, GATE_ISSUE_CODE, certification_hits, hit_key_for, run_heal, scan_body, t2_pending_hits
from icg.domain.outline_auto_mount import auto_mount_remaining
from icg.domain.paragraph_keys import assign as assign_paragraph_keys
from icg.domain.redline_board import build_redline_board
from icg.domain.scoring_table import parse_scoring_tables
from icg.domain.technical_clause_extract import apply_technical_extract, extract_scoring_rows
from icg.domain.technical_scope import is_mount_candidate
from icg.domain.technical_volume import _record_volume_loop
from test_reference_flow import client, login  # noqa: F401
from test_technical_sources import _confirm_plan, _parse_clause


def _chapter(content="1 方案\n本项目提供运维服务。\n", *, revision=3):
    return SimpleNamespace(
        id="chapter-tech", project_id="project-seal", volume="technical",
        content=content, revision=revision, versions=[],
    )


def _state_for(chapter):
    return SimpleNamespace(chapters={chapter.id: chapter})


def test_certification_holder_is_clause_bound_and_partner_entity_specific():
    items = [
        {"id": "own-cert", "source_tier": "own", "holder": "我公司", "text": "本公司持有ISO27001信息安全管理体系认证证书"},
        {"id": "partner-a", "source_tier": "partner", "partner_entity_id": "甲科技", "holder": "甲科技", "text": "甲科技持有ISO14001证书"},
        {"id": "partner-b", "source_tier": "partner", "partner_entity_id": "乙集成", "holder": "乙集成", "text": "乙集成持有ISO27001证书"},
    ]
    materials = EvidenceMaterials("\n".join(item["text"] for item in items), items)

    own_claim = "合作方负责部署。我公司持有ISO27001认证。"
    assert certification_hits(own_claim, materials=materials) == []
    own_only = EvidenceMaterials(items[0]["text"], [items[0]])
    assert certification_hits(own_claim, materials=own_only) == []
    healed, _report = run_heal(own_claim, materials=own_only)
    assert healed == own_claim
    assert certification_hits("合作方负责部署。我公司持有ISO14001认证。", materials=materials)
    assert certification_hits("由甲科技负责实施，甲科技持有ISO27001认证。", materials=materials)
    assert certification_hits("由乙集成负责实施，乙集成持有ISO27001认证。", materials=materials) == []
    # 多合作方场景下，泛指「合作方」不能借用全量合作方证书集合。
    assert certification_hits("合作方持有ISO27001认证。", materials=materials)

    # 单合作方场景只允许泛指回退；句内指名但未登记的第三方不得借用唯一合作方证书。
    own_14001 = {"id": "own-14001", "source_tier": "own", "holder": "我公司", "text": "本公司持有ISO14001证书"}
    single_partner = EvidenceMaterials(chr(10).join([own_14001["text"], items[2]["text"]]), [own_14001, items[2]])
    assert certification_hits("合作方持有ISO27001认证。", materials=single_partner) == []
    assert certification_hits("丙公司持有ISO27001认证。", materials=single_partner)

    # 本公司使用完整工商名称时仍按本公司证据侧核验，不被误判成外部合作方。
    own_named = {"id": "own-named", "source_tier": "own", "holder": "甲辰科技有限公司", "text": "甲辰科技有限公司持有ISO27001信息安全管理体系认证证书"}
    named_materials = EvidenceMaterials(own_named["text"], [own_named])
    assert certification_hits("甲辰科技有限公司持有ISO27001认证。", materials=named_materials) == []

    # 本公司材料正文偶然提到第三方，不等于该第三方就是持证主体；无持有人元数据时不得借用本公司证书。
    contaminated_own = {"id": "own-contaminated", "source_tier": "own", "holder": "", "text": "本公司ISO27001认证证书，丙公司为实施协作单位。"}
    contaminated = EvidenceMaterials(contaminated_own["text"], [contaminated_own])
    assert certification_hits("丙公司持有ISO27001认证。", materials=contaminated)


def _warning_conflict_fixture():
    outline = {"chapter_id": "chapter-tech", "headings": [
        {"number": "1", "title": "服务保障", "task_id": "task-a", "requirement_ids": ["req-a"]},
        {"number": "2", "title": "应急响应", "task_id": "task-b", "requirement_ids": ["req-b"]},
    ]}
    content = """1 服务保障
本项目服务期限12个月，覆盖系统运维。

2 应急响应
本项目服务期限24个月，覆盖应急保障。
"""
    workflow = {
        "files": {},
        "requirements": {
            "req-a": {"id": "req-a", "text": "提供系统运维服务", "technical_clause": True, "status": "confirmed"},
            "req-b": {"id": "req-b", "text": "提供应急保障服务", "technical_clause": True, "status": "confirmed"},
        },
        "response_tasks": {
            "task-a": {"task_id": "task-a", "generation_status": "generated", "response_status": "generated", "requirement_ids": ["req-a"]},
            "task-b": {"task_id": "task-b", "generation_status": "generated", "response_status": "generated", "requirement_ids": ["req-b"]},
        },
    }
    return workflow, outline, content


def test_redline_board_aggregates_effective_warnings_with_task_identity_and_dismissal():
    workflow, outline, content = _warning_conflict_fixture()
    board = build_redline_board(workflow, outline, content)
    numeric = board["categories"]["numeric_conflict"]
    assert numeric["group_count"] == 1
    group = numeric["groups"][0]
    assert group["root_cause_code"] == "cross_section_numeric_conflict"
    assert group["count"] == 2
    assert {item["task_id"] for item in group["items"]} == {"task-a", "task-b"}
    assert all(item["warning"] for item in group["items"])

    first = next(item for item in group["items"] if item["task_id"] == "task-a")
    workflow["response_tasks"]["task-a"]["dismissed_warnings"] = [first["warning"]]
    refreshed = build_redline_board(workflow, outline, content)
    remaining = refreshed["categories"]["numeric_conflict"]["groups"][0]["items"]
    assert first["warning"] not in [item["warning"] for item in remaining]
    assert {item["task_id"] for item in remaining} == {"task-b"}


def test_redline_board_dismiss_warning_endpoint_and_coverage_rows_stay_clean(client):  # noqa: F811
    headers, project_id, workspace = None, None, None
    headers = login(client)
    project_id, _workspace = _parse_clause(client, headers, "服务方案中应包含系统运维、应急保障等。")
    workspace = _confirm_plan(client, headers, project_id)

    def inject(state):
        import copy

        workflow = state.workflows[project_id]
        chapter = next(item for item in state.chapters.values() if item.project_id == project_id and item.volume == "technical")
        workflow_in, outline, content = _warning_conflict_fixture()
        outline["chapter_id"] = chapter.id
        req_template = copy.deepcopy(next(iter((workflow.get("requirements") or {}).values()), {
            "category": "technical", "volume": "technical", "chapter_id": chapter.id, "status": "confirmed",
            "response": "", "reason": "", "evidence_ids": [], "source": {"file_id": "", "page": 1, "quote": ""},
            "references": [], "reference_status": "none",
        }))
        requirements = {}
        for rid, req in workflow_in["requirements"].items():
            row = copy.deepcopy(req_template)
            row.update(req)
            row["category"] = row.get("category") or "technical"
            row["volume"] = "technical"
            row["chapter_id"] = chapter.id
            row["response"] = row.get("response") or ""
            row["reason"] = row.get("reason") or ""
            row["evidence_ids"] = list(row.get("evidence_ids") or [])
            row["source"] = row.get("source") or {"file_id": "", "page": 1, "quote": row["text"]}
            row["references"] = list(row.get("references") or [])
            row["reference_status"] = row.get("reference_status") or "none"
            requirements[rid] = row
        for heading in outline["headings"]:
            heading.setdefault("level", 1)
        tasks = {}
        for task_id, task in workflow_in["response_tasks"].items():
            tasks[task_id] = {
                "title": "服务保障" if task_id == "task-a" else "应急响应",
                **task,
            }
        workflow["technical_outline"] = outline
        workflow["requirements"] = requirements
        workflow["response_tasks"] = tasks
        chapter.content = content
        chapter.revision = int(getattr(chapter, "revision", 0) or 0) + 1
        state.projects[project_id].revision += 1

    client.app.state.service.repository.transaction(inject)
    workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    groups = workspace["redline_board"]["categories"]["numeric_conflict"]["groups"]
    assert groups
    item = next(entry for entry in groups[0]["items"] if entry.get("task_id") == "task-a")
    result = client.post(
        f"/api/v1/projects/{project_id}/technical-tasks/task-a/verify-warnings/dismiss",
        headers={**headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())},
        json={"warnings": [item["warning"]]},
    )
    assert result.status_code == 200, result.text

    refreshed = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    warnings = [
        entry.get("warning")
        for group in refreshed["redline_board"]["categories"]["numeric_conflict"]["groups"]
        for entry in group.get("items", [])
    ]
    assert item["warning"] not in warnings
    assert refreshed["coverage_rows"]
    assert all(row.get("verify_warnings") == [] for row in refreshed["coverage_rows"])
    stored = client.app.state.service.repository.read()
    stored_task = stored.workflows[project_id]["response_tasks"]["task-a"]
    assert stored_task["dismissed_warnings"] == [item["warning"]]
    assert stored_task["dismissed_warnings_by"] and stored_task["dismissed_warnings_at"]


def test_workspace_redline_board_uses_same_enterprise_materials_view(client):  # noqa: F811
    headers = login(client)
    project_id, _workspace = _parse_clause(client, headers, "服务方案中应包含系统运维服务。")
    _confirm_plan(client, headers, project_id)
    library = client.get("/api/v1/library", headers=headers).json()
    created = client.post(
        "/api/v1/library",
        headers={**headers, "If-Match": str(library["revision"]), "Idempotency-Key": str(uuid4())},
        json={
            "name": "ISO27001信息安全管理体系认证证书", "type": "qualification",
            "content": "本公司持有ISO27001信息安全管理体系认证证书。",
            "valid_until": "2027-12-31", "status": "confirmed",
        },
    )
    assert created.status_code == 200, created.text

    def inject(state):
        workflow = state.workflows[project_id]
        chapter = next(item for item in state.chapters.values() if item.project_id == project_id and item.volume == "technical")
        workflow["technical_outline"] = {"chapter_id": chapter.id, "headings": [
            {"number": "1", "title": "服务保障", "task_id": "task-cert", "requirement_ids": [], "level": 1},
        ]}
        workflow["response_tasks"] = {"task-cert": {
            "task_id": "task-cert", "title": "服务保障", "generation_status": "generated",
            "response_status": "generated", "requirement_ids": [],
        }}
        chapter.content = "1 服务保障" + chr(10) + "我公司持有ISO27001认证，建立信息安全管理体系。" + chr(10)
        chapter.revision = int(getattr(chapter, "revision", 0) or 0) + 1
        state.projects[project_id].revision += 1

    client.app.state.service.repository.transaction(inject)
    workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    technical_groups = workspace["redline_board"]["categories"]["technical_redline"]["groups"]
    assert not any(group["root_cause_code"] == "evidence_gate.certification" for group in technical_groups)


def test_redline_board_uses_enterprise_materials_and_release_identity():
    outline = {"chapter_id": "chapter-tech", "headings": [
        {"number": "1", "title": "服务保障", "task_id": "task-a", "requirement_ids": []},
    ]}
    content = "1 服务保障" + chr(10) + "我公司持有ISO27001认证，建立信息安全管理体系。" + chr(10)
    workflow = {"files": {}, "requirements": {}, "response_tasks": {"task-a": {"task_id": "task-a"}}}

    unregistered = build_redline_board(workflow, outline, content)
    assert any(group["root_cause_code"] == "evidence_gate.certification" for group in unregistered["categories"]["technical_redline"]["groups"])
    registered = build_redline_board(workflow, outline, content, materials="本公司持有ISO27001信息安全管理体系认证证书。")
    assert not any(group["root_cause_code"] == "evidence_gate.certification" for group in registered["categories"]["technical_redline"]["groups"])

    hit = next(hit for hit in scan_body(content, workflow=workflow) if hit.get("category") == "certification")
    issue = {
        "code": GATE_ISSUE_CODE,
        "chapter_id": "chapter-tech",
        "message": hit.get("message") or "",
        "details": {"quote": str(hit.get("excerpt") or "")[:200], "hit_key": hit_key_for(hit, "certification")},
    }
    record = {release_key(issue): {"reason": "人工已核", "fingerprint": "verified-current"}}
    stale = build_redline_board(workflow, outline, content, releases=record, release_fingerprint="now-different")
    assert any(group["root_cause_code"] == "evidence_gate.certification" for group in stale["categories"]["technical_redline"]["groups"])
    released = build_redline_board(workflow, outline, content, releases=record, release_fingerprint="verified-current")
    assert not any(group["root_cause_code"] == "evidence_gate.certification" for group in released["categories"]["technical_redline"]["groups"])

def test_redline_board_honors_formal_release_for_placeholder_and_t2_commitment():
    outline = {"chapter_id": "chapter-tech", "headings": [
        {"number": "1", "title": "服务保障", "task_id": "task-a", "requirement_ids": []},
    ]}
    content = "1 服务保障" + chr(10) + "我公司提供运维服务。[待人工补充：项目负责人姓名]" + chr(10)
    workflow = {
        "files": {}, "requirements": {}, "response_tasks": {"task-a": {"task_id": "task-a"}},
        "commitment_ledger": {"entries": [{
            "entry_id": "commit-t2", "tier": "T2", "frozen_value": "额外提供一年质保",
            "owner_chapter_id": "task-a",
        }]},
    }

    def released_keys(category):
        hits = scan_body(content, workflow=workflow) if category == "placeholder_gap" else t2_pending_hits(workflow)
        hit = next(item for item in hits if item.get("category") == category)
        issue = {
            "code": GATE_ISSUE_CODE,
            "chapter_id": "chapter-tech" if category == "placeholder_gap" else "",
            "message": hit.get("message") or "",
            "details": {"quote": str(hit.get("excerpt") or "")[:200], "hit_key": hit_key_for(hit, category)},
        }
        return release_key(issue)

    unreleased = build_redline_board(workflow, outline, content)
    manual_roots = {group["root_cause_code"] for group in unreleased["categories"]["manual_completion"]["groups"]}
    assert {"placeholder_gap", "commitment_t2_pending"} <= manual_roots

    releases = {key: {"reason": "人工已核", "fingerprint": "verified-current"} for key in {
        released_keys("placeholder_gap"), released_keys("commitment_t2_pending"),
    }}
    released = build_redline_board(workflow, outline, content, releases=releases, release_fingerprint="verified-current")
    released_roots = {group["root_cause_code"] for group in released["categories"]["manual_completion"]["groups"]}
    assert "placeholder_gap" not in released_roots
    assert "commitment_t2_pending" not in released_roots


def test_volume_loop_records_constraint_gap_as_pending_not_all_resolved():
    chapter = _chapter()
    workflow = {
        "constraint_check": {
            "status": "failed",
            "missing": [{"level": "L0", "text": "故障响应时间不超过30分钟，否则废标", "section": "全卷", "reason": "unaddressed"}],
            "conflicts": [],
        },
        "technical_outline": {},
        "response_tasks": {},
    }
    loop = _record_volume_loop(_state_for(chapter), chapter.project_id, workflow, chapter, "user-seal")
    assert loop["stop_reason"] == "NEED_HUMAN"
    assert loop["status"] == "pending_human"
    issues = list(workflow["human_queue"]["issues"].values())
    assert len(issues) == 1
    assert issues[0]["code"] == "TECH_CONSTRAINT_UNADDRESSED"
    assert issues[0]["level"] == "blocker"
    assert issues[0]["paragraph_index"] is None


def test_volume_loop_constraint_gap_resolves_when_current_check_passes():
    chapter = _chapter()
    workflow = {
        "constraint_check": {
            "status": "failed",
            "missing": [{"level": "L0", "text": "故障响应时间不超过30分钟，否则废标", "section": "全卷", "reason": "unaddressed"}],
            "conflicts": [],
        },
        "technical_outline": {},
        "response_tasks": {},
    }
    first = _record_volume_loop(_state_for(chapter), chapter.project_id, workflow, chapter, "user-seal")
    assert first["status"] == "pending_human"
    issue = next(iter(workflow["human_queue"]["issues"].values()))
    assert issue["code"] == "TECH_CONSTRAINT_UNADDRESSED"

    workflow["constraint_check"] = {"status": "passed", "missing": [], "conflicts": []}
    chapter.revision += 1
    second = _record_volume_loop(_state_for(chapter), chapter.project_id, workflow, chapter, "user-seal")
    assert second["stop_reason"] == "ALL_RESOLVED"
    assert second["status"] == "completed"
    assert workflow["human_queue"]["issues"][issue["id"]]["status"] == "resolved"


def test_volume_regeneration_relocates_inherited_issue_by_quote_never_old_line():
    quote = "旧有问题句需要人工处理。"
    moved = "1 方案\n" + "\n".join(f"新填充{index}" for index in range(11)) + f"\n{quote}\n尾\n"
    chapter = _chapter(moved)
    issue = {
        "chapter_id": chapter.id, "status": "pending_human", "fingerprint": "R15|EXISTING|P8",
        "paragraph_index": 8, "quote": quote, "message": "原问题", "level": "warning", "severity": "medium", "history": [],
    }
    workflow = {
        "constraint_check": {"status": "passed", "missing": [], "conflicts": []},
        "human_queue": {
            "loops": {chapter.id: {"loop_no": 1, "checked_revision": 2, "result_revision": 2}},
            "issues": {"hq-old": issue}, "sequence": {},
        },
        "technical_outline": {}, "response_tasks": {},
    }
    _record_volume_loop(_state_for(chapter), chapter.project_id, workflow, chapter, "user-seal")
    relocated = workflow["human_queue"]["issues"]["hq-old"]
    assert relocated["paragraph_index"] == 12
    assert relocated["location_status"] == "relocated"
    assert relocated["location_basis"]["original_paragraph_index"] == 8
    assert relocated["location_basis"]["method"] == "quote"

    first_basis = dict(relocated["location_basis"])
    issue.update({"paragraph_index": 8, "quote": "已经从新正文消失的原句。", "location_status": "", "location_basis": first_basis})
    chapter.content = "1 方案\n完全不同的新正文第一段。\n另一段。\n"
    chapter.revision += 1
    _record_volume_loop(_state_for(chapter), chapter.project_id, workflow, chapter, "user-seal")
    unlocated = workflow["human_queue"]["issues"]["hq-old"]
    assert unlocated["paragraph_index"] is None
    assert unlocated["location_status"] == "needs_review"
    assert unlocated["paragraph_index"] != 8
    assert unlocated["location_basis"]["original_paragraph_index"] == 8
    assert unlocated["location_basis"]["original_quote"] == quote
    assert unlocated["location_basis"]["original_checked_revision"] == 2


def test_volume_regeneration_uses_preserved_original_key_when_quote_is_ambiguous():
    quote = "重复风险句。"
    initial = chr(10).join(["1 方案", "填充一", quote, "填充二", quote, "尾"]) + chr(10)
    moved = chr(10).join(["1 方案", "新增一", "新增二", "填充一", quote, "填充二", quote, "尾"]) + chr(10)
    old_paragraphs = assign_paragraph_keys("chapter-tech", None, "", initial, {"revision": 3})
    original_key = next(item["key"] for item in old_paragraphs if item["line_start"] == 2)
    chapter = SimpleNamespace(
        id="chapter-tech", project_id="project-seal", volume="technical",
        content=moved, revision=4,
        versions=[{"content": initial, "revision": 3, "paragraphs": old_paragraphs}],
    )
    issue = {
        "chapter_id": chapter.id, "status": "pending_human", "fingerprint": "R15|AMBIGUOUS|P2",
        "paragraph_index": 2, "paragraph_key": None, "quote": quote, "message": "重复句问题",
        "level": "warning", "severity": "medium", "history": [],
        "location_basis": {"original_paragraph_key": original_key, "original_quote": quote, "original_paragraph_index": 2},
    }
    workflow = {
        "constraint_check": {"status": "passed", "missing": [], "conflicts": []},
        "human_queue": {"loops": {}, "issues": {"hq-ambiguous": issue}, "sequence": {}},
        "technical_outline": {}, "response_tasks": {},
    }
    _record_volume_loop(_state_for(chapter), chapter.project_id, workflow, chapter, "user-seal")
    relocated = workflow["human_queue"]["issues"]["hq-ambiguous"]
    assert relocated["paragraph_index"] == 4
    assert relocated["location_status"] == "relocated"
    assert relocated["location_basis"]["method"] == "key"
    assert relocated["location_basis"]["original_paragraph_key"] == original_key

    relocated["paragraph_key"] = "pk-stale-current-key"
    _record_volume_loop(_state_for(chapter), chapter.project_id, workflow, chapter, "user-seal")
    again = workflow["human_queue"]["issues"]["hq-ambiguous"]
    assert again["paragraph_index"] == 4
    assert again["location_status"] == "relocated"
    assert again["location_basis"]["method"] == "key"
    assert again["location_basis"]["original_paragraph_key"] == original_key


def test_plain_warning_release_matches_transitional_key_format_but_gate_hit_stays_strict():
    issue = {
        "rule_id": "R30", "code": "EXTRA_NUMERIC_COMMITMENT", "chapter_id": "chapter-tech", "severity": "warning",
        "details": {"paragraph_index": 2, "quote": "免费延长质保 24 个月"},
    }
    transitional_basis = "|".join(str(part) for part in (
        "R30", "EXTRA_NUMERIC_COMMITMENT", "chapter-tech", "", 2, "", "免费延长质保 24 个月",
    ))
    transitional = hashlib.sha1(transitional_basis.encode("utf-8")).hexdigest()[:16]
    assert transitional in release_key_candidates(issue)
    record = {transitional: {"reason": "排版语境已核", "fingerprint": "verified-current"}}
    assert release_record_for(issue, record, fingerprint="verified-current")
    assert not release_record_for(issue, record, fingerprint="changed")
    assert not release_record_for(issue, {transitional: {"reason": "无现行指纹"}}, fingerprint="verified-current")
    assert not release_record_for({**issue, "severity": "blocker"}, record, fingerprint="verified-current")

    gate_issue = {"rule_id": "", "code": GATE_ISSUE_CODE, "chapter_id": "chapter-tech", "severity": "warning", "details": {"quote": "持有ISO27001认证", "hit_key": "certification:abc"}}
    assert len(release_key_candidates(gate_issue)) == 1
    assert not release_record_for(gate_issue, record, fingerprint="verified-current")


def test_business_scoring_row_is_never_auto_mounted_into_technical_outline():
    row = {
        "id": "score-business", "technical_clause": True, "status": "confirmed", "section_kind": "scoring",
        "score_item": "项目管理方案", "criteria": "方案完整合理", "category": "商务部分", "scoring_volume": "business",
        "text": "项目管理方案", "extracted_summary": "项目管理方案", "source": {"quote": "项目管理方案"},
    }
    assert not is_mount_candidate(row)
    workflow = {"requirements": {row["id"]: row}}
    headings = [{"number": "1", "title": "项目管理方案", "task_id": "task-tech", "requirement_ids": [], "level": 1}]
    tasks = [{"task_id": "task-tech", "requirement_ids": []}]
    result = auto_mount_remaining(workflow, headings, tasks)
    assert row["id"] not in (headings[0].get("requirement_ids") or [])
    assert all(item["rid"] != row["id"] for item in result["mounted"])

    from icg.domain.technical_chapter_tree import tree_issues
    issues = tree_issues([], [row], [])
    assert not any(item.startswith("评分点未索引") for item in issues)


def test_scoring_row_to_clause_preserves_business_volume_and_response_mode():
    page = """第六章 评标办法
| 类别 | 评分因素 | 分值 | 评分标准 |
| 商务部分 | 企业业绩 | 6 | 每提供一个类似合同得2分 |
|  | 项目管理方案 | 5 | 方案完整合理 |
"""
    rows, _audit = parse_scoring_tables([page])
    row = next(item for item in rows if item.item == "项目管理方案")
    assert row.volume == "business"
    clauses = extract_scoring_rows([page])
    clause = next(item for item in clauses if item.text == "项目管理方案")
    assert clause.extra["volume"] == "business"
    assert clause.extra["response_mode"] == row.response_mode

    workflow = {"requirements": {}, "files": {"file-tender": {"file_role": "tender", "pages": [{"text": page, "page": 1}]}}}
    apply_technical_extract(workflow, "file-tender", [page], set(), model=None)
    written = next(item for item in workflow["requirements"].values() if item.get("score_item") == "项目管理方案")
    assert written["scoring_volume"] == "business"
    assert written["response_mode"] == row.response_mode
    assert written["volume"] == "business"

    fallback_page = "评标办法\n商务部分\n项目管理方案（5分）\n方案完整合理并提供证明材料"
    fallback_item = {
        "item": "项目管理方案", "score": 5, "criteria": "方案完整合理并提供证明材料",
        "quote": "项目管理方案（5分）", "page": 1, "category": "商务部分",
        "volume": "business", "response_mode": "hybrid",
    }
    fallback_workflow = {"requirements": {}, "files": {"file-tender": {"file_role": "tender", "pages": [{"text": fallback_page, "page": 1}]}}}
    apply_technical_extract(
        fallback_workflow, "file-tender", [fallback_page], set(), model=None,
        scoring_fallback={"items": [fallback_item]},
    )
    fallback_written = next(item for item in fallback_workflow["requirements"].values() if item.get("score_item") == "项目管理方案")
    assert fallback_written["scoring_volume"] == "business"
    assert fallback_written["response_mode"] == "hybrid"
    assert next(item for item in fallback_workflow["scoring_catalog"] if item["item"] == "项目管理方案")["response_mode"] == "hybrid"
    missing = {"requirements": {}, "files": {"file-tender": {"file_role": "tender", "pages": [{"text": "无评分表", "page": 1}]}}}
    apply_technical_extract(missing, "file-tender", ["无评分表"], set(), model=None,
                            scoring_fallback={"items": [fallback_item]})
    assert not any(item.get("score_item") == "项目管理方案" for item in missing["requirements"].values())
    assert missing["scoring_extract_files"]["file-tender"]["llm_fallback"]["rejected"] == 1

    from icg.domain.technical_model_extract import _payload_items, clauses_from_model
    directed = _payload_items({"scoring": [{
        "item": "项目管理方案", "score": 5, "criteria": "方案完整合理", "quote": "项目管理方案",
        "category": "商务部分", "volume": "business", "response_mode": "hybrid",
        "points": ["组织分工合理"],
    }]})
    assert len(directed) == 2
    assert all(item["volume"] == "business" and item["response_mode"] == "hybrid" for item in directed)
    model_clauses = clauses_from_model({"items": directed})
    assert all(item.extra["volume"] == "business" and item.extra["response_mode"] == "hybrid" for item in model_clauses)

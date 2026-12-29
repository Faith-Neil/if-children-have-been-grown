"""PR91 partial generation regressions through the stream and repository read paths."""
from uuid import uuid4

import pytest

from test_reference_flow import login
from test_section_stream import _frames, _local, _volume, client
from test_technical_sources import _confirm_plan, _parse_clause


def test_continue_stream_preserves_unrequested_edited_deviation_table(client):
    from icg.domain.technical_volume import section_body_for

    headers = login(client)
    tender = "\n".join([
        "服务方案中应包含数据库的健康检查、故障处理、标准服务等。",
        "技术偏离表",
        "序号|招标文件条目|投标响应|偏离|说明|页码",
        "逐条填写",
    ])
    project_id, _ = _parse_clause(client, headers, tender)
    _confirm_plan(client, headers, project_id)
    # Seed a confirmed inline form leaf; form extraction/planning is not under test.
    def seed_form(state):
        workflow = state.workflows[project_id]
        outline = workflow["technical_outline"]
        number = str(max(int(h["number"].split(".")[0]) for h in outline["headings"]) + 1)
        leaf = {
            "level": 1, "number": number, "title": "技术偏离表", "task_id": "synthetic-deviation-task",
            "rendering_genre": "deviation_table", "form_template_id": "form-regression", "requirement_ids": [],
        }
        outline["headings"].append(leaf)
        workflow["response_tasks"][leaf["task_id"]] = {
            "task_id": leaf["task_id"], "title": leaf["title"], "section": number, "requirement_ids": [],
            "rendering_genre": "deviation_table", "form_template_id": "form-regression",
            "generation_status": "pending", "response_status": "pending",
        }
        chapter = state.chapters[outline["chapter_id"]]
        chapter.content = chapter.content.rstrip() + f"\n\n{number} {leaf['title']}\n"
        workflow["form_requirements"] = [{
            "template_id": "form-regression", "genre": "deviation_table", "title": "技术偏离表",
            "target_volume": "technical", "placement": "inline_section",
            "source_ref": {"file_id": "synthetic", "page": 1, "quote": "技术偏离表"},
            "columns": [{"raw_header": "序号", "semantic_role": "seq", "required": True},
                        {"raw_header": "招标文件条目", "semantic_role": "tender_req", "required": True}],
        }]
    client.app.state.service.repository.transaction(seed_form)
    # Reconfirm the seeded directory through the actual plan API; PR92 validates
    # current plan input fingerprints before every generation.
    seeded = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    seeded_chapter = next(c for c in seeded["chapters"] if c["id"] == seeded["technical_outline"]["chapter_id"])
    confirmed = client.post(f"/api/v1/projects/{project_id}/plan", headers={
        **headers, "If-Match": str(seeded["revision"]), "Idempotency-Key": str(uuid4()),
    }, json={"scope": "technical", "chapters": [{"id": seeded_chapter["id"], "title": seeded_chapter["title"], "volume": "technical"}]})
    assert confirmed.status_code == 200, confirmed.text
    workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    outline = workspace["technical_outline"]
    table = next(h for h in outline["headings"] if h.get("rendering_genre") == "deviation_table")
    narrative = next(h for h in outline["headings"] if h.get("task_id") and h.get("rendering_genre") != "deviation_table")
    cid = outline["chapter_id"]
    prior = "| 序号 | 人工核对项 |\n| --- | --- |\n| 1 | 人工更正保留内容 |"
    chapter = client.get(f"/api/chapters/{cid}", headers=headers).json()
    table_marker = f'{table["number"]} {table["title"]}'
    decorated = f"## **{table_marker}**\n\n{prior}\n\n"
    content = chapter["content"].replace(table_marker, decorated.rstrip("\n"))
    assert prior in content
    lock = client.post(f"/api/chapters/{cid}/lock", headers=headers, json={}).json()
    commit = client.post(f"/api/chapters/{cid}/versions", headers=headers, json={
        "lease_token": lock["lease_token"], "base_revision": chapter["revision"],
        "content": content, "input_fingerprint": workspace["input_fingerprint"], "idempotency_key": str(uuid4()),
    })
    assert commit.status_code == 200, commit.text
    released = client.post(f"/api/chapters/{cid}/lock/release", headers=headers, json={"lease_token": lock["lease_token"]})
    assert released.status_code == 200, released.text

    body = "根据招标要求开展健康检查，按响应要点留下运行记录，记录供验收核对，过程可追溯。本节完成。"
    model = _local()
    def stream_suggest(instruction, content, *, on_delta, cancel=None):
        on_delta(body)
        return body
    model.stream_suggest = stream_suggest
    model.suggest = lambda *_args: body
    client.app.state.workflow.demo.resolve_model_provider = lambda *_args, **_kwargs: model

    def stream(target):
        current = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        response = client.post(f"/api/v1/projects/{project_id}/technical-volume/stream", headers={
            **headers, "If-Match": str(current["revision"]), "Idempotency-Key": str(uuid4()),
        }, json={"sections": [target]})
        assert response.status_code == 200, response.text
        events = _frames(response.text)
        assert any(e["event"] == "volume.done" for e in events), events[-4:]
        return [e["section_id"] for e in events if e["event"] == "section.done"]

    assert stream(narrative["task_id"]) == [narrative["task_id"]]
    persisted = client.get(f"/api/chapters/{cid}", headers=headers).json()["content"]
    assert section_body_for(persisted, outline, table) == prior
    assert persisted[persisted.index(f"## **{table_marker}**"):] == content[content.index(f"## **{table_marker}**"):]
    assert body in section_body_for(persisted, outline, narrative)
    assert stream(table["task_id"]) == [table["task_id"]]
    persisted = client.get(f"/api/chapters/{cid}", headers=headers).json()["content"]
    assert section_body_for(persisted, outline, table) != prior
    assert body in section_body_for(persisted, outline, narrative)


def test_partial_generation_missing_target_heading_fails_without_writes():
    from icg.domain.domain import DomainError
    from icg.domain.technical_volume import write_volume

    content = "## **2 偏离表**\n\n人工核对内容。\n"
    state, workflow, chapter = _volume(["实施方案", "偏离表"], content=content)
    events = []
    with pytest.raises(DomainError) as error:
        write_volume(state, "p", workflow, None, None, sections=["t1"], on_event=events.append)
    assert error.value.code == "REQUIREMENT_NOT_READY"
    assert not events
    assert chapter.content == content


@pytest.mark.parametrize("ambiguous", [False, True])
def test_continue_stream_matches_ordered_heading_not_formatted_reference(client, ambiguous):
    headers = login(client)
    project_id, _ = _parse_clause(client, headers, "服务方案中应包含数据库的健康检查、故障处理、标准服务等。")
    workspace = _confirm_plan(client, headers, project_id)
    outline = workspace["technical_outline"]
    leaves = [h for h in outline["headings"] if h.get("task_id")]
    first, target = leaves[0], leaves[-1]
    assert len(leaves) >= 3
    cid = outline["chapter_id"]
    target_marker = f'{target["number"]} {target["title"]}'
    heading_line = f"## **{target_marker}**"
    prefix = []
    for h in outline["headings"]:
        if h == target:
            break
        prefix.append(f'## **{h["number"]} {h["title"]}**')
        if h.get("task_id"):
            prefix.append("人工核对正文，不得改动。")
        if h == first:
            prefix.extend([f"**{target_marker}**", "前节正文中的交叉引用，不是目录。"])
    if ambiguous:
        # Both candidates after the preceding actual heading are possible boundaries.
        prefix.extend([f"**{target_marker}**", "位置不确定的内容。"])
    before = "\n\n".join(prefix) + "\n\n" + heading_line + "\n"
    chapter = client.get(f"/api/chapters/{cid}", headers=headers).json()
    lock = client.post(f"/api/chapters/{cid}/lock", headers=headers, json={}).json()
    committed = client.post(f"/api/chapters/{cid}/versions", headers=headers, json={
        "lease_token": lock["lease_token"], "base_revision": chapter["revision"], "content": before,
        "input_fingerprint": workspace["input_fingerprint"], "idempotency_key": str(uuid4()),
    })
    assert committed.status_code == 200, committed.text
    assert client.post(f"/api/chapters/{cid}/lock/release", headers=headers, json={"lease_token": lock["lease_token"]}).status_code == 200

    body = "根据招标要求实施标准服务，按响应要点留下运行记录，记录供验收核对，过程可追溯。本节完成。"
    model = _local()
    calls = []
    def stream_suggest(instruction, content, *, on_delta, cancel=None):
        calls.append(content)
        on_delta(body)
        return body
    model.stream_suggest = stream_suggest
    model.suggest = lambda *_args: body
    client.app.state.workflow.demo.resolve_model_provider = lambda *_args, **_kwargs: model
    current = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    prior_task = next(t for t in current["response_tasks"] if t["task_id"] == target["task_id"])["generation_status"]
    response = client.post(f"/api/v1/projects/{project_id}/technical-volume/stream", headers={
        **headers, "If-Match": str(current["revision"]), "Idempotency-Key": str(uuid4()),
    }, json={"sections": [target["task_id"]]})
    saved = client.get(f"/api/chapters/{cid}", headers=headers).json()
    after = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    if ambiguous:
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "REQUIREMENT_NOT_READY"
        assert saved["content"] == before
        assert next(t for t in after["response_tasks"] if t["task_id"] == target["task_id"])["generation_status"] == prior_task
        assert not calls
    else:
        assert response.status_code == 200, response.text
        events = _frames(response.text)
        assert [e["section_id"] for e in events if e["event"] == "section.done"] == [target["task_id"]]
        assert any(e["event"] == "volume.done" for e in events), events[-4:]
        assert saved["content"].startswith(before)
        assert body in saved["content"][len(before):]
        assert next(t for t in after["response_tasks"] if t["task_id"] == target["task_id"])["generation_status"] == "generated"
        # A real intermediate section commit, not just the final volume snapshot.
        audit = client.app.state.service.repository.read().audit
        persisted = [entry for entry in audit if entry.get("action") == "technical_volume.section_persisted"
                     and entry.get("project_id") == project_id]
        assert [entry["details"]["section_id"] for entry in persisted] == [target["task_id"]]


def test_ambiguous_complete_read_is_pending_and_migration_never_discards_source():
    from icg.domain.domain import DomainError
    from icg.domain.technical_outline import migrate_outline_content
    from icg.domain.technical_volume import section_body_for

    source = "1 实施方案\n人工内容。\n**2 验收**\n不确定归属。\n## **2 验收**\n"
    _, workflow, _ = _volume(["实施方案", "验收"], content=source)
    outline = workflow["technical_outline"]
    assert section_body_for(source, outline, outline["headings"][1]) == ""
    with pytest.raises(DomainError) as error:
        migrate_outline_content(source, outline, outline["headings"], "1 实施方案\n2 验收\n")
    assert error.value.details["reason"] == "outline_boundary_ambiguous"

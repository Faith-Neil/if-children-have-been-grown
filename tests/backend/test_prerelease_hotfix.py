# 为什么有这个文件：终审热修（ISSUE-061）聚焦回归。
# 覆盖：任务执行身份写回不受登录会话过期影响、逐节落库 splice、父节点不兼叶子、
# 单叶集中度收紧与分批挂载、清单净化增强、废标噪声治理、公司默认项目模型继承。
import pytest
from fastapi.testclient import TestClient

from icg.app.main import create_app
from icg.domain.domain import task_principal
from test_reference_flow import login


# ---------------------------------------------------------------- P0-1 任务执行身份
def test_task_principal_writeback_survives_session_expiry():
    """后台任务写回（解析/目录/正文提交）不再复查会话存活性：
    会话过期清理后 task_execution 身份仍可按归属写回；普通身份同样场景必须 404。"""
    with TestClient(create_app()) as client:
        headers = login(client, "alpha-manager")
        repository = client.app.state.service.repository
        state = repository.read()
        account = state.accounts["alpha-manager"]
        token = headers["Authorization"].removeprefix("Bearer ")
        from icg.domain.domain import Principal
        human = Principal(account, token)
        task = task_principal(Principal(account, token))
        project_id = next(iter(state.projects))
        service = client.app.state.service

        def writeback_state():
            return repository.read()

        # 会话存活时两种身份都可访问
        service._project(writeback_state(), human, project_id)
        service._project(writeback_state(), task, project_id)

        # 模拟 30 分钟过期策略清理会话
        def expire(s):
            s.sessions.pop(token, None)
        repository.transaction(expire)

        # 普通身份：复现重庆中烟 NOT_FOUND 丢产出根因
        from icg.domain.domain import DomainError
        with pytest.raises(DomainError):
            service._project(writeback_state(), human, project_id)
        # 任务执行身份：写回不受会话过期影响（P0-1 修复核心断言）
        service._project(writeback_state(), task, project_id)

        # 账号停用后任务身份同样被拒：不借任务身份越权
        def disable(s):
            from dataclasses import replace
            s.accounts["alpha-manager"] = replace(s.accounts["alpha-manager"], status="disabled")
        repository.transaction(disable)
        with pytest.raises(DomainError):
            service._project(writeback_state(), task, project_id)


# ---------------------------------------------------------------- P0-2 逐节落库 splice
def test_replace_section_body_splices_in_place():
    from icg.domain.technical_volume import replace_section_body
    content = "1 总述\n\n1.1 目标\n旧正文第一行\n旧正文第二行\n\n1.2 范围\n\n2 方案\n保留\n"
    out = replace_section_body(content, "1.1", "目标", "新正文")
    assert "新正文" in out and "旧正文第一行" not in out
    assert "1.2 范围" in out and "2 方案" in out and "保留" in out
    # 找不到标题行绝不拼错位置
    assert replace_section_body(content, "9.9", "不存在", "x") == content
    # 末尾节也可替换
    out2 = replace_section_body(content, "2", "方案", "尾节新文")
    assert "尾节新文" in out2 and "保留" not in out2


# ---------------------------------------------------------------- P1-1 父节点不兼叶子
def test_enforce_leaf_mounts_pushes_parent_refs_to_first_leaf():
    from icg.domain.technical_outline import enforce_leaf_mounts
    headings = [
        {"level": 1, "number": "1", "title": "技术方案设计", "requirement_id": "r1", "task_id": "t1",
         "requirement_ids": ["r1"], "score_refs": [], "mount_ids": [], "constraint_ids": []},
        {"level": 2, "number": "1.1", "title": "总体架构", "requirement_id": None, "task_id": None,
         "requirement_ids": [], "score_refs": [], "mount_ids": [], "constraint_ids": []},
        {"level": 2, "number": "1.2", "title": "可行性分析", "requirement_id": None, "task_id": None,
         "requirement_ids": [], "score_refs": [], "mount_ids": [], "constraint_ids": []},
        {"level": 1, "number": "2", "title": "运维服务", "requirement_id": None, "task_id": None,
         "requirement_ids": [], "score_refs": [], "mount_ids": [], "constraint_ids": []},
    ]
    out = enforce_leaf_mounts(headings)
    assert out[0]["requirement_ids"] == [] and out[0]["task_id"] is None and out[0]["requirement_id"] is None
    assert out[1]["requirement_ids"] == ["r1"]  # 下推到首个叶子后代 1.1
    assert out[2]["requirement_ids"] == []


def test_mount_non_leaf_node_pushed_down_in_normalize():
    from icg.domain.technical_digest_outline import _normalize_mounts
    skeleton = [
        {"level": 1, "number": "1", "title": "技术方案设计", "leaf": False},
        {"level": 2, "number": "1.1", "title": "总体架构", "leaf": True},
        {"level": 2, "number": "1.2", "title": "可行性分析", "leaf": True},
    ]
    index = {"T-01": ["r1"], "T-02": ["r2"]}
    mounts, problems = _normalize_mounts(
        [{"node": "1", "refs": ["T-01"]}, {"node": "1.2", "refs": ["T-02"]}], skeleton, index)
    assert "non_leaf_node" not in problems
    assert mounts.get("1.1") == ["T-01"]  # 父节点 1 的挂载下推到首个叶子 1.1
    assert mounts.get("1.2") == ["T-02"]


# ---------------------------------------------------------------- P1-2 集中度与分批
def test_leaf_share_cap_tightens_with_leaf_count():
    from icg.domain.technical_digest_outline import leaf_share_cap
    assert leaf_share_cap(14) == 0.25
    assert leaf_share_cap(8) == 0.25
    assert leaf_share_cap(5) == 0.5
    assert leaf_share_cap(2) == 1.0


def test_mount_batches_split_over_threshold():
    from icg.domain.technical_digest_outline import _mount_batches
    refs = [f"T-{index:02d}" for index in range(1, 31)]
    batches = _mount_batches(refs)
    assert len(batches) == 2 and len(batches[0]) == 22 and len(batches[1]) == 8
    assert _mount_batches(refs[:20]) == [refs[:20]]


# ---------------------------------------------------------------- P1-4 清单净化
def test_fragment_signals_tightened_for_evidence_samples():
    from icg.domain.technical_clause_cleaning import fragment_signals
    assert fragment_signals("运维服务每满3个月时")
    assert "dangling_enumeration" in fragment_signals("系统迁移、容灾及应急演练等")
    assert "form_label" in fragment_signals("项目名称：重庆中烟运维项目")
    assert "footnote" in fragment_signals("注：投标人一旦中标，不得转包")
    assert "dangling_enumeration" not in fragment_signals("提供系统迁移、容灾及应急演练等服务")


def test_non_tech_categories_for_counterparty_and_commitment():
    from icg.domain.technical_clause_cleaning import non_tech_category
    assert non_tech_category("甲方有责任委派专人与乙方的运维人员一起协调") == "counterparty_duty"
    assert non_tech_category("招标人不得泄漏投标人的商业秘密") == "counterparty_duty"
    assert non_tech_category("投标文件真实性承诺") == "commitment"
    assert non_tech_category("投标人有串通谋利、收受回扣行为") == "integrity"
    assert not non_tech_category("提供7×24小时故障响应服务")


def test_near_duplicate_merge_keeps_longer_sentence():
    from icg.domain.technical_clause_cleaning import merge_near_duplicates
    workflow = {"requirements": {
        "a": {"id": "a", "technical_clause": True, "text": "在服务期内乙方为甲方提供免费版本升级服务", "source": {"file_id": "f"}},
        "b": {"id": "b", "technical_clause": True,
              "text": "在服务期内乙方为甲方提供免费版本升级服务，当系统的功能发生调整时，乙方应及时完成版本升级",
              "source": {"file_id": "f"}},
        "c": {"id": "c", "technical_clause": True, "text": "中间件", "source": {"file_id": "f"}},
    }}
    audit = {"checked": 0, "completed": [], "filtered": [], "non_technical": []}
    assert merge_near_duplicates(workflow, audit) == 1
    assert workflow["requirements"]["a"]["merged_into"] == "b"
    assert not workflow["requirements"]["c"].get("merged_into")


# ---------------------------------------------------------------- P1-5 废标噪声
def test_rejection_toc_noise_and_negation_pair():
    from icg.domain.technical_clause_extract import normalize_rejection_pair, toc_noise_line
    assert toc_noise_line("第一章 招标公告 第二章 投标人须知")
    assert toc_noise_line("3.1 投标文件份数………………15")
    assert not toc_noise_line("不允许分包，否则按无效投标处理")
    text, _ = normalize_rejection_pair("允许再分包", "不允许")
    assert text == "不允许再分包"
    text2, _ = normalize_rejection_pair("分包", "不得")
    assert text2 == "不得分包"


# ---------------------------------------------------------------- P1-6 公司默认项目模型
def test_company_default_model_inheritance_and_override():
    """未显式绑定的项目运行时按继承链解析：公司默认项目模型优先于任意最新配置；
    显式绑定后项目绑定优先；保存校验拒绝不存在/公网配置。"""
    import httpx

    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "每月开展一次例行巡检"}}]})

    with TestClient(create_app(model_transport=httpx.MockTransport(handler))) as client:
        platform = login(client, "admin")
        admin = login(client, "alpha-company-admin")
        for ident, host in (("local-9b", "a.local"), ("local-30b", "b.local")):
            created = client.post("/api/v1/model-configs", headers=platform, json={
                "id": ident, "company_id": "alpha", "base_url": f"http://{host}", "model": ident,
                "is_local": True, "allow_sensitive": True, "stream_enabled": False})
            assert created.status_code in (200, 409), created.text

        # 保存公司默认项目模型
        saved = client.put("/api/v1/task-model-routes", headers=admin, json={
            "routes": [], "default_model_config_id": "local-30b"})
        assert saved.status_code == 200, saved.text
        assert saved.json()["default_model_config_id"] == "local-30b"

        # 不存在/公网配置被拒绝
        bad = client.put("/api/v1/task-model-routes", headers=admin, json={
            "routes": [], "default_model_config_id": "nope"})
        assert bad.status_code == 422

        # 运行时解析：未绑定项目继承公司默认 30B
        from icg.domain.task_model_routes import company_default_model_id
        repository = client.app.state.service.repository
        state = repository.read()
        assert company_default_model_id(state, "alpha") == "local-30b"
        service = client.app.state.service
        project_id = next(iter(state.projects))
        cfg, _backup = service._effective_model_config(state, state.projects[project_id], project_id, "chapter_generation")
        assert cfg is not None and cfg.id == "local-30b"


# ---------------------------------------------------------------- 第二轮：熔断与重试
def test_fragment_hard_rules_conjunction_tail_and_clause_heading():
    """连接词开头+分号结尾的截断尾与孤立章节标题残块一律算残句，不受动作词豁免。"""
    from icg.domain.technical_clause_cleaning import fragment_signals
    assert "dangling_conjunction_tail" in fragment_signals("或提供咨询服务；")
    assert "bare_clause_heading" in fragment_signals("第六条、乙方服务承诺")
    assert "dangling_conjunction_tail" not in fragment_signals("提供7×24小时故障响应服务")


def test_rejection_pipe_noise_and_full_sentence_negation():
    from icg.domain.technical_clause_extract import normalize_rejection_pair, toc_noise_line
    assert toc_noise_line("3.2.3 3.3.1 3.4.1 支付方式 投标有效期 投标保证金 | 3.2.3 | 投标保证金有效期")
    text, _ = normalize_rejection_pair("接受联合体投标", "本招标项目不接受联合体投标")
    assert text == "不接受联合体投标"
    # 已有的短否定归一不回退
    text2, _ = normalize_rejection_pair("允许再分包", "不允许")
    assert text2 == "不允许再分包"


def test_rag_negative_score_hits_dropped():
    from icg.domain.technical_rag import _filter_history_hits

    class Hit:
        def __init__(self, score):
            self.score = score
            self.meta_fields = {}
    kept, dropped = _filter_history_hits([Hit(0.49), Hit(-0.507), Hit(-0.51), Hit(0.0)])
    assert len(kept) == 1 and dropped == 3


def test_retry_failed_filter_selects_only_failed_leaves():
    """write_volume 的 retry_failed 只挑 generation_status=failed 的叶子，成功节不重跑。"""
    from icg.domain.technical_volume import write_volume
    from icg.domain.domain import DomainError
    # 没有失败节时直接 409，不发模型调用
    workflow = {
        "technical_outline": {"chapter_id": "c1", "headings": [
            {"level": 1, "number": "1", "title": "章", "task_id": None, "requirement_ids": []},
            {"level": 2, "number": "1.1", "title": "节", "task_id": "t1", "requirement_ids": ["r1"]},
        ]},
        "response_tasks": {"t1": {"task_id": "t1", "generation_status": "generated", "requirement_ids": ["r1"]}},
        "requirements": {"r1": {"id": "r1", "text": "每月巡检", "technical_clause": True}},
        "parse_confirmed": True, "plan_confirmed": True,
    }
    import types
    state = types.SimpleNamespace(
        chapters={"c1": types.SimpleNamespace(id="c1", content="1 章\n\n1.1 节\n旧文", revision=1, project_id="p1")},
        projects={"p1": types.SimpleNamespace(company_id="alpha")},
    )
    try:
        write_volume(state, "p1", workflow, None, model=None, retry_failed=True)
        raised = False
    except DomainError as error:
        raised = error.code == "NO_FAILED_SECTIONS"
    assert raised


# ---------------------------------------------------------------- CWE-862/863 终审复核
def test_task_execution_writeback_rejected_after_company_disabled():
    """CWE-863：task_execution 跳过会话检查时仍必须核对公司启用状态。
    公司一经停用，已启动的后台任务写回（解析/目录/逐节/整卷）一律拒绝。"""
    with TestClient(create_app()) as client:
        headers = login(client, "alpha-manager")
        repository = client.app.state.service.repository
        state = repository.read()
        account = state.accounts["alpha-manager"]
        token = headers["Authorization"].removeprefix("Bearer ")
        from icg.domain.domain import Principal
        task = task_principal(Principal(account, token))
        project_id = next(iter(state.projects))
        service = client.app.state.service

        # 公司启用时任务身份可写回
        service._project(repository.read(), task, project_id)

        def disable_company(s):
            companies = s.service_stores.setdefault("companies", {})
            record = dict(companies.get("alpha") or {})
            record["status"] = "disabled"
            companies["alpha"] = record
        repository.transaction(disable_company)

        from icg.domain.domain import DomainError
        with pytest.raises(DomainError):
            service._project(repository.read(), task, project_id)

        def enable_company(s):
            companies = s.service_stores.setdefault("companies", {})
            record = dict(companies.get("alpha") or {})
            record["status"] = "active"
            companies["alpha"] = record
        repository.transaction(enable_company)
        service._project(repository.read(), task, project_id)


def test_per_section_persist_aborts_when_initiator_revoked_mid_generation():
    """CWE-862：逐节落库每次实时复核发起人权限；生成中途撤权/停用 → 下一节落库被拒绝并中止。"""
    with TestClient(create_app()) as client:
        headers = login(client, "alpha-manager")
        repository = client.app.state.service.repository
        service = client.app.state.service
        state = repository.read()
        account = state.accounts["alpha-manager"]
        token = headers["Authorization"].removeprefix("Bearer ")
        from icg.domain.domain import Principal
        principal = task_principal(Principal(account, token))
        project_id = next(iter(state.projects))

        # 逐节落库会话对象（应用装配的真实实例）
        sessions = client.app.state.volume_sessions

        # 装填任务行与技术卷目录/章节，制造一节可写环境
        def seed(s):
            chapter = next(iter(s.chapters.values()))
            s.recoverable_jobs["job-revoke"] = {
                "id": "job-revoke", "project_id": chapter.project_id, "type": "technical_volume",
                "status": "running", "sections": {"done": 0, "total": 1, "failed": 0},
            }
            workflow = s.workflows.setdefault(chapter.project_id, {})
            workflow["technical_outline"] = {
                "chapter_id": chapter.id,
                "headings": [{"number": "1.1", "title": "巡检方案", "task_id": "t-revoke",
                              "requirement_id": "r1", "requirement_ids": ["r1"]}],
            }
            chapter.content = "1.1 巡检方案\n旧正文\n"
            return chapter.project_id
        real_project = repository.transaction(seed)
        prepared = {"project_id": real_project, "principal": principal}

        # 权限正常时：落库不抛错
        sessions._persist_section_done("job-revoke", prepared, {
            "event": "section.done", "section_id": "t-revoke", "text": "第一节新正文内容，长度足够写入。"})
        chapter_id = repository.read().workflows[real_project]["technical_outline"]["chapter_id"]
        assert "第一节新正文" in (repository.read().chapters[chapter_id].content or "")

        # 生成中途发起人账号被停用：下一节落库必须抛 DomainError 中止任务
        def disable(s):
            from dataclasses import replace
            s.accounts["alpha-manager"] = replace(s.accounts["alpha-manager"], status="disabled")
        repository.transaction(disable)
        from icg.domain.domain import DomainError
        with pytest.raises(DomainError):
            sessions._persist_section_done("job-revoke", prepared, {
                "event": "section.done", "section_id": "t-revoke", "text": "停用后绝不许写入的内容。"})
        assert "停用后绝不许写入" not in (repository.read().chapters[chapter_id].content or "")

        # 账号恢复但公司被停用：同样拒绝写回
        def restore_user_disable_company(s):
            from dataclasses import replace
            s.accounts["alpha-manager"] = replace(s.accounts["alpha-manager"], status="active")
            companies = s.service_stores.setdefault("companies", {})
            record = dict(companies.get("alpha") or {})
            record["status"] = "disabled"
            companies["alpha"] = record
        repository.transaction(restore_user_disable_company)
        with pytest.raises(DomainError):
            sessions._persist_section_done("job-revoke", prepared, {
                "event": "section.done", "section_id": "t-revoke", "text": "公司停用后绝不许写入的内容。"})
        assert "公司停用后绝不许写入" not in (repository.read().chapters[chapter_id].content or "")


# ---------------------------------------------------------------- 版本号单调递增（终审复核）
def test_commit_volume_revision_never_regresses_after_per_section_writes():
    """逐节落库把 live 章节从 r11 推到 r13 后，整卷提交不得用启动快照 r12 覆盖回退；
    提交后的章节版本必须基于实时版本继续单调递增（r14）。"""
    with TestClient(create_app()) as client:
        headers = login(client, "alpha-manager")
        repository = client.app.state.service.repository
        state = repository.read()
        account = state.accounts["alpha-manager"]
        token = headers["Authorization"].removeprefix("Bearer ")
        from icg.domain.domain import Principal
        principal = task_principal(Principal(account, token))
        sessions = client.app.state.volume_sessions

        def seed(s):
            chapter = next(iter(s.chapters.values()))
            chapter.revision = 11
            s.recoverable_jobs["job-mono"] = {
                "id": "job-mono", "project_id": chapter.project_id, "type": "technical_volume",
                "status": "running", "sections": {"done": 0, "total": 2, "failed": 0},
            }
            workflow = s.workflows.setdefault(chapter.project_id, {})
            workflow.setdefault("candidates", {})
            workflow.setdefault("response_tasks", {})
            workflow["technical_outline"] = {
                "chapter_id": chapter.id,
                "headings": [{"number": "1.1", "title": "巡检方案", "task_id": "t-mono",
                              "requirement_id": "r1", "requirement_ids": ["r1"]}],
            }
            chapter.content = "1.1 巡检方案\n旧正文\n"
            return chapter.project_id, chapter.id
        project_id, chapter_id = repository.transaction(seed)
        prepared = {"project_id": project_id, "principal": principal}

        # 两次逐节落库：r11 → r12 → r13
        for index in (1, 2):
            sessions._persist_section_done("job-mono", prepared, {
                "event": "section.done", "section_id": "t-mono", "text": f"第{index}次逐节写入的正文内容。"})
        assert repository.read().chapters[chapter_id].revision == 13

        # 模拟整卷提交：drafted 是生成启动时的快照（revision 只到 12）
        workflow_service = sessions.workflow
        drafted = {
            "result": {"chapter_id": chapter_id, "failed": [], "task_ids": [],
                       "quality": {}, "constraint_check": {}},
            "content": repository.read().chapters[chapter_id].content,
            "revision": 12,
        }

        def commit(s):
            actual = s.workflows[project_id]
            return workflow_service._apply_technical_volume(s, actual, principal, drafted)
        repository.transaction(commit)
        revision = repository.read().chapters[chapter_id].revision
        assert revision == 14, f"版本号倒退或停滞：期望 r14（live r13 + 1），实际 r{revision}"


# ---------------------------------------------------------------- retry_failed 内嵌编号小标题（终审复核）
def test_retry_failed_preserves_nested_numbered_subheadings_in_untried_sections():
    """两节场景：1.1 已成功且正文内嵌 `1.1.1 巡检步骤` 编号小标题；1.2 失败重试。
    retry_failed 只替换 1.2，1.1 的小标题及其后正文必须完整保留，不得被误当节边界截断。"""
    from icg.domain.technical_volume import write_volume
    import types
    workflow = {
        "technical_outline": {"chapter_id": "c1", "headings": [
            {"level": 1, "number": "1", "title": "运维方案", "task_id": None, "requirement_ids": []},
            {"level": 2, "number": "1.1", "title": "巡检安排", "task_id": "t1", "requirement_ids": ["r1"]},
            {"level": 2, "number": "1.2", "title": "故障响应", "task_id": "t2", "requirement_ids": ["r2"]},
        ]},
        "response_tasks": {
            "t1": {"task_id": "t1", "generation_status": "generated", "requirement_ids": ["r1"]},
            "t2": {"task_id": "t2", "generation_status": "failed", "requirement_ids": ["r2"]},
        },
        "requirements": {
            "r1": {"id": "r1", "text": "每月开展一次巡检", "technical_clause": True},
            "r2": {"id": "r2", "text": "故障30分钟内响应", "technical_clause": True},
        },
        "parse_confirmed": True, "plan_confirmed": True,
    }
    nested_success = (
        "1.1.1 巡检步骤\n"
        "第一步按清单核对设备状态并记录。\n"
        "1.1.2 巡检频次\n"
        "每月一次例行巡检，节假日加密。\n"
        "巡检结果形成书面报告归档备查。"
    )
    original = (
        "1 运维方案\n\n"
        "1.1 巡检安排\n" + nested_success + "\n\n"
        "1.2 故障响应\n[待人工补充：本节正文]「故障响应」自动生成失败，请按下列要求人工补写。\n"
    )
    state = types.SimpleNamespace(
        chapters={"c1": types.SimpleNamespace(id="c1", content=original, revision=3, project_id="p1")},
        projects={"p1": types.SimpleNamespace(company_id="alpha")},
    )
    result = write_volume(state, "p1", workflow, None, model=None, retry_failed=True)
    content = state.chapters["c1"].content
    # 未重试的成功节 1.1：内嵌编号小标题与其后正文完整保留
    assert "1.1.1 巡检步骤" in content
    assert "第一步按清单核对设备状态并记录。" in content
    assert "1.1.2 巡检频次" in content
    assert "巡检结果形成书面报告归档备查。" in content
    # 失败节被重试替换，不再保留失败占位
    assert "自动生成失败" not in content.split("1.2 故障响应")[-1]
    assert result["failed"] == []


# ---------------------------------------------------------------- 近重复合并守卫与统一排除（终审复核）
def test_near_duplicate_merge_never_merges_scoring_redline_or_cross_page_rows():
    """子串合并前核对评分/红线属性与原文位置：带独立评分或红线的条款、不同来源页的条款绝不误并。"""
    from icg.domain.technical_clause_cleaning import merge_near_duplicates

    def make(rid, text, page=3, **extra):
        row = {"id": rid, "technical_clause": True, "text": text, "source": {"file_id": "f", "page": page}}
        row.update(extra)
        return row

    long_text = "在服务期内乙方为甲方提供免费版本升级服务，当系统的功能发生调整时，乙方应及时完成版本升级"
    short_text = "在服务期内乙方为甲方提供免费版本升级服务"

    # 评分点条款不并：即使文本完全包含
    workflow = {"requirements": {
        "s": make("s", short_text, score_item="升级服务", score=2.0, section_kind="scoring"),
        "l": make("l", long_text),
    }}
    audit = {"checked": 0, "completed": [], "filtered": [], "non_technical": []}
    assert merge_near_duplicates(workflow, audit) == 0
    assert not workflow["requirements"]["s"].get("merged_into")

    # 红线条款不并
    workflow = {"requirements": {
        "s": make("s", short_text, clause_role="rejection_constraint"),
        "l": make("l", long_text),
    }}
    assert merge_near_duplicates(workflow, {"checked": 0}) == 0

    # 不同来源页不并
    workflow = {"requirements": {
        "s": make("s", short_text, page=3),
        "l": make("l", long_text, page=9),
    }}
    assert merge_near_duplicates(workflow, {"checked": 0}) == 0

    # 同页普通条款仍按原契约合并
    workflow = {"requirements": {
        "s": make("s", short_text, page=3),
        "l": make("l", long_text, page=3),
    }}
    assert merge_near_duplicates(workflow, {"checked": 0, "completed": [], "filtered": [], "non_technical": []}) == 1
    assert workflow["requirements"]["s"]["merged_into"] == "l"


def test_merged_into_rows_excluded_from_digest_outline_and_pool():
    """merged_into 短条款在清单、目录条款、未挂载池统一排除，不再制造假未挂载拦截。"""
    from icg.domain.technical_digest import _rows
    from icg.domain.technical_outline import _clauses, unassigned_pool
    workflow = {"requirements": {
        "kept": {"id": "kept", "technical_clause": True, "text": "每月开展一次例行巡检并出具报告"},
        "merged": {"id": "merged", "technical_clause": True, "text": "每月开展一次例行巡检", "merged_into": "kept"},
    }}
    assert [row["id"] for row in _rows(dict(workflow))] == ["kept"]
    assert [row["id"] for row in _clauses(dict(workflow))] == ["kept"]
    # 未挂载池只列 kept（merged 不再占挂载名额）
    pool = unassigned_pool(dict(workflow), [])
    assert [item["requirement_id"] for item in pool] == ["kept"]


# ---------------------------------------------------------------- 本地限定任务不被非本地绑定阻断（终审复核）
def test_non_local_binding_does_not_block_local_only_structure_task():
    """非涉密项目绑定非本地内网写作模型 + 公司技术结构路由配本地模型：
    technical_structure 任务解析必须跳过非本地绑定拿到合规本地配置；
    章节写作任务仍按绑定生效；涉密项目绑定 fail-closed 不变。"""
    import httpx

    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "好的"}}]})

    with TestClient(create_app(model_transport=httpx.MockTransport(handler))) as client:
        platform = login(client, "admin")
        for ident, host, local in (("write-nonlocal", "write.local", False), ("struct-local", "struct.local", True)):
            created = client.post("/api/v1/model-configs", headers=platform, json={
                "id": ident, "company_id": "alpha", "base_url": f"http://{host}", "model": ident,
                "is_local": local, "allow_sensitive": local, "stream_enabled": False})
            assert created.status_code in (200, 409), created.text
        admin = login(client, "alpha-company-admin")
        saved = client.put("/api/v1/task-model-routes", headers=admin, json={
            "routes": [{"task": "technical_structure", "primary_config_id": "struct-local", "fallback_config_id": None}]})
        assert saved.status_code == 200, saved.text

        repository = client.app.state.service.repository
        service = client.app.state.service
        state = repository.read()
        project_id = next(iter(state.projects))

        # 绑定非本地写作模型
        bind = client.post(f"/api/v1/projects/{project_id}/model-config", headers=login(client, "alpha-manager"),
                           json={"model_config_id": "write-nonlocal"})
        assert bind.status_code in (200, 201), bind.text

        state = repository.read()
        project = state.projects[project_id]
        # 仅限本地的目录/抽取/偏离任务：跳过非本地绑定，命中任务路由本地配置
        cfg, _ = service._effective_model_config(state, project, project_id, "technical_structure")
        assert cfg is not None and cfg.id == "struct-local", f"实际命中 {getattr(cfg, 'id', None)}"
        # 章节写作任务不受此豁免影响：项目绑定恒优先
        cfg2, _ = service._effective_model_config(state, project, project_id, "chapter_generation")
        assert cfg2 is not None and cfg2.id == "write-nonlocal"
        # resolve_model_provider 对 technical_structure 不再抛错
        provider = service.resolve_model_provider(state, project_id, "technical_structure")
        assert provider is not None


# ---------------------------------------------------------------- 非技术分类技术义务豁免（终审复核）
def test_integrity_commitment_exemption_for_mixed_sla_sentences():
    """含投标人 SLA/技术义务的混合句不因违约/承诺措辞被排除出技术清单；纯违约句仍分流。"""
    from icg.domain.technical_clause_cleaning import non_tech_category
    # 混合句：投标人技术义务 + 违约措辞 → 保留技术侧（豁免）
    assert not non_tech_category("投标人须在故障发生后30分钟内恢复服务，否则甲方有权解除合同")
    assert not non_tech_category("我方承诺提供7×24小时故障响应服务")
    # 纯违约句：无技术义务 → 仍分流 integrity
    assert non_tech_category("投标人有串通谋利、收受回扣行为的，甲方有权解除合同") == "integrity"
    # 纯甲方义务句：无投标人侧义务 → 仍分流 counterparty_duty
    assert non_tech_category("甲方有责任委派专人与乙方的运维人员一起协调") == "counterparty_duty"
    # 甲方义务句中含监控等技术词但无投标人义务动词 → 仍分流
    assert non_tech_category("甲方负责提供系统监控所需的运行环境") == "counterparty_duty"
    # 纯承诺格式句 → 仍分流 commitment
    assert non_tech_category("投标文件真实性承诺") == "commitment"


# ---------------------------------------------------------------- 废标表格正文行保留（终审复核）
def test_rejection_table_rows_with_clause_number_kept_header_noise_dropped():
    """含完整废标判定的表格正文行保留；纯表头/多列编号噪声仍过滤。"""
    from icg.domain.technical_clause_extract import toc_noise_line
    # 真实表格红线：条款号 | 事项 | 完整判定 → 保留
    assert not toc_noise_line("3.2.3 | 投标保证金 | 未缴纳保证金的，否决其投标")
    assert not toc_noise_line("3.4.1 | 联合体 | 接受联合体投标的，按无效投标处理")
    # 多列编号碎片无判定谓语 → 仍过滤
    assert toc_noise_line("3.2.3 3.3.1 3.4.1 支付方式 投标有效期 投标保证金 | 3.2.3 | 投标保证金有效期")
    # 目录页噪声不受影响
    assert toc_noise_line("第一章 招标公告 第二章 投标人须知")
    assert toc_noise_line("3.1 投标文件份数………………15")


# ---------------------------------------------------------------- 项目模型契约 bound/source（终审复核）
def test_project_model_config_response_declares_bound_and_source():
    """GET /projects/{id}/model-config 契约正式声明 bound/source，展示与运行时继承链一致。"""
    import httpx

    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "好的"}}]})

    with TestClient(create_app(model_transport=httpx.MockTransport(handler))) as client:
        platform = login(client, "admin")
        created = client.post("/api/v1/model-configs", headers=platform, json={
            "id": "contract-local", "company_id": "alpha", "base_url": "http://contract.local",
            "model": "contract-local", "is_local": True, "allow_sensitive": True, "stream_enabled": False})
        assert created.status_code in (200, 409), created.text
        repository = client.app.state.service.repository
        project_id = next(iter(repository.read().projects))
        manager = login(client, "alpha-manager")

        # 未绑定：继承来源必须随响应下发（company_default 或 company_fallback）
        inherited = client.get(f"/api/v1/projects/{project_id}/model-config", headers=manager)
        assert inherited.status_code == 200, inherited.text
        body = inherited.json()
        assert body["bound"] is False
        assert body["source"] in ("company_default", "company_fallback")

        # 显式绑定后：bound=true 且 source=project
        bind = client.post(f"/api/v1/projects/{project_id}/model-config", headers=manager,
                           json={"model_config_id": "contract-local"})
        assert bind.status_code in (200, 201), bind.text
        bound = client.get(f"/api/v1/projects/{project_id}/model-config", headers=manager)
        assert bound.json()["bound"] is True
        assert bound.json()["source"] == "project"


# ---------------------------------------------------------------- 普通生成接口透传 retry_failed（终审复核）
def test_draft_technical_volume_passes_retry_failed():
    """非流式生成入口与流式入口一致消费 retry_failed：无失败章节时返回 NO_FAILED_SECTIONS 而不是全量重跑。"""
    with TestClient(create_app()) as client:
        service = client.app.state.service
        repository = service.repository
        state = repository.read()
        account = state.accounts["alpha-manager"]
        token = login(client, "alpha-manager")["Authorization"].removeprefix("Bearer ")
        from icg.domain.domain import Principal
        principal = Principal(account, token)
        workflow_service = client.app.state.volume_sessions.workflow

        def seed(s):
            chapter = next(iter(s.chapters.values()))
            workflow = s.workflows.setdefault(chapter.project_id, {})
            workflow.update({"parse_confirmed": True, "plan_confirmed": True})
            workflow["technical_outline"] = {
                "chapter_id": chapter.id,
                "headings": [{"number": "1.1", "title": "巡检方案", "task_id": "t-rf",
                              "requirement_id": "r1", "requirement_ids": ["r1"]}],
            }
            workflow.setdefault("response_tasks", {})["t-rf"] = {
                "task_id": "t-rf", "generation_status": "generated", "requirement_ids": ["r1"]}
            s.requirements if hasattr(s, "requirements") else None
            workflow["requirements"] = {"r1": {"id": "r1", "text": "每月巡检", "technical_clause": True}}
            chapter.content = "1.1 巡检方案\n已有正文。\n"
            return chapter.project_id
        project_id = repository.transaction(seed)

        snapshot = repository.read()
        workflow = workflow_service._workflow(snapshot, project_id)
        from icg.domain.domain import DomainError
        try:
            workflow_service._draft_technical_volume(snapshot, workflow, principal, {"retry_failed": True})
            raised = None
        except DomainError as error:
            raised = error.code
        assert raised == "NO_FAILED_SECTIONS"

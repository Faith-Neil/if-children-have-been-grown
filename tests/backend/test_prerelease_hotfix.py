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

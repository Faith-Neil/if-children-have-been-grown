# ISSUE-083 PR-2 §5.4 + 边界修正 #4：跨章 SimHash 去重阈值/保护段/审计（合成数据）。
from icg.domain.cross_dedupe import MIN_PARAGRAPH_CHARS, SIMILARITY_THRESHOLD, dedupe_cross_sections


def _outline():
    return {"headings": [
        {"number": "1", "title": "服务机制", "task_id": "t1", "level": 2},
        {"number": "2", "title": "应急响应", "task_id": "t2", "level": 2},
    ]}


PARA = ("我公司建立统一的巡检调度机制，由值班工程师按日对数据库、中间件与操作系统执行健康检查，"
        "检查结果自动归档至运维台账，异常项按既定升级路径在十分钟内通知到对应责任人。") * 2


def _content(para1=PARA, para2=PARA):
    return f"1 服务机制\n{para1}\n\n2 应急响应\n{para2}"


def test_threshold_and_length_guards():
    # 短段（<120 字）不判重。
    short = "建立巡检机制，定期检查系统健康状态。"
    content = f"1 服务机制\n{short}\n\n2 应急响应\n{short}"
    out, audits = dedupe_cross_sections(content, _outline(), workflow={})
    assert not audits and out == content


def test_duplicate_paragraph_replaced_with_reference_and_audit():
    out, audits = dedupe_cross_sections(_content(), _outline(), workflow={})
    assert audits, "相似度 ≥0.78 且 ≥120 字的重复段必须替换并记审计"
    assert "相关机制详见第 [[ref:t1]] 节。" in out
    audit = audits[0]
    assert audit["similarity"] >= SIMILARITY_THRESHOLD
    assert audit["fingerprint"] and audit["replacement"] and audit["from_section"] != audit["to_section"]
    # 归属节（先出现者）保留原段。
    assert PARA in out


def test_table_and_scoring_paragraph_never_replaced():
    table_para = PARA + "\n| 项目 | 频次 |\n|---|---|\n| 巡检 | 每日 |"
    out, audits = dedupe_cross_sections(_content(table_para, table_para), _outline(), workflow={})
    assert not audits
    scoring_para = PARA + "本条对应评分项 10 分。"
    out2, audits2 = dedupe_cross_sections(_content(scoring_para, scoring_para), _outline(), workflow={})
    assert not audits2


def test_numeric_conflict_paragraph_not_deduped():
    # 同一 SLA 多节不同写法 → 交 metric_slots.compare，不去重。
    a = PARA + "响应时限为 15 分钟，恢复时限为 4 小时。"
    b = PARA + "响应时限为 30 分钟，恢复时限为 6 小时。"
    out, audits = dedupe_cross_sections(_content(a, b), _outline(), workflow={})
    assert not audits


def test_product_name_paragraph_protected():
    para = PARA + "通过 AcmeDB 集群实现高可用切换。"
    out, audits = dedupe_cross_sections(_content(para, para), _outline(), workflow={})
    # 若产品词表命中则保护；未登记产品名时按普通规则处理——本例主要验证不崩坏。
    assert isinstance(out, str) and isinstance(audits, list)


# ---------------------------------------------------------- 封板轮回归（#2/#3）

def _long_para() -> str:
    return (
        "本项目建立完善的运维服务机制，涵盖日常巡检、故障响应、变更管理、发布管理、配置管理与知识库沉淀，"
        "确保系统长期稳定运行并持续改进服务质量与运维成熟度水平，同时通过标准化流程与规范化操作手册"
        "保障各项服务工作有序开展与交付质量的一致性。我公司将按照既定的服务级别协议逐项落实资源配置"
        "与人员排班，确保响应及时到位。"
    )


def _two_section_outline() -> dict:
    return {"headings": [
        {"number": "1", "title": "服务机制", "task_id": "t1"},
        {"number": "2", "title": "保障措施", "task_id": "t2"},
    ]}


def test_section_boundary_precise_replacement():
    # 封板 #2：相同 150 字段落落在第 1/2 节 → 审计 1 条（2 → 1），
    # 第 1 节正文逐字节保留原段，第 2 节精确替换为承接句，其余内容不动。
    para = _long_para()
    assert len(para) >= 150
    outline = _two_section_outline()
    content = f"1 服务机制\n\n{para}\n\n2 保障措施\n\n{para}\n\n本节其余特有内容保留。"
    new_content, audits = dedupe_cross_sections(content, outline)
    assert len(audits) == 1
    assert audits[0]["from_section"] == "2" and audits[0]["to_section"] == "1"
    sec1 = new_content.split("1 服务机制", 1)[1].split("2 保障措施", 1)[0]
    sec2 = new_content.split("2 保障措施", 1)[1]
    assert para in sec1, "归属节（第 1 节）必须完整保留原段"
    assert para not in sec2, "非归属节（第 2 节）原段必须被替换"
    assert "相关机制详见第 [[ref:t1]] 节。" in sec2
    assert "本节其余特有内容保留。" in sec2
    # 除替换区间外其余字节不动：第 1 节切片与原文完全一致。
    original_sec1 = content.split("1 服务机制", 1)[1].split("2 保障措施", 1)[0]
    assert sec1 == original_sec1


def test_editable_sections_unselected_readonly():
    # 封板 #3 单元级：未选中节只读——参与归属与相似判定但正文绝不替换。
    para = _long_para()
    outline = _two_section_outline()
    content = f"1 服务机制\n\n{para}\n\n2 保障措施\n\n{para}\n"
    same, audits = dedupe_cross_sections(content, outline, editable_sections={"1"})
    assert audits == [] and same == content
    # 可编辑集合含 2 时正常替换。
    changed, audits = dedupe_cross_sections(content, outline, editable_sections={"1", "2"})
    assert len(audits) == 1 and para not in changed.split("2 保障措施", 1)[1]


def test_write_volume_retry_never_rewrites_unselected_section():
    # 封板 #3 集成级：retry_failed 只重生成失败节；新段与未选中且已审阅的节重复时，
    # 未选中节正文逐字节不变。
    from types import SimpleNamespace
    from icg.domain.technical_volume import write_volume

    para = _long_para()
    headings = [
        {"level": 1, "number": "1", "title": "服务机制", "task_id": "t1", "requirement_id": "r1", "requirement_ids": ["r1"]},
        {"level": 1, "number": "2", "title": "保障措施", "task_id": "t2", "requirement_id": "r2", "requirement_ids": ["r2"]},
    ]
    workflow = {
        "parse_confirmed": True,
        "plan_confirmed": True,
        "technical_outline": {"chapter_id": "c1", "headings": headings},
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "text": "服务机制要求", "status": "confirmed"},
            "r2": {"id": "r2", "technical_clause": True, "text": "保障措施要求", "status": "confirmed"},
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "requirement_ids": ["r1"], "response_points": ["服务机制要求"], "generation_status": "failed"},
            "t2": {"task_id": "t2", "requirement_ids": ["r2"], "response_points": ["保障措施要求"], "generation_status": "generated"},
        },
        "files": {},
    }
    reviewed_sec2 = "2 保障措施\n\n" + para + "\n"
    chapter = SimpleNamespace(
        id="c1",
        content="1 服务机制\n\n（失败节旧正文）\n\n" + reviewed_sec2,
        revision=3,
    )
    state = SimpleNamespace(
        chapters={"c1": chapter},
        projects={"p": SimpleNamespace(id="p", name="合成项目", company_id="alpha")},
    )

    class Model:
        is_real_model = True
        is_local = True

        def suggest(self, _system, _user):
            # 失败节重试生成的新段与未选中节已审阅段落完全相同。
            return para

    result = write_volume(state, "p", workflow, None, Model(), retry_failed=True)
    assert result["failed"] == []
    final = chapter.content
    # 未选中节正文逐字节不变（按节正文口径比对：section_body 剥离质量复核标记——
    # 跨节重复无法自动消解时质量系统故意标「需要核对」留人工，属既有设计而非改写）。
    from icg.domain.technical_volume import outline_heading_markers, section_body
    markers = outline_heading_markers(workflow["technical_outline"])
    sec2_body = section_body(final, "2", "保障措施", markers)
    assert sec2_body == para, "未选中节正文必须逐字节不变"
    assert "相关机制见" not in sec2_body, "未选中节绝不能被替换为承接句"
    # 失败节已重生成：旧占位正文被移除。
    assert "（失败节旧正文）" not in final

def test_write_volume_failed_retry_section_byte_preserved():
    # 终修 #6：重试第 2 节且模型失败（保留与第 1 节重复的旧正文）→
    # 最终装配后第 2 节旧正文逐字节不变，去重绝不改写失败节。
    from types import SimpleNamespace
    from icg.domain.technical_volume import outline_heading_markers, section_body, write_volume

    para = _long_para()
    other = "本节围绕保障措施阐述独立内容，与任何其他章节均不重复。" * 6
    headings = [
        {"level": 1, "number": "1", "title": "服务机制", "task_id": "t1", "requirement_id": "r1", "requirement_ids": ["r1"]},
        {"level": 1, "number": "2", "title": "保障措施", "task_id": "t2", "requirement_id": "r2", "requirement_ids": ["r2"]},
    ]
    workflow = {
        "parse_confirmed": True,
        "plan_confirmed": True,
        "technical_outline": {"chapter_id": "c1", "headings": headings},
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "text": "服务机制要求", "status": "confirmed"},
            "r2": {"id": "r2", "technical_clause": True, "text": "保障措施要求", "status": "confirmed"},
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "requirement_ids": ["r1"], "response_points": ["服务机制要求"], "generation_status": "generated"},
            "t2": {"task_id": "t2", "requirement_ids": ["r2"], "response_points": ["保障措施要求"], "generation_status": "failed"},
        },
        "files": {},
    }
    # 两节旧正文完全重复（第 2 节上次失败，遗留了与第 1 节相同的占位正文）。
    chapter = SimpleNamespace(
        id="c1",
        content="1 服务机制\n\n" + para + "\n\n2 保障措施\n\n" + para + "\n",
        revision=3,
    )
    state = SimpleNamespace(
        chapters={"c1": chapter},
        projects={"p": SimpleNamespace(id="p", name="合成项目", company_id="alpha")},
    )

    class FailingModel:
        is_real_model = True
        is_local = True

        def suggest(self, _system, _user):
            raise RuntimeError("合成模型故障")

    result = write_volume(state, "p", workflow, None, FailingModel(), retry_failed=True)
    assert result["failed"], "模型失败时节必须进入失败清单"
    final = chapter.content
    markers = outline_heading_markers(workflow["technical_outline"])
    sec2_body = section_body(final, "2", "保障措施", markers)
    assert sec2_body == para, "失败节旧正文必须逐字节保留，去重严禁改写"
    assert "相关机制见" not in sec2_body
    sec1_body = section_body(final, "1", "服务机制", markers)
    assert sec1_body == para, "未选中的第 1 节同样逐字节不变"

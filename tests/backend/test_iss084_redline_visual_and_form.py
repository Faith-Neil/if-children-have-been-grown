# 为什么有这个文件：锁定 ISSUE-084 PR-4 红线台评分目视与形式合规聚合契约。
# 它解决什么问题：评分要素缺失/埋没按小节聚合，承诺函、偏离表、内部节号断链与签章封装只给高信噪比根因组，绝不逐行刷屏。

from icg.domain.redline_board import build_redline_board


def _groups(board, category, root):
    return [group for group in board["categories"][category]["groups"] if group["root_cause_code"] == root]


def test_scoring_phrase_missing_and_visual_buried_aggregate_by_section():
    workflow = {
        "requirements": {},
        "response_tasks": {},
        "tender_digest": {"scoring": [{
            "id": "S-01", "item": "运维服务方案", "volume": "technical", "response_mode": "narrative",
            "required_phrases": ["监控告警体系", "容灾切换演练"],
        }]},
    }
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 2, "number": "1.1", "title": "运维服务方案", "scoring_item_id": "S-01"},
    ]}
    filler = "实施过程按职责分工推进。" * 18
    content = "1.1 运维服务方案\n本节首先说明服务组织与实施边界。\n" + filler + "\n后续补充说明监控告警体系。\n"

    board = build_redline_board(workflow, outline, content)

    missing = _groups(board, "technical_redline", "scoring_phrase_missing")
    assert len(missing) == 1
    assert missing[0]["count"] == 1
    assert missing[0]["section"] == "1.1"
    assert missing[0]["quote"] == "容灾切换演练"
    assert missing[0]["action"]["kind"] == "jump_section"

    buried = _groups(board, "manual_completion", "scoring_visual_buried")
    assert len(buried) == 1
    assert buried[0]["count"] == 1
    assert buried[0]["quote"] == "监控告警体系"
    assert "首段前 160 字" in buried[0]["items"][0]["detail"]


def test_structured_table_keeps_scoring_visual_check_while_letter_is_form_only():
    workflow = {
        "requirements": {}, "response_tasks": {},
        "tender_digest": {"scoring": [
            {"id": "S-01", "volume": "technical", "response_mode": "hybrid", "required_phrases": ["监控告警体系"]},
            {"id": "S-02", "volume": "technical", "response_mode": "narrative", "required_phrases": ["应急保障机制"]},
        ]},
    }
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 2, "number": "1.1", "title": "监控矩阵", "scoring_item_id": "S-01", "rendering_genre": "structured_table"},
        {"level": 2, "number": "1.2", "title": "服务承诺函", "scoring_item_id": "S-02", "rendering_genre": "commitment_letter"},
    ]}
    content = "1.1 监控矩阵\n| 要素 | 实施安排 |\n| --- | --- |\n| 例行巡检 | 按台账执行 |\n1.2 服务承诺函\n致：采购人\n我公司承诺按合同履约。\n"

    board = build_redline_board(workflow, outline, content)

    missing = _groups(board, "technical_redline", "scoring_phrase_missing")
    assert [group["section"] for group in missing] == ["1.1"]
    assert missing[0]["quote"] == "监控告警体系"


def test_scoring_required_phrase_visible_in_any_anchor_is_not_buried():
    cases = [
        ("title", "监控告警体系方案", "本节先写总体安排。\n后续补充实施细节。\n"),
        ("subheading", "运维服务方案", "1.1.1 监控告警体系实施方案\n本节先写总体安排。\n"),
        ("first160", "运维服务方案", "**监控告警体系**作为核心能力，本节说明监测、告警与闭环处置。\n"),
        ("top_table", "运维服务方案", "| 要素 | 实施安排 |\n| --- | --- |\n| 监控告警体系 | 统一监测与闭环处置 |\n"),
    ]
    for name, title, body in cases:
        workflow = {
            "requirements": {}, "response_tasks": {},
            "tender_digest": {"scoring": [{
                "id": "S-01", "volume": "technical", "response_mode": "narrative", "required_phrases": ["监控告警体系"],
            }]},
        }
        outline = {"chapter_id": "ch-tech", "headings": [
            {"level": 2, "number": "1.1", "title": title, "scoring_item_id": "S-01"},
        ]}
        content = f"1.1 {title}\n{body}"
        board = build_redline_board(workflow, outline, content)
        assert _groups(board, "technical_redline", "scoring_phrase_missing") == [], name
        assert _groups(board, "manual_completion", "scoring_visual_buried") == [], name


def test_scoring_sub_item_hyphen_id_matches_digest_group():
    workflow = {
        "requirements": {}, "response_tasks": {},
        "tender_digest": {"scoring": [{
            "id": "S-01", "volume": "technical", "response_mode": "narrative",
            "sub_items": [{"sub_id": "1", "title": "监控告警体系", "criteria": "具备监控告警体系"}],
        }]},
    }
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 2, "number": "1.1", "title": "运维服务方案", "scoring_item_id": "S-01-1"},
    ]}
    board = build_redline_board(workflow, outline, "1.1 运维服务方案\n本节仅说明服务组织。\n")
    missing = _groups(board, "technical_redline", "scoring_phrase_missing")
    assert len(missing) == 1
    assert missing[0]["quote"] == "监控告警体系"


def test_heading_required_phrases_are_read_when_digest_row_is_unavailable():
    workflow = {"requirements": {}, "response_tasks": {}, "tender_digest": {"scoring": []}}
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 2, "number": "1.1", "title": "运维服务方案", "scoring_item_id": "S-01.1", "required_phrases": ["监控告警体系"]},
    ]}
    board = build_redline_board(workflow, outline, "1.1 运维服务方案\n本节仅说明服务组织。\n")
    missing = _groups(board, "technical_redline", "scoring_phrase_missing")
    assert len(missing) == 1
    assert missing[0]["quote"] == "监控告警体系"


def test_legacy_scoring_criteria_derives_basic_required_phrases():
    workflow = {
        "requirements": {}, "response_tasks": {},
        "tender_digest": {"scoring": [{
            "id": "S-01", "volume": "technical", "response_mode": "narrative",
            "criteria": "围绕系统架构高可用设计、容灾切换演练及监控告警体系进行评审：（1）监控体系（2分）：具备监控体系。",
        }]},
    }
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 2, "number": "1.1", "title": "运维服务方案", "scoring_item_id": "S-01"},
    ]}
    board = build_redline_board(workflow, outline, "1.1 运维服务方案\n本节仅说明服务组织。\n")
    missing = _groups(board, "technical_redline", "scoring_phrase_missing")
    assert len(missing) == 1
    assert missing[0]["count"] == 3
    assert {item["quote"] for item in missing[0]["items"]} == {"系统架构高可用设计", "容灾切换演练", "监控告警体系"}


def test_commitment_letter_four_elements_are_one_section_group():
    form = {
        "template_id": "form-letter", "genre": "commitment_letter", "title": "服务承诺函",
        "salutation": "致：{client_name}", "closing_phrase": "特此承诺。",
        "signature_block": ["投标人（盖章）", "法定代表人或授权代表（签字）", "日期"],
    }
    workflow = {"requirements": {}, "response_tasks": {}, "form_requirements": [form]}
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 1, "number": "1", "title": "服务承诺函", "rendering_genre": "commitment_letter", "form_template_id": "form-letter"},
        {"level": 1, "number": "2", "title": "完整承诺函", "rendering_genre": "commitment_letter", "form_template_id": "form-letter"},
    ]}
    valid = "\n".join([
        "2 完整承诺函",
        "致：采购人",
        "一、我公司承诺按照招标要求完成服务。",
        "特此承诺。",
        "投标人（盖章）：",
        "法定代表人或授权代表（签字）：",
        "日期：",
    ])
    content = "1 服务承诺函\n本节为承诺内容。\n\n" + valid + "\n"

    board = build_redline_board(workflow, outline, content)

    groups = _groups(board, "technical_redline", "form_compliance_invalid")
    letter_group = next(group for group in groups if group["fact_key"] == "form.form-letter" and group["section"] == "1")
    assert letter_group["count"] == 5
    assert {item["quote"] for item in letter_group["items"]} == {"称呼", "承诺正文", "承诺分条", "特此承诺结语", "签署盖章栏"}
    assert not any(group["section"] == "2" for group in groups if group["fact_key"] == "form.form-letter")


def test_deviation_table_column_enum_and_negative_deviation_are_aggregated():
    form = {
        "template_id": "form-deviation", "genre": "deviation_table", "title": "技术偏离表",
        "columns": [
            {"raw_header": "序号", "semantic_role": "seq", "required": True},
            {"raw_header": "招标要求", "semantic_role": "tender_req", "required": True},
            {"raw_header": "投标响应", "semantic_role": "bid_response", "required": True},
            {"raw_header": "偏离状态", "semantic_role": "deviation_status", "required": True},
        ],
        "fill_rules": {"comply_label": "无偏离", "exceed_label": "正偏离", "deviate_label": "负偏离"},
    }
    workflow = {"requirements": {}, "response_tasks": {}, "form_requirements": [form]}
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 1, "number": "2", "title": "技术偏离表", "rendering_genre": "deviation_table", "form_template_id": "form-deviation"},
    ]}
    content = """2 技术偏离表
| 序号 | 招标要求 | 偏离状态 |
| --- | --- | --- |
| 1 | 提供服务 | 基本满足 |
| 2 | 提供巡检 | 负偏离 |
| 3 | 只有两列 |
"""

    board = build_redline_board(workflow, outline, content)

    groups = _groups(board, "technical_redline", "form_compliance_invalid")
    assert len(groups) == 1
    details = [item["detail"] for item in groups[0]["items"]]
    assert any("缺少必需语义列" in item and "bid_response" in item for item in details)
    assert any("列数 2 与表头列数 3" in item for item in details)
    assert any("基本满足" in item and "超出模板枚举" in item for item in details)
    assert any("登记为负偏离" in item for item in details)


def test_valid_deviation_table_has_no_form_compliance_group():
    form = {
        "template_id": "form-deviation", "genre": "deviation_table", "title": "技术偏离表",
        "columns": [
            {"raw_header": "序号", "semantic_role": "seq", "required": True},
            {"raw_header": "招标要求", "semantic_role": "tender_req", "required": True},
            {"raw_header": "投标响应", "semantic_role": "bid_response", "required": True},
            {"raw_header": "偏离状态", "semantic_role": "deviation_status", "required": True},
        ],
        "fill_rules": {"comply_label": "无偏离", "exceed_label": "正偏离", "deviate_label": "负偏离"},
    }
    workflow = {"requirements": {}, "response_tasks": {}, "form_requirements": [form]}
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 1, "number": "2", "title": "技术偏离表", "rendering_genre": "deviation_table", "form_template_id": "form-deviation"},
    ]}
    content = """2 技术偏离表
| 序号 | 招标要求 | 投标响应 | 偏离状态 |
| --- | --- | --- | --- |
| 1 | 提供服务 | 完全满足 | 无偏离 |
"""
    board = build_redline_board(workflow, outline, content)
    assert _groups(board, "technical_redline", "form_compliance_invalid") == []


def test_broken_internal_section_ref_is_grouped_and_external_ref_is_exempt():
    workflow = {"requirements": {}, "response_tasks": {}}
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 1, "number": "1", "title": "实施方案", "task_id": "task-impl"},
    ]}
    content = "1 实施方案\n相关机制详见第 9.9 节。\n招标文件第 8.8 节另有外部引用。\n"

    board = build_redline_board(workflow, outline, content)

    groups = _groups(board, "technical_redline", "form_compliance_invalid")
    assert len(groups) == 1
    assert groups[0]["fact_key"] == "form.internal_section_ref"
    assert groups[0]["count"] == 1
    assert groups[0]["items"][0]["quote"] == "第 9.9 节"
    assert "第 9.9 节" in groups[0]["items"][0]["detail"]
    assert "8.8" not in groups[0]["items"][0]["detail"]


def test_preamble_broken_internal_ref_has_actionable_preamble_target():
    workflow = {"requirements": {}, "response_tasks": {}}
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 1, "number": "1", "title": "实施方案", "task_id": "task-impl"},
    ]}
    content = "本卷导语说明总体响应路径，详细流程见第 4 节。\n\n1 实施方案\n本节说明实施安排。\n"

    board = build_redline_board(workflow, outline, content)

    groups = _groups(board, "technical_redline", "form_compliance_invalid")
    assert len(groups) == 1
    assert groups[0]["action"]["target"] == "document:preamble"
    assert groups[0]["action"]["label"] == "跳到卷首导语处理"
    assert groups[0]["sections"][0]["key"] == "document:preamble"
    assert groups[0]["sections"][0]["title"] == "卷首导语"


def test_form_seal_packaging_is_exactly_one_volume_level_reminder():
    workflow = {
        "requirements": {}, "response_tasks": {},
        "form_requirements": [
            {"template_id": "form-seal", "genre": "signature_seal", "title": "签章要求", "seal_rule": {"every_page_seal": True, "paging_seal": True}},
            {"template_id": "form-sign", "genre": "signature_seal", "title": "签署份数", "seal_rule": {"official_seal": True, "legal_rep_sign": True, "copies": ["正本1份", "副本2份"]}},
            {"template_id": "form-notary", "genre": "formal_deliverable", "title": "证明材料", "body_mandates": ["须提供公证原件备查"]},
            {"template_id": "form-business", "genre": "commitment_letter", "title": "商务承诺函", "target_volume": "business", "placement": "business_volume"},
        ],
    }
    outline = {"chapter_id": "ch-tech", "headings": [
        {"level": 1, "number": "1", "title": "实施方案", "task_id": "task-impl"},
    ]}
    board = build_redline_board(workflow, outline, "1 实施方案\n本节说明实施安排。\n")

    groups = _groups(board, "manual_completion", "form_seal_packaging")
    assert len(groups) == 1
    assert groups[0]["count"] == 1
    assert groups[0]["section"] == ""
    detail = groups[0]["items"][0]["detail"]
    assert "逐页盖章" in detail and "骑缝章" in detail
    assert "公章或鲜章" in detail and "正副本份数" in detail
    assert "公证或原件核验" in detail or "商务卷或线下递交必交文件" in detail

# 为什么有这个文件：ISSUE-084 PR-1（BE-ISS084-T01）形式要求与格式模板语义提取的定向验收。
# 它解决什么问题：锁定列语义角色分类、零表名依赖的 deviation_table/structured_form/commitment_letter
# 拓扑识别、签署盖章/电子版/第三方交付提取、三源合一合并幂等与 LLM 精修/确定性兜底行为。
# 全部样本合成虚构，跨 IT/医疗/工程/制造/政务通用结构，严禁真实客户专名。

from __future__ import annotations

import json
import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.form_template_extract import (
    classify_column_role,
    classify_table_columns,
    detect_letter_structure,
    extract_form_requirements,
    extract_seal_rule,
    extract_electronic_spec,
    merge_form_requirements,
    table_is_deviation,
    table_is_structured_form,
)


# ---------------------------------------------------------------- 列语义角色分类器
class TestClassifyColumnRole:
    @pytest.mark.parametrize("header,role", [
        ("序号", "seq"),
        ("条款号", "clause_no"),
        ("章节号", "clause_no"),
        ("招标技术要求", "tender_req"),
        ("采购需求", "tender_req"),
        ("技术规格", "tender_req"),
        ("招标条款号", "clause_no"),  # 复合词按特异性优先：条款号压过招标
        ("投标响应", "bid_response"),
        ("响应内容", "bid_response"),
        ("投标参数", "bid_response"),  # 投标压过参数
        ("实现方式", "bid_response"),
        ("偏离情况", "deviation_status"),
        ("偏离程度", "deviation_status"),
        ("响应情况", "deviation_status"),  # 响应情况是偏离枚举列，不是投标响应内容列
        ("是否满足", "deviation_status"),
        ("偏离说明", "deviation_status"),  # 偏离压过说明
        ("对应页码", "section_page_ref"),
        ("所在章节", "section_page_ref"),
        ("证明文件位置", "section_page_ref"),
        ("备注", "remark"),
        ("设备名称", "custom"),
        ("品牌型号", "custom"),
    ])
    def test_role_mapping(self, header, role):
        assert classify_column_role(header) == role

    def test_compound_headers_land_in_valid_roles(self):
        columns = classify_table_columns(["序号", "原条号", "招标参数", "投标规格", "偏离", "页码", "备注"])
        assert [c["semantic_role"] for c in columns] == [
            "seq", "clause_no", "tender_req", "bid_response", "deviation_status", "section_page_ref", "remark",
        ]


# ---------------------------------------------------------------- deviation/structured 拓扑判定（零表名依赖）
class TestTableGenreJudgment:
    def test_deviation_table_regardless_of_table_name(self):
        # 同一张表叫《应答表》《附件五》还是无标题，角色判定一致。
        columns = classify_table_columns(["序号", "条款号", "招标技术要求", "投标响应", "偏离情况"])
        assert table_is_deviation(columns) is True

    def test_deviation_via_notes_rule(self):
        # 列头不含偏离词，但表注含正负偏离/逐条响应填写规则同样成立。
        columns = classify_table_columns(["序号", "条款号", "招标技术要求", "投标响应"])
        assert table_is_deviation(columns, "注：逐条响应填写，正偏离请注明。") is True

    def test_not_deviation_without_response_column(self):
        columns = classify_table_columns(["序号", "招标技术要求", "偏离情况"])
        assert table_is_deviation(columns) is False

    def test_structured_form_two_business_columns(self):
        columns = classify_table_columns(["序号", "设备名称", "品牌型号", "数量"])
        assert table_is_structured_form(columns) is True
        assert table_is_deviation(columns) is False

    def test_structured_form_rejected_when_deviation_present(self):
        columns = classify_table_columns(["序号", "招标要求", "投标响应", "偏离情况"])
        assert table_is_structured_form(columns) is False


# ---------------------------------------------------------------- 信函四要素拓扑
class TestDetectLetterStructure:
    LETTER = """承诺函
致：采购人
我方郑重承诺，所投产品均为原厂全新正品。
我方保证在质保期内提供免费上门服务。
特此承诺。
投标人：（盖章）
日期：年 月 日
"""

    def test_full_letter_four_elements(self):
        structure = detect_letter_structure(self.LETTER)
        assert structure["is_letter"] is True
        assert structure["hits"] >= 2
        assert structure["salutation"].startswith("致")
        assert structure["closing_phrase"].startswith("特此承诺")
        assert structure["body_mandates"]
        assert any("承诺" in mandate or "保证" in mandate for mandate in structure["body_mandates"])
        assert structure["signature_block"]

    def test_two_elements_suffice(self):
        structure = detect_letter_structure("我方承诺所供设备为正品。\n特此承诺。")
        assert structure["is_letter"] is True

    def test_plain_paragraph_not_letter(self):
        structure = detect_letter_structure("本项目要求提供三年质保服务，期间定期巡检。")
        assert structure["is_letter"] is False

    def test_delegation_letter_flagged(self):
        structure = detect_letter_structure("授权委托书\n致：采购人\n我司委托某某为本项目授权代表，特此声明。\n投标人：（盖章）")
        assert structure["delegation_letter"] is True


# ---------------------------------------------------------------- 签署/电子版提取器
class TestSealAndElectronicExtractors:
    def test_seal_rule_full(self):
        text = "投标文件正本一份，副本三份，须密封装订并加盖骑缝章。法定代表人或授权代表签字并加盖公章，每页均须加盖公章。"
        rule = extract_seal_rule(text)
        assert rule["every_page_seal"] is True
        assert rule["paging_seal"] is True
        assert rule["official_seal"] is True
        assert rule["legal_rep_sign"] is True
        assert rule.get("copies")

    def test_seal_rule_empty_for_plain_text(self):
        assert extract_seal_rule("系统应支持7×24小时不间断运行。") == {}

    def test_electronic_spec_media_formats_consistency(self):
        text = "随纸质文件提交电子版U盘一份，含PDF签章扫描件与Word可编辑版，内容与纸质版保持一致。"
        spec = extract_electronic_spec(text)
        assert spec["media"]
        assert any(fmt.upper() == "PDF" for fmt in spec["formats"])
        assert spec["consistency"] is True

    def test_electronic_spec_empty_for_plain_text(self):
        assert extract_electronic_spec("设备须两年质保。") == {}


# ---------------------------------------------------------------- 端到端三源提取
ZONE_PAGES = [
    """第一章 投标人须知
投标文件正本一份，副本三份，须密封装订并加盖骑缝章。
法定代表人或授权代表签字并加盖公章，每页均须加盖公章。
随纸质文件提交电子版U盘一份，含PDF签章扫描件与Word可编辑版，内容与纸质版保持一致。
""",
    """第六章 投标文件格式
技术要求应答表
| 序号 | 条款号 | 招标技术要求 | 投标响应 | 偏离情况 | 对应页码 |
| --- | --- | --- | --- | --- | --- |
| 1 | 3.2 | 服务器配置要求 | 完全满足 | 无偏离 | 第5页 |
注：逐条填写全部条款，无偏离填无偏离，正偏离填正偏离，负偏离填负偏离。

附件五
| 序号 | 采购需求条款 | 应答说明 | 偏离程度 |
| --- | --- | --- | --- |
| 1 | 付款方式 | 接受 | 无偏离 |
注：仅填写存在偏离的条款。

服务承诺函
致：采购人
我方郑重承诺，所投产品均为原厂全新正品。
我方保证在质保期内提供免费上门服务。
特此承诺。
投标人：（盖章）
日期：年 月 日

供货清单
| 序号 | 设备名称 | 品牌型号 | 数量 | 单价 |
| --- | --- | --- | --- | --- |
""",
    """第七章 评标办法
评标采用综合评分法。
""",
]


class TestExtractFormRequirementsEndToEnd:
    def test_zone_tables_detected_without_name_dependency(self):
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        deviations = [item for item in result["items"] if item["genre"] == "deviation_table"]
        assert len(deviations) == 2, "《技术要求应答表》与无意义表名《附件五》都必须按列拓扑识别"
        titles = {item["title"] for item in deviations}
        assert "技术要求应答表" in titles and "附件五" in titles

    def test_column_roles_populated(self):
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        deviation = next(item for item in result["items"] if item["title"] == "技术要求应答表")
        roles = [column["semantic_role"] for column in deviation["columns"]]
        assert roles == ["seq", "clause_no", "tender_req", "bid_response", "deviation_status", "section_page_ref"]

    def test_fill_rules_scope_modes(self):
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        full = next(item for item in result["items"] if item["title"] == "技术要求应答表")
        partial = next(item for item in result["items"] if item["title"] == "附件五")
        assert full["fill_rules"].get("scope_mode") == "all"
        assert partial["fill_rules"].get("scope_mode") == "deviations_only"
        assert full["fill_rules"].get("comply_label") == "无偏离"
        assert full["fill_rules"].get("exceed_label") == "正偏离"
        assert full["fill_rules"].get("deviate_label") == "负偏离"

    def test_commitment_letter_extracted_with_mandates(self):
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        letters = [item for item in result["items"] if item["genre"] == "commitment_letter"]
        assert letters
        letter = letters[0]
        assert letter["salutation"].startswith("致")
        assert letter["closing_phrase"].startswith("特此承诺")
        assert len(letter["body_mandates"]) >= 2
        assert letter["signature_block"]

    def test_structured_form_detected(self):
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        forms = [item for item in result["items"] if item["genre"] == "structured_form"]
        assert any(item["title"] == "供货清单" for item in forms)

    def test_body_instructions_seal_and_electronic(self):
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        seal = [item for item in result["items"] if item["genre"] == "signature_seal"]
        electronic = [item for item in result["items"] if item["genre"] == "electronic_file"]
        assert seal and seal[0]["seal_rule"].get("paging_seal") is True
        assert seal[0]["seal_rule"].get("every_page_seal") is True
        assert electronic and electronic[0]["electronic_spec"].get("consistency") is True
        assert seal[0]["placement"] == "packaging_check"

    def test_deterministic_fallback_audit_without_model(self):
        result = extract_form_requirements(ZONE_PAGES, "file-x", model=None)
        audit = result["audit"]
        assert audit["items"] == len(result["items"])
        assert audit["model"] in {"no local model", "skipped_empty"}
        assert audit["zone_blocks"] >= 1
        # 审计字段齐备，绝不吞错。
        assert "model_error" in audit

    def test_formal_deliverable_from_body_instruction(self):
        pages = [
            "第三章 项目需求\n3.1 投标人须提供国家认可的第三方检测机构出具的检测报告。\n3.2 系统须稳定运行。\n",
        ]
        result = extract_form_requirements(pages, "file-y")
        deliverables = [item for item in result["items"] if item["genre"] == "formal_deliverable"]
        assert deliverables
        assert "检测报告" in str(deliverables[0].get("fill_rules", {}).get("deliverable_object") or deliverables[0].get("title") or "")


# ---------------------------------------------------------------- 幂等合并与评分备注桥接
class TestMergeAndBridge:
    def test_merge_idempotent_across_reparse(self):
        workflow: dict = {}
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        first = merge_form_requirements(workflow, result["items"])
        total_once = first["total"]
        again = merge_form_requirements(workflow, extract_form_requirements(ZONE_PAGES, "file-x")["items"])
        assert again["total"] == total_once, "template_id 内容寻址，重解析不得重复注册"
        assert again["added"] == 0

    def test_sync_scoring_remark_forms_registers_letter(self):
        from icg.domain.form_template_extract import sync_scoring_remark_forms

        class _Clause:
            page = 3
            extra = {
                "score_item": "运维服务方案",
                "remarks_constraints": [
                    {"kind": "commitment_letter", "object": "承诺函", "text": "须提供运维服务承诺函，否则不得分", "zero_score_if_missing": True},
                ],
            }

        workflow: dict = {}
        stats = sync_scoring_remark_forms(workflow, [_Clause()], "file-z")
        assert stats["scoring_remark_items"] == 1
        forms = workflow.get("form_requirements") or []
        assert len(forms) == 1
        assert forms[0]["genre"] == "commitment_letter"
        assert forms[0]["origin"] == "scoring_remark"
        assert forms[0]["linked_scoring_ids"] == []  # S 编号由 digest 建成后回填
        assert "运维服务方案" in (forms[0].get("_linked_scoring_keys") or [])

    def test_link_scoring_form_ids_backfills_digest_ids(self):
        from icg.domain.form_template_extract import link_scoring_form_ids, sync_scoring_remark_forms

        class _Clause:
            page = 3
            extra = {
                "score_item": "运维服务方案",
                "remarks_constraints": [
                    {"kind": "commitment_letter", "object": "承诺函", "text": "须提供承诺函，否则不得分"},
                ],
            }

        workflow: dict = {}
        sync_scoring_remark_forms(workflow, [_Clause()], "file-z")
        workflow["tender_digest"] = {"scoring": [{"id": "S-01", "item": "运维服务方案"}]}
        linked = link_scoring_form_ids(workflow)
        assert linked == 1
        assert workflow["form_requirements"][0]["linked_scoring_ids"] == ["S-01"]


# ---------------------------------------------------------------- LLM 轻量精修
class _FakeModel:
    is_real_model = True
    is_local = True
    base_url = ""
    last_finish_reason = "stop"

    def __init__(self, reply: str):
        self.reply = reply
        self.calls = 0

    def suggest(self, system: str, user: str, **_kwargs) -> str:
        self.calls += 1
        return self.reply


class TestModelRefinement:
    def test_valid_json_refinement_adjusts_volume_and_roles(self):
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        target = next(item for item in result["items"] if item["genre"] == "deviation_table")
        reply = json.dumps({"forms": [{
            "template_id": target["template_id"], "genre": "deviation_table", "target_volume": "both",
            "columns": [{"raw_header": "偏离情况", "semantic_role": "deviation_status"}],
            "fill_rules": {"comply_label": "无偏离", "scope_mode": "all"},
        }]}, ensure_ascii=False)
        model = _FakeModel(reply)
        refined = extract_form_requirements(ZONE_PAGES, "file-x", model=model)
        assert model.calls == 1, "单次轻量调用，严禁逐模板循环调模型"
        same = next(item for item in refined["items"] if item["template_id"] == target["template_id"])
        assert same["target_volume"] == "both"
        assert refined["audit"]["model"] == "ok"

    def test_invalid_json_falls_back_to_deterministic_with_audit(self):
        model = _FakeModel("这不是JSON")
        refined = extract_form_requirements(ZONE_PAGES, "file-x", model=model)
        assert refined["items"], "模型输出不可解析时确定性结果原样保留"
        assert refined["audit"]["model"] == "error"
        assert refined["audit"]["model_error"]

    def test_model_exception_recorded_not_swallowed(self):
        class _Boom(_FakeModel):
            def suggest(self, system, user, **_kwargs):
                raise TimeoutError("read timeout")

        refined = extract_form_requirements(ZONE_PAGES, "file-x", model=_Boom(""))
        assert refined["items"]
        assert refined["audit"]["model"] == "error"
        assert "TimeoutError" in refined["audit"]["model_error"]

    def test_model_cannot_invent_new_templates(self):
        reply = json.dumps({"forms": [{
            "template_id": "form-不存在的模板", "genre": "deviation_table", "target_volume": "business",
        }]}, ensure_ascii=False)
        model = _FakeModel(reply)
        refined = extract_form_requirements(ZONE_PAGES, "file-x", model=model)
        ids = {item["template_id"] for item in refined["items"]}
        assert "form-不存在的模板" not in ids, "精修只修正既有候选，严禁新增模板"


# ---------------------------------------------------------------- 格式区隔离不污染
class TestFormatZoneIsolation:
    def test_zone_extraction_does_not_touch_masking(self):
        # 形式提取是分流复用 format_zone_offsets；技术矩阵/事实表的格式区屏蔽口径不变。
        from icg.domain.technical_clause_extract import mask_format_zones
        masked = mask_format_zones(ZONE_PAGES)
        assert "服务器配置要求" not in masked[1], "格式区样表值仍被屏蔽，形式提取不污染技术矩阵"
        result = extract_form_requirements(ZONE_PAGES, "file-x")
        assert any(item["genre"] == "deviation_table" for item in result["items"])


# ---------------------------------------------------------------- PR-1 封板回归（Devin Review 缺陷 4/6/7）
class TestBoardingRegressions:
    # ---- 封板 4：形式库按来源文件存储，随有效文件重建
    def test_per_file_store_rebuilds_active_library_on_supersession(self):
        from icg.domain.form_template_extract import rebuild_form_requirements, store_file_form_items
        workflow = {"files": {"old": {"id": "old"}, "new": {"id": "new"}}}
        old_deviation = {
            "template_id": "form-devshare", "genre": "deviation_table", "title": "技术偏离表",
            "fill_rules": {"scope_mode": "deviations_only"}, "columns": [],
            "source_ref": {"file_id": "old", "page": 1, "quote": ""},
        }
        old_only = {
            "template_id": "form-oldonly", "genre": "structured_form", "title": "旧版独有样表",
            "fill_rules": {}, "columns": [],
            "source_ref": {"file_id": "old", "page": 2, "quote": ""},
        }
        store_file_form_items(workflow, "old", [dict(old_deviation), dict(old_only)])
        assert sorted(item["template_id"] for item in workflow["form_requirements"]) == ["form-devshare", "form-oldonly"]
        # 新版替代：同模板填写规则升级为全量必答，且不再包含旧版独有模板
        new_deviation = dict(old_deviation)
        new_deviation["fill_rules"] = {"scope_mode": "all"}
        new_deviation["source_ref"] = {"file_id": "new", "page": 1, "quote": ""}
        store_file_form_items(workflow, "new", [new_deviation])
        workflow["files"]["old"]["superseded_by"] = "new"
        rebuild_form_requirements(workflow)
        active = workflow["form_requirements"]
        assert sorted(item["template_id"] for item in active) == ["form-devshare"], \
            "旧版废止后其独有模板必须同步退出活跃形式库"
        shared = next(item for item in active if item["template_id"] == "form-devshare")
        assert shared["fill_rules"].get("scope_mode") == "all", "同模板被新版更新规则时以新版为准"

    def test_reparse_replaces_file_bucket(self):
        from icg.domain.form_template_extract import store_file_form_items
        workflow = {"files": {"main": {"id": "main"}}}
        first = {"template_id": "form-aaa001", "genre": "structured_form", "title": "样表甲",
                 "fill_rules": {}, "columns": [], "source_ref": {"file_id": "main", "page": 1, "quote": ""}}
        store_file_form_items(workflow, "main", [dict(first)])
        assert any(item["template_id"] == "form-aaa001" for item in workflow["form_requirements"])
        # 重解析同一文件：旧桶整桶替换，不再出现的模板不残留
        second = {"template_id": "form-bbb002", "genre": "structured_form", "title": "样表乙",
                  "fill_rules": {}, "columns": [], "source_ref": {"file_id": "main", "page": 1, "quote": ""}}
        store_file_form_items(workflow, "main", [dict(second)])
        active_ids = sorted(item["template_id"] for item in workflow["form_requirements"])
        assert active_ids == ["form-bbb002"]

    # ---- 封板 6：同类型不同报告独立成项，同一报告重复提及去重
    def test_distinct_report_subjects_stay_separate_same_report_dedupes(self):
        pages = ["投标人须提供性能测试报告作为技术佐证。\n投标人应出具可靠性测试报告。\n需提供性能测试报告，否则扣分。"]
        result = extract_form_requirements(pages, "f-d6")
        deliverables = [item for item in result["items"] if item["genre"] == "formal_deliverable"]
        subjects = sorted(str(item.get("title") or "") for item in deliverables)
        assert "性能测试报告" in subjects
        assert "可靠性测试报告" in subjects
        performance = [item for item in deliverables if item.get("title") == "性能测试报告"]
        assert len(performance) == 1, "同一报告两处不同措辞提及必须去重为一条"

    # ---- 封板 7：多封信函连续扫描不提前终止
    def test_multi_letter_scan_skips_delegation_and_registers_commitment(self):
        page = """投标文件格式

法定代表人授权书
致：采购人
我方授权张三代表本公司签署投标文件。特此委托。
投标人盖章：日期

交付承诺函
致：采购人
我方承诺中标后三十日内完成交付并验收合格。
特此承诺。
投标人（盖章）：法定代表人签字：日期
"""
        result = extract_form_requirements([page], "f-d7")
        letters = [item for item in result["items"] if item["genre"] == "commitment_letter"]
        titles = [str(item.get("title") or "") for item in letters]
        assert any("交付承诺函" in title for title in titles), \
            "授权书命中排除项后扫描不得终止，后续交付承诺函必须登记"
        assert not any("授权" in title for title in titles), "授权委托书类行政文书不作为承诺函模板登记"

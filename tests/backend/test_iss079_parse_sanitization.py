# 为什么有这个文件：ISSUE-079 Commit 1 解析净化、客观项过滤、外单位防穿透的通用合成回归。
# 它解决什么问题：用跨行业合成样本锁定廉政/程序条款分流、SLA 残句误杀修复、
# 样表区占位拦截、规则侧评分过滤与匿名喂料脱敏行为，防止真实招标缺陷回归。
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.technical_clause_cleaning import fragment_signals, non_tech_category, clean_technical_requirements
from icg.domain.technical_clause_extract import apply_technical_extract, format_zone_offsets, quote_in_format_zone
from icg.domain.technical_fact_prefill import extract_service_profile
from icg.domain.scoring_table import objective_or_price_item, normalize_scoring_rows, ScoringRow
from icg.domain.knowledge_anonymize import scrub_foreign_entities_and_dates, anonymize_selected


# ---------------------------------------------------------------- SLA 残句误杀修复
def test_sla_clauses_ending_in_hours_not_fragment():
    """以「X小时」收尾的完整 SLA 条款不得被 trailing_incomplete_word 误杀。"""
    assert fragment_signals("一般故障恢复时间不超过2小时") == []
    assert fragment_signals("严重故障解决时间不超过24小时") == []
    assert fragment_signals("故障响应时间不超过30分钟") == []


def test_dangling_time_word_still_fragment():
    """真正的「……时」残句仍必须识别为残句。"""
    signals = fragment_signals("当系统发生故障时")
    assert "trailing_incomplete_word" in signals
    signals = fragment_signals("乙方须提供7×24小时监控及")
    assert "trailing_incomplete_word" in signals  # 连词收尾仍是残句


# ---------------------------------------------------------------- 廉政/程序条款分流
def test_integrity_clauses_non_technical():
    samples = [
        "投标人不得向招标人工作人员送礼、宴请或提供娱乐消费",
        "乙方工作人员不得利用婚丧嫁娶等事宜收受甲方财物",
        "不得安排亲属参与本项目采购供应活动",
        "严禁任何形式的利益输送行为",
        "不得为甲方人员报销个人费用",
        "违反廉洁规定的移交纪检监察机关或报案处理",
        "双方签订廉政合同作为合同附件",
    ]
    for text in samples:
        assert non_tech_category(text) in ("integrity", "procedure"), text


def test_procedure_clauses_non_technical():
    samples = [
        "投标人经营范围须与营业执照登记范围相匹配",
        "通过国家企业信用信息公示系统查询投标人行政处罚记录",
        "本项目按总价包干方式结算",
        "委托代理人须持合法有效的法定代表人授权委托书",
        "澄清文件可在平台自行下载",
        "投标文件存在瑕疵的按评标办法处理",
    ]
    for text in samples:
        assert non_tech_category(text) in ("procedure", "qualification", "format"), text


def test_technical_clauses_not_misclassified():
    """真实技术服务义务不得被新规则误分流。"""
    samples = [
        "投标人须提供7×24小时故障响应服务",
        "乙方应建立数据库巡检制度，每日巡检并留存记录",
        "一般故障恢复时间不超过2小时",
    ]
    for text in samples:
        assert non_tech_category(text) == "", text


# ---------------------------------------------------------------- 格式/样表区拦截
def _sample_pages():
    return [
        "第一章 招标需求\n运维服务要求：提供7×24小时监控服务\n一般故障恢复时间不超过2小时",
        "第六章 投标文件格式\n投标函格式\n驻场人数：不少于3人\n故障响应时间：30分钟内响应",
        "项目经理须具备信息系统项目管理师或PMP证书\n拟投入人员配置表",
    ]


def test_format_zone_offsets_detected():
    pages = _sample_pages()
    offsets = format_zone_offsets(pages)
    assert offsets[0] == []
    assert offsets[1] == [(0, len(pages[1]))]
    assert offsets[2] == [(0, len(pages[2]))]  # 整页继承区域内


def test_sample_table_values_excluded_from_zone():
    pages = _sample_pages()
    offsets = format_zone_offsets(pages)
    assert quote_in_format_zone(pages, 2, "驻场人数：不少于3人", offsets)
    assert quote_in_format_zone(pages, 3, "项目经理须具备信息系统项目管理师或PMP证书", offsets)
    assert not quote_in_format_zone(pages, 1, "提供7×24小时监控服务", offsets)


def test_format_zone_not_triggered_by_inline_mention():
    pages = ["投标人须知：投标文件格式应符合第六章要求，否则按无效投标处理。\n评标办法另行规定。"]
    offsets = format_zone_offsets(pages)
    assert offsets[0] == []  # 行首不是格式附录标题，不开启区域


def test_toc_format_line_does_not_open_zone_and_real_sla_survives():
    """目录页含「第六章 投标文件格式…………64」不得提前开启样表区。"""
    pages = [
        "第一章 技术规范…………2\n第六章 投标文件格式…………64\n",
        "第一章 技术规范\n故障响应时间：30分钟内响应。\n提供7×24小时监控服务。",
        "第六章 投标文件格式\n样表故障响应时间：15分钟内响应。\n拟投入人员配置表",
    ]
    assert format_zone_offsets(pages)[0] == []
    assert format_zone_offsets(pages)[1] == []
    workflow = {"requirements": {}}
    apply_technical_extract(workflow, "file-toc", pages, set(), model=None)
    blob = "\n".join(
        f"{row.get('text') or ''}\n{(row.get('source') or {}).get('quote') or ''}"
        for row in workflow["requirements"].values()
    )
    assert "30分钟内响应" in blob
    assert "15分钟内响应" not in blob


def test_same_page_zone_close_preserves_later_requirement_and_fact_prefill():
    """同页样表区中段关闭后，后续「第七章 技术需求」正文必须完整保留。"""
    page = (
        "第六章 投标文件格式\n"
        "样表故障响应时间：15分钟内响应。\n"
        "第七章 技术需求\n"
        "重大故障4小时内恢复服务。"
    )
    pages = [page, "一般故障30分钟内响应。"]
    offsets = format_zone_offsets(pages)
    end_at = page.index("第七章 技术需求")
    assert offsets[0] == [(0, end_at)]
    assert quote_in_format_zone(pages, 1, "样表故障响应时间：15分钟内响应", offsets)
    assert not quote_in_format_zone(pages, 1, "重大故障4小时内恢复服务", offsets)
    workflow = {"requirements": {}}
    apply_technical_extract(workflow, "file-close", pages, set(), model=None)
    blob = "\n".join(
        f"{row.get('text') or ''}\n{(row.get('source') or {}).get('quote') or ''}"
        for row in workflow["requirements"].values()
    )
    assert "4小时内恢复" in blob
    assert "15分钟内响应" not in blob
    profile = extract_service_profile({
        "files": {"file-close": {"id": "file-close", "file_role": "tender", "pages": [{"text": item} for item in pages]}}
    })
    profile_blob = "\n".join([profile.get("sla_response") or ""] + list(profile.get("sla_sentences") or []))
    assert "4小时内恢复" in profile_blob
    assert "15分钟内响应" not in profile_blob


def test_same_page_multiple_format_zones_do_not_leak_into_following_pages():
    """同一页允许多次开闭；区间全部关闭后，后续页不再错误维持样表状态。"""
    page = (
        "第六章 投标文件格式\n"
        "样表巡检频次：每日1次。\n"
        "第七章 技术需求\n"
        "重大故障4小时内恢复服务。\n"
        "第八章 投标文件格式\n"
        "样表备份频次：每小时1次。\n"
        "第九章 技术需求\n"
        "每周开展一次备份恢复演练。"
    )
    pages = [page, "提供每日巡检服务。"]
    offsets = format_zone_offsets(pages)
    assert len(offsets[0]) == 2
    assert offsets[1] == []
    assert quote_in_format_zone(pages, 1, "样表巡检频次：每日1次", offsets)
    assert quote_in_format_zone(pages, 1, "样表备份频次：每小时1次", offsets)
    assert not quote_in_format_zone(pages, 1, "重大故障4小时内恢复服务", offsets)
    assert not quote_in_format_zone(pages, 1, "每周开展一次备份恢复演练", offsets)
    assert not quote_in_format_zone(pages, 2, "提供每日巡检服务", offsets)


def test_mixed_procedure_technical_obligation_not_swallowed():
    """含独立故障恢复义务的混合条款保留技术侧；纯总价包干仍为非技术。"""
    assert non_tech_category("投标人须在2小时内完成故障恢复，费用采用总价包干。") == ""
    assert non_tech_category("投标人须每日开展数据库巡检，费用采用总价包干。") == ""
    assert non_tech_category("本项目采用总价包干方式结算，不因工作量变化调整。") == "procedure"


def test_cleaning_reclassifies_zone_rows():
    pages = _sample_pages()
    row = {
        "id": "req-x", "text": "驻场人数不少于3人", "technical_clause": True,
        "source": {"file_id": "file-1", "page": 2, "quote": "驻场人数：不少于3人"},
        "page": 2,
    }
    workflow = {
        "requirements": {"req-x": row},
        "files": {"file-1": {"id": "file-1", "file_role": "tender", "pages": pages}},
    }
    clean_technical_requirements(workflow)
    assert row.get("requirement_scope") == "non_technical"
    assert row.get("non_tech_category") == "format_sample"


# ---------------------------------------------------------------- 规则侧评分过滤
def test_objective_or_price_item_names():
    for name in ("业绩", "企业业绩", "投标人业绩", "报价", "投标总报价", "报价得分", "价格得分"):
        assert objective_or_price_item(name), name
    assert not objective_or_price_item("服务方案的完整性与针对性")


def test_objective_personnel_criteria_filtered():
    """人数/年限/证书类客观人员加分项不得进入技术评分矩阵。"""
    assert objective_or_price_item("项目团队", "每提供一名具备信息系统项目管理师证书的人员得2分，最高6分")
    assert objective_or_price_item("人员配置", "团队人数10人以上且社保缴纳满一年得满分")
    assert objective_or_price_item("人员配置实力", "提供4人以上且经验1年以上得4分，2人以上得1分")
    assert not objective_or_price_item("人员配置方案", "根据岗位职责分工合理性、人员梯队完备性酌情评分")
    assert not objective_or_price_item("人员配置方案", "根据团队人数安排、岗位职责及梯队合理性酌情评分")


def test_normalize_scoring_rows_drops_objective():
    rows = [
        ScoringRow(item="企业业绩", score=6.0, criteria="每提供一个类似合同得2分", category="技术部分", page=1, quote="x", source="table"),
        ScoringRow(item="服务方案", score=10.0, criteria="按方案完整性评分", category="技术部分", page=1, quote="y", source="table"),
        ScoringRow(item="项目团队", score=4.0, criteria="每提供一名高级证书人员得1分", category="技术部分", page=1, quote="z", source="table"),
    ]
    out = normalize_scoring_rows(rows)
    items = [row.item for row in out]
    assert "服务方案" in items
    # Business evidence is preserved in the all-volume catalog and the
    # legacy business projection, but cannot become technical writing input.
    performance = next(row for row in out if row.item == "企业业绩")
    assert (performance.volume, performance.response_mode) == ("business", "evidentiary")
    assert "项目团队" not in items
    complete = normalize_scoring_rows(rows, include_non_mountable=True)
    assert {row.item for row in complete} == {"企业业绩", "服务方案", "项目团队"}
    team = next(row for row in complete if row.item == "项目团队")
    assert team.response_mode == "evidentiary"


# ---------------------------------------------------------------- 外单位/历史日期防穿透
def test_scrub_foreign_entities_and_dates():
    text = (
        "2023年8月29日，华东某省安康保险股份有限公司分公司核心数据库发生宕机，"
        "运维团队于2小时内完成恢复。此前2022年3月15日恒信科技有限公司系统亦出现同类故障。"
    )
    out = scrub_foreign_entities_and_dates(text, workflow={})
    assert "2023年8月29日" not in out
    assert "2022年3月15日" not in out
    assert "安康保险" not in out
    assert "恒信科技有限公司" not in out
    assert "2小时内完成恢复" in out  # 技术指标与处置动作保留


def test_scrub_preserves_current_client():
    text = "曾为华阳人民医院提供数据库运维服务，年均故障率下降明显。"
    workflow = {"technical_facts": {"客户名": "华阳人民医院"}}
    out = scrub_foreign_entities_and_dates(text, workflow=workflow)
    assert "华阳人民医院" in out


def test_anonymize_strips_dates_second_layer():
    selected = {"materials": [{
        "chunk_id": "c1", "document_id": "d1", "dataset_kind": "manuals",
        "name": "故障报告.docx",
        "content": "2021年12月3日系统出现异常，值班工程师按预案处置。",
    }]}
    grouped, _handles = anonymize_selected(selected)
    content = grouped["materials"][0]["content"]
    assert "2021年12月3日" not in content
    assert "按预案处置" in content


def test_model_extract_masks_format_zone_and_global_fact_sheet_keeps_formal_sla():
    """样表示例 SLA 不得经模型抽取/absorb_model_facts 覆盖最终全局事实表。"""
    import json
    import re
    from icg.domain.technical_model_extract import extract_with_model, absorb_model_facts
    from icg.domain.technical_fact_sheet import build_global_fact_sheet

    class ScriptedExtractModel:
        is_real_model = True
        is_local = True
        base_url = ""
        model = "scripted-extract"
        last_finish_reason = "stop"
        last_completion_tokens = 8
        last_output_chars = 0

        def suggest(self, _system, user):
            match = re.search(r"故障响应时间[：:]([0-9]+)分钟", user)
            sla = f"{match.group(1)}分钟内响应" if match else ""
            return json.dumps({"sla": sla, "items": []}, ensure_ascii=False)

    pages = [
        "第一章 技术需求" + chr(10) + "故障响应时间：30分钟内响应。",
        "第六章 投标文件格式" + chr(10) + "故障响应时间：15分钟内响应。",
    ]
    workflow = {
        "requirements": {},
        "files": {"file-model-zone": {"id": "file-model-zone", "file_role": "tender", "pages": [{"text": page} for page in pages]}},
    }
    payload = extract_with_model(pages, ScriptedExtractModel())
    apply_technical_extract(workflow, "file-model-zone", pages, set(), model=None, model_payload=payload)
    absorb_model_facts(workflow, payload)
    state = type("EmptyState", (), {"projects": {}})()
    sheet = build_global_fact_sheet(state, "project-synthetic", workflow)
    assert "30分钟" in (sheet.get("sla_response") or "")
    assert "15分钟" not in (sheet.get("sla_response") or "")


def test_quote_zone_ambiguous_shared_prefix_preserves_formal_clause():
    """正式条款与样表共享长开头时，只排除完整命中样表结尾的引文。"""
    prefix = "项目联系人须确保故障响应时间满足招标服务要求并承诺响应时限"
    page = (
        "第一章 技术需求" + chr(10) + prefix + "为30分钟。" + chr(10)
        + "第六章 投标文件格式" + chr(10) + prefix + "为15分钟。"
    )
    pages = [page]
    offsets = format_zone_offsets(pages)
    assert not quote_in_format_zone(pages, 1, prefix + "为30分钟。", offsets)
    assert quote_in_format_zone(pages, 1, prefix + "为15分钟。", offsets)
    workflow = {"requirements": {}}
    payload = {"items": [
        {"text": prefix + "为30分钟。", "quote": prefix + "为30分钟。", "kind": "spec", "page": 1},
        {"text": prefix + "为15分钟。", "quote": prefix + "为15分钟。", "kind": "spec", "page": 1},
    ]}
    apply_technical_extract(workflow, "file-shared-prefix", pages, set(), model=None, model_payload=payload)
    blob = chr(10).join(
        f"{row.get('text') or ''}" + chr(10) + f"{(row.get('source') or {}).get('quote') or ''}"
        for row in workflow["requirements"].values()
    )
    assert "30分钟" in blob
    assert "15分钟" not in blob


def test_procedure_lump_sum_preserves_migration_acceptance_obligation():
    assert non_tech_category("投标人须完成数据库迁移并通过验收，以上工作采用总价包干。") == ""
    assert non_tech_category("本项目采用总价包干，履约期限见投标人须知前附表。") == "procedure"


def test_invalid_bid_rejection_captured_from_raw_appendix_without_sample_sla_leak():
    """规则侧废标补录覆盖「无效投标」；同页样表示例 SLA 仍不得污染条款和事实表。"""
    from icg.domain.technical_fact_sheet import build_global_fact_sheet

    invalid_line = "投标文件中承诺的故障响应时限超过30分钟的，作无效投标处理。"
    pages = [
        "第一章 技术需求" + chr(10) + "故障响应时间：30分钟内响应。",
        "第六章 投标文件格式" + chr(10) + invalid_line + chr(10) + "故障响应时间：15分钟内响应。",
    ]
    workflow = {
        "requirements": {},
        "files": {"file-invalid-zone": {"id": "file-invalid-zone", "file_role": "tender", "pages": [{"text": page} for page in pages]}},
    }
    apply_technical_extract(workflow, "file-invalid-zone", pages, set(), model=None, model_payload={"items": []})
    rejection_lines = (workflow.get("technical_sidecars") or {}).get("rejection_lines") or []
    assert invalid_line in rejection_lines
    blob = chr(10).join(
        f"{row.get('text') or ''}" + chr(10) + f"{(row.get('source') or {}).get('quote') or ''}"
        for row in workflow["requirements"].values()
    )
    assert "15分钟" not in blob
    state = type("EmptyState", (), {"projects": {}})()
    sheet = build_global_fact_sheet(state, "project-synthetic-invalid", workflow)
    assert "30分钟" in (sheet.get("sla_response") or "")
    assert "15分钟" not in (sheet.get("sla_response") or "")


def test_format_zone_scoring_sample_halfwidth_parentheses_filtered():
    """混排评分抽取把半角 (5分) 规范化为全角后，仍按等价标点命中样表区间。"""
    prefix = "大型数据库集群运维故障排查与应急响应及现场技术保障方案"
    page = (
        "第一章 技术需求" + chr(10)
        + "正式评分项（10分），按完整性评分。" + chr(10)
        + "第六章 投标文件格式" + chr(10)
        + "技术评分表（示例）" + chr(10)
        + prefix + "(5分)，按技术方案的完整性进行评分。"
    )
    workflow = {"requirements": {}}
    apply_technical_extract(workflow, "file-score-zone", [page], set(), model=None, model_payload={"items": []})
    rows = list(workflow["requirements"].values())
    blob = chr(10).join(
        f"{row.get('text') or ''}" + chr(10) + f"{(row.get('source') or {}).get('quote') or ''}"
        for row in rows
    )
    assert prefix not in blob
    assert not any(float(row.get("score") or 0) == 5.0 for row in rows)
    assert any(float(row.get("score") or 0) == 10.0 for row in rows)


def test_procedure_exemption_ignores_delivery_cost_nouns():
    assert non_tech_category("投标人须将培训费用计入总价包干结算。") == "procedure"
    assert non_tech_category("投标人须完成系统培训，采用总价包干结算。") == ""

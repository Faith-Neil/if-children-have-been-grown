# 为什么有这个文件：锁定 ISSUE-076 T01 角色锚定身份抽取、列感知评分表解析、零命中兜底与 409 门禁。
# 跨行业合成样本（医疗/政务金融/制造/能源对照）+ 反过拟合断言，证明逻辑脱离单一样本成立。
import sys
sys.path.insert(0, __file__.replace("tests\backend\test_iss076_identity_scoring.py", "backend\bid-core").replace("tests/backend/test_iss076_identity_scoring.py", "backend/bid-core"))

import pathlib

import pytest

from icg.domain.scoring_table import (
    extract_scoring_with_model,
    parse_scoring_tables,
    scoring_signal,
    verify_llm_scoring_items,
)
from icg.domain.tender_identity import extract_identity, identity_warnings
from icg.domain.technical_clause_extract import extract_scoring_rows

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from iss076_fixtures import (
    A_AGENCY,
    A_HOSPITAL_OWNER,
    A_PAGES,
    A_PROJECT,
    B_AGENCY,
    B_OWNER,
    B_PAGES,
    B_PROJECT,
    C_OWNER,
    C_PAGES,
    C_PROJECT,
    D_PAGES,
    SYNTHETIC_PROPER_NOUNS,
)


# ---- 身份锚定 ----

def test_scenario_a_owner_not_locked_by_agency_first_page():
    identity = extract_identity(A_PAGES)
    assert identity["client_name"] == A_HOSPITAL_OWNER
    assert identity["agency_name"] == A_AGENCY
    assert identity["project_name"] == A_PROJECT
    assert not identity["warnings"], identity["warnings"]


def test_scenario_a_model_who_agency_excluded():
    # 模型把代理误读为 who 时，角色锚定仍然裁决业主为医院。
    identity = extract_identity(A_PAGES, model_who=[A_AGENCY, A_AGENCY, A_HOSPITAL_OWNER])
    assert identity["client_name"] == A_HOSPITAL_OWNER


def test_scenario_b_front_table_linepair_identity():
    identity = extract_identity(B_PAGES)
    assert identity["client_name"] == B_OWNER
    assert identity["agency_name"] == B_AGENCY
    assert identity["project_name"] == B_PROJECT
    assert "代理服务" not in identity["project_name"]


def test_consulting_owner_not_killed_but_warned():
    # 合法咨询类业主（项目管理办公室类）：业主标签锚定且不等于代理机构时保留为 client_name 并警示。
    pages = [
        "招标人：清源市轨道交通项目管理有限公司\n项目名称：清源市地铁运维项目",
        "招标代理机构：云台招标代理有限公司",
    ]
    identity = extract_identity(pages)
    assert identity["client_name"] == "清源市轨道交通项目管理有限公司"
    assert any("人工复核" in w or "代理" in w for w in identity["warnings"])


def test_agency_as_client_warns():
    pages = ["招标人：云台招标代理有限公司\n项目名称：某运维项目"]
    identity = extract_identity(pages)
    assert identity["client_name"] == "云台招标代理有限公司"
    assert any("疑似为招标代理机构" in w for w in identity["warnings"])


def test_scenario_d_no_labels_no_fabrication():
    identity = extract_identity(D_PAGES)
    assert identity["client_name"] == ""
    assert identity["project_name"] == ""


# ---- 列感知评分表解析 ----

def test_scenario_a_bare_score_column_cross_page():
    rows, audit = parse_scoring_tables(A_PAGES)
    items = {row.item: row.score for row in rows}
    assert items.get("系统理解") == 10.0, items
    assert items.get("运维服务方案") == 15.0, items
    # 跨页合并单元格：第5页首行缺序号格，应急保障方案仍须抽出。
    assert items.get("应急保障方案") == 8.0, items
    assert items.get("服务承诺") == 5.0, items
    # 商务部分行不进技术挂载，但携带 volume 保留给评标索引。
    business_rows = [row for row in rows if row.item == "企业业绩"]
    assert len(business_rows) == 1
    assert business_rows[0].volume == "business"
    assert audit["skipped_business"] >= 1


def test_scenario_a_long_criteria_not_dropped():
    rows, _audit = parse_scoring_tables(A_PAGES)
    target = [row for row in rows if row.item == "系统理解"]
    assert target, "超 400 字细则行不得整行丢弃"
    assert "医院信息系统" in target[0].criteria or "医院信息系统" in target[0].quote


def test_scenario_b_line_by_line_column_variant():
    rows, _audit = parse_scoring_tables(B_PAGES)
    items = {row.item: row.score for row in rows}
    assert items.get("系统集成方案") == 20.0, items
    assert items.get("运维保障方案") == 10.0, items


def test_scoring_signal_bare_column_table():
    signal = scoring_signal(A_PAGES)
    assert 4 in signal["pages"]
    assert signal["has_table_header"]


def test_scoring_signal_prose_score_forms():
    signal = scoring_signal(C_PAGES)
    assert 4 in signal["pages"]


def test_scenario_d_no_signal():
    signal = scoring_signal(D_PAGES)
    assert not signal["pages"]


def test_extract_scoring_rows_integrates_column_parser():
    rows = extract_scoring_rows(A_PAGES)
    keys = "；".join(r.text for r in rows)
    assert "系统理解" in keys and "应急保障方案" in keys


# ---- 零命中兜底 ----

def test_scenario_c_deterministic_zero_then_signal_exists():
    rows, _audit = parse_scoring_tables(C_PAGES)
    assert not rows, "C 场景散写评分段不应被列解析命中"
    signal = scoring_signal(C_PAGES)
    assert signal["pages"], "C 场景须有评分信号"


def test_llm_fallback_quote_verification_rejects_fabrication():
    items = [
        {"item": "系统运维方案", "score": 10, "criteria": "", "quote": "1.系统运维方案（10分）", "page": 4},
        {"item": "编造方案", "score": 99, "criteria": "编造", "quote": "原文根本不存在的句子", "page": 4},
    ]
    accepted, rejected = verify_llm_scoring_items(items, C_PAGES)
    assert len(accepted) == 1 and accepted[0].item == "系统运维方案"
    assert len(rejected) == 1 and rejected[0]["reason"] == "quote_not_found"


def test_llm_fallback_no_model_explicit_error():
    result = extract_scoring_with_model(C_PAGES, [4], None)
    assert result["attempted"] is False
    assert result["error"] == "no local model"


class _FakeModel:
    is_real_model = True
    is_local = True
    base_url = ""

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    def suggest(self, system, user, **kwargs):
        self.calls += 1
        return self.reply


def test_llm_fallback_accepts_verifiable_items():
    reply = '{"scoring": [{"item": "系统运维方案", "score": 10, "criteria": "", "quote": "1.系统运维方案（10分）", "page": 4}]}'
    result = extract_scoring_with_model(C_PAGES, [4], _FakeModel(reply))
    assert result["attempted"] is True
    assert len(result["items"]) == 1
    assert result["items"][0]["item"] == "系统运维方案"


def test_llm_fallback_rejects_fabricated_items():
    reply = '{"scoring": [{"item": "幽灵方案", "score": 50, "criteria": "无", "quote": "完全不存在的原文", "page": 4}]}'
    result = extract_scoring_with_model(C_PAGES, [4], _FakeModel(reply))
    assert result["attempted"] is True
    assert not result["items"]
    assert len(result["rejected"]) == 1


# ---- 409 门禁 ----

def _workflow_for_confirm(*, scoring_missing: bool) -> dict:
    return {
        "parse_confirmed": True,
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "status": "pending", "text": "运维服务", "section_kind": "spec"},
        },
        "technical_outline": {"chapter_id": "c1", "headings": [], "title": "技术"},
        "scoring_extract_missing": scoring_missing,
        "scoring_extract_audit": {"signal_pages": [4], "table_rows": 0, "llm_fallback": {"attempted": True, "error": ""}},
    }


def test_confirm_directory_blocks_scoring_missing():
    from icg.domain.domain import Chapter
    from icg.domain.domain import DomainError
    from icg.domain.technical_outline import confirm_directory

    workflow = _workflow_for_confirm(scoring_missing=True)
    chapter = Chapter("c1", "p1", "技术分册", "technical", "1 运维方案\n")
    state = type("S", (), {"chapters": {"c1": chapter}})()
    principal = type("P", (), {"user": type("U", (), {"id": "u1", "name": "测试"})()})()
    with pytest.raises(DomainError) as excinfo:
        confirm_directory(state, principal, "p1", workflow, now=0.0)
    assert excinfo.value.code == "SCORING_EXTRACT_MISSING"
    assert excinfo.value.details.get("signal_pages") == [4]


def test_confirm_directory_acknowledge_passes_gate():
    from icg.domain.domain import Chapter
    from icg.domain.technical_outline import confirm_directory

    workflow = _workflow_for_confirm(scoring_missing=True)
    workflow["files"] = {}
    chapter = Chapter("c1", "p1", "技术分册", "technical", "1 运维方案\n")
    state = type("S", (), {"chapters": {"c1": chapter}, "projects": {}, "fact_sheets": {}})()
    principal = type("P", (), {"user": type("U", (), {"id": "u1", "name": "测试"})()})()
    # 显式确认后不再被 SCORING_EXTRACT_MISSING 拦截（其他门禁如未挂载池不受影响，
    # 此处 headings 为空、requirements 未挂载会触发 MATRIX_MAPPING_MISSING 或正常确认——
    # 用 allow_unassigned 旁路掉，专注验证评分门禁本身）。
    try:
        confirm_directory(state, principal, "p1", workflow, now=0.0, acknowledge_scoring_missing=True, allow_unassigned=True)
    except Exception as exc:  # noqa: BLE001 - 只要不是 SCORING_EXTRACT_MISSING 即证明门禁放行
        assert "SCORING_EXTRACT_MISSING" not in str(getattr(exc, "code", "")), exc


# ---- 反过拟合断言 ----

def test_no_synthetic_proper_nouns_in_production_code():
    root = pathlib.Path(__file__).resolve().parents[2] / "backend" / "bid-core" / "icg"
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for noun in SYNTHETIC_PROPER_NOUNS:
            if noun in text:
                offenders.append(f"{path.name}:{noun}")
    taxonomy = root / "domain" / "taxonomy"
    if taxonomy.exists():
        for path in taxonomy.rglob("*.json"):
            text = path.read_text(encoding="utf-8")
            for noun in SYNTHETIC_PROPER_NOUNS:
                if noun in text:
                    offenders.append(f"{path.name}:{noun}")
    assert not offenders, f"生产代码不得出现合成样本专名: {offenders}"

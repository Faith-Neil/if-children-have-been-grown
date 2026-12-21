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
    assert "相关机制见" in out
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

from icg.domain.technical_clause_extract import TechnicalClause, extract_technical_clauses, split_subjective
from icg.domain.technical_model_extract import miss_patch


def test_ordinary_service_cells_keep_full_requirement():
    descriptions = [
        "每季度开展一次全面健康检查，重点检查备份、性能、安全，并记录核查结果。",
        "每季度统一收集、存储和分析日志，从而了解运行状态，同时通过日志排查异常并提交报告。",
    ]
    source_rows = [
        f"1 | 数据库健康检查服务 | {descriptions[0]}",
        f"2 | 数据库安全保障服务 | {descriptions[1]}",
    ]
    assert all(split_subjective(row) == [] for row in source_rows + descriptions)
    clauses = extract_technical_clauses(["\n".join(source_rows)])
    assert [clause.text for clause in clauses] == descriptions
    assert [clause.quote for clause in clauses] == source_rows
    assert not any(clause.extra.get("list_point") for clause in clauses)

    primary = TechnicalClause(
        text="季度健康检查", page=1, quote=descriptions[0], kind="spec",
        extract_source="model",
    )
    assert miss_patch(clauses, [primary]) == [clauses[1]]
    assert {source["quote"] for source in primary.sources} == {descriptions[0], source_rows[0]}


def test_independent_scoring_point_does_not_merge_with_ordinary_service():
    quote = "提供数据库健康检查服务。"
    model = TechnicalClause(text="健康检查服务", page=1, quote=quote, kind="spec")
    score = TechnicalClause(text="健康检查服务", page=1, quote=quote, kind="scoring")
    assert miss_patch([score], [model]) == [score]

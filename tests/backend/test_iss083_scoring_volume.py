# 为什么有这个文件：锁定 ISSUE-083 PR-3 评分行三分流与 ISSUE-084 前向字段。
# 它解决什么问题：报价公式判 price 不进技术大纲；技术/商务/价格行读时推断 response_mode，不依赖任何行业样本。

from icg.domain.scoring_table import infer_response_mode, price_formula_item, scoring_volume
from icg.domain.technical_response_plan import build_response_tasks


def test_price_formula_is_price_and_evidentiary():
    item = "报价得分"
    criteria = "评标基准价/投标报价×30"
    quote = "报价得分=评标基准价/投标报价×30"
    assert price_formula_item(item, criteria, quote) is True
    assert scoring_volume(item, criteria, "价格部分", quote) == "price"
    assert infer_response_mode(item, criteria, "price") == "evidentiary"


def test_scoring_volume_three_way_split_is_generic():
    assert scoring_volume("运维服务方案", "方案完整合理得满分", "技术部分") == "technical"
    assert scoring_volume("企业业绩", "每提供一个类似项目业绩得2分", "商务部分") == "business"
    assert scoring_volume("项目团队", "人员配置合理，具备服务能力", "技术部分") == "technical"
    assert infer_response_mode("运维服务方案", "方案完整合理得满分", "technical") == "narrative"
    assert infer_response_mode("企业业绩", "每提供一个类似项目业绩得2分", "business") == "evidentiary"


def test_response_tasks_skip_price_scoring_rows_and_keep_technical_rows():
    rows = [
        {
            "id": "r-price", "text": "报价得分=评标基准价/投标报价×30", "section_kind": "scoring",
            "score_item": "报价得分", "criteria": "评标基准价/投标报价×30", "category": "价格部分",
            "volume": "business", "status": "confirmed", "technical_clause": True,
            "source": {"quote": "报价得分=评标基准价/投标报价×30"},
        },
        {
            "id": "r-tech", "text": "运维服务方案完整、可执行。", "section_kind": "scoring",
            "score_item": "运维服务方案", "criteria": "方案完整合理得满分", "category": "技术部分",
            "volume": "technical", "status": "confirmed", "technical_clause": True,
            "source": {"quote": "运维服务方案完整、可执行。"},
        },
    ]
    tasks = build_response_tasks(rows)
    assert tasks
    assert all("r-price" not in task["requirement_ids"] for task in tasks)
    assert any("r-tech" in task["requirement_ids"] for task in tasks)
    assert rows[1]["response_mode"] == "narrative"

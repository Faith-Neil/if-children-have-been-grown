# 为什么有这个文件：锁定 ISSUE-083 PR-3 废标/否决项五类分流。
# 它解决什么问题：只有 tech_redline 进入技术大纲约束与红线台第一类，商务、资格、格式与未分类项不混进技术正文约束。

from icg.domain.technical_digest import build_digest, rejection_lines, triage_rejection_item

LINES = [
    "投标人未提供运维服务方案，其投标无效。",
    "未按要求缴纳投标保证金，其投标无效。",
    "投标人未提供有效营业执照，其投标无效。",
    "投标文件未按要求签字盖章，其投标无效。",
    "其他不符合要求的情形。",
]


def test_rejection_triage_five_way_split():
    assert [triage_rejection_item(line) for line in LINES] == [
        "tech_redline", "business", "qualification", "format", "unclassified",
    ]


def test_digest_marks_triage_and_technical_lines_default_to_tech_redline_only():
    workflow = {
        "requirements": {},
        "technical_sidecars": {"rejection_lines": LINES},
    }
    digest = build_digest(workflow)
    assert [item["triage"] for item in digest["rejection"]] == [
        "tech_redline", "business", "qualification", "format", "unclassified",
    ]
    technical = rejection_lines(workflow)
    assert len(technical) == 1
    assert "运维服务方案" in technical[0]
    assert len(rejection_lines(workflow, technical_only=False)) == len(LINES)

# ISSUE-080 验证记录（2026-12-14）

| 门禁 | 结果 |
|---|---|
| `pytest tests/backend/test_iss080_*.py test_iss076_*.py test_iss077_*.py test_iss078_*.py test_iss079_*.py test_technical_constraint_check.py test_technical_section_constraints.py -q` | 301 passed, 0 failed |
| Commit 2 定向约束套件 | 35 passed, 0 failed |
| `python backend/bid-core/smoke_t06.py` | exit 0 |
| `python backend/bid-core/export_openapi.py --check` | exit 0 |
| `git diff --check` | exit 0 |

边界：以上为本地单元/集成与后台冒烟验证；真实 RAGFlow、真实模型与生产 MySQL 未在本轮宣称验证。

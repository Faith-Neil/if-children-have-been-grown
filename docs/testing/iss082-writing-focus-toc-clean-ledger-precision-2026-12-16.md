为什么有这个文件：记录 ISSUE-082 / BE-ISS082-T01 的验证方式、结果与局限。

它解决什么问题：让 QA/PD/PM 复核时能核对实际跑过什么、没跑过什么。

# ISSUE-082 验证记录（2026-12-16）

| 项目 | 内容 |
|---|---|
| 关联 | [ISSUE-082](../../issues/ISSUE-082.md) / [BE-ISS082-T01](../delivery/BE-ISS082-T01.md) |
| 分支 | `feat/iss-082-writing-focus-toc-clean-and-ledger-precision`（基线 origin/main @ fddaa03） |

## 新增测试

- `tests/backend/test_iss082_ledger_precision.py`：11 例——账本分类不误归功能/培训/报告、量化条款仍归类、owner 落叶子节、留空指标 missing_evidence、Prompt 零机器键、行业指南切片、humanizer/sanitizer 安全网。全部通过。
- `tests/backend/test_iss082_heading_cleanup.py`：5 例——python-docx 端到端伪标题降级（逗号/超 40 字/「如下：」）、同级编号连续、合法短标题不受影响、系统 Prompt 规范就位。全部通过。
- `tests/backend/test_iss082_verify_and_distill.py`：10 例——非技术 L0 与残缺引导句排除、fragment 卷级通过、`工单`/`调度` 在 it_ops 与异行业本标下 0 误报、真外来词仍告警、无正文挂载行 `pending_review`、人工值优先、合并态修复与孤儿释放、跨分块拒收记忆。全部通过。

## 回归与门禁

| 项目 | 结果 |
|---|---|
| ISS080/081 账本/Prompt/导出定向套件 | 0 failed（其中 test_iss080 owner_chapter 断言按新语义更新为叶子任务 ID；test_iss081 承诺块断言更新为中文标签形态） |
| docx/markdown/sanitizer 相关套件（-k） | 119 passed |
| constraint/verifier/distill/extract/parse/merge/coverage/scoring 套件（-k） | 453 passed, 7 skipped |
| `smoke_t06.py` / `export_openapi.py --check` / 治理检查 / 治理测试 / `git diff --check` | 见下节实跑记录 |

## 边界与局限

- 全部为合成样本与单元/组件级验证；未连真实 RAGFlow、真实内网模型或生产 MySQL。
- 生产实例（192.168.35.17, fddaa03）未重启未重部署；线上孤儿子条款仍按既有数据保留，本修复只对后续解析与导出路径生效。
- 系统不自动产出 `deviate` 的红线保持。

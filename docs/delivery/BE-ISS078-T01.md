# BE-ISS078-T01 交付说明

| 项目 | 内容 |
|---|---|
| 状态 | in-review |
| 日期 | 2026-12-10 |
| PR | [PR #71](https://github.com/Faith-Neil/if-children-have-been-grown/pull/71)（未合并） |
| 关联 | [ISSUE-078](../../issues/ISSUE-078.md)、[任务卡](../tasks/ISS078-PARSE-GRANULARITY-TRUNCATION-SPLIT.md#be-iss078-t01) |

## 实际完成

1. 目录残片：三点、全角省略号、点号空格混排及无尾页码短目录行进入 `toc_line`；多来源/`regex_patch` 行不再因硬信号白名单漏过滤。
2. 规则兜底目录：同一主题超过 4 条挂载时聚合为一个可生成叶子，避免 200+ 条款碎裂为几十条单条小节；模型目录成功路径不受影响。
3. 身份：新增通用表单字段标签黑名单，邻格标签不得作为值；补齐“表头行 + 下一行值行”的纵向表单读取，可同时恢复真实项目名与代理机构。
4. 评分：主模型每个评分项只产出一条总分代表行；评分说明、封顶/扣分/证明材料、纯报价与纯业绩不独立计分；状态机断行残缺短名优先结合上一行补全主题，补不出则不独立成行；列解析与状态机按短名前缀归并。
5. 截断：高密度抽取块尾部 JSON 截断时按行对半拆分重试一层并合并载荷；仍失败才保留降质审计。
6. 单位：`分贝` 不作为分值边界。

## 验证证据

- `tests/backend/test_iss078_parse_granularity.py`：10 passed。
- ISS076/077/078 回归：178 passed；其他受影响套件：174 passed（评分、身份、清洗、挂载、digest、response_plan、coverage）。
- `python backend/bid-core/smoke_t06.py`：exit 0。
- `python backend/bid-core/export_openapi.py --check`：exit 0，契约一致。
- `git diff --check`：exit 0。
- 离线快照对照：`C:\tmp\icg-validation-dd68d9e\iss078-offline-comparison.json`。两条重庆目录残片重清洗均为 `fragment_filtered/toc_line`；快照未含完整逐页原文，HSZC 身份与德阳截断只能用合成回归和快照字段对照，不能伪报为完整原文重跑。

## 限制

未写生产库，未重启生产服务，未重启重庆中烟全量生成。建议 PM 复核后才可标 done。

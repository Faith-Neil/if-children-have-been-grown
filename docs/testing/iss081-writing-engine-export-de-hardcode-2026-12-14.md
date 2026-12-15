# ISSUE-081 验证记录（2026-12-14）

## 实跑结果

| 验证 | 结果 |
|---|---|
| `tests/backend/test_iss081_section_prompt.py` + Prompt/蓝图预算套件 | 33 passed |
| `tests/backend/test_iss081_export_cleanup.py` + docx/sanitizer 套件 | 40 passed |
| `tests/backend/test_iss081_dehardcode.py` + ISS080 约束/metric/ledger 套件 | 65 passed |
| ISS076～ISS081 定向大套件与受影响写作/质量/导出套件 | 351 passed, 0 failed |
| `test_iss079_export_verify.py` + `test_iss081_dehardcode.py` 复跑 | 13 passed |

## 关键场景

- other_outline 注入真实 headings、冻结承诺账本入 Prompt、动态 `section_no.x`、结构表/占位符边界。
- python-docx 读回验证：加粗/斜体无星号残留，`7*24`/`5*8` 保留；跨章 `2.1.1` 改编号；300+ 字粘连标题不进 Heading3/目录。
- 合成姓名 `赵强/周敏/孙涛` 在人员语境检出；占位符与泛称岗位零误报；证据登记后不误报。
- 空洞开场白删除，GB/T 编号与量化恢复时限保留。
- `1小时内完成恢复` 满足 `不得超过2小时`；`30分钟至2小时` 归一为 30～120 分钟。

## 边界

真实 RAGFlow、真实内网模型、生产 MySQL 全链路与生产重部署不在本轮验证范围。


## PR #74 封板复核补记

- 双蓝图接线：写作规划卡承诺字段合入全书蓝图，`_section_user` 真实路径 Prompt 含 `sla.recovery: 2小时内恢复`。
- humanizer：逗号后人数/频次/交付承诺保留，`现场配备3名专职工程师`、`按月提交服务报告` 回归通过。
- 覆盖核验：`1小时内未完成恢复` 不再计正面覆盖；`1小时内完成恢复` 正常通过。
- 倒置区间：`3小时至30分钟` 判定无效并 failed；`30分钟至1.5小时` 正常 passed。
- 封板定向套件：355 passed, 0 failed；smoke/OpenAPI/治理/治理测试/git diff --check 全部 exit 0。


## PR #74 极简修补补记

- 数量提取区分招标条款与正文证据：招标侧保留否定性废标时限，正文侧仅排除未完成/未能/无法在等否定证据。
- 超时告警、预警、提醒、升级及不超时/避免超时/防止超时不再误作否定语境。
- humanizer 逗号/分号切分避开书名号、括号与引号内部；《值班管理办法（V1.0，试行）》完整保留。
- 修补后：`test_iss081_*.py` + `test_iss080_*.py` 63 passed, 0 failed；smoke/OpenAPI/治理/治理测试/git diff --check 全部 exit 0。

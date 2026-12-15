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

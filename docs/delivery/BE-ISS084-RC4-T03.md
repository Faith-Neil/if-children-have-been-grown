# BE-ISS084-RC4-T03：来源评分清册、三分流与形式要求交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-RC4-T03 |
| 代码解释 | [代码说明](../code/BE-ISS084-RC4-T03.md) |
| 验收 | [定向与集成验证](../testing/iss084-rc4-t03-verification.md) |
| 项目进度 | 本地已实现主要根因收敛，in-review；真实环境、PM 放行待后续。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，基线 main@76bb6fd；未合入、未部署。

## 实际变更

全卷物理来源清册区分技术、商务、价格评分与物理分册；无坐标老数据同父项仅计一次分值，独立源行保留，普通技术义务与评分同源证据不重复主责。声明/观察分值/未抽行/冲突审计；失败目录仍保存摘要，恢复模型核对源页且遍历窗口；报价不进技术写作。形式角色与必需性有来源。

## 验收与限制

开发 105 项受影响测试通过、新增合成源行等正反例；真实 PDF/OCR 与人类逐页原表标注仍待核。

## 文档同步

PRD 产品范围不扩大，防误操作及递交门禁见 rc4 补充；ROADMAP 依赖与退出验收；ARCHITECTURE 状态、来源、资格、渲染契约见已登记设计。Issue/任务卡/看板/索引/项目进度同步；不改受保护文件及原始参考文档，不写真实数据。最高 in-review，不建议标 done。

## 二轮评审与 CI 修复

对应任务的修复、实际回归与未验证限制见 [二轮验证](../testing/iss084-rc4-review-repair-verification.md)。保留 in-review，不建议标 done。

第三轮 CI 与评审：评分块终止及续页来源验证。实际结果及局限见 [三轮验证](../testing/iss084-rc4-review-repair-verification.md)；保持 in-review。

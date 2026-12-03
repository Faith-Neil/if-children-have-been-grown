为什么有这个文件：解释 BE-ISS068-T04 的代码改动与排障入口。

# BE-ISS068-T04 代码说明

## 结构

`technical_blueprint.py` 主题 owner 与记忆；`technical_section_prompt.py` 块预算；`technical_volume.py` sequential/prefetch/main-thread consume；`generation_orchestrator.py` 白名单；`technical_quality.py` 硬缺陷/hint 双轨。

## 关键设计

- 确定性规则优先，不把结构判断、事实口径或预算裁剪交给模型自由发挥。
- 检索预取只读workflow浅拷贝；注入决策、用量账本、foreign entity 收集和事件全部在主线程执行，避免后台线程形成第二真相源。
- history 作为公司过往同类服务响应参考，优先提供成熟响应方案、服务流程与保障机制；旧项目专属实体与指标仍以本标事实为准；事实以全局项目事实表和本标切片为最高优先级。

## 排障入口

- 后端定向：`python -m pytest tests/backend/test_iss068_*.py -q`
- 写卷联动：`python -m pytest tests/backend/test_section_stream.py tests/backend/test_iss065_writing_quality_and_sanitizer.py -q`
- 前端权威：`pnpm --dir frontend/web test`

合后状态 done；PR #64 已合入 main（merge commit `ed7dcd3`），详细验收见 `docs/testing/iss068-volume-coherence-rag-docx-2026-12-03.md`。

## PR #64 review 修复入口

- `constraint_groups` 区分 section/project 两类硬约束；section 先完整入场，project 只按整条填充剩余空间。生产路径由 `_section_user` 直接传入，不再先拼成单一字符串。
- `scoring_lines` 从当前 leaf 挂载行的 `score_item/score/criteria` 确定性生成，并随 `document_blueprint` 与 `writing_blueprints` 进入 Prompt。
- 蓝图导入只限制跨节导入数量，不截断本节原始挂载；导入完成后回读负责节最终 `own_points`，未确认的移交点回到原节。
- `canonical_block_name` 将旧“写法范式”统一归一到“公司过往同类服务响应参考”，使块级上限、优先级、500 字保底和最终取消阶段都作用于同一个内部键。
- `assemble_section_prompt` 以 `_rendered_total` 重新计算真实渲染长度；最小预算冲突时压缩可压缩必保块，硬约束永不按字符切片，无法满足则抛出明确错误而不是发出超限请求。

## PR #64 二次 review 修复入口

- `本节必答要点` 不再在总预算评估前使用固定块上限预截断；评分细则与本节/跨节必答点作为完整条目进入总预算统筹。
- 非 P1 可选块清空后仍超紧缩预算时，`_compress_service_points` 先保底至少一条核心必答点，再在评分细则与其他必答点之间按完整条目交替填充；无法保留任何核心必答点时明确拒绝，不把必答块裁空。

# BE-ISS076-T04 代码说明

## 度量槽位

`metric_slots.py` 提供 `Interval` 与 `Slot`：`Interval` 统一保存 low/high/unit/raw，`Slot` 保存 dimension/severity/direction。`compare` 不直接比较文本，而是先判断同维度、同严重度、同单位，再按方向比较：响应/到场/恢复为上限型，日志留存、人数与最低频次为下限型，显式区间按包含关系判断。

## 技术栈本体

`taxonomy/stack_taxonomy.json` 是通用别名与上下位本体数据文件，不含项目名、客户名或行业特例。`technical_fact_prefill.py` 在模块加载时读取 JSON，并保持原有 Oracle/DB2/达梦、字母版本和 DMZ/OracleLinux 防误配测试语义。`registered_stack` 从招标原文页与事实表技术路线收集登记栈；`stack_entailed` 只放行自身或已登记下位词的上位概括；`unregistered_version` 检出版本越界。

## 核验刷新

`refresh_verification` 在写卷/写节后用最新正文重算核验，落盘每节 `verify_warnings` 与 `verify_body_hash`，并统一 `technical_verify` 形状。`effective_verify_warnings` 在覆盖视图/质量评估读取时按正文哈希判断是否过期；过期只懒重算，不写回，人工消警仍从显示中排除。

## 核验误报治理

条号索引从 `files[*].pages` 的 tender/tech_spec 原文扫描 2–4 级编号，兼容父级/子项存在。SLA 严格按上限型方向：慢于招标才报事实冲突，快于招标进入内部响应目标账本语义。人员表通过岗位/角色/人数列或紧凑行通用识别，不再依赖单个岗位名。

## 契约

`GlobalFactSheet.sla_slots` 为只读派生字段，已同步 `spec/openapi/demo-v1.json`；人工更新白名单未加入该字段。

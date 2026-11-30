为什么有这个文件：说明 BE-ISS066-T01 的代码结构与关键边界。

它解决什么问题：让复核者理解清洗器为什么只做格式修复、不引入项目事实硬编码。

# BE-ISS066-T01 代码说明

## 结构

- `backend/bid-core/icg/domain/export_sanitizer.py`：新增模板占位符清理、污染编号剥离、内层井号标题规范化、精确重复段落去重；重写断表修复为按表头列数驱动的状态机。
- `backend/bid-core/icg/domain/technical_volume.py`：只对一级章叶子传入章内纠偏号；截断续写识别“模型从头重输整节”，避免 body + extra 双份拼接。
- `tests/backend/test_iss066_sanitizer_and_fact_guard.py`：用真实破损表格和重复生成路径锁定回归。

## 关键边界

表格修复只根据竖线、列数、有序续写和行边界重切，不判断也不改写项目、产品、日期、SLA 等业务事实。合法管道行永远是新数据行；裸有序行仅在当前末格已经处于枚举续写状态时并入该格。

## 验证

`tests/backend/test_iss066_sanitizer_and_fact_guard.py` 7 passed；直接或受影响后端聚焦回归 190 passed。

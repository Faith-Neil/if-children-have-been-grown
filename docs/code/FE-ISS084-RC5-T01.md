# FE-ISS084-RC5-T01 代码说明：编辑器原文投影与草稿保护

- Issue：[ISSUE-084](../../issues/ISSUE-084.md)
- 交付：[交付记录](../delivery/FE-ISS084-RC5-T01.md)
- 验证：[离线记录](../testing/iss084-rc5-field-verification.md)

## 调用顺序及职责
PaperEditor、paper-markdown、EditorPage：保存原始 Markdown 与纸面投影基准；权限切换的非文档事务不发布草稿，真实编辑只更新受影响块；撤销回原基准保留原字节；光标、问题定位以经核验的源坐标为准，歧义不猜测。

## 实际变更入口
- `frontend/web/src/editor/PaperEditor.tsx`
- `frontend/web/src/editor/paper-markdown.ts`
- `frontend/web/src/editor/EditorPage.tsx`
- `frontend/web/e2e/editor-issues.spec.ts`
- `frontend/web/e2e/paper.ts`
- `frontend/web/tests/unit/paper-offset-mapping.test.mjs`

## 验证与限制
实际 localhost 浏览器复现：原基线期待 2 个问题标记而收到 0；RC5 新复杂正文/真实草稿/撤销、旧重复标题续写、工具条/表格、选区改写定向验证通过。最终完整 E2E 另行签署。
真实长文、MySQL 以及实际权限负载复验未完成。

2026-12-30 PR #93 CI 路由收口：快速历史导航返回项目时，旧全局会话读取不能覆盖新路由授权/页面；仅已完成并且具有当前项目权限的工作区可复用，普通同项目标签切换保留正在提交后的合法刷新，无冗余请求。原代码浏览器定向红灯，最终连续三轮四例共 12/12，含旧会话成功与 403、真实保存后的单次刷新。仍 in-review，见 [RC5 验证记录](../testing/iss084-rc5-field-verification.md)。

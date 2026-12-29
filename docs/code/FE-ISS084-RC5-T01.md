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

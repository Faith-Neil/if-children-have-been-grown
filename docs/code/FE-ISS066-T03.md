为什么有这个文件：说明 FE-ISS066-T03 的编辑器结构与样式改动。

它解决什么问题：让复核者确认 Word 纸面升级没有破坏 PR #60 的位置映射和写作助手链路。

# FE-ISS066-T03 代码说明

## 结构

- `paper-markdown.ts`：新增 horizontalRule 与 blockquote 的解析、序列化和映射发射逻辑；保留既有 heading/bold/list/table 的 ProseMirror 节点表达。
- `shared/styles.css`：新增 `.paper-workspace` 浅灰工作区，升级 `.paper-sheet` 为居中 A4 卡片，并按指定色值、宽度、页边距、标题层级、正文行高、表格和引用块样式排版。
- `paper-markdown.test.mjs`：补有序列表递增、水平线/引用块节点与 A4 样式静态契约。

## 关键边界

`pmPositionToMarkdownOffset` 的算法未改写；新块类型只按既有 emitter 协议补充序列化。既有 `paper-offset-mapping` 10/10 全通过，选区 start/end/caret 边界、写作助手替换预览和撤销链路未被破坏。

## 验证

前端全量 tests 764 passed / 0 failed；`pnpm --dir frontend/web exec tsc -b --noEmit` 通过；`pnpm --dir frontend/web build` 通过。

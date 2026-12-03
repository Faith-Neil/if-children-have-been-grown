import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { docToMarkdown, markdownToDoc, sameMarkdown, serializeDocWithMapping } from '../../src/editor/paper-markdown.ts';

const SAMPLE = [
  '# 第一章 总体方案',
  '## 1.1 服务体系',
  '本节**重点**说明安排。',
  '- 每月巡检',
  '- 提交报告',
  '1. 到场',
  '2. 复核',
  '| 序号 | 招标条款 |',
  '| --- | --- |',
  '| 1 | **满足** |',
  '',
  '表后正文。',
].join('\n');

test('纸面文档与 Markdown 往返后标题、加粗、列表和表格还在', () => {
  const markdown = docToMarkdown(markdownToDoc(SAMPLE));
  assert.equal(sameMarkdown(markdown, SAMPLE), true);
  assert.match(markdown, /^# 第一章/);
  assert.match(markdown, /\*\*重点\*\*/);
  assert.match(markdown, /^- 每月巡检/m);
  assert.match(markdown, /^1\. 到场/m);
  assert.match(markdown, /^\| 序号 \| 招标条款 \|/m);
});

test('下划线标签能回到编辑文档，序列化后仍是 u 标签', () => {
  const markdown = docToMarkdown(markdownToDoc('现场<u>驻场</u>服务'));
  assert.match(markdown, /<u>驻场<\/u>/);
});

test('相邻有序列表序列化后自然递增，水平线与引用块不暴露裸符号', () => {
  const source = ['### 一、实施安排', '1. 触发', '1. 处置', '1. 恢复', '---', '> 招标原文：应提供应急响应。'].join('\n');
  const doc = markdownToDoc(source);
  assert.equal(doc.content?.[0]?.type, 'heading');
  assert.equal(doc.content?.[1]?.type, 'orderedList');
  assert.equal(doc.content?.[2]?.type, 'horizontalRule');
  assert.equal(doc.content?.[3]?.type, 'blockquote');
  const markdown = docToMarkdown(doc);
  assert.match(markdown, /^1\. 触发$/m);
  assert.match(markdown, /^2\. 处置$/m);
  assert.match(markdown, /^3\. 恢复$/m);
  assert.match(markdown, /^---$/m);
  assert.match(markdown, /^> 招标原文/m);
});

test('引用块内文本的 ProseMirror 位置映射到 Markdown 正文偏移', () => {
  const serial = serializeDocWithMapping(markdownToDoc('> 招标原文'));
  assert.equal(serial.markdown, '> 招标原文');
  assert.deepEqual(serial.segments, [{ pmStart: 2, mdStart: 2, length: 4 }]);
});

test('Word A4 纸张样式使用指定工作区、卡片、正文、表格与引用块视觉', () => {
  const css = readFileSync(new URL('../../src/shared/styles.css', import.meta.url), 'utf8');
  for (const token of [
    'background: #f3f4f6',
    'max-width: 820px',
    'padding: 48px 56px',
    'line-height: 1.75',
    'color: #1f2937',
    'border: 1px solid #cbd5e1',
    'background: #f1f5f9',
    'border-left: 3px solid #3b82f6',
  ]) assert.ok(css.includes(token), token);
});

test('字面量 <br> 在单元格中解析为 hardBreak 并原样往返', () => {
  const md = '| 场景 | 动作 |\n| --- | --- |\n| 宕机 | a<br>b |';
  const doc = markdownToDoc(md);
  const cell = doc.content?.[0]?.content?.[1]?.content?.[1]?.content?.[0];
  assert.deepEqual(cell?.content?.map(node => node.type), ['text', 'hardBreak', 'text']);
  assert.equal(docToMarkdown(doc), md);
  assert.equal(docToMarkdown(markdownToDoc('a<br>b')), 'a<br>b');
  assert.equal(docToMarkdown(markdownToDoc('a<br/>b')), 'a<br/>b');
});

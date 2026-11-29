// 为什么有这个文件：回归 ISSUE-064 review——选区/光标偏移必须精确映射到 Markdown 原文。
// 旧算法序列化“文首到选区”截断片段量长度，遇加粗/表格/列表结构符号即错位；
// 新实现用完整序列化同趟产出的映射表，本测试用真实 ProseMirror schema 交叉校验位置算术。
import test from 'node:test';
import assert from 'node:assert/strict';
import { getSchema } from '@tiptap/core';
import StarterKit from '@tiptap/starter-kit';
import Underline from '@tiptap/extension-underline';
import Table from '@tiptap/extension-table';
import TableRow from '@tiptap/extension-table-row';
import TableHeader from '@tiptap/extension-table-header';
import TableCell from '@tiptap/extension-table-cell';
import {
  docToMarkdown,
  markdownToDoc,
  pmPositionToMarkdownOffset,
  serializeDocWithMapping,
} from '../../src/editor/paper-markdown.ts';

const schema = getSchema([
  StarterKit.configure({ heading: { levels: [1, 2, 3, 4, 5, 6] } }),
  Underline,
  Table.configure({ resizable: false }),
  TableRow,
  TableHeader,
  TableCell,
]);

/** 真实 ProseMirror 文档里的文本节点位置表（与编辑器实际一致）。 */
function realTextPositions(json) {
  const pmDoc = schema.nodeFromJSON(json);
  const positions = [];
  pmDoc.descendants((node, pos) => {
    if (node.isText) positions.push({ pos, text: node.text });
  });
  return positions;
}

/** 用映射表换算选区并从 Markdown 原文取出选中文字。 */
function select(json, phrase, occurrence = 0) {
  const serial = serializeDocWithMapping(json);
  const positions = realTextPositions(json);
  const target = positions.filter(item => item.text.includes(phrase))[occurrence];
  assert.ok(target, `找不到文本节点: ${phrase}`);
  const index = target.text.indexOf(phrase);
  const from = pmPositionToMarkdownOffset(serial, target.pos + index);
  const to = pmPositionToMarkdownOffset(serial, target.pos + index + phrase.length);
  return { serial, from, to, text: serial.markdown.slice(from, to) };
}

function caretAt(json, phrase, offsetInPhrase = 0) {
  const serial = serializeDocWithMapping(json);
  const positions = realTextPositions(json);
  const target = positions.find(item => item.text.includes(phrase));
  assert.ok(target, `找不到文本节点: ${phrase}`);
  const index = target.text.indexOf(phrase) + offsetInPhrase;
  return { serial, offset: pmPositionToMarkdownOffset(serial, target.pos + index) };
}

test('序列化映射表与 docToMarkdown 逐字节一致，文本节点位置与真实 ProseMirror 一致', () => {
  const sample = [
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
  const json = markdownToDoc(sample);
  const serial = serializeDocWithMapping(json);
  assert.equal(serial.markdown, docToMarkdown(json));
  const real = realTextPositions(json);
  assert.equal(serial.segments.length, real.length);
  serial.segments.forEach((seg, index) => {
    assert.equal(seg.pmStart, real[index].pos, `第 ${index} 段 PM 位置不一致`);
    assert.equal(serial.markdown.slice(seg.mdStart, seg.mdStart + seg.length), real[index].text,
      `第 ${index} 段 Markdown 切片应与 PM 文本一致`);
  });
});

test('加粗词中间选中单字：「检」替换后不破坏「录」与加粗标记', () => {
  const json = markdownToDoc('原文 **巡检记录** 结束');
  const { serial, from, to, text } = select(json, '检');
  assert.equal(text, '检');
  // 模拟选区替换：只换掉「检」，「录」与 ** 标记必须原样保留
  const replaced = serial.markdown.slice(0, from) + '抽查' + serial.markdown.slice(to);
  assert.equal(replaced, '原文 **巡抽查记录** 结束');
  assert.ok(replaced.includes('录'), '「录」必须保留');
});

test('表格单元格内选区替换不伤相邻单元格与竖线结构', () => {
  const md = '| 序号 | 招标条款 | 响应 |\n| --- | --- | --- |\n| 1 | 每月巡检 | **满足** |';
  const json = markdownToDoc(md);
  const { serial, from, to, text } = select(json, '巡检');
  assert.equal(text, '巡检');
  const replaced = serial.markdown.slice(0, from) + '专项检查' + serial.markdown.slice(to);
  assert.ok(replaced.includes('| 1 | 每月专项检查 | **满足** |'), `表格结构被破坏: ${replaced}`);
  // 加粗单元格内选区
  const bold = select(json, '满足');
  assert.equal(bold.text, '满足');
  const boldReplaced = bold.serial.markdown.slice(0, bold.from) + '部分满足' + bold.serial.markdown.slice(bold.to);
  assert.ok(boldReplaced.includes('**部分满足**'), `加粗单元格替换错位: ${boldReplaced}`);
});

test('列表项内选区替换与光标插入不串行', () => {
  const md = '- 每月巡检数据库\n- 提交巡检报告';
  const json = markdownToDoc(md);
  const { serial, from, to, text } = select(json, '数据库');
  assert.equal(text, '数据库');
  const replaced = serial.markdown.slice(0, from) + '实例' + serial.markdown.slice(to);
  assert.equal(replaced, '- 每月巡检实例\n- 提交巡检报告');
  // 光标插入：在「报告」前插入，第二行结构不破
  const caret = caretAt(json, '报告');
  const inserted = serial.markdown.slice(0, caret.offset) + '月度' + serial.markdown.slice(caret.offset);
  assert.equal(inserted, '- 每月巡检数据库\n- 提交巡检月度报告');
});

test('空段落与越界位置：偏移钳制不越界', () => {
  const json = markdownToDoc('第一段。\n\n第二段。');
  const serial = serializeDocWithMapping(json);
  assert.equal(serial.markdown, '第一段。\n\n第二段。');
  assert.equal(pmPositionToMarkdownOffset(serial, 0), 0);
  assert.equal(pmPositionToMarkdownOffset(serial, 99999), serial.markdown.length);
});

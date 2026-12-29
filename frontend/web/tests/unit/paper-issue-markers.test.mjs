import test from 'node:test';
import assert from 'node:assert/strict';
import { getSchema } from '@tiptap/core';
import StarterKit from '@tiptap/starter-kit';
import Table from '@tiptap/extension-table';
import TableRow from '@tiptap/extension-table-row';
import TableHeader from '@tiptap/extension-table-header';
import TableCell from '@tiptap/extension-table-cell';
import Underline from '@tiptap/extension-underline';
import { markdownToDoc } from '../../src/editor/paper-markdown.ts';
import { paperIssueRanges, paperHeadingPosition, paperIssueDecorations } from '../../src/editor/paper-issue-markers.ts';

const schema = getSchema([StarterKit, Underline, Table, TableRow, TableHeader, TableCell]);
const anchor = (key, line_start, line_end = line_start) => ({ key, line_start, line_end, count: 1, severity: 'blocker' });
const documentOf = text => schema.nodeFromJSON(markdownToDoc(text));

test('source-line anchors locate the second identical paragraph, even after collapsed blank lines', () => {
  const original = '重复句。\n\n\n中间段。\n重复句。';
  const doc = documentOf(original);
  const ranges = paperIssueRanges(doc, original, [anchor('first', 0), anchor('second', 4)]);
  const first = ranges.get('first'), second = ranges.get('second');
  assert.ok(first && second && second.from > first.from);
  assert.equal(doc.textBetween(first.from, first.to), '重复句。');
  assert.equal(doc.textBetween(second.from, second.to), '重复句。');
});

test('source-line anchors handle heading, Markdown marks, list item, quote, table and multi-paragraph span', () => {
  const original = '# 标题\n**重要**文字\n- 第一项\n- 第二项\n> 引用\n| 项目 | 数量 |\n| --- | --- |\n| 甲 | 1 |';
  const doc = documentOf(original);
  const ranges = paperIssueRanges(doc, original, [anchor('heading', 0), anchor('bold', 1), anchor('list', 3), anchor('quote', 4), anchor('table', 5, 7), anchor('span', 0, 1)]);
  assert.equal(doc.textBetween(ranges.get('heading').from, ranges.get('heading').to), '标题');
  assert.equal(doc.textBetween(ranges.get('bold').from, ranges.get('bold').to), '重要文字');
  assert.equal(doc.textBetween(ranges.get('list').from, ranges.get('list').to), '第二项');
  assert.equal(doc.textBetween(ranges.get('quote').from, ranges.get('quote').to), '引用');
  assert.equal(doc.textBetween(ranges.get('table').from, ranges.get('table').to), '项目');
  assert.equal(ranges.get('span').blocks.length, 2);
});

test('changed editor document and invalid source ranges fail closed', () => {
  const original = '原正文。\n重复句。';
  assert.equal(paperIssueRanges(documentOf('新增一行\n'+original), original, [anchor('issue', 1)]).size, 0);
  assert.equal(paperIssueRanges(documentOf(original), original, [anchor('issue', 9)]).size, 0);
});

test('marked heading navigation uses model text and is independent of displayed issue digits', () => {
  const original = '# 1 目标标题\n正文';
  const doc = documentOf(original), anchors = [anchor('heading', 0)];
  const ranges = paperIssueRanges(doc, original, anchors);
  const decorations = paperIssueDecorations(doc, anchors, ranges, 'heading', () => {});
  assert.equal(decorations.find().length, 2);
  assert.equal(paperHeadingPosition(doc, '1 目标标题'), 0);
  assert.equal(paperHeadingPosition(doc, '11 目标标题'), null);
});

test('many source anchors retain exact occurrence without scanning every source span', () => {
  const original = Array.from({ length: 400 }, (_, i) => `段落 ${i}\n重复句。`).join('\n');
  const doc = documentOf(original);
  const anchors = Array.from({ length: 300 }, (_, i) => anchor(`issue-${i}`, i * 2 + 1));
  const ranges = paperIssueRanges(doc, original, anchors);
  assert.equal(ranges.size, 300);
  assert.ok(ranges.get('issue-299').from > ranges.get('issue-0').from);
  for (const range of ranges.values()) assert.equal(doc.textBetween(range.from, range.to), '重复句。');
});

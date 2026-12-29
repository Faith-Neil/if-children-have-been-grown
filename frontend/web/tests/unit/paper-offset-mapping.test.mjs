// 为什么有这个文件：回归 ISSUE-064 review——选区/光标偏移必须精确映射到 Markdown 原文。
// 旧算法序列化“文首到选区”截断片段量长度，遇加粗/表格/列表结构符号即错位；
// 新实现用完整序列化同趟产出的映射表，本测试用真实 ProseMirror schema 交叉校验位置算术。
import test from 'node:test';
import assert from 'node:assert/strict';
import { getSchema } from '@tiptap/core';
import { EditorState, TextSelection } from '@tiptap/pm/state';
import { wrapInList } from '@tiptap/pm/schema-list';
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


function wrapQuoteInList(markdown, listType) {
  const json = markdownToDoc(markdown);
  const doc = schema.nodeFromJSON(json);
  let state = EditorState.create({ schema, doc });
  state = state.apply(state.tr.setSelection(TextSelection.create(state.doc, 2, 2 + '甲方要求每月巡检'.length)));
  wrapInList(schema.nodes[listType])(state, tr => { state = state.apply(tr); });
  return state.doc.toJSON();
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

/** 与生产一致的选区边界换算：起点用 start 侧、终点用 end 侧。 */
function selectBounded(json, phrase, occurrence = 0) {
  const serial = serializeDocWithMapping(json);
  const positions = realTextPositions(json);
  const target = positions.filter(item => item.text.includes(phrase))[occurrence];
  assert.ok(target, `找不到文本节点: ${phrase}`);
  const index = target.text.indexOf(phrase);
  const from = pmPositionToMarkdownOffset(serial, target.pos + index, 'start');
  const to = pmPositionToMarkdownOffset(serial, target.pos + index + phrase.length, 'end');
  return { serial, from, to, text: serial.markdown.slice(from, to) };
}

test('选中完整加粗词：选区不吞入尾部闭合标记，替换后 ** 成对闭合', () => {
  const json = markdownToDoc('原文 **巡检记录** 结束');
  const { serial, from, to, text } = selectBounded(json, '巡检记录');
  assert.equal(text, '巡检记录', `选区应只含加粗文字本身，实际: ${JSON.stringify(text)}`);
  const replaced = serial.markdown.slice(0, from) + '专项检查' + serial.markdown.slice(to);
  assert.equal(replaced, '原文 **专项检查** 结束');
  assert.equal((replaced.match(/\*\*/g) || []).length, 2, '** 标记必须成对保留');
});

test('加粗在句尾无后继文本：完整选中同样不吞闭合标记', () => {
  const json = markdownToDoc('最终结论 **完全满足**');
  const { serial, from, to, text } = selectBounded(json, '完全满足');
  assert.equal(text, '完全满足');
  const replaced = serial.markdown.slice(0, from) + '部分满足' + serial.markdown.slice(to);
  assert.equal(replaced, '最终结论 **部分满足**');
});

test('普通文本紧邻加粗：选中加粗前的普通词不越界吞入加粗起始标记', () => {
  const json = markdownToDoc('请逐条响应招标文件要求');
  const { serial, from, to, text } = selectBounded(json, '响应');
  assert.equal(text, '响应');
  const replaced = serial.markdown.slice(0, from) + '应答' + serial.markdown.slice(to);
  assert.equal(replaced, '请逐条应答招标文件要求');
});

test('下划线词完整选中：替换后 <u></u> 标记闭合完整', () => {
  const json = markdownToDoc('本项 <u>关键指标</u> 已核对');
  const { serial, from, to, text } = selectBounded(json, '关键指标');
  assert.equal(text, '关键指标', `选区应只含下划线文字本身，实际: ${JSON.stringify(text)}`);
  const replaced = serial.markdown.slice(0, from) + '核心指标' + serial.markdown.slice(to);
  assert.equal(replaced, '本项 <u>核心指标</u> 已核对');
  assert.ok(replaced.includes('</u>'), '下划线闭合标记必须保留');
});

test('跨越加粗边界的选区：起点在普通文本、终点在加粗文本内，替换后标记闭合', () => {
  const json = markdownToDoc('原文 **巡检记录** 结束');
  const serial = serializeDocWithMapping(json);
  const positions = realTextPositions(json);
  const plain = positions.find(item => item.text.includes('原文'));
  const bold = positions.find(item => item.text.includes('巡检记录'));
  assert.ok(plain && bold);
  // 从「原」字开始，到加粗词「巡检」结束（不含「记录」）
  const from = pmPositionToMarkdownOffset(serial, plain.pos, 'start');
  const to = pmPositionToMarkdownOffset(serial, bold.pos + 2, 'end');
  const selected = serial.markdown.slice(from, to);
  assert.equal(selected, '原文 **巡检', `跨边界选区应含起始标记，实际: ${JSON.stringify(selected)}`);
  const replaced = serial.markdown.slice(0, from) + '新文 **抽查' + serial.markdown.slice(to);
  assert.equal(replaced, '新文 **抽查记录** 结束');
});

test('真实编辑器列表命令在引用块内生成有序/无序列表，文字、格式与映射完整保留', () => {
  for (const [listType, marker] of [['orderedList', '> 1. 甲方要求每月巡检'], ['bulletList', '> - 甲方要求每月巡检']]) {
    const json = wrapQuoteInList('> 甲方要求每月巡检', listType);
    assert.equal(docToMarkdown(json), marker);
    const roundTrip = docToMarkdown(markdownToDoc(marker));
    assert.equal(roundTrip, marker);
    const serial = serializeDocWithMapping(json);
    assert.equal(serial.markdown, marker);
    const real = realTextPositions(json);
    assert.equal(serial.segments.length, real.length);
    serial.segments.forEach((seg, index) => {
      assert.equal(seg.pmStart, real[index].pos);
      assert.equal(serial.markdown.slice(seg.mdStart, seg.mdStart + seg.length), real[index].text);
    });
  }
});

test('引用块内混合段落、有序列表和无序列表的加粗下划线格式往返保留', () => {
  const md = '> 甲方要求每月巡检\n> 1. **第一轮**\n> 2. 第二轮\n> - <u>补充</u>';
  const json = markdownToDoc(md);
  assert.equal(json.content?.[0]?.content?.[1]?.type, 'orderedList');
  assert.equal(json.content?.[0]?.content?.[2]?.type, 'bulletList');
  assert.equal(docToMarkdown(json), md);
  const serial = serializeDocWithMapping(json);
  assert.equal(serial.markdown, md);
  const real = realTextPositions(json);
  assert.equal(serial.segments.length, real.length);
  serial.segments.forEach((seg, index) => {
    assert.equal(seg.pmStart, real[index].pos);
    assert.equal(serial.markdown.slice(seg.mdStart, seg.mdStart + seg.length), real[index].text);
  });
});


test('引用有序列表保留起始编号 3，往返序列化与偏移映射不回退为 1', () => {
  const md = '> 3. 巡检要求\n> 4. 复核要求';
  const json = markdownToDoc(md);
  const list = json.content?.[0]?.content?.[0];
  assert.equal(list?.type, 'orderedList');
  assert.equal(list?.attrs?.start, 3);
  assert.equal(docToMarkdown(json), md);
  assert.equal(docToMarkdown(markdownToDoc(md)), md);
  const serial = serializeDocWithMapping(json);
  assert.equal(serial.markdown, md);
  const real = realTextPositions(json);
  assert.equal(serial.segments.length, real.length);
  serial.segments.forEach((seg, index) => {
    assert.equal(seg.pmStart, real[index].pos);
    assert.equal(serial.markdown.slice(seg.mdStart, seg.mdStart + seg.length), real[index].text);
  });
});

test('<br> 后的 ProseMirror 位置映射到 <br> 后的 Markdown 偏移', () => {
  const md = 'a<br>b';
  const json = markdownToDoc(md);
  const serial = serializeDocWithMapping(json);
  assert.equal(serial.markdown, md);
  assert.deepEqual(serial.segments, [
    { pmStart: 1, mdStart: 0, length: 1 },
    { pmStart: 3, mdStart: 5, length: 1 },
  ]);
  assert.equal(pmPositionToMarkdownOffset(serial, 3), 5);
  assert.equal(serial.markdown.slice(pmPositionToMarkdownOffset(serial, 3)), 'b');
});

test('noncanonical raw source maps duplicate text, aligned tables, irregular lists and CRLF to their exact occurrences', async () => {
  const { rawPaperSource } = await import('../../src/editor/paper-markdown.ts');
  const raw = [
    '#   1 总体方案   ',
    '',
    '',
    '3、 每月巡检',
    '9)  提交报告',
    '| 项目|响应 |',
    '| :--- | ---: |',
    '| 巡检 | **满足** |',
    '>  特殊引用',
    '重复要求',
    '重复要求',
  ].join('\r\n');
  const { document, serialization, blocks } = rawPaperSource(raw);
  assert.notEqual(docToMarkdown(document), raw);
  assert.equal(blocks.join('\r\n'), raw);
  const pm = realTextPositions(document);
  assert.equal(pm.length, serialization.segments.length);
  pm.forEach(({ pos, text }, i) => {
    const segment = serialization.segments[i];
    assert.equal(segment.pmStart, pos);
    assert.equal(raw.slice(segment.mdStart, segment.mdStart + segment.length), text);
  });
  const repeated = pm.filter(node => node.text === '重复要求');
  assert.equal(pmPositionToMarkdownOffset(serialization, repeated[1].pos, 'start'), raw.lastIndexOf('重复要求'));
  const table = pm.find(node => node.text === '满足');
  assert.equal(raw.slice(pmPositionToMarkdownOffset(serialization, table.pos, 'start'),
    pmPositionToMarkdownOffset(serialization, table.pos + table.text.length, 'end')), '满足');
});

test('a genuine edit preserves untouched noncanonical source blocks rather than serializing the entire chapter', async () => {
  const { rawPaperSource, preservePaperBlocks } = await import('../../src/editor/paper-markdown.ts');
  const raw = ['#  标题   ', '', '', '|事项|状态|', '|:---|---:|', '|巡检|正常|', '旧的说明。'].join('\r\n');
  const source = rawPaperSource(raw);
  const previous = schema.nodeFromJSON(source.document);
  const state = EditorState.create({ schema, doc: previous });
  const text = realTextPositions(source.document).at(-1);
  const edited = state.apply(state.tr.insertText('修改', text.pos, text.pos + 1)).doc;
  const identities = [], blocks = [];
  previous.forEach(node => identities.push(node));
  edited.forEach(node => blocks.push({ identity: node, json: node.toJSON() }));
  const result = preservePaperBlocks({ markdown: raw, blocks: source.blocks }, identities, blocks);
  assert.equal(result.markdown, raw.replace('旧的说明。', '修改的说明。'));
});

test('text inside an irregular numbered list or aligned table changes only the selected raw source, not other cells or item numbers', async () => {
  const { rawPaperTextSplice } = await import('../../src/editor/paper-markdown.ts');
  for (const raw of [
    '3、  每月巡检\n8) 每月报告',
    '|事项|结果 |\n|:---|---:|\n|每月巡检| 每月报告 |',
  ]) {
    const before = markdownToDoc(raw);
    const pm = schema.nodeFromJSON(before);
    const text = realTextPositions(before).find(node => node.text.includes('每月巡检'));
    const doc = EditorState.create({ schema, doc: pm });
    const transaction = doc.tr.insertText('季度', text.pos, text.pos + 2);
    const after = transaction.doc;
    assert.equal(rawPaperTextSplice(raw, before.content[0], after.child(0).toJSON(), text.pos, text.pos + 2, '季度'),
      raw.replace('每月巡检', '季度巡检'));
  }
});

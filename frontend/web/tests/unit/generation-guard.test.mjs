import test from 'node:test';
import assert from 'node:assert/strict';
import { generationConfirmation, hasFormalGenerationContent, pendingEmptySectionKeys } from '../../src/editor/generation-guard.ts';
const headings = [
  { number: '1', title: '总体', level: 1 },
  { number: '1.1', title: '甲节', task_id: 'a', level: 2 },
  { number: '1.2', title: '乙节', task_id: 'b', level: 2 },
  { number: '1.3', title: '丙节', task_id: 'c', level: 2 },
];
const skeleton = '服务方案\n1 总体\n1.1 甲节\n\n1.2 乙节\n1.3 丙节';
const formal = skeleton.replace('1.1 甲节\n', '1.1 甲节\n已经写好的正文。\n');
test('heading-only initial skeleton is not a regeneration', () => {
  assert.equal(hasFormalGenerationContent(skeleton, '服务方案', headings), false);
  assert.equal(generationConfirmation(skeleton, '服务方案', headings), null);
});
test('existing formal text requires explicit whole volume or relevant section confirmation', () => {
  assert.equal(generationConfirmation(formal, '服务方案', headings).okText, '重新生成整卷');
  assert.equal(generationConfirmation(formal, '服务方案', headings, 'a').okText, '重新生成本节');
  assert.equal(generationConfirmation(formal, '服务方案', headings, 'b'), null);
  assert.equal(generationConfirmation(formal, '服务方案', headings, 'unknown').okText, '重新生成本节');
});
test('continue only truly pending empty current sections, never generated/failed/remounted populated ones', () => {
  const tasks = [
    { task_id: 'a', generation_status: 'pending' },
    { task_id: 'b', generation_status: 'pending' },
    { task_id: 'c', generation_status: 'failed' },
    { task_id: 'old', generation_status: 'pending' },
  ];
  assert.deepEqual(pendingEmptySectionKeys(formal, headings, tasks), ['b']);
});

test('formatted headings preserve pending boundaries, offsets and initial skeleton semantics', () => {
  const tasks = headings.filter(h => h.task_id).map(h => ({ task_id: h.task_id, generation_status: 'pending' }));
  const content = '## **服务方案**\n# 1 总体\n## **1.1 甲节**\n\n### <u>1.2   乙节</u>\n已有正文。\n## 1.3 丙节';
  assert.deepEqual(pendingEmptySectionKeys(content, headings, tasks), ['a', 'c']);
  assert.equal(hasFormalGenerationContent(content.replace('已有正文。\n', ''), '服务方案', headings), false);
  assert.equal(generationConfirmation(content, '服务方案', headings, 'a'), null);
  assert.equal(generationConfirmation(content, '服务方案', headings, 'b').okText, '重新生成本节');
});

test('ordered continuation ignores an out-of-order formatted reference and refuses a genuinely ambiguous heading', () => {
  const tasks = headings.filter(h => h.task_id).map(h => ({ task_id: h.task_id, generation_status: 'pending' }));
  const content = '1 总体\n## **1.1 甲节**\n**1.3 丙节**\n既有交叉引用正文\n## 1.2 乙节\n已有正文。\n## **1.3 丙节**\n';
  assert.deepEqual(pendingEmptySectionKeys(content, headings, tasks), ['c']);
  assert.deepEqual(pendingEmptySectionKeys(content.replace('## **1.3 丙节**', '**1.3 丙节**\n## **1.3 丙节**'), headings, tasks), []);
});

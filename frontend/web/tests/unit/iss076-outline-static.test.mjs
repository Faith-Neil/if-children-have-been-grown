import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';

test('editor and outline wire identity warning, explicit confirm, removed tag and auto mount tag', () => {
  const editor = readFileSync(new URL('../../src/editor/EditorPage.tsx', import.meta.url), 'utf8');
  const outline = readFileSync(new URL('../../src/project/OutlineTreeView.tsx', import.meta.url), 'utf8');
  assert.match(editor, /identity_warnings/);
  assert.match(editor, /招标代理机构（只读）/);
  assert.match(editor, /acknowledge_scoring_missing/);
  assert.match(editor, /自动归入最匹配章节并确认/);
  assert.match(editor, /已删章节/);
  assert.match(outline, /sortUnassignedPool/);
  assert.match(outline, /自动挂载/);
});

// 为什么有这个测试：锁定目录编排模式切换的显示值与回退提示口径。
import test from 'node:test';
import assert from 'node:assert/strict';

import { outlineModeFallbackNotice, outlineModeOf } from '../../src/editor/outline-mode-core.ts';

test('outline mode uses explicit backend mode first and legacy source as fallback', () => {
  assert.equal(outlineModeOf({ outline_mode: 'scoring_mirror', outline_source: 'model' }), 'scoring_mirror');
  assert.equal(outlineModeOf({ outline_mode: 'topic', outline_source: 'scoring_mirror' }), 'topic');
  assert.equal(outlineModeOf({ outline_source: 'scoring_mirror' }), 'scoring_mirror');
  assert.equal(outlineModeOf({ outline_source: 'model' }), 'topic');
  assert.equal(outlineModeOf(null), 'topic');
});

test('fallback notice exposes backend reason only when requested mode is not achieved', () => {
  const outline = { outline_mode: 'topic', outline_mode_reason: '评分表缺少评审细则，不能形成镜像目录。' };
  assert.equal(outlineModeFallbackNotice('scoring_mirror', outline), '评分表缺少评审细则，不能形成镜像目录。');
  assert.equal(outlineModeFallbackNotice('topic', outline), '');
  assert.equal(outlineModeFallbackNotice('scoring_mirror', { outline_mode: 'scoring_mirror' }), '');
  assert.equal(outlineModeFallbackNotice('scoring_mirror', { outline_mode: 'topic' }), '评分镜像条件不足，已按主题编排生成目录。');
});

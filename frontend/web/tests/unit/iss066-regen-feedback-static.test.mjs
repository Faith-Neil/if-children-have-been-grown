// 为什么有这个文件：用静态契约守住覆盖视图重生成反馈闭环的关键接线。
// 它解决什么问题：防止按钮点击后重新退回“无生成态、无自动复检刷新、无查看新正文入口”。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('覆盖视图重生成包含生成中、终态跟踪、重拉质量与查看新正文接线', () => {
  const source = readFileSync(new URL('../../src/project/CoverageView.tsx', import.meta.url), 'utf8');
  assert.ok(source.includes('setRunningKeys(keys)'), '点击后必须立即进入生成中并禁用重复点击');
  assert.ok(source.includes('setBatchProgress(emptyBatchProgress(keys.length))'), '必须立即展示批量进度');
  assert.ok(source.includes("raw.event === 'section.failed'"), '必须跟踪单节失败终态与原因');
  assert.ok(source.includes("raw.event === 'volume.failed'"), '必须跟踪整卷提交失败终态与原因');
  assert.ok(source.includes('const fresh = await reload()'), '任务完成后必须重新拉取最新工作流/覆盖/质量结果');
  assert.ok(source.includes('buildRegenerationFeedback(keys, beforeQuality, fresh?.technical_quality'), '必须用重拉后的 technical_quality 生成复检结论');
  assert.ok(source.includes('data-testid="coverage-regen-feedback"'), '必须展示重新生成与复检结果提示条');
  assert.ok(source.includes('data-testid={`coverage-view-new-${item.key}`}'), '必须提供查看新正文入口');
  assert.ok(source.includes('查看新正文'), '查看入口文案必须明确');
});

test('未挂载条款不可勾选且反馈必须由服务端 fanout、section.done 与 volume.done 共同确认', () => {
  const view = readFileSync(new URL('../../src/project/CoverageView.tsx', import.meta.url), 'utf8');
  assert.ok(view.includes("raw.event === 'sections.fanout'"), '必须读取服务端确认的生成目标');
  assert.ok(view.includes("raw.event === 'section.done'"), '必须读取单节完成事件');
  assert.ok(view.includes("raw.event === 'volume.done'"), '必须读取落库提交完成事件');
  assert.ok(view.includes("serverTargets.has(key) && doneSections.has(key)"), '成功必须同时命中服务端目标与单节完成事件');
  assert.ok(view.includes('volumeDone && serverTargets.has(key)'), '成功必须以 volume.done 落库提交为前提');
  assert.ok(view.includes("item.generated && ("), '未生成或跳过项不得渲染查看新正文按钮');

  const panel = readFileSync(new URL('../../src/project/CoverageQualityPanel.tsx', import.meta.url), 'utf8');
  assert.ok(panel.includes('canRegenerateQualityHit(hit)'), '质量面板必须使用可重生成目标判定');
  assert.ok(panel.includes('disabled={!targetable || busy || running}'), '未挂载条款不得进入批量勾选集合');
  assert.ok(panel.includes('onClick={() => targetable && onRegenerate([key])}'), '未挂载条款不得触发单节重生成');
});

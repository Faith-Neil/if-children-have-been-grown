// 为什么有这个文件：用静态契约守住覆盖视图重生成反馈闭环与红线台接线。
// 它解决什么问题：防止按钮点击后重新退回“无生成态、无刷新、无查看新正文入口”，也防止任务级告警回填复活。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('覆盖视图重生成包含生成中、终态跟踪、刷新与查看新正文接线', () => {
  const source = readFileSync(new URL('../../src/project/CoverageView.tsx', import.meta.url), 'utf8');
  assert.ok(source.includes('setRunningKeys(keys)'), '点击后必须立即进入生成中并禁用重复点击');
  assert.ok(source.includes('setBatchProgress(emptyBatchProgress(keys.length))'), '必须立即展示批量进度');
  assert.ok(source.includes("raw.event === 'section.failed'"), '必须跟踪单节失败终态与原因');
  assert.ok(source.includes("raw.event === 'volume.failed'"), '必须跟踪整卷提交失败终态与原因');
  assert.ok(source.includes('await reload()'), '任务完成后必须重新拉取最新工作流/覆盖/红线台结果');
  assert.ok(source.includes('buildRegenerationFeedback(keys, failures, outcomes)'), '复检结论不得再依赖 technical_quality');
  assert.ok(source.includes('data-testid="coverage-regen-feedback"'), '必须展示重新生成结果提示条');
  assert.ok(source.includes('data-testid={`coverage-view-new-${item.key}`}'), '必须提供查看新正文入口');
  assert.ok(source.includes('查看新正文'), '查看入口文案必须明确');
});

test('未确认目标仍由服务端 fanout、section.done 与 volume.done 共同确认', () => {
  const view = readFileSync(new URL('../../src/project/CoverageView.tsx', import.meta.url), 'utf8');
  assert.ok(view.includes("raw.event === 'sections.fanout'"), '必须读取服务端确认的生成目标');
  assert.ok(view.includes("raw.event === 'section.done'"), '必须读取单节完成事件');
  assert.ok(view.includes("raw.event === 'volume.done'"), '必须读取落库提交完成事件');
  assert.ok(view.includes("serverTargets.has(key) && doneSections.has(key)"), '成功必须同时命中服务端目标与单节完成事件');
  assert.ok(view.includes('volumeDone && serverTargets.has(key)'), '成功必须以 volume.done 落库提交为前提');
  assert.ok(view.includes("item.generated && ("), '未生成或跳过项不得渲染查看新正文按钮');
});

test('覆盖视图已切换为三栏红线台，任务级告警回填与质量 8 条用户面不得复活', () => {
  const view = readFileSync(new URL('../../src/project/CoverageView.tsx', import.meta.url), 'utf8');
  const panel = readFileSync(new URL('../../src/project/CoverageQualityPanel.tsx', import.meta.url), 'utf8');
  const core = readFileSync(new URL('../../src/project/coverage-quality-core.ts', import.meta.url), 'utf8');
  assert.ok(view.includes('board={workspace.redline_board}'), '覆盖视图必须消费后端红线台');
  assert.ok(panel.includes('data-testid="redline-board"'), '面板必须暴露红线台测试锚点');
  assert.ok(panel.includes('data-testid={`redline-action-${group.action.kind}`}'), '红线台必须按动作类型暴露测试锚点');
  assert.ok(panel.includes("action.kind === 'decide_commitment'"), '红线台必须保留承诺拍板动作分发');
  assert.ok(view.includes('<CommitmentDrawer'), '承诺拍板动作必须接通承诺抽屉');
  assert.ok(view.includes("navigate('/library')"), '企业资料动作必须跳转全局资料库路由，而不是不存在的项目页签');
  assert.ok(panel.includes('onDismissWarning'), '红线台必须暴露任务级警示人工消警入口');
  assert.ok(panel.includes('redline-dismiss-'), '红线台消警按钮必须保留测试锚点');
  assert.ok(view.includes('verify-warnings/dismiss'), '红线台必须调用既有任务级警示消警端点');
  assert.ok(view.includes('warnings: [warning]'), '红线台消警必须按原警示原文与 task_id 精确提交');
  for (const source of [view, panel, core]) {
    assert.ok(!source.includes('rowsWithDerivedWarnings'), '不得再把任务级告警复制回覆盖行');
    assert.ok(!source.includes('qualityHitsForSection'), '不得再按质量 8 条命中构造修改入口');
    assert.ok(!source.includes('workspace.technical_quality'), '不得再消费质量 8 条用户面');
  }
});

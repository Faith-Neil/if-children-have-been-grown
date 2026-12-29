// 为什么有这个文件：核对技术分册按节流式写入时，各节文字不串、停止会断开、高频增量会合并。
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  applySectionEvent,
  assembleVolume,
  createDeltaCoalescer,
  emptyVolumeStream,
  leafKey,
  parseSectionEvent,
  runSectionVolumeStream,
  SECTION_QUEUED_HINT,
  SECTION_WAITING_HINT,
  streamProgressNotice,
  technicalVolumeStreamPath,
} from '../../src/editor/section-stream.ts';

const headings = [
  { level: 1, number: '1', title: '总体', requirement_id: null, task_id: null },
  { level: 2, number: '1.1', title: '巡检', requirement_id: 'r1', task_id: 't-inspect' },
  { level: 2, number: '1.2', title: '主机', requirement_id: 'r2', task_id: 't-host' },
];

const base = '1 总体\n\n1.1 巡检\n旧巡检\n\n1.2 主机\n旧主机\n';

function frame(event) {
  return `event: ${event.event}\ndata: ${JSON.stringify(event)}\n\n`;
}

function sseResponse(text) {
  const encoder = new TextEncoder();
  return new Response(new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode(text));
      controller.close();
    },
  }), { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
}

test('leaf key prefers task id, then requirement id, then number', () => {
  assert.equal(leafKey({ task_id: 't1', requirement_id: 'r1', number: '1.1' }), 't1');
  assert.equal(leafKey({ task_id: '  ', requirement_id: 'r1', number: '1.1' }), 'r1');
  assert.equal(leafKey({ task_id: null, requirement_id: null, number: '1.1' }), '1.1');
  assert.equal(technicalVolumeStreamPath('p/1'), '/api/v1/projects/p%2F1/technical-volume/stream');
});

test('parallel deltas stay in their own sections', () => {
  let state = emptyVolumeStream();
  state = applySectionEvent(state, { event: 'section.started', section_id: 't-inspect', title: '巡检' });
  state = applySectionEvent(state, { event: 'section.started', section_id: 't-host', title: '主机' });
  state = applySectionEvent(state, { event: 'section.delta', section_id: 't-host', text: '乙' });
  state = applySectionEvent(state, { event: 'section.delta', section_id: 't-inspect', text: '甲' });
  state = applySectionEvent(state, { event: 'section.delta', section_id: 't-host', text: '二' });
  const shown = assembleVolume(headings, base, state.sections);
  assert.match(shown, /1\.1 巡检\n甲\n/);
  assert.match(shown, /1\.2 主机\n乙二\n/);
  assert.equal(shown.includes('甲二'), false);
  assert.equal(shown.includes('乙甲'), false);
  assert.equal(state.sections['t-inspect'].text, '甲');
  assert.equal(state.sections['t-host'].text, '乙二');
});

test('section done replaces that section and leaves the neighbor', () => {
  let state = applySectionEvent(emptyVolumeStream(), { event: 'section.delta', section_id: 't-inspect', text: '半' });
  state = applySectionEvent(state, { event: 'section.delta', section_id: 't-host', text: '主机句' });
  state = applySectionEvent(state, { event: 'section.done', section_id: 't-inspect', text: '巡检全文' });
  state = applySectionEvent(state, { event: 'section.delta', section_id: 't-inspect', text: '迟到' });
  const shown = assembleVolume(headings, base, state.sections);
  assert.match(shown, /1\.1 巡检\n巡检全文\n/);
  assert.match(shown, /1\.2 主机\n主机句\n/);
  assert.equal(shown.includes('迟到'), false);
  assert.equal(shown.includes('半'), false);
});

test('cancelled section keeps its old body', () => {
  let state = applySectionEvent(emptyVolumeStream(), { event: 'section.delta', section_id: 't-inspect', text: '新巡检' });
  state = applySectionEvent(state, { event: 'section.delta', section_id: 't-host', text: '新主机' });
  state = applySectionEvent(state, { event: 'section.cancelled', section_id: 't-inspect' });
  const shown = assembleVolume(headings, base, state.sections);
  assert.match(shown, /1\.1 巡检\n旧巡检\n/);
  assert.match(shown, /1\.2 主机\n新主机\n/);
});

test('fanout shows queued hint and started shows waiting until first delta', () => {
  let state = applySectionEvent(emptyVolumeStream(), {
    event: 'sections.fanout',
    concurrency: 1,
    section_ids: ['t-inspect', 't-host'],
  });
  let shown = assembleVolume(headings, base, state.sections);
  assert.match(shown, new RegExp(`1\\.1 巡检\\n${SECTION_QUEUED_HINT}`));
  assert.match(shown, new RegExp(`1\\.2 主机\\n${SECTION_QUEUED_HINT}`));
  assert.match(streamProgressNotice(state, headings), /排队 2 节/);

  state = applySectionEvent(state, { event: 'section.started', section_id: 't-inspect', title: '巡检' });
  shown = assembleVolume(headings, base, state.sections);
  assert.match(shown, new RegExp(`1\\.1 巡检\\n${SECTION_WAITING_HINT}`));
  assert.match(shown, new RegExp(`1\\.2 主机\\n${SECTION_QUEUED_HINT}`));
  assert.match(streamProgressNotice(state, headings), /正在写：巡检/);
  assert.match(streamProgressNotice(state, headings), /排队 1 节/);

  state = applySectionEvent(state, { event: 'section.delta', section_id: 't-inspect', text: '正文' });
  shown = assembleVolume(headings, base, state.sections);
  assert.match(shown, /1\.1 巡检\n正文\n/);
  assert.equal(shown.includes(SECTION_WAITING_HINT), false);
});

test('coalescer keeps sections apart and merges repeats', () => {
  const coalescer = createDeltaCoalescer();
  coalescer.add('t-inspect', '甲');
  coalescer.add('t-host', '乙');
  coalescer.add('t-inspect', '丙');
  coalescer.drop('t-host');
  assert.deepEqual(coalescer.drain(), [{ section_id: 't-inspect', text: '甲丙' }]);
  assert.deepEqual(coalescer.drain(), []);
});

test('unknown event is ignored', () => {
  assert.equal(parseSectionEvent({ event: 'job.progress', text: 'x' }), null);
  assert.equal(parseSectionEvent('nope'), null);
  const parsed = parseSectionEvent({ event: 'section.delta', section_id: 't-inspect', text: '甲' });
  assert.deepEqual(parsed, { event: 'section.delta', section_id: 't-inspect', text: '甲' });
});

test('stream paints each section once per frame and sends auth', async context => {
  const bodies = [
    frame({ event: 'sections.fanout', concurrency: 3, section_ids: ['t-inspect', 't-host'] }),
    frame({ event: 'section.started', section_id: 't-inspect', title: '巡检' }),
    frame({ event: 'section.delta', section_id: 't-inspect', text: '甲' }),
    frame({ event: 'section.delta', section_id: 't-host', text: '乙' }),
    frame({ event: 'section.delta', section_id: 't-inspect', text: '丙' }),
    frame({ event: 'section.done', section_id: 't-inspect', text: '甲丙' }),
    frame({ event: 'section.done', section_id: 't-host', text: '乙' }),
    frame({ event: 'volume.done', chapter_id: 'ch-1', revision: 8, failed: [], replay: false }),
  ].join('');
  let schedules = 0;
  context.mock.method(globalThis, 'fetch', async (path, options) => {
    assert.equal(path, '/api/v1/projects/proj/technical-volume/stream');
    assert.equal(options.method, 'POST');
    assert.equal(options.headers.Authorization, 'Bearer synthetic-session');
    assert.equal(options.headers.Accept, 'text/event-stream');
    assert.equal(options.headers['If-Match'], '4');
    assert.match(options.headers['Idempotency-Key'], /^[0-9a-f-]{36}$/);
    assert.equal(options.signal.aborted, false);
    assert.deepEqual(JSON.parse(options.body), {});
    return sseResponse(bodies);
  });
  const paints = [];
  const outcome = await runSectionVolumeStream({
    projectId: 'proj',
    token: 'synthetic-session',
    revision: 4,
    headings,
    baseContent: base,
    signal: new AbortController().signal,
    schedule: () => { schedules += 1; },
    onText: markdown => { paints.push(markdown); },
  });
  assert.equal(schedules, 1);
  assert.equal(outcome.phase, 'done');
  assert.equal(outcome.chapterId, 'ch-1');
  assert.equal(outcome.revision, 8);
  const last = paints[paints.length - 1];
  assert.match(last, /1\.1 巡检\n甲丙\n/);
  assert.match(last, /1\.2 主机\n乙\n/);
  assert.equal(last.includes('旧主机'), false);
  assert.equal(last.includes('旧巡检'), false);
});

test('resubscribing reads the session by job id and marks the backlog before live', async context => {
  const bodies = [
    frame({ event: 'session.started', job_id: 'job-7' }),
    frame({ event: 'sections.fanout', concurrency: 3, section_ids: ['t-inspect', 't-host'] }),
    frame({ event: 'section.delta', section_id: 't-inspect', text: '已写' }),
    frame({ event: 'session.live' }),
    frame({ event: 'section.delta', section_id: 't-inspect', text: '新字' }),
    frame({ event: 'section.done', section_id: 't-inspect', text: '已写新字' }),
    frame({ event: 'section.done', section_id: 't-host', text: '乙' }),
    frame({ event: 'volume.done', chapter_id: 'ch-1', revision: 9, failed: [], replay: false }),
  ].join('');
  context.mock.method(globalThis, 'fetch', async (path, options) => {
    assert.equal(path, '/api/v1/jobs/job-7/section-events');
    assert.equal(options.method, 'GET');
    assert.equal(options.body, undefined);
    assert.equal(options.headers.Authorization, 'Bearer synthetic-session');
    assert.equal(options.headers['If-Match'], undefined);
    assert.equal(options.headers['Idempotency-Key'], undefined);
    return sseResponse(bodies);
  });
  const paints = [];
  const outcome = await runSectionVolumeStream({
    projectId: 'proj',
    token: 'synthetic-session',
    jobId: 'job-7',
    headings,
    baseContent: base,
    signal: new AbortController().signal,
    schedule: run => { run(); },
    onText: (markdown, state) => { paints.push({ markdown, live: state.live, jobId: state.jobId }); },
  });
  assert.equal(outcome.phase, 'done');
  assert.equal(outcome.jobId, 'job-7');
  const backlog = paints.find(item => item.markdown.includes('1.1 巡检\n已写\n'));
  assert.equal(backlog.live, false);
  const live = paints.find(item => item.markdown.includes('已写新字'));
  assert.equal(live.live, true);
  assert.ok(paints.every(item => item.jobId === 'job-7'));
});

test('session events are parsed and others still dropped', () => {
  assert.deepEqual(parseSectionEvent({ event: 'session.started', job_id: 'job-1' }), { event: 'session.started', job_id: 'job-1' });
  assert.equal(parseSectionEvent({ event: 'session.started' }), null);
  assert.deepEqual(parseSectionEvent({ event: 'session.live' }), { event: 'session.live' });
});

test('abort rejects and does not finish the volume', async context => {
  const controller = new AbortController();
  context.mock.method(globalThis, 'fetch', async (_path, options) => {
    assert.equal(options.signal, controller.signal);
    controller.abort();
    throw Object.assign(new Error('The operation was aborted'), { name: 'AbortError' });
  });
  const paints = [];
  await assert.rejects(runSectionVolumeStream({
    projectId: 'proj',
    token: 'synthetic-session',
    revision: 4,
    headings,
    baseContent: base,
    signal: controller.signal,
    onText: markdown => { paints.push(markdown); },
  }), error => error.name === 'AbortError');
  assert.equal(controller.signal.aborted, true);
  assert.deepEqual(paints, []);
});

test('task patched stages are parsed, retained, and mapped to the active writing section', async () => {
  const { activeStreamStage, hasVisibleStreamText, streamingStageLabel } = await import('../../src/editor/section-stream.ts');
  assert.deepEqual(parseSectionEvent({ event: 'task.patched', task_id: 't-inspect', stage: 'retrieve' }), {
    event: 'task.patched',
    task_id: 't-inspect',
    stage: 'retrieve',
  });
  let state = applySectionEvent(emptyVolumeStream(), { event: 'sections.fanout', concurrency: 2, section_ids: ['t-inspect', 't-host'] });
  state = applySectionEvent(state, { event: 'section.started', section_id: 't-inspect', title: '巡检' });
  state = applySectionEvent(state, { event: 'task.patched', task_id: 't-inspect', stage: 'retrieve' });
  assert.equal(activeStreamStage(state), 'retrieve');
  assert.equal(hasVisibleStreamText(state), false);
  state = applySectionEvent(state, { event: 'task.patched', task_id: 't-inspect', stage: 'write_section' });
  state = applySectionEvent(state, { event: 'section.delta', section_id: 't-inspect', text: '正文' });
  assert.equal(activeStreamStage(state), 'write_section');
  assert.equal(hasVisibleStreamText(state), true);
  assert.equal(streamingStageLabel('retrieve'), '正在检索招标与知识库资料…');
  assert.equal(streamingStageLabel('deviate'), '正在核对偏离要求…');
  assert.equal(streamingStageLabel('write_section'), '正在撰写本节正文…');
});

test('concurrent sections show the freshest patched stage, not fanout order', async () => {
  const { activeStreamStage } = await import('../../src/editor/section-stream.ts');
  let state = applySectionEvent(emptyVolumeStream(), { event: 'sections.fanout', concurrency: 2, section_ids: ['t-a', 't-b'] });
  state = applySectionEvent(state, { event: 'section.started', section_id: 't-a', title: '甲节' });
  state = applySectionEvent(state, { event: 'section.started', section_id: 't-b', title: '乙节' });
  // t-b 先汇报检索，t-a 随后汇报撰写。旧逻辑按扇出顺序倒查永远偏向 t-b（显示 retrieve），
  // 正确行为是按事件到达序：t-a 的 write_section 才是最新进度。
  state = applySectionEvent(state, { event: 'task.patched', task_id: 't-b', stage: 'retrieve' });
  state = applySectionEvent(state, { event: 'task.patched', task_id: 't-a', stage: 'write_section' });
  assert.equal(activeStreamStage(state), 'write_section');
  // t-b 随后汇报偏离核对，最新事件再次刷新胶囊。
  state = applySectionEvent(state, { event: 'task.patched', task_id: 't-b', stage: 'deviate' });
  assert.equal(activeStreamStage(state), 'deviate');
  // t-b 完成后，t-a 仍在写：取最近汇报的写作中节，是 t-a 的撰写而不是 t-b 的旧偏离。
  state = applySectionEvent(state, { event: 'section.done', section_id: 't-b', text: '乙节正文' });
  assert.equal(activeStreamStage(state), 'write_section');
  // 两节都完成后没有写作节，兜底取最近一次汇报（t-b 的 deviate）而不是对象键序。
  state = applySectionEvent(state, { event: 'section.done', section_id: 't-a', text: '甲节正文' });
  assert.equal(activeStreamStage(state), 'deviate');
});

/* ---------- ISSUE-071：volume.circuit_open 失败态闭环 ---------- */

test('circuit_open parses into a typed event with backend message', () => {
  const parsed = parseSectionEvent({
    event: 'volume.circuit_open',
    message: '连续 3 节模型连接失败，判定模型服务中断或不可用；剩余章节不再重试，请检查模型服务状态后重新生成失败章节。',
  });
  assert.equal(parsed?.event, 'volume.circuit_open');
  assert.match(parsed?.message ?? '', /模型服务/);
  // 缺 message 时兜底为明确的模型中断提示，绝不为空串
  const fallback = parseSectionEvent({ event: 'volume.circuit_open' });
  assert.match(fallback?.message ?? '', /模型服务/);
});

test('circuit_open ends the streaming phase immediately with the honest reason', () => {
  let state = applySectionEvent(emptyVolumeStream(), { event: 'sections.fanout', concurrency: 1, section_ids: ['t-inspect', 't-host'] });
  state = applySectionEvent(state, { event: 'section.started', section_id: 't-inspect', title: '巡检' });
  assert.equal(state.phase, 'streaming');
  const reason = '连续 3 节模型连接失败，判定模型服务中断或不可用；剩余章节不再重试，请检查模型服务状态后重新生成失败章节。';
  state = applySectionEvent(state, { event: 'volume.circuit_open', message: reason });
  // 加载态必须立即终结：熔断后剩余章节必然全部跳过，继续显示“生成中”是欺骗
  assert.equal(state.phase, 'failed');
  assert.equal(state.message, reason);
  // 后续 section.failed/volume.done 不再改写失败结论
  state = applySectionEvent(state, { event: 'section.failed', section_id: 't-inspect', message: 'x' });
  state = applySectionEvent(state, { event: 'volume.done', chapter_id: 'ch-1', revision: 3, failed: ['t-inspect'], replay: false });
  assert.equal(state.phase, 'failed');
  assert.equal(state.message, reason);
});

test('stream with circuit_open resolves failed and stops the loading state', async context => {
  const bodies = [
    frame({ event: 'session.started', job_id: 'job-9' }),
    frame({ event: 'sections.fanout', concurrency: 1, section_ids: ['t-inspect', 't-host'] }),
    frame({ event: 'session.live' }),
    frame({ event: 'section.failed', section_id: 't-inspect', message: '模型服务连接中断或不可用，请检查模型服务状态后重试。' }),
    frame({ event: 'volume.circuit_open', message: '连续 2 节模型连接失败，判定模型服务中断或不可用；剩余章节不再重试，请检查模型服务状态后重新生成失败章节。' }),
    frame({ event: 'section.failed', section_id: 't-host', message: '模型服务连接中断或不可用，请检查模型服务状态后重试。' }),
    frame({ event: 'volume.done', chapter_id: 'ch-1', revision: 4, failed: ['t-inspect', 't-host'], replay: false }),
  ].join('');
  context.mock.method(globalThis, 'fetch', async () => sseResponse(bodies));
  const outcome = await runSectionVolumeStream({
    projectId: 'proj',
    token: 'synthetic-session',
    revision: 4,
    headings,
    baseContent: base,
    signal: new AbortController().signal,
    schedule: () => {},
    onText: () => {},
  });
  assert.equal(outcome.phase, 'failed');
  assert.match(outcome.message, /模型服务中断或不可用/);
  assert.match(outcome.message, /重新生成失败章节/);
});

test('live preview uses the uniquely ordered formatted heading, never an earlier reference', () => {
  const hs = [
    { number: '1', title: '实施', task_id: 'a' },
    { number: '2', title: '保障', task_id: 'b' },
    { number: '3', title: '验收', task_id: 'c' },
  ];
  const original = '## 1 实施\n**3 验收**\n人工正文\n## 2 保障\n既有正文\n## **3 验收**\n';
  const state = applySectionEvent(emptyVolumeStream(), { event: 'section.done', section_id: 'c', text: '真正的验收正文' });
  assert.equal(assembleVolume(hs, original, state.sections), original + '真正的验收正文\n');
  const ambiguous = original.replace('## **3 验收**', '**3 验收**\n## **3 验收**');
  assert.equal(assembleVolume(hs, ambiguous, state.sections), ambiguous);
});

test('only explicit full generation rebuilds a mismatched nonempty preview; partial, retry and rejoin retain the source', async context => {
  const mismatch = '旧目录\n原稿需保留。\n';
  const events = [
    frame({ event: 'session.started', job_id: 'job-preview-scope' }),
    // Even a fanout of every leaf does not establish full regeneration authorization.
    frame({ event: 'sections.fanout', concurrency: 2, section_ids: ['t-inspect', 't-host'] }),
    frame({ event: 'session.live' }),
    frame({ event: 'section.delta', section_id: 't-inspect', text: '新巡检正文' }),
    frame({ event: 'section.done', section_id: 't-inspect', text: '新巡检正文' }),
    frame({ event: 'volume.done', chapter_id: 'ch-1', revision: 8, failed: [], replay: false }),
  ].join('');
  context.mock.method(globalThis, 'fetch', async () => sseResponse(events));
  for (const [scope, allow] of [
    [{}, true],
    [{ section: 't-inspect' }, false],
    [{ sections: ['t-inspect', 't-host'] }, false],
    [{ retryFailed: true }, false],
    [{ jobId: 'job-preview-scope' }, false],
  ]) {
    const paints = [];
    const result = await runSectionVolumeStream({
      projectId: 'proj', token: 'synthetic-session', revision: 4, headings,
      baseContent: mismatch, signal: new AbortController().signal,
      schedule: run => { run(); }, onText: markdown => paints.push(markdown),
      ...scope,
    });
    assert.equal(result.phase, 'done');
    assert.ok(paints.length);
    if (allow) {
      assert.ok(paints.some(markdown => markdown.includes('1.1 巡检\n新巡检正文')));
      assert.ok(!paints.at(-1).includes('原稿需保留'));
    } else {
      assert.ok(paints.every(markdown => markdown === mismatch));
    }
  }
});

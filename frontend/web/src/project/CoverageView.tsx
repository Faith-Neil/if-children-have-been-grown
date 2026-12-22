// 为什么有这个文件：技术分册导出前质检台，对齐 Requirement→ResponseTask 架构。
// 它解决什么问题：按章节聚合负偏离、生成失败、废标待核与核验警示，形成生成→质检消警→导出闭环。

import React, { useEffect, useMemo, useState } from 'react';
import { Alert, Button, Card, Collapse, Empty, Input, Popover, Segmented, Space, Tag, Tooltip } from 'antd';
import { useProject } from '../app/context.tsx';
import { newIdempotencyKey, streamEvents } from '../shared/api.ts';
import type { CoverageRag, CoverageRow, RedlineBoardGroup } from '../shared/types.ts';
import { technicalVolumeSessionPath, technicalVolumeStreamPath } from '../editor/section-stream.ts';
import { coverageInstruction, storePrefill } from '../editor/technical-assistant.ts';
import { activeVolumeSession } from '../status/generation-session.ts';
import {
  coverageLabel, coverageState, coverageStats, effectiveResponseType, failureReasonLabel, mergeTaskPatch, parseTaskPatched, patchRows, ragLabel,
  responseTypeSourceLabel, type CoveragePatches, ragSourceLabel } from './coverage-live.ts';
import { parseHonesty } from './parse-honesty.ts';
import { filteredClauseLabel, filteredClauseRows } from './filtered-clauses.ts';
import { CoverageQualityPanel } from './CoverageQualityPanel.tsx';
import { CommitmentDrawer } from '../editor/CommitmentDrawer.tsx';
import {
  buildRegenerationFeedback,
  emptyBatchProgress,
  reduceBatchProgress,
  sectionStreamRequestBody,
  type BatchStreamProgress,
  type RegenerationFeedback,
  type RegenerationOutcome,
} from './coverage-quality-core.ts';
import {
  consumeCoverageFocus,
  coverageQcCounts,
  groupCoverageRows,
  rowAttentionReasons,
  rowsForFocus,
  type CoverageChapterGroup,
  type CoverageFocus,
} from './coverage-qc.ts';

const RISK_LABEL: Record<string, string> = {
  critical: '废标风险',
  high: '高',
  medium: '中',
  low: '低',
};

const ENDED = new Set(['volume.done', 'volume.cancelled', 'volume.failed']);

export function stateColor(row: CoverageRow): string {
  const state = coverageState(row);
  if (state === 'failed') return 'error';
  if (state === 'generating') return 'processing';
  if (state === 'pending') return 'default';
  const type = effectiveResponseType(row);
  if (type === 'deviate') return 'orange';
  if (type === 'exceed') return 'blue';
  if (type === 'pending_review') return 'gold';
  if (!type) return 'default';
  return 'success';
}

function groupState(group: CoverageChapterGroup): { color: string; label: string } {
  if (group.failedCount) return { color: 'error', label: '生成失败' };
  if (group.rows.some(row => coverageState(row) === 'generating')) return { color: 'processing', label: '生成中' };
  if (!group.respondedCount) return { color: 'default', label: '待生成' };
  if (!group.confirmed) return { color: 'gold', label: '待确认' };
  return { color: 'success', label: '已确认' };
}

/** 订阅进行中的技术卷生成会话，按 task.patched 累积行补丁；会话结束后由工作区刷新接手。 */
function useSessionPatches(): CoveragePatches {
  const { workspace, token, reload } = useProject();
  const sessionId = activeVolumeSession(workspace.jobs, workspace.project.id)?.id ?? '';
  const [live, setLive] = useState<{ sessionId: string; patches: CoveragePatches }>({ sessionId: '', patches: {} });
  useEffect(() => {
    if (!sessionId || !token) return;
    const controller = new AbortController();
    let patches: CoveragePatches = {};
    setLive({ sessionId, patches });
    void streamEvents(technicalVolumeSessionPath(sessionId), token, undefined, raw => {
      const patch = parseTaskPatched(raw);
      if (patch) {
        const next = mergeTaskPatch(patches, patch);
        if (next !== patches) {
          patches = next;
          setLive({ sessionId, patches });
        }
        return;
      }
      const name = (raw as { event?: unknown }).event;
      if (typeof name !== 'string' || !ENDED.has(name)) return;
      if (name !== 'volume.done') setLive({ sessionId, patches: {} });
      void reload().catch(() => undefined);
    }, controller.signal).catch(() => undefined);
    return () => controller.abort();
  }, [sessionId, token]);
  return live.sessionId === sessionId ? live.patches : {};
}

function RagCell({ rag }: { rag?: CoverageRag | null }) {
  const color = rag?.status === 'hit' ? 'green' : rag?.status === 'failed' ? 'red' : 'default';
  const detail = rag ? (
    <div style={{ maxWidth: 360 }}>
      <div className="muted">检索词：{rag.query || '—'}</div>
      {(rag.top ?? []).map((item, index) => (
        <div key={index}>{ragSourceLabel(item.dataset_kind)} · {item.name || '未命名'}</div>
      ))}
      {rag.searched_at && <div className="muted">{rag.searched_at}</div>}
    </div>
  ) : null;
  const tag = <Tag color={color}>{ragLabel(rag)}</Tag>;
  return detail ? <Popover content={detail} title="知识库检索">{tag}</Popover> : tag;
}

function RequirementLine({ row, onOpenEditor }: { row: CoverageRow; onOpenEditor: (row: CoverageRow) => void }) {
  const attention = rowAttentionReasons(row);
  return (
    <div className="coverage-requirement-row" data-testid={`coverage-row-${row.requirement_id}`}>
      <div className="coverage-requirement-main">
        <Tooltip title={row.text} placement="topLeft">
          <div className="coverage-cell-text">{row.text}</div>
        </Tooltip>
        <div className="coverage-requirement-meta">
          <Tag color={stateColor(row)} data-testid={`coverage-state-${row.requirement_id}`}>{coverageLabel(row)}</Tag>
          {responseTypeSourceLabel(row.response_type_source) && (
            <Tag color={row.response_type_source === 'manual' ? 'purple' : 'cyan'} data-testid={`coverage-response-source-${row.requirement_id}`}>
              {responseTypeSourceLabel(row.response_type_source)}
            </Tag>
          )}
          {row.response_status === 'confirmed' && <Tag color="green">已人工确认</Tag>}
          {row.kind === 'scoring' && row.score_item && <Tag color="blue">{row.score_item}{row.score != null ? ` ${row.score}分` : ''}</Tag>}
          {row.is_rejection_criterion && <Tag color="red">废标相关</Tag>}
          <Tag color={row.risk_level === 'critical' ? 'red' : row.risk_level === 'high' ? 'orange' : 'default'}>{RISK_LABEL[row.risk_level] || row.risk_level}</Tag>
          <span className="muted">{row.source_filename || '招标文件'}{row.source_page != null ? ` · p.${row.source_page}` : ''}</span>
          <span data-testid={`coverage-rag-${row.requirement_id}`}><RagCell rag={row.rag} /></span>
          {attention.map(reason => <Tag key={reason} color={reason === '核验警示' ? 'gold' : 'red'}>{reason}</Tag>)}
          {(row.confirm_reasons ?? []).map(reason => <Tag key={reason} color="gold">{reason}</Tag>)}
          {row.failure_reason && <span className="muted coverage-failure-reason">{failureReasonLabel(row.failure_reason)}</span>}
        </div>
      </div>
      <Button size="small" type="link" onClick={() => onOpenEditor(row)} data-testid={`coverage-edit-row-${row.requirement_id}`}>
        跳编辑台修改该段
      </Button>
    </div>
  );
}

export function CoverageView() {
  const { workspace, navigate, token, mutate, reload, report, busy } = useProject();
  const [runningKeys, setRunningKeys] = useState<string[]>([]);
  const [batchProgress, setBatchProgress] = useState<BatchStreamProgress | null>(null);
  const [regenFeedback, setRegenFeedback] = useState<RegenerationFeedback[]>([]);
  const [commitmentOpen, setCommitmentOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [focus, setFocus] = useState<CoverageFocus>(() => consumeCoverageFocus(workspace.project.id) ?? 'issues');
  const chapterId = workspace.technical_outline?.chapter_id;
  const canWrite = workspace.chapters.find(item => item.id === chapterId)?.permissions?.generate === true;
  const rejections = workspace.tender_digest?.rejection ?? [];

  function openEditor(row: CoverageRow) {
    if (row.outline_title) storePrefill(workspace.project.id, { section: row.task_id || row.outline_title, instruction: coverageInstruction(row) });
    navigate('editor');
  }

  async function regenerateSections(sectionKeys: string[]) {
    const keys = [...new Set(sectionKeys.map(key => key.trim()).filter(Boolean))];
    if (!keys.length) return;
    const failures: Record<string, string> = {};
    const serverTargets = new Set<string>();
    const doneSections = new Set<string>();
    let volumeDone = false;
    setRegenFeedback([]);
    setRunningKeys(keys);
    setBatchProgress(emptyBatchProgress(keys.length));
    try {
      await streamEvents(technicalVolumeStreamPath(workspace.project.id), token, sectionStreamRequestBody(keys), raw => {
        setBatchProgress(current => reduceBatchProgress(current ?? emptyBatchProgress(keys.length), raw));
        if (raw.event === 'sections.fanout' && Array.isArray(raw.section_ids)) {
          for (const item of raw.section_ids) if (typeof item === 'string' && item.trim()) serverTargets.add(item);
        }
        if (raw.event === 'section.done') {
          const sectionId = typeof raw.section_id === 'string' ? raw.section_id : '';
          if (sectionId) doneSections.add(sectionId);
        }
        if (raw.event === 'section.failed' || raw.event === 'section.cancelled') {
          const sectionId = typeof raw.section_id === 'string' ? raw.section_id : '';
          if (sectionId) failures[sectionId] = typeof raw.message === 'string' && raw.message.trim() ? raw.message : (raw.event === 'section.cancelled' ? '本节生成已取消' : '本节生成失败');
        }
        if (raw.event === 'volume.done') volumeDone = true;
        if (raw.event === 'volume.failed') {
          const message = typeof raw.message === 'string' && raw.message.trim() ? raw.message : '正文提交失败';
          for (const key of keys) failures[key] = failures[key] || message;
        }
      }, undefined, { 'If-Match': String(workspace.revision), 'Idempotency-Key': newIdempotencyKey() });
      await reload();
      const outcomes = Object.fromEntries(keys.map(key => [key, (
        failures[key] ? 'failed'
          : volumeDone && serverTargets.has(key) && doneSections.has(key) ? 'done'
            : 'skipped'
      ) as RegenerationOutcome]));
      setRegenFeedback(buildRegenerationFeedback(keys, failures, outcomes));
    } catch (error) {
      report(error);
      const message = error instanceof Error && error.message ? error.message : '生成请求失败';
      setRegenFeedback(buildRegenerationFeedback(
        keys,
        Object.fromEntries(keys.map(key => [key, message])),
        Object.fromEntries(keys.map(key => [key, 'failed' as RegenerationOutcome])),
      ));
    } finally {
      setRunningKeys([]);
      setBatchProgress(null);
    }
  }

  async function retry(row: CoverageRow) {
    if (!row.outline_title) return;
    await regenerateSections([row.task_id || row.outline_title]);
  }

  function viewRegeneratedSection(feedback: RegenerationFeedback) {
    storePrefill(workspace.project.id, {
      section: feedback.key,
      instruction: '查看本次重新生成并完成复检的本节正文。',
      source: 'coverage',
    });
    navigate('editor');
  }

  async function confirm(row: CoverageRow) {
    try {
      await mutate(`/api/v1/projects/${workspace.project.id}/technical-tasks/${encodeURIComponent(row.task_id)}/confirm`, 'POST', {});
    } catch (error) {
      report(error);
    }
  }

  async function dismissWarnings(row: CoverageRow, warnings: string[]) {
    try {
      await mutate(
        `/api/v1/projects/${workspace.project.id}/technical-tasks/${encodeURIComponent(row.task_id)}/verify-warnings/dismiss`,
        'POST', { warnings },
      );
    } catch (error) {
      report(error);
    }
  }

  async function dismissRedlineWarning(taskId: string, warning: string) {
    try {
      await mutate(
        `/api/v1/projects/${workspace.project.id}/technical-tasks/${encodeURIComponent(taskId)}/verify-warnings/dismiss`,
        'POST', { warnings: [warning] },
      );
    } catch (error) {
      report(error);
    }
  }

  const patches = useSessionPatches();
  const allRows = useMemo(
    () => patchRows((workspace.coverage_rows ?? []) as CoverageRow[], patches),
    [workspace.coverage_rows, patches],
  );
  const filteredRows = useMemo(() => filteredClauseRows(workspace.filtered_clause_rows), [workspace.filtered_clause_rows]);
  const counts = useMemo(() => coverageQcCounts(allRows), [allRows]);
  const focusedRows = useMemo(() => rowsForFocus(allRows, focus), [allRows, focus]);
  const rows = useMemo(() => {
    const q = search.trim();
    if (!q) return focusedRows;
    return focusedRows.filter(row =>
      row.text.includes(q)
      || (row.outline_title || '').includes(q)
      || (row.outline_number || '').includes(q),
    );
  }, [focusedRows, search]);
  const groups = useMemo(() => {
    const result = groupCoverageRows(rows);
    if (focus === 'scoring') result.sort((a, b) => (b.maxScore ?? -1) - (a.maxScore ?? -1));
    return result;
  }, [rows, focus]);

  function jumpRedlineSection(sectionKey: string, group: RedlineBoardGroup) {
    const section = (group.sections ?? []).find(item => item.key === sectionKey) ?? (group.sections ?? [])[0];
    storePrefill(workspace.project.id, {
      section: sectionKey,
      instruction: `处理红线台「${group.fact_key}」：${group.quote || group.items?.[0]?.detail || '核对本节风险'}。不得新增未经招标要求或事实支持的承诺。`,
      source: 'redline',
      outlineNumber: section?.number,
      outlineTitle: section?.title,
      locate: sectionKey === 'document:preamble' ? 'preamble' : undefined,
    });
    navigate('editor');
  }

  function openRedlineCommitment(_entryId: string, _group: RedlineBoardGroup) {
    setCommitmentOpen(true);
  }

  function openRedlineLibrary(_kind: string, _group: RedlineBoardGroup) {
    navigate('/library');
  }

  function openRedlineGate(_target: string, _group: RedlineBoardGroup) {
    navigate('export');
  }

  const validation = workspace.plan_validation;
  const honesty = parseHonesty(workspace);
  const stats = coverageStats(allRows);

  function chapterChildren(group: CoverageChapterGroup) {
    const first = group.rows[0];
    const retryRow = group.rows.find(row => coverageState(row) === 'failed');
    const confirmRow = group.rows.find(row => coverageState(row) === 'responded' && row.task_id);
    return (
      <div className="coverage-chapter-body">
        <Space wrap size={8} className="coverage-chapter-actions">
          <Button size="small" onClick={() => openEditor(first)} data-testid={`coverage-edit-section-${group.taskId || group.key}`}>
            跳编辑台修改该段
          </Button>
          {canWrite && group.warnings.length > 0 && (
            <Button size="small" disabled={busy} data-testid={`coverage-dismiss-${group.taskId || group.key}`}
              onClick={() => void dismissWarnings(first, group.warnings)}>
              已核无误，消警
            </Button>
          )}
          {canWrite && confirmRow && !group.confirmed && (
            <Button size="small" type="primary" ghost disabled={busy} data-testid={`coverage-confirm-${group.taskId || group.key}`}
              onClick={() => void confirm(confirmRow)}>
              确认本节
            </Button>
          )}
          {canWrite && retryRow && (
            <Button size="small" loading={runningKeys.includes(retryRow.task_id)} disabled={busy || runningKeys.length > 0}
              data-testid={`coverage-retry-${group.taskId || group.key}`}
              onClick={() => void retry(retryRow)}>
              重试本节
            </Button>
          )}
        </Space>
        {group.warnings.length > 0 && (
          <Alert
            type="warning"
            showIcon
            className="coverage-warning-detail"
            data-testid={`coverage-warning-detail-${group.taskId || group.key}`}
            message={`核验警示 ${group.warnings.length} 条`}
            description={(
              <ul>
                {group.warnings.map(warning => <li key={warning}>{warning}</li>)}
              </ul>
            )}
          />
        )}
        <div className="coverage-requirement-list">
          {group.rows.map(row => <RequirementLine key={`${row.task_id}-${row.requirement_id}`} row={row} onOpenEditor={openEditor} />)}
        </div>
      </div>
    );
  }

  return (
    <div data-testid="coverage-view" className="coverage-qc">
      <div className="coverage-qc-header">
        <div>
          <h2>导出前质检台</h2>
          <div className="muted">按章节处理负偏离、失败与核验警示，确认后再导出。</div>
        </div>
        <Space wrap>
          <Button onClick={() => navigate('editor')}>回编辑台</Button>
          <Button
            type="primary"
            data-testid="coverage-go-export"
            onClick={() => navigate('export')}
          >
            下一步：前往检查与导出
          </Button>
        </Space>
      </div>

      <div className="coverage-stat-row">
        <Card size="small"><span className="muted">待处理问题 </span><strong data-testid="coverage-stat-issues">{counts.issues}</strong></Card>
        <Card size="small"><span className="muted">已响应 </span><strong data-testid="coverage-stat-responded">{stats.responded}</strong></Card>
        <Card size="small"><span className="muted">生成中 </span><strong data-testid="coverage-stat-generating">{stats.generating}</strong></Card>
        <Card size="small"><span className="muted">失败 </span><strong data-testid="coverage-stat-failed">{stats.failed}</strong></Card>
        <Card size="small"><span className="muted">待人工确认 </span><strong data-testid="coverage-stat-confirm">{stats.confirm}</strong></Card>
      </div>

      <CoverageQualityPanel
        board={workspace.redline_board}
        disabled={busy}
        onJumpSection={jumpRedlineSection}
        onDecideCommitment={openRedlineCommitment}
        onOpenLibrary={openRedlineLibrary}
        onOpenGate={openRedlineGate}
        onDismissWarning={canWrite ? dismissRedlineWarning : undefined}
      />
      {batchProgress && (
        <Alert
          type="info"
          showIcon
          className="coverage-inline-alert"
          data-testid="coverage-batch-progress"
          message={`正在重新生成 ${batchProgress.total} 节 · 已完成 ${batchProgress.completed} · 失败 ${batchProgress.failed}`}
        />
      )}
      {regenFeedback.length > 0 && (
        <Alert
          type={regenFeedback.some(item => !item.generated) ? 'error' : 'success'}
          showIcon
          className="coverage-inline-alert"
          data-testid="coverage-regen-feedback"
          message="重新生成与复检结果"
          description={(
            <Space direction="vertical" size={6}>
              {regenFeedback.map(item => (
                <Space key={item.key} wrap size={8} data-testid={`coverage-regen-result-${item.key}`}>
                  <Tag color={!item.generated ? 'red' : 'green'}>{item.key}</Tag>
                  <span>{item.message}</span>
                  {item.generated && (
                    <Button size="small" type="link" data-testid={`coverage-view-new-${item.key}`} onClick={() => viewRegeneratedSection(item)}>
                      查看新正文
                    </Button>
                  )}
                </Space>
              ))}
            </Space>
          )}
        />
      )}

      {counts.issues > 0 && (
        <Alert
          type="warning"
          showIcon
          className="coverage-qc-blocker"
          data-testid="coverage-qc-blocker"
          message={`还有 ${counts.issues} 条要求分布在 ${counts.issueChapters} 个章节待处理`}
        />
      )}
      {honesty.degraded && (
        <Alert
          type="warning"
          showIcon
          className="coverage-inline-alert"
          data-testid="parse-honesty-warning"
          message="解析结果不完整"
          description={honesty.text}
          action={<Button size="small" onClick={() => navigate('tender')}>回到解析核对</Button>}
        />
      )}
      {validation && validation.passed === false && (
        <Alert
          type="warning"
          showIcon
          className="coverage-inline-alert"
          data-testid="plan-validation-warning"
          message="生成计划校验未全部通过"
          description={(validation.issues || []).join('；')}
          action={<Button size="small" onClick={() => navigate('editor')}>去目录挂载</Button>}
        />
      )}
      {validation && (validation.warnings || []).length > 0 && (
        <Alert
          type="info"
          showIcon
          className="coverage-inline-alert"
          data-testid="plan-theme-warning"
          message="目录主题提示"
          description={(validation.warnings || []).join('；')}
        />
      )}
      {rejections.length > 0 && (
        <Collapse
          size="small"
          className="coverage-inline-alert"
          data-testid="coverage-rejections"
          items={[{
            key: 'rejection',
            label: `废标清单（${rejections.length}，正文硬约束）`,
            children: rejections.map(item => (
              <div key={item.id}>
                <Tag color="red">{item.id}</Tag>{item.text}
                {item.category && <Tag>{item.category}</Tag>}
                {item.page != null && <span className="muted"> p.{item.page}</span>}
              </div>
            )),
          }]}
        />
      )}

      <Card size="small" className="coverage-qc-card" styles={{ body: { padding: 0 } }}>
        <div className="coverage-qc-toolbar">
          <Segmented<CoverageFocus>
            data-testid="coverage-focus-switch"
            value={focus}
            onChange={value => setFocus(value)}
            options={[
              { value: 'issues', label: `待处理问题 ${counts.issues}` },
              { value: 'scoring', label: `高分评分点核对 ${counts.scoring}` },
              { value: 'all', label: `全部技术要求 ${counts.total}` },
            ]}
          />
          <Input
            allowClear
            placeholder="搜索要求 / 章节"
            value={search}
            onChange={event => setSearch(event.target.value)}
            className="coverage-qc-search"
            data-testid="coverage-search"
          />
        </div>
        {groups.length === 0 ? (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={focus === 'issues' ? '当前没有待处理问题' : '没有匹配的技术要求'}
            data-testid="coverage-empty"
          />
        ) : (
          <Collapse
            className="coverage-chapter-collapse"
            data-testid="coverage-chapter-collapse"
            items={groups.map(group => {
              const state = groupState(group);
              return {
                key: group.key,
                label: (
                  <div className="coverage-chapter-label" data-testid={`coverage-chapter-${group.taskId || group.key}`}>
                    <span className="coverage-chapter-title">{[group.outlineNumber, group.outlineTitle].filter(Boolean).join(' ')}</span>
                    <span className="muted">{group.rows.length} 条</span>
                    <Tag color={state.color}>{state.label}</Tag>
                    {runningKeys.some(key => key === group.key || key === group.taskId || key === group.outlineTitle) && <Tag color="processing">生成中</Tag>}
                    {group.issueRows.length > 0 && <Tag color="red">待处理 {group.issueRows.length}</Tag>}
                    {group.warnings.length > 0 && <Tag color="gold">警示 {group.warnings.length}</Tag>}
                    {group.maxScore != null && <Tag color="blue">{group.maxScore} 分</Tag>}
                  </div>
                ),
                children: chapterChildren(group),
              };
            })}
          />
        )}
      </Card>

      {filteredRows.length > 0 && (
        <Collapse
          size="small"
          className="coverage-filtered-panel"
          data-testid="filtered-clause-panel"
          items={[{
            key: 'filtered-clauses',
            label: `已过滤的非技术与残句条款（${filteredRows.length} 条）`,
            children: (
              <div data-testid="filtered-clause-list">
                {filteredRows.map(row => (
                  <div key={row.requirement_id} style={{ padding: '4px 0' }} data-testid={`filtered-clause-${row.requirement_id}`}>
                    <Tag color={row.requirement_scope === 'non_technical' ? 'gold' : 'default'}>{filteredClauseLabel(row)}</Tag>
                    <span>{row.text}</span>
                    <span className="muted"> {row.source_filename || '招标文件'}{row.source_page != null ? ` p.${row.source_page}` : ''}</span>
                  </div>
                ))}
              </div>
            ),
          }]}
        />
      )}

      <CommitmentDrawer
        open={commitmentOpen}
        onClose={() => setCommitmentOpen(false)}
        entries={workspace.commitment_ledger?.entries ?? []}
        ledgerVersion={workspace.commitment_ledger?.version}
        canDecide={canWrite}
        busy={busy}
        onDecide={async (entry, decision, note) => {
          await mutate(
            `/api/v1/projects/${workspace.project.id}/commitments/${encodeURIComponent(entry.commitment_key)}/decision`,
            'POST',
            { decision, note },
          );
        }}
      />
    </div>
  );
}

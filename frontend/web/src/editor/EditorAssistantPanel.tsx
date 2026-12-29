// 为什么有这个文件：提取编辑台右侧助手面板组件（EditorAssistantPanel）。
// 它解决什么问题：解耦对话助手、整章候选建议、合规问题提示与写作来源面板，降低 EditorPage 行数。

import React, { useEffect, useState } from 'react';
import { Alert, Button, Checkbox, Input, Select, Space, Tabs, Tag, Tooltip } from 'antd';
import { numberIssues, TECH_CHIPS, type SectionOption } from './technical-assistant.ts';
import { applyModeLabel, selectionModeBlocked as selectionModeBlockedCore } from './technical-section-apply-core.ts';
import { ArrowUpOutlined } from '@ant-design/icons';
import { AiTag } from '../library/BusinessTags.tsx';
import { WritingSources } from './WritingInputPreview.tsx';
import type { Candidate, Chapter, SectionApplyMode, Workspace } from '../shared/types.ts';
import type { IssueSummaryState } from './chapter-issues-core.ts';

export interface EditorAssistantPanelProps {
  rightTab: string;
  setRightTab: (tab: string) => void;
  candidate: Candidate | null;
  candidateIssue: string | null;
  instruction: string;
  setInstruction: (val: string) => void;
  combinedBusy: boolean;
  held: boolean;
  canEdit: boolean;
  canGenerate: boolean;
  chapter: Chapter | null;
  planCurrent: boolean;
  modified: boolean;
  workspace: Workspace;
  chapterId: string;
  onViewInput: () => void;
  onShowDiff: (candidate: Candidate) => void;
  onSuggest: () => void;
  /** 选区改写（对话助手样例），显示在整章建议之上 */
  selectionTools?: React.ReactNode;
  /** 放在右侧栏页签旁的收起按钮 */
  collapseControl?: React.ReactNode;
  /** “问题”页签内容（APP-M2-T166）与待处理问题数 */
  issuesPanel?: React.ReactNode;
  issueSummary: IssueSummaryState;
  /** 技术分册：初稿完成后才启用写作助手 */
  draftReady?: boolean;
  generating?: boolean;
  /** 标书修改模式：直接改文档前可预览候选 */
  technicalAssistant?: boolean;
  /** 技术分册：确认目录里的小节，问答与修改的作用域 */
  sections?: SectionOption[];
  section?: string;
  setSection?: (value: string) => void;
  /** 卷首导语纯导航态：不写回第一章。 */
  preambleNavigation?: boolean;
  onSuggestSection?: () => void;
  /** 当前节的挂载要求与质量警示；只展示少量，避免面板变成说明书。 */
  sectionDetails?: { tenderPoints: string[]; qualityWarnings: string[]; source?: 'coverage' | 'redline' } | null;
  selectionAvailable?: boolean;
  /** 预览写入：写入模式严格取自生成时绑定，不再由按钮任选 */
  onPreviewApply?: (candidate: Candidate) => void;
  onUndoApply?: () => void;
  /** 生成前选择的写入模式（替换当前节正文/替换选中片段/在光标处插入） */
  applyMode?: SectionApplyMode;
  setApplyMode?: (mode: SectionApplyMode) => void;
  undoAvailable?: boolean;
  applying?: boolean;
}

const ASK_CHIPS = ['修改具体表述', '调整责任承诺', '补充客户结合段', '这一节依据是什么'];
const EDIT_CHIPS = ['改写本节', '扩写客户结合', '缩写冗长段', '按指令修改'];

export function EditorAssistantPanel({
  rightTab,
  setRightTab,
  candidate,
  candidateIssue,
  instruction,
  setInstruction,
  combinedBusy,
  held,
  canEdit,
  canGenerate,
  chapter,
  planCurrent,
  modified,
  workspace,
  chapterId,
  onViewInput,
  onShowDiff,
  onSuggest,
  selectionTools,
  collapseControl,
  issuesPanel,
  issueSummary,
  draftReady = true,
  generating = false,
  technicalAssistant = false,
  sections = [],
  section = '',
  setSection,
  preambleNavigation = false,
  onSuggestSection,
  sectionDetails = null,
  selectionAvailable = false,
  onPreviewApply,
  onUndoApply,
  applyMode = 'replace_section',
  setApplyMode,
  undoAvailable = false,
  applying = false,
}: EditorAssistantPanelProps) {
  const [composer, setComposer] = useState<'ask' | 'chapter'>('ask');
  const [askDraft, setAskDraft] = useState('');
  const [askNonce, setAskNonce] = useState(0);
  const pendingAsk = React.useRef('');
  const [numbersChecked, setNumbersChecked] = useState(false);
  useEffect(() => setNumbersChecked(false), [candidate]);
  const numberLines = numberIssues(candidate?.numbers);
  const numbersPending = candidate?.numbers?.status === 'needs_confirm' && !numbersChecked;
  const asking = composer === 'ask';
  const draft = asking ? askDraft : instruction;
  const setDraft = asking ? setAskDraft : setInstruction;
  const assistantLocked = technicalAssistant && (generating || !draftReady);
  const sectionMode = technicalAssistant && sections.length > 0;
  // 整章模式不消费 applyMode：小节页残留的 replace_selection 不得锁死整章发送（守卫在 core 内）。
  const selectionModeBlocked = selectionModeBlockedCore({ sectionMode: Boolean(sectionMode), asking, applyMode, selectionAvailable });
  const sendDisabled = assistantLocked || (asking
    ? !askDraft.trim()
    : combinedBusy || !canGenerate || !chapter || !instruction.trim() || modified || (technicalAssistant && !held)
      || (sectionMode ? !section : !planCurrent) || selectionModeBlocked);
  const tools = React.isValidElement(selectionTools)
    ? React.cloneElement(selectionTools as React.ReactElement<{ askDraft?: string; askNonce?: number; askSection?: string }>, { askDraft: pendingAsk.current, askNonce, askSection: sectionMode ? section : undefined })
    : selectionTools;
  function send() {
    if (sendDisabled) return;
    if (asking) {
      const question = askDraft.trim();
      pendingAsk.current = question;
      setAskNonce(value => value + 1);
      setAskDraft('');
    } else if (sectionMode && onSuggestSection) onSuggestSection();
    else onSuggest();
  }
  const chips = sectionMode && !asking ? TECH_CHIPS.map(item => item.label) : asking ? ASK_CHIPS : EDIT_CHIPS;
  return (
    <aside className="editor-right" data-testid="editor-assistant-panel">
      <div className="assistant-tabbar">
      <Tabs
        size="small"
        activeKey={rightTab}
        onChange={setRightTab}
        items={[
          { key: 'assistant', label: technicalAssistant ? '写作助手' : '对话助手' },
          { key: 'issues', label: issueSummary.openCount ? `问题 ${issueSummary.openCount}` : '问题' },
          { key: 'sources', label: '写作来源' },
        ]}
      />
      {collapseControl}
      </div>
      <div className="assistant-scroll">
        {rightTab === 'assistant' && (
          <div className="chat-thread">
            <button type="button" className={`rail-qc-card qc-${issueSummary.state}${issueSummary.openCount ? ' has-issue' : ''}`} data-check-state={issueSummary.state} onClick={() => setRightTab('issues')} data-testid="assistant-quality-card">
              <span className="rail-qc-dot" aria-hidden="true" />
              <span className="rail-qc-body">
                <b>{technicalAssistant ? '红线与质量核查' : '文档问题核查'}</b>
                <small>{issueSummary.label}</small>
              </span>
              <span className="rail-qc-action">查看 ›</span>
            </button>
            {assistantLocked && (
              <Alert
                type="info"
                showIcon
                data-testid="assistant-wait-draft"
                style={{ marginBottom: 8 }}
                message={generating ? '正文生成中' : '写作助手待启用'}
                description={generating ? '正文生成完成后可使用写作助手。' : '请先「开始生成」完成初稿，再使用写作助手。'}
              />
            )}
            {preambleNavigation && (
              <Alert
                type="info"
                showIcon
                data-testid="preamble-navigation-hint"
                style={{ marginBottom: 8 }}
                message="已定位到卷首导语"
                description="导语在第一章之前，请直接在正文卷首编辑；写作助手未把第一章作为替换目标。"
              />
            )}
            {sectionMode && (
              <Select
                size="small"
                style={{ width: '100%', marginBottom: 8 }}
                placeholder="选择小节"
                aria-label="写作助手作用小节"
                data-testid="assistant-section"
                value={section || undefined}
                onChange={value => setSection?.(value)}
                options={sections.map(item => ({ value: item.key, label: item.label }))}
                disabled={assistantLocked}
              />
            )}
            {sectionMode && (
              <Select
                size="small"
                style={{ width: '100%', marginBottom: 8 }}
                aria-label="写入模式"
                data-testid="assistant-apply-mode"
                value={applyMode}
                onChange={value => setApplyMode?.(value as SectionApplyMode)}
                options={(['replace_section', 'replace_selection', 'insert_at_cursor'] as SectionApplyMode[]).map(value => ({ value, label: applyModeLabel(value) }))}
                disabled={assistantLocked}
              />
            )}
            {sectionMode && selectionModeBlocked && (
              <p className="chat-note" data-testid="selection-mode-hint">请先在正文中选择要替换的文字，再生成建议。</p>
            )}
            {sectionMode && sectionDetails && (sectionDetails.tenderPoints.length > 0 || sectionDetails.qualityWarnings.length > 0) && (
              <div className="assistant-section-context" data-testid="assistant-section-context">
                {sectionDetails.tenderPoints.slice(0, 2).map(point => <div key={point} className="assistant-context-line">招标要点：{point}</div>)}
                {sectionDetails.qualityWarnings.slice(0, 2).map(warning => <div key={warning} className="assistant-context-warning">{warning}</div>)}
                {(sectionDetails.tenderPoints.length + sectionDetails.qualityWarnings.length) > 4 && <div className="muted">还有 {sectionDetails.tenderPoints.length + sectionDetails.qualityWarnings.length - 4} 条上下文</div>}
              </div>
            )}
            <div className="assistant-section-title">
              <span>{technicalAssistant ? 'AI 写作助手' : '对话助手'}</span>
              <span className="assistant-section-note">{technicalAssistant ? '生成先预览，确认后写入' : '问答不直接改文档'}</span>
            </div>
            {tools}
            {workspace.project.sensitive && <p className="chat-note">敏感项目，只使用本地服务。</p>}
            {candidate && (
              <div className="chat-assistant">
                <div className="chat-assistant-meta">
                  <AiTag variant={candidate.is_real_model ? 'model' : 'demo'} />
                  <span>{candidate.section ? `修改 · ${candidate.section}` : technicalAssistant ? '标书修改 · 预览' : `整章 · 基于 v${candidate.base_revision}`}</span>
                </div>
                {candidateIssue && <Alert type="warning" showIcon message={candidateIssue} />}
                {candidate.precheck && candidate.precheck.status !== 'passed' && (
                  <Alert
                    type={candidate.precheck.status === 'failed' ? 'error' : 'warning'}
                    showIcon
                    data-testid="candidate-precheck"
                    message={candidate.precheck.status === 'failed' ? '候选违反废标或硬约束，写入前请修改' : '候选承诺与其他内容不一致，请核对'}
                    description={<ul>{[...candidate.precheck.missing, ...candidate.precheck.conflicts].map(text => <li key={text}>{text}</li>)}</ul>}
                  />
                )}
                {numberLines.length > 0 && (
                  <Alert
                    type="warning"
                    showIcon
                    data-testid="candidate-numbers"
                    message="候选里的数字需要核对"
                    description={<>
                      <ul>{numberLines.map(text => <li key={text}>{text}</li>)}</ul>
                      <Checkbox checked={numbersChecked} onChange={event => setNumbersChecked(event.target.checked)}>已核对，数字有依据</Checkbox>
                    </>}
                  />
                )}
                <p>{candidate.section_body ?? candidate.content}</p>
                {candidate.sources && (candidate.sources.length ? (
                  <ul className="rewrite-sources">
                    {candidate.sources.map(src => <li key={`${src.dataset_kind}-${src.name}`}><Tag>{src.dataset_kind === 'history' ? '历史标书' : src.dataset_kind === 'materials' || src.dataset_kind === 'material' ? '资料库' : '本标'}</Tag>{src.name}</li>)}
                  </ul>
                ) : <p className="muted">无知识库来源</p>)}
                <Space wrap size={6}>
                  <Button size="small" type="link" onClick={onViewInput}>查看来源</Button>
                  {technicalAssistant && onPreviewApply ? (
                    <Button size="small" type="primary" loading={applying} disabled={preambleNavigation || combinedBusy || !held || !chapter || !!candidateIssue || numbersPending} onClick={() => onPreviewApply(candidate)} data-testid="apply-candidate">
                      {applyModeLabel(candidate.apply_mode ?? 'replace_section')}
                    </Button>
                  ) : (
                    <Button size="small" type="primary" disabled={combinedBusy || !held || !chapter || !!candidateIssue || numbersPending} onClick={() => onShowDiff(candidate)}>写入</Button>
                  )}
                </Space>
              </div>
            )}
          </div>
        )}
        {rightTab === 'sources' && <WritingSources key={chapterId} chapterId={chapterId} candidate={candidate} />}
        {rightTab === 'issues' && issuesPanel}
      </div>
      {rightTab === 'assistant' && (
        <div className="assistant-input">
          <div className="prompt-chips" data-testid="assistant-chips">
            {chips.map(text => (
              <button
                key={text}
                type="button"
                disabled={assistantLocked}
                onClick={() => {
                  const quick = sectionMode ? TECH_CHIPS.find(item => item.label === text) : undefined;
                  if (asking) setAskDraft(text);
                  else setInstruction(quick ? quick.instruction : `${text}：结合本章与双库依据，不新增未经证实的承诺。`);
                }}
              >{text}</button>
            ))}
          </div>
          <Input.TextArea
            aria-label={asking ? '问答写作' : '标书修改要求'}
            placeholder={asking ? '提问（不直接改文档）' : '说明要怎么改正文'}
            autoSize={{ minRows: 1, maxRows: 6 }}
            maxLength={asking ? 1000 : 2000}
            value={draft}
            onChange={event => setDraft(event.target.value)}
            onPressEnter={event => {
              if (event.shiftKey) return;
              event.preventDefault();
              send();
            }}
            disabled={assistantLocked || (asking ? false : combinedBusy || !canEdit)}
          />
          <div className="assistant-send">
            <div className="composer-modes" data-testid="assistant-modes">
              <button type="button" className={composer === 'ask' ? 'active' : ''} disabled={assistantLocked} onClick={() => setComposer('ask')}>{technicalAssistant ? '问答写作' : '提问'}</button>
              <button type="button" className={composer === 'chapter' ? 'active' : ''} disabled={assistantLocked} onClick={() => setComposer('chapter')}>{technicalAssistant ? '标书修改' : '整章'}</button>
            </div>
            <Button
              shape="circle"
              type="primary"
              aria-label="发送"
              icon={<ArrowUpOutlined />}
              data-testid={asking ? 'assistant-ask-btn' : 'assistant-edit-btn'}
              disabled={sendDisabled}
              onClick={send}
            />
          </div>
          {composer === 'chapter' && technicalAssistant && <span className="chat-note">{sectionMode ? '只改所选小节；候选先做废标检查，预览差异后再写入。' : '标书修改会生成可预览候选，确认后再写入。'}</span>}
          {composer === 'chapter' && modified && <span className="chat-note">先提交本节，再请求修改建议。</span>}
          {composer === 'chapter' && !sectionMode && !planCurrent && <span className="chat-note">先确认目录，再请求修改建议。</span>}
          {technicalAssistant && undoAvailable && (
            <Tooltip title={modified ? '编辑区有未提交的修改，先保存或放弃后再撤销写入' : ''}>
              <Button size="small" type="link" onClick={onUndoApply} disabled={applying || modified} data-testid="undo-section-apply" style={{ paddingInline: 0 }}>
                撤销上次写入
              </Button>
            </Tooltip>
          )}
        </div>
      )}
    </aside>
  );
}

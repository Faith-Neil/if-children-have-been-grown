// 为什么有这个文件：保留示例的章节目录、正文和助手三栏编辑流程。
// 它解决什么问题：编辑权、旧草稿、正式版本与建议确认都以后台实际校验为准。
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Alert, App as AntApp, Button, Card, Drawer, Empty, Form, Input, Modal, Progress, Segmented, Skeleton, Space, Tag, Tooltip } from 'antd';
import {
  ArrowDownOutlined,
  BoldOutlined,
  HistoryOutlined,
  LeftOutlined,
  PictureOutlined,
  RedoOutlined,
  RightOutlined,
  SaveOutlined,
  TableOutlined,
  UnderlineOutlined,
  UndoOutlined,
  UnorderedListOutlined,
  OrderedListOutlined,
} from '@ant-design/icons';
import { ApiError, newIdempotencyKey, request } from '../shared/api.ts';
import { useProject, volumeName } from '../app/context.tsx';
import type { Candidate, Chapter, CommitmentEntry, EvidenceGateHit, OutlineMode, ResponseTask, SectionApplyMode, TechnicalSectionApplyResult, Volume, Workspace, WritingInputPreview } from '../shared/types.ts';
import { factScalar } from '../shared/types.ts';
import { candidateProblem } from './writing-input.ts';
import { acquiredEditingFingerprint, editingContentWrite, loadedEditingFingerprint } from './editing-source.ts';
import { isInputFingerprintError, recoverFingerprintedWrite, type FingerprintRecoveryState } from './fingerprint-recovery.ts';
import { chapterCan, projectCan } from '../project/project-team.ts';
import { parseHonesty } from '../project/parse-honesty.ts';
import { outlineFailureState } from '../project/outline-rebuild-core.ts';
import { outlineModeFallbackNotice, outlineModeOf } from './outline-mode-core.ts';
import { OutlineRebuildNotice } from '../project/OutlineRebuildNotice.tsx';
import { AiTag } from '../library/BusinessTags.tsx';
import { ReadonlyBanner } from '../status/StatusViews';
import { useDataPermission } from '../shell/useDataPermission';
import { OutlineTreeView, type GeneratedDirectory } from '../project/OutlineTreeView';
import { PaperEditor, type PaperEditorHandle } from './PaperEditor';
import { ChapterTypeBadge } from '../project/ChapterTypeBadge';
import { mapChaptersToOutlineNodes, outlineHeadingPayload, type ChapterOutlineNode, type OutlineHeadingPayload } from '../project/outline-tree';
import { useBreakpoint } from '../shell/responsive';
import {
  calculateWordCount,
  isRevisionConflict,
  resolveConflictChoice,
  type ConflictContext,
  type WordCountInfo,
} from './editor-conflict';
import { CiteCapsule, RichParagraphWithCites } from './CiteCapsule';
import { SelectionBubble } from './SelectionBubble';
import { EditorAssistantPanel } from './EditorAssistantPanel.tsx';
import { assistantSectionForPrefill, sectionApplyPath, sectionsOf, takePrefill, type AssistantPrefill } from './technical-assistant.ts';
import { SelectionRewritePanel, type RewriteSelection } from './SelectionRewritePanel.tsx';
import { pasteNotice, type PastedParagraph } from './paste-notice.ts';
import { paragraphAtOffset, paragraphsMatch } from './paragraph-keys.ts';
import { EditorIssuePanel } from './EditorIssuePanel.tsx';
import { useChapterIssues } from './useChapterIssues.ts';
import { generationConfirmation, hasFormalGenerationContent, pendingEmptySectionKeys } from './generation-guard.ts';
import { orderedOutlineBoundaries } from './outline-boundaries.ts';
import { canSelectInEditor, currentIssueAnchors, issueSummaryState, type ChapterIssue } from './chapter-issues-core.ts';
import { ParagraphLocksBar } from './ParagraphLocksBar.tsx';
import { VARIABLE_ERROR_CODES, mayHaveVariables, nodesMatch, resolveVariables, sourceLabel, type VariableNode } from './variable-nodes.ts';
import { VariableChip } from './VariableChip.tsx';
import { isAbort, type ApplyResult } from './selection-rewrite-core.ts';
import { activeStreamStage, hasVisibleStreamText, runSectionVolumeStream, streamProgressNotice } from './section-stream.ts';
import { activeVolumeSession } from '../status/generation-session.ts';
import { isLockConflict, resolveTakeoverPlan, shouldUseSameAccountAcquire } from './lock-takeover.ts';
import { directoryPreparationPending, LOCK_LOST_NOTICE, planResumeSync, RESUME_ACTION_LABEL, shouldAutoAcquireLock } from './lock-recovery.ts';
import { createTextReveal, failedStreamContent, streamFailureNotice, volumeStreamChrome, type TextReveal } from './text-reveal.ts';
import { EditorDiffDrawer, type ChapterVersionItem } from './EditorDiffDrawer.tsx';
import { extractCitationIds, type CiteKind, type CitationMeta } from './cite-capsule';
import { useEditorLock, type Lease } from './useEditorLock.ts';
import { SystemChapterPanel } from '../project/SystemChapterPanel.tsx';
import { systemChapterKind } from '../project/system-chapter-core.ts';
import { useSelectionBubble } from './useSelectionBubble.ts';
import { EditorAuxiliaryDrawers } from './EditorAuxiliaryDrawers.tsx';
import { CommitmentDrawer } from './CommitmentDrawer.tsx';
import { useEditorOperations } from './useEditorOperations.ts';
import { IDLE_SAVE_MS, editorTimings, lockHolderLabel, savedLabel, shouldAutosave, type EditorTimings } from './autosave-core.ts';
import { isScoringExtractMissing, scoringMissingNotice, sortUnassignedPool, userRemovedRequirementIds, withAcknowledgeScoringMissing } from '../project/iss076-plan-confirm.ts';
import {
  applyErrorNotice,
  applyModeLabel,
  bindingChanged,
  bodyRelativeOffset,
  buildSectionApplyBody,
  candidateMatchesBinding,
  previewSectionApply,
  sectionRangeByKey,
  selectionWithinSection,
  type AssistantBinding,
} from './technical-section-apply-core.ts';

export default function EditorPage({ onDirtyChange, initialChapterId }: { onDirtyChange: (dirty: boolean) => void; initialChapterId?: string }) {
  const { workspace, user, token, busy: projectBusy, mutate, reload, report, navigate } = useProject();
  const { modal } = AntApp.useApp();
  const breakpoint = useBreakpoint();
  const [directoryCollapsed, setDirectoryCollapsed] = useState(false);
  const [unassignedModalOpen, setUnassignedModalOpen] = useState(false);
  const [outlineModeNotice, setOutlineModeNotice] = useState('');
  const [orphanViewerOpen, setOrphanViewerOpen] = useState(false);
  const [factSheetOpen, setFactSheetOpen] = useState(false);
  const [commitmentOpen, setCommitmentOpen] = useState(false);
  const [removedRequirementIds, setRemovedRequirementIds] = useState<string[]>([]);
  const [factSheetForm] = Form.useForm();
  const [assistantCollapsed, setAssistantCollapsed] = useState(false);
  const [assistantDrawerOpen, setAssistantDrawerOpen] = useState(false);
  const [outlineDrawerOpen, setOutlineDrawerOpen] = useState(false);
  const [techSection, setTechSection] = useState('');
  const [preambleNavigation, setPreambleNavigation] = useState(false);
  const [assistantPrefill, setAssistantPrefill] = useState<AssistantPrefill | null>(null);
  const [paperSelection, setPaperSelection] = useState<{ start: number; end: number; text: string } | null>(null);
  const [applyPreview, setApplyPreview] = useState<{
    candidate: Candidate; mode: SectionApplyMode; section: string; beforeBody: string; afterBody: string;
    selectedText?: string; cursorOffset?: number;
  } | null>(null);
  const [sectionApplying, setSectionApplying] = useState(false);
  const [lastAssistantApply, setLastAssistantApply] = useState<{
    chapterId: string; section: string; beforeBody: string; afterBody: string; appliedRevision: number;
  } | null>(null);
  const [applyMode, setApplyMode] = useState<SectionApplyMode>('replace_section');
  const [suggestionBinding, setSuggestionBinding] = useState<AssistantBinding | null>(null);
  const [volume, setVolume] = useState<Volume>('technical');
  const [chapterId, setChapterId] = useState(() => {
    if (initialChapterId && workspace.chapters.some(item => item.id === initialChapterId)) return initialChapterId;
    return workspace.chapters.find(item => item.volume === 'technical')?.id ?? workspace.chapters[0]?.id ?? '';
  });
  useEffect(() => {
    if (initialChapterId && workspace.chapters.some(item => item.id === initialChapterId)) setChapterId(initialChapterId);
  }, [initialChapterId, workspace.chapters]);

  const [chapter, setChapter] = useState<Chapter | null>(null);
  const [content, setContent] = useState('');
  const [editFingerprint, setEditFingerprint] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [streamFailed, setStreamFailed] = useState(false);
  const [streamStage, setStreamStage] = useState<'' | 'retrieve' | 'deviate' | 'write_section' | 'unknown'>('');
  const [streamHasText, setStreamHasText] = useState(false);
  const [streamFinishing, setStreamFinishing] = useState(false);
  const [loading, setLoading] = useState(false);
  const [rightTab, setRightTab] = useState('assistant');
  const [savedAt, setSavedAt] = useState('');
  const [notice, setNotice] = useState('');
  const [historyCommitmentNotice, setHistoryCommitmentNotice] = useState<{ message: string; filenames: string[]; snapshotId: string } | null>(null);
  const [sourceAdvice, setSourceAdvice] = useState(false);
  const [versions, setVersions] = useState<ChapterVersionItem[]>([]);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [conflict, setConflict] = useState<ConflictContext | null>(null);
  const [, setHighlightedSourceId] = useState<string | null>(null);
  const [rewriteSelection, setRewriteSelection] = useState<RewriteSelection | null>(null);
  const [timings, setTimings] = useState<EditorTimings>(() => editorTimings(null));
  const [autosavePaused, setAutosavePaused] = useState(false);
  const [fingerprintRecovery, setFingerprintRecovery] = useState<FingerprintRecoveryState | null>(null);
  const [fingerprintRecovering, setFingerprintRecovering] = useState(false);
  const [variables, setVariables] = useState<VariableNode[]>([]);
  const [cursorKey, setCursorKey] = useState<string | null>(null);
  const paperRef = useRef<PaperEditorHandle>(null);
  const autosaving = useRef(false);
  const actionRunning = useRef(false);
  const autoAcquireAttempted = useRef(false);
  const generationConfirming = useRef(false);
  const latestGenerationState = useRef({ projectId: workspace.project.id, revision: workspace.revision, chapterId, modified: false });
  const directorySaving = useRef(false);
  const [stopping, setStopping] = useState(false);
  const [rebuildingOutline, setRebuildingOutline] = useState(false);
  const streamLive = useRef(false);
  const streamAbort = useRef<AbortController | null>(null);
  const revealRef = useRef<TextReveal | null>(null);
  const revealHalted = useRef(false);
  const streamRun = useRef(0);
  const streamChapterId = useRef('');
  const streamJob = useRef('');
  const stopRequested = useRef(false);
  const settledJob = useRef('');

  const epoch = useRef(0);
  const sequence = useRef(0);

  const activeChapter = workspace.chapters.find(item => item.id === chapterId);
  const lockedExcerpts = useMemo(() => {
    if (!chapter?.paragraphs) return [];
    const lines = chapter.content.split('\n');
    return chapter.paragraphs.filter(p => p.locked).map(p => {
      const text = lines.slice(p.line_start, p.line_end + 1).join(' ').trim();
      return { key: p.key, text: text.length > 40 ? `${text.slice(0, 40)}…` : text, by: p.locked_by_name ?? '—' };
    });
  }, [chapter]);
  const dataPermission = useDataPermission({ volume, chapterId, chapter: activeChapter, workspace, role: user?.role, userId: user?.id });
  const systemKind = systemChapterKind(activeChapter?.title);
  const canEdit = chapterCan(activeChapter, 'edit') && dataPermission.canEdit && !systemKind;
  const isReadOnlyView = !canEdit || dataPermission.readOnly;
  const canGenerate = chapterCan(activeChapter, 'generate') && dataPermission.canEdit;
  const combinedBusy = busy || projectBusy || loading || streaming || rebuildingOutline;
  const planCurrent = activeChapter?.writing_input?.is_current === true;

  // 1. 租约与心跳续期 Hook
  const lock = useEditorLock({ chapterId, token, canEdit, epoch, report, reload, setNotice, heartbeatMs: timings.heartbeatMs });
  useEffect(() => {
    // 自动保存、心跳、锁超时取公司设置（PRD §5.11.9、§6.9）；读不到时用平台默认值
    if (!user?.company_id || !token) return;
    request<Record<string, number>>(`/api/v1/companies/${encodeURIComponent(user.company_id)}/settings`, token)
      .then(value => setTimings(editorTimings(value))).catch(() => undefined);
  }, [user?.company_id, token]);
  const { lease, setLease, currentLease, held } = lock;
  // The first render precedes passive effects: loading/busy alone briefly
  // exposes enabled directory actions while the automatic lease acquisition
  // is still scheduled. Keep readiness continuous from the chapter read
  // through the first attempt; a denied lease does not grant editing rights
  // and does not trap authorized source preparation in a permanent spinner.
  const directoryPreparing = directoryPreparationPending({
    chapterLoaded: !!chapter && chapter.id === chapterId,
    canEdit, held, loading, lockLost: lock.lockLost,
    autoAcquireAttempted: autoAcquireAttempted.current,
  });

  // 2. 划词与交互气泡 Hook
  const bubble = useSelectionBubble({
    content,
    onPolish: () => {
      // 气泡传来的文字已去掉首尾空白；改写要用原始选区，才能对上正文中的字符位置
      setRightTab('assistant'); setAssistantCollapsed(false);
      const range = selection.current;
      const raw = range ? content.slice(range.start, range.end) : '';
      const picked = raw.trim() ? raw : (window.getSelection()?.toString() ?? '');
      setRewriteSelection(range && raw.trim() ? { text: raw, start: range.start, end: range.end } : { text: picked });
      setNotice('已在右侧“选区改写”载入选中的文字，选择修改方式后生成样例。');
    },
    onComplianceQa: text => {
      setRightTab('assistant'); setAssistantCollapsed(false);
      ops.setInstruction(`针对选区「${text.slice(0, 100)}${text.length > 100 ? '...' : ''}」进行合规性核对：核对是否与招标要求或服务承诺相冲突，是否存在不可核实承诺。`);
      setNotice('已将选区文本载入AI助手（合规问答模式）');
    },
  });
  const { selectionBubble, setSelectionBubble, editorWrapperRef, selection, handleTextareaSelect, handleContainerMouseUp, handleBubblePolish, handleBubbleComplianceQa, handleBubbleClear } = bubble;

  async function run(action: () => Promise<void>) {
    if (actionRunning.current) return;
    actionRunning.current = true; setBusy(true);
    try { await action(); } catch (error) { localError(error); }
    finally { actionRunning.current = false; setBusy(false); }
  }

  // 3. 业务动作与操作流 Hook
  const ops = useEditorOperations({
    chapter, setChapter, content, setContent, editFingerprint, setEditFingerprint,
    chapterId, token, workspace, lease, held, canEdit, canGenerate, planCurrent, combinedBusy,
    epoch, sequence, selection, setSavedAt, setNotice, run, reload, mutate, report, modal,
  });

  const dirty = !streaming && chapter ? content !== (chapter.draft?.base_revision === chapter.revision ? chapter.draft.content : chapter.content) : false;
  const modified = !streaming && chapter ? content !== chapter.content : false;
  latestGenerationState.current = { projectId: workspace.project.id, revision: workspace.revision, chapterId, modified };
  const targetLength = activeChapter?.writing_input?.target_length ?? chapter?.writing_input?.target_length ?? null;
  const wordCountInfo = useMemo(() => calculateWordCount(content, targetLength), [content, targetLength]);
  const outlineNodes = useMemo(() => mapChaptersToOutlineNodes(workspace.chapters, workspace.requirements), [workspace.chapters, workspace.requirements]);
  const candidate = ops.suggestion ?? activeChapter?.candidate ?? null;
  const candidateIssue = candidate ? candidateProblem(candidate, workspace.input_fingerprint, chapter?.revision) : null;
  const sources = workspace.requirements.filter(item => item.chapter_id === chapterId || activeChapter?.requirement_ids?.includes(item.id));
  const historyCommitmentDismissedSnapshotId =
    (activeChapter as { history_commitment_notice_dismissed_snapshot_id?: string | null } | undefined)
      ?.history_commitment_notice_dismissed_snapshot_id ?? null;
  const showHistoryCommitmentNotice = !!historyCommitmentNotice
    && historyCommitmentNotice.snapshotId !== historyCommitmentDismissedSnapshotId;
  const detectedCitations = useMemo(() => extractCitationIds(content), [content]);

  const knownCitations = useMemo(() => {
    const map: Record<string, Partial<CitationMeta>> = {};
    workspace.requirements.forEach(req => {
      req.evidence_ids.forEach(evId => { map[evId] = { id: evId, kind: 'evidence', title: `关联证据 (${evId})`, code: evId, status: 'confirmed', quote: req.text }; });
      map[req.id] = { id: req.id, kind: 'evidence', title: req.text.slice(0, 30), code: req.id, status: req.status, quote: req.text, page: req.source?.page };
    });
    return map;
  }, [workspace.requirements]);

  function handleCiteClick(id: string, kind: CiteKind) {
    setRightTab('sources'); setHighlightedSourceId(id);
    setNotice(`已在右侧定位依据：${kind === 'evidence' ? '资料证据' : '方案片段'} [${kind === 'evidence' ? '证' : '片'}:${id}]`);
  }

  useEffect(() => { onDirtyChange(dirty); }, [dirty, onDirtyChange]);
  useEffect(() => {
    setApplyPreview(null);
    setLastAssistantApply(null);
    setPaperSelection(null);
  }, [chapterId]);

  useEffect(() => {
    if (!chapterId || !token) {
      setHistoryCommitmentNotice(null);
      return;
    }
    let alive = true;
    request<WritingInputPreview>(`/api/v1/projects/${workspace.project.id}/chapters/${chapterId}/writing-input`, token)
      .then(preview => {
        if (!alive) return;
        const snapshot = preview.input_snapshot as WritingInputPreview['input_snapshot'] & {
          history_commitment_notice?: { message: string; filenames: string[] };
          history_commitment_snapshot_id?: string;
        };
        const payload = snapshot.history_commitment_notice;
        const snapshotId = snapshot.history_commitment_snapshot_id;
        if (payload?.message && snapshotId) {
          setHistoryCommitmentNotice({ message: payload.message, filenames: payload.filenames ?? [], snapshotId });
        } else {
          setHistoryCommitmentNotice(null);
        }
      })
      .catch(() => { if (alive) setHistoryCommitmentNotice(null); });
    return () => { alive = false; };
  }, [chapterId, token, workspace.project.id, workspace.input_fingerprint, workspace.revision]);

  async function dismissHistoryCommitmentNotice() {
    if (!historyCommitmentNotice || combinedBusy) return;
    try {
      await mutate(
        `/api/v1/projects/${workspace.project.id}/chapters/${chapterId}/history-commitment-notice/dismiss`,
        'POST',
        { snapshot_id: historyCommitmentNotice.snapshotId },
      );
      await reload();
    } catch { /* 统一已汇报 */ }
  }

  // 变量节点（APP-M2-T164）：取值与是否有效以后台解析为准；文字停顿后再请求，数据源变化（来源指纹变）时重新解析
  useEffect(() => {
    if (!chapterId || !chapter || !mayHaveVariables(content)) { setVariables([]); return; }
    let alive = true;
    const timer = window.setTimeout(() => {
      resolveVariables(workspace.project.id, chapterId, token, content)
        .then(result => { if (alive) setVariables(result.variables); })
        .catch(() => { if (alive) setVariables([]); });
    }, 400);
    return () => { alive = false; window.clearTimeout(timer); };
  }, [content, chapterId, chapter?.revision, workspace.input_fingerprint, token]);
  const shownVariables = useMemo(() => (nodesMatch(variables, content) ? variables : []), [variables, content]);
  const invalidVariables = shownVariables.filter(item => item.status !== 'valid');
  function goToSource(_source: VariableNode['source']) { navigate('analyze'); }

  useEffect(() => () => {
    streamRun.current += 1;
    streamLive.current = false;
    revealRef.current?.cancel();
    streamAbort.current?.abort();
  }, []);

  // 后台刷新编辑器持有的项目指纹（ISSUE-059）：切换章节后内容即服务端现状，
  // 采用最新指纹避免「上次读取以来项目已变化」造成的必败写入；拉取失败保留现有值，保存被拒时仍有恢复入口。
  function refreshEditFingerprint(startEpoch: number) {
    request<Workspace>(`/api/v1/projects/${workspace.project.id}/workspace`, token)
      .then(current => { if (startEpoch === epoch.current) setEditFingerprint(current.input_fingerprint ?? null); })
      .catch(() => undefined);
  }

  useEffect(() => {
    const start = ++epoch.current;
    autoAcquireAttempted.current = false;
    const keepLive = streamLive.current;
    if (!keepLive) {
      setChapter(null); setContent(''); setEditFingerprint(null); selection.current = null; setRewriteSelection(null);
      lock.clearLease(); ops.resetChapterStates(); setSavedAt(''); setNotice(''); onDirtyChange(false); setAutosavePaused(false);
      setFingerprintRecovery(null);
    }
    if (!chapterId) return;
    if (!keepLive) setLoading(true);
    request<Chapter>(`/api/chapters/${chapterId}`, token).then(data => {
      if (start !== epoch.current) return;
      setChapter(data); sequence.current = data.draft?.sequence ?? 0;
      setEditFingerprint(loadedEditingFingerprint(data, data.input_fingerprint ?? workspace.input_fingerprint));
      // 只有展示当前正式正文（无草稿或草稿基于旧版本而未被恢复进编辑器）时才后台刷新指纹；
      // 恢复既有草稿时必须保留草稿原指纹——草稿是按旧来源写的，悄悄换成新指纹会跳过后端的来源核对门禁。
      if ((!data.draft || data.draft.base_revision !== data.revision) && !data.input_fingerprint) refreshEditFingerprint(start);
      if (streamLive.current) return;
      if (data.draft && data.draft.base_revision !== data.revision) {
        setContent(data.content); setNotice('存在基于旧版本的个人草稿。当前先展示新版本正文，旧草稿没有自动覆盖。');
      } else {
        setContent(data.draft?.content ?? data.content); if (data.draft) setNotice('已恢复当前版本的个人草稿，提交本节后才进入正式正文和导出。');
      }
    }).catch(error => { if (start === epoch.current) report(error); }).finally(() => { if (start === epoch.current) setLoading(false); });
    return () => { ++epoch.current; void lock.releaseLock(chapterId).catch(() => undefined); };
  }, [chapterId, token]);
  useEffect(() => {
    // 失锁冻结（lock.lockLost）期间严禁静默抢锁：只保留显式恢复入口，防止旧窗口回抢并覆盖新窗口草稿。
    if (held || !canEdit) autoAcquireAttempted.current = false;
    if (!chapter || chapter.id !== chapterId || combinedBusy || directorySaving.current || actionRunning.current || autoAcquireAttempted.current
      || !shouldAutoAcquireLock({ canEdit, held, loading, lockLost: lock.lockLost })) return;
    // A busy generation defers the initial attempt; a refused lease does not start a retry loop.
    autoAcquireAttempted.current = true;
    void acquire(null, true);
  }, [chapter?.id, chapterId, canEdit, held, loading, lock.lockLost, combinedBusy]);

  // 问题标注与侧栏联动（APP-M2-T166）：问题按段落键定位；正文段落标问题数，点标记只看这一段的问题
  const issues = useChapterIssues({ projectId: workspace.project.id, chapterId, token, revision: chapter?.id === chapterId ? chapter.revision : undefined, projectRevision: workspace.revision });
  const issueLocationsCurrent = Boolean(chapter) && !streaming && !issues.loading && !issues.error && chapter?.id === chapterId
    && chapter?.content === content && issues.data?.chapter_id === chapterId && issues.data?.revision === chapter?.revision;
  const issueAnchors = useMemo(() => {
    if (!issueLocationsCurrent) return [];
    return currentIssueAnchors(issues.data?.items ?? [], issues.markers);
  }, [issueLocationsCurrent, issues.markers, issues.data]);
  function locateIssue(item: ChapterIssue) {
    issues.setActiveId(item.id);
    if (!item.paragraph_key || !chapter || !issueLocationsCurrent || !canSelectInEditor(item, content, chapter.content)) {
      setNotice('当前正文或检查版本已变更，无法可靠定位。请提交草稿、重新检查或刷新问题清单。');
      return;
    }
    if (!paperRef.current?.locateIssueAnchor(item.paragraph_key, held)) {
      setNotice('此问题暂时无法定位到当前纸面正文，请先核对右栏原句与依据。');
      return;
    }
    issues.setFocusedKey(item.paragraph_key);
  }
  useEffect(() => {
    if (!issues.pending || !chapter) return;
    setRightTab('issues'); setAssistantCollapsed(false); if (breakpoint.isSubCompact) setAssistantDrawerOpen(true);
    locateIssue(issues.pending); issues.clearPending();
  }, [issues.pending, chapter, breakpoint.isSubCompact]);
  function showParagraphIssues(key: string) {
    issues.setFilter(current => ({ ...current, status: 'open', route: 'all', rule: 'all', paragraphKey: key })); issues.setFocusedKey(key); setRightTab('issues'); setAssistantCollapsed(false);
    if (breakpoint.isSubCompact) setAssistantDrawerOpen(true);
  }

  function localError(error: unknown) {
    report(error);
    if (isInputFingerprintError(error)) {
      // 来源指纹缺失/过期不是「再保存一次」能自愈的：项目级指纹涵盖全项目章节正文与版本，
      // 任何章节生成或提交都会使其变化，持旧指纹重复写入只会被反复拒绝形成死锁（ISSUE-059 组2e）。
      // 改为显式恢复入口：用户点击后拉取最新来源指纹并原样重试；当前文字始终留在页面。
      setFingerprintRecovery(prev => prev ?? { target: 'draft', message: error instanceof Error ? error.message : '' });
      void reload().catch(report); return;
    }
    if (error instanceof ApiError && error.code === 'FACT_SOURCE_CHANGE_REQUIRED') { setSourceAdvice(true); setNotice(error.message); return; }
    if (error instanceof ApiError && error.code === 'PARAGRAPH_LOCKED') { setNotice(`${error.message}当前文字仍在页面。`); return; }
    if (error instanceof ApiError && VARIABLE_ERROR_CODES.has(error.code)) { setSourceAdvice(true); setNotice(`${error.message}当前文字仍在页面。`); return; }
    if (error instanceof ApiError && [403, 404].includes(error.status)) {
      currentLease.current = null; setLease(null);
      setNotice('本次操作没有权限，当前文字保留在页面。请核对最新项目成员和章节分工；个人草稿不会转送给其他人。');
      void reload().catch(report); return;
    }
    if (error instanceof ApiError && error.status === 423) { currentLease.current = null; setLease(null); void acquire(null, true); }
    if (typeof isRevisionConflict === 'function' && isRevisionConflict(error)) {
      if (typeof handleRevisionConflict === 'function') void handleRevisionConflict(error, 'draft');
    }
  }

  async function handleRevisionConflict(error: unknown, target: 'draft' | 'commit' = 'draft') {
    if (!isRevisionConflict(error)) return false;
    try {
      const latest = await request<Chapter>(`/api/chapters/${chapterId}`, token);
      if (!chapter || latest.revision === chapter.revision) {
        sequence.current = latest.draft?.sequence ?? sequence.current;
        return false;
      }
      setConflict({ localContent: content, remoteContent: latest.content, remoteRevision: latest.revision, baseRevision: chapter.revision, target });
      return true;
    } catch (e) {
      report(e); setNotice('后台正文或草稿已变化，本次写入未成功。请核对最新版本。'); return false;
    }
  }

  async function applyConflictResolution(action: 'overwrite' | 'discard') {
    if (!conflict || !chapter) return;
    const resolved = resolveConflictChoice(action, conflict);
    if (action === 'overwrite') {
      if (!lease || !held) { setNotice('正在接通本节，请稍后再保存。'); return; }
      await run(async () => {
        const latest = await request<Chapter>(`/api/chapters/${chapterId}`, token);
        const updated = { ...latest, revision: conflict.remoteRevision };
        setChapter(updated);
        const value = await request<NonNullable<Chapter['draft']>>(`/api/chapters/${chapterId}/draft`, token, 'PUT', {
          lease_token: lease.lease_token, base_revision: conflict.remoteRevision, sequence: ++sequence.current, ...editingContentWrite(conflict.localContent, editFingerprint ?? workspace.input_fingerprint),
        });
        setChapter({ ...updated, draft: value }); setEditFingerprint(value.input_fingerprint ?? null);
        setSavedAt(new Date().toLocaleTimeString('zh-CN', { hour12: false }));
        setNotice(`内容冲突已合并：${resolved.message}`); setConflict(null);
      });
    } else {
      setContent(conflict.remoteContent); setChapter({ ...chapter, content: conflict.remoteContent, revision: conflict.remoteRevision });
      setNotice(`内容冲突已合并：${resolved.message}`); setConflict(null); void reload().catch(report);
    }
  }

  // 显式恢复编辑：用户点击后重新取锁，并对比服务端最新草稿序号/内容——服务端更新时加载最新草稿，
  // 绝不把本窗口过时正文配上新草稿序号自动保存覆盖掉另一窗口的草稿。
  async function resumeEditing() {
    if (!chapter) return;
    await run(async () => {
      let active: Lease;
      try {
        active = await lock.acquireLock(null);
      } catch (error) {
        if (!(error instanceof ApiError && isLockConflict(error))) throw error;
        // 与写入路径同一纪律：撞锁先拉服务端实时锁状态再决策，不依赖过期快照。
        const fresh = await request<Chapter>(`/api/chapters/${chapterId}`, token).catch(() => null);
        const plan = resolveTakeoverPlan(fresh?.lock ?? null, user?.id, Date.now() / 1000);
        if (plan === 'foreign') { setNotice('编辑权在其他人手中，暂不能恢复。'); return; }
        active = await lock.acquireLock(null, plan === 'same-account');
      }
      if (!active) return;
      const latest = await request<Chapter>(`/api/chapters/${chapterId}`, token);
      // 过期草稿（base_revision 落后于正式 revision）绝不参与正文抉择：
      // 加载 v4 正式正文并沿用既有「核对并恢复」过期草稿入口，不用过期旧草稿替换新版正式正文。
      const plan = planResumeSync({
        localSequence: sequence.current,
        localContent: content,
        revision: latest.revision,
        content: latest.content,
        draft: latest.draft ?? null,
      });
      // 无论保留本地还是加载服务端：章节状态必须同步到最新 revision 与最新草稿序号。
      sequence.current = plan.sequence;
      setChapter(latest);
      if (plan.action === 'load-server') setContent(plan.content);
      // 指纹同步：采用有效草稿正文时保留该草稿来源指纹；加载正式正文时按提交后同一逻辑刷新项目最新指纹。
      if (plan.fingerprintSource === 'draft') {
        setEditFingerprint(plan.draftFingerprint ?? workspace.input_fingerprint);
      } else {
        const current = await request<Workspace>(`/api/v1/projects/${workspace.project.id}/workspace`, token).catch(() => null);
        if (current) setEditFingerprint(current.input_fingerprint);
      }
      setAutosavePaused(false);
      if (plan.staleDraft) {
        setNotice('存在基于旧版本的个人草稿。当前先展示新版本正文，旧草稿没有自动覆盖。');
      } else if (plan.action === 'load-server') {
        setNotice('已加载另一窗口的最新内容，可以继续编辑。');
      } else {
        setNotice('已恢复编辑权，内容与另一窗口一致，可以继续编辑。');
      }
    });
  }

  async function acquire(reason: string | null = null, silent = false) {
    if (!canEdit || combinedBusy || directorySaving.current) return;
    await run(async () => {
      const start = epoch.current;
      try {
        await lock.acquireLock(reason, reason === null && shouldUseSameAccountAcquire(chapter?.lock ?? null, user?.id, Date.now() / 1000));
      } catch (error) {
        // 上一页关掉后锁还在本人名下。负责人不能无理由接管，但回到自己的锁不应挡住自动保存。
        if (!(silent && error instanceof ApiError && isLockConflict(error))) throw error;
        // 绝不依赖页面里可能过期的持锁人快照：先拉服务端实时锁状态再决策（持锁人可能已变更）。
        const fresh = await request<Chapter>(`/api/chapters/${chapterId}`, token).catch(() => null);
        const plan = resolveTakeoverPlan(fresh?.lock ?? null, user?.id, Date.now() / 1000);
        if (plan === 'foreign') throw error;
        await lock.acquireLock(null, plan === 'same-account');
      }
      if (start !== epoch.current) return;
      const latest = await request<Chapter>(`/api/chapters/${chapterId}`, token);
      if (start !== epoch.current) return;
      if (chapter && latest.revision !== chapter.revision && modified) {
        if (!silent) setNotice('正文已有新版本。当前文字仍在页面，请先看最新版本再决定是否覆盖。');
        await lock.releaseLock(); return;
      }
      setChapter(latest); sequence.current = latest.draft?.sequence ?? sequence.current;
      if (!modified) setContent(latest.draft?.base_revision === latest.revision ? latest.draft.content : latest.content);
      setEditFingerprint(acquiredEditingFingerprint(editFingerprint, latest, modified) ?? workspace.input_fingerprint);
    });
  }

  // 写入路径取锁：与静默进入路径同一容错——锁在本人另一会话（换浏览器/重新登录）时自动接管，
  // 不再把「接管前必须填写理由」裸抛给同账号用户；锁在他人名下时仍按原样报错，需显式理由接管。
  async function acquireForWrite() {
    try {
      return await lock.acquireLock(null);
    } catch (error) {
      if (!(error instanceof ApiError && isLockConflict(error))) throw error;
      // 写入撞锁（409/423）：先刷新服务端实时持锁人再判断，不依赖章节快照里的旧值——
      // 他人已释放则直接重试普通取锁；本人另一会话持有才自动接管；他人持有原样报错。
      const fresh = await request<Chapter>(`/api/chapters/${chapterId}`, token).catch(() => null);
      const plan = resolveTakeoverPlan(fresh?.lock ?? null, user?.id, Date.now() / 1000);
      if (plan === 'foreign') throw error;
      return await lock.acquireLock(null, plan === 'same-account');
    }
  }

  // 草稿写入内核：指纹由调用方显式给出（常规保存用编辑器持有值，恢复重试用刚拉取的最新值）。
  // 返回 true 表示真正落盘；false 表示章节已切换、序号冲突已自愈或版本冲突已转交既有合并流程。
  async function writeDraftWith(fingerprint: string | null): Promise<boolean> {
    if (!chapter || !canEdit) return false;
    const active = lease ?? await acquireForWrite();
    const start = epoch.current;
    try {
      const value = await request<NonNullable<Chapter['draft']>>(`/api/chapters/${chapterId}/draft`, token, 'PUT', {
        lease_token: active.lease_token, base_revision: chapter.revision, sequence: ++sequence.current, ...editingContentWrite(content, fingerprint),
      });
      if (start !== epoch.current) return false;
      setChapter({ ...chapter, draft: value }); setEditFingerprint(value.input_fingerprint ?? null);
      setSavedAt(new Date().toLocaleTimeString('zh-CN', { hour12: false })); setAutosavePaused(false);
      setFingerprintRecovery(null);
      setNotice('草稿已保存，尚未进入正式正文和导出。');
      return true;
    } catch (error) {
      if (start !== epoch.current) return false;
      if (error instanceof ApiError && error.code === 'DRAFT_SEQUENCE_CONFLICT') {
        const latest = await request<Chapter>(`/api/chapters/${chapterId}`, token).catch(() => null);
        if (latest?.draft && start === epoch.current) sequence.current = latest.draft.sequence;
        return false;
      }
      if (isRevisionConflict(error) && (await handleRevisionConflict(error, 'draft'))) return false;
      throw error;
    }
  }

  async function saveDraft() {
    if (!chapter || !canEdit) return;
    await run(async () => { await writeDraftWith(editFingerprint ?? workspace.input_fingerprint); });
  }

  // 自动保存（APP-M2-T172）：停止输入 2 秒后、以及每隔公司设置的间隔，把手改保存为本人草稿；不提交为版本、不进入导出。
  // 失败时暂停自动保存并保留页面文字（来源变化、版本冲突按原规则提示），手动保存或提交成功后恢复。
  async function autoSaveDraft(allowSequenceRetry = true): Promise<boolean> {
    if (!chapter || !lease || !canEdit) return false;
    if (!shouldAutosave({ held, dirty, saving: autosaving.current, paused: autosavePaused, busy: combinedBusy })) return !dirty;
    autosaving.current = true;
    const start = epoch.current;
    let outcome: boolean | 'retry' = false;
    try {
      const value = await request<NonNullable<Chapter['draft']>>(`/api/chapters/${chapterId}/draft`, token, 'PUT', {
        lease_token: lease.lease_token, base_revision: chapter.revision, sequence: ++sequence.current, ...editingContentWrite(content, editFingerprint ?? workspace.input_fingerprint),
      });
      if (start === epoch.current) {
        setChapter(prev => (prev ? { ...prev, draft: value } : prev)); setEditFingerprint(value.input_fingerprint ?? null);
        setSavedAt(savedLabel(new Date(), true));
        outcome = true;
      }
    } catch (error) {
      if (start === epoch.current && error instanceof ApiError && error.code === 'DRAFT_SEQUENCE_CONFLICT') {
        const latest = await request<Chapter>(`/api/chapters/${chapterId}`, token).catch(() => null);
        if (latest?.draft && start === epoch.current) sequence.current = latest.draft.sequence;
        outcome = allowSequenceRetry ? 'retry' : false;
      } else if (start === epoch.current) {
        setAutosavePaused(true);
        if (!(isRevisionConflict(error) && (await handleRevisionConflict(error, 'draft')))) {
          localError(error);
          setNotice(current => current || '自动保存暂停：本次没有保存成功，文字仍在页面。请处理提示后手动保存草稿，成功后会恢复自动保存。');
        }
      }
    } finally {
      autosaving.current = false;
    }
    if (outcome === 'retry' && start === epoch.current) return autoSaveDraft(false);
    return outcome === true;
  }
  const autoSaveRef = useRef(autoSaveDraft);
  autoSaveRef.current = autoSaveDraft;
  useEffect(() => {
    if (!dirty || !held || autosavePaused) return;
    const timer = window.setTimeout(() => { void autoSaveRef.current(); }, IDLE_SAVE_MS);
    return () => window.clearTimeout(timer);
  }, [content, held, autosavePaused]);
  useEffect(() => {
    if (!held || autosavePaused) return;
    const timer = window.setInterval(() => { void autoSaveRef.current(); }, timings.autosaveMs);
    return () => window.clearInterval(timer);
  }, [held, autosavePaused, timings.autosaveMs]);

  // 提交写入内核：指纹由调用方显式给出；提交成功后用重读的 workspace 采用最新项目指纹。
  async function writeCommitWith(fingerprint: string | null): Promise<boolean> {
    if (!chapter || !canEdit) return false;
    const active = lease ?? await acquireForWrite();
    const start = epoch.current;
    try {
      const committed = await request<{ paste_detected?: PastedParagraph[] | null }>(`/api/chapters/${chapterId}/versions`, token, 'POST', {
        lease_token: active.lease_token, base_revision: chapter.revision, ...editingContentWrite(content, fingerprint), idempotency_key: newIdempotencyKey(),
      });
      const updated = await request<Chapter>(`/api/chapters/${chapterId}`, token);
      const current = await reload({ projectOnly: true });
      if (start !== epoch.current || !current || current.project.id !== workspace.project.id) return false;
      setChapter(updated); setContent(updated.content); setEditFingerprint(current.input_fingerprint); ops.setSuggestion(null);
      sequence.current = updated.draft?.sequence ?? sequence.current; setSavedAt(new Date().toLocaleTimeString('zh-CN', { hour12: false }));
      setNotice(`已提交正文 v${updated.revision}；之前的检查和导出会失效，需要重新运行。${pasteNotice(committed.paste_detected)}`); setAutosavePaused(false);
      setFingerprintRecovery(null);
      return true;
    } catch (error) {
      if (isRevisionConflict(error) && (await handleRevisionConflict(error, 'commit'))) return false;
      throw error;
    }
  }

  async function commit() {
    if (!chapter || !canEdit) return;
    await run(async () => {
      try {
        await writeCommitWith(editFingerprint ?? workspace.input_fingerprint);
      } catch (error) {
        // 提交被拒于来源指纹时，恢复重试仍按提交办理（而非降级为草稿），与用户的操作意图一致。
        if (isInputFingerprintError(error)) setFingerprintRecovery({ target: 'commit', message: error instanceof Error ? error.message : '' });
        throw error;
      }
    });
  }

  // 来源指纹恢复入口（ISSUE-059 组2e）：拉取最新项目指纹，保留当前编辑器文字原样重试写入。
  // 章节 revision 冲突由写入内核落入既有合并流程；成功落盘后自动保存随写入内核解除暂停。
  async function recoverFingerprintWrite() {
    const recovery = fingerprintRecovery;
    // busy 互斥：恢复期间 engaging 统一 busy 态，自动保存（shouldAutosave 检查 busy）与其他写按钮一并互斥，
    // 防止恢复等待期间继续输入的内容被读回正文覆盖丢失。
    if (!recovery || !chapter || fingerprintRecovering || busy) return;
    setFingerprintRecovering(true);
    setBusy(true);
    try {
      const outcome = await recoverFingerprintedWrite({
        fetchFingerprint: async () => {
          const current = await request<Workspace>(`/api/v1/projects/${workspace.project.id}/workspace`, token);
          return current.input_fingerprint ?? null;
        },
        write: fingerprint => (recovery.target === 'commit' ? writeCommitWith(fingerprint) : writeDraftWith(fingerprint)),
      });
      // 指纹采用顺序：写入成功后内核已读回「写入后」新指纹（提交本身会改变项目指纹），
      // 严禁用拉取时的写入前指纹覆盖它；只有写入失败（内核未采纳任何值）时才采用拉取值，
      // 它仍是当时服务端的真实项目指纹，比编辑器旧值新。
      if (outcome.status === 'write-error' && outcome.fingerprint) setEditFingerprint(outcome.fingerprint);
      if (outcome.status === 'saved' || outcome.status === 'handed-off') {
        setFingerprintRecovery(null);
      } else {
        // 拉取失败或重试再次被拒（含来源恰好又变化）：统一错误提示，恢复入口保留可再点。
        localError(outcome.error);
      }
    } finally {
      setBusy(false);
      setFingerprintRecovering(false);
    }
  }

  async function rollbackTo(target: number) {
    if (!chapter || !lease) return;
    await run(async () => {
      const start = epoch.current;
      const result = await request<{ revision: number; rollback_from: number }>(`/api/v1/projects/${workspace.project.id}/chapters/${chapterId}/rollback`, token, 'POST', {
        lease_token: lease.lease_token, base_revision: chapter.revision, target_revision: target, input_fingerprint: workspace.input_fingerprint,
      });
      const updated = await request<Chapter>(`/api/chapters/${chapterId}`, token);
      const history = await request<{ versions: ChapterVersionItem[] }>(`/api/chapters/${chapterId}/versions`, token);
      if (start !== epoch.current) return;
      setChapter(updated); setContent(updated.content); setVersions(history.versions.slice().reverse());
      setNotice(`已回退到 v${result.rollback_from}，生成新版本 v${result.revision}；历史版本保留。之前的检查和导出会失效，需要重新运行。`);
      await reload();
    });
  }

  async function viewVersions() {
    await run(async () => {
      const value = await request<{ versions: ChapterVersionItem[] }>(`/api/chapters/${chapterId}/versions`, token);
      setVersions(value.versions.slice().reverse()); setVersionsOpen(true);
    });
  }

  function jumpToCaret() {
    if (paperRef.current?.scrollToCaret()) return;
    const scroller = document.querySelector<HTMLElement>('.editor-scroll');
    const root = editorWrapperRef.current?.querySelector<HTMLElement>('.ProseMirror') ?? null;
    if (!scroller) return;
    const selectionNow = window.getSelection();
    let node: Node | null = null;
    if (selectionNow?.rangeCount && root?.contains(selectionNow.getRangeAt(0).startContainer)) {
      node = selectionNow.getRangeAt(0).startContainer;
    }
    const target = node ? (node.nodeType === Node.TEXT_NODE ? node.parentElement : node as HTMLElement) : root;
    if (!target) return;
    const targetRect = target.getBoundingClientRect();
    const scrollRect = scroller.getBoundingClientRect();
    const next = scroller.scrollTop + (targetRect.top - scrollRect.top) - scroller.clientHeight / 2 + targetRect.height / 2;
    scroller.scrollTo({ top: Math.max(0, next), behavior: 'smooth' });
  }

  async function applyRewrite(result: ApplyResult) {
    const start = epoch.current;
    const updated = await request<Chapter>(`/api/chapters/${chapterId}`, token);
    const current = await reload({ projectOnly: true });
    if (start !== epoch.current || !current || current.project.id !== workspace.project.id) return;
    setChapter(updated); setContent(updated.content); setEditFingerprint(current.input_fingerprint);
    sequence.current = updated.draft?.sequence ?? sequence.current; selection.current = null; setRewriteSelection(null);
    const issues = result.operation.recheck.issues.length;
    setNotice(`已按${result.operation.edit_mode_label}写入正文 v${result.revision}；改动段落复查${issues ? `发现 ${issues} 项问题，见右侧` : '未发现问题'}。之前的检查和导出会失效。`);
  }

  function selectChapter(id: string, nextVolume?: Volume) {
    if (streamLive.current && id !== streamChapterId.current) {
      setNotice('正在生成，停止后再切换章节。');
      return;
    }
    const action = () => { if (nextVolume) setVolume(nextVolume); setChapterId(id); };
    const confirmLeave = () => modal.confirm({ title: '当前章节还有未保存文字', content: '自动保存没有成功。先保存草稿或提交本节，才能保证这些文字不丢失。', okText: '离开当前章节', cancelText: '继续编辑', onOk: action });
    if (!dirty) action();
    else if (held && !autosavePaused) void autoSaveRef.current().then(ok => { if (ok) action(); else confirmLeave(); });  // 切换前自动保存草稿（PRD §5.11.2）
    else confirmLeave();
  }

  const technicalOutline = workspace.technical_outline ?? null;
  const orphanedOutlineContent = technicalOutline?.orphaned_content ?? [];
  // 目录模型失败时由专用告警（含「重新生成目录」）承担失败原因，parse-honesty 不再重复同一句话。
  const outlineFailure = outlineFailureState(workspace);
  const honesty = parseHonesty(workspace, { includeOutline: !outlineFailure.failed });
  const outlineChapter = technicalOutline ? workspace.chapters.find(item => item.id === technicalOutline.chapter_id) : undefined;
  const assistantSections = useMemo(() => chapterId === technicalOutline?.chapter_id ? sectionsOf(technicalOutline) : [], [chapterId, technicalOutline]);
  const currentSectionRange = useMemo(
    () => technicalOutline && techSection ? sectionRangeByKey(content, technicalOutline.headings, techSection) : null,
    [content, technicalOutline, techSection],
  );
  const assistantSectionDetails = useMemo(() => {
    if (!techSection) return null;
    const rows = (workspace.coverage_rows ?? []).filter(row => row.task_id === techSection);
    const rowWarnings = rows.flatMap(row => row.verify_warnings ?? []);
    // ISSUE-083 PR-2/PR-3：助手上下文只保留行级核验提示与节级 Evidence Gate 缺口；质量 8 条用户面已下线。
    const tasks = workspace.response_tasks ?? [];
    const task = (Array.isArray(tasks) ? tasks : Object.values(tasks as Record<string, ResponseTask>)).find(
      (item: ResponseTask) => item.task_id === techSection || item.outline_number === techSection,
    );
    const gateWarnings = (task?.evidence_gate?.gaps ?? []).map((hit: EvidenceGateHit) => `证据门禁：${hit.message ?? hit.excerpt ?? hit.category}`);
    return {
      tenderPoints: rows.map(row => row.text).filter(Boolean).slice(0, 6),
      qualityWarnings: [...new Set([...rowWarnings, ...gateWarnings])],
      source: assistantPrefill?.source,
    };
  }, [workspace.coverage_rows, workspace.response_tasks, techSection, assistantPrefill?.source]);

  useEffect(() => {
    if (!technicalOutline) return;
    const prefill = takePrefill(workspace.project.id);
    if (!prefill) return;
    setAssistantPrefill(prefill);
    const preamble = prefill.locate === 'preamble' || prefill.section === 'document:preamble';
    setPreambleNavigation(preamble);
    setTechSection(assistantSectionForPrefill(prefill));
    if (preamble) {
      ops.setSuggestion(null);
      setSuggestionBinding(null);
      setApplyPreview(null);
    }
    ops.setInstruction(prefill.instruction);
    setRightTab('assistant');
    setAssistantCollapsed(false);
    if (breakpoint.isSubCompact) setAssistantDrawerOpen(true);
    window.setTimeout(() => {
      if (preamble) {
        paperRef.current?.scrollToDocumentStart();
        return;
      }
      const heading = technicalOutline.headings.find(item => (item.task_id || item.requirement_id || item.number) === prefill.section || item.title === prefill.section);
      if (heading) paperRef.current?.scrollToHeading(prefill.outlineNumber ?? heading.number, prefill.outlineTitle ?? heading.title);
    }, 120);
  }, [workspace.project.id, technicalOutline, breakpoint.isSubCompact]);

  async function refreshOutlineChapter(fresh?: Workspace) {
    if (!outlineChapter || chapterId !== outlineChapter.id || modified) return;
    const start = epoch.current;
    const updated = await request<Chapter>(`/api/chapters/${chapterId}`, token);
    if (start !== epoch.current || updated.id !== chapterId) return;
    setChapter(updated);
    setContent(updated.draft?.base_revision === updated.revision ? updated.draft.content : updated.content);
    sequence.current = updated.draft?.sequence ?? sequence.current;
    // 指纹使用前一次已授权的工作区读取；重建通知已完成 reload，直接采用调用方最新工作区。
    setEditFingerprint(loadedEditingFingerprint(updated, updated.input_fingerprint ?? fresh?.input_fingerprint ?? workspace.input_fingerprint));
  }

  async function saveDirectory(payload: {
    title: string;
    headings: OutlineHeadingPayload[];
    confirm: boolean;
    allow_unassigned?: boolean;
    auto_mount_unassigned?: boolean;
    acknowledge_scoring_missing?: boolean;
  }) {
    // A stale click must be rejected visibly (and revert a directory tree
    // optimistic edit), not resolve as though a plan had been saved.
    if (!outlineChapter || directoryPreparing || directorySaving.current || actionRunning.current || combinedBusy) {
      throw new Error('编辑台正在准备或处理其他操作，请稍候再调整或确认目录。');
    }
    if (modified) { setNotice('目录调整可能改变正式正文。请先提交改动或处理当前个人草稿，再调整目录。'); return; }
    directorySaving.current = true; setBusy(true);
    const requestBody = {
      scope: 'technical',
      chapters: [{ id: outlineChapter.id, title: payload.title.trim() || technicalOutline?.title || outlineChapter.title, volume: 'technical', fact_ids: [], writing_points: '' }],
      outline_title: payload.title.trim() || technicalOutline?.title,
      outline_headings: payload.headings.map(item => ({
        ...item,
        level: [1, 2, 3, 4].includes(item.level) ? item.level : 2,
        title: item.title.trim(),
        requirement_id: item.requirement_id ?? null,
        task_id: item.task_id ?? null,
        requirement_ids: item.requirement_ids ?? (item.requirement_id ? [item.requirement_id] : []),
      })),
      confirm_outline: payload.confirm,
      allow_unassigned: !!payload.allow_unassigned,
      auto_mount_unassigned: !!payload.auto_mount_unassigned,
      acknowledge_scoring_missing: !!payload.acknowledge_scoring_missing,
    };
    const postPlan = async (body: typeof requestBody) => {
      await request(`/api/v1/projects/${workspace.project.id}/plan`, token, 'POST', body, workspace.revision);
      const fresh = await reload({ projectOnly: true }).catch(() => undefined);
      if (fresh) await refreshOutlineChapter(fresh).catch(report);
      else setNotice('目录写入已返回，页面尚未读取最新状态。请刷新后核对。');
    };
    try {
      await postPlan(requestBody);
    } catch (error) {
      if (isScoringExtractMissing(error)) {
        const confirmed = await new Promise<boolean>(resolve => {
          modal.confirm({
            title: '评分表可能不完整',
            content: scoringMissingNotice(error),
            okText: '已核对原表，继续内部目录',
            cancelText: '返回检查',
            onOk: () => resolve(true),
            onCancel: () => resolve(false),
          });
        });
        if (confirmed) await postPlan(withAcknowledgeScoringMissing(requestBody));
        return;
      }
      const removedIds = userRemovedRequirementIds(error);
      if (removedIds.length > 0) {
        setRemovedRequirementIds(removedIds);
        setUnassignedModalOpen(true);
        return;
      }
      report(error);
      throw error;
    } finally { directorySaving.current = false; setBusy(false); }
  }

  async function changeOutlineMode(nextMode: OutlineMode) {
    if (!technicalOutline || !outlineChapter || outlineModeOf(technicalOutline) === nextMode) return;
    if (directoryPreparing || directorySaving.current || combinedBusy) { setNotice('编辑台正在准备或处理其他操作，请稍候再切换目录。'); return; }
    if (modified) { setNotice('切换目录会调整正文结构，请先提交当前个人草稿。'); return; }
    setOutlineModeNotice('正在切换目录，请稍候…');
    try {
      await request(`/api/v1/projects/${workspace.project.id}/plan`, token, 'POST', {
        scope: 'technical',
        chapters: [{ id: outlineChapter.id, title: technicalOutline.title || outlineChapter.title, volume: 'technical', fact_ids: [], writing_points: '' }],
        outline_mode: nextMode,
      }, workspace.revision);
      const fresh = await reload({ projectOnly: true }).catch(() => undefined);
      if (fresh) await refreshOutlineChapter(fresh).catch(report);
      setOutlineModeNotice(!fresh ? '目录请求已返回，尚未读取实际生效状态，请刷新核对。'
        : fresh.tree_model_failed || fresh.technical_outline?.tree_model_failed ? '目录切换未成功，请检查失败原因后重试。'
        : outlineModeFallbackNotice(nextMode, fresh.technical_outline ?? technicalOutline));
    } catch (error) { setOutlineModeNotice('切换目录未确认成功，请刷新核对实际生效目录后重试。'); throw error; }
  }

  async function saveFactSheet() {
    const values = await factSheetForm.validateFields();
    const rawModels = String(values.target_models_text ?? '')
      .replace(/，/g, ',')
      .split(',')
      .map(part => part.trim())
      .filter(Boolean);
    await mutate(`/api/v1/projects/${workspace.project.id}/global-fact-sheet`, 'PUT', {
      project_name: values.project_name ?? '',
      client_name: values.client_name ?? '',
      service_period: values.service_period ?? '',
      warranty_period: values.warranty_period ?? '',
      sla_response: values.sla_response ?? '',
      on_site_staff: values.on_site_staff ?? '',
      project_manager: values.project_manager ?? '',
      target_models: rawModels,
      tech_route: values.tech_route ?? '',
    });
    setFactSheetOpen(false);
  }

  function cancelSession(jobId: string) {
    void request(`/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`, token, 'POST').catch(error => {
      setStopping(false); stopRequested.current = false; revealHalted.current = false;
      report(error); setNotice('停止请求未获确认，请确认后台任务状态后重试；生成可能仍在继续。');
    });
  }

  // 停止取消服务端会话，订阅留着等 volume.cancelled；会话编号还没到时先记下，到了立即取消
  function stopDirectoryStream() {
    if (stopRequested.current) return;
    stopRequested.current = true; setStopping(true);
    revealHalted.current = true;
    if (streamJob.current) cancelSession(streamJob.current);
    // 会话编号尚未到达时，收到 session.started 后发送一次取消请求。
  }

  const formalOutlineContent = outlineChapter?.id === chapter?.id ? chapter?.content ?? '' : outlineChapter?.content ?? '';
  const existingFormalText = useMemo(() => !!technicalOutline && hasFormalGenerationContent(formalOutlineContent, technicalOutline.title, technicalOutline.headings), [formalOutlineContent, technicalOutline]);
  const outlineBoundaryProblem = useMemo(() => Boolean(technicalOutline && formalOutlineContent.trim()
    && !orderedOutlineBoundaries(formalOutlineContent, technicalOutline.headings)), [formalOutlineContent, technicalOutline]);
  const pendingSections = useMemo(() => technicalOutline && existingFormalText
    ? pendingEmptySectionKeys(formalOutlineContent, technicalOutline.headings, Object.values(workspace.response_tasks ?? {}))
    : [], [formalOutlineContent, technicalOutline, existingFormalText, workspace.response_tasks]);

  async function generateDirectory(section?: string) {
    if (generationConfirming.current || !technicalOutline || modified || combinedBusy || streamLive.current) return;
    if (section && outlineBoundaryProblem) {
      setNotice('当前正文与目录无法唯一对应，请先核对标题再生成本节。'); return;
    }
    const decision = generationConfirmation(formalOutlineContent, technicalOutline.title, technicalOutline.headings, section);
    if (decision) {
      generationConfirming.current = true;
      const before = latestGenerationState.current;
      const start = epoch.current;
      let approved = false;
      try {
        approved = await new Promise<boolean>(resolve => modal.confirm({
          ...decision, cancelText: '取消',
          onOk: () => resolve(true), onCancel: () => resolve(false),
        }));
      } finally { generationConfirming.current = false; }
      if (!approved) return;
      const current = latestGenerationState.current;
      if (start !== epoch.current || current.projectId !== before.projectId || current.revision !== before.revision || current.chapterId !== before.chapterId || current.modified) {
        setNotice('确认期间项目、正文或编辑状态有变化，未开始生成，请重新核对。'); return;
      }
    }
    return runDirectoryStream({ section });
  }

  function continuePendingSections() {
    if (!pendingSections.length || modified || combinedBusy || generationConfirming.current) return;
    return runDirectoryStream({ sections: pendingSections });
  }

  function retryFailedSections() {
    if (outlineBoundaryProblem) return;
    return runDirectoryStream({ retryFailed: true });
  }

  // 失败章节计数：任务记录在 generation_status=failed 时可一键只重试这些节
  const failedSectionCount = Object.values(workspace.response_tasks ?? {}).filter(
    (task: { generation_status?: string | null }) => task?.generation_status === 'failed',
  ).length;

  // 离开编辑台只断订阅，会话仍在服务端跑；回来时接上同一会话
  const liveSession = activeVolumeSession(workspace.jobs, workspace.project.id);
  useEffect(() => {
    if (!liveSession || streamLive.current || settledJob.current === liveSession.id || modified) return;
    void runDirectoryStream({ jobId: liveSession.id }).catch(() => undefined);
  }, [liveSession?.id, !!technicalOutline, !!outlineChapter, modified]);

  async function runDirectoryStream(source: { section?: string; sections?: string[]; jobId?: string; retryFailed?: boolean }) {
    if (streamLive.current || !token || !technicalOutline || !outlineChapter) return;
    if (!source.jobId) {
      if (liveSession) { setNotice('已有后台生成任务，请等待连接或停止任务后重试。'); return; }
      if (modified) { setNotice('生成不会使用尚未提交的个人草稿。请先提交本节，再开始生成。'); return; }
      if (!(workspace.plan_confirmed_effective ?? workspace.plan_confirmed) || outlineFailure.failed) {
        setNotice('目录尚未有效确认，请先完成目录审核。'); return;
      }
      if (combinedBusy || directorySaving.current || actionRunning.current) return;
    }
    const section = source.section;
    const target = technicalOutline.chapter_id;
    const base = !source.jobId && outlineChapter.id === chapterId ? content : (outlineChapter.content || '');
    const hadUnsavedEdits = !source.jobId && outlineChapter.id === chapterId && dirty;
    const runId = ++streamRun.current;
    const controller = new AbortController();
    streamAbort.current = controller;
    streamChapterId.current = target;
    streamJob.current = source.jobId ?? '';
    stopRequested.current = false; setStopping(false);
    revealHalted.current = false;
    setStreamFailed(false);
    setStreamStage('');
    setStreamHasText(false);
    setStreamFinishing(false);
    const reveal = createTextReveal(markdown => {
      if (streamRun.current === runId) setContent(markdown);
    });
    revealRef.current = reveal;
    streamLive.current = true;
    setStreaming(true);
    if (target !== chapterId) {
      setVolume('technical');
      setChapterId(target);
      setContent(base);
    }
    let outcome: Awaited<ReturnType<typeof runSectionVolumeStream>> | null = null;
    let stopped = false;
    let requestError = '';
    try {
      outcome = await runSectionVolumeStream({
        projectId: workspace.project.id,
        token,
        revision: workspace.revision,
        jobId: source.jobId,
        section,
        sections: source.sections,
        retryFailed: source.retryFailed,
        headings: technicalOutline.headings,
        baseContent: base,
        signal: controller.signal,
        onText: (markdown, state) => {
          if (state.jobId && streamJob.current !== state.jobId) {
            streamJob.current = state.jobId;
            if (stopRequested.current) cancelSession(state.jobId);
            else void reload().catch(() => undefined);
          }
          if (state.live) reveal.push(markdown);
          else reveal.jump(markdown);
          if (streamRun.current === runId) {
            setStreamStage(activeStreamStage(state));
            setStreamHasText(hasVisibleStreamText(state));
          }
          if (streamRun.current === runId && technicalOutline) {
            setNotice(streamProgressNotice(state, technicalOutline.headings));
          }
        },
      });
      if (streamRun.current === runId && outcome?.phase === 'done' && !controller.signal.aborted && !revealHalted.current) {
        await reveal.settled();
      } else {
        reveal.cancel();
      }
    } catch (error) {
      reveal.cancel();
      if (isAbort(error)) stopped = true;
      else {
        requestError = error instanceof Error ? error.message : '生成请求失败';
        setStreamFailed(true);
        setNotice(streamFailureNotice(requestError));
        report(error);
      }
    } finally {
      if (streamAbort.current === controller) streamAbort.current = null;
    }
    if (streamRun.current !== runId) return;
    const userStopped = stopped || controller.signal.aborted || revealHalted.current;
    try {
      if (outcome?.phase === 'done' && !requestError) {
        const updated = await request<Chapter>(`/api/chapters/${target}`, token);
        if (streamRun.current !== runId) return;
        setChapter(updated);
        setContent(updated.content);
        sequence.current = updated.draft?.sequence ?? sequence.current;
        // 流式生成已写入正文，项目指纹必然已变化：必须采用重读后最新 workspace 的指纹，
        // 不能用闭包里生成前的旧指纹，否则编辑器从生成完成那一刻起就持有必败指纹（ISSUE-059 死锁源头之一）。
        const fresh = await reload().catch(() => undefined);
        if (streamRun.current !== runId) return;
        setEditFingerprint(fresh?.input_fingerprint ?? workspace.input_fingerprint);
        const missed = outcome.failed.length > 0 ? `有 ${outcome.failed.length} 节需要补写。` : '';
        setNotice(outcome.replay ? '这次生成已经完成，没有重复写入。' : `正文已写入。${missed}`.trim());
        setStreamFailed(false);
        setStreamFinishing(true);
        await new Promise(resolve => window.setTimeout(resolve, 240));
      } else if (requestError) {
        setContent(base);
      } else {
        if (userStopped || outcome?.phase === 'cancelled') {
          const updated = await request<Chapter>(`/api/chapters/${target}`, token);
          if (streamRun.current !== runId) return;
          setChapter(updated);
          setContent(updated.draft?.base_revision === updated.revision ? updated.draft.content : updated.content);
          sequence.current = updated.draft?.sequence ?? sequence.current;
          const fresh = await reload().catch(() => undefined);
          if (streamRun.current !== runId) return;
          if (fresh) setEditFingerprint(loadedEditingFingerprint(updated, fresh.input_fingerprint));
          setNotice('已停止生成。正文已按后台最新已保存版本刷新，请核对已完成的小节。');
        } else {
          setStreamFailed(true);
          const failure = streamFailureNotice(outcome?.message || '生成没有完成，章节保持原样。');
          setNotice(failure);
          // 失败也要回到服务端真相（ISSUE-071）：熔断/中断前已写入的节与失败任务记录都在服务端，
          // 重读章节与 workspace 后「重试失败章节」按钮才能按真实失败计数闭合重试入口；
          // 生成前有未保存修改时保留在编辑区（生成请求不携带底稿，覆盖即丢失）；读不到章节时退回底稿。
          let server: Chapter | null = null;
          try {
            server = await request<Chapter>(`/api/chapters/${target}`, token);
          } catch {
            server = null;
          }
          if (streamRun.current !== runId) return;
          if (server) {
            setChapter(server);
            sequence.current = server.draft?.sequence ?? sequence.current;
          }
          setContent(failedStreamContent({ base, server: server?.content ?? null, hadUnsavedEdits }));
          if (server && hadUnsavedEdits) setNotice(`${failure} 生成前未保存的修改已保留在编辑区。`);
          const fresh = await reload().catch(() => undefined);
          if (streamRun.current !== runId) return;
          if (fresh?.input_fingerprint) setEditFingerprint(fresh.input_fingerprint);
        }
      }
    } catch (error) {
      if (streamRun.current === runId) {
        report(error);
        setNotice('生成已结束，页面没有刷新到已保存正文。');
      }
    } finally {
      if (streamRun.current === runId) {
        settledJob.current = streamJob.current;
        revealRef.current = null;
        streamLive.current = false;
        setStreaming(false); setStopping(false);
        setStreamStage('');
        setStreamHasText(false);
        setStreamFinishing(false);
      }
    }
  }

  const streamChrome = volumeStreamChrome({
    streaming,
    busy: !!(projectBusy || busy),
    streamFailed,
  });



  const generatedDirectory: GeneratedDirectory | null = technicalOutline && outlineChapter && technicalOutline.headings.length > 0 ? {
    title: technicalOutline.title,
    chapterId: technicalOutline.chapter_id,
    headings: technicalOutline.headings,
    missing: technicalOutline.missing,
    unassigned: technicalOutline.unassigned_requirements ?? [],
    reviewTitles: workspace.technical_needs_review ?? [],
    chapterContent: outlineChapter.id === chapterId ? content : outlineChapter.content,
    confirmed: (workspace.plan_confirmed_effective ?? workspace.plan_confirmed) && !outlineFailure.failed,
    canPrepare: projectCan(workspace, 'prepare_sources') && !modified,
    canGenerate: outlineChapter.permissions?.generate !== false,
    busy: combinedBusy || directoryPreparing,
    onSave: saveDirectory,
    onGenerate: generateDirectory,
    onOpen: () => selectChapter(outlineChapter.id, 'technical'),
    onCoverage: () => navigate('analyze'),
  } : null;

  function currentRangeFor(sectionKey: string) {
    return technicalOutline && sectionKey ? sectionRangeByKey(content, technicalOutline.headings, sectionKey) : null;
  }

  function suggestCurrentSection() {
    if (preambleNavigation || !techSection) {
      setNotice('已定位到卷首导语；导语不属于第一章，请直接在正文卷首编辑，写作助手不会把第一章作为替换目标。');
      return;
    }
    const range = currentSectionRange;
    const selected = range ? selectionWithinSection(range, paperSelection) : null;
    if (applyMode === 'replace_selection' && !selected) {
      setNotice('请先在当前节正文中选择要替换的文字，再生成建议。');
      return;
    }
    // 候选与生成时的模式/节/选区强绑定：之后任一变化都要求重新生成（review 契约）
    setSuggestionBinding({
      mode: applyMode,
      sectionKey: techSection,
      selectedText: applyMode === 'replace_selection' ? selected?.text : undefined,
    });
    void ops.suggestSection(techSection, {
      mode: applyMode,
      selectedText: applyMode === 'replace_selection' ? selected?.text : undefined,
    });
  }

  // 生成后模式/节/选区任一变化即刻作废旧候选，防止跨模式误写
  useEffect(() => {
    if (!candidate || !suggestionBinding) return;
    const range = currentSectionRange;
    const selected = range ? selectionWithinSection(range, paperSelection) : null;
    const changed = bindingChanged(suggestionBinding, {
      mode: applyMode,
      sectionKey: techSection,
      selectedText: applyMode === 'replace_selection' ? selected?.text : undefined,
    });
    if (changed) {
      ops.setSuggestion(null);
      setApplyPreview(null);
      setNotice('写入模式、小节或选区已变化，请重新生成修改建议。');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [applyMode, techSection, paperSelection, candidate, suggestionBinding, currentSectionRange]);

  function openApplyPreview(value: Candidate) {
    if (preambleNavigation) {
      setNotice('卷首导语只做定位核对；请直接编辑导语，不能把建议写回第一章。');
      return;
    }
    if (!candidateMatchesBinding(value, suggestionBinding)) {
      setNotice('这份候选与当前写入模式、小节或选区不一致，请重新生成。');
      return;
    }
    const mode = suggestionBinding?.mode ?? 'replace_section';
    const sectionKey = value.section_key || techSection;
    const range = currentRangeFor(sectionKey);
    if (!range) {
      setNotice('请先确认目录并把光标放入要修改的小节。');
      return;
    }
    if (modified) {
      setNotice('编辑区有未保存的修改，请先保存或撤销，再写入助手候选。');
      return;
    }
    const text = value.section_body ?? value.content;
    let selectedText: string | undefined;
    let cursorOffset: number | undefined;
    if (mode === 'replace_selection') {
      const selected = selectionWithinSection(range, paperSelection);
      if (!selected) {
        setNotice('请先在当前节正文中选择要替换的文字。');
        return;
      }
      selectedText = selected.text;
      cursorOffset = selected.bodyStart;
    }
    if (mode === 'insert_at_cursor') {
      const caret = paperRef.current?.caretOffset();
      if (caret === null || caret === undefined) { setNotice('当前纸面光标无法可靠对应原文位置，请重新定位或改用追加到本节。'); return; }
      cursorOffset = bodyRelativeOffset(range, caret);
    }
    const beforeBody = range.body;
    setApplyPreview({
      candidate: value,
      mode,
      section: sectionKey,
      beforeBody,
      afterBody: previewSectionApply({ beforeBody, mode, text, selectedText, cursorOffset }),
      selectedText,
      cursorOffset,
    });
  }

  async function postSectionApply(input: {
    section: string; mode: SectionApplyMode; text: string; selectedText?: string; cursorOffset?: number; undo?: boolean;
    appliedRevision?: number; expectedCurrentBody?: string;
  }) {
    if (!chapter || !held || !lease) return;
    setSectionApplying(true);
    try {
      const result = await request<TechnicalSectionApplyResult>(
        sectionApplyPath(workspace.project.id),
        token,
        'POST',
        buildSectionApplyBody({
          section: input.section,
          mode: input.mode,
          text: input.text,
          baseRevision: chapter.revision,
          selectedText: input.selectedText,
          cursorOffset: input.cursorOffset,
          leaseToken: lease.lease_token,
          appliedRevision: input.appliedRevision,
          expectedCurrentBody: input.expectedCurrentBody,
        }),
      );
      const nextChapter = { ...chapter, content: result.content, revision: result.chapter_revision, draft: null };
      setChapter(nextChapter);
      setContent(result.content);
      setEditFingerprint(result.input_fingerprint);
      epoch.current += 1;
      setApplyPreview(null);
      ops.setSuggestion(null);
      setLastAssistantApply(input.undo ? null : {
        chapterId,
        section: result.section_key || input.section,
        beforeBody: result.before_body,
        afterBody: result.after_body,
        appliedRevision: result.chapter_revision,
      });
      setNotice(input.undo ? '已撤销上次写入。' : '已写入并落库 · 可撤销');
      await reload().catch(() => undefined);
    } catch (error) {
      const message = applyErrorNotice(error);
      if (message) {
        setNotice(message);
        if ((error as { status?: number }).status === 409) await reload().catch(() => undefined);
      } else report(error);
    } finally {
      setSectionApplying(false);
    }
  }

  async function undoAssistantApply() {
    if (!lastAssistantApply || lastAssistantApply.chapterId !== chapterId) return;
    await postSectionApply({
      section: lastAssistantApply.section,
      mode: 'replace_section',
      text: lastAssistantApply.beforeBody,
      undo: true,
      appliedRevision: lastAssistantApply.appliedRevision,
      expectedCurrentBody: lastAssistantApply.afterBody,
    });
  }

  function chooseTechSection(value: string) {
    setPreambleNavigation(false);
    setTechSection(value);
  }

  const renderAssistantPanel = (inDrawer = false) => (
    <EditorAssistantPanel
      rightTab={rightTab} setRightTab={setRightTab} candidate={candidate} candidateIssue={candidateIssue} instruction={ops.instruction} setInstruction={ops.setInstruction}
      combinedBusy={combinedBusy} held={held} canEdit={canEdit} canGenerate={canGenerate} chapter={chapter} planCurrent={planCurrent} modified={modified} workspace={workspace}
      chapterId={chapterId} onViewInput={() => ops.setInputOpen(true)} onShowDiff={ops.showDiff} onSuggest={ops.suggest}
      technicalAssistant
      sections={assistantSections} section={techSection} setSection={chooseTechSection}
      preambleNavigation={preambleNavigation}
      onSuggestSection={suggestCurrentSection}
      sectionDetails={assistantSectionDetails}
      selectionAvailable={Boolean(currentSectionRange && selectionWithinSection(currentSectionRange, paperSelection))}
      onPreviewApply={openApplyPreview}
      onUndoApply={() => void undoAssistantApply()}
      undoAvailable={!!lastAssistantApply && lastAssistantApply.chapterId === chapterId}
      applyMode={applyMode}
      setApplyMode={setApplyMode}
      applying={sectionApplying}
      generating={streaming}
      draftReady={(outlineChapter?.content || content || '').trim().length > 20}
      collapseControl={inDrawer ? undefined : (
        <Tooltip title="收起对话助手以扩展编辑区">
          <Button
            size="small"
            type="text"
            icon={<RightOutlined />}
            aria-label="收起助手"
            onClick={() => setAssistantCollapsed(true)}
            data-testid="toggle-assistant-btn"
          />
        </Tooltip>
      )}
      selectionTools={(
        <SelectionRewritePanel projectId={workspace.project.id} chapter={chapter} content={content} selection={rewriteSelection}
          leaseToken={held && lease ? lease.lease_token : null} canGenerate={canEdit} busy={combinedBusy} token={token}
          onApplied={applyRewrite} onClear={() => setRewriteSelection(null)} report={report} />
      )}
      issueSummary={issueSummaryState({
        loading: loading || issues.loading, error: issues.error, modified: modified || streaming,
        data: issues.data, checks: workspace.checks, inputFingerprint: workspace.input_fingerprint, volume: chapter?.volume,
      })}
      issuesPanel={<EditorIssuePanel data={issues.data} loading={issues.loading} error={issues.error} filter={issues.filter} onFilterChange={issues.setFilter}
        activeId={issues.activeId} highlightKey={issues.focusedKey ?? (held ? cursorKey : null)} locationsCurrent={issueLocationsCurrent} onLocate={locateIssue} onReload={issues.reload} />}
    />
  );

  return <>
    <div
      className={`editor-layout ${breakpoint.tier} ${directoryCollapsed ? 'directory-collapsed' : ''} ${assistantCollapsed ? 'assistant-collapsed' : ''}`}
      data-testid="editor-page-layout"
      data-breakpoint-tier={breakpoint.tier}
      data-editor-columns={breakpoint.editorColumns}
    >
      {/* 1. 左侧章节大纲树面板 */}
      {!directoryCollapsed && !breakpoint.isSubCompact ? (
        <aside className="chapter-directory chapter-directory-panel is-wps" data-testid="editor-directory-panel">
          <div className="directory-panel-header">
            <div className="directory-panel-title">
              <span>目录</span>
              <span className="directory-panel-count">{generatedDirectory ? `${assistantSections.length} 个写作小节` : `${workspace.chapters.length} 节`}</span>
            </div>
            <Tooltip title="收起大纲面板以扩大编辑区"><Button size="small" type="text" icon={<LeftOutlined />} onClick={() => setDirectoryCollapsed(true)} data-testid="collapse-outline-btn" /></Tooltip>
          </div>
          <div className="directory-tree-scroll" style={{ flex: 1, overflow: 'auto' }}>
            <OutlineTreeView
              nodes={outlineNodes}
              activeVolume={volume}
              directory={generatedDirectory}
              plain
              selectedChapterId={chapterId}
              onSelectChapter={node => selectChapter(node.id, node.volume as Volume)}
              onNavigateToEditor={id => selectChapter(id)}
            />
          </div>
          {!generatedDirectory && (() => {
            const confirmed = workspace.chapters.filter(item => item.writing_input?.is_current).length;
            const total = workspace.chapters.length;
            const pct = total ? Math.round(confirmed / total * 100) : 0;
            const words = workspace.chapters.reduce((sum, item) => sum + (item.content?.replace(/\s/g, '').length ?? 0), 0);
            return (
            <div className="directory-bottom">
              <div className="directory-plan-card">
                <div className="directory-plan-top">
                  <span>方案确认进度</span>
                  <b>{pct}%</b>
                </div>
                <div className="directory-plan-bar" aria-hidden="true"><i style={{ width: `${pct}%` }} /></div>
                <div className="directory-plan-note">
                  已确认 {confirmed} / {total} 节 · 正文约 {words} 字 · 每节独立办理
                </div>
                <Button block size="small" type="primary" onClick={() => ops.setPlanOpen(true)} disabled={combinedBusy || !workspace.parse_confirmed} data-testid="editor-open-plan-btn">写作方案与大纲确认</Button>
              </div>
            </div>
            );
          })()}
        </aside>
      ) : (
        <aside className="chapter-directory-collapsed-strip" data-testid="editor-directory-collapsed-strip">
          <Tooltip title="展开大纲树" placement="right">
            <Button
              size="small"
              type="text"
              icon={<RightOutlined />}
              aria-label="展开大纲"
              onClick={() => {
                if (breakpoint.isSubCompact) setOutlineDrawerOpen(true);
                else setDirectoryCollapsed(false);
              }}
              data-testid="expand-outline-btn"
            />
          </Tooltip>
        </aside>
      )}

      {/* 2. 中间正文编辑区 */}
      <section className="editor-center" data-testid="editor-center-section">
        <OutlineRebuildNotice
          disabled={combinedBusy || modified}
          onBusyChange={setRebuildingOutline}
          onRebuilt={() => {
            setNotice('模型目录已重新生成，请逐条核对后再确认。');
            void refreshOutlineChapter().catch(() => undefined);
          }}
        />
        {honesty.degraded && (
          <Alert
            className="editor-notice"
            type="warning"
            showIcon
            data-testid="parse-honesty-warning"
            message="解析结果不完整"
            description={honesty.text}
          />
        )}
        {workspace.technical_kb && !workspace.technical_kb.ready && (
          <Alert
            className="editor-notice"
            type="warning"
            showIcon
            data-testid="technical-kb-missing"
            message="企业知识库未齐备"
            description={`缺 ${workspace.technical_kb.missing.join(' / ')}。仍可生成，但相关节企业 RAG 为空并标待补，不会静默假成功。`}
          />
        )}
        {workspace.writer_model?.name && (
          <div className="muted" data-testid="writer-model-status" style={{ marginBottom: 8 }}>
            正文模型 {workspace.writer_model.name}
            {workspace.writer_model.is_real
              ? (workspace.writer_model.is_local ? ' · 本地真实' : ' · 真实')
              : ' · 替身'}
            {workspace.tender_index?.chunk_count
              ? ` · 本标 ${workspace.tender_index.chunk_count} 片`
              : ''}
          </div>
        )}
        {generatedDirectory && (
          <div className="editor-main-path" data-testid="technical-main-path" style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 8 }}>
            <Segmented<OutlineMode>
              data-testid="outline-mode-switch"
              value={outlineModeOf(technicalOutline)}
              disabled={!generatedDirectory.canPrepare || !!generatedDirectory.busy || loading || modified}
              options={[
                { value: 'scoring_mirror', label: '评分镜像' },
                (technicalOutline?.outline_source ?? workspace.outline_source) === 'requirement_mirror'
                  ? { value: 'topic', label: '需求清单镜像' }
                  : { value: 'topic', label: '主题编排' },
              ]}
              onChange={value => void run(() => changeOutlineMode(value))}
            />
            {(outlineModeNotice || ((technicalOutline?.outline_source ?? workspace.outline_source) === 'requirement_mirror' && technicalOutline?.outline_mode_reason)) &&
              <span className="muted" data-testid="outline-mode-reason">{outlineModeNotice || technicalOutline?.outline_mode_reason}</span>}
            <Button
              type={generatedDirectory.confirmed ? 'default' : 'primary'}
              disabled={generatedDirectory.confirmed || !generatedDirectory.canPrepare || !!generatedDirectory.busy || modified || loading}
              onClick={() => {
                if ((generatedDirectory.unassigned?.length ?? 0) > 0) {
                  setUnassignedModalOpen(true);
                  return;
                }
                void generatedDirectory.onSave({
                  title: generatedDirectory.title,
                  headings: generatedDirectory.headings.map(outlineHeadingPayload),
                  confirm: true,
                }).catch(report);
              }}
            >{generatedDirectory.confirmed ? '目录已确认' : '确认目录'}</Button>
            <Button
              data-testid="main-path-fact-sheet"
              onClick={() => {
                const sheet = workspace.global_fact_sheet;
                factSheetForm.setFieldsValue({
                  project_name: factScalar(sheet?.project_name) || workspace.project.name || '',
                  client_name: factScalar(sheet?.client_name),
                  service_period: factScalar(sheet?.service_period),
                  warranty_period: factScalar(sheet?.warranty_period),
                  sla_response: factScalar(sheet?.sla_response),
                  on_site_staff: factScalar(sheet?.on_site_staff),
                  project_manager: factScalar(sheet?.project_manager),
                  target_models_text: (sheet?.target_models ?? []).join(', '),
                  tech_route: factScalar(sheet?.tech_route),
                });
                setFactSheetOpen(true);
              }}
            >全局事实表</Button>
            {(workspace.commitment_ledger?.entries?.length ?? 0) > 0 && (
              <Button
                data-testid="main-path-commitments"
                onClick={() => setCommitmentOpen(true)}
              >承诺拍板{(workspace.commitment_ledger?.entries ?? []).filter(item => item.tier === 'T2' && item.decision !== 'approve').length ? `（${(workspace.commitment_ledger?.entries ?? []).filter(item => item.tier === 'T2' && item.decision !== 'approve').length}）` : ''}</Button>
            )}
            <Button
              type="primary"
              danger={streaming}
              data-testid={streaming ? 'main-path-stop' : 'main-path-generate'}
              disabled={streaming ? stopping : (!generatedDirectory.confirmed || !!generatedDirectory.busy || !generatedDirectory.canGenerate || modified || loading)}
              onClick={() => {
                if (streaming) stopDirectoryStream();
                else void generateDirectory().catch(() => undefined);
              }}
            >{stopping ? '正在停止…' : streaming ? streamChrome.label : existingFormalText ? '重新生成整卷' : '开始生成'}</Button>
            {!streaming && pendingSections.length > 0 && generatedDirectory.confirmed && (
              <Button data-testid="main-path-continue-pending"
                disabled={!!generatedDirectory.busy || !generatedDirectory.canGenerate || modified || loading}
                onClick={() => void continuePendingSections()?.catch(() => undefined)}
              >继续未完成（{pendingSections.length} 节）</Button>
            )}
            {!streaming && failedSectionCount > 0 && generatedDirectory.confirmed && (
              <Button
                data-testid="main-path-retry-failed"
                disabled={outlineBoundaryProblem || !!generatedDirectory.busy || !generatedDirectory.canGenerate || modified || loading}
                onClick={() => void retryFailedSections()?.catch(() => undefined)}
              >重试失败章节（{failedSectionCount}）</Button>
            )}
            {generatedDirectory.confirmed && !streaming && (
              <Button type="primary" data-testid="editor-next-coverage" disabled={modified || loading || combinedBusy} title={modified ? '请先提交个人草稿' : undefined} onClick={() => navigate('analyze')}>下一步：进入覆盖视图质检</Button>
            )}
            {generatedDirectory.confirmed && outlineBoundaryProblem && !streaming && !loading && (
              <span className="muted" role="status" data-testid="outline-boundary-warning">正文与目录标题无法唯一对应，请核对重复、缺失或顺序错误的标题后再续写。</span>
            )}
            {modified && !streaming && <span className="muted" role="status">请先提交个人草稿，再调整目录或开始生成。</span>}
            {!generatedDirectory.confirmed && !outlineFailure.failed && <span className="muted">{directoryPreparing ? '正在读取正文与准备编辑状态，请稍候。' : '请先核对并确认目录，再开始生成。'}</span>}
          </div>
        )}
        {orphanedOutlineContent.length > 0 && (
          <Alert
            className="editor-notice"
            type="warning"
            showIcon
            data-testid="outline-orphaned-content"
            message={`有 ${orphanedOutlineContent.length} 段原正文未匹配到新目录`}
            description={(
              <Space size={6} wrap>
                <span>正文已保留，不会静默丢失；重建同名标题可自动回迁。</span>
                <Button size="small" type="link" onClick={() => setOrphanViewerOpen(true)} data-testid="view-outline-orphans">查看保留正文</Button>
              </Space>
            )}
          />
        )}

        <div className="editor-toolbar" data-testid="technical-editor-toolbar">
          <Space size={6} wrap>
            <Tooltip title="撤回"><Button size="small" icon={<UndoOutlined />} onClick={() => paperRef.current?.undo()} disabled={!held || combinedBusy} /></Tooltip>
            <Tooltip title="重做"><Button size="small" icon={<RedoOutlined />} onClick={() => paperRef.current?.redo()} disabled={!held || combinedBusy} /></Tooltip>
            <span className="toolbar-divider" aria-hidden="true" />
            <Tooltip title="标题"><Button size="small" onClick={() => paperRef.current?.heading(2)} disabled={!held || combinedBusy}>标题</Button></Tooltip>
            <Tooltip title="正文"><Button size="small" onClick={() => paperRef.current?.paragraph()} disabled={!held || combinedBusy}>正文</Button></Tooltip>
            <Tooltip title="加粗"><Button size="small" icon={<BoldOutlined />} onClick={() => paperRef.current?.bold()} disabled={!held || combinedBusy} data-testid="toolbar-bold" /></Tooltip>
            <Tooltip title="下划线"><Button size="small" icon={<UnderlineOutlined />} onClick={() => paperRef.current?.underline()} disabled={!held || combinedBusy} data-testid="toolbar-underline" /></Tooltip>
            <span className="toolbar-divider" aria-hidden="true" />
            <Tooltip title="项目符号"><Button size="small" icon={<UnorderedListOutlined />} onClick={() => paperRef.current?.bullet()} disabled={!held || combinedBusy} /></Tooltip>
            <Tooltip title="编号"><Button size="small" icon={<OrderedListOutlined />} onClick={() => paperRef.current?.ordered()} disabled={!held || combinedBusy} /></Tooltip>
            <Tooltip title="表格"><Button size="small" icon={<TableOutlined />} onClick={() => paperRef.current?.table()} disabled={!held || combinedBusy} data-testid="toolbar-table" /></Tooltip>
            <Tooltip title="图片说明"><Button size="small" icon={<PictureOutlined />} onClick={() => paperRef.current?.insertParagraph('（图：请替换为示意图）')} disabled={!held || combinedBusy} /></Tooltip>
            <span className="toolbar-divider" aria-hidden="true" />
            <Tooltip title="版本历史（次级）"><Button size="small" type="text" icon={<HistoryOutlined />} onClick={viewVersions} disabled={combinedBusy || !chapter}>版本</Button></Tooltip>
          </Space>
          <Space size={6} className="editor-toolbar-actions">
            {savedAt && <span className="saved-at" data-testid="editor-saved-at">{savedAt} {chapter?.draft?.base_revision === chapter?.revision && chapter?.draft?.content !== chapter?.content ? '草稿已保存（未提交）' : '已提交正文'}</span>}
            {(dirty || (autosavePaused && held)) && (
              <Tooltip title={[autosavePaused && held ? '自动保存已暂停：手动保存或提交后恢复' : '', dirty ? '有未保存修改' : ''].filter(Boolean).join('；')}>
                <Tag color={dirty ? 'warning' : 'orange'} className="editor-save-state-badge" data-testid="editor-save-state-badge" icon={dirty ? <SaveOutlined /> : undefined}>
                  {dirty && <span data-testid="dirty-status-tag">未保存</span>}
                  {dirty && autosavePaused && held ? ' · ' : ''}
                  {autosavePaused && held && <span data-testid="autosave-paused-tag">自动保存暂停</span>}
                </Tag>
              </Tooltip>
            )}
            <Button size="small" icon={<SaveOutlined />} onClick={saveDraft} disabled={combinedBusy || !held || !dirty} type={dirty ? "dashed" : "default"} data-testid="toolbar-save-draft-btn">保存草稿{dirty ? ' *' : ''}</Button>
            <Button type="primary" size="small" onClick={commit} disabled={combinedBusy || !held || !chapter} loading={busy}>提交本节</Button>
          </Space>
        </div>

        <div className="editor-scroll">
          {sourceAdvice && <Alert className="editor-notice" type="warning" showIcon message="取值由数据源决定，助手不能代改" action={<Space><Button size="small" onClick={() => navigate('analyze')}>回到分析</Button><Button size="small" onClick={() => navigate('analyze')}>回到分析里的承诺</Button></Space>} closable onClose={() => setSourceAdvice(false)} />}
          {fingerprintRecovery && (
            <Alert
              className="editor-notice"
              type="warning"
              showIcon
              data-testid="fingerprint-recovery-alert"
              message={fingerprintRecovery.message || '项目条款、事实、证据或正文已变化，本次没有写入；当前文字仍在页面。'}
              action={
                <Button size="small" type="primary" loading={fingerprintRecovering} onClick={() => void recoverFingerprintWrite()} data-testid="fingerprint-recovery-btn">
                  刷新最新来源并保留当前草稿重试
                </Button>
              }
              closable
              onClose={() => setFingerprintRecovery(null)}
            />
          )}
          {notice && <Alert className="editor-notice" showIcon type={notice.includes('变化') || notice.includes('失败') || notice.includes('失效') ? 'warning' : 'info'} message={notice} closable onClose={() => setNotice('')} />}
          {lock.lockLost && (
            <Alert data-testid="lock-lost-banner" className="editor-notice" type="warning" showIcon message={LOCK_LOST_NOTICE}
              action={<Button size="small" type="primary" onClick={() => void resumeEditing()}>{RESUME_ACTION_LABEL}</Button>} />
          )}

          {loading && !chapter ? (
            <div className="chapter-loading-skeleton" data-testid="chapter-loading-skeleton" aria-live="polite">
              <Skeleton active title={{ width: '38%' }} paragraph={{ rows: 8, width: ['92%', '96%', '88%', '94%', '76%', '90%', '64%', '82%'] }} />
              <span className="muted">正在加载章节内容…</span>
            </div>
          ) : chapter ? <article className="editor-chapter-shell" ref={editorWrapperRef} style={{ position: 'relative' }} onMouseUp={handleContainerMouseUp}>
            <SelectionBubble visible={selectionBubble.visible} position={selectionBubble.position} selectedText={selectionBubble.text} onPolish={handleBubblePolish} onComplianceQa={handleBubbleComplianceQa} onClear={handleBubbleClear} />
            {systemKind && activeChapter && <SystemChapterPanel chapterId={activeChapter.id} canGenerate={chapterCan(activeChapter, 'edit') && dataPermission.canEdit} />}
            {!held && canEdit && !combinedBusy && !lock.lockLost && <Alert className="editor-notice" type="info" showIcon message="当前尚未取得正文编辑权，暂可浏览；获得编辑权后可修改及提交。" />}
            {isReadOnlyView && !systemKind && <ReadonlyBanner banner reason={dataPermission.readOnlyReason || '当前章节处于只读浏览状态'} scope={dataPermission.scopeName || activeChapter?.title || volumeName(chapter.volume)} roleName={dataPermission.roleLabel} style={{ marginBottom: 16 }} />}

            {showHistoryCommitmentNotice && historyCommitmentNotice && (
              <Alert
                className="editor-notice"
                type="warning"
                showIcon
                data-testid="history-commitment-notice"
                message={historyCommitmentNotice.message}
                description={historyCommitmentNotice.filenames.length > 0 ? (
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {historyCommitmentNotice.filenames.map(name => <li key={name}>{name}</li>)}
                  </ul>
                ) : undefined}
                closable
                onClose={() => void dismissHistoryCommitmentNotice()}
                style={{ marginBottom: 12 }}
              />
            )}

            {!held && shownVariables.length > 0 && (
              <div data-testid="unheld-editor-text">
                {shownVariables.map(node => <VariableChip key={`${node.kind}-${node.ref}-${node.start}`} node={node} onGoToSource={goToSource} />)}
              </div>
            )}
            {held && shownVariables.length > 0 && (
              <div data-testid="editor-variable-bar">
                {shownVariables.map(node => <VariableChip key={`${node.kind}-${node.ref}-${node.start}`} node={node} onGoToSource={goToSource} />)}
              </div>
            )}
            {invalidVariables.length > 0 && (
              <Alert data-testid="invalid-variables-notice" type="warning" showIcon message={`${invalidVariables.length} 个变量已失效`}
                action={<Button size="small" onClick={() => goToSource(invalidVariables[0].source)}>{sourceLabel(invalidVariables[0].source)}</Button>} />
            )}
            <div className={held ? 'chapter-editor-editable-wrapper' : 'chapter-editor-unheld-view'} data-testid={held ? 'paper-editor-held' : 'unheld-editor-view'}>
              <PaperEditor
                ref={paperRef}
                title={chapter.title}
                markdown={content}
                editable={held && !combinedBusy}
                issueAnchors={issueAnchors}
                focusedIssueKey={issues.focusedKey}
                onIssueAnchor={showParagraphIssues}
                generating={streaming}
                streamStage={streamStage}
                streamFinishing={streamFinishing}
                waitingForFirstText={streaming && !streamHasText}
                onChange={value => { lock.markActivity(); setContent(value); }}
                onActivity={() => lock.markActivity()}
                sectionHeadings={chapterId === technicalOutline?.chapter_id ? technicalOutline.headings : []}
                onSectionChange={section => {
                  if (section && section.key !== techSection) chooseTechSection(section.key);
                }}
                onSelection={range => {
                  selection.current = range ? { start: range.start, end: range.end } : null;
                  setPaperSelection(range);
                  // ProseMirror 的 selectionUpdate 是比 document.selectionchange 更可靠的纸面选区真相源。
                  // 键盘快速划选时浏览器 selectionchange 可能滞后或丢失，气泡必须随编辑器回调同步出现。
                  if (range?.text.trim()) {
                    const root = editorWrapperRef.current;
                    const winSel = window.getSelection();
                    const rect = winSel?.rangeCount ? winSel.getRangeAt(0).getBoundingClientRect() : null;
                    const wrapperRect = root?.getBoundingClientRect();
                    setSelectionBubble({
                      visible: true,
                      position: rect && wrapperRect ? {
                        top: Math.max(10, rect.top - wrapperRect.top - 8),
                        left: Math.max(16, rect.left - wrapperRect.left + rect.width / 2),
                      } : { top: 20, left: 160 },
                      text: range.text,
                    });
                  } else {
                    setSelectionBubble(prev => ({ ...prev, visible: false }));
                  }
                }}
              />
            </div>

            <div className="document-footer">
              <div className="document-footer-metrics" data-testid="editor-word-count" style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
                <span className="muted" data-testid="word-count-text">{wordCountInfo.charCount} 字{wordCountInfo.targetLength ? ` / 目标 ${wordCountInfo.targetLength} 字` : ''} · {dirty ? '未保存修改' : modified ? '与已提交正文不一致' : '与已保存草稿/正文一致'}</span>
                {wordCountInfo.targetLength && wordCountInfo.targetLength > 0 ? (
                  <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 160 }}>
                    <Progress percent={wordCountInfo.progressPercent} size="small" status={wordCountInfo.status === 'above_target' ? 'exception' : wordCountInfo.status === 'on_target' ? 'success' : 'active'} style={{ width: 100, margin: 0 }} data-testid="word-count-progress" />
                    <Tooltip title={wordCountInfo.hint}><Tag color={wordCountInfo.status === 'on_target' ? 'success' : wordCountInfo.status === 'above_target' ? 'warning' : 'default'} data-testid="word-count-status-tag">{wordCountInfo.label}</Tag></Tooltip>
                  </div>
                ) : null}
              </div>
              <Space>
                <Button size="small" onClick={ops.keepLocalText} disabled={!content}>保留当前文字到本地</Button>
                <Button size="small" type={dirty && canEdit ? 'primary' : 'default'} icon={<SaveOutlined />} onClick={saveDraft} disabled={combinedBusy || !held || !dirty} data-testid="save-draft-btn">保存草稿{dirty ? ' *' : ''}</Button>
              </Space>
            </div>
            {chapter.draft && <Button size="small" danger disabled={combinedBusy} onClick={ops.deleteOwnDraft}>明确删除本人已保存草稿</Button>}
            {chapter.draft && chapter.draft.base_revision !== chapter.revision && <Card size="small" title={`旧草稿（基于 v${chapter.draft.base_revision}，未自动覆盖）`}
              extra={<Button size="small" disabled={combinedBusy || !held} onClick={() => ops.reviewRecovery({ title: `旧草稿 v${chapter.draft!.base_revision}`, content: chapter.draft!.content, source_kind: 'draft', input_fingerprint: chapter.draft!.input_fingerprint ?? null })}>核对并恢复</Button>} className="old-draft"><pre>{chapter.draft.content}</pre></Card>}
          </article> : <Empty description="当前没有可编辑章节" />}
        </div>
        {chapter && (
          <div className="editor-dock" data-testid="editor-dock">
            {held && canEdit && <ParagraphLocksBar
              projectId={workspace.project.id}
              chapter={chapter}
              content={content}
              token={token}
              canEdit={canEdit}
              busy={combinedBusy}
              cursor={() => paperRef.current?.caretOffset() ?? null}
              onChanged={async () => { setChapter(await request<Chapter>(`/api/chapters/${chapterId}`, token)); }}
              report={report}
            />}
            <Tooltip title="跳到光标位置">
              <button type="button" className="paper-jump-btn" onClick={jumpToCaret} aria-label="跳到光标位置" data-testid="jump-to-caret-btn">
                <ArrowDownOutlined />
              </button>
            </Tooltip>
          </div>
        )}
      </section>

      {/* 3. 右侧对话助手与面板 */}
      {breakpoint.isSubCompact ? (
        <aside className="assistant-collapsed-strip" data-testid="editor-assistant-collapsed-strip">
          <Tooltip title="打开写作助手" placement="left">
            <Button
              size="small"
              type="text"
              icon={<LeftOutlined />}
              aria-label="打开写作助手"
              onClick={() => setAssistantDrawerOpen(true)}
              data-testid="toggle-assistant-btn"
            />
          </Tooltip>
        </aside>
      ) : assistantCollapsed ? (
        <aside className="assistant-collapsed-strip" data-testid="editor-assistant-collapsed-strip">
          <Tooltip title="展开对话助手" placement="left">
            <Button
              size="small"
              type="text"
              icon={<LeftOutlined />}
              aria-label="展开助手"
              onClick={() => setAssistantCollapsed(false)}
              data-testid="toggle-assistant-btn"
            />
          </Tooltip>
        </aside>
      ) : renderAssistantPanel()}
    </div>

    {/* 4. 差异对比 Modal */}
    <Modal title="写入确认 · 整章建议差异" cancelText="放弃这次写入" width="min(960px, 92vw)" open={!!ops.diff} onCancel={() => ops.setDiff(null)} onOk={ops.apply} okText="确认写入当前草稿"
      okButtonProps={{ disabled: !held || combinedBusy || !ops.reviewed || !chapter || !ops.diff || !!candidateProblem(ops.diff, workspace.input_fingerprint, chapter.revision) }}>
      <div className="diff-description"><AiTag variant={ops.diff?.is_real_model ? 'model' : 'demo'} />将替换当前整章编辑内容；保存草稿不会提交正文，提交本节后才用于检查和导出。</div>
      <div className="diff-columns"><div><h4>当前内容</h4><pre className="diff-before">{content || '（空正文）'}</pre></div><div><h4>建议写入</h4><pre className="diff-after">{ops.diff?.content}</pre></div></div>
      <label className="review-checkbox"><input type="checkbox" checked={ops.reviewed} onChange={e => ops.setReviewed(e.target.checked)} /> 我已逐字核对原文、证据和承诺，并确认整章修改合理</label>
    </Modal>

    {/* 5. 版本历史与差异对比抽屉 */}
    <EditorDiffDrawer open={versionsOpen} onClose={() => setVersionsOpen(false)} versions={versions} currentContent={content} currentRevision={chapter?.revision} combinedBusy={combinedBusy} held={held}
      dirty={modified || (!!chapter?.draft && chapter.draft.content !== chapter.content)} system={!!systemKind} inputFingerprint={workspace.input_fingerprint} onReviewRecovery={ops.reviewRecovery} onRollback={target => void rollbackTo(target)} />

    {/* 6. 辅助抽屉（方案、恢复、快照、来源核对） */}
    <EditorAuxiliaryDrawers
      chapterId={chapterId} candidate={candidate} candidateIssue={candidateIssue} inputOpen={ops.inputOpen} onCloseInput={() => ops.setInputOpen(false)}
      planOpen={ops.planOpen} onClosePlan={() => ops.setPlanOpen(false)} recovery={ops.recovery} recoveryReviewed={ops.recoveryReviewed}
      onReviewRecoveryChecked={ops.setRecoveryReviewed} onCancelRecovery={() => ops.setRecovery(null)} onSaveRecovery={ops.saveRecovery}
      onReviewSourcesForRecovery={() => ops.reviewCurrentSources('recovery')} sourceReview={ops.sourceReview} onCloseSourceReview={() => ops.setSourceReview(null)}
      sourceReviewed={ops.sourceReviewed} onSourceReviewedChange={ops.setSourceReviewed} onReloadSources={() => ops.sourceReview && ops.reviewCurrentSources(ops.sourceReview.target)}
      onConfirmSources={ops.confirmCurrentSources} content={content} busy={busy} combinedBusy={combinedBusy} held={held} canEdit={canEdit}
    />

    {/* 6.5 承诺拍板抽屉（ISSUE-083 PR-2）：T2 增值承诺批准/拒绝 */}
    <CommitmentDrawer
      open={commitmentOpen}
      onClose={() => setCommitmentOpen(false)}
      entries={workspace.commitment_ledger?.entries ?? []}
      ledgerVersion={workspace.commitment_ledger?.version}
      canDecide={canEdit}
      busy={combinedBusy}
      onDecide={async (entry, decision, note) => {
        await mutate(
          `/api/v1/projects/${workspace.project.id}/commitments/${encodeURIComponent(entry.commitment_key)}/decision`,
          'POST',
          { decision, note },
        );
      }}
    />

    {/* 7. 窄屏写作助手抽屉 */}
    {breakpoint.isSubCompact && (
      <Drawer title="写作助手" className="assistant-drawer" open={assistantDrawerOpen} onClose={() => setAssistantDrawerOpen(false)} width="min(430px, 94vw)" placement="right" data-testid="editor-assistant-drawer">
        {renderAssistantPanel(true)}
      </Drawer>
    )}

    {/* 8. 章节大纲树抽屉 */}
    <Drawer title="章节大纲与目录树" open={outlineDrawerOpen} onClose={() => setOutlineDrawerOpen(false)} width="min(420px, 92vw)" placement="left" data-testid="editor-outline-drawer">
      <OutlineTreeView
        nodes={outlineNodes} activeVolume={volume} directory={generatedDirectory} plain
        selectedChapterId={chapterId} onSelectChapter={node => { selectChapter(node.id, node.volume as Volume); setOutlineDrawerOpen(false); }}
        onNavigateToEditor={id => { selectChapter(id); setOutlineDrawerOpen(false); }}
      />
    </Drawer>

    <Modal
      title={applyPreview ? `${applyModeLabel(applyPreview.mode)}预览` : '写入预览'}
      open={!!applyPreview}
      onCancel={() => setApplyPreview(null)}
      width="min(920px, 94vw)"
      data-testid="section-apply-preview"
      footer={<Space>
        <Button onClick={() => setApplyPreview(null)}>取消</Button>
        <Button
          type="primary"
          loading={sectionApplying}
          data-testid="confirm-section-apply"
          onClick={() => applyPreview && void postSectionApply({
            section: applyPreview.section,
            mode: applyPreview.mode,
            text: applyPreview.candidate.section_body ?? applyPreview.candidate.content,
            selectedText: applyPreview.selectedText,
            cursorOffset: applyPreview.cursorOffset,
          })}
        >确认写入</Button>
      </Space>}
    >
      {applyPreview && (
        <div className="section-apply-diff" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
          <div>
            <h4>写入前</h4>
            <pre className="section-apply-preview-text" data-testid="apply-before-body">{applyPreview.beforeBody || '（空）'}</pre>
          </div>
          <div>
            <h4>写入后</h4>
            <pre className="section-apply-preview-text" data-testid="apply-after-body">{applyPreview.afterBody || '（空）'}</pre>
          </div>
        </div>
      )}
    </Modal>

    <Modal
      title="未匹配到新目录的原正文"
      open={orphanViewerOpen}
      onCancel={() => setOrphanViewerOpen(false)}
      footer={<Button type="primary" onClick={() => setOrphanViewerOpen(false)}>知道了</Button>}
      width="min(760px, 94vw)"
      data-testid="outline-orphans-modal"
    >
      <p className="muted">这些内容已从旧目录保留。需要迁回时，在目录中重建同名标题并保存，系统会按标题自动回迁。</p>
      {orphanedOutlineContent.map((item, index) => (
        <div key={`${item.number}-${item.title}-${index}`} data-testid="outline-orphan-item" style={{ marginBottom: 14 }}>
          <h4>{[item.number, item.title].filter(Boolean).join(' ')}</h4>
          <pre className="section-apply-preview-text" style={{ maxHeight: 220, overflow: 'auto' }}>{item.body}</pre>
        </div>
      ))}
    </Modal>

    {/* 8. 正文版本冲突检测与合并弹窗 */}
    <Modal
      title="正文已被其他成员更新" open={!!conflict} onCancel={() => setConflict(null)} width="min(880px, 92vw)" data-testid="conflict-resolution-modal"
      footer={<Space>
        <Button onClick={() => setConflict(null)} data-testid="conflict-cancel-btn">稍后处理</Button>
        <Button danger onClick={() => applyConflictResolution('discard')} data-testid="conflict-discard-btn">放弃本地，采用远程最新 (v{conflict?.remoteRevision})</Button>
        <Button type="primary" onClick={() => applyConflictResolution('overwrite')} disabled={!canEdit || combinedBusy} data-testid="conflict-overwrite-btn">保留本地修改并覆盖保存 (推进至 v{conflict?.remoteRevision})</Button>
      </Space>}
    >
      <Alert type="warning" showIcon message="正文已被其他成员更新" description={`您正在编辑的是 v${conflict?.baseRevision}，服务器最新内容是 v${conflict?.remoteRevision}。请先对比两边内容，再选择保留哪一份。`} style={{ marginBottom: 16 }} />
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        <div>
          <h4 style={{ marginBottom: 8, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}><span>您的本地内容（待保存）</span><Tag color="blue">本地</Tag></h4>
          <div data-testid="conflict-local-content" style={{ minHeight: 220, maxHeight: 360, overflowY: 'auto', padding: 12, background: '#f6ffed', border: '1px solid #b7eb8f', borderRadius: 4, whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontSize: 13, lineHeight: 1.6 }}>{conflict?.localContent || '（空正文）'}</div>
        </div>
        <div>
          <h4 style={{ marginBottom: 8, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}><span>服务器最新正文 (v{conflict?.remoteRevision})</span><Tag color="orange">远程最新</Tag></h4>
          <div data-testid="conflict-remote-content" style={{ minHeight: 220, maxHeight: 360, overflowY: 'auto', padding: 12, background: '#fffbe6', border: '1px solid #ffe58f', borderRadius: 4, whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontSize: 13, lineHeight: 1.6 }}>{conflict?.remoteContent || '（空正文）'}</div>
        </div>
      </div>
      <p className="muted" style={{ marginTop: 12, fontSize: 12 }}>说明：「保留本地修改」将使用最新版本号覆盖并保存为您个人的草稿；「放弃本地」将使用远程最新正文替换当前编辑器内容。</p>
    </Modal>

    {/* 9. 未挂载评分点/要求强提醒弹窗 */}
    <Modal
      title="未挂载池尚有未响应评分点"
      open={unassignedModalOpen}
      onCancel={() => setUnassignedModalOpen(false)}
      width="min(620px, 92vw)"
      data-testid="unassigned-warning-modal"
      footer={
        <Space>
          <Button onClick={() => setUnassignedModalOpen(false)}>返回目录挂载</Button>
          <Button
            danger
            disabled={!!generatedDirectory?.busy}
            onClick={() => {
              if (!generatedDirectory) return;
              setUnassignedModalOpen(false);
              void generatedDirectory.onSave({
                title: generatedDirectory.title,
                headings: generatedDirectory.headings.map(outlineHeadingPayload),
                confirm: true,
                allow_unassigned: true,
              });
            }}
          >
            仍强制确认
          </Button>
          <Button
            type="primary"
            disabled={!!generatedDirectory?.busy}
            onClick={() => {
              if (!generatedDirectory) return;
              setUnassignedModalOpen(false);
              void generatedDirectory.onSave({
                title: generatedDirectory.title,
                headings: generatedDirectory.headings.map(outlineHeadingPayload),
                confirm: true,
                auto_mount_unassigned: true,
              });
            }}
          >
            自动归入最匹配章节并确认
          </Button>
        </Space>
      }
    >
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 12 }}
        message={`当前还有 ${generatedDirectory?.unassigned?.length ?? 0} 条评分点或技术要求未挂载到目录，直接生成将导致漏响应。`}
      />
      <div style={{ maxHeight: 240, overflowY: 'auto', border: '1px solid #f0f0f0', borderRadius: 6, padding: '8px 12px' }}>
        {sortUnassignedPool(generatedDirectory?.unassigned ?? []).map(item => (
          <div key={item.requirement_id} style={{ padding: '4px 0', borderBottom: '1px dashed #f5f5f5', fontSize: 13 }}>
            {(item.pool_origin === 'user_removed' || removedRequirementIds.includes(item.requirement_id)) && <Tag color="orange">已删章节</Tag>}
            <Tag color={item.kind === 'scoring' ? 'gold' : 'blue'}>{item.digest_id || (item.kind === 'scoring' ? '评分点' : '技术要求')}</Tag>
            {typeof item.score === 'number' && <Tag color="red">{item.score} 分</Tag>}
            <span>{item.text}</span>
          </div>
        ))}
      </div>
    </Modal>

    {/* 10. 全局项目事实表（Global Fact Sheet）核对抽屉 */}
    <Drawer
      title="全局项目事实表（全书统一口径）"
      open={factSheetOpen}
      onClose={() => setFactSheetOpen(false)}
      width={460}
      data-testid="global-fact-sheet-drawer"
      extra={
        <Button type="primary" size="small" disabled={!canEdit || combinedBusy} onClick={() => void saveFactSheet()}>
          保存事实表
        </Button>
      }
    >
      {(workspace.global_fact_sheet?.identity_warnings?.length ?? 0) > 0 && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message="招标主体身份需人工复核"
          description={(
            <ul style={{ margin: 0, paddingInlineStart: 18 }}>
              {(workspace.global_fact_sheet?.identity_warnings ?? []).map(item => <li key={item}>{item}</li>)}
            </ul>
          )}
        />
      )}
      {factScalar(workspace.global_fact_sheet?.agency_name) && (
        <Form.Item label="招标代理机构（只读）">
          <Input value={factScalar(workspace.global_fact_sheet?.agency_name)} disabled />
        </Form.Item>
      )}
      <Form form={factSheetForm} layout="vertical" disabled={!canEdit || combinedBusy}>
        <Form.Item name="project_name" label="项目名称"><Input placeholder="招标项目全称" /></Form.Item>
        <Form.Item name="client_name" label="采购人 / 甲方名称"><Input placeholder="业主单位全称" /></Form.Item>
        <Form.Item name="service_period" label="服务期 / 工期"><Input placeholder="如：自合同签订之日起 3 年" /></Form.Item>
        <Form.Item name="warranty_period" label="质保期"><Input placeholder="如：验收合格后 1 年免费质保" /></Form.Item>
        <Form.Item name="sla_response" label="核心 SLA 响应标准"><Input placeholder="如：7×24小时，15分钟响应，2小时到场" /></Form.Item>
        <Form.Item name="on_site_staff" label="驻场人数与要求"><Input placeholder="如：常驻现场工程师不少于 2 人" /></Form.Item>
        <Form.Item name="project_manager" label="拟派项目经理"><Input placeholder="项目经理姓名/资质" /></Form.Item>
        <Form.Item name="target_models_text" label="核心投标/运维型号（逗号分隔）"><Input placeholder="如：OceanBase-V4, Model-X800" /></Form.Item>
        <Form.Item name="tech_route" label="总体技术路线"><Input.TextArea rows={3} placeholder="全书统一遵循的架构或运维路线" /></Form.Item>
      </Form>
    </Drawer>
  </>;
}

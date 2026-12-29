// 为什么有这个文件：技术方案正文在编辑台里按纸面排版，而不是展示 Markdown 源码。
// 它解决什么问题：标题、加粗、列表和表格可以直接改；保存时写回章节原有的 Markdown 字段。

import React, { forwardRef, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useRef, useState } from 'react';
import { EditorContent, useEditor } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import Underline from '@tiptap/extension-underline';
import Table from '@tiptap/extension-table';
import TableRow from '@tiptap/extension-table-row';
import TableHeader from '@tiptap/extension-table-header';
import TableCell from '@tiptap/extension-table-cell';
import Placeholder from '@tiptap/extension-placeholder';
import { docToMarkdown, markdownToDoc, pmPositionToMarkdownOffset, rawPaperSource, rawPaperTextSplice, joinPaperBlocks, preservePaperBlocks, serializeDocWithMapping, type DocSerialization, type PaperNode } from './paper-markdown';
import { estimatePaperPageCount, paperStackMinHeight } from './paper-pagination';
import { StreamingPaperView, type StreamingStage } from './StreamingPaperView';
import type { TechnicalHeading } from '../shared/types.ts';
import { sectionAtOffset } from './technical-section-apply-core.ts';
import { issueDecorationKey, PaperIssueMarkers, paperIssueDecorations, paperIssueRanges, paperHeadingPosition, type PaperIssueAnchor, type PaperIssueRange } from './paper-issue-markers';
import { TextSelection, type Transaction } from '@tiptap/pm/state';
import { ReplaceStep } from '@tiptap/pm/transform';
import type { Node as ProseMirrorNode } from '@tiptap/pm/model';

export interface PaperEditorHandle {
  undo: () => void;
  redo: () => void;
  bold: () => void;
  underline: () => void;
  heading: (level: 1 | 2 | 3) => void;
  paragraph: () => void;
  bullet: () => void;
  ordered: () => void;
  table: () => void;
  insertParagraph: (text: string) => void;
  caretOffset: () => number | null;
  selectedText: () => { start: number; end: number; text: string } | null;
  scrollToHeading: (number: string, title: string) => boolean;
  scrollToCaret: () => boolean;
  scrollToDocumentStart: () => boolean;
  selectText: (phrase: string) => boolean;
  locateIssueAnchor: (key: string, select: boolean) => boolean;
}

interface SourceProjection {
  editor: object;
  raw: string;
  canonical: string;
  blocks: string[];
  baseline: { raw: string; canonical: string; blocks: string[] };
}

function paperBlocks(doc: ProseMirrorNode) {
  const blocks: Array<{ identity: ProseMirrorNode; json: PaperNode }> = [];
  doc.forEach(node => blocks.push({ identity: node, json: node.toJSON() as PaperNode }));
  return blocks;
}

/** Fast path for editing one text run in a loaded list/table without rewriting neighboring raw cells. */
function preserveInlineEdit(loaded: SourceProjection, transaction: Transaction, document: ProseMirrorNode) {
  const step = transaction.steps[0];
  const before = transaction.before;
  if (transaction.steps.length !== 1 || !(step instanceof ReplaceStep)
    || step.slice.openStart || step.slice.openEnd || document.childCount !== before.childCount
    || loaded.blocks.length !== before.childCount) return null;
  const from = before.resolve(step.from), to = before.resolve(step.to);
  if (!from.depth || !from.parent.isTextblock || !from.sameParent(to)) return null;
  const insertedNode = step.slice.content.firstChild;
  if (step.slice.content.childCount > 1 || (insertedNode && !insertedNode.isText)) return null;
  const index = from.index(0);
  // A plugin-appended change elsewhere must be serialized too, not hidden by the inline shortcut.
  for (let i = 0; i < before.childCount; i += 1) {
    if (i !== index && !before.child(i).eq(document.child(i))) return null;
  }
  const start = from.before(1);
  const block = rawPaperTextSplice(
    loaded.blocks[index], before.child(index).toJSON() as PaperNode, document.child(index).toJSON() as PaperNode,
    step.from - start, step.to - start, insertedNode?.text ?? '',
  );
  if (block === null) return null;
  const blocks = loaded.blocks.slice();
  blocks[index] = block;
  return { markdown: joinPaperBlocks(loaded.raw, blocks), blocks };
}

interface Props {
  markdown: string;
  title?: string;
  editable: boolean;
  generating: boolean;
  streamStage?: StreamingStage;
  streamFinishing?: boolean;
  waitingForFirstText?: boolean;
  onChange: (markdown: string) => void;
  onActivity?: () => void;
  onSelection?: (range: { start: number; end: number; text: string } | null) => void;
  sectionHeadings?: TechnicalHeading[];
  issueAnchors?: PaperIssueAnchor[];
  focusedIssueKey?: string | null;
  onIssueAnchor?: (key: string) => void;
  onSectionChange?: (section: { key: string; number: string; title: string } | null) => void;
}

export const PaperEditor = forwardRef<PaperEditorHandle, Props>(function PaperEditor({ markdown, title, editable, generating, streamStage = '', streamFinishing = false, waitingForFirstText = false, onChange, onActivity, onSelection, sectionHeadings = [], onSectionChange, issueAnchors, focusedIssueKey, onIssueAnchor }, ref) {
  // The source is authoritative; the editor is a lossy projection (blank lines, list punctuation, table syntax).
  // Track the raw bytes independently of the display and never emit hydration/lease/decoration changes.
  const projection = useRef<SourceProjection | null>(null);
  const generatingRef = useRef(generating);
  const editableRef = useRef(editable);
  generatingRef.current = generating;
  editableRef.current = editable;
  const changeRef = useRef(onChange);
  const activityRef = useRef(onActivity);
  const selectionRef = useRef(onSelection);
  const sectionChangeRef = useRef(onSectionChange);
  const headingsRef = useRef(sectionHeadings);
  changeRef.current = onChange;
  activityRef.current = onActivity;
  selectionRef.current = onSelection;
  sectionChangeRef.current = onSectionChange;
  headingsRef.current = sectionHeadings;
  const sheetRef = useRef<HTMLDivElement>(null);
  const issueSelectRef = useRef(onIssueAnchor);
  issueSelectRef.current = onIssueAnchor;
  const issueRanges = useRef<{ doc: unknown; source: string; anchors: readonly PaperIssueAnchor[]; ranges: Map<string, PaperIssueRange> } | null>(null);
  // useEditor only uses initial content to instantiate; avoid full Markdown parsing on unrelated renders/stream deltas.
  const initialDoc = useRef<PaperNode | null>(null);
  if (!initialDoc.current) initialDoc.current = markdownToDoc(markdown);
  const [pageCount, setPageCount] = useState(1);
  // 流式跟随的对象是活跃光标而不是整篇文档底部：多节标书写靠前章节时，写作位置在文档中部。
  const [followPaused, setFollowPaused] = useState(false);
  const autoFollow = useRef(true);
  const expectedScrollTop = useRef<number | null>(null);
  const lastStreamingScrollTop = useRef<number | null>(null);
  const followAnimation = useRef(0);
  const syncPageLayout = useCallback(() => {
    const sheet = sheetRef.current;
    const surface = (sheet?.querySelector('.paper-streaming-view') ?? sheet?.querySelector('.paper-surface')) as HTMLElement | null;
    if (!surface || !sheet) return;
    const pages = estimatePaperPageCount(surface.scrollHeight);
    setPageCount(pages);
    sheet.style.minHeight = `${paperStackMinHeight(pages)}px`;
    sheet.dataset.pages = String(pages);
  }, []);
  const editor = useEditor({
    extensions: [
      StarterKit.configure({ heading: { levels: [1, 2, 3, 4, 5, 6] } }),
      Underline,
      Table.configure({ resizable: false }),
      TableRow,
      TableHeader,
      TableCell,
      Placeholder.configure({ placeholder: '编写本节投标响应。' }),
      PaperIssueMarkers,
    ],
    content: initialDoc.current,
    editable: editable && !generating,
    editorProps: {
      attributes: { class: 'paper-surface', 'aria-label': '章节正文' },
    },
    onUpdate: ({ editor: current, transaction }) => {
      // Tiptap setEditable emits an update event by default even when the transaction has no steps.
      // Only an actual edit to the document in an authorized, non-streaming editor may publish a draft.
      const loaded = projection.current;
      if (!transaction.docChanged || !current.isEditable || !editableRef.current || generatingRef.current || loaded?.editor !== current) return;
      const canonical = docToMarkdown(current.getJSON() as PaperNode);
      if (canonical === loaded.canonical) return;
      const next = canonical === loaded.baseline.canonical
        ? { markdown: loaded.baseline.raw, blocks: loaded.baseline.blocks }
        : (loaded.raw !== loaded.canonical ? preserveInlineEdit(loaded, transaction, current.state.doc) : null)
          ?? preservePaperBlocks({ markdown: loaded.raw, blocks: loaded.blocks }, paperBlocks(transaction.before).map(block => block.identity), paperBlocks(current.state.doc));
      projection.current = { ...loaded, raw: next.markdown, canonical, blocks: next.blocks };
      if (next.markdown === loaded.raw) return;
      activityRef.current?.();
      changeRef.current(next.markdown);
    },
  });

  // 完整序列化一次文档即得到 ProseMirror 位置 → Markdown 偏移映射表；
  // 文档对象不可变，选区/光标事件在同一版本内复用缓存，编辑后自动失效重建。
  const serializationCache = useRef<{ doc: unknown; source: string; serial: DocSerialization | null } | null>(null);
  const serializationOf = (editorInstance: NonNullable<typeof editor>): DocSerialization | null => {
    const doc = editorInstance.state.doc;
    const source = projection.current?.raw;
    if (source === undefined || projection.current?.editor !== editorInstance) return null;
    if (serializationCache.current?.doc !== doc || serializationCache.current.source !== source) {
      const raw = source === projection.current?.canonical
        ? serializeDocWithMapping(doc.toJSON() as PaperNode)
        : rawPaperSource(source).serialization;
      // Verify the mapped text against the *actual* ProseMirror positions. Unsupported projections
      // must not guess a write/lock offset; a normal source token maps exactly, even after normalization.
      let exact = raw.markdown === source;
      let segmentIndex = 0;
      let segmentOffset = 0;
      doc.descendants((node, pos) => {
        if (!exact || !node.isText || !node.text) return;
        let offset = 0;
        // The schema may merge neighboring text nodes; compare both streams in one linear pass.
        while (offset < node.text.length) {
          const segment = raw.segments[segmentIndex];
          if (!segment || segment.pmStart + segmentOffset !== pos + offset) { exact = false; break; }
          const length = Math.min(node.text.length - offset, segment.length - segmentOffset);
          const start = segment.mdStart + segmentOffset;
          if (length <= 0 || source.slice(start, start + length) !== node.text.slice(offset, offset + length)) {
            exact = false; break;
          }
          offset += length;
          segmentOffset += length;
          if (segmentOffset === segment.length) { segmentIndex += 1; segmentOffset = 0; }
        }
      });
      exact = exact && segmentIndex === raw.segments.length && segmentOffset === 0;
      serializationCache.current = { doc, source, serial: exact ? raw : null };
    }
    return serializationCache.current.serial;
  };
  const markdownOffsetAt = (editorInstance: NonNullable<typeof editor>, pos: number, side: 'start' | 'end' | 'caret' = 'caret') => {
    const serial = serializationOf(editorInstance);
    return serial ? pmPositionToMarkdownOffset(serial, pos, side) : null;
  };

  useEffect(() => {
    // Permission transitions do not publish a document update.
    editor?.setEditable(editable && !generating, false);
  }, [editor, editable, generating]);

  // 流式期间不重建 ProseMirror；完成交接时在绘制前一次性写入正式正文并恢复滚动位置。
  useLayoutEffect(() => {
    if (!editor || generating) return;
    if (projection.current?.editor === editor && projection.current.raw === markdown) return;
    const handoffScrollTop = lastStreamingScrollTop.current;
    lastStreamingScrollTop.current = null;
    const source = rawPaperSource(markdown);
    const current = docToMarkdown(editor.getJSON() as PaperNode);
    const target = docToMarkdown(source.document);
    const scroller = sheetRef.current?.closest('.editor-scroll');
    // React first unmounts the streaming paper, so use the last real streamed scroll position.
    const top = handoffScrollTop ?? (scroller instanceof HTMLElement ? scroller.scrollTop : 0);
    if (current !== target) {
      // Server reload, recovery, AI apply and stream handoff are not user transactions or history entries.
      editor.chain().command(({ tr }) => { tr.setMeta('addToHistory', false); return true; })
        .setContent(source.document, false).run();
    }
    const canonical = docToMarkdown(editor.getJSON() as PaperNode);
    projection.current = { editor, raw: markdown, canonical, blocks: source.blocks, baseline: { raw: markdown, canonical, blocks: source.blocks } };
    selectionRef.current?.(null);
    if (!(scroller instanceof HTMLElement)) return;
    const restore = () => { scroller.scrollTop = top; };
    restore();
    if (typeof requestAnimationFrame === 'function') requestAnimationFrame(restore);
  }, [editor, markdown, generating]);

  // Marker source is the committed text; document changes clear decorations immediately in plugin.
  // Rebuild only after the canonical document has been synced and the current issue set changes.
  useLayoutEffect(() => {
    if (!editor || editor.isDestroyed) return;
    const doc = editor.state.doc;
    const anchors = generating ? [] : issueAnchors ?? [];
    if (!anchors.length && !issueRanges.current?.ranges.size) return;
    const previous = issueRanges.current;
    const cached = previous?.doc === doc && previous.source === markdown && previous.anchors === anchors
      ? previous.ranges : paperIssueRanges(doc, markdown, anchors);
    issueRanges.current = { doc, source: markdown, anchors, ranges: cached };
    editor.view.dispatch(editor.state.tr.setMeta(issueDecorationKey, paperIssueDecorations(doc, anchors, cached, focusedIssueKey, key => issueSelectRef.current?.(key))).setMeta('addToHistory', false));
  }, [editor, markdown, generating, issueAnchors, focusedIssueKey]);

  // 流式开始默认跟随活跃光标；用户手动滚动离开生成区即暂停，点「定位到正在撰写」恢复。
  useEffect(() => {
    if (generating) {
      autoFollow.current = true;
      setFollowPaused(false);
      expectedScrollTop.current = null;
      lastStreamingScrollTop.current = null;
    }
    return () => cancelAnimationFrame(followAnimation.current);
  }, [generating]);

  useEffect(() => {
    if (!generating) return;
    const scroller = sheetRef.current?.closest('.editor-scroll');
    if (!(scroller instanceof HTMLElement)) return;
    // 会话开始且容器就绪即初始化预期滚动基准，不等写作光标出现；
    // 否则等待首字期间用户拖动滚动条会被误判偏差之外的“无基线”情况，无法暂停跟随。
    if (expectedScrollTop.current === null) expectedScrollTop.current = scroller.scrollTop;
    lastStreamingScrollTop.current = scroller.scrollTop;
    const pause = () => {
      if (!autoFollow.current) return;
      autoFollow.current = false;
      cancelAnimationFrame(followAnimation.current);
      setFollowPaused(true);
    };
    const onWheel = (event: WheelEvent) => {
      // 只有滚轮方向能实际移动视口才暂停；页顶向上滚轮不动视口，不算离开生成区。
      const canScrollUp = event.deltaY < 0 && scroller.scrollTop > 0;
      const canScrollDown = event.deltaY > 0 && scroller.scrollTop + scroller.clientHeight < scroller.scrollHeight - 2;
      if (canScrollUp || canScrollDown) pause();
    };
    const onScroll = () => {
      lastStreamingScrollTop.current = scroller.scrollTop;
      // 程序化滚动总会落在预期位置；出现偏差说明是用户拖动滚动条或键盘滚动。
      const expected = expectedScrollTop.current;
      if (expected !== null && Math.abs(scroller.scrollTop - expected) > 2) pause();
    };
    scroller.addEventListener('wheel', onWheel, { passive: true });
    scroller.addEventListener('touchmove', pause, { passive: true });
    scroller.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      scroller.removeEventListener('wheel', onWheel);
      scroller.removeEventListener('touchmove', pause);
      scroller.removeEventListener('scroll', onScroll);
    };
  }, [generating, editor]);

  // 每次文本生长时把活跃光标钳制在视口 65%~75% 舒适带内；增量小步即时滚动，视觉上自然平滑。
  useEffect(() => {
    if (!generating) return;
    syncPageLayout();
    if (!autoFollow.current) return;
    const scroller = sheetRef.current?.closest('.editor-scroll');
    if (!(scroller instanceof HTMLElement)) return;
    const caret = sheetRef.current?.querySelector('.stream-cursor');
    if (!(caret instanceof HTMLElement)) return;
    const pin = () => {
      // rAF 排队的回调可能晚于用户上翻暂停执行，必须重新确认跟随仍开启，否则会把视口拽回生成区。
      if (!autoFollow.current) return;
      const caretRect = caret.getBoundingClientRect();
      const rect = scroller.getBoundingClientRect();
      const bandTop = rect.top + scroller.clientHeight * 0.65;
      const bandBottom = rect.top + scroller.clientHeight * 0.75;
      let delta = 0;
      if (caretRect.bottom > bandBottom) delta = caretRect.bottom - bandBottom;
      else if (caretRect.top < bandTop) delta = caretRect.top - bandTop;
      if (Math.abs(delta) > 1) scroller.scrollTop += delta;
      expectedScrollTop.current = scroller.scrollTop;
      lastStreamingScrollTop.current = scroller.scrollTop;
    };
    pin();
    if (typeof requestAnimationFrame === 'function') requestAnimationFrame(pin);
  }, [markdown, generating, syncPageLayout]);

  const scrollToWriting = useCallback(() => {
    const scroller = sheetRef.current?.closest('.editor-scroll');
    if (!(scroller instanceof HTMLElement)) return;
    autoFollow.current = true;
    setFollowPaused(false);
    const caret = sheetRef.current?.querySelector('.stream-cursor');
    if (!(caret instanceof HTMLElement)) return;
    const rect = scroller.getBoundingClientRect();
    const caretRect = caret.getBoundingClientRect();
    const target = scroller.scrollTop + caretRect.top - (rect.top + scroller.clientHeight * 0.7);
    cancelAnimationFrame(followAnimation.current);
    const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced || Math.abs(target - scroller.scrollTop) < 2) {
      scroller.scrollTop = target;
      expectedScrollTop.current = scroller.scrollTop;
      lastStreamingScrollTop.current = scroller.scrollTop;
      return;
    }
    const start = scroller.scrollTop;
    const distance = target - start;
    const clock = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());
    const started = clock();
    const step = () => {
      if (!autoFollow.current) return;
      const progress = Math.min(1, (clock() - started) / 260);
      scroller.scrollTop = start + distance * (1 - Math.pow(1 - progress, 3));
      expectedScrollTop.current = scroller.scrollTop;
      lastStreamingScrollTop.current = scroller.scrollTop;
      if (progress < 1) followAnimation.current = requestAnimationFrame(step);
    };
    followAnimation.current = requestAnimationFrame(step);
  }, []);

  useEffect(() => {
    const node = sheetRef.current;
    if (!node || !editor) return;
    const apply = (event: Event) => {
      const text = (event as CustomEvent<string>).detail;
      if (typeof text !== 'string' || !editor.isEditable || !editableRef.current || generatingRef.current) return;
      editor.commands.setContent(markdownToDoc(text), true);
    };
    node.addEventListener('icg-set-markdown', apply);
    return () => node.removeEventListener('icg-set-markdown', apply);
  }, [editor]);

  useEffect(() => {
    if (!editor) return;
    let pendingFrame = 0;
    const run = () => {
      if (pendingFrame) return;
      pendingFrame = requestAnimationFrame(() => { pendingFrame = 0; syncPageLayout(); });
    };
    run();
    const reportSelection = () => {
      const { from, to } = editor.state.selection;
      const serial = serializationOf(editor);
      const caret = markdownOffsetAt(editor, from);
      if (!serial || caret === null) {
        selectionRef.current?.(null);
        sectionChangeRef.current?.(null);
        return;
      }
      const markdown = serial.markdown;
      const currentSection = sectionAtOffset(markdown, headingsRef.current, caret);
      sectionChangeRef.current?.(currentSection ? { key: currentSection.key, number: currentSection.number, title: currentSection.title } : null);
      if (from === to) {
        selectionRef.current?.(null);
        return;
      }
      const start = markdownOffsetAt(editor, from, 'start');
      const end = markdownOffsetAt(editor, to, 'end');
      if (start === null || end === null) { selectionRef.current?.(null); return; }
      const text = markdown.slice(start, end);
      selectionRef.current?.(text
        ? { start, end, text }
        : null);
    };
    editor.on('create', run);
    editor.on('update', run);
    editor.on('transaction', run);
    editor.on('selectionUpdate', reportSelection);
    editor.on('create', reportSelection);
    const surface = sheetRef.current?.querySelector('.paper-surface') as HTMLElement | null;
    const ro = surface ? new ResizeObserver(run) : null;
    if (surface && ro) ro.observe(surface);
    return () => {
      editor.off('create', run);
      editor.off('update', run);
      editor.off('transaction', run);
      editor.off('selectionUpdate', reportSelection);
      editor.off('create', reportSelection);
      ro?.disconnect();
      if (pendingFrame) cancelAnimationFrame(pendingFrame);
    };
  }, [editor, syncPageLayout]);

  useImperativeHandle(ref, () => ({
    undo: () => { editor?.chain().focus().undo().run(); },
    redo: () => { editor?.chain().focus().redo().run(); },
    bold: () => { editor?.chain().focus().toggleBold().run(); },
    underline: () => { editor?.chain().focus().toggleUnderline().run(); },
    heading: level => { editor?.chain().focus().toggleHeading({ level }).run(); },
    paragraph: () => { editor?.chain().focus().setParagraph().run(); },
    bullet: () => { editor?.chain().focus().toggleBulletList().run(); },
    ordered: () => { editor?.chain().focus().toggleOrderedList().run(); },
    table: () => { editor?.chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run(); },
    insertParagraph: text => { editor?.chain().focus().insertContent({ type: 'paragraph', content: [{ type: 'text', text }] }).run(); },
    caretOffset: () => (editor ? markdownOffsetAt(editor, editor.state.selection.from) : null),
    selectedText: () => {
      if (!editor) return null;
      const { from, to } = editor.state.selection;
      if (from === to) return null;
      const start = markdownOffsetAt(editor, from, 'start');
      const end = markdownOffsetAt(editor, to, 'end');
      const serial = serializationOf(editor);
      if (start === null || end === null || !serial) return null;
      const text = serial.markdown.slice(start, end);
      return text ? { start, end, text } : null;
    },
    scrollToHeading: (number, title) => {
      const wanted = `${number} ${title}`.trim();
      if (!editor || !wanted) return false;
      const position = paperHeadingPosition(editor.state.doc, wanted);
      const target = position === null ? null : editor.view.nodeDOM(position);
      if (!(target instanceof HTMLElement)) return false;
      target.scrollIntoView({ block: 'center', behavior: 'smooth' });
      return true;
    },
    scrollToCaret: () => {
      const view = editor?.view;
      const sheet = sheetRef.current;
      if (!view || !sheet) return false;
      const scroller = sheet.closest('.editor-scroll');
      if (!(scroller instanceof HTMLElement)) return false;
      const coords = view.coordsAtPos(view.state.selection.from);
      view.focus();
      const rect = scroller.getBoundingClientRect();
      const next = scroller.scrollTop + (coords.top - rect.top) - scroller.clientHeight * 0.4;
      scroller.scrollTo({ top: Math.max(0, next), behavior: 'smooth' });
      return true;
    },
    scrollToDocumentStart: () => {
      const surface = sheetRef.current?.querySelector('.paper-surface');
      if (!(surface instanceof HTMLElement)) return false;
      const target = surface.querySelector('h1,h2,h3,h4,h5,h6,p');
      if (target instanceof HTMLElement) target.scrollIntoView({ block: 'start', behavior: 'smooth' });
      else surface.scrollIntoView({ block: 'start', behavior: 'smooth' });
      return true;
    },
    locateIssueAnchor: (key, select) => {
      if (!editor || !issueRanges.current || editor.state.doc !== issueRanges.current.doc) return false;
      const range = issueRanges.current.ranges.get(key);
      if (!range) return false;
      if (select && editor.isEditable) {
        editor.view.dispatch(editor.state.tr.setSelection(TextSelection.create(editor.state.doc, range.from, range.to)));
        editor.view.focus();
      }
      const dom = editor.view.nodeDOM(range.blocks[0].from);
      if (dom instanceof HTMLElement) dom.scrollIntoView({ block: 'center', behavior: 'smooth' });
      return true;
    },
    selectText: phrase => {
      if (!editor || !phrase) return false;
      let found: { from: number; to: number } | null = null;
      editor.state.doc.descendants((node, pos) => {
        if (found || !node.isText || !node.text) return;
        const index = node.text.indexOf(phrase);
        if (index < 0) return;
        found = { from: pos + index, to: pos + index + phrase.length };
      });
      if (!found) return false;
      editor.chain().focus().setTextSelection(found).run();
      return true;
    },
  }), [editor]);

  return (
    <div className="paper-workspace" data-testid="paper-workspace">
      <div
        className={`paper-sheet${generating ? ' is-generating' : ''}`}
        data-testid="paper-editor"
        data-page-count={pageCount}
        ref={sheetRef}
      >
        {title && <h1 className="paper-doc-title">{title}</h1>}
        <div className={generating ? 'paper-editor-hidden' : undefined} aria-hidden={generating || undefined}>
          <EditorContent editor={editor} />
        </div>
        {generating && <StreamingPaperView markdown={markdown} stage={streamStage} waitingForFirstText={waitingForFirstText} cursorEnding={streamFinishing} />}
        <span className="paper-page-indicator" data-testid="paper-page-indicator">共 {pageCount} 页</span>
      </div>
      {generating && followPaused && <div className="stream-scroll-dock">
        <button type="button" className="stream-back-bottom" data-testid="stream-locate-writing" onClick={scrollToWriting}>定位到正在撰写</button>
      </div>}
    </div>
  );
});

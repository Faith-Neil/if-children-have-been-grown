// 原文行号/段落键 → 当前纸面实际节点。禁止按相同句子搜索第一处，或把装饰写进正文。
import { Extension } from '@tiptap/core';
import type { Node as PMNode } from '@tiptap/pm/model';
import { Plugin, PluginKey } from '@tiptap/pm/state';
import { Decoration, DecorationSet } from '@tiptap/pm/view';
import { markdownToDoc, type PaperSourceSpan } from './paper-markdown.ts';
import type { ParagraphMarker, IssueSeverity } from './chapter-issues-core.ts';

export type PaperIssueAnchor = ParagraphMarker & { key: string; line_start: number; line_end: number };
export type PaperIssueRange = { from: number; to: number; blocks: Array<{ from: number; to: number }> };
export const issueDecorationKey = new PluginKey<DecorationSet>('paper-issue-markers');

export const PaperIssueMarkers = Extension.create({
  name: 'paperIssueMarkers',
  addProseMirrorPlugins() {
    return [new Plugin({
      key: issueDecorationKey,
      state: {
        init: () => DecorationSet.empty,
        apply: (tr, old) => tr.getMeta(issueDecorationKey) ?? (tr.docChanged ? DecorationSet.empty : old),
      },
      props: { decorations: state => issueDecorationKey.getState(state) },
    })];
  },
});

function textblockPositions(doc: PMNode) {
  const positions = new Map<string, { from: number; to: number }>();
  function visit(parent: PMNode, parentStart: number, path: number[]) {
    parent.forEach((node, offset, index) => {
      const pos = parentStart + offset + 1;
      const nodePath = [...path, index];
      if (node.isTextblock) positions.set(nodePath.join('.'), { from: pos, to: pos + node.nodeSize });
      else if (node.childCount) visit(node, pos, nodePath);
    });
  }
  visit(doc, -1, []);
  return positions;
}

function firstOverlappingSpan(spans: PaperSourceSpan[], line: number) {
  let lo = 0, hi = spans.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (spans[mid].lineEnd < line) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

/** Navigate with document model text, not DOM textContent which contains UI widget digits. */
export function paperHeadingPosition(doc: PMNode, wanted: string): number | null {
  let found: number | null = null;
  if (!wanted.trim()) return found;
  doc.descendants((node, pos) => {
    if (found !== null) return false;
    if ((node.type.name === 'heading' || node.type.name === 'paragraph') && node.textContent.trim() === wanted.trim()) {
      found = pos;
      return false;
    }
    return true;
  });
  return found;
}

/** Only trusted when the exact parsed original equals the current editor document. */
export function paperIssueRanges(doc: PMNode, original: string, anchors: readonly PaperIssueAnchor[]): Map<string, PaperIssueRange> {
  const ranges = new Map<string, PaperIssueRange>();
  if (!anchors.length) return ranges;
  const spans: PaperSourceSpan[] = [];
  const parsed = doc.type.schema.nodeFromJSON(markdownToDoc(original, spans));
  if (!doc.eq(parsed)) return ranges;
  const positions = textblockPositions(doc);
  for (const anchor of anchors) {
    const blocks: PaperIssueRange['blocks'] = [];
    for (let index = firstOverlappingSpan(spans, anchor.line_start); index < spans.length && spans[index].lineStart <= anchor.line_end; index += 1) {
      const block = positions.get(spans[index].path.join('.'));
      if (block) blocks.push(block);
    }
    if (blocks.length) ranges.set(anchor.key, { from: blocks[0].from + 1, to: blocks[blocks.length - 1].to - 1, blocks });
  }
  return ranges;
}

const severityLabel: Record<IssueSeverity, string> = { blocker: '阻断', warning: '警告', info: '提示' };

export function paperIssueDecorations(doc: PMNode, anchors: readonly PaperIssueAnchor[], ranges: Map<string, PaperIssueRange>, focusKey: string | null | undefined, onSelect: (key: string) => void) {
  const decorations: Decoration[] = [];
  for (const anchor of anchors) {
    const range = ranges.get(anchor.key);
    if (!range) continue;
    if (!anchor.count && focusKey !== anchor.key) continue;
    for (const block of range.blocks) {
      decorations.push(Decoration.node(block.from, block.to, { class: 'paper-issue-anchor' + (focusKey === anchor.key ? ' paragraph-focused' : ''), 'data-paragraph-key': anchor.key }));
    }
    if (!anchor.count) continue;
    const label = `本段 ${anchor.count} 项待处理问题（${severityLabel[anchor.severity]}），点击查看`;
    decorations.push(Decoration.widget(range.from, () => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `paragraph-issue-marker ${anchor.severity} paper-issue-marker`;
      button.dataset.testid = 'paragraph-issue-marker';
      button.title = label;
      button.setAttribute('aria-label', label);
      button.textContent = String(anchor.count);
      button.contentEditable = 'false';
      button.addEventListener('mousedown', event => event.preventDefault());
      button.addEventListener('click', event => { event.preventDefault(); event.stopPropagation(); onSelect(anchor.key); });
      return button;
    }, { key: `${anchor.key}:${anchor.count}:${anchor.severity}`, side: -1, stopEvent: () => true }));
  }
  return DecorationSet.create(doc, decorations);
}

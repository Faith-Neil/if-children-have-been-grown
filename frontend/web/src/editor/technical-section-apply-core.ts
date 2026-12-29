// 为什么有这个文件：写作助手按“当前节”定位与后端 apply 契约的前端纯逻辑。
// 它解决什么问题：严格用确认目录的真实标题行划节，计算节正文相对光标/选区偏移，构造三种写回请求与撤销请求。

import type { SectionApplyMode, TechnicalHeading } from '../shared/types.ts';
import { leafKey } from './section-stream.ts';

export type SectionRange = {
  key: string;
  number: string;
  title: string;
  label: string;
  headingStart: number;
  bodyStart: number;
  end: number;
  body: string;
  leadingTrim: number;
};

function marker(heading: Pick<TechnicalHeading, 'number' | 'title'>): string {
  return `${heading.number ?? ''} ${heading.title ?? ''}`.trim();
}

/** Mirror the server's normalize_heading_line: strip only paired inline formatting,
 * then collapse whitespace. This comparison key never changes the source offsets. */
export function normalizeHeadingLine(value: string): string {
  let text = value.trim().replace(/^#+\s*/, '');
  const pairs = [
    ...['u', 'strong', 'b', 'em', 'i'].map(tag => new RegExp(`<${tag}\\s*>(.*?)</${tag}\\s*>`, 'gis')),
    /\*\*([^*]+)\*\*/g, /__([^_]+)__/g, /~~([^~]+)~~/g, /`([^`]+)`/g,
    /(?<!\*)\*([^*\n]+)\*(?!\*)/g,
  ];
  for (const pair of pairs) {
    let previous: string;
    do {
      previous = text;
      text = text.replace(pair, '$1');
    } while (text !== previous);
  }
  return text.trim().replace(/\s+/g, ' ');
}

function isLeafHeading(heading: TechnicalHeading): boolean {
  return Boolean(heading.task_id || heading.requirement_id);
}

function lineStarts(content: string): Array<{ line: string; start: number; end: number }> {
  const normalized = content.replace(/\r\n/g, '\n');
  const rows: Array<{ line: string; start: number; end: number }> = [];
  let start = 0;
  for (const line of normalized.split('\n')) {
    rows.push({ line, start, end: start + line.length });
    start += line.length + 1;
  }
  return rows;
}

/** 扫描确认目录标题行。标题必须整行精确匹配后端 outline_heading_markers 口径，不把正文里的编号句当边界。 */
export function sectionRanges(content: string, headings: TechnicalHeading[]): SectionRange[] {
  const normalized = content.replace(/\r\n/g, '\n');
  const rows = lineStarts(normalized);
  const allMarkers = new Set(headings.map(heading => normalizeHeadingLine(marker(heading))).filter(Boolean));
  const boundaryRows = rows.map(row => ({ ...row, marker: normalizeHeadingLine(row.line) })).filter(row => allMarkers.has(row.marker));
  const result: SectionRange[] = [];
  let searchBoundary = 0;
  for (const heading of headings) {
    const wanted = marker(heading);
    if (!wanted) continue;
    const wantedKey = normalizeHeadingLine(wanted);
    const rowIndex = boundaryRows.findIndex((row, index) => index >= searchBoundary && row.marker === wantedKey);
    if (rowIndex < 0) continue;
    searchBoundary = rowIndex + 1;
    if (!isLeafHeading(heading)) continue;
    const row = boundaryRows[rowIndex];
    const next = boundaryRows.slice(rowIndex + 1).find(item => item.start > row.start);
    const end = next ? next.start : normalized.length;
    const bodyStart = Math.min(row.end + 1, end);
    const raw = normalized.slice(bodyStart, end);
    const leadingTrim = raw.length - raw.trimStart().length;
    result.push({
      key: leafKey(heading),
      number: heading.number,
      title: heading.title,
      label: wanted,
      headingStart: row.start,
      bodyStart,
      end,
      body: raw.trim(),
      leadingTrim,
    });
  }
  return result;
}

export function sectionRangeByKey(content: string, headings: TechnicalHeading[], key: string): SectionRange | null {
  return sectionRanges(content, headings).find(range => range.key === key) ?? null;
}

export function sectionAtOffset(content: string, headings: TechnicalHeading[], offset: number): SectionRange | null {
  const ranges = sectionRanges(content, headings);
  return ranges.find(range => offset >= range.headingStart && offset < range.end) ?? null;
}

/** 编辑器正文偏移换算成后端 apply 使用的“去掉首尾空白后的节正文”相对偏移。 */
export function bodyRelativeOffset(range: SectionRange, chapterOffset: number): number {
  const bodyOrigin = range.bodyStart + range.leadingTrim;
  return Math.max(0, Math.min(range.body.length, chapterOffset - bodyOrigin));
}

export type SectionSelection = { text: string; start: number; end: number; bodyStart: number; bodyEnd: number };

export function selectionWithinSection(range: SectionRange, selection: { text: string; start: number; end: number } | null): SectionSelection | null {
  if (!selection || !selection.text || selection.end <= selection.start) return null;
  const bodyOrigin = range.bodyStart + range.leadingTrim;
  const bodyEnd = bodyOrigin + range.body.length;
  if (selection.start < bodyOrigin || selection.end > bodyEnd) return null;
  return { ...selection, bodyStart: selection.start - bodyOrigin, bodyEnd: selection.end - bodyOrigin };
}

export function buildRewriteBody(input: { section: string; instruction: string; mode: SectionApplyMode; selectedText?: string }): Record<string, unknown> {
  const body: Record<string, unknown> = { section: input.section, instruction: input.instruction, mode: input.mode };
  if (input.mode !== 'replace_section' && input.selectedText) body.selected_text = input.selectedText;
  return body;
}

export function buildSectionApplyBody(input: {
  section: string;
  mode: SectionApplyMode;
  text: string;
  baseRevision: number;
  selectedText?: string;
  cursorOffset?: number;
  leaseToken?: string | null;
  appliedRevision?: number;
  expectedCurrentBody?: string;
}): Record<string, unknown> {
  const body: Record<string, unknown> = {
    section: input.section,
    mode: input.mode,
    text: input.text,
    base_revision: input.baseRevision,
  };
  if (input.selectedText) body.selected_text = input.selectedText;
  if (typeof input.cursorOffset === 'number') body.cursor_offset = input.cursorOffset;
  if (input.leaseToken) body.lease_token = input.leaseToken;
  // 撤销防覆盖：声明写入后版本与期望当前正文，后端事务内核对，人工改动过时拒绝覆盖
  if (typeof input.appliedRevision === 'number') body.applied_revision = input.appliedRevision;
  if (typeof input.expectedCurrentBody === 'string') body.expected_current_body = input.expectedCurrentBody;
  return body;
}

/** 改写候选的生成时绑定：模式、节键与选区原文。候选只在绑定输入未变时有效。 */
export type AssistantBinding = {
  mode: SectionApplyMode;
  sectionKey: string;
  selectedText?: string;
};

/** 当前输入是否与生成时绑定一致；任何模式/节/选区变化都要求重新生成。 */
export function bindingChanged(binding: AssistantBinding | null, current: AssistantBinding): boolean {
  if (!binding) return true;
  if (binding.mode !== current.mode || binding.sectionKey !== current.sectionKey) return true;
  if (binding.mode === 'replace_selection') return (binding.selectedText ?? '') !== (current.selectedText ?? '');
  return false;
}

/** 候选与绑定互验：后端回传的 apply_mode/section_key 必须与生成请求一致，杜绝跨模式写入。 */
export function candidateMatchesBinding(candidate: { apply_mode?: SectionApplyMode; section_key?: string } | null, binding: AssistantBinding | null): boolean {
  if (!candidate || !binding) return false;
  if (candidate.apply_mode && candidate.apply_mode !== binding.mode) return false;
  if (candidate.section_key && candidate.section_key !== binding.sectionKey) return false;
  return true;
}

/** 本地预览与后端 technical_assistant.apply_section_text 同口径；最终写回仍完全由后端执行。 */
export function previewSectionApply(input: {
  beforeBody: string;
  mode: SectionApplyMode;
  text: string;
  selectedText?: string;
  cursorOffset?: number;
}): string {
  if (input.mode === 'replace_section') return input.text;
  if (input.mode === 'insert_at_cursor') {
    const offset = Math.max(0, Math.min(input.beforeBody.length, input.cursorOffset ?? input.beforeBody.length));
    const before = input.beforeBody.slice(0, offset);
    const after = input.beforeBody.slice(offset);
    const beforeOpen = before.length > 0 && !before.endsWith('\n');
    const afterOpen = after.length > 0 && !after.startsWith('\n');
    const insertion = beforeOpen && afterOpen
      ? `\n\n${input.text}\n\n`
      : beforeOpen ? `\n\n${input.text}` : afterOpen ? `${input.text}\n\n` : input.text;
    return `${before}${insertion}${after}`;
  }
  const selected = input.selectedText ?? '';
  if (!selected) return input.beforeBody;
  const hits: number[] = [];
  let from = 0;
  for (;;) {
    const index = input.beforeBody.indexOf(selected, from);
    if (index < 0) break;
    hits.push(index);
    from = index + Math.max(1, selected.length);
  }
  if (!hits.length) return input.beforeBody;
  let index = hits[0];
  if (hits.length > 1 && typeof input.cursorOffset === 'number') {
    index = hits.reduce((best, item) => Math.abs(item - input.cursorOffset!) < Math.abs(best - input.cursorOffset!) ? item : best);
  }
  return `${input.beforeBody.slice(0, index)}${input.text}${input.beforeBody.slice(index + selected.length)}`;
}

export function applyModeLabel(mode: SectionApplyMode): string {
  if (mode === 'replace_selection') return '替换选中片段';
  if (mode === 'insert_at_cursor') return '在光标处插入';
  return '替换当前节正文';
}

/**
 * 选区写入模式缺选区时锁发送——但只在有小节的章节里成立。
 * 整章模式（sectionMode=false）根本不消费 applyMode：用户在小节页选过 replace_selection 后
 * 切到无小节章节，残留的 applyMode 不得把整章建议的发送按钮锁死。
 */
export function selectionModeBlocked(input: { sectionMode: boolean; asking: boolean; applyMode: SectionApplyMode; selectionAvailable: boolean }): boolean {
  return input.sectionMode && !input.asking && input.applyMode === 'replace_selection' && !input.selectionAvailable;
}

export function applyErrorNotice(error: unknown): string {
  const status = typeof error === 'object' && error !== null && 'status' in error ? Number((error as { status?: unknown }).status) : 0;
  const code = typeof error === 'object' && error !== null && 'code' in error ? String((error as { code?: unknown }).code) : '';
  if (code === 'UNDO_CONFLICT') return '这一节在写入后已被继续修改，为避免覆盖人工修改，本次撤销已取消。';
  if (code === 'PARAGRAPH_LOCKED') return '本节包含他人锁定的段落，不能覆盖；请先由锁定人或项目负责人解除锁定。';
  if (code === 'LOCK_LOST') return '编辑权已失效，请重新取得编辑权后再操作。';
  if (status === 409) return '正文或选区已变化，请刷新并重新生成候选。';
  if (status === 423) return '本章正由其他成员编辑，请稍后再试。';
  return '';
}

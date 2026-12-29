// 为什么有这个文件：编辑台按纸面排版读写，章节字段仍保存导出能识别的 Markdown。
// 它解决什么问题：模型输出的标题、加粗、列表和表格在编辑时是版式，保存后仍能被 docx 解析器还原。

export interface PaperMark {
  type: 'bold' | 'underline';
}

export interface PaperNode {
  type: string;
  attrs?: { level?: number; start?: number };
  content?: PaperNode[];
  text?: string;
  marks?: PaperMark[];
}

const HEADING = /^(#{1,6})\s+(.+?)\s*#*\s*$/;
const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_RULE = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;
const BULLET = /^\s*[-*+]\s+(.+)$/;
const ORDERED = /^\s*(\d{1,3})[.)、]\s+(.+)$/;
const HORIZONTAL_RULE = /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/;
const QUOTE = /^\s*>\s?(.*)$/;
const INLINE = /<u>([\s\S]*?)<\/u>|\*\*([\s\S]*?)\*\*/g;

function cells(line: string) {
  let inner = line.trim();
  if (inner.startsWith('|')) inner = inner.slice(1);
  if (inner.endsWith('|')) inner = inner.slice(0, -1);
  return inner.split('|').map(cell => cell.trim());
}

function pushTextWithBreaks(nodes: PaperNode[], text: string, marks: PaperMark[] = []) {
  // 只识别字面量 <br>；<br/>、<BR> 等变体保持文本原样，确保保存后往返一致。
  const parts = text.split('<br>');
  parts.forEach((part, index) => {
    if (part) nodes.push({ type: 'text', text: part, ...(marks.length ? { marks } : {}) });
    if (index < parts.length - 1) nodes.push({ type: 'hardBreak' });
  });
}

function inlines(source: string): PaperNode[] {
  const nodes: PaperNode[] = [];
  let last = 0;
  for (const match of source.matchAll(INLINE)) {
    const index = match.index ?? 0;
    if (index > last) pushTextWithBreaks(nodes, source.slice(last, index));
    if (match[1] !== undefined) {
      const inner = inlines(match[1]);
      const underlined = (inner.length ? inner : [{ type: 'text', text: match[1] }]).map(node => ({
        ...node,
        marks: [...(node.marks ?? []), { type: 'underline' as const }],
      }));
      nodes.push(...underlined);
    } else if (match[2]) {
      pushTextWithBreaks(nodes, match[2], [{ type: 'bold' }]);
    }
    last = index + match[0].length;
  }
  if (last < source.length) pushTextWithBreaks(nodes, source.slice(last));
  return nodes.filter(node => node.type !== 'text' || Boolean(node.text));
}

function paragraph(text: string): PaperNode {
  const content = inlines(text);
  return content.length ? { type: 'paragraph', content } : { type: 'paragraph' };
}

function listItem(text: string): PaperNode {
  return { type: 'listItem', content: [paragraph(text)] };
}

function tableNode(rows: string[][]): PaperNode {
  const width = Math.max(...rows.map(row => row.length), 1);
  return {
    type: 'table',
    content: rows.map((row, index) => ({
      type: 'tableRow',
      content: Array.from({ length: width }, (_, column) => ({
        type: index === 0 ? 'tableHeader' : 'tableCell',
        content: [paragraph(row[column] ?? '')],
      })),
    })),
  };
}

function quotedBlocks(lines: string[]): PaperNode[] {
  const nodes: PaperNode[] = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (BULLET.test(line)) {
      const items: PaperNode[] = [];
      while (index < lines.length && BULLET.test(lines[index])) {
        items.push(listItem(lines[index].match(BULLET)?.[1] ?? ''));
        index += 1;
      }
      nodes.push({ type: 'bulletList', content: items });
      continue;
    }
    if (ORDERED.test(line)) {
      const items: PaperNode[] = [];
      let start = 1;
      while (index < lines.length && ORDERED.test(lines[index])) {
        const match = lines[index].match(ORDERED);
        if (!items.length) start = Number(match?.[1] || 1);
        items.push(listItem(match?.[2] ?? ''));
        index += 1;
      }
      nodes.push({ type: 'orderedList', attrs: { start }, content: items });
      continue;
    }
    nodes.push(paragraph(line));
    index += 1;
  }
  return nodes.length ? nodes : [{ type: 'paragraph' }];
}

/** Source line to rendered block path, retained only for issue navigation. Never saved in the document. */
export type PaperSourceSpan = { lineStart: number; lineEnd: number; path: number[] };

function trackSourceBlock(spans: PaperSourceSpan[] | undefined, node: PaperNode, topIndex: number, first: number, last: number) {
  if (!spans) return;
  const add = (lineStart: number, lineEnd: number, path: number[]) => spans.push({ lineStart, lineEnd, path });
  if (node.type === 'table') {
    // Backend paragraph keys cover the table block; attach to its first cell rather than a detached row.
    add(first, last, [topIndex, 0, 0, 0]);
  } else if (node.type === 'bulletList' || node.type === 'orderedList') {
    (node.content ?? []).forEach((_, index) => add(first + index, first + index, [topIndex, index, 0]));
  } else if (node.type === 'blockquote') {
    let line = first;
    (node.content ?? []).forEach((child, index) => {
      if (child.type === 'bulletList' || child.type === 'orderedList') {
        (child.content ?? []).forEach((_, item) => { add(line, line, [topIndex, index, item, 0]); line += 1; });
      } else { add(line, line, [topIndex, index]); line += 1; }
    });
  } else if (node.type !== 'horizontalRule' && node.content?.length) {
    add(first, last, [topIndex]);
  }
}

export function markdownToDoc(markdown: string, sourceSpans?: PaperSourceSpan[]): PaperNode {
  const lines = markdown ? markdown.split(/\r?\n/) : [];
  const content: PaperNode[] = [];
  let index = 0;
  let sourceStart = 0;
  let previousLength = 0;
  const trackPrevious = () => {
    if (content.length > previousLength) trackSourceBlock(sourceSpans, content[content.length - 1], content.length - 1, sourceStart, index - 1);
    previousLength = content.length;
    sourceStart = index;
  };
  while (index < lines.length) {
    trackPrevious();
    const line = lines[index];
    const heading = line.match(HEADING);
    if (heading) {
      const body = inlines(heading[2]);
      content.push({
        type: 'heading',
        attrs: { level: heading[1].length },
        ...(body.length ? { content: body } : {}),
      });
      index += 1;
      continue;
    }
    if (HORIZONTAL_RULE.test(line)) {
      content.push({ type: 'horizontalRule' });
      index += 1;
      continue;
    }
    if (QUOTE.test(line)) {
      const quotedLines: string[] = [];
      while (index < lines.length && QUOTE.test(lines[index])) {
        quotedLines.push(lines[index].match(QUOTE)?.[1] ?? '');
        index += 1;
      }
      content.push({ type: 'blockquote', content: quotedBlocks(quotedLines) });
      continue;
    }
    if (TABLE_ROW.test(line) && index + 1 < lines.length && TABLE_RULE.test(lines[index + 1])) {
      const rows = [cells(line)];
      index += 2;
      while (index < lines.length && TABLE_ROW.test(lines[index])) {
        rows.push(cells(lines[index]));
        index += 1;
      }
      content.push(tableNode(rows));
      continue;
    }
    if (BULLET.test(line)) {
      const items: PaperNode[] = [];
      while (index < lines.length && BULLET.test(lines[index])) {
        items.push(listItem(lines[index].match(BULLET)?.[1] ?? ''));
        index += 1;
      }
      content.push({ type: 'bulletList', content: items });
      continue;
    }
    if (ORDERED.test(line)) {
      const items: PaperNode[] = [];
      let start = 1;
      while (index < lines.length && ORDERED.test(lines[index])) {
        const match = lines[index].match(ORDERED);
        if (!items.length) start = Number(match?.[1] || 1);
        items.push(listItem(match?.[2] ?? ''));
        index += 1;
      }
      content.push({ type: 'orderedList', attrs: { start }, content: items });
      continue;
    }
    if (!line.trim()) {
      const previous = content[content.length - 1];
      const previousEmpty = previous?.type === 'paragraph' && !(previous.content && previous.content.length);
      if (!previousEmpty) content.push({ type: 'paragraph' });
      index += 1;
      continue;
    }
    content.push(paragraph(line));
    index += 1;
  }
  trackPrevious();
  return { type: 'doc', content: content.length ? content : [{ type: 'paragraph' }] };
}

function inlineText(nodes: PaperNode[] | undefined) {
  return (nodes ?? []).map(node => {
    if (node.type === 'hardBreak') return '<br>';
    if (node.type !== 'text') return '';
    let text = node.text ?? '';
    const marks = new Set((node.marks ?? []).map(mark => mark.type));
    if (marks.has('bold')) text = `**${text}**`;
    if (marks.has('underline')) text = `<u>${text}</u>`;
    return text;
  }).join('');
}

function quoteChildLines(node: PaperNode): string[] {
  if (node.type === 'paragraph') return [inlineText(node.content)];
  if (node.type === 'bulletList') {
    return (node.content ?? []).map(item => `- ${inlineText(item.content?.[0]?.content)}`);
  }
  if (node.type === 'orderedList') {
    return (node.content ?? []).map((item, index) => `${(node.attrs?.start ?? 1) + index}. ${inlineText(item.content?.[0]?.content)}`);
  }
  return [];
}

function blockText(node: PaperNode) {
  if (node.type === 'heading') return `${'#'.repeat(node.attrs?.level || 1)} ${inlineText(node.content)}`.trimEnd();
  if (node.type === 'paragraph') return inlineText(node.content);
  if (node.type === 'horizontalRule') return '---';
  if (node.type === 'blockquote') {
    return (node.content ?? [])
      .flatMap(child => quoteChildLines(child).map(line => `> ${line}`))
      .join('\n');
  }
  if (node.type === 'bulletList') {
    return (node.content ?? []).map(item => `- ${inlineText(item.content?.[0]?.content)}`).join('\n');
  }
  if (node.type === 'orderedList') {
    return (node.content ?? []).map((item, index) => `${(node.attrs?.start ?? 1) + index}. ${inlineText(item.content?.[0]?.content)}`).join('\n');
  }
  if (node.type === 'table') {
    const rows = (node.content ?? []).map(row => (row.content ?? []).map(cell => inlineText(cell.content?.[0]?.content).replace(/\|/g, '｜')));
    if (!rows.length) return '';
    const width = Math.max(...rows.map(row => row.length));
    const normalized = rows.map(row => [...row, ...Array(Math.max(0, width - row.length)).fill('')]);
    const header = `| ${normalized[0].join(' | ')} |`;
    const rule = `| ${normalized[0].map(() => '---').join(' | ')} |`;
    const body = normalized.slice(1).map(row => `| ${row.join(' | ')} |`).join('\n');
    return body ? `${header}\n${rule}\n${body}` : `${header}\n${rule}`;
  }
  return '';
}

export function docToMarkdown(doc: PaperNode) {
  return (doc.content ?? []).map(blockText).join('\n');
}

export function sameMarkdown(left: string, right: string) {
  const normalize = (value: string) => value.replace(/\r\n/g, '\n').replace(/\s+$/, '');
  return normalize(left) === normalize(right);
}
// ---- ProseMirror 位置 → Markdown 偏移的精确映射（ISSUE-064 review）----
// 旧算法把“文首到选区”的截断片段重新序列化再量长度，遇到加粗标记、表格归一化、
// 列表前缀时长度与真实正文系统性错位。这里改为在完整文档序列化的同一趟遍历里
// 记录每个文本节点的双侧位置，选区替换与光标插入共用同一张表，不再靠截断猜。

export interface OffsetSegment {
  /** ProseMirror 位置：文本节点第一个字符的位置 */
  pmStart: number;
  /** Markdown 字符串中对应第一个字符的偏移 */
  mdStart: number;
  /** 文本长度（PM 位置与 Markdown 偏移在段内 1:1 线性对应） */
  length: number;
}

export interface DocSerialization {
  markdown: string;
  segments: OffsetSegment[];
}

// 叶子判定按 schema 语义而不是内容是否为空：空段落仍是非叶子块（开/合两个位置令牌），
// 只有 hardBreak、horizontalRule 这类原子叶子占 1 个位置。
const LEAF_TYPES = new Set(['hardBreak', 'horizontalRule']);

function nodeSize(node: PaperNode): number {
  if (node.type === 'text') return (node.text ?? '').length;
  if (LEAF_TYPES.has(node.type)) return 1;
  return 2 + (node.content ?? []).reduce((sum, child) => sum + nodeSize(child), 0);
}

interface Emitter {
  parts: string[];
  length: number;
  segments: OffsetSegment[];
}

function emitTextRun(em: Emitter, text: string) {
  em.parts.push(text);
  em.length += text.length;
}

/** 行内文本节点：加粗/下划线标记是结构符号，段内文本与 Markdown 字符一一对应。 */
function emitInline(em: Emitter, nodes: PaperNode[] | undefined, pmStart: number) {
  let pos = pmStart;
  for (const node of nodes ?? []) {
    if (node.type === 'hardBreak') {
      emitTextRun(em, '<br>');
      pos += 1;
      continue;
    }
    if (node.type !== 'text') {
      pos += nodeSize(node);
      continue;
    }
    const text = node.text ?? '';
    const marks = new Set((node.marks ?? []).map(mark => mark.type));
    // 与 inlineText 同序：bold 在内、underline 在外
    const prefix = (marks.has('underline') ? '<u>' : '') + (marks.has('bold') ? '**' : '');
    const suffix = (marks.has('bold') ? '**' : '') + (marks.has('underline') ? '</u>' : '');
    emitTextRun(em, prefix);
    const mdStart = em.length;
    emitTextRun(em, text);
    if (text.length) em.segments.push({ pmStart: pos, mdStart, length: text.length });
    emitTextRun(em, suffix);
    pos += text.length;
  }
}

function emitQuoteChild(em: Emitter, node: PaperNode, pmStart: number) {
  if (node.type === 'paragraph') {
    emitTextRun(em, '> ');
    emitInline(em, node.content, pmStart + 1);
    return;
  }
  if (node.type === 'bulletList' || node.type === 'orderedList') {
    let itemPos = pmStart + 1;
    (node.content ?? []).forEach((item, index) => {
      if (index > 0) emitTextRun(em, '\n');
      emitTextRun(em, node.type === 'bulletList' ? '> - ' : `> ${(node.attrs?.start ?? 1) + index}. `);
      const first = item.content?.[0];
      if (first) emitInline(em, first.content, itemPos + 2);
      itemPos += nodeSize(item);
    });
  }
}

/** 块级节点在 Markdown 里以换行连接；只有块内文本节点产生映射段。 */
function emitBlock(em: Emitter, node: PaperNode, pmStart: number) {
  const contentStart = pmStart + 1;
  if (node.type === 'heading') {
    const blockStart = em.length;
    emitTextRun(em, `${'#'.repeat(node.attrs?.level || 1)} `);
    emitInline(em, node.content, contentStart);
    // blockText 对标题行 trimEnd：只裁本块范围内的尾空白，并截断越界映射段
    const joined = em.parts.join('');
    const head = joined.slice(0, blockStart);
    const body = joined.slice(blockStart).replace(/\s+$/, '');
    const trimmedLen = head.length + body.length;
    if (trimmedLen !== joined.length) {
      em.parts = [head + body];
      for (const seg of em.segments) {
        if (seg.mdStart >= trimmedLen) seg.length = 0;
        else if (seg.mdStart + seg.length > trimmedLen) seg.length = trimmedLen - seg.mdStart;
      }
      em.segments = em.segments.filter(seg => seg.length > 0);
      em.length = trimmedLen;
    }
    return;
  }
  if (node.type === 'paragraph') {
    emitInline(em, node.content, contentStart);
    return;
  }
  if (node.type === 'horizontalRule') {
    emitTextRun(em, '---');
    return;
  }
  if (node.type === 'blockquote') {
    let pos = contentStart;
    let index = 0;
    for (const child of node.content ?? []) {
      if (index > 0) emitTextRun(em, '\n');
      emitQuoteChild(em, child, pos);
      pos += nodeSize(child);
      index += 1;
    }
    return;
  }
  if (node.type === 'bulletList' || node.type === 'orderedList') {
    let pos = contentStart;
    let index = 0;
    for (const item of node.content ?? []) {
      if (index > 0) emitTextRun(em, '\n');
      emitTextRun(em, node.type === 'bulletList' ? '- ' : `${(node.attrs?.start ?? 1) + index}. `);
      // 与 blockText 一致：只取列表项第一段；额外线段只占位置不出字
      const first = item.content?.[0];
      if (first) emitInline(em, first.content, pos + 1 + 1);
      pos += nodeSize(item);
      index += 1;
    }
    return;
  }
  if (node.type === 'table') {
    const rows = node.content ?? [];
    if (!rows.length) return;
    const width = Math.max(...rows.map(row => (row.content ?? []).length), 1);
    // 先按 blockText 口径收集每格文本，再统一排版；映射段在各格文本内
    let pos = contentStart;
    const grid: Array<Array<{ cell: PaperNode | null; pmStart: number }>> = [];
    for (const row of rows) {
      let rowPos = pos + 1;
      const cellsOut: Array<{ cell: PaperNode | null; pmStart: number }> = [];
      for (const cell of row.content ?? []) {
        cellsOut.push({ cell, pmStart: rowPos });
        rowPos += nodeSize(cell);
      }
      while (cellsOut.length < width) cellsOut.push({ cell: null, pmStart: -1 });
      grid.push(cellsOut);
      pos += nodeSize(row);
    }
    const rule = `| ${Array.from({ length: width }, () => '---').join(' | ')} |`;
    grid.forEach((cellsOut, rowIndex) => {
      if (rowIndex > 0) emitTextRun(em, '\n');
      emitTextRun(em, '| ');
      cellsOut.forEach((entry, cellIndex) => {
        if (cellIndex > 0) emitTextRun(em, ' | ');
        if (entry.cell) {
          const paragraphNode = entry.cell.content?.[0];
          // 表格单元格序列化时 | 转全角（1:1 等长替换），不影响偏移
          const before = em.length;
          emitInline(em, paragraphNode?.content, entry.pmStart + 1 + 1);
          const emitted = em.parts.join('').slice(before);
          if (emitted.includes('|')) {
            const fixed = em.parts.join('');
            em.parts = [fixed.slice(0, before) + fixed.slice(before).replace(/\|/g, '｜')];
          }
        }
      });
      emitTextRun(em, ' |');
      if (rowIndex === 0) {
        emitTextRun(em, '\n');
        emitTextRun(em, rule);
      }
    });
    return;
  }
  // 未知块类型与空块：与 blockText 一样不出字，但位置已由调用方累计
}

/** 完整序列化一遍文档，同时产出 ProseMirror 位置到 Markdown 偏移的映射表。 */
export function serializeDocWithMapping(doc: PaperNode): DocSerialization {
  const em: Emitter = { parts: [], length: 0, segments: [] };
  let pos = 0;
  let index = 0;
  for (const child of doc.content ?? []) {
    if (index > 0) emitTextRun(em, '\n');
    emitBlock(em, child, pos);
    pos += nodeSize(child);
    index += 1;
  }
  return { markdown: em.parts.join(''), segments: em.segments };
}

/**
 * 把 ProseMirror 选择位置换算成 Markdown 字符串偏移。
 * 边界语义按用途区分（加粗/下划线等格式标记不占 ProseMirror 位置，但占 Markdown 字符）：
 * - start（选区起点）：落在格式切换边界时取后段起点，即选区从格式符号之内开始，不吞入前段结尾的闭合标记；
 * - end（选区终点）：落在格式切换边界时取前段终点，即选区在格式符号之内结束，绝不吞入尾部闭合标记（如 `**`）；
 * - caret（插入光标）：保持既有行为，取后段起点，插入发生在结构符号之外。
 */
export function pmPositionToMarkdownOffset(serial: DocSerialization, pos: number, side: 'start' | 'end' | 'caret' = 'caret'): number {
  if (pos <= 0) return 0;
  const segments = serial.segments;
  if (!segments.length) return serial.markdown.length;
  for (let i = 0; i < segments.length; i += 1) {
    const seg = segments[i];
    const end = seg.pmStart + seg.length;
    if (pos < seg.pmStart) {
      // 落在前一段与本段之间的结构区：钳到更近的一侧，平手按边界用途取舍
      if (i === 0) return seg.mdStart;
      const prev = segments[i - 1];
      const prevEndPm = prev.pmStart + prev.length;
      const prevEndMd = prev.mdStart + prev.length;
      if (pos - prevEndPm === seg.pmStart - pos) return side === 'end' ? prevEndMd : seg.mdStart;
      return pos - prevEndPm < seg.pmStart - pos ? prevEndMd : seg.mdStart;
    }
    if (pos <= end) {
      // 段尾同时是下一段起点（格式切换边界）：end 边界留前段（闭合标记之外），start/caret 进后段
      if (pos === end && i + 1 < segments.length && segments[i + 1].pmStart === pos) {
        if (side === 'end') return seg.mdStart + seg.length;
        return segments[i + 1].mdStart;
      }
      return seg.mdStart + (pos - seg.pmStart);
    }
  }
  return serial.markdown.length;
}

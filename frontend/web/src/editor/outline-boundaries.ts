// 确认目录与正文的唯一有序匹配：前端续写判定、流式预览与后端共享同一边界语义。
import type { TechnicalHeading } from '../shared/types.ts';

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

export type OutlineBoundary = { heading: TechnicalHeading; headingStart: number; bodyStart: number; end: number };

/** Match the complete outline. Earliest and latest embeddings must coincide.
 * A duplicate body reference out of order is not an outline boundary. */
export function orderedOutlineBoundaries(content: string, headings: TechnicalHeading[]): OutlineBoundary[] | null {
  const valid = headings.filter(heading => heading.number && heading.title);
  const keys = valid.map(heading => normalizeHeadingLine(`${heading.number} ${heading.title}`));
  if (!keys.length || new Set(keys).size !== keys.length) return null;
  const positions = new Map(keys.map(key => [key, [] as { start: number; bodyStart: number }[]]));
  let start = 0;
  for (const line of content.match(/[^\r\n]*(?:\r\n|\n|\r|$)/g) ?? []) {
    if (!line.length) continue;
    const key = normalizeHeadingLine(line);
    positions.get(key)?.push({ start, bodyStart: start + line.length });
    start += line.length;
  }
  let previous = -1;
  const earliest: { start: number; bodyStart: number }[] = [];
  for (const key of keys) {
    const hit = positions.get(key)?.find(row => row.start > previous);
    if (!hit) return null;
    earliest.push(hit);
    previous = hit.start;
  }
  let following = content.length + 1;
  for (let index = keys.length - 1; index >= 0; index -= 1) {
    const hits = positions.get(keys[index])!;
    const hit = hits.slice().reverse().find(row => row.start < following);
    if (!hit || hit.start !== earliest[index].start) return null;
    following = hit.start;
  }
  return earliest.map((row, index) => ({
    heading: valid[index], headingStart: row.start, bodyStart: row.bodyStart,
    end: earliest[index + 1]?.start ?? content.length,
  }));
}

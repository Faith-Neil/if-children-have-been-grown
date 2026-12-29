// rc4 防呆：检查正式正文及实际小节范围；不要把目录骨架误当成已写内容。
import type { ResponseTask, TechnicalHeading } from '../shared/types.ts';
import { sectionRanges } from './technical-section-apply-core.ts';

function headingLine(value: string) {
  return value.trim().replace(/^#{1,6}\s+/, '').trim();
}

export function hasFormalGenerationContent(content: string, title: string, headings: TechnicalHeading[]): boolean {
  const known = new Set([headingLine(title), ...headings.map(heading => headingLine(`${heading.number ?? ''} ${heading.title ?? ''}`))]);
  return content.split(/\r?\n/).some(line => {
    const text = headingLine(line);
    return Boolean(text) && !known.has(text);
  });
}

export function generationConfirmation(content: string, title: string, headings: TechnicalHeading[], section?: string) {
  if (!hasFormalGenerationContent(content, title, headings)) return null;
  if (!section) return {
    title: '确认重新生成整卷？',
    content: '将重新生成整个技术卷的写作小节，已有正式正文可能被替换；当前版本可在版本历史中核对。只想补写未完成或失败小节，请取消并使用对应入口。',
    okText: '重新生成整卷',
  };
  const ranges = sectionRanges(content, headings);
  const target = ranges.find(item => item.key === section || item.number === section || item.title === section);
  if (target && !target.body.trim()) return null;
  const label = target?.label || headings.find(item => item.task_id === section || item.requirement_id === section || item.number === section || item.title === section)?.title || '所选小节';
  return {
    title: '确认重新生成本节？',
    content: `将重新生成「${label}」，已有正式正文可能被替换；其他小节不在本次请求范围内。`,
    okText: '重新生成本节',
  };
}

/** Continue only current, empty, explicitly pending sections. A remounted or unlocatable
 * pending task may contain preserved body text; never silently overwrite it. */
export function pendingEmptySectionKeys(content: string, headings: TechnicalHeading[], tasks: readonly ResponseTask[]): string[] {
  const pending = new Set(tasks.filter(task => task.generation_status === 'pending').map(task => task.task_id));
  return sectionRanges(content, headings).filter(range => pending.has(range.key) && !range.body.trim()).map(range => range.key);
}

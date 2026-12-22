// 为什么有这个文件：目录编排「评分镜像 / 主题编排」切换的纯展示口径。
// 它解决什么问题：显式模式优先、旧来源字段兜底，并只在请求模式未达成时提示后台回退原因。

import type { OutlineMode, TechnicalOutline } from '../shared/types.ts';

export function outlineModeOf(outline: Pick<TechnicalOutline, 'outline_mode' | 'outline_source'> | null | undefined): OutlineMode {
  if (outline?.outline_mode === 'scoring_mirror' || outline?.outline_mode === 'topic') return outline.outline_mode;
  return outline?.outline_source === 'scoring_mirror' ? 'scoring_mirror' : 'topic';
}

export function outlineModeFallbackNotice(
  requested: OutlineMode,
  outline: Pick<TechnicalOutline, 'outline_mode' | 'outline_mode_reason' | 'outline_source'> | null | undefined,
): string {
  if (outlineModeOf(outline) === requested) return '';
  const reason = String(outline?.outline_mode_reason || '').trim();
  if (reason) return reason;
  return requested === 'scoring_mirror' ? '评分镜像条件不足，已按主题编排生成目录。' : '已按当前可生成方式编排目录。';
}

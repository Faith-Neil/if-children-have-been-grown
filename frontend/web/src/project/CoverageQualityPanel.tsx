// 为什么有这个文件：导出前覆盖视图内嵌的三栏红线台。
// 它解决什么问题：技术废标/负偏离、跨章数值冲突、人工补录与商务拍板按根因聚合成组，
// 每组只暴露一个明确处理入口；任务级告警不再逐行复制到覆盖行。

import { useState } from 'react';
import { Button, Tag, Tooltip } from 'antd';
import { CheckCircleFilled, DownOutlined, RightOutlined, WarningFilled } from '@ant-design/icons';
import type { RedlineBoard, RedlineBoardGroup } from '../shared/types.ts';
import {
  REDLINE_CATEGORY_COLORS,
  redlineCategories,
  redlineCounts,
  redlineGroupSections,
  redlineOverview,
  redlineRootCauseLabel,
  redlineSectionLabel,
} from './coverage-quality-core.ts';

export type CoverageQualityPanelProps = {
  board: RedlineBoard | null | undefined;
  disabled: boolean;
  onJumpSection: (sectionKey: string, group: RedlineBoardGroup) => void;
  onDecideCommitment: (entryId: string, group: RedlineBoardGroup) => void;
  onOpenLibrary: (kind: string, group: RedlineBoardGroup) => void;
  onOpenGate: (target: string, group: RedlineBoardGroup) => void;
  onDismissWarning?: (taskId: string, warning: string, group: RedlineBoardGroup) => void;
};

function firstDetail(group: RedlineBoardGroup): string {
  return group.items?.find(item => item.detail)?.detail ?? group.items?.[0]?.detail ?? '';
}

export function CoverageQualityPanel({ board, disabled, onJumpSection, onDecideCommitment, onOpenLibrary, onOpenGate, onDismissWarning }: CoverageQualityPanelProps) {
  const [expanded, setExpanded] = useState(true);
  const overview = redlineOverview(board);
  const counts = redlineCounts(board);
  const categories = redlineCategories(board);

  function runAction(group: RedlineBoardGroup) {
    const action = group.action;
    if (!action) return;
    const target = action.target ?? '';
    if (action.kind === 'jump_section' && target) onJumpSection(target, group);
    else if (action.kind === 'decide_commitment' && target) onDecideCommitment(target, group);
    else if (action.kind === 'open_library') onOpenLibrary(target, group);
    else if (action.kind === 'release_gate') onOpenGate(target, group);
  }

  return (
    <section className="redline-board" data-testid="redline-board">
      <button type="button" className="redline-board-summary" onClick={() => setExpanded(value => !value)} aria-expanded={expanded}>
        <span className={`redline-board-icon ${overview.tone}`}>{overview.tone === 'success' ? <CheckCircleFilled /> : <WarningFilled />}</span>
        <strong>红线台</strong>
        <span data-testid="redline-board-overview">{overview.text}</span>
        <span className="redline-board-counts">{counts.items} 项 · {counts.groups} 组</span>
        {expanded ? <DownOutlined /> : <RightOutlined />}
      </button>
      {expanded && (
        <div className="redline-board-lanes">
          {categories.map(category => (
            <section className="redline-lane" data-testid={`redline-category-${category.key}`} key={category.key}>
              <header className="redline-lane-header">
                <Tag color={REDLINE_CATEGORY_COLORS[category.key] ?? 'default'}>{category.count ?? 0}</Tag>
                <strong>{category.title}</strong>
              </header>
              {(category.groups ?? []).length === 0 ? (
                <div className="redline-empty" data-testid={`redline-empty-${category.key}`}>当前无未闭环事项</div>
              ) : (category.groups ?? []).map(group => {
                const sections = redlineGroupSections(group);
                const detail = firstDetail(group);
                const dismissible = [...new Map((group.items ?? [])
                  .filter(item => item.task_id && item.warning)
                  .map(item => [`${item.task_id}|${item.warning}`, item])).values()];
                return (
                  <article className="redline-group" data-testid={`redline-group-${group.id}`} key={group.id}>
                    <div className="redline-group-head">
                      <Tag color={REDLINE_CATEGORY_COLORS[category.key] ?? 'default'}>{redlineRootCauseLabel(group.root_cause_code)}</Tag>
                      <strong>{group.count} 项</strong>
                      <span className="muted">{group.fact_key}</span>
                    </div>
                    {group.quote && <div className="redline-quote">{group.quote}</div>}
                    {detail && <div className="redline-detail">{detail}</div>}
                    {(sections.shown.length > 0 || sections.rest > 0) && (
                      <div className="redline-sections">
                        {sections.shown.map(section => <Tag key={`${group.id}-${section.key}-${section.number}`}>{redlineSectionLabel(section)}</Tag>)}
                        {sections.rest > 0 && <Tag>另 {sections.rest} 节</Tag>}
                      </div>
                    )}
                    {onDismissWarning && dismissible.length > 0 && (
                      <div className="redline-actions redline-warning-actions">
                        {dismissible.map((item, index) => (
                          <Tooltip key={`${item.task_id}-${index}`} title={item.warning}>
                            <Button
                              size="small"
                              disabled={disabled}
                              data-testid={`redline-dismiss-${group.id}-${index}`}
                              onClick={() => onDismissWarning(String(item.task_id), String(item.warning), group)}
                            >已核无误 · {item.section || '本节'}</Button>
                          </Tooltip>
                        ))}
                      </div>
                    )}
                    {group.action?.label && (
                      <div className="redline-actions">
                        <Tooltip title={group.action.kind === 'release_gate' ? '前往检查与导出页按审计流程处理' : ''}>
                          <Button
                            size="small"
                            type={group.action.kind === 'decide_commitment' ? 'primary' : 'default'}
                            ghost={group.action.kind === 'decide_commitment'}
                            disabled={disabled || (group.action.kind === 'jump_section' && !group.action.target)}
                            data-testid={`redline-action-${group.action.kind}`}
                            onClick={() => runAction(group)}
                          >{group.action.label}</Button>
                        </Tooltip>
                      </div>
                    )}
                  </article>
                );
              })}
            </section>
          ))}
        </div>
      )}
    </section>
  );
}

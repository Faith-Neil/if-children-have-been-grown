// 为什么有这个文件：导出前覆盖视图内嵌的质量 8 条核对控制台。
// 它解决什么问题：折叠时一眼看到覆盖与警示总览，展开后按规则定位章节，直接跳转调整或勾选批量重生成。

import { useEffect, useMemo, useRef, useState } from 'react';
import { Button, Checkbox, Collapse, Space, Tag, Tooltip } from 'antd';
import { CheckCircleFilled, DownOutlined, RightOutlined, WarningFilled } from '@ant-design/icons';
import type { TechnicalQuality, TechnicalQualityHit, TechnicalQualityRule } from '../shared/types.ts';
import { canRegenerateQualityHit, hitSectionKey, qualityCounts, qualityHitKey, qualityOverview, qualityRuleStatus } from './coverage-quality-core.ts';

export type CoverageQualityPanelProps = {
  quality: TechnicalQuality | null | undefined;
  disabled: boolean;
  runningKeys: string[];
  onAdjust: (rule: TechnicalQualityRule, hit: TechnicalQualityHit) => void;
  onRegenerate: (sectionKeys: string[]) => void;
};

function hitLabel(hit: TechnicalQualityHit): string {
  return `${hit.outline_number ?? ''} ${hit.outline_title ?? hit.task_id ?? ''}`.trim() || hit.task_id;
}

export function CoverageQualityPanel({ quality, disabled, runningKeys, onAdjust, onRegenerate }: CoverageQualityPanelProps) {
  const [expanded, setExpanded] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const overview = qualityOverview(quality);
  const counts = qualityCounts(quality);
  const rules = quality?.rules ?? [];
  const selectable = useMemo(() => new Set(rules.flatMap(rule => (rule.affected_sections ?? []).map(hitSectionKey)).filter(Boolean)), [rules]);
  const chosen = selected.filter(key => selectable.has(key));
  const toggle = (key: string, checked: boolean) => setSelected(current => checked ? [...new Set([...current, key])] : current.filter(item => item !== key));
  const busy = disabled || runningKeys.length > 0;
  const wasRunning = useRef(false);
  useEffect(() => {
    if (runningKeys.length > 0) wasRunning.current = true;
    else if (wasRunning.current) {
      wasRunning.current = false;
      setSelected([]);
    }
  }, [runningKeys.length]);

  return (
    <section className="coverage-quality-console" data-testid="coverage-quality-console">
      <button type="button" className="coverage-quality-summary" onClick={() => setExpanded(value => !value)} aria-expanded={expanded}>
        <span className="coverage-quality-icon">{overview.tone === 'success' ? <CheckCircleFilled /> : <WarningFilled />}</span>
        <strong>质量核对</strong>
        <span data-testid="coverage-quality-overview">{overview.text}</span>
        <span className="coverage-quality-counts">通过 {counts.passed} · 警示 {counts.warning} · 待覆盖 {counts.pending}</span>
        {expanded ? <DownOutlined /> : <RightOutlined />}
      </button>
      {expanded && (
        <div className="coverage-quality-body">
          <div className="coverage-quality-actions">
            <Button
              type="primary"
              disabled={!chosen.length || busy}
              data-testid="coverage-quality-batch-regenerate"
              onClick={() => onRegenerate(chosen)}
            >批量重新生成所选章节（{chosen.length}）</Button>
          </div>
          <Collapse
            size="small"
            ghost
            items={rules.map(rule => {
              const status = qualityRuleStatus(rule);
              const hits = rule.affected_sections ?? [];
              return {
                key: String(rule.id),
                label: <Space size={8}><Tag color={status === 'passed' ? 'success' : status === 'warning' ? 'warning' : 'default'}>{status === 'passed' ? '通过' : status === 'warning' ? '警示' : '待覆盖'}</Tag><span>{rule.id}. {rule.name}</span></Space>,
                children: (
                  <div className="coverage-quality-rule" data-testid={`quality-rule-${rule.id}`}>
                    {rule.detail && <div className="muted">{rule.detail}</div>}
                    {hits.length === 0 && status !== 'warning' ? <div className="quality-rule-clean">本章未发现命中章节。</div> : hits.map(hit => {
                      const key = hitSectionKey(hit);
                      const running = runningKeys.includes(key);
                      const targetable = canRegenerateQualityHit(hit);
                      return (
                        <div className="quality-hit-row" key={qualityHitKey(rule, hit)} data-testid="quality-hit-row">
                          <Checkbox disabled={!targetable || busy || running} checked={chosen.includes(key)} onChange={event => toggle(key, event.target.checked)} aria-label={`选择 ${hitLabel(hit)}`} />
                          <div className="quality-hit-main">
                            <strong>{hitLabel(hit)}</strong>
                            <span>{hit.reason}</span>
                            {hit.rewrite_hint && <span className="muted">{hit.rewrite_hint}</span>}
                          </div>
                          <Space size={4} wrap>
                            <Button size="small" onClick={() => onAdjust(rule, hit)} disabled={!key}>去编辑台调整</Button>
                            <Tooltip title={running ? '本节正在重新生成' : ''}>
                              <Button size="small" loading={running} disabled={!targetable || busy} onClick={() => targetable && onRegenerate([key])}>重新生成本节</Button>
                            </Tooltip>
                          </Space>
                        </div>
                      );
                    })}
                  </div>
                ),
              };
            })}
          />
        </div>
      )}
    </section>
  );
}

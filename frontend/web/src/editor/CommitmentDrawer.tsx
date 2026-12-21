// ISSUE-083 PR-2 §5.3：商务承诺拍板抽屉——T2 增值承诺逐条批准/拒绝，
// 拍板后账本版本 +1 触发重算；T3 法律措辞条目仅展示不可在线拍板。
import { useState } from 'react';
import { Button, Drawer, Empty, Input, Space, Tag } from 'antd';
import type { CommitmentEntry } from '../shared/types.ts';

const TIER_LABELS: Record<string, { label: string; color: string }> = {
  T0: { label: '招标强制', color: 'red' },
  T1: { label: '已登记可承诺', color: 'green' },
  T2: { label: '增值承诺·待拍板', color: 'gold' },
  T3: { label: '法律/资金措辞', color: 'volcano' },
};

export function CommitmentDrawer(props: {
  open: boolean;
  onClose: () => void;
  entries: CommitmentEntry[];
  ledgerVersion?: number;
  canDecide: boolean;
  busy?: boolean;
  onDecide: (entry: CommitmentEntry, decision: 'approve' | 'reject', note: string) => Promise<void> | void;
}) {
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [pending, setPending] = useState<string>('');
  const entries = props.entries ?? [];
  const t2 = entries.filter(item => (item.tier ?? 'T1') === 'T2' && item.decision !== 'approve');

  async function decide(entry: CommitmentEntry, decision: 'approve' | 'reject') {
    setPending(entry.commitment_key + decision);
    try {
      await props.onDecide(entry, decision, notes[entry.commitment_key] ?? '');
    } finally {
      setPending('');
    }
  }

  return (
    <Drawer title={`承诺账本${props.ledgerVersion ? ` · v${props.ledgerVersion}` : ''}`} open={props.open}
      onClose={props.onClose} width="min(460px, 94vw)" placement="right" data-testid="commitment-drawer">
      {!entries.length && <Empty description="尚无冻结承诺条目" />}
      <Space direction="vertical" style={{ width: '100%' }} size={12}>
        {entries.map(entry => {
          const tier = TIER_LABELS[entry.tier ?? 'T1'] ?? TIER_LABELS.T1;
          const decided = entry.decision === 'approve';
          return (
            <div key={entry.commitment_key} className="commitment-entry" data-tier={entry.tier}>
              <Space wrap>
                <Tag color={tier.color}>{tier.label}</Tag>
                <b>{entry.commitment_key}</b>
                {decided && <Tag color="green">已批准{entry.approved_at ? ` · ${entry.approved_at.slice(0, 10)}` : ''}</Tag>}
                {entry.decision === 'reject' && <Tag>已拒绝</Tag>}
              </Space>
              <p>{entry.frozen_value || '—'}</p>
              {entry.tender_baseline?.value && <p className="muted">招标基线：{entry.tender_baseline.value}</p>}
              {(entry.tier ?? 'T1') === 'T2' && !decided && (
                <>
                  <Input.TextArea rows={2} placeholder="拍板说明（可选）" value={notes[entry.commitment_key] ?? ''}
                    onChange={event => setNotes(current => ({ ...current, [entry.commitment_key]: event.target.value }))} />
                  <Space style={{ marginTop: 8 }}>
                    <Button type="primary" size="small" disabled={!props.canDecide || props.busy}
                      loading={pending === entry.commitment_key + 'approve'}
                      onClick={() => decide(entry, 'approve')}>批准</Button>
                    <Button size="small" danger disabled={!props.canDecide || props.busy}
                      loading={pending === entry.commitment_key + 'reject'}
                      onClick={() => decide(entry, 'reject')}>拒绝</Button>
                  </Space>
                </>
              )}
            </div>
          );
        })}
      </Space>
      {t2.length > 0 && <p className="muted" style={{ marginTop: 16 }}>待拍板增值承诺 {t2.length} 条：未拍板前正文只写「待商务确认」，正式递交稿导出会被 Evidence Gate 拦截。</p>}
    </Drawer>
  );
}

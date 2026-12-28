// 解析与技术单卷覆盖视图共享同一个只读形式要求展示，不重复解释后端字段。
import { Tag, Tooltip } from 'antd';
import type { FormRequirement } from '../shared/types.ts';
import { formRequirementSummaries } from './form-requirements-core.ts';

export function FormRequirementsGroup({ requirements }: { requirements?: FormRequirement[] }) {
  const formRequirements = formRequirementSummaries(requirements);
  if (!formRequirements.length) return null;
  return (
    <details open className="form-requirements" data-testid="form-requirements-group">
      <summary className="form-requirements-head">
        <span className="form-requirements-title">形式与格式要求</span>
        <span className="form-requirements-count">{formRequirements.length} 项</span>
      </summary>
      <div className="form-requirement-list">
        {formRequirements.map(item => {
          const hasPromise = Boolean(item.salutation) || item.bodyMandates.length > 0 || Boolean(item.closingPhrase) || item.signatureBlock.length > 0;
          return (
            <article key={item.id} className="form-requirement-item" data-testid="form-requirement-item">
              <div className="form-requirement-heading">
                <strong>{item.title}</strong>
                <Tag color={item.genre === 'commitment_letter' ? 'purple' : 'geekblue'}>{item.genreLabel}</Tag>
              </div>
              {item.columns.length > 0 && (
                <div className="form-requirement-row">
                  <span className="form-req-label"><i className="form-req-dot is-pass" />列结构</span>
                  <div>
                    {item.columns.map(column => (
                      <Tooltip key={`${item.id}-${column.rawHeader}`} title={`${column.roleLabel} · ${column.required ? '必填' : '选填'}`}>
                        <Tag>{column.rawHeader}</Tag>
                      </Tooltip>
                    ))}
                  </div>
                </div>
              )}
              {hasPromise && (
                <div className="form-requirement-row">
                  <span className="form-req-label"><i className="form-req-dot is-pass" />承诺要素</span>
                  <div>
                    {item.salutation && <p>{item.salutation}</p>}
                    {item.bodyMandates.map((mandate, mandateIndex) => <p key={`${item.id}-mandate-${mandateIndex}`}>{mandate}</p>)}
                    {item.closingPhrase && <p>{item.closingPhrase}</p>}
                    {item.signatureBlock.length > 0 && <p>落款：{item.signatureBlock.join('；')}</p>}
                  </div>
                </div>
              )}
              {item.sealPackaging.length > 0 ? (
                <div className="form-requirement-row">
                  <span className="form-req-label"><i className="form-req-dot is-warn" />签章/封装</span>
                  <div>{item.sealPackaging.join('、')}</div>
                </div>
              ) : item.genre === 'signature_seal' ? (
                <div className="form-requirement-row">
                  <span className="form-req-label"><i className="form-req-dot is-warn" />签章/封装</span>
                  <div className="form-req-pending">原文未明确，提交前人工核对。</div>
                </div>
              ) : null}
            </article>
          );
        })}
      </div>
    </details>
  );
}

// 为什么有这个文件：把形式与格式要求的只读展示口径从解析页组件中拆出。
// 它解决什么问题：应答表列角色、承诺函要素与签章/封装规则可用纯逻辑单测锁定，避免页面堆叠后端原始字段。

import type { ColumnSemanticRole, FormColumnSpec, FormGenre, FormRequirement } from '../shared/types.ts';

export type FormColumnView = {
  rawHeader: string;
  roleLabel: string;
  required: boolean;
};

export type FormRequirementSummary = {
  id: string;
  title: string;
  genre: FormGenre;
  genreLabel: string;
  columns: FormColumnView[];
  salutation: string;
  bodyMandates: string[];
  closingPhrase: string;
  signatureBlock: string[];
  sealPackaging: string[];
};

const ROLE_LABELS: Record<ColumnSemanticRole, string> = {
  seq: '序号',
  clause_no: '条款号',
  tender_req: '招标要求',
  bid_response: '投标响应',
  deviation_status: '偏离状态',
  section_page_ref: '章节页码',
  remark: '备注',
  custom: '自定义',
};

export function formGenreLabel(genre: FormGenre | string | undefined): string {
  const labels: Record<string, string> = {
    deviation_table: '应答表',
    commitment_letter: '承诺函',
    structured_form: '结构化表单',
    formal_deliverable: '正式交付件',
    signature_seal: '签章要求',
    electronic_file: '电子版要求',
  };
  return labels[String(genre || '')] || '形式要求';
}

export function formColumnViews(columns: FormColumnSpec[] | undefined): FormColumnView[] {
  return (columns || [])
    .filter(column => String(column.raw_header || '').trim())
    .map(column => ({
      rawHeader: String(column.raw_header || '').trim(),
      roleLabel: ROLE_LABELS[column.semantic_role || 'custom'] || ROLE_LABELS.custom,
      required: column.required !== false,
    }));
}

function flattenText(value: unknown): string[] {
  if (typeof value === 'string') return value.trim() ? [value] : [];
  if (Array.isArray(value)) return value.flatMap(flattenText);
  if (value && typeof value === 'object') return Object.values(value as Record<string, unknown>).flatMap(flattenText);
  return [];
}

export function sealPackagingRules(item: FormRequirement): string[] {
  const seal = item.seal_rule || {};
  const blob = [
    item.title,
    ...(item.body_mandates || []),
    ...flattenText(seal),
    ...flattenText(item.electronic_spec),
    ...flattenText(item.fill_rules),
  ].filter(Boolean).join('\n');
  const rules: string[] = [];
  const add = (label: string) => {
    if (!rules.includes(label)) rules.push(label);
  };

  if (seal.every_page_seal === true || /(每页|逐页)[^。\n]{0,12}(盖章|签章|钤印)/.test(blob)) add('每页盖章');
  if (seal.paging_seal === true || /骑缝章|跨页盖章/.test(blob)) add('骑缝章');
  if (seal.official_seal === true || /公章|鲜章/.test(blob)) add('公章或鲜章');
  if (seal.legal_rep_sign === true || /法定代表人|授权代表/.test(blob)) add('法定代表人或授权代表签字');
  if (seal.copies || /正本|副本/.test(blob)) add('正副本份数');
  if (item.genre === 'signature_seal' && Object.keys(seal).length > 0 && rules.length === 0) add('签字盖章要求');
  if (/原件|公证/.test(blob)) add('原件或公证要求');
  if (item.target_volume === 'packaging' || item.placement === 'packaging_check' || /封装|密封|装订/.test(blob)) add('封装与装订规则');
  if (item.genre === 'electronic_file' || /U盘|光盘|电子介质|电子版/i.test(blob)) add('电子版介质与格式');
  return rules;
}

export function formRequirementSummaries(rows: FormRequirement[] | undefined): FormRequirementSummary[] {
  return (rows || []).map((item, index) => ({
    id: item.template_id || `form-${index}`,
    title: item.title || formGenreLabel(item.genre),
    genre: item.genre,
    genreLabel: formGenreLabel(item.genre),
    columns: formColumnViews(item.columns),
    salutation: item.salutation || '',
    bodyMandates: (item.body_mandates || []).filter(text => String(text || '').trim()),
    closingPhrase: item.closing_phrase || '',
    signatureBlock: (item.signature_block || []).filter(text => String(text || '').trim()),
    sealPackaging: sealPackagingRules(item),
  }));
}

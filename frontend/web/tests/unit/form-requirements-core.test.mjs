// 为什么有这个测试：锁定解析页「形式与格式要求」折叠组的只读展示口径。
import test from 'node:test';
import assert from 'node:assert/strict';

import { formColumnViews, formGenreLabel, formRequirementSummaries, sealPackagingRules } from '../../src/project/form-requirements-core.ts';

test('form column views preserve raw headers and explain semantic roles', () => {
  assert.deepEqual(formColumnViews([
    { raw_header: '序号', semantic_role: 'seq' },
    { raw_header: '招标技术要求', semantic_role: 'tender_req', required: true },
    { raw_header: '响应说明', semantic_role: 'bid_response', required: false },
    { raw_header: ' ', semantic_role: 'remark' },
  ]), [
    { rawHeader: '序号', roleLabel: '序号', required: true },
    { rawHeader: '招标技术要求', roleLabel: '招标要求', required: true },
    { rawHeader: '响应说明', roleLabel: '投标响应', required: false },
  ]);
  assert.equal(formGenreLabel('deviation_table'), '应答表');
  assert.equal(formGenreLabel('commitment_letter'), '承诺函');
});

test('commitment letter summary keeps salutation, body mandates and closing phrase', () => {
  const [summary] = formRequirementSummaries([{
    template_id: 'tpl-letter', genre: 'commitment_letter', title: '交付承诺函',
    salutation: '致：采购人', body_mandates: ['承诺按期交付', ''],
    closing_phrase: '特此承诺。', signature_block: ['投标人盖章', '法定代表人签字'],
  }]);
  assert.equal(summary.title, '交付承诺函');
  assert.equal(summary.genreLabel, '承诺函');
  assert.equal(summary.salutation, '致：采购人');
  assert.deepEqual(summary.bodyMandates, ['承诺按期交付']);
  assert.equal(summary.closingPhrase, '特此承诺。');
  assert.deepEqual(summary.signatureBlock, ['投标人盖章', '法定代表人签字']);
});

test('seal and packaging rules are extracted once without copying raw field noise', () => {
  assert.deepEqual(sealPackagingRules({
    template_id: 'tpl-seal', genre: 'signature_seal', title: '签章与封装要求',
    seal_rule: { every_page_seal: true, paging_seal: true, official_seal: true, legal_rep_sign: true, copies: '一正两副' },
    electronic_spec: { medium: 'U盘' },
    body_mandates: ['密封装订后提交'],
  }), ['每页盖章', '骑缝章', '公章或鲜章', '法定代表人或授权代表签字', '正副本份数', '封装与装订规则', '电子版介质与格式']);
});

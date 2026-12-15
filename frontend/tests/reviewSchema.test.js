import test from 'node:test';
import assert from 'node:assert/strict';
import { sectionsFor, updateReviewField, switchDebtorType, prepareReview, editField, prepareAccount } from '../src/reviewSchema.js';

const prepare = fields => prepareReview({ status: 'processed', fields, accounts: [] });

test('The claimant is separate from the payment recipient', () => {
  const result = prepare([{ key: 'recipient', value: 'ООО «Пример»', regions: [{ page: 2 }] }]);
  const claimant = result.fields.find(f => f.key === 'claimant');
  assert.equal(claimant.value, 'ООО «Пример»');
  assert.equal(claimant.regions[0].page, 2);
  assert.equal(claimant.verified, false);
  assert.equal(result.fields.find(f => f.key === 'recipient_name').value, null);
});

test('24 required fields including one debtor identifier and repeating accounts', () => {
  const result = prepareReview({
    status: 'processed',
    fields: ['birth_year', 'resolution_title'].map(key => ({key, value: 'old'})),
    accounts: ['40817810000000000001', '42301810000000000002'].map(value => ({
      fields: [{key: 'account_number', value}, {key: 'amount', value: '100.00'}],
    })),
  });
  assert.equal(result.fields.length, 24);
  assert.ok(result.fields.every(field => !field.value));
  assert.deepEqual(result.accounts.map(a => a.fields.map(f => f.key)), [['account_number'], ['account_number']]);
});

test('Debtor accounts accept people and companies', () => {
  const [number] = prepareAccount();
  for (const prefix of ['40817', '40820', '423', '426']) {
    assert.ok(editField(number, prefix.padEnd(20, '0')).verified);
  }
  assert.equal(editField(number, '40702810000000000003').verified, true);
  assert.equal(editField(number, '40817').verified, false);
  const recipient = prepare([]).fields.find(f => f.key === 'recipient_bank_account');
  assert.ok(editField(recipient, '40102810000000000001').verified);
});

test('Only catalogue subjects can be chosen and OCR requires confirmation', async () => {
  const { configureSubjects } = await import('../src/reviewSchema.js');
  configureSubjects(['Задолженность', 'Задолженность по алиментам', 'Штраф ГИБДД']);
  const subject = value => prepare([{key: 'enforcement_subject', value}]).fields.find(f => f.key === 'enforcement_subject');
  const found = subject('задолженность ПО алиментам');
  assert.equal(found.value, 'Задолженность по алиментам');
  assert.equal(found.verified, false);
  const unknown = subject('Задолженность по договору');
  assert.equal(unknown.value, null);
  assert.equal(unknown.extracted_value, 'Задолженность по договору');
  assert.equal(editField(unknown, 'Штраф ГИБДД').verified, true);
  assert.equal(editField(unknown, 'Иной штраф').verified, false);
});

test('Direct company form places mandatory 10-digit INN after the name', () => {
  const result = prepareReview({ status: 'processed', mode: 1, direct_fields: ['client_full_name', 'client_inn'],
    fields: [{key: 'debtor', value: 'ООО «Пример»'}, {key: 'birth_date', value: '01.01.1980'}], accounts: [] });
  assert.deepEqual(result.fields.map(f => f.key), ['client_full_name', 'client_inn']);
  const inn = result.fields[1];
  assert.ok(editField(inn, '0123456789').verified);
  assert.equal(editField(inn, '123456789012').verified, false);
  assert.equal(editField(inn, '').verified, false);
});

test('Short form has only routing, debtor and debt fields, full form keeps its original scope', () => {
  const direct_fields = ['incoming_number', 'osp_name', 'osp_address', 'resolution_number',
    'resolution_date', 'proceeding_number', 'proceeding_date', 'client_full_name', 'client_inn', 'enforcement_amount'];
  const fields = [{key: 'debtor', value: 'Иванов Иван Иванович'}, {key: 'amount', value: '30 руб.'}];
  const result = prepareReview({status: 'processed', mode: 1, direct_fields, fields, accounts: []});
  const birth = result.fields.find(f => f.key === 'birth_date');
  assert.equal(birth.optional, false);
  assert.ok(!result.fields.some(f => f.key === 'client_inn'));
  const full = prepare(fields);
  assert.equal(full.fields.find(f => f.key === 'birth_date').optional, false);
  assert.ok(!full.fields.some(f => f.key === 'client_inn'));
  const company = switchDebtorType(full, 'company');
  assert.ok(company.fields.some(f => f.key === 'client_inn'));
  assert.ok(!company.fields.some(f => f.key === 'birth_date'));
  assert.equal(result.fields.find(f => f.key === 'enforcement_amount').label, 'Сумма долга');
  assert.ok(prepare(fields).fields.every(f => !['incoming_number', 'osp_address'].includes(f.key)));
});

test('Direct debtor switch keeps edits and OCR regions, exports only the active field', () => {
  const company = prepareReview({ status: 'processed', mode: 1, debtor_type: 'company',
    direct_fields: ['client_full_name', 'client_inn'],
    fields: [{ key: 'birth_date', value: '12.12.1990', regions: [{page: 1}] },
      { key: 'client_inn', value: '0000000012' }], accounts: [] });
  const person = switchDebtorType(company, 'person');
  assert.deepEqual(person.fields.map(f => f.key), ['client_full_name', 'birth_date']);
  assert.equal(person.fields[1].value, '1990-12-12');
  assert.equal(person.fields[1].regions[0].page, 1);
  assert.ok(!JSON.stringify(person).includes('0000000012'));
  person.fields[1] = editField(person.fields[1], '1980-05-02');
  const restored = switchDebtorType(person, 'company');
  assert.equal(restored.fields[1].value, '0000000012');
  assert.ok(!JSON.stringify(restored).includes('1980-05-02'));
  assert.equal(switchDebtorType(restored, 'person').fields[1].value, '1980-05-02');
});

test('SD date is optional until the number changes to IP, in either route', () => {
  for (const mode of [1, 2]) {
    let doc = prepareReview({status: 'processed', mode, direct_fields: ['proceeding_date', 'proceeding_number'],
      fields: [{key: 'proceeding_number', value: '1/24/12345-СД'}], accounts: []});
    for (const [suffix, optional] of [['СД', true], ['ИП', false], ['сд', true]]) {
      doc = updateReviewField(doc, 'proceeding_number', f => editField(f, '1/24/12345-' + suffix));
      for (const fields of [doc.fields, sectionsFor(doc).flatMap(s => s.fields)]) {
        assert.equal(fields.find(f => f.key === 'proceeding_date').optional, optional);
      }
    }
  }
});

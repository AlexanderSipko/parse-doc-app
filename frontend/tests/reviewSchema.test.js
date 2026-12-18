import test from 'node:test';
import assert from 'node:assert/strict';
import { todayMoscow, parseIncomingPair, sectionsFor, updateReviewField, switchDebtorType, prepareReview, editField, prepareAccount } from '../src/reviewSchema.js';

const prepare = fields => prepareReview({ status: 'processed', fields, accounts: [] });

test('The claimant is separate from the payment recipient', () => {
  const result = prepare([{ key: 'recipient', value: 'ООО «Пример»', regions: [{ page: 2 }] }]);
  const claimant = result.fields.find(f => f.key === 'claimant');
  assert.equal(claimant.value, 'ООО «Пример»');
  assert.equal(claimant.regions[0].page, 2);
  assert.equal(claimant.verified, false);
  assert.equal(result.fields.find(f => f.key === 'recipient_name').value, null);
});

test('29 required fields including one debtor identifier and repeating accounts', () => {
  const result = prepareReview({
    status: 'processed',
    fields: ['birth_year', 'resolution_title'].map(key => ({key, value: 'old'})),
    accounts: ['40817810000000000001', '42301810000000000002'].map(value => ({
      fields: [{key: 'account_number', value}, {key: 'amount', value: '100.00'}],
    })),
  });
  assert.equal(result.fields.length, 29);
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

test('Short form has only routing, debtor and debt fields, both forms start with the incoming number', () => {
  const direct_fields = ['incoming_number', 'incoming_date', 'osp_code', 'ssp_name', 'osp_name', 'osp_address', 'resolution_number',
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
  for (const row of [result, full]) {
    assert.equal(row.fields[0].key, 'incoming_number');
    assert.equal(row.fields[1].key, 'incoming_date');
    assert.ok(row.fields.some(f => f.key === 'osp_address'));
    assert.equal(row.fields[row.fields.findIndex(f => f.key === 'osp_name') - 1].key, 'ssp_name');
    const code = row.fields.find(f => f.key === 'osp_code');
    assert.ok(editField(code, '01234').verified);
    assert.ok(!editField(code, '1234').verified);
  }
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

test('Directory preserves OCR regions and ignores a late response for another code', async () => {
  const { applyOsp } = await import('../src/osp.js');
  const original = prepare([
    {key: 'osp_code', value: '01234'},
    {key: 'osp_name', value: 'Из скана', regions: [{page: 2}]},
    {key: 'document_number', value: '01/02/03'},
  ]);
  const entry = { code: '01234', name: 'Из справочника', address: 'Адрес', revision: 1 };
  const known = applyOsp(original, entry.code, entry);
  const name = known.fields.find(f => f.key === 'osp_name');
  assert.equal(name.value, entry.name);
  assert.equal(name.verified, false);
  assert.equal(name.regions[0].page, 2);
  assert.equal(known.fields.find(f => f.key === 'resolution_number').value, '01/02/03');
  const changed = updateReviewField(known, 'osp_code', f => editField(f, '12345'));
  assert.equal(applyOsp(changed, '01234', entry), changed);
  const unknown = applyOsp(changed, '12345', null);
  assert.equal(unknown.fields.find(f => f.key === 'osp_name').value, 'Из скана');
});

test('Manual directory selection fills three fields and preserves the source', async () => {
  const { chooseOsp } = await import('../src/osp.js');
  const row = prepare([{key: 'osp_code', value: '00001', regions: [{page: 1}]}]);
  const entry = { code: '00002', name: 'ОСП', address: 'Адрес' };
  const selected = chooseOsp(row, entry);
  for (const [key, value] of Object.entries(entry)) {
    const field = selected.fields.find(item => item.key === 'osp_' + key);
    assert.equal(field.value, value);
    assert.equal(field.verified, false);
  }
  assert.equal(selected.fields.find(f => f.key === 'osp_code').regions[0].page, 1);
});

test('Directory changes compare both versions and use the selected revision', async () => {
  const { chooseOsp, ospChange } = await import('../src/osp.js');
  const row = chooseOsp(prepare([]), {code: '01234', name: 'ОСП', address: 'Старый адрес', revision: 3});
  assert.equal(ospChange(row), null);
  const updated = updateReviewField(row, 'osp_address', field => editField(field, 'Новый адрес'));
  const change = ospChange(updated);
  assert.equal(change.revision, 3);
  assert.match(change.message, /Старый адрес[\s\S]*Новый адрес/);
  assert.equal(ospChange(updateReviewField(updated, 'osp_code', f => editField(f, '01235'))), null);
});

test('Return keeps saved data and uses the original only for pages and matching regions', async () => {
  const { restoreReview } = await import('../src/restoreReview.js');
  const { applyOsp } = await import('../src/osp.js');
  const field = (key, value, page) => ({key, value, verified:true, regions:page ? [{page}] : []});
  const account = (value, page) => ({fields:[field('account_number',value,page)]});
  const doc = {id:'old', mode:2, fields:[field('resolution_number','saved'),field('osp_code','01234'),
    field('osp_address','Сохранённый адрес')],accounts:[account('2'),account('1'),account('3')]};
  const scan = prepareReview({status:'processed',source_sha256:'a'.repeat(64),pages:[{},{}],
    fields:[field('document_number','OCR',1)],accounts:[account('1',1),account('2',2)]});
  const draft = restoreReview(doc, 7, [], scan);
  assert.equal(draft.document_id, 'old');
  assert.equal(draft.legacySource, true);
  assert.equal(draft.pages.length, 2);
  const number = draft.fields.find(f => f.key === 'resolution_number');
  assert.equal(number.value, 'saved');
  assert.equal(number.extracted_value, 'OCR');
  assert.equal(number.regions[0].page, 1);
  assert.deepEqual(draft.accounts.map(a=>a.fields[0].regions[0]?.page), [2,1,undefined]);
  const checked = applyOsp(draft,'01234',{code:'01234',address:'Другой адрес'});
  assert.equal(checked.fields.find(f=>f.key==='osp_address').value,'Сохранённый адрес');
});

test('First recognition values survive directory, manual edits and deleted accounts', async () => {
  const { recognitionSnapshot } = await import('../src/reviewSchema.js');
  const { chooseOsp } = await import('../src/osp.js');
  const row = prepareReview({status: 'processed',
    fields: [{key:'osp_name', value:'Первый'}, {key:'document_number', value:'123'}],
    accounts: [{fields:[{key:'account_number',value:'001'}]}]});
  const edited = updateReviewField(chooseOsp(row,{code:'01234',name:'Другой',address:'Адрес'}),
    'resolution_number', f => editField(f, '456'));
  const original = recognitionSnapshot({...edited,accounts:[]});
  assert.equal(original.fields.osp_name, 'Первый');
  assert.equal(original.fields.resolution_number, '123');
  assert.deepEqual(original.accounts, ['001']);
  assert.ok(!('client_inn' in original.fields));
});

test('СЭД сохраняет нули, разделяет пару и запрещает будущую дату', () => {
  const [number, date] = prepare([]).fields;
  assert.ok(!date.verified && !date.value);
  assert.ok(editField(number, '00-А/22').verified);
  assert.ok(!editField(number, '00 22').verified);
  assert.deepEqual(parseIncomingPair('00-12 от 29.02.2024'), { number: '00-12', date: '2024-02-29' });
  assert.equal(parseIncomingPair('00-12 от 29.02.2025'), null);
  assert.ok(editField(date, todayMoscow()).verified);
  assert.ok(!editField(date, '9999-12-31').verified);
});

test('ССП подставляется отдельно от ОСП и меняется с подтверждением', async () => {
  const { chooseOsp, ospChange, applyOsp } = await import('../src/osp.js');
  const entry = { code: '00011', ssp_name: 'Региональная ССП', name: 'Районный ОСП', address: 'Город', revision: 3 };
  const draft = prepare([{ key: 'osp_code', value: entry.code }]);
  for (const row of [chooseOsp(draft, entry), applyOsp(draft, entry.code, entry)]) {
    const field = row.fields.find(f => f.key === 'ssp_name');
    assert.equal(field.value, entry.ssp_name);
    assert.equal(field.verified, false);
    assert.equal(ospChange(row), null);
    const changed = updateReviewField(row, 'ssp_name', f => editField(f, 'Новая ССП'));
    assert.equal(ospChange(changed).revision, 3);
    assert.match(ospChange(changed).message, /Региональная ССП[\s\S]*Новая ССП/);
    const next = chooseOsp(changed, { ...entry, code: '00012', ssp_name: '' });
    assert.ok(!next.fields.find(f => f.key === 'ssp_name').value);
  }
});

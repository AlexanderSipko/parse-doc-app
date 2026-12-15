import test from 'node:test';
import assert from 'node:assert/strict';
import { saveWithIncomingNumber } from '../src/incomingNumber.js';

const row = { fields: [{ key: 'incoming_number', value: '001' }] };
const duplicate = suggestion => Object.assign(new Error('Дубль'), { suggestion });

test('Confirm each new suffix if another employee took the previous one', async () => {
  const calls = [];
  const result = await saveWithIncomingNumber(row, async draft => {
    calls.push(draft.fields[0].value);
    if (calls.length < 3) throw duplicate('001-00' + calls.length);
    return { id: 'doc' };
  }, () => true);
  assert.deepEqual(calls, ['001', '001-001', '001-002']);
  assert.equal(result.draft.fields[0].value, '001-002');
  assert.equal(row.fields[0].value, '001');
});

test('Cancel leaves the original number unchanged', async () => {
  const result = await saveWithIncomingNumber(row, async () => { throw duplicate('001-001'); }, () => false);
  assert.equal(result, null);
  assert.equal(row.fields[0].value, '001');
});

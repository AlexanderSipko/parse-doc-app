import test from 'node:test';
import assert from 'node:assert/strict';
import { accountEdit, groupedAccount } from '../src/accountDisplay.js';
import { prepareAccount, editField } from '../src/reviewSchema.js';

test('Группы по четыре существуют только в представлении счёта', () => {
  const number = '40817810000000000001';
  const display = '4081 7810 0000 0000 0001';
  const [field] = prepareAccount([{key: 'account_number', value: display}]);
  assert.equal(field.value, number);
  assert.equal(groupedAccount(field.value), display);
  assert.equal(groupedAccount(null), '');
  const pasted = accountEdit(display, display.length);
  assert.equal(pasted.caret, 24);
  assert.equal(editField(field, pasted.value).value, number);
  assert.equal(editField(field, pasted.value).verified, true);
});

test('Курсор после ввода пятой цифры и правки в середине', () => {
  assert.deepEqual(accountEdit('00001', 5), { value: '00001', caret: 6 });
  assert.deepEqual(accountEdit('4081 27810 0000', 6), { value: '4081278100000', caret: 6 });
  assert.equal(groupedAccount('001234567'), '0012 3456 7');
});

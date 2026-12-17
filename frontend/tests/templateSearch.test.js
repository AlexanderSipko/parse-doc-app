import test from 'node:test';
import assert from 'node:assert/strict';
import { matchingTemplates } from '../src/templateSearch.js';

const options = [['notice', 'Уведомление о счетах'], ['reply', 'Ответ по счёту'], ['act', 'Акт']];

test('Сортировка подписей сохраняет исходный приоритет и ключи', () => {
  assert.deepEqual(matchingTemplates(options, '').map(([key]) => key), ['act', 'reply', 'notice']);
  assert.equal(options[0][0], 'notice');
});

test('Поиск по частям названия в любом порядке', () => {
  assert.deepEqual(matchingTemplates(options, ' СЧЕТ  отв '), [options[1]]);
  assert.deepEqual(matchingTemplates(options, 'нет совпадений'), []);
});

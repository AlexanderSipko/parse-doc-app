import test from 'node:test';
import assert from 'node:assert/strict';
import { registryDate, matchesIncoming } from '../src/registryWorkflow.js';

test('Даты карточки сохраняют день и месяц при отображении и копировании', () => {
  assert.equal(registryDate('1987-03-09'), '09.03.1987');
  assert.equal(registryDate('09.03.1987'), '09.03.1987');
  assert.equal(registryDate(null), '');
});

test('Поиск по СЭД учитывает оба фильтра и пропускает старые записи без даты только при пустом фильтре даты', () => {
  const doc = { fields: [
    { key: 'incoming_number', value: 'А-001' },
    { key: 'incoming_date', value: '2026-03-09' },
    { key: 'resolution_date', value: '2026-03-08' },
  ] };
  assert.ok(matchesIncoming(doc, '', '09.03.2026'));
  assert.ok(matchesIncoming(doc, 'а-001', '03.2026'));
  assert.ok(!matchesIncoming(doc, '002', '09.03.2026'));
  assert.ok(!matchesIncoming(doc, '', '08.03.2026'));
  doc.fields.splice(1, 1);
  assert.ok(matchesIncoming(doc, '001', ''));
  assert.ok(!matchesIncoming(doc, '', '09.03.2026'));
});

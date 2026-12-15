export const ospKeys = ['osp_name', 'osp_address'];
export const ospCode = row => row.fields.find(f => f.key === 'osp_code')?.value?.trim() || '';

// Keep OCR regions and the original draft when switching between subdivisions.
export function applyOsp(row, code, entry) {
  if (ospCode(row) !== code) return row;
  // A returned document keeps the verified snapshot even if the directory changed.
  if (entry && row.returned && !row.ospLookup) {
    return { ...row, ospLookup: { code, entry, draft: row.fields.filter(f => ospKeys.includes(f.key)) } };
  }
  if (entry) return fillDirectory(row, entry, false);
  const fields = row.fields.map(field => {
    if (!ospKeys.includes(field.key) || !row.ospLookup?.entry) return field;
    return row.ospLookup.draft.find(item => item.key === field.key);
  });
  return { ...row, fields, ospLookup: { code, entry: null } };
}

export function chooseOsp(row, entry) {
  return fillDirectory(row, entry, true);
}

function fillDirectory(row, entry, includeCode) {
  const draft = row.ospLookup?.draft ?? row.fields.filter(field => ospKeys.includes(field.key));
  const fields = row.fields.map(field => {
    if ((!includeCode || field.key !== 'osp_code') && !ospKeys.includes(field.key)) return field;
    return { ...field, value: entry[field.key.slice(4)], verified: false, status: 'directory' };
  });
  return { ...row, fields, ospLookup: { code: entry.code, entry, draft } };
}

// Only send the revision after the operator has confirmed the comparison.
export function ospChange(row) {
  const entry = row.ospLookup?.entry;
  if (!entry || entry.code !== ospCode(row)) return null;
  const [name, address] = ospKeys.map(key =>
    String(row.fields.find(field => field.key === key)?.value ?? '').trim());
  if (name === entry.name && address === entry.address) return null;
  return {
    revision: entry.revision,
    message: [
      'Обновить общий справочник ОСП для кода ' + entry.code + '?',
      '', 'Сейчас в справочнике', entry.name, entry.address,
      '', 'После замены', name, address,
      '', 'Изменение увидят все сотрудники. Отмена вернёт вас к форме.',
    ].join('\n'),
  };
}

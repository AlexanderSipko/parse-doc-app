const directoryFields = { ssp_name: 'ssp_name', osp_name: 'name', osp_address: 'address' };
export const ospKeys = Object.keys(directoryFields);
export const ospCode = row => row.fields.find(f => f.key === 'osp_code')?.value?.trim() || '';

// Keep OCR regions and the original draft when switching between subdivisions.
export function applyOsp(row, code, entry) {
  if (ospCode(row) !== code) return row;
  // A returned document keeps the verified snapshot even if the directory changed.
  if (entry && row.returned && !row.ospLookup) {
    const draft = row.fields.filter(f => ospKeys.includes(f.key));
    const fields = row.fields.map(field =>
      field.key === 'ssp_name' && !field.value && entry.ssp_name
        ? { ...field, value: entry.ssp_name, verified: false, status: 'directory' }
        : field);
    return { ...row, fields, ospLookup: { code, entry, draft } };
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
    const value = entry[field.key === 'osp_code' ? 'code' : directoryFields[field.key]];
    if (field.key === 'ssp_name' && !value) {
      if (!includeCode && !row.ospLookup?.entry) return field;
      return { ...field, value: '', verified: false, status: 'not_found' };
    }
    return { ...field, value, verified: false, status: 'directory' };
  });
  return { ...row, fields, ospLookup: { code: entry.code, entry, draft } };
}

// Only send the revision after the operator has confirmed the comparison.
export function ospChange(row) {
  const entry = row.ospLookup?.entry;
  if (!entry || entry.code !== ospCode(row)) return null;
  const [ssp, name, address] = ospKeys.map(key =>
    String(row.fields.find(field => field.key === key)?.value ?? '').trim());
  if (ssp === (entry.ssp_name ?? '') && name === entry.name && address === entry.address) return null;
  return {
    revision: entry.revision,
    message: [
      'Обновить общий справочник ОСП для кода ' + entry.code + '?',
      '', 'Сейчас в справочнике', entry.ssp_name || 'ССП не указана', entry.name, entry.address,
      '', 'После замены', ssp, name, address,
      '', 'Изменение увидят все сотрудники. Отмена вернёт вас к форме.',
    ].join('\n'),
  };
}

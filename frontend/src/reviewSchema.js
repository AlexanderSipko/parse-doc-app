// Adjacent fields with the same row share a line when the form is wide enough. legacyKey links existing OCR results and their regions.
// Loaded with the session so the form and registry use the same catalogue.
export const subjectOptions = [];

export function configureSubjects(subjects) {
  subjectOptions.splice(0, subjectOptions.length, ...subjects.map(value => ({ value, label: value })));
}

export const reviewSections = [
  { title: 'Постановление и исполнительное производство', fields: [
    { key: 'incoming_number', label: 'Входящий номер в СЭД', row: 'incoming', mask: 'incomingNumber' },
    { key: 'incoming_date', label: 'Дата регистрации в СЭД', row: 'incoming', type: 'date', mask: 'incomingDate' },
    { key: 'resolution_date', row: 'resolution', label: 'Дата постановления', type: 'date', legacyKey: 'date' },
    { key: 'resolution_number', row: 'resolution', label: 'Номер постановления', legacyKey: 'document_number' },
    { key: 'proceeding_number', row: 'proceeding', label: 'Номер ИП / СД' },
    { key: 'proceeding_date', row: 'proceeding', label: 'Дата ИП / СД', type: 'date' },
    { key: 'osp_code', label: 'Код по ВКСП', mask: 'osp' },
    { key: 'ssp_name', label: 'Наименование ССП' },
    { key: 'osp_name', label: 'Наименование ОСП' },
    { key: 'osp_address', label: 'Адрес ОСП' },
  ] },
  { title: 'Стороны', fields: [
    { key: 'client_full_name', label: 'ФИО или наименование должника', legacyKey: 'debtor' },
    { key: 'client_inn', row: 'client', label: 'ИНН должника', mask: 'companyInn' },
    { key: 'birth_date', row: 'client', label: 'Дата рождения должника', type: 'date', optional: false },
    { key: 'claimant', label: 'Взыскатель', legacyKey: 'recipient' },
  ] },
  { title: 'Исполнение и задолженность', fields: [
    { key: 'enforcement_subject', label: 'Предмет исполнения', type: 'select', options: subjectOptions },
    { key: 'enforcement_amount', row: 'collection', label: 'Сумма обращения взыскания', directLabel: 'Сумма долга', type: 'decimal', legacyKey: 'amount' },
    { key: 'remaining_amount', row: 'collection', label: 'Остаток от суммы обращения взыскания', type: 'decimal' },
    { key: 'principal_debt', row: 'debt', label: 'Основной долг', type: 'decimal' },
    { key: 'enforcement_fee', row: 'debt', label: 'Исполнительный сбор', type: 'decimal' },
  ] },
  { title: 'Получатель и банковские реквизиты', fields: [
    { key: 'recipient_bank', row: 'bank', label: 'Банк получателя' },
    { key: 'bank_bik', mask: 'bik', row: 'bank', label: 'БИК' },
    { key: 'recipient_name', label: 'Наименование получателя' },
    { key: 'recipient_bank_account', mask: 'account', label: 'Номер счета банка получателя' },
    { key: 'recipient_inn', mask: 'taxId', row: 'tax', label: 'ИНН получателя' },
    { key: 'recipient_kpp', mask: 'kpp', row: 'tax', label: 'КПП получателя' },
    { key: 'settlement_account', mask: 'account', label: 'Расчетный счет' },
  ] },
  { title: 'Реквизиты платежа', fields: [
    { key: 'osp_payment_name', label: 'Наименование ОСП для платежей' },
    { key: 'okato_oktmo', mask: 'territory', label: 'Код ОКАТО/ОКТМО' },
    { key: 'uin', mask: 'uin', row: 'payment-codes', label: 'УИН' },
    { key: 'kbk', mask: 'kbk', row: 'payment-codes', label: 'КБК' },
  ] },
];

export const accountNumber = { key: 'account_number', label: 'Номер счёта должника', mask: 'account' };
export const accountFields = [accountNumber];

export function prepareAccount(fields = []) {
  return accountFields.map(definition =>
    prepareField(definition, fields.find(field => field.key === definition.key)));
}

function formValue(value, type) {
  if (value == null) return null;
  const text = String(value);
  if (type === 'date') {
    const match = text.match(/^(\d{2})[./-](\d{2})[./-](\d{4})$/);
    if (match) return `${match[3]}-${match[2]}-${match[1]}`;
  }
  if (type === 'decimal') {
    const decimal = text.replace(/\s*(?:руб\S*|р\.|₽)$/iu, '').replace(/\s/g, '').replace(',', '.');
    return /^\d+$/.test(decimal) ? `${decimal}.00` : decimal;
  }
  return text;
}

export function prepareField(definition, extracted) {
  const { key, label, type = 'string' } = definition;
  let value = formValue(extracted?.value, type);
  if (key === 'account_number' && value) value = value.replace(/\s/g, '');
  // Keep unmatched OCR wording as evidence. Only catalogue values can be confirmed.
  if (type === 'select' && value) {
    const normalize = text => text.trim().replace(/\s+/g, ' ').toLocaleLowerCase('ru');
    const option = definition.options.find(item => normalize(item.label) === normalize(value));
    if (!option) return { ...extracted, key, label, type, value: null, extracted_value: value, verified: false };
    value = option.value;
  }
  return {
    status: 'not_found', regions: [], confidence: null, verified: false, ...extracted,
    key, label, type, optional: definition.optional, mask: definition.mask, value, extracted_value: extracted?.extracted_value ?? value,
  };
}

// Symbol properties survive React state spreads but stay out of JSON downloads.
const recognitionKey = Symbol('recognition');
export function recognitionSnapshot(row) {
  const snapshot = row[recognitionKey];
  if (!snapshot) return undefined;
  const fields = Object.fromEntries(row.fields.map(({ key }) => [key, snapshot.fields[key] ?? null]));
  return { fields, accounts: snapshot.accounts };
}

const alternateField = Symbol('alternateDebtorField');

function identityField(type) {
  return type === 'company' ? 'client_inn' : 'birth_date';
}

export function switchDebtorType(row, type) {
  if (row.debtor_type === type) return row;
  const oldKey = identityField(row.debtor_type);
  return {
    ...row, debtor_type: type,
    [alternateField]: row.fields.find(field => field.key === oldKey),
    fields: row.fields.map(field => field.key === oldKey ? row[alternateField] : field),
  };
}

function dateIsOptional(fields) {
  const number = fields?.find(field => field.key === 'proceeding_number')?.value;
  return /С\s*Д\s*$/iu.test(number ?? '');
}

export function updateReviewField(row, key, change) {
  const fields = row.fields.map(field => field.key === key ? change(field) : field);
  if (key === 'proceeding_number') {
    const date = fields.findIndex(field => field.key === 'proceeding_date');
    if (date >= 0) fields[date] = { ...fields[date], optional: dateIsOptional(fields) };
  }
  return { ...row, fields };
}

export function sectionsFor(document) {
  const direct = document.mode === 1;
  const directKeys = new Set(document.direct_fields);
  return reviewSections.map(section => ({
    ...section,
    fields: section.fields.filter(field => {
      if (field.key === 'client_inn' || field.key === 'birth_date') {
        return field.key === identityField(document.debtor_type);
      }
      return direct ? directKeys.has(field.key) : !field.directOnly;
    }).map(field => {
      if (field.key === 'proceeding_date') return { ...field, optional: dateIsOptional(document.fields) };
      return direct && field.directLabel ? { ...field, label: field.directLabel } : field;
    }),
  })).filter(section => section.fields.length);
}

export function prepareReview(result) {
  if (result.status !== 'processed') return result;
  const extracted = new Map(result.fields.map(field => [field.key, field]));
  const name = extracted.get('client_full_name')?.value ?? extracted.get('debtor')?.value ?? '';
  const company = /^(?:ООО|ПАО|ОАО|ЗАО|АО|НКО|ФГУП|МУП|ГУП|Общество с ограниченной ответственностью)(?=\s|«|"|$)/iu;
  const debtor_type = result.debtor_type ?? (company.test(name.trim()) ? 'company' : 'person');
  const other = debtor_type === 'company' ? 'person' : 'company';
  const alternate = debtor_type && sectionsFor({ ...result, debtor_type: other })
    .flatMap(section => section.fields).find(field => field.key === identityField(other));
  const prepared = {
    ...result, debtor_type,
    [alternateField]: alternate && prepareField(alternate, extracted.get(alternate.key)),
    fields: sectionsFor({ ...result, debtor_type }).flatMap(section => section.fields.map(definition => {
      const legacy = extracted.get(definition.legacyKey);
      const fallback = !definition.acceptLegacy || definition.acceptLegacy(legacy?.value) ? legacy : undefined;
      return prepareField(definition, extracted.get(definition.key) ?? fallback);
    })),
    accounts: result.accounts.map(account => ({
      ...account,
      fields: prepareAccount(account.fields),
    })),
  };
  // Capture the first form values before directory substitution or manual edits.
  if (!result.person_id) {
    const initial = [...prepared.fields, prepared[alternateField]].filter(Boolean);
    prepared[recognitionKey] = {
      fields: Object.fromEntries(initial.map(field => [field.key, field.extracted_value ?? null])),
      accounts: prepared.accounts.map(account => account.fields[0]?.value).filter(Boolean),
    };
  }
  return prepared;
}

export function formField(fields, definition) {
  return fields.find(field => field.key === definition.key);
}

const numeric = (format, description, pattern) => ({
  format, description, hint: description, inputMode: 'numeric', matches: value => pattern.test(value),
});

export function todayMoscow() {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Moscow' }).format(new Date());
}

export function parseIncomingPair(value) {
  const match = value.trim().match(/^(\S+)\s+(?:от\s*)?(\d{2})\.(\d{2})\.(\d{4})$/iu);
  if (!match) return null;
  const [, number, day, month, year] = match;
  const date = [year, month, day].join('-');
  return masks.date.matches(date) ? { number, date } : null;
}

const masks = {
  incomingNumber: { format: 'Например, 10-345678', description: 'Свободный формат без пробелов. Сохраняйте ведущие нули.',
    hint: 'Введите номер без пробелов', matches: value => /^\S+$/u.test(value) },
  incomingDate: { format: 'ДД.ММ.ГГГГ', description: 'Сегодня или ранее по московскому времени.',
    hint: 'Укажите дату не позднее сегодняшней', matches: value => masks.date.matches(value) && value <= todayMoscow() },
  osp: numeric('00000', '5 цифр', /^[0-9]{5}$/),
  account: numeric('20 цифр', 'Номер счёта из 20 цифр', /^\d{20}$/),
  bik: numeric('9 цифр', 'БИК из 9 цифр', /^\d{9}$/),
  companyInn: numeric('10 цифр', 'ИНН организации из 10 цифр', /^\d{10}$/),
  taxId: numeric('10 или 12 цифр', 'ИНН из 10 или 12 цифр', /^(?:\d{10}|\d{12})$/),
  kpp: { ...numeric('9 знаков', '4 цифры, затем 2 знака из цифр или заглавных латинских букв, затем 3 цифры', /^\d{4}[A-Z0-9]{2}\d{3}$/), inputMode: 'text' },
  territory: numeric('8 или 11 цифр', 'Код из 8 или 11 цифр', /^(?:\d{8}|\d{11})$/),
  uin: numeric('20 или 25 цифр либо 0', 'УИН из 20 или 25 цифр либо 0', /^(?:0|\d{20}|\d{25})$/),
  kbk: numeric('20 цифр либо 0', 'КБК из 20 цифр либо 0', /^(?:0|\d{20})$/),
  decimal: { format: '9 000,00', description: 'Введите 9000 для целых рублей или 9000,5 для суммы с копейками. Допустима и точка. После выхода из поля получится 9 000,00 или 9 000,50. В JSON — 9000.00 или 9000.50.', hint: 'Введите рубли и две цифры копеек', matches: value => /^\d+\.\d{2}$/.test(value) },
  date: { format: 'ДД.ММ.ГГГГ', description: 'Корректная календарная дата. В JSON: ГГГГ-ММ-ДД.', hint: 'Введите корректную дату', matches: value => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000')) return false;
    const date = new Date(value);
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
  } },
};

export function getFieldMask(field) {
  const definition = reviewSections.flatMap(section => section.fields).find(item => item.key === field.key);
  return masks[field.mask ?? definition?.mask ?? field.type];
}

export function editField(field, value) {
  const mask = getFieldMask(field);
  if (field.key === 'incoming_number') value = value.trim();
  if (mask?.inputMode === 'numeric') value = value.replace(/\s/g, '');
  const normalized = String(value ?? '').trim();
  const validChoice = field.type !== 'select' || subjectOptions.some(option => option.value === value);
  return {
    ...field, value, status: 'corrected',
    verified: normalized !== '' && validChoice && (!mask || mask.matches(normalized)),
  };
}

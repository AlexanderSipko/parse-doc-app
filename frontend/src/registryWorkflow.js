export const columns = [
  {
    id: 'transfer', grant: 'enter', title: 'Внесение в приложение', statuses: ['verified'],
    hint: 'Перенесите реквизиты в приложение и отметьте внесение.',
  },
  {
    id: 'control', grant: 'check', title: 'Второй контроль', statuses: ['entered', 'returned'],
    hint: 'Сверьте реквизиты с приложением. Если они совпадают, передайте документ в печать.',
  },
  {
    id: 'letters', grant: 'print', title: 'Печать', statuses: ['checked'],
    hint: 'В карточке можно изменить тип отдельного письма. Общий ZIP включает всю колонку, включая скрытые поиском документы.',
  },
  {
    id: 'history', grant: 'history', title: 'История', statuses: ['printed'],
    hint: 'Здесь остаются документы с отметкой о печати.',
  },
];

export const statuses = {
  verified: 'Ожидает внесения',
  entered: 'Внесён в приложение',
  checked: 'Готов к печати',
  returned: 'На исправлении',
  printed: 'Напечатано',
};

export const nextActions = {
  verified: { action: 'enter', grant: 'enter', label: 'Внесено в приложение' },
  entered: { action: 'check', grant: 'check', label: 'Сверено · передать в печать' },
  checked: { action: 'print', grant: 'print', label: 'Письмо напечатано' },
};

export const previousActions = {
  verified: { action: 'back_to_verification', grant: 'enter', label: 'Вернуть на верификацию' },
  entered: { action: 'back_to_transfer', grant: 'check', label: 'Вернуть во внесение' },
  checked: { action: 'back_to_control', grant: 'print', label: 'Вернуть на второй контроль' },
  printed: { action: 'back_to_print', grant: 'print', label: 'Вернуть в печать' },
};

export function valueOf(document, key) {
  return document.fields.find(field => field.key === key)?.value || '';
}

export function previousAction(document) {
  if (document.mode === 1 && document.status === 'checked') {
    return { ...previousActions.checked, label: 'Вернуть на исправление' };
  }
  return previousActions[document.status];
}


// Keep calendar dates independent of the browser's time zone.
export function registryDate(value) {
  return (value || '').replace(/^(\d{4})-(\d{2})-(\d{2})$/, '$3.$2.$1');
}

export function matchesIncoming(document, number, date) {
  return (!number || valueOf(document, 'incoming_number').toLocaleLowerCase('ru').includes(number))
    && (!date || registryDate(valueOf(document, 'incoming_date')).includes(date));
}

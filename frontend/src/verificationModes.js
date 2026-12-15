// Numeric IDs are stable in the API and in previously saved documents.
export const verificationModes = [
  { id: 1, grant: 'verify1', title: 'Верификация на печать', hint: 'После проверки документ сразу попадает в очередь печати.' },
  { id: 2, grant: 'verify', title: 'Верификация для ввода в систему', hint: 'Перед печатью сотрудники вносят данные и проводят второй контроль.' },
];

export const modeTitle = id => verificationModes.find(mode => mode.id === id)?.title ?? 'Верификация';

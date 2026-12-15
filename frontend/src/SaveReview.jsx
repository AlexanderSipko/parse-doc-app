import { useState } from 'react';
import { ospCode, ospChange } from './osp.js';
import { Database } from 'lucide-react';
import { saveWithIncomingNumber } from './incomingNumber.js';
import { saveReview } from './registryApi.js';
import { formField, getFieldMask, sectionsFor } from './reviewSchema.js';

const valueOf = field => String(field?.value ?? '').trim();

function validationMessages(document) {
  const messages = [];
  for (const section of sectionsFor(document)) {
    for (const definition of section.fields) {
      const field = formField(document.fields, definition);
      const value = valueOf(field);
      const mask = getFieldMask(definition);
      if (!value && definition.optional) continue;
      if (!value) messages.push(`${definition.label}: заполните поле.`);
      else if (definition.options && !definition.options.some(option => option.value === value)) {
        messages.push(`${definition.label}: выберите значение из списка.`);
      } else if (mask && !mask.matches(value)) {
        messages.push(`${definition.label}: ${mask.hint}.`);
      } else if (!field.verified) {
        messages.push(`${definition.label}: значение не отмечено как корректное.`);
      }
    }
  }
  if (!document.accounts.length) messages.push('Добавьте хотя бы один банковский счёт.');
  document.accounts.forEach((account, index) => {
    for (const field of account.fields) {
      const prefix = 'Счёт ' + (index + 1) + ' · ' + field.label;
      const mask = getFieldMask(field);
      if (!valueOf(field)) messages.push(prefix + ' — заполните поле.');
      else if (mask && !mask.matches(valueOf(field))) messages.push(prefix + ' — ' + mask.hint + '.');
      else if (!field.verified) messages.push(prefix + ' — подтвердите значение.');
    }
  });
  return messages;
}

export default function SaveReview({ document, onSaved }) {
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  const problems = validationMessages(document);
  if (document.ospLookup?.code !== ospCode(document) && /^\d{5}$/.test(ospCode(document))) {
    problems.push('Дождитесь проверки кода ОСП или повторите поиск.');
  }

  async function save() {
    if (pending || problems.length) return;
    if (document.legacySource && !window.confirm('Вы сверили номер, дату и должника? При сохранении отпечаток выбранного файла будет привязан к этой записи.')) return;
    const change = ospChange(document);
    if (change && !window.confirm(change.message)) return;
    setPending(true);
    setMessage('');
    try {
      // Resolve the correct debtor again if a correction changed the type or INN.
      const result = await saveWithIncomingNumber(document,
        draft => saveReview(draft, null, change?.revision), message => window.confirm(message));
      if (result) onSaved(result.saved, result.draft);
      else setMessage('Сохранение отменено. Проверьте входящий номер СЭД в начале формы.');
    } catch (error) {
      setMessage(error.message);
    } finally {
      setPending(false);
    }
  }

  return <section className="save-review">
    {problems.length > 0 && <ul>{problems.map(problem => <li key={problem}>{problem}</li>)}</ul>}
    {problems.length === 0 && <p>Обязательные поля заполнены, данные проверены.</p>}
    <button type="button" className="primary" disabled={pending || problems.length > 0} onClick={save}>
      <Database size={15} />{pending ? 'Сохраняем…' : 'Сохранить в реестр'}
    </button>
    {message && <p role="alert">{message}</p>}
  </section>;
}

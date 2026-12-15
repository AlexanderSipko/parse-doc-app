import { useState } from 'react';
import { Database } from 'lucide-react';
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

  async function save() {
    if (pending || problems.length) return;
    setPending(true);
    setMessage('');
    try {
      // Resolve the correct debtor again if a correction changed the type or INN.
      const saved = await saveReview(document, null);
      onSaved(saved, document);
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

import React, { useEffect, useState } from 'react';
import { ScanLine } from 'lucide-react';
import { readOcr, resetOcr, saveOcr } from './accessApi.js';

const profiles = {
  auto: ['Автоматический', 'Выбирает обработку по размеру и контрасту каждой страницы.'],
  standard: ['Стандартный', 'Для чётких сканов. На первом проходе только масштабирование и перевод в оттенки серого.'],
  enhanced: ['Усиленный', 'Для мелкого и бледного текста. Использует выбранные фильтры.'],
  maximum: ['Максимальный', 'Если повтор включён, запускает второй проход с бинаризацией независимо от порога.'],
};
const filters = {
  contrast: 'Автоконтраст', denoise: 'Подавление шума',
  deskew: 'Выравнивание наклона', sharpen: 'Повышение резкости', retry: 'Повторное распознавание',
};

export default function OcrSettings() {
  const [values, setValues] = useState(null);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    readOcr().then(setValues).catch(err => setError(err.message));
  }, []);

  function change(key, value) {
    setValues(old => ({ ...old, [key]: value }));
    setMessage('Есть несохранённые изменения');
    setError('');
  }

  async function apply(reset) {
    if (reset && !window.confirm('Восстановить настройки распознавания для всех сотрудников?')) return;
    setPending(true);
    setError('');
    try {
      setValues(await (reset ? resetOcr() : saveOcr(values)));
      setMessage('Сохранено. Настройки действуют со следующего пакета.');
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(false);
    }
  }

  return <details className="profile-card ocr-settings">
    <summary><ScanLine size={17} /> Настройки распознавания · {values ? profiles[values.profile][0] : 'OCR'} · Русский</summary>
    {error && <p role="alert">{error}</p>}
    {values && <fieldset disabled={pending}>
      <p>Для всех сотрудников. Обработка выполняется локально на CPU. Страницы PDF с текстовым слоем читаются напрямую.</p>
      <div className="ocr-profiles">{Object.entries(profiles).map(([id, [name, hint]]) =>
        <label key={id}><input type="radio" name="ocr-profile" checked={values.profile === id}
          onChange={() => change('profile', id)} /> {name}<small>{hint}</small></label>
      )}</div>
      <div className="ocr-options">
        <label>Увеличение до <select value={values.enlargement}
          onChange={event => change('enlargement', Number(event.target.value))}>
          {[1, 2, 3, 4].map(n => <option key={n} value={n}>×{n}</option>)}
        </select></label>
        {Object.entries(filters).map(([key, title]) =>
          <label key={key}><input type="checkbox" checked={values[key]}
            onChange={event => change(key, event.target.checked)} /> {title}</label>)}
        <label>Порог повторного OCR · {values.threshold}%
          <input type="range" min="1" max="100" value={values.threshold}
            disabled={!values.retry || values.profile === 'maximum'}
            onChange={event => change('threshold', Number(event.target.value))} />
        </label>
      </div>
      <p>Если средняя оценка страницы или оценка числа из трёх и более цифр с 6 или 8 ниже порога, возможен второй проход. Оценки отдельных полей могут остаться ниже порога.</p>
      <div className="ocr-options">
        <button type="button" className="primary" onClick={() => apply(false)}>Сохранить настройки</button>
        <button type="button" className="subtle" onClick={() => apply(true)}>Восстановить по умолчанию</button>
        <span role="status">{message}</span>
      </div>
    </fieldset>}
  </details>;
}

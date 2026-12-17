import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { FileText, RotateCcw, RotateCw, Search, ZoomIn, ZoomOut } from 'lucide-react';
import { VIEWER_ZOOM } from './config.js';
import DocumentLens from './DocumentLens.jsx';
import PageText from './PageText.jsx';

export default function DocumentViewer({ busy, onCorrect, current, source, active, selection, showMarkup, setShowMarkup, visible }) {
  const [magnify, setMagnify] = useState(false);
  const [zoom, setZoom] = useState(VIEWER_ZOOM.initial);
  const [preview, setPreview] = useState(null);
  // Preview only the difference from the rotation already applied by OCR.
  const [angles, setAngles] = useState({});
  const version = current?.attempt_id ?? current?.document_id;
  const sheetKey = page => version + '-' + page.sheet;
  const angle = page => angles[sheetKey(page)] ?? current.layouts?.[page.sheet]?.rotation ?? 0;
  const pages = current?.pages ?? [];

  useEffect(() => {
    const url = source ? URL.createObjectURL(source) : null;
    setPreview(url);
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [source]);

  // Scroll only the document panel, using the rendered box after zoom and layout.
  const viewerPages = useRef(null);
  const drag = useRef(null);

  function startPan(event) {
    // Leave text selection, sheet controls and native touch scrolling alone.
    if (event.pointerType !== 'mouse' || event.button !== 0 || !event.target.closest('.page-frame')) return;
    const viewer = event.currentTarget;
    event.preventDefault();
    viewer.setPointerCapture(event.pointerId);
    drag.current = {
      id: event.pointerId, x: event.clientX, y: event.clientY,
      left: viewer.scrollLeft, top: viewer.scrollTop,
    };
    viewer.classList.add('panning');
  }

  function movePan(event) {
    const start = drag.current;
    if (start?.id !== event.pointerId) return;
    if (!(event.buttons & 1)) return stopPan(event);
    event.currentTarget.scrollTo({
      left: start.left + start.x - event.clientX,
      top: start.top + start.y - event.clientY,
      behavior: 'instant',
    });
  }

  function stopPan(event) {
    if (drag.current?.id !== event.pointerId) return;
    drag.current = null;
    const viewer = event.currentTarget;
    viewer.classList.remove('panning');
    if (viewer.hasPointerCapture(event.pointerId)) viewer.releasePointerCapture(event.pointerId);
  }

  useEffect(() => {
    const viewer = viewerPages.current;
    const region = viewer?.querySelector('.fieldbox.on');
    if (!visible || !region) return;

    const viewport = viewer.getBoundingClientRect();
    const box = region.getBoundingClientRect();
    if (box.top >= viewport.top && box.bottom <= viewport.bottom &&
        box.left >= viewport.left && box.right <= viewport.right) return;

    viewer.scrollTo({
      left: viewer.scrollLeft + box.left - viewport.left - (viewer.clientWidth - box.width) / 2,
      top: viewer.scrollTop + box.top - viewport.top - (viewer.clientHeight - box.height) / 2,
      behavior: 'smooth',
    });
  }, [active, selection, showMarkup, visible, version]);

  const accounts = current?.accounts ?? [];
  const fields = [
    ...(current?.fields ?? []),
    ...accounts.flatMap((account, index) => account.fields.map(field => ({
      ...field, key: `${field.key}-${index}`,
    }))),
  ];
  const regions = showMarkup ? fields.find(field => field.key === active)?.regions ?? [] : [];

  // Keep the same point of the visible sheet in view while magnifying it.
  const anchor = useRef(null);
  function changeZoom(next) {
    const value = Math.max(VIEWER_ZOOM.min, Math.min(VIEWER_ZOOM.max, Math.round(next * 100) / 100));
    if (value === zoom) return;
    const viewer = viewerPages.current;
    if (viewer) {
      const area = viewer.getBoundingClientRect();
      const x = area.left + viewer.clientWidth / 2;
      const y = area.top + viewer.clientHeight / 2;
      for (const frame of viewer.querySelectorAll('.page-frame')) {
        const box = frame.getBoundingClientRect();
        if (box.top > y || box.bottom < y) continue;
        anchor.current = { frame, x, y, fx: (x - box.left) / box.width, fy: (y - box.top) / box.height };
        break;
      }
    }
    setZoom(value);
  }

  useLayoutEffect(() => {
    const point = anchor.current;
    if (!point) return;
    anchor.current = null;
    const box = point.frame.getBoundingClientRect();
    viewerPages.current?.scrollBy(box.left + point.fx * box.width - point.x,
      box.top + point.fy * box.height - point.y);
  }, [zoom]);

  return <section className="viewer">
    <div className="toolbar">
      <div><b>Оригинал документа</b><span>{current?.filename || 'Здесь появится предпросмотр'}</span></div>
      <div className="zoom">
        <button type="button" className="lens-toggle" aria-pressed={magnify} disabled={!pages.length}
          title="Локальное увеличение фрагмента" onClick={() => setMagnify(value => !value)}>
          <Search size={16} /> Лупа
        </button>
        <button type="button" className="markup-toggle" aria-pressed={showMarkup}
          onClick={() => setShowMarkup(value => !value)}>
          Подсветка: {showMarkup ? 'вкл.' : 'выкл.'}
        </button>
        <button type="button" disabled={zoom <= VIEWER_ZOOM.min} aria-label="Уменьшить" onClick={() => changeZoom(zoom - VIEWER_ZOOM.step)}><ZoomOut /></button>
        <input type="range" min={VIEWER_ZOOM.min * 100} max={VIEWER_ZOOM.max * 100}
          step={VIEWER_ZOOM.step * 100} value={Math.round(zoom * 100)} aria-label="Масштаб документа в процентах"
          onChange={event => changeZoom(Number(event.target.value) / 100)} />
        <span>{Math.round(zoom * 100)}%</span>
        <button type="button" disabled={zoom >= VIEWER_ZOOM.max} aria-label="Увеличить" onClick={() => changeZoom(zoom + VIEWER_ZOOM.step)}><ZoomIn /></button>
        <button type="button" className="reset-zoom" title="Сбросить масштаб до 100%"
          aria-label="Сбросить масштаб до 100%" onClick={() => changeZoom(1)}>100%</button>
      </div>
    </div>
    {!current ? <div className="empty">
      <FileText size={38} />
      <b>Документ появится здесь</b>
      <span>Выберите файлы слева и запустите распознавание</span>
    </div> : <div className="pages" ref={viewerPages}
      onPointerDown={startPan} onPointerMove={movePan} onPointerUp={stopPan}
      onPointerCancel={stopPan} onLostPointerCapture={stopPan}>
      {pages.map(page => <div className="page" key={page.page}>
        <div className="page-tools">
          <span className="page-label" title={page.source}>Стр. {page.page}
            {page.sheet !== page.page || page.part > 1 || current.layouts?.[page.sheet]?.split && current.layouts[page.sheet].split !== 'none'
              ? ' · лист ' + page.sheet + ', часть ' + page.part : ''}
          </span>
        {onCorrect && page.part === 1 && <SheetControls key={version + '-' + page.sheet}
          rotation={angle(page)} rotate={value => setAngles(old => ({ ...old, [sheetKey(page)]: value }))}
          sheet={page.sheet} layout={current.layouts?.[page.sheet]} busy={busy} onCorrect={onCorrect} />}
        <PageText key={version} page={page} />
        </div>
        <RotatedPage page={page} zoom={zoom} degrees={angle(page) - (current.layouts?.[page.sheet]?.rotation ?? 0)}>
          <img draggable={false} src={page.preview_data || preview} alt="Страница документа" />
          {regions.filter(region => region.page === page.page).map(({ bbox }, index) => (
            <span key={index} className="fieldbox on" style={{
              left: `${bbox.x * 100}%`, top: `${bbox.y * 100}%`,
              width: `${bbox.width * 100}%`, height: `${bbox.height * 100}%`,
            }} />
          ))}
        </RotatedPage>
      </div>)}
    </div>}
    {visible && magnify && pages.length > 0 && <DocumentLens key={version} viewer={viewerPages}
      onClose={() => setMagnify(false)} />}
    <footer><span><i /> Область выбранного поля</span><span>{magnify ? 'Двигайте лупу мышью, меняйте размер за правый нижний угол.' : 'Зажмите левую кнопку мыши и двигайте документ'}</span></footer>
  </section>;
}

function RotatedPage({ page, zoom, degrees, children }) {
  const sideways = degrees % 180 !== 0;
  const ratio = page.width / page.height;
  return <div className="page-frame" data-rotation={degrees} style={{
    width: `${zoom * 100}%`, aspectRatio: sideways ? 1 / ratio : ratio,
  }}>
    <div className="image-wrap" style={{
      width: `${sideways ? ratio * 100 : 100}%`,
      transform: `translate(-50%, -50%) rotate(${degrees}deg)`,
    }}>{children}</div>
  </div>;
}

function SheetControls({ sheet, layout, busy, onCorrect, rotation, rotate }) {
  const [split, setSplit] = useState(layout?.split ?? 'none');
  return <div className="sheet-controls">
    <button type="button" disabled={busy} title="Повернуть влево" aria-label="Повернуть влево на 90°" onClick={() => rotate((rotation + 270) % 360)}><RotateCcw size={15} /></button>
    <button type="button" disabled={busy} title="Повернуть вправо" aria-label="Повернуть вправо на 90°" onClick={() => rotate((rotation + 90) % 360)}><RotateCw size={15} /></button>
    <span title="Поворот листа">{rotation}°</span>
    <select aria-label="Страниц на листе после поворота" value={split} disabled={busy} onChange={event => setSplit(event.target.value)}>
      <option value="none">1 страница</option>
      <option value="vertical">2 рядом</option>
      <option value="horizontal">2 друг под другом</option>
    </select>
    <button type="button" disabled={busy} onClick={() => onCorrect(sheet, { rotation, split })}>
      {busy ? 'Распознаём…' : 'Применить и распознать'}
    </button>
  </div>;
}

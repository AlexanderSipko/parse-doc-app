import { useLayoutEffect, useRef, useState } from 'react';
import { GripHorizontal, X } from 'lucide-react';
import { lensAxis, lensImage, resizeLens } from './lensGeometry.js';
import './documentLens.css';

export default function DocumentLens({ viewer, onClose }) {
  const [factor, setFactor] = useState(2);
  const lens = useRef(null);
  const canvas = useRef(null);
  const size = useRef({ width: 440, height: 156 });
  const point = useRef(null);
  const drag = useRef(null);
  const redraw = useRef(null);

  useLayoutEffect(() => {
    const area = viewer.current;
    const frame = lens.current;
    const glass = canvas.current;
    let animation;
    function draw() {
      const viewport = area.getBoundingClientRect();
      const bounds = frame.offsetParent?.getBoundingClientRect();
      if (!bounds || !area.clientWidth || !area.clientHeight) return;
      const right = viewport.left + area.clientWidth;
      const bottom = viewport.top + area.clientHeight;
      const width = Math.min(size.current.width, area.clientWidth - 8);
      const height = Math.min(size.current.height, area.clientHeight - 76);
      if (width < 1 || height < 1) return;
      const images = Array.from(area.querySelectorAll('.page-frame img'), image =>
        ({ image, box: image.getBoundingClientRect() })).filter(({ box }) =>
        box.bottom > viewport.top && box.top < bottom && box.right > viewport.left && box.left < right);
      if (!point.current && images.length) {
        const { box } = images[0];
        point.current = {
          x: (Math.max(viewport.left, box.left) + Math.min(right, box.right)) / 2 - viewport.left,
          y: (Math.max(viewport.top, box.top) + Math.min(bottom, box.bottom)) / 2 - viewport.top,
        };
      }
      const pos = point.current ?? { x: area.clientWidth / 2, y: area.clientHeight / 2 };
      const x = lensAxis(viewport.left + pos.x, viewport.left + 3, right - 3, width, factor);
      const y = lensAxis(viewport.top + pos.y, viewport.top + 3, bottom - 3, height, factor);
      frame.style.left = x.centre - width / 2 - bounds.left + 'px';
      frame.style.top = y.centre - height / 2 - bounds.top + 'px';
      frame.style.width = width + 'px';
      frame.style.height = height + 'px';
      frame.classList.toggle('controls-below', y.centre - height / 2 < viewport.top + 38);
      const scale = window.devicePixelRatio || 1;
      if (glass.width !== Math.round(width * scale)) glass.width = Math.round(width * scale);
      if (glass.height !== Math.round(height * scale)) glass.height = Math.round(height * scale);
      const ctx = glass.getContext('2d');
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      ctx.clearRect(0, 0, width, height);
      for (const { image, box } of images) {
        if (!image.naturalWidth) continue;
        const degrees = Number(image.closest('.page-frame').dataset.rotation);
        const target = lensImage(box, degrees, x.sample, y.sample, factor);
        ctx.save();
        ctx.translate(width / 2 + target.x, height / 2 + target.y);
        ctx.rotate(target.angle);
        ctx.drawImage(image, -target.width / 2, -target.height / 2, target.width, target.height);
        ctx.restore();
      }
    }
    function schedule() {
      cancelAnimationFrame(animation);
      animation = requestAnimationFrame(draw);
    }
    redraw.current = schedule;
    const resize = new ResizeObserver(schedule);
    resize.observe(area);
    area.querySelectorAll('.page').forEach(page => resize.observe(page));
    const changes = new MutationObserver(schedule);
    changes.observe(area, { subtree: true, attributes: true, attributeFilter: ['style', 'data-rotation'], childList: true });
    area.addEventListener('scroll', schedule);
    area.addEventListener('load', schedule, true);
    function scroll(event) {
      event.preventDefault();
      area.scrollBy(event.deltaX, event.deltaY);
    }
    frame.addEventListener('wheel', scroll, { passive: false });
    draw();
    return () => {
      cancelAnimationFrame(animation);
      resize.disconnect();
      changes.disconnect();
      area.removeEventListener('scroll', schedule);
      area.removeEventListener('load', schedule, true);
      frame.removeEventListener('wheel', scroll);
    };
  }, [factor, viewer]);

  function move(x, y) {
    const area = viewer.current;
    point.current = { x: Math.max(0, Math.min(x, area.clientWidth)), y: Math.max(0, Math.min(y, area.clientHeight)) };
    redraw.current();
  }

  return <div ref={lens} className="document-lens" onKeyDown={e => { if (e.key === 'Escape') onClose(); }}
    onPointerDown={e => {
      if (e.button !== 0 || e.target.closest('button')) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      const start = { id: e.pointerId, x: e.clientX, y: e.clientY };
      if (e.target.closest('.lens-resize')) {
        const rect = lens.current.getBoundingClientRect();
        const area = viewer.current.getBoundingClientRect();
        start.resize = { left: rect.left - area.left, top: rect.top - area.top,
          width: rect.width, height: rect.height };
      }
      drag.current = start;
    }}
    onPointerMove={e => {
      const start = drag.current;
      if (start?.id !== e.pointerId || !point.current) return;
      if (start.resize) {
        const next = resizeLens(start.resize, e.clientX - start.x, e.clientY - start.y, viewer.current);
        size.current = { width: next.width, height: next.height };
        move(next.x, next.y);
        return;
      }
      move(point.current.x + e.clientX - start.x, point.current.y + e.clientY - start.y);
      start.x = e.clientX;
      start.y = e.clientY;
    }}
    onLostPointerCapture={() => { drag.current = null; }}>
    <div className="lens-controls">
      <GripHorizontal size={17} />
      {[2, 3, 4].map(value => <button key={value} type="button" aria-pressed={factor === value}
        onClick={() => setFactor(value)}>×{value}</button>)}
      <button type="button" aria-label="Закрыть лупу" onClick={onClose}><X size={15} /></button>
    </div>
    <canvas ref={canvas} tabIndex={0} aria-label="Лупа. Перетащите мышью или перемещайте стрелками"
      onKeyDown={e => {
        const delta = {ArrowUp: [0,-1], ArrowDown: [0,1], ArrowLeft: [-1,0], ArrowRight: [1,0]}[e.key];
        if (!delta || !point.current) return;
        e.preventDefault();
        const step = e.shiftKey ? 40 : 10;
        move(point.current.x + delta[0] * step, point.current.y + delta[1] * step);
      }} />
    <span className="lens-resize" title="Потяните за угол, чтобы изменить размер лупы" />
  </div>;
}

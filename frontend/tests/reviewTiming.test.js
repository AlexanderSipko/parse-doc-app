import test from 'node:test';
import assert from 'node:assert/strict';
import { reviewClock, trackVisibility } from '../src/reviewTiming.js';

test('После поворота и смены вкладки продолжается та же проверка без учёта ожидания', t => {
  let now = 0;
  t.mock.method(performance, 'now', () => now);
  const events = [];
  const page = new EventTarget();
  const clock = reviewClock({ document_id: 'doc', mode: 1, operation_id: 'op' }, e => events.push(e));
  const stop = trackVisibility(clock, page);
  now = 1500;
  stop();
  now += 8000;
  const detach = trackVisibility(clock, page);
  now += 200;
  page.hidden = true;
  page.dispatchEvent(new Event('visibilitychange'));
  now += 5000;
  page.hidden = false;
  page.dispatchEvent(new Event('visibilitychange'));
  now += 300;
  assert.deepEqual(clock.snapshot(), { operation_id: 'op', visible_ms: 2000 });
  clock.finish();
  detach();
  assert.deepEqual(events.map(e => e.action),
    ['review_start', 'review_pause', 'review_resume', 'review_pause', 'review_resume']);
});

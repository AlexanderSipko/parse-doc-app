// Random UUIDs also work on the local network without HTTPS.
function newId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return Array.from(bytes, (b, i) =>
    ([4, 6, 8, 10].includes(i) ? '-' : '') + b.toString(16).padStart(2, '0')).join('');
}

// Each document in a batch owns its clock. A retry reuses it, a correction starts a new one.
export function reviewClock({ document_id, mode, operation_id }, send, operation = operation_id) {
  const id = operation || newId();
  let started = false;
  let finished = false;
  let visibleSince = null;
  let elapsed = 0;
  function snapshot() {
    const current = visibleSince === null ? 0 : performance.now() - visibleSince;
    return { operation_id: id, visible_ms: Math.round(elapsed + current) };
  }
  function log(action) {
    send({ document_id, mode, action, ...snapshot() });
  }
  return {
    resume() {
      if (finished || visibleSince !== null) return;
      visibleSince = performance.now();
      log(started ? 'review_resume' : 'review_start');
      started = true;
    },
    pause() {
      if (finished || visibleSince === null) return;
      elapsed += performance.now() - visibleSince;
      visibleSince = null;
      log('review_pause');
    },
    finish() { finished = true; },
    snapshot,
  };
}

export function trackVisibility(clock, page) {
  const update = () => page.hidden ? clock.pause() : clock.resume();
  update();
  page.addEventListener('visibilitychange', update);
  return () => {
    page.removeEventListener('visibilitychange', update);
    clock.pause();
  };
}

// The image rectangle is already rotated by the browser. Draw around its centre.
export function lensImage(box, degrees, x, y, factor) {
  const sideways = degrees % 180 !== 0;
  return {
    x: (box.left + box.width / 2 - x) * factor,
    y: (box.top + box.height / 2 - y) * factor,
    width: (sideways ? box.height : box.width) * factor,
    height: (sideways ? box.width : box.height) * factor,
    angle: degrees * Math.PI / 180,
  };
}

export function lensAxis(point, start, end, size, factor) {
  // At the edges, move the sampled area while keeping the lens fully visible.
  const half = size / 2;
  const centre = Math.max(start + half, Math.min(end - half, point));
  const margin = half / factor;
  const sample = Math.max(start + margin, Math.min(end - margin, point));
  return { centre, sample };
}

// Resize from the bottom right and leave space for the controls on one side.
export function resizeLens(start, dx, dy, area) {
  const width = Math.min(Math.max(200, start.width + dx), area.clientWidth - start.left - 3);
  const height = Math.min(Math.max(90, start.height + dy),
    area.clientHeight - 76, area.clientHeight - start.top - (start.top < 38 ? 38 : 3));
  return { width, height, x: start.left + width / 2, y: start.top + height / 2 };
}

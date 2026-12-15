import test from 'node:test';
import assert from 'node:assert/strict';
import { lensImage, lensAxis } from '../src/lensGeometry.js';

test('The point under the centre stays fixed for each magnification and rotation', () => {
  for (const degrees of [0,90,180,270,-90,-270]) {
    for (const factor of [2,3,4]) {
      const sideways = degrees % 180 !== 0;
      const box = {left: -120, top: -350, width: sideways ? 1200 : 800, height: sideways ? 800 : 1200};
      const angle = degrees * Math.PI / 180;
      const x = box.left + box.width / 2 + 60*Math.cos(angle) - 25*Math.sin(angle);
      const y = box.top + box.height / 2 + 60*Math.sin(angle) + 25*Math.cos(angle);
      const img = lensImage(box, degrees, x, y, factor);
      assert.equal(img.width,800*factor);
      assert.equal(img.height,1200*factor);
      assert.ok(Math.abs(img.x + factor*(60*Math.cos(img.angle)-25*Math.sin(img.angle))) < 1e-8);
      assert.ok(Math.abs(img.y + factor*(60*Math.sin(img.angle)+25*Math.cos(img.angle))) < 1e-8);
    }
  }
});

test('Lens stays inside the viewer while sampling to the edges', () => {
  assert.deepEqual(lensAxis(10,10,810,320,2),{ centre:170, sample:90 });
  assert.deepEqual(lensAxis(810,10,810,320,4),{ centre:650, sample:770 });
  assert.deepEqual(lensAxis(400,10,810,320,3),{ centre:400, sample:400 });
});

import { resizeLens } from '../src/lensGeometry.js';

test('Resizing keeps the opposite corner anchored and respects panel bounds', () => {
  const area = { clientWidth: 900, clientHeight: 700 };
  const start = { left: 100, top: 100, width: 440, height: 156 };
  assert.deepEqual(resizeLens(start, 100, 44, area), { width: 540, height: 200, x: 370, y: 200 });
  const large = resizeLens(start, 2000, 2000, area);
  assert.equal(large.width, 797);
  assert.equal(large.height, 597);
  const small = resizeLens(start, -900, -900, area);
  assert.equal(small.width, 200);
  assert.equal(small.height, 90);
});

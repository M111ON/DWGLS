/* epic_sphere_view_test.js - smoke-test the viewer page without a browser.
 *
 * Stubs the DOM and WebGL, evaluates the inline script of
 * epic_sphere_view.html, and checks the data path: the first uploaded
 * position buffer must hold 20736 cells (3 floats each) and the info line must
 * name the count. Rendering itself still needs a real browser.
 *
 * Run: node epic_sphere_view_test.js
 */
'use strict';
const fs = require('fs');
const path = require('path');

require('./epic_sphere_charts.js');

const html = fs.readFileSync(path.join(__dirname, 'epic_sphere_view.html'), 'utf8');
const m = html.match(/<script>([\s\S]*?)<\/script>/);
if (!m) { console.log('FAIL no inline script'); process.exit(1); }
const src = m[1];

let uploaded = [];
const gl = new Proxy({}, {
  get(t, k) {
    if (k in t) return t[k];
    if (typeof k === 'string' && k === k.toUpperCase()) return 1;      // constants
    return (...args) => {
      if (k === 'bufferData') uploaded.push(args[1]);
      return {};
    };
  }
});

let infoText = '';
const canvas = {
  width: 0, height: 0, clientWidth: 900, clientHeight: 600,
  getContext: () => gl,
  addEventListener() {},
  classList: { add() {}, remove() {}, toggle() {} }
};
const buttons = [];
global.document = {
  getElementById: (id) => id === 'c' ? canvas
    : id === 'info' ? { set innerHTML(v) { infoText = v; } }
    : { appendChild(b) { buttons.push(b); } },
  createElement: () => ({ textContent: '', classList: { toggle() {} }, onclick: null }),
  querySelectorAll: () => buttons
};
global.window = { addEventListener() {}, devicePixelRatio: 1 };
global.performance = { now: () => 0 };
global.requestAnimationFrame = () => {};      // one frame, then stop

eval(src);

let fails = 0;
function check(ok, what) {
  if (!ok) { fails++; console.log('  FAIL ' + what); }
}
check(uploaded.length >= 2, 'position + colour uploaded');
check(uploaded[0] && uploaded[0].length === 20736 * 3,
      'first buffer is 20736 * 3 floats, got ' + (uploaded[0] && uploaded[0].length));
check(/20736/.test(infoText), 'info names the cell count');
check(buttons.length === 4, 'four chart buttons, got ' + buttons.length);
console.log('  uploaded ' + uploaded.length + ' buffers · first ' +
            (uploaded[0] ? uploaded[0].length : 0) + ' floats · ' +
            buttons.length + ' buttons');
console.log(fails ? 'FAIL' : 'PASS');
process.exit(fails ? 1 : 0);

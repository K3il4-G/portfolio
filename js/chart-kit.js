// Shared chart helpers for the project pages: palette, SVG/DOM builders,
// rounded bars, an accessible tooltip, table views, legends and resizing.
// Labels always go in through textContent, never innerHTML.
(function () {
  // Palette (validated with the dataviz validator: categorical slots 1-3,
  // diverging blue/red; orange and aqua need visible labels or a table view)
  const C = {
    blue: '#257de0', orange: '#f47230', aqua: '#00b894', red: '#ec4647',
    gray: '#c2c2c2', ink: '#191919', ink2: '#666666', grid: '#e7e7e7', axis: '#c2c2c2',
    band: '#f1f4f8',
  };
  const fmt = (n) => Math.round(n).toLocaleString('en-US');
  const pct = (n) => (n > 0 ? '+' : '') + Math.round(n * 100) + '%';
  const signed = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + fmt(Math.abs(n));

  const NS = 'http://www.w3.org/2000/svg';
  function s(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function h(tag, attrs, parent, text) {
    const e = document.createElement(tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function text(parent, x, y, str, attrs) {
    const t = s('text', Object.assign({ x, y, fill: C.ink2, 'font-size': 12 }, attrs || {}), parent);
    t.textContent = str;
    return t;
  }
  // Horizontal bar with a 4px rounded data-end, square at the baseline.
  function hbar(x0, x1, y, hgt) {
    const w = Math.abs(x1 - x0);
    if (w < 0.5) return '';
    const r = Math.min(4, w / 2, hgt / 2);
    const d = x1 >= x0 ? 1 : -1;
    return `M${x0},${y} H${x1 - d * r} Q${x1},${y} ${x1},${y + r} V${y + hgt - r} Q${x1},${y + hgt} ${x1 - d * r},${y + hgt} H${x0} Z`;
  }
  function vbar(x, y0, y1, w) {
    const hh = y0 - y1;
    if (hh < 0.5) return '';
    const r = Math.min(4, w / 2, hh / 2);
    return `M${x},${y0} V${y1 + r} Q${x},${y1} ${x + r},${y1} H${x + w - r} Q${x + w},${y1} ${x + w},${y1 + r} V${y0} Z`;
  }
  function niceMax(v, step) { return Math.ceil(v / step) * step; }

  // ---- Shared tooltip (pointer and keyboard focus) ----
  let tip;
  function showTip(lines, x, y) {
    if (!tip) tip = h('div', { class: 'chart-tooltip', role: 'status' }, document.body);
    tip.replaceChildren();
    lines.forEach((l, i) => h(i === 0 ? 'strong' : 'div', {}, tip, l));
    tip.classList.add('is-visible');
    const r = tip.getBoundingClientRect();
    let left = x + 14, top = y + 14;
    if (left + r.width > window.innerWidth - 8) left = x - r.width - 14;
    if (top + r.height > window.innerHeight - 8) top = y - r.height - 14;
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  }
  function hideTip() { if (tip) tip.classList.remove('is-visible'); }
  function bindTip(el, lines) {
    el.setAttribute('tabindex', '0');
    el.setAttribute('aria-label', lines().join('. '));
    el.addEventListener('pointermove', (e) => showTip(lines(), e.clientX, e.clientY));
    el.addEventListener('pointerleave', hideTip);
    el.addEventListener('focus', () => {
      const r = el.getBoundingClientRect();
      showTip(lines(), r.left + r.width / 2, r.top + r.height / 2);
    });
    el.addEventListener('blur', hideTip);
  }

  function tableView(parent, head, rows, numFrom) {
    const det = h('details', { class: 'table-view' }, parent);
    h('summary', {}, det, 'Show the numbers as a table');
    const wrap = h('div', { class: 'table-wrap' }, det);
    const tbl = h('table', { class: 'data-table' }, wrap);
    const tr = h('tr', {}, h('thead', {}, tbl));
    head.forEach((c, i) => h('th', i >= numFrom ? { class: 'num' } : {}, tr, c));
    const tb = h('tbody', {}, tbl);
    rows.forEach((r) => {
      const row = h('tr', {}, tb);
      r.forEach((c, i) => h('td', i >= numFrom ? { class: 'num' } : {}, row, c));
    });
    return det;
  }

  // Legend items: {color, label} swatch, {tick:true} black mark,
  // {line:color} line sample, {band:true} shaded area, {range:true} whisker
  function legend(parent, items) {
    const ul = h('ul', { class: 'legend' }, parent);
    items.forEach((it) => {
      const li = h('li', {}, ul);
      if (it.tick) h('span', { class: 'tick', 'aria-hidden': 'true' }, li);
      else if (it.line) h('span', { class: 'line-swatch', style: `background:${it.line}`, 'aria-hidden': 'true' }, li);
      else if (it.band) h('span', { class: 'band-swatch', 'aria-hidden': 'true' }, li);
      else if (it.range) h('span', { class: 'range-swatch', 'aria-hidden': 'true' }, li);
      else h('span', { class: 'swatch', style: `background:${it.color}`, 'aria-hidden': 'true' }, li);
      h('span', {}, li, it.label);
    });
    return ul;
  }

  // Re-render a chart when its container changes width
  function responsive(container, render) {
    let last = 0;
    const ro = new ResizeObserver(() => {
      const w = Math.round(container.clientWidth);
      if (w && w !== last) { last = w; render(w); }
    });
    ro.observe(container);
  }

  window.ChartKit = { C, fmt, pct, signed, s, h, text, hbar, vbar, niceMax, showTip, hideTip, bindTip, tableView, legend, responsive };
})();

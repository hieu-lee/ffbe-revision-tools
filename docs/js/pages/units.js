// The table of all units against the dimensions, with ranks, filters and sorting.
import { ELEMENTS, amount, plural, uptime } from '../lib.js';
import { choice, drawer, h, icon, library, medal, select, sentence, setQuery, unitLink } from '../ui.js';

const picked = new Set(); // units to compare: they stay while the reader looks at one of them
const PART = 120; // rows drawn at once; more would make a phone wait
const ROLES = ['physical attacker', 'magic attacker', 'physical tank', 'magic tank', 'healer', 'support', 'breaker', 'versatile'];

export default async function ({ query }) {
  const { units, dims, groups } = await library.load(), order = Object.keys(dims); // what `has` of a unit counts in
  const f = { q: query.get('q') ?? '', role: query.get('role') ?? '', el: query.get('el') ?? '', stars: query.get('stars') ?? '', st: query.get('st') ?? 'now', g: query.get('g') ?? 'main', sort: query.get('sort') ?? '' };
  const table = h('div', { class: 'matrix', tabindex: 0, role: 'region', 'aria-label': 'Units and their ranks' }), count = h('p', { class: 'quiet', 'aria-live': 'polite' });
  let most = query.has('rows') ? Infinity : PART;
  const compare = h('a', { class: 'button', href: '#/compare', hidden: true });

  const draw = drawer(table, async fresh => {
    const all = f.st !== 'now', ranks = await library.ranks(all);
    const found = await library.search({ query: f.q, role: f.role, element: f.el, stars: Number(f.stars), status: f.st === 'files' ? 'files' : 'any' });
    if (!fresh()) return;
    const rows = found.filter(u => f.st === 'now' ? u.st === 'now' : f.st === 'soon' ? u.st !== 'files' : true);
    const had = new Set(rows.flatMap(u => u.has));
    const keys = order.filter((k, i) => (f.g === 'main' ? dims[k].main : dims[k].g === f.g) && (ranks.dims[k] || had.has(i)));
    const cell = new Map(keys.map(k => [k, new Map((ranks.dims[k] ?? []).map(e => [e.id, e]))]));
    const overall = u => (all ? u.placeAll : u.place) ?? Infinity;
    const key = f.sort === 'name' || !f.sort || keys.includes(f.sort) ? f.sort : '';
    const rank = u => cell.get(key).get(u.id)?.r ?? (u.has.includes(order.indexOf(key)) ? 9999 : Infinity); // who has it without a rank comes after the ranked ones
    rows.sort(key === 'name' ? (a, b) => a.n.localeCompare(b.n) : key ? (a, b) => rank(a) - rank(b) || overall(a) - overall(b) :
      (a, b) => overall(a) - overall(b) || a.n.localeCompare(b.n));
    const head = (k, text) => h('th', { scope: 'col', 'aria-sort': key === k ? 'ascending' : null }, h('button', { type: 'button', 'data-key': k, onclick: async () => {
      f.sort = k;
      setQuery({ sort: k });
      await draw();
      table.querySelector(`[data-key="${k}"]`)?.focus();
    } }, text));
    const rule = { soon: 'Planned units of the next two patches are ranked, with the form they come out with.', files: 'Units without a date are not ranked.', any: 'Ranked are the units that are out or come with the next two patches.' }[f.st];
    count.textContent = [`${plural(rows.length, 'unit')}.`, rule, rows.some(u => overall(u) === Infinity) && '"yes" means that a unit without a rank has it; its page has the value.'].filter(Boolean).join(' ');
    table.replaceChildren(...[h('table', null, h('thead', null, h('tr', null, head('name', 'Unit'), head('', 'Overall'), keys.map(k => head(k, dims[k].n)))),
      h('tbody', null, rows.slice(0, most).map(u => h('tr', null,
        h('th', { scope: 'row' }, h('div', { class: 'who' }, !u.nodata && h('input', { type: 'checkbox', 'aria-label': `Compare ${u.n}`, checked: picked.has(u.id), onchange: event => pick(u.id, event.target) }), h('a', { href: unitLink(u) }, icon(u), h('span', null, u.n, ' ',
          h('small', null, `${u.max}★ ${all ? u.date ?? (u.st === 'now' ? 'out' : 'no date') : u.roles[0] ?? ''}`))))),
        h('td', null, overall(u) < Infinity ? medal(overall(u), all ? u.tieAll : u.tie, `${all ? u.ptsAll : u.pts} points`) : h('span', { class: 'none' }, u.late ? 'not final' : 'not ranked')),
        keys.map(k => {
          const e = cell.get(k).get(u.id);
          return h('td', { title: e && `${e.by}, ${uptime(e)}` }, e ? [medal(e.r, e.tie), h('small', null, amount(dims[k], e.v)), e.u < 0.995 && h('small', { class: 'part' }, `${Math.round(e.u * 100)}%`)] : h('span', { class: 'none' }, u.has.includes(order.indexOf(k)) ? 'yes' : '-'));
        }))))), rows.length > most && h('button', { type: 'button', class: 'button more', onclick: async () => {
      const from = most;
      most = Infinity;
      setQuery({ rows: 'all' });
      await draw();
      table.querySelectorAll('tbody a')[from]?.focus();
    } }, `Show all ${rows.length} units`)].filter(Boolean));
  });
  function pick(id, box) {
    if (box.checked && picked.size === 6) { box.checked = false; count.textContent = 'Six units are the most for one comparison.'; return; }
    box.checked ? picked.add(id) : picked.delete(id);
    offer();
  }
  function offer() {
    compare.hidden = picked.size < 2;
    compare.href = `#/compare?u=${[...picked].join()}`;
    compare.textContent = `Compare ${picked.size} units`;
  }
  const change = (k, standard = '') => v => { f[k] = v; most = PART; setQuery({ [k]: v === standard ? '' : v, rows: '' }); return draw(); };
  let typing = 0;
  const search = h('input', { type: 'search', name: 'q', value: f.q, placeholder: 'Name, or an effect such as dispel', oninput: () => { clearTimeout(typing); typing = setTimeout(() => change('q')(search.value), 200); } });
  await draw();
  offer();
  return h('div', { class: 'wide' }, h('h1', null, 'Units'), h('p', { class: 'intro' }, 'Rank first, then the value, then the share of turns it stands when that is not all of them.'),
    choice('Which units', [['now', 'Out now'], ['soon', 'With planned units'], ['files', 'In the game files, no date'], ['any', 'All']], f.st, change('st', 'now')),
    h('div', { class: 'filters' }, h('label', null, 'Search', search), select('Role', [['', 'Any role'], ...ROLES.map(r => [r, sentence(r)])], f.role, change('role')),
      select('Element', [['', 'Any element'], ...ELEMENTS.map(e => [e, sentence(e)])], f.el, change('el')),
      select('Highest stars', [['', 'Any'], ...[7, 6, 5, 4, 3, 2].map(s => [String(s), `${s}★`])], f.stars, change('stars')),
      select('Dimensions', [['main', 'Main dimensions'], ...Object.entries(groups)], f.g, change('g', 'main'))),
    h('div', { class: 'above' }, count, compare), table);
}

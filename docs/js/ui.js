// DOM helpers and the pieces that several pages share.
import { Library, PARTS, TARGETS, amount, highest, share, signed, uptime } from './lib.js';

export const library = new Library(async path => {
  const answer = await fetch(`data/${path}`);
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return answer.json();
});

/** h('a', { class: 'x', href: '#', onclick: f, style: { '--w': '50%' } }, 'text', node) */
export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'style') for (const [name, value] of Object.entries(v)) el.style.setProperty(name, value);
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...children.flat(Infinity).filter(c => c != null && c !== false));
  return el;
}

/** "#/units?role=healer" -> { path: 'units', rest: '', query: URLSearchParams } */
export function address(hash = location.hash) {
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?'), [name, ...rest] = path.split('/');
  return { name: name || 'new', rest: rest.join('/'), query: new URLSearchParams(query) };
}
/** The address on screen, for `main.js`. */
export const view = { hash: '' };
/** Change the parameters of this address without a new entry in the history. */
export function setQuery(changes) {
  const { query } = address(), path = location.hash.split('?')[0] || '#/';
  for (const [k, v] of Object.entries(changes)) v ? query.set(k, v) : query.delete(k);
  const text = query.toString().replaceAll('%2C', ',');
  view.hash = text ? `${path}?${text}` : path;
  history.replaceState(null, '', view.hash);
}

const slug = name => name.toLowerCase().normalize('NFD').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
export const unitLink = u => `#/unit/${u.id}-${slug(u.n)}`;
export const starText = u => (u.min === u.max ? `${u.max}★` : `${u.min}★ to ${u.max}★`);
export const sentence = text => text[0].toUpperCase() + text.slice(1);

export function day(text) {
  const month = text.length === 7;
  return new Date(`${text}${month ? '-01' : ''}T12:00:00Z`).toLocaleDateString('en-GB', { ...(month ? {} : { day: 'numeric' }), month: 'long', year: 'numeric', timeZone: 'UTC' });
}

export const icon = u => (u.nodata ? h('span', { class: 'icon' }) : h('img', { class: 'icon', src: `img/icon/${u.img}.webp`, width: 56, height: 38, loading: 'lazy', alt: '' }));
export const sprite = (id, big = false) => h('img', { class: big ? 'sprite big' : 'sprite', src: `img/unit/${id}.webp`, alt: '' });

/** The place of a unit as a mark: gold for the first, then ever paler. */
export function medal(rank, tie = 1, title = '') {
  const tier = rank === 1 ? 1 : rank <= 3 ? 2 : rank <= 10 ? 3 : 4;
  return h('span', { class: `medal t${tier}`, title: title || (tie > 1 ? `${tie} units share this place` : null) }, `#${rank}`, tie > 1 && h('small', { 'aria-label': `shared by ${tie}` }, `=${tie}`));
}

export const bar = e => h('span', { class: 'uptime' }, h('i', { style: { '--w': `${share(e)}%` } }), uptime(e));

/** Links to the best ranks of a unit. */
export const bestRanks = (u, dims, most = 6) => h('ul', { class: 'best' }, (u.top ?? []).slice(0, most).map(([key, rank, tie]) => dims[key] &&
  h('li', null, h('a', { href: `#/rank/${key}` }, medal(rank, tie), ` ${dimName(key)}`))));
/** Name of a dimension that can stand alone: "Attack: poison". */
export function dimName(key) {
  const { dims, groups } = library.index, d = dims[key];
  return ['damage', 'chain', 'buff', 'break', 'imperil', 'imbue', 'element', 'resist', 'mitigate', 'survive', 'heal', 'cleanse', 'ward', 'utility', 'counter', 'immune', 'own'].includes(d.g) ? d.n :
    `${groups[d.g]}: ${d.n.toLowerCase()}`;
}

export const lines = texts => h('ul', { class: 'lines' }, texts.map(t => {
  const [, title, rest] = t.match(/^([^:]{3,20}): (.*)$/) ?? [null, '', t];
  return h('li', null, title && h('b', null, title), ' ', rest);
}));

/** What a reader has to know about the numbers of a unit, or about the unit itself. */
export const warnings = u => [
  u.away && `Can no longer be had since ${day(u.away)}.`,
  u.late ? 'The game files hold the numbers this unit had in the last years of the original game. ReVision gave the units it released their early numbers back, so expect much less. It is not ranked until its numbers are known.' :
    u.stale ? `Update ${u.changed[0]} changed this unit after these numbers were read from the game.` : u.early ? 'These numbers were read from the game before the release of the unit and may have changed.' :
      u.st !== 'now' && 'These numbers are from the game files. The unit is not released yet, and they may change.',
].filter(Boolean).map(text => h('p', { class: 'warn' }, text));

/** The newest call wins: `const newest = turns()` once, then in each call `const fresh = newest(); .. if (!fresh()) return;` after each wait. */
export function turns() {
  let now = 0;
  return () => { const mine = ++now; return () => mine === now; };
}
export const notLoaded = () => h('p', { class: 'warn', role: 'alert' }, 'This did not load. Check your connection and reload.');

/** A function that fills `body` anew: `draw(fresh, ..)`, of which the newest call wins. When it fails the old content does not stay under a new choice;
 *  before the page stands, the page has failed. */
export function drawer(body, draw) {
  const newest = turns();
  return async (...choice) => {
    const fresh = newest();
    try {
      await draw(fresh, ...choice);
    } catch (error) {
      if (!body.isConnected) throw error;
      if (fresh()) body.replaceChildren(notLoaded());
      console.error(error);
    }
  };
}

/** What the worth of a unit is made of: "Damage +45%, Support +47%, ..", with bars on the scale of the strongest of `units`. */
export const parts = (u, units = [u]) => h('ul', { class: 'parts' }, PARTS.map((name, i) => [name, u.parts[i]]).filter(([, v]) => v).map(([name, v]) => h('li', { style: { '--w': `${Math.max(0, Math.min(100, 100 * v / Math.max(1, ...units.flatMap(x => [x.worth ?? 0, ...x.parts ?? []]))))}%` } },
  h('span', null, sentence(name)), h('b', null, signed(v)), h('i', { 'aria-hidden': 'true' }))));

/** A unit in some lines: for the news. */
export const card = (u, dims) => h('article', { class: 'card' },
  h('a', { class: 'stage', href: unitLink(u), tabindex: -1, 'aria-hidden': 'true' }, !u.nodata && sprite(u.img)),
  h('div', null, h('h3', null, h('a', { href: unitLink(u) }, u.n)),
    h('p', { class: 'quiet' }, starText(u), u.roles.length ? `, ${u.roles.join(', ')}` : '', u.st === 'soon' ? `, ${day(u.date)}` : ''),
    warnings(u), u.top?.length > 0 && bestRanks(u, dims), lines((u.hl ?? []).slice(0, 6))));

export const select = (label, options, value, onpick) => {
  const box = h('select', { onchange: () => onpick(box.value) }, options.map(([v, text]) => h('option', { value: v, selected: v === value }, text)));
  return h('label', null, label, box);
};
/** Buttons of which one is on. */
export function choice(label, options, value, onpick) {
  const node = h('div', { class: 'choice', role: 'group', 'aria-label': label }, options.map(([v, text]) => h('button', { type: 'button', 'aria-pressed': String(v === value), onclick: event => {
    for (const b of node.children) b.setAttribute('aria-pressed', String(b === event.currentTarget));
    onpick(v);
  } }, text)));
  return node;
}

/** The rows of one ranking, with everything behind the numbers. */
export function rankRow(e, dim) {
  const u = library.units.get(e.id);
  return h('li', { class: 'row' }, medal(e.r, e.tie), h('a', { class: 'who', href: unitLink(u) }, icon(u), h('span', null, u.n, ' ', h('small', null, `${starText(u)}${u.st === 'soon' ? `, from ${day(u.date)}` : ''}`))),
    h('b', { class: 'value' }, amount(dim, e.v)), bar(e), h('span', { class: 'by' }, entryText(e, dim)));
}
export function entryText(e, dim) {
  const cost = [e.t > 0 && e.src !== 'trait' && (e.t >= 99 ? 'until KO' : `${e.t} turn${e.t > 1 ? 's' : ''}`), e.mp && `${e.mp} MP`, e.g && `${e.g} limit crystals`, e.cd && `every ${e.cd} turns`].filter(Boolean).join(', ');
  return [h('span', null, e.by, e.to !== 'self' ? `, ${TARGETS[e.to]}` : ''), h('small', null, [cost, e.note].filter(Boolean).join('; ')),
    e.max && h('small', null, `Up to ${highest(dim, e)}`)];
}

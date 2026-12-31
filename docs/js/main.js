// Router: "#/", "#/unit/<id>", "#/units?role=healer", ... Each page module gives a function that returns its node.
import { register, tools } from './tools.js';
import { address, day, h, library, notLoaded, turns, unitLink, view } from './ui.js';

const PAGES = { new: 'new', units: 'units', unit: 'unit', ranks: 'ranks', rank: 'ranks', compare: 'compare', schedule: 'schedule', about: 'about' };
const main = document.querySelector('main'), lookup = document.querySelector('#lookup');
const newest = turns();
const places = new Map(); // how far each address was scrolled, for the way back
history.scrollRestoration = 'manual';
let back = false, started = false;

async function show() {
  const fresh = newest(), at = address(), first = !started;
  const table = () => main.querySelector('.matrix'); // scrolls by itself
  if (!first) places.set(view.hash, [scrollY, table()?.scrollLeft, table()?.scrollTop]);
  let node;
  try {
    const { default: page } = await import(`./pages/${PAGES[at.name] ?? 'new'}.js`);
    node = await page(at);
  } catch (error) {
    if (fresh()) throw error;
  }
  if (!fresh()) return; // a later click won
  main.replaceChildren(node);
  view.hash = location.hash;
  started = true;
  const heading = main.querySelector('h1');
  document.title = at.name === 'new' ? 'FFBE ReVision Tools' : `${heading.textContent} | FFBE ReVision Tools`;
  const current = { unit: 'units', rank: 'ranks' }[at.name] ?? at.name;
  for (const a of document.querySelectorAll('[data-page]')) a.dataset.page === current ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current');
  if (!first) {
    const [y, left, top] = back && places.get(view.hash) || [0];
    scrollTo(0, y);
    if (left || top) table()?.scrollTo(left, top);
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
  back = false;
}
const failed = error => {
  main.replaceChildren(notLoaded());
  console.error(error);
};
let followed = false;
const go = hash => {
  if (hash === location.hash) return; // nothing changes, and nothing tells that it was asked
  followed = true;
  location.hash = hash;
};
addEventListener('click', event => {
  const a = event.target.closest?.('a[href^="#/"]');
  if (a && !event.ctrlKey && !event.metaKey && !event.shiftKey && a.hash !== location.hash) followed = true; // the same address again changes nothing
}, true);
addEventListener('hashchange', () => { back = !followed; followed = false; show().catch(failed); });

// The fixed row and column of a table must not hide what the keyboard has reached.
main.addEventListener('focusin', ({ target }) => {
  const table = target.closest('.matrix'), cell = target.closest('.matrix tr > *');
  if (!cell || !target.matches(':focus-visible')) return;
  const corner = table.querySelector('thead tr > :first-child').getBoundingClientRect(), box = target.getBoundingClientRect();
  if (cell.closest('tbody')) table.scrollTop -= Math.max(0, corner.bottom - box.top);
  else if (cell.previousElementSibling) table.scrollLeft -= Math.max(0, corner.right - box.left);
});

lookup.addEventListener('focus', () => {
  if (lookup.list.children.length || !library.index) return;
  lookup.list.append(...library.index.units.map(u => h('option', { value: u.n })));
});
const open = async () => {
  const text = lookup.value.trim(), unit = text && await library.find(text);
  if (unit) go(unitLink(unit));
  else if (text) go(`#/units?q=${encodeURIComponent(text)}`);
  lookup.value = '';
};
lookup.addEventListener('change', () => { if (library.index?.units.some(u => u.n === lookup.value)) open(); });
lookup.form.addEventListener('submit', event => { event.preventDefault(); open(); });

document.querySelector('.skip').addEventListener('click', event => { event.preventDefault(); main.focus(); });
document.querySelector('#theme').addEventListener('click', () => {
  const root = document.documentElement, dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark';
  localStorage.setItem('theme', root.dataset.theme);
});

const offered = tools(library, go);
// For readers without WebMCP that can run a script in the page: ffbeTools.list(), ffbeTools.call('get_unit', { unit: 'Vaan' }).
globalThis.ffbeTools = {
  list: () => offered.map(({ name, description, input, needs = [] }) => ({ name, description, input, needs })),
  call: (name, input = {}) => {
    const tool = offered.find(t => t.name === name);
    if (!tool) throw new Error(`No tool "${name}". There are: ${offered.map(t => t.name).join(', ')}`);
    return tool.run(input);
  },
};
register(offered).catch(error => console.warn('WebMCP tools were not registered:', error));

library.load().then(async () => {
  await show();
  const checked = await library.get('checked.json').catch(() => null);
  document.querySelector('#checked').textContent = `Game files of ${day(library.index.tables)}. ${checked ? `Checked ${new Date(checked.checked).toLocaleString('en-GB', { dateStyle: 'long', timeStyle: 'short' })}.` : ''}`;
}).catch(failed);

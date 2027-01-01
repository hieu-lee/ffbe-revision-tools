// Two to six units side by side.
import { amount, signed, uptime } from '../lib.js';
import { drawer, h, icon, library, medal, parts, setQuery, starText, unitLink, warnings } from '../ui.js';

export default async function ({ query }) {
  const { dims, groups, units } = await library.load();
  const chosen = (query.get('u') ?? '').split(',').filter(i => library.units.has(i) && !library.units.get(i).nodata).slice(0, 6);
  const body = h('div', null), names = h('datalist', { id: 'more' }, units.map(u => h('option', { value: u.n })));
  const add = h('input', { type: 'search', name: 'unit', list: 'more', placeholder: 'Name of a unit', autocomplete: 'off' });
  const change = list => { chosen.splice(0, 6, ...list); setQuery({ u: chosen.join() }); return draw(); };
  const draw = drawer(body, async fresh => {
    add.setCustomValidity(''); // what was wrong may be right now
    if (!chosen.length) return body.replaceChildren(h('p', null, 'Add two units to see them side by side.'));
    const all = await Promise.all(chosen.map(i => library.places(i))), us = chosen.map(i => library.units.get(i));
    if (!fresh()) return;
    const rows = Object.entries(groups).flatMap(([g, title]) => {
      const keys = Object.keys(dims).filter(k => dims[k].g === g && all.some(x => x.dims[k]));
      return keys.length ? [h('tr', { class: 'title' }, h('th', { scope: 'colgroup', colspan: chosen.length + 1 }, title)), ...keys.map(k => {
        const best = Math.max(...all.map(x => (!x.form.late && x.dims[k]?.s) || -1)); // numbers that will not stay win nothing
        return h('tr', null, h('th', { scope: 'row' }, h('a', { href: `#/rank/${k}` }, dims[k].n)), all.map(x => {
          const e = x.dims[k];
          return h('td', { class: e && !x.form.late && e.s === best && chosen.length > 1 ? 'won' : null }, e ? [e.r && medal(e.r, e.tie), ' ', h('b', null, amount(dims[k], e.v)), h('small', null, `${uptime(e)}, ${e.by}`)] : h('span', { class: 'none' }, '-'));
        }));
      })] : [];
    });
    const whole = h('tr', null, h('th', { scope: 'row' }, 'Makes a team stronger'), us.map(u => h('td', { class: u.placeAll && us.length > 1 && u.worth === Math.max(...us.map(x => x.worth ?? 0)) ? 'won' : null }, u.placeAll ? [h('b', null, signed(u.worth)), parts(u, us)] : h('span', { class: 'none' }, 'not ranked'))));
    const notes = us.map(u => [u, warnings(u)]).filter(([, texts]) => texts.length).map(([u, texts]) => h('div', null, h('h2', null, u.n), texts));
    body.replaceChildren(...notes, h('div', { class: 'matrix compare', tabindex: 0, role: 'region', 'aria-label': 'Comparison' }, h('table', null, h('thead', null, h('tr', null, h('td'), us.map(u => h('th', { scope: 'col' }, icon(u), h('a', { href: unitLink(u) }, u.n), h('small', null, starText(u)),
      h('button', { type: 'button', class: 'remove', 'aria-label': `Remove ${u.n}`, onclick: async () => { await change(chosen.filter(i => i !== u.id)); add.focus(); } }, 'Remove'))))), h('tbody', null, whole, rows))));
  });
  await draw();
  return h('div', { class: 'wide' }, h('h1', null, 'Compare units'), h('p', { class: 'intro' }, 'Ranks are places among the units that are out. A planned unit of the next two months shows the place it would take. Other units show their values without ranks.'),
    h('form', { class: 'filters', onsubmit: async event => {
      event.preventDefault();
      const u = await library.find(add.value);
      const problem = !u || u.nodata ? 'No unit with numbers has this name.' : !chosen.includes(u.id) && chosen.length === 6 ? 'Six units are the most. Remove one first.' : '';
      if (problem) { add.setCustomValidity(problem); add.reportValidity(); return; }
      if (!chosen.includes(u.id)) await change([...chosen, u.id]);
      add.value = '';
    } }, h('label', null, 'Add a unit', add), h('button', { class: 'button' }, 'Add'), names), body);
}
// The browser keeps a complaint about a name until the field changes.
addEventListener('input', event => event.target.setCustomValidity?.(''));

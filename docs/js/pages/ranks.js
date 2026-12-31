// "#/ranks": all dimensions with their best unit. "#/rank/<dimension>": one ranking in full.
import { amount, plural } from '../lib.js';
import { choice, dimName, drawer, h, icon, library, rankRow, setQuery, unitLink } from '../ui.js';

const pool = (all, onpick) => choice('Units to rank', [['', 'Out now'], ['1', 'With the next two patches']], all ? '1' : '', onpick);

export default async function ({ name, rest, query }) {
  const { dims, groups, now, all: later } = await library.load();
  const body = h('div', null), wanted = name === 'rank' && dims[rest] ? rest : '';
  const links = [];
  const keep = (path, all) => `#/${path}${all ? '?all=1' : ''}`; // the choice of units goes with the reader
  const draw = drawer(body, async (fresh, all) => {
    const ranks = await library.ranks(all);
    if (!fresh()) return;
    for (const [a, path] of links) a.href = keep(path, all);
    if (wanted) {
      const rows = ranks.dims[wanted] ?? [];
      body.replaceChildren(h('p', { class: 'quiet' }, `${plural(rows.length, 'unit')} of ${all ? later : now}. `, all && 'Planned units count with the form they come out with.'),
        rows.length ? h('ol', { class: 'ranking' }, rows.map(e => rankRow(e, dims[wanted]))) : h('p', null, all || !dims[wanted].hasAll ? 'No unit that is out or comes with the next two patches has it.' : 'No unit that is out has it. Look at the next two patches.'));
      return;
    }
    body.replaceChildren(...Object.entries(groups).map(([g, title]) => {
      const keys = Object.keys(dims).filter(k => dims[k].g === g && ranks.dims[k]);
      return keys.length > 0 && h('section', null, h('h2', null, title), h('ul', { class: 'leaders' }, keys.map(k => {
        const [first] = ranks.dims[k], u = library.units.get(first.id), tie = first.tie ?? 1;
        return h('li', null, h('a', { class: 'dim', href: keep(`rank/${k}`, all) }, dims[k].n), h('a', { class: 'who', href: unitLink(u) }, icon(u), h('span', null, u.n, tie > 1 && h('small', null, `and ${tie - 1} more`))),
          h('b', null, amount(dims[k], first.v)));
      })));
    }).filter(Boolean));
  });
  const link = (path, text, more) => {
    const a = h('a', { href: keep(path, query.has('all')), ...more }, text);
    links.push([a, path]);
    return a;
  };
  await draw(query.has('all'));
  const others = wanted && Object.keys(dims).filter(k => dims[k].g === dims[wanted].g && (dims[k].has || dims[k].hasAll || k === wanted));
  return h('div', null, h('h1', null, wanted ? dimName(wanted) : 'Ranks in every dimension'),
    wanted ? h('p', { class: 'intro' }, link('ranks', 'All dimensions'), `. ${EXPLAIN[wanted] ?? EXPLAIN[dims[wanted].g] ?? 'Ranked by value, uptime and how many units it reaches.'}`) :
      h('p', { class: 'intro' }, 'The best unit of each dimension. ', h('a', { href: '#/about' }, 'How ranks are made'), '.'),
    pool(query.has('all'), v => { setQuery({ all: v }); draw(Boolean(v)); }),
    others?.length > 1 && h('nav', { class: 'tabs', 'aria-label': groups[dims[wanted].g] }, others.map(k => link(`rank/${k}`, dims[k].n, { 'aria-current': k === wanted ? 'page' : null }))),
    body);
}

const EXPLAIN = {
  damage: 'Damage of one turn against a target with 100 DEF and SPR, without chains, killers or weakness. Uptime tells in how many of 20 turns the MP allow it.',
  element: 'The strongest attack with this element, limit bursts included.', sustained: 'Average damage of a turn over 20 turns, with the best mix of skills that the MP and the limit gauge allow.',
  burst: 'Damage of one limit burst at its highest level, against a target with 100 DEF and SPR. Uptime tells in how many of 20 turns the gauge is full.', fixed: 'Damage that no stat changes. Ranked by value, uptime and whether it hits all enemies.', gravity: 'Percentage of the HP the target has left. Bosses are usually immune. Ranked by value, uptime and target.',
  ko: 'Chance to knock out at once. Bosses are usually immune. Ranked by chance, uptime and target.', drain: 'How much of the damage comes back as HP. Ranked by percentage, uptime and target.',
  chain_cap: 'How far the damage bonus of a chain can go beyond the usual limit.', hex: 'Damage each turn for every ailment and break on the target.', chain: 'Most hits that follow each other within 20 frames, in one turn.', inflict: 'Chance to inflict it. Bosses often resist; poison takes a tenth of max HP each turn in ReVision.',
  own: 'What only the unit itself has.', bulk_physical: 'HP times DEF, with traits and the same armor for all.', bulk_magic: 'HP times SPR, with traits and the same armor for all.',
};

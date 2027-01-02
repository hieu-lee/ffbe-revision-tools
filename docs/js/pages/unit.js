// One unit: what it is good for, its place in every dimension, and everything it can do.
import { TARGETS, amount } from '../lib.js';
import { bar, bestRanks, choice, day, drawer, entryText, h, library, lines, medal, parts, sentence, setQuery, sprite, starText, unitLink, warnings } from '../ui.js';
import { feed } from './new.js';

/** Says when a skill needs stars that the unit does not have yet, or that the unit is not out. */
const later = ([id, , stars]) => {
  const u = library.units.get(id);
  return u.st !== 'now' ? ' (planned)' : stars > u.max ? ` (${stars}★)` : '';
};

export default async function ({ rest, query }) {
  const index = await library.load(), row = await library.find(rest);
  if (!row) return h('div', null, h('h1', null, 'No such unit'), h('p', null, 'Search by name above, or ', h('a', { href: '#/units' }, 'look through all units'), '.'));
  if (row.nodata) return h('div', null, h('h1', null, row.n), h('p', { class: 'warn' }, `Out since ${day(row.since)}, ${starText(row)}. Its skills are not known here yet: they come with the next look into the game files.`));
  const [news, chains] = await Promise.all([library.get('new.json'), library.get('chains.json')]);
  const unit = await library.get(`units/${row.id}.json`), dates = Object.fromEntries(row.next ?? []);
  const body = h('div', null);
  let stars = Number(query.get('stars')) || row.max;
  const draw = drawer(body, async fresh => {
    const parts = await form(row, unit, stars, index);
    if (fresh()) body.replaceChildren(...parts);
  });
  await draw();
  const forms = unit.forms.filter(f => f.s >= row.max), events = news.history.filter(e => e.id === row.id);
  const partners = chains.patterns.filter(p => p.by.some(b => b[0] === row.id));
  return h('div', null,
    h('header', { class: 'unit' }, h('div', { class: 'stage' }, sprite(row.img, true)), h('div', null, h('h1', null, row.n),
      h('p', { class: 'quiet' }, `${starText(row)}, ${row.roles.join(', ') || 'no role'}. `, { now: `Out since ${day(row.since ?? index.data)}.`, soon: `Planned for ${row.date && day(row.date)}.`, files: 'In the game files, without a release date.' }[row.st]),
      h('p', null, row.placeAll && [medal(row.place ?? row.placeAll, row.place ? row.tie : row.tieAll), ` overall${row.place ? '' : ' with the units of the next two months'}. `], row.grade?.pve && `Players give ${row.grade.pve[0]} of 10 (${row.grade.pve[1]} votes).`),
      row.next && h('p', null, 'Awakens later: ', row.next.map(([s, d]) => `${s}★ ${d.length > 7 ? 'on' : 'in'} ${day(d)}`).join(', '), '.'),
      h('p', null, h('a', { href: `#/compare?u=${row.id}` }, 'Compare with others')))),
    warnings(row),
    row.placeAll && h('section', null, h('h2', null, `Makes a team ${Math.abs(row.worth)}% ${row.worth < 0 ? 'weaker than a plain unit would' : 'stronger'}`), parts(row),
      h('p', null, h('b', null, 'Build: '), row.build.join(', '), '. Of the builds tried, this one helps a team most.'),
      row.others.length > 0 && h('ul', { class: 'text' }, row.others.map(x => h('li', null, x))),
      h('p', null, 'What it does most in ten turns: ', row.does.map(([name, n], i) => [i > 0 && ', ', h('b', null, name), ` ${n}×`]), '. ', row.note, ' ', h('a', { href: '#/about' }, 'How this is found'))),
    row.hl?.length > 0 && h('section', { class: 'highlights' }, h('h2', null, 'Highlights'), row.top?.length > 0 && bestRanks(row, index.dims, 8), lines(row.hl)),
    forms.length > 1 && h('section', null, h('h2', null, 'Form'), choice('Form', forms.map(f => [String(f.s), `${f.s}★ ${f.s === row.max ? (row.st === 'now' ? 'today' : 'at release') : dates[f.s] ? `from ${day(dates[f.s])}` : 'no date yet'}`]),
      String(stars), v => { stars = Number(v); setQuery({ stars: stars === row.max ? '' : v }); draw(); })),
    body,
    partners.length > 0 && h('section', null, h('h2', null, 'Chain partners'), h('p', { class: 'quiet' }, 'Skills that hit on the same frames. Tap both units together.'), h('ul', { class: 'plain' }, partners.map(p => {
      const own = p.by.filter(b => b[0] === row.id), others = p.by.filter(b => b[0] !== row.id);
      return h('li', null, h('b', null, own.map(b => b[1] + later(b)).join(', ')), `, ${p.hits} hits: `, others.map((b, i) => [i > 0 && ', ', h('a', { href: unitLink(library.units.get(b[0])) }, library.units.get(b[0]).n), ` ${b[1]}${later(b)}`]));
    }))),
    events.length > 0 && h('section', null, h('h2', null, 'Changes'), feed(events, false)));
}

async function form(row, unit, stars, { dims, groups }) {
  const { form: f, dims: own, why } = await library.places(row.id, stars), later = f.s !== row.max;
  const listed = Object.entries(groups).map(([g, title]) => [title, Object.keys(own).filter(k => dims[k].g === g)]).filter(([, keys]) => keys.length);
  const skills = unit.skills.filter(s => s.stars <= f.s), kind = k => skills.filter(s => k(s.kind));
  const stat = Object.entries(f.stats), resist = [...Object.entries(f.elements), ...Object.entries(f.states)];
  return [
    f.late && !row.late && h('div', null, warnings({ late: true })),
    h('section', null, h('h2', null, `${why ? 'Values' : 'Ranks'}${later ? ` as ${f.s}★` : ''}`), h('p', { class: 'quiet' }, why ? `Without ranks: ${why}.` : row.st === 'now' ? 'Among all units that are out.' : 'The place it would take among the units that are out.'),
      h('div', { class: 'groups' }, listed.map(([title, keys]) => h('div', { class: 'group' }, h('h3', null, title), h('ul', null, keys.map(k => h('li', null, !why ? medal(own[k].r, own[k].tie) : h('span'),
        h('a', { href: `#/rank/${k}` }, dims[k].n), h('b', null, amount(dims[k], own[k].v)), bar(own[k]), h('span', { class: 'by' }, entryText(own[k], dims[k]))))))))),
    h('section', null, h('h2', null, 'Stats'), h('p', { class: 'quiet' }, `${f.s}★ level ${f.level}, plus all pots.`),
      h('dl', { class: 'stats' }, stat.map(([k, [v, pots]]) => h('div', null, h('dt', null, k.toUpperCase()), h('dd', null, (v + pots).toLocaleString('en-US'), h('small', null, `${v} + ${pots}`))))),
      h('p', null, h('b', null, 'Equipment: '), f.equip.join(', '), '.'), h('p', null, h('b', null, 'Ability slots: '), f.slots, '. ', Object.keys(f.magic).length > 0 && [h('b', null, 'Magic: '), Object.entries(f.magic).map(([k, v]) => `${k} up to ${v}★`).join(', '), '.']),
      resist.length > 0 && h('p', null, h('b', null, 'Resists: '), resist.map(([k, v]) => `${k} ${v > 0 ? '+' : ''}${v}%`).join(', '), '.')),
    h('section', null, h('h2', null, 'Limit burst'), h('ul', { class: 'skills' }, skill(f.burst))),
    ...[['Abilities', k => k === 'ability'], ['Magic', k => k.includes('magic')], ['Traits', k => k === 'trait']].map(([title, test]) => kind(test).length > 0 &&
      h('section', null, h('h2', null, title), h('ul', { class: 'skills' }, kind(test).map(skill)))),
    unit.trust && h('section', null, h('h2', null, 'Trust reward'), h('ul', { class: 'skills' }, h('li', null, h('h3', null, unit.trust.n, h('small', null, unit.trust.type)), h('ul', null, unit.trust.lines.map(l => h('li', null, sentence(l))))))),
  ].filter(Boolean);
}

function skill(s) {
  const facts = [s.level ? `${s.stars ? `${s.stars}★ ` : ''}level ${s.level}` : '', s.mp ? `${s.mp} MP` : '', s.gauge ? `${s.gauge} crystals, level ${s.levels}` : '', s.kind?.includes('magic') ? s.kind : '', s.frames?.length > 1 ? `${s.frames.length} hits` : ''].filter(Boolean);
  return h('li', null, h('h3', null, s.n, h('small', null, facts.join(', '))), s.how && h('p', { class: 'how' }, sentence(s.how)), s.needs && h('p', { class: 'how' }, `Needs ${s.needs}`), s.families && h('p', { class: 'how' }, `Chain family: ${s.families.join(', ')}`),
    h('ul', null, s.lines.map(([to, text]) => h('li', null, to && to !== 'self' && h('span', { class: 'to' }, sentence(TARGETS[to]), ': '), to && to !== 'self' ? text : sentence(text)))), s.sub && h('ul', { class: 'skills sub' }, s.sub.map(skill)),
    s.frames?.length > 1 && h('details', null, h('summary', null, 'Hit frames'), s.frames.join(', ')));
}

// The front page: what is new, what comes next, and who leads.
import { ROLES, signed } from '../lib.js';
import { card, day, h, icon, library, medal, sentence, unitLink } from '../ui.js';

const WHAT = { new: 'New', stars: 'Awakening', change: 'Changed', plan: 'Schedule', away: 'Gone', back: 'Back', data: 'Data' };
export const feed = (events, named = true) => h('ul', { class: 'feed' }, events.map(e => h('li', null, h('time', { datetime: e.d }, day(e.d)), h('span', { class: `kind ${e.t}` }, WHAT[e.t]),
  h('span', null, named && (library.units.has(e.id) ? h('a', { href: unitLink(library.units.get(e.id)) }, e.n) : e.n), named ? ` ${e.x}` : e.x[0].toUpperCase() + e.x.slice(1)))));

export default async function () {
  const [news, { units, dims }] = await Promise.all([library.get('new.json'), library.load()]);
  const full = list => list.map(u => library.units.get(u.id)), leaders = units.filter(u => u.st === 'now' && u.place <= 12);
  const [next, ...later] = news.next;
  return h('div', null,
    h('h1', null, 'New in FFBE ReVision'),
    h('p', { class: 'intro' }, `${units.filter(u => u.st === 'now').length} units are out. Every number comes from the game's own files, and ranks are places among these units.`),
    h('section', null, h('h2', null, `Out since ${day(news.latest)}`), h('div', { class: 'cards' }, full(news.units).map(u => card(u, dims)))),
    next && h('section', null, h('h2', null, `Next: ${next.name}, ${day(next.date)}`),
      h('p', { class: 'quiet' }, 'Ranks show the place each unit would take today.', next.other.length > 0 && ` Also in this patch: ${next.other.join('; ')}.`),
      h('div', { class: 'cards' }, full(next.units).map(u => card(u, dims))), awakenings(next)),
    later.length > 0 && h('section', null, h('h2', null, 'After that'), h('ol', { class: 'patches' }, later.map(p => patch(p))), h('p', null, h('a', { href: '#/schedule' }, 'The whole schedule'))),
    h('section', null, h('h2', null, 'Strongest units'), h('p', { class: 'quiet' }, 'How much stronger a team gets with the unit. ', h('a', { href: '#/about' }, 'How this is found'), '.'),
      h('ol', { class: 'line-up' }, leaders.map(u => h('li', null, h('a', { href: unitLink(u) }, medal(u.place, u.tie), h('img', { class: 'sprite', src: `img/unit/${u.img}.webp`, alt: '' }), h('span', null, u.n), h('small', null, signed(u.worth)))))),
      h('div', { class: 'groups' }, ROLES.map(role => [role, units.filter(u => u.place && u.roles.includes(role)).slice(0, 5)]).filter(([, best]) => best.length).map(([role, best]) => h('div', { class: 'group role' }, h('h3', null, h('a', { href: `#/units?role=${encodeURIComponent(role)}` }, sentence(role))),
        h('ol', null, best.map(u => h('li', null, medal(u.place, u.tie), h('a', { href: unitLink(u) }, u.n), h('span', null, signed(u.worth)))))))),
      h('p', null, h('a', { href: '#/units' }, 'All units with their ranks'))),
    h('section', null, h('h2', null, 'Recent changes'), feed(news.history.slice(0, 12)), news.history.length > 12 && h('details', null, h('summary', null, 'Older changes'), feed(news.history.slice(12)))));
}

const awakenings = p => p.stars.length > 0 && h('p', null, 'New awakenings: ', p.stars.map(([id, s], i) => [i > 0 && ', ', h('a', { href: unitLink(library.units.get(id)) }, library.units.get(id).n), ` ${s}★`]));

export const patch = p => h('li', null, h('h3', null, h('time', { datetime: p.date }, day(p.date)), h('small', null, p.name === day(p.date) ? '' : p.name)),
  p.units.length > 0 && h('ul', { class: 'units' }, p.units.map(x => library.units.get(x.id ?? x)).map(u => h('li', null, h('a', { href: unitLink(u) }, icon(u), h('span', null, u.n, ' ', h('small', null, u.st === 'now' ? 'out' : `up to ${u.max}★`)))))),
  awakenings(p), p.other.length > 0 && h('p', { class: 'quiet' }, p.other.join('; ')));

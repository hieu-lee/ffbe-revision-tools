import { h, library } from '../ui.js';
import { patch } from './new.js';

export default async function () {
  const [{ schedule }, { next }] = await Promise.all([library.load(), library.get('new.json')]); // the next patch, also when it is some days late
  const coming = schedule.filter(p => p.date >= (next[0]?.date ?? '9999')), out = schedule.filter(p => !coming.includes(p));
  return h('div', null, h('h1', null, 'Release schedule'),
    h('p', { class: 'intro' }, 'From the ', h('a', { href: 'https://jeu.ffberevival.fr/planning?lang=en' }, 'schedule of the project'), ', read several times a day. Dates and content can change.'),
    h('ol', { class: 'patches' }, coming.map(patch)), out.length > 0 && h('details', null, h('summary', null, 'Already out'), h('ol', { class: 'patches' }, out.reverse().map(patch))));
}

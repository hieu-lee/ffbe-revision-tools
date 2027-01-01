// What can be asked about the units. The pages, the WebMCP tools and the tests use these functions; `get(path)` loads a file of data/.
import { fold, match } from './words.js';

export const ELEMENTS = ['fire', 'ice', 'lightning', 'water', 'wind', 'earth', 'light', 'dark'];
/** "+12%", "-4%" */
export const signed = n => `${n > 0 ? '+' : ''}${n}%`;
/** What the worth of a unit is made of, in the order of `parts` in index.json. */
export const PARTS = ['damage', 'support', 'defence', 'healing', 'control'];
export const ROLES = ['physical attacker', 'magic attacker', 'physical tank', 'magic tank', 'healer', 'support', 'breaker', 'versatile'];
export const TARGETS = {
  self: 'itself', ally: 'one ally', 'other ally': 'another ally', allies: 'all allies', 'other allies': 'all other allies', everyone: 'everyone',
  enemy: 'one enemy', enemies: 'all enemies', 'random enemy': 'enemies at random', 'random ally': 'a random ally',
};
export const STATUS = { now: 'out now', soon: 'planned', files: 'only in the game files' };

const number = v => v.toLocaleString('en-US', { maximumFractionDigits: 2 });

/** 40 -> "40%", 5452 -> "5,452", 6 -> "6 of 8". */
export function amount(dim, v) {
  if (dim.u === '%' || dim.u === '% of effects') return `${number(v)}%`;
  if (dim.u === 'x') return `${number(v)}x`;
  return dim.u && !['dmg', 'pts', 'hp', 'mp'].includes(dim.u) ? `${number(v)} ${dim.u}` : dim.u || v !== 1 ? number(v) : 'yes';
}
export const plural = (n, word) => `${number(n)} ${word}${n === 1 ? '' : 's'}`;
export const uptime = e => (e.src === 'trait' ? 'always' : e.u >= 0.995 ? 'every turn' : `${Math.round(e.u * 100)}% of turns`);
/** The higher value beside a ranked one, with its target when that is another. */
export const highest = (dim, e) => `${amount(dim, e.max.v)}${e.max.to === e.to ? '' : ` for ${TARGETS[e.max.to]}`} with ${e.max.by}, ${uptime(e.max)}`;
export const share = e => Math.round(e.u * 100);

/** The place a score would take among the units of a ranking: one more than the number of better ones. */
export const placeOf = (rows, score) => 1 + (rows ?? []).filter(e => e.s > score).length;

/** The form of a unit with these stars, else the nearest below. */
export const formOf = (unit, stars) => unit.forms.filter(f => f.s <= stars).at(-1) ?? unit.forms[0];

const APART = /^(own|utility|immune|counter)$/, SMALL = /^(hide|camouflage|cure_(?!break).*)$/, ONCE = /^(imperil|imbue|resist|element|ward|inflict)$/;
/** The keys of the places worth telling, the best first, like best() in build.py: a place that many share says little, and one skill counts once. */
export function best(own, dims) {
  const place = k => own[k].r + ((own[k].tie ?? 1) - 1) / 2, seen = new Set();
  return Object.keys(dims).filter(k => own[k]?.r <= 10 && (own[k].tie ?? 1) <= 5 && !APART.test(dims[k].g) && !SMALL.test(k))
    .sort((a, b) => place(a) - place(b) || dims[b].main - dims[a].main)
    .filter(k => { const one = ONCE.test(dims[k].g) ? `${dims[k].g} ${own[k].by}` : k; return !seen.has(one) && seen.add(one); }).slice(0, 8);
}

export class Library {
  constructor(get) {
    const cache = new Map();
    this.get = path => {
      if (!cache.has(path)) cache.set(path, get(path).catch(error => { cache.delete(path); throw error; }));
      return cache.get(path);
    };
  }

  async load() {
    if (!this.index) {
      this.index = await this.get('index.json');
      this.units = new Map(this.index.units.map(u => [u.id, u]));
    }
    return this.index;
  }

  ranks(all = false) { return this.get(all ? 'ranks-all.json' : 'ranks.json'); }

  /** One unit by id, name, or the best match of a part of its name; units that are out come first. */
  async find(text) {
    await this.load();
    const byId = this.units.get(String(text).split('-')[0]);
    if (byId) return byId;
    const wanted = fold(String(text));
    if (!wanted) return null;
    const all = this.index.units, name = u => fold(u.n), plain = u => fold(u.n.replace(/ \(.*\)/, ''));
    return all.find(u => name(u) === wanted) ?? all.find(u => plain(u) === wanted) ?? all.find(u => name(u).startsWith(wanted)) ??
      all.find(u => ` ${name(u)}`.includes(` ${wanted}`)) ?? null;
  }

  /** Units by text, role, element, stars and status, the best overall first. The text is a part of a name or a role, or an effect the unit has. */
  async search({ query = '', role = '', element = '', stars = 0, status = 'any' } = {}) {
    const index = await this.load(), words = fold(query).split(' ').filter(Boolean), all = Object.keys(index.dims);
    const telling = keys => { const some = keys.filter(k => !k.startsWith('bulk_')); return some.length ? some : keys; }; // every unit has bulk: it makes none a tank
    const sets = match(index, query).sets.map(keys => new Set(telling(keys).map(k => all.indexOf(k))));
    const burns = all.indexOf(`damage_${element.toLowerCase()}`);
    // All words in the name with one role: "magic break" is no "magic attacker" who is also a "breaker".
    const named = u => (u.roles.length ? u.roles : ['']).some(role => {
      const label = ` ${fold(`${u.n} ${role}`)}`;
      return words.every(w => label.includes(` ${w}`) || label.includes(` ${w.replace(/s$/, '')}`));
    });
    const fits = u => named(u) || sets.length > 0 && sets.every(set => u.has.some(d => set.has(d)));
    return index.units.filter(u => (status === 'any' || u.st === status) && (!role || u.roles.some(r => r.includes(role.toLowerCase()))) &&
      (!element || u.has.includes(burns)) && (!stars || u.max === Number(stars)) && fits(u));
  }

  /** Every dimension of one form with its place among the units that are out: {dims: {key: entry + r, tie}, form, unit, why}. A unit of the
   *  next two months gets the place it would take. `why` tells why a form has no places. */
  async places(id, stars = 0) {
    const [unit, ranks] = await Promise.all([this.get(`units/${id}.json`), this.ranks(), this.load()]);
    const row = this.units.get(id), form = formOf(unit, stars || row.max), dims = {};
    const why = form.late ? 'its numbers will not stay' : form.s !== formOf(unit, row.max).s ? 'only the highest form that a unit has now or comes out with is ranked' :
      row.placeAll ? '' : row.st === 'files' ? 'it has no release date' : 'it is ranked when it is out, or from two months before a patch brings it as a new unit';
    for (const key of Object.keys(this.index.dims)) {
      const e = form.dims[key];
      if (!e) continue;
      const others = (ranks.dims[key] ?? []).filter(x => x.id !== id);
      dims[key] = why ? { ...e } : { ...e, r: placeOf(others, e.s), tie: 1 + others.filter(x => x.s === e.s).length };
    }
    return { unit, form, dims, why };
  }

  /** Dimensions that a text means, such as "def break", "cure", "imperil fire"; the best first. */
  async dimensions(text = '') { return (await this.meant(text)).keys; }

  /** The same with `full`: whether every word was understood. */
  async meant(text = '') { return match(await this.load(), text); }
}

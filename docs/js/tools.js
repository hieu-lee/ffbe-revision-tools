// Tools for language models that visit the page (WebMCP). Answers are short: names, numbers and ids, no prose.
import { ELEMENTS, PARTS, STATUS, TARGETS, amount, best, highest, plural, signed, uptime } from './lib.js';

const text = (description, more = {}) => ({ type: 'string', description, ...more });
const count = (description, standard, maximum = 50) => ({ type: 'integer', minimum: 1, maximum, default: standard, description });
const flag = description => ({ type: 'boolean', default: false, description });
const list = (items, description) => ({ type: 'array', items, description });
const limited = (n, standard, most = 50) => Math.min(most, Math.max(1, Math.floor(Number(n) || standard)));

/** Tools: {name, title, description, input, output, run(input)}. `open(address)` shows a page of the site. */
export function tools(library, open = () => {}) {
  const many = x => [x ?? []].flat(); // some callers send one name instead of a list
  const need = async name => {
    const unit = await library.find(name);
    if (!unit) throw new Error(`No unit is called "${name}". search_units finds names.`);
    return unit;
  };
  const needAll = (names, least) => {
    if (many(names).length < least || many(names).length > 6) throw new Error('Name two to six units, e.g. {"units": ["Vaan", "Sakura"]}.');
    return Promise.all(many(names).map(need));
  };
  const needDims = async wanted => {
    const { keys, full, sets } = await library.meant(wanted);
    if (!keys.length) throw new Error(`No dimension fits "${wanted}". list_dimensions names them all.`);
    return Object.assign(keys, { all: sets.length > 1 ? sets.map(s => s[0]) : keys.slice(0, full ? undefined : 1), guess: full ? {} : { note: `no dimension has all the words of "${wanted}"; these come closest` } });
  };
  const head = u => ({ id: u.id, name: u.n, stars: u.min === u.max ? `${u.max}` : `${u.min}-${u.max}`, status: STATUS[u.st], ...(u.date && { date: u.date }),
    ...(u.next && { awakens: u.next.map(([s, d]) => `${s}★ ${d}`) }), roles: u.roles, ...(u.place && { overall: u.place }), ...(u.placeAll && !u.place && { overall_with_planned: u.placeAll }),
    ...(u.placeAll && { team_gets_stronger_by: signed(u.worth) }),
    ...(u.away && { gone_since: u.away }),
    ...(u.st !== 'now' && { warning: 'not released yet; the numbers are from the game files and may change' }),
    ...(u.early && { warning: 'the numbers were read from the game before its release and may have changed' }),
    ...(u.stale && { warning: 'an update changed this unit after these numbers were read' }),
    ...(u.nodata && { warning: 'out, but its skills are not known here yet' }),
    ...(u.late && { warning: LATE }) });
  const LATE = 'the game files hold numbers from the end of the original game; expect it to be much weaker, so it is not ranked';
  const line = (dim, e) => ({ ...(e.r && { rank: e.r }), ...(e.tie > 1 && { shared_by: e.tie }), value: amount(dim, e.v), uptime: uptime(e), skill: e.by, target: TARGETS[e.to],
    ...(e.t && e.src !== 'trait' && { turns: e.t >= 99 ? 'until KO' : e.t }), ...(e.mp && { mp: e.mp }), ...(e.g && { limit_crystals: e.g }), ...(e.cd && { every_turns: e.cd }), ...(e.note && { note: e.note }),
    ...(e.max && { highest: highest(dim, e) }) });
  const ranking = async (key, limit, planned) => {
    const [ranks, index] = await Promise.all([library.ranks(planned), library.load()]);
    const rows = ranks.dims[key] ?? [], dim = index.dims[key], place = Object.keys(index.dims).indexOf(key);
    const others = rows.length ? 0 : index.units.filter(u => !u.placeAll && u.has.includes(place)).length;
    return { dimension: key, name: `${index.groups[dim.g]}: ${dim.n}`, units_with_it: rows.length, of: planned ? ranks.all : ranks.now,
      ...(!rows.length && !planned && dim.hasAll && { also_in_next_months: `${plural(dim.hasAll, 'unit')} of the next two months; include_planned ranks them` }),
      ...(others && { also_without_rank: `${plural(others, 'unit')} without a rank; search_units names them` }),
      top: rows.slice(0, limit).map(e => ({ unit: library.units.get(e.id).n, ...(library.units.get(e.id).st !== 'now' && { not_out_before: library.units.get(e.id).date }), ...line(dim, e) })) };
  };

  return [{
    name: 'search_units', title: 'Search units',
    description: 'Find units of FFBE ReVision by name, role, element, stars or status, or by an effect they have, e.g. "dispel".',
    input: { query: text('Part of a name, or an effect such as "lightning imperil"'), role: text('e.g. healer, support, breaker, magic attacker, physical tank'),
      element: text('Element the unit deals damage with', { enum: ELEMENTS }), stars: { type: 'integer', minimum: 1, maximum: 7, description: 'Highest stars it has today' },
      status: text('now = can be used today, soon = has a release date, files = in the game files without a date', { enum: ['now', 'soon', 'files', 'any'], default: 'any' }), limit: count('Units to return', 10) },
    output: { found: { type: 'integer' }, units: list({ type: 'object' }) },
    async run({ limit, ...filter }) {
      const found = await library.search(filter);
      return { found: found.length, units: found.slice(0, limited(limit, 10)).map(head) };
    },
  }, {
    name: 'get_unit', title: 'Get a unit',
    description: 'One unit. short: how much stronger a team gets with it and by what (damage, support, defence, healing, control), the build that does it, highlights and its best ranks. full: also stats, equipment, every skill with numbers, and its rank in every dimension (long).',
    input: { unit: text('Name or id'), detail: text('How much to return', { enum: ['short', 'full'], default: 'short' }), stars: { type: 'integer', minimum: 1, maximum: 7, description: 'Another form, e.g. 6 for one that comes later' } },
    needs: ['unit'], output: { name: { type: 'string' }, highlights: list({ type: 'string' }), ranks: { type: 'object' } },
    async run({ unit, detail = 'short', stars: wanted = 0 }) {
      const stars = Number(wanted) || 0;
      const u = await need(unit);
      if (u.nodata) return { ...head(u), highlights: [], ranks: {} };
      const { unit: file, form, dims, why } = await library.places(u.id, stars);
      const { dims: all } = library.index, own = form.s !== u.max;
      const keys = detail === 'full' ? Object.keys(dims).sort((a, b) => dims[a].r - dims[b].r || all[b].main - all[a].main) : !why ? best(dims, all) : own || !u.hl ? Object.keys(dims).filter(k => all[k].main) : []; // else the highlights tell them
      const brief = k => `${!why ? `#${dims[k].r}${dims[k].tie > 1 ? ` (${dims[k].tie} share it)` : ''}: ` : ''}${amount(all[k], dims[k].v)}, ${uptime(dims[k])}, ${dims[k].by}`;
      const out = { ...head({ ...u, late: form.late, ...(own && { place: 0, placeAll: 0 }) }), ...(stars && { form: `${form.s}★` }), ...(stars && form.s !== stars && { note: `no numbers of a ${stars}★ form, only ${file.forms.map(f => `${f.s}★`).join(', ')}` }), ...(why ? { not_ranked: why } : { ranked_among: `${library.index.now} units that are out${u.st === 'now' ? '' : ', as if it were out today'}` }),
        ...(u.placeAll && !own && { worth: Object.fromEntries(PARTS.map((p, i) => [p, signed(u.parts[i])])), build: u.build.join(', '), other_builds: u.others, in_ten_turns: u.does.map(([n, x]) => `${n} ${x}x`), ...(u.note && { about_its_place: u.note }) }), highlights: own ? [] : u.hl ?? [], ranks: Object.fromEntries(keys.map(k => [k, brief(k)])) };
      if (detail !== 'full') return out;
      const say = s => `${s.n}${s.level ? ` (${s.stars ? `${s.stars}★ ` : ''}level ${s.level})` : ''}${s.mp ? ` ${s.mp} MP` : ''}${s.needs ? ` (needs ${s.needs})` : ''}: ${words(s)}`;
      const words = s => [...s.lines.map(([to, x]) => (to && to !== 'self' ? `${TARGETS[to]}: ${x}` : x)), ...(s.sub ?? []).map(x => `[${[x.how, x.needs && `needs ${x.needs}`, x.n].filter(Boolean).join(': ')}: ${words(x)}]`)].join('; ');
      const resists = Object.entries({ ...form.elements, ...form.states });
      return { ...out, level: form.level, stats: Object.fromEntries(Object.entries(form.stats).map(([k, [v, pots]]) => [k, `${v}+${pots} pots`])), equipment: form.equip,
        ...(resists.length && { resists: Object.fromEntries(resists.map(([k, v]) => [k, `${v}%`])) }),
        limit_burst: `${form.burst.n}, ${form.burst.gauge} crystals: ${words(form.burst)}`, skills: file.skills.filter(s => s.stars <= form.s).map(say),
        ...(file.trust && { trust_reward: `${file.trust.n} (${file.trust.type}): ${file.trust.lines.join('; ')}` }) };
    },
  }, {
    name: 'rank_dimension', title: 'Ranking of a dimension',
    description: 'The best units in one dimension, e.g. "magic", "break_def", "heal", "buff_atk", "imperil_fire", "sustained". Value, uptime (share of 20 turns with MP counted), skill, target, cost.',
    input: { dimension: text('Key from list_dimensions, or words such as "def break"'), limit: count('Places to return', 10), include_planned: flag('Rank with the units of the next two months, in the form they come out with') },
    needs: ['dimension'], output: { dimension: { type: 'string' }, of: { type: 'integer' }, top: list({ type: 'object' }) },
    async run({ dimension, limit, include_planned = false }) {
      const keys = await needDims(dimension);
      return { ...keys.guess, ...await ranking(keys[0], limited(limit, 10), include_planned) };
    },
  }, {
    name: 'who_gives', title: 'Who gives an effect',
    description: 'Units that give an effect, in words: "dispel", "cure", "def break", "fire resistance", "poison", "raise". Returns every dimension that fits, each with its best units.',
    input: { effect: text('The effect'), limit: count('Units for each dimension', 5), include_planned: flag('Also the units of the next two months, in the form they come out with') },
    needs: ['effect'], output: { results: list({ type: 'object' }) },
    async run({ effect, limit, include_planned = false }) {
      const keys = await needDims(effect), { dims } = library.index, empty = k => !dims[k][include_planned ? 'hasAll' : 'has'];
      keys.sort((a, b) => empty(a) - empty(b));
      return { ...keys.guess, results: await Promise.all(keys.slice(0, 6).map(k => ranking(k, limited(limit, 5), include_planned))), ...(keys.length > 6 && { more_dimensions: keys.slice(6) }) };
    },
  }, {
    name: 'compare_units', title: 'Compare units',
    description: 'Two to six units side by side: how much stronger a team gets with each, and rank, value and uptime in the dimensions that at least one of them has.',
    input: { units: { ...list({ type: 'string' }, 'Names or ids'), minItems: 2, maxItems: 6 }, dimensions: list({ type: 'string' }, 'Only these dimensions; without it the main ones') },
    needs: ['units'], output: { units: list({ type: 'object' }), dimensions: { type: 'object' } },
    async run({ units, dimensions }) {
      const asked = await needAll(units, 2), found = asked.filter(u => !u.nodata), without = asked.filter(u => u.nodata).map(u => u.n);
      const all = await Promise.all(found.map(u => library.places(u.id))), { dims } = library.index;
      const wanted = await Promise.all(many(dimensions).map(needDims)), notes = wanted.flatMap(k => k.guess.note ?? []);
      const keys = wanted.length ? [...new Set(wanted.flatMap(k => k.all))] : Object.keys(dims).filter(k => dims[k].main);
      return { ...(notes.length && { note: notes.join('; ') }), ...(without.length && { no_numbers_yet: without }), units: found.map((u, i) => ({ ...head(u), ...(all[i].why && { not_ranked: all[i].why }) })), dimensions: Object.fromEntries(keys.filter(k => all.some(x => x.dims[k])).map(k => [k, found.map((u, i) => {
        const e = all[i].dims[k];
        return e ? `${e.r ? `#${e.r}${e.tie > 1 ? ` (${e.tie} share it)` : ''} ` : ''}${amount(dims[k], e.v)}, ${uptime(e)}` : '-';
      })])) };
    },
  }, {
    name: 'new_units', title: 'New and coming units', quotes: true, // texts of the project's pages
    description: 'What is new in the game, what recent updates changed, and the next patches with their units and highlights. Units that come within two months have the ranks they would take today.',
    input: { patches: count('Coming patches to return', 2, 8) }, output: { new: list({ type: 'object' }), next: list({ type: 'object' }) },
    async run({ patches }) {
      const [n] = await Promise.all([library.get('new.json'), library.load()]);
      const brief = u => ({ ...head(library.units.get(u.id)), highlights: u.hl ?? [], ...(u.top && { best_ranks: u.top.slice(0, 5).map(([k, r, tie]) => `#${r}${tie > 1 ? ` shared by ${tie}` : ''} ${k}`) }) });
      return { game_files_of: n.tables, new_since: n.latest, new: n.units.map(brief), recent_changes: n.history.slice(0, 12).map(e => `${e.d} ${e.n} ${e.x}`),
        next: n.next.slice(0, limited(patches, 2, 8)).map(p => ({ date: p.date, patch: p.name, units: p.units.map(brief), awakenings: p.stars.map(([id, s]) => `${library.units.get(id).n} ${s}★`), other: p.other })) };
    },
  }, {
    name: 'list_dimensions', title: 'List the dimensions', description: 'Every dimension units are ranked in: key, name, how many units have it, and who leads.',
    input: { group: text('Only one group, e.g. damage, buff, break, heal, cleanse, mitigate') }, output: { groups: { type: 'object' } },
    async run({ group = '' }) {
      const [ranks, { dims, groups }] = await Promise.all([library.ranks(), library.load()]), out = {};
      for (const [k, d] of Object.entries(dims)) {
        if (group && d.g !== group && !groups[d.g].toLowerCase().includes(group.toLowerCase())) continue;
        const first = ranks.dims[k]?.[0];
        (out[d.g] ??= []).push(`${k}: ${d.n}, ${d.has} units${first ? `, best ${library.units.get(first.id).n}${first.tie ? ` and ${first.tie - 1} more` : ''}` : ''}`);
      }
      return { groups: out };
    },
  }, {
    name: 'open_page', title: 'Show a page to the user', changes: true,
    description: 'Open a unit, a ranking, a comparison or the news on the site, so that the user sees it.',
    input: { unit: text('Name or id of a unit'), dimension: text('Dimension to show the ranking of'), compare: { ...list({ type: 'string' }, 'Two to six units to compare'), maxItems: 6 } }, output: { address: { type: 'string' } },
    async run({ unit, dimension, compare }) {
      const keys = many(compare).length || unit || !dimension ? undefined : await needDims(dimension);
      const address = many(compare).length ? `#/compare?u=${(await needAll(compare, 1)).map(u => u.id).join()}` : unit ? `#/unit/${(await need(unit)).id}` :
        keys ? `#/rank/${keys[0]}` : '#/';
      open(address);
      return { address, ...keys?.guess };
    },
  }];
}

const schema = (properties, required = []) => ({ type: 'object', properties, ...(required.length && { required }) });

/** Offer the tools to the browser. The draft of December 2026 has window.toolManager; Chrome's trial still has document.modelContext, and older
 *  versions navigator.modelContext. Returns the name of the one that was used, '' without any. */
export async function register(all, scope = globalThis) {
  const execute = tool => input => tool.run(input ?? {});
  if (scope.toolManager?.registerTool) {
    await Promise.all(all.map(t => scope.toolManager.registerTool({ name: t.name, execute: execute(t), naturalLanguageProperties: { title: t.title, description: t.description,
      inputSchema: schema(t.input, t.needs), outputSchema: schema(t.output), annotations: { effectHint: t.changes ? 'modifies' : 'none', outputTrustHint: t.quotes ? 'untrusted' : 'trusted', audienceHint: 'user' } } })));
    return 'toolManager';
  }
  const context = scope.document?.modelContext ?? scope.navigator?.modelContext;
  if (!context?.registerTool) return '';
  await Promise.all(all.map(t => context.registerTool({ name: t.name, title: t.title, description: t.description, inputSchema: schema(t.input, t.needs),
    annotations: { readOnlyHint: !t.changes, untrustedContentHint: Boolean(t.quotes) }, execute: execute(t) })));
  return 'modelContext';
}

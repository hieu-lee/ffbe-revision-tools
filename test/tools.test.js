// The tools for language models, and the questions behind them, on the real units as they were on the day of test/status.json.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { Library, amount, placeOf, signed } from '../docs/js/lib.js';
import { register, tools } from '../docs/js/tools.js';
import { match } from '../docs/js/words.js';

const here = name => fileURLToPath(new URL(name, import.meta.url)), folder = mkdtempSync(join(tmpdir(), 'ffbe-'));
execFileSync('python3', [here('frozen.py'), folder]);
after(() => rmSync(folder, { recursive: true }));
const read = async path => JSON.parse(await readFile(path.startsWith('units/') ? here(`../docs/data/${path}`) : join(folder, path), 'utf8'));
const library = new Library(read), opened = [];
const all = tools(library, address => opened.push(address));
const call = (name, input = {}) => all.find(t => t.name === name).run(input);
const index = await library.load(), ranks = await library.ranks();

test('the page finds the same places as the published ranking', async () => {
  for (const u of index.units.filter(x => x.place).slice(0, 25)) {
    const { dims } = await library.places(u.id);
    for (const [key, e] of Object.entries(dims)) {
      const row = ranks.dims[key].find(x => x.id === u.id);
      assert.deepEqual([e.r, e.tie], [row.r, row.tie ?? 1], `${u.n}, ${key}`);
    }
  }
});

test('a planned unit gets the places foretold in the index', async () => {
  const u = index.units.find(x => x.st === 'soon' && x.top?.length);
  const { dims } = await library.places(u.id);
  for (const [key, rank] of u.top) assert.equal(dims[key].r, rank);
});

test('equal scores share a place', () => {
  const rows = [90, 50, 50, 10].map(s => ({ s }));
  assert.deepEqual([90, 50, 10, 5, 100].map(s => placeOf(rows, s)), [1, 2, 4, 5, 1]);
});

test('values are written with their unit', () => {
  assert.deepEqual([[{ u: '%' }, 40], [{ u: 'dmg' }, 5452], [{ u: 'of 8' }, 6], [{ u: 'x' }, 2], [{ u: '' }, 1]].map(([d, v]) => amount(d, v)), ['40%', '5,452', '6 of 8', '2x', 'yes']);
});

test('a higher value for fewer units says so', async () => {
  const { top } = await call('rank_dimension', { dimension: 'heal', limit: 5 });
  assert.match(top.find(x => x.unit === 'Fina').highest, /for one ally with Curada, every turn$/);
});

test('units are found by name, part of a name, id and accent', async () => {
  assert.equal((await library.find('vaan')).n, 'Vaan');
  assert.equal((await library.find('lenna')).n, 'Lenna (FFV)');
  assert.equal((await library.find('21200010-vaan')).n, 'Vaan');
  assert.equal((await library.find('knight noel')).n, 'White Knight Noel');
  assert.equal(await library.find('nobody of this name'), null);
});

test('words lead to dimensions', async () => {
  const first = async text => (await library.dimensions(text))[0];
  assert.deepEqual(await Promise.all(['def break', 'dispel', 'esuna', 'imperil fire', 'fire resistance', 'magic damage', 'provoke', 'ATK buff', 'break_mag', 'magic break', 'magic buff', 'cure poison', 'auto revive', 'raise', 'restore hp', 'hp regen', 'restore mp', 'physical damage reduction', 'magic resistance', 'damage mitigation'].map(first)),
    ['break_def', 'dispel', 'cure', 'imperil_fire', 'resist_fire', 'magic', 'provoke', 'buff_atk', 'break_mag', 'break_mag', 'buff_mag', 'cure_poison', 'reraise', 'raise', 'heal', 'regen', 'mp', 'mitigate_physical', 'mitigate_magic', 'mitigate']);
  for (const nothing of ['magic resistance down', 'ignore defense', 'xyzzy', 'all', 'an', 'the best unit', '']) assert.deepEqual(await library.dimensions(nothing), [], nothing);
});

test('words mean the same when the window of planned units moves', () => {
  const none = { ...index, dims: Object.fromEntries(Object.entries(index.dims).map(([k, d]) => [k, { ...d, has: 0, hasAll: 0 }])) };
  for (const text of ['damage', 'reduce damage', 'killer', 'buffs', 'break immunity', 'imbue', 'resistance', 'cure']) assert.deepEqual(match(none, text), match(index, text), text);
});

test('every dimension is found by its own name, and so are its units', async () => {
  for (const [key, d] of Object.entries(index.dims)) {
    assert.equal((await library.dimensions(d.n))[0], key, d.n);
    if (d.has) assert.ok((await library.search({ query: d.n, status: 'now' })).length >= d.has, d.n);
  }
});

test('a unit is found by what it can do now, or when it comes out', async () => {
  assert.ok(!(await library.search({ query: 'raise' })).some(u => u.n === 'Fina'), 'Fina learns Raise at 6★');
  assert.ok(!(await library.search({ query: 'Vaan', stars: 6 })).some(u => u.n === 'Vaan') && (await library.search({ query: 'Vaan', stars: 5 }))[0].n === 'Vaan');
});

test('effects are asked for in many words', async () => {
  const asked = { 'lower def': 'break_def', 'reduce def': 'break_def', 'def down': 'break_def', 'increase atk': 'buff_atk', 'reduce magic damage': 'mitigate_magic', 'restores hp': 'heal',
    'resistance to fire': 'resist_fire', 'lower accuracy': 'accuracy_down', 'reduce damage': 'mitigate', 'dispel enemy': 'dispel', 'dispel enemy buffs': 'dispel', 'dispel breaks': 'cure_break', 'remove buffs': 'dispel', 'remove breaks': 'cure_break', 'beast killer': 'slayer_beasts',
    'cure ailments': 'cure', 'amplify fire': 'amp_fire', 'aoe damage': 'area', 'lower fire resistance': 'imperil_fire', 'lower magic': 'break_mag', 'raise magic': 'buff_mag', 'boost magic': 'buff_mag', 'lower attack': 'break_atk', 'ice weakness': 'imperil_ice', 'fire resistance': 'resist_fire', 'poison': 'inflict_poison', 'dual cast': 'multicast', 'dualcast': 'multicast', 'break immunity': 'ward_break', 'prevent breaks': 'ward_break', 'aoe heal': 'heal', 'party heal': 'heal', 'group buff': 'buff_atk', 'hp boost': 'stat_hp', 'boost hp': 'stat_hp', 'inflict status ailments': 'inflict_poison', 'inflict sleep': 'inflict_sleep', 'cause paralysis': 'inflict_paralysis', 'magic defense break': 'break_spr', 'increase magic defense': 'buff_spr', 'magic attack buff': 'buff_mag', 'lower enemy resistance': 'imperil_best',
    'full heal': 'heal', 'full break': 'break_all', 'remove stat debuffs': 'cure_break', 'prevent stat breaks': 'ward_break', 'cleanse debuffs': 'cure_break', 'hp recovery': 'heal', 'auto reraise': 'reraise',
    'prevent death': 'survive', 'death resistance': 'survive', 'heal poison': 'cure_poison', 'heal': 'heal', 'boost all stats': 'buff_atk', 'stat buffs': 'buff_atk', 'lower all stats': 'break_all', 'reduce fire damage': 'resist_fire', 'fire damage': 'damage_fire', 'heal over time': 'regen', 'auto refresh': 'auto_mp', 'mp regen': 'refresh', 'draw attacks': 'provoke', 'dodge': 'evade_physical',
    'lb fill': 'gauge', 'remove debuffs': 'cure_break', 'buff removal': 'dispel', 'instant death': 'ko', 'paralyze': 'inflict_paralysis', 'holy damage': 'damage_light', 'dps': 'sustained', 'poison immunity': 'immune_poison',
    'raise resistance': 'resist_all', 'raises resistance': 'resist_all', 'fire resistance up': 'resist_fire', 'raise mitigation': 'mitigate', 'increase fire damage': 'amp_fire', 'fire res down': 'imperil_fire', 'fire res': 'resist_fire', 'reduce damage from demons': 'guard_race', 'less damage from dragons': 'guard_race', 'magic tank': 'cover_magic', 'physical tank': 'cover_physical', 'magic barrier': 'barrier', 'fire immunity': 'resist_fire', 'demon resistance': 'guard_race', 'limit break': 'burst', 'limit break damage': 'burst', 'life steal': 'drain', 'reflect magic': 'reflect', 'hp barrier': 'barrier', 'aggro': 'provoke', 'power break': 'break_atk', 'armor break': 'break_def', 'mental break': 'break_spr', 'critical rate': 'critical', 'immune to physical damage': 'mitigate_physical', 'damage all enemies': 'area', 'all enemies damage': 'area', 'cure def break': 'cure_break', 'remove atk down': 'cure_break', 'remove magic break': 'cure_break', 'def break resistance': 'ward_break', 'prevent def break': 'ward_break', 'demon damage resistance': 'guard_race', 'evade physical attacks': 'evade_physical', 'protect from magic attacks': 'mitigate_magic', 'aoe attack': 'area', 'magic attacks': 'magic', 'fire attack': 'damage_fire', 'attack buff': 'buff_atk', 'increase attack': 'buff_atk', 'increase magic attack': 'buff_mag', 'lower magic attack': 'break_mag', 'barfire': 'resist_fire', 'counter attack': 'counter_physical', 'resist demons': 'guard_race', 'petrify resistance': 'immune_petrify', 'hit all enemies': 'area', 'attack all': 'area', 'damage to demons': 'slayer_demons', 'more damage to dragons': 'slayer_dragons' };
  for (const [text, key] of Object.entries(asked)) assert.equal((await library.dimensions(text))[0], key, text);
});

test('search_units filters and counts', async () => {
  const { found, units } = await call('search_units', { role: 'healer', status: 'now', limit: 3 });
  assert.ok(found > 3 && units.length === 3 && units.every(u => u.roles.includes('healer') && u.status === 'out now'));
  for (const [query, key] of [['raise', 'raise'], ['mag buff', 'buff_mag'], ['dispels', 'dispel'], ['hp regen', 'regen'], ['magic break', 'break_mag']]) {
    const { units: givers } = await call('search_units', { query, status: 'now', limit: 50 });
    assert.deepEqual(givers.map(u => u.id).sort(), ranks.dims[key].map(e => e.id).sort(), query);
  }
  assert.ok((await call('search_units', { query: 'physical attackers', status: 'now' })).found > 10 && (await call('search_units', { query: 'dispel buffs', status: 'now' })).found > 5);
  const tanks = (await call('search_units', { query: 'tank', status: 'now', limit: 50 })).found;
  assert.ok(tanks >= (await call('search_units', { role: 'tank', status: 'now', limit: 50 })).found && tanks < ranks.now / 2, 'not every unit with HP and DEF');
  const stona = (await call('search_units', { query: 'cure petrify', status: 'now', limit: 50 })).units.map(u => u.name);
  assert.ok(stona.includes('Santa Roselia') && !stona.includes('Clyne'), 'Esuna does not cure it');
  const both = (await call('search_units', { query: 'def and spr buff', status: 'now', limit: 50 })).units.map(u => u.id).sort();
  assert.deepEqual(both, ranks.dims.buff_def.map(e => e.id).filter(id => ranks.dims.buff_spr.some(e => e.id === id)).sort(), 'who gives both');
  assert.deepEqual((await library.dimensions('fire and ice imperil')).slice(0, 2), ['imperil_fire', 'imperil_ice']);
  assert.ok((await call('search_units', { query: 'healing', status: 'now' })).found > 20, 'though a unit is called Healing Avatar');
  assert.ok((await call('search_units', { query: 'killer', status: 'now' })).found > 5, 'the name of a group');
  assert.ok((await call('search_units', { query: 'dispel', status: 'files' })).found > 50, 'also units that are not ranked');
});

test('get_unit is short unless asked for everything', async () => {
  const short = await call('get_unit', { unit: 'Vaan' }), full = await call('get_unit', { unit: 'Vaan', detail: 'full' });
  assert.ok(JSON.stringify(short).length < 2000 && !short.skills);
  assert.ok(short.ranks.break_def.startsWith('#'));
  assert.equal(short.build, index.units.find(u => u.n === 'Vaan').build.join(', '));
  assert.deepEqual(short.other_builds, index.units.find(u => u.n === 'Vaan').others);
  assert.ok(full.skills.some(s => s.startsWith('Full Break (5★ level 80) 14 MP: one enemy: ')));
  assert.match(full.stats.hp, /^\d+\+900 pots$/);
  assert.equal((await call('get_unit', { unit: 'Duane', detail: 'full' })).resists.dark, '50%');
  assert.ok((await call('get_unit', { unit: 'Noctis', detail: 'full', stars: 7 })).skills.some(s => / \(needs .+\): /.test(s)), 'it says what a skill needs');
  for (const { n, id, top } of index.units.filter(u => u.top)) assert.deepEqual(Object.keys((await call('get_unit', { unit: id })).ranks), top.map(([k]) => k), `${n}: the places of its card`);
  const later = await call('get_unit', { unit: 'Vaan', stars: 6 });
  assert.equal(later.form, '6★');
  assert.equal((await call('get_unit', { unit: 'Vaan', stars: '6' })).note, undefined);
  assert.match((await call('get_unit', { unit: 'Vaan', stars: 1 })).note, /no numbers of a 1★ form/);
  await assert.rejects(call('get_unit', { unit: 'nobody of this name' }), /search_units/);
});

test('the list of dimensions says when many are best', async () => {
  const { groups } = await call('list_dimensions', { group: 'utility' });
  assert.match(groups.utility.find(x => x.startsWith('libra:')), /^libra: Libra, \d+ units, best .+ and \d+ more$/);
});

test('a unit whose numbers will not stay is not ranked', async () => {
  const u = index.units.find(x => x.late), got = await call('get_unit', { unit: u.id });
  assert.match(got.warning, /not ranked/);
  assert.ok(!got.ranked_among && !u.top);
  const early = await call('get_unit', { unit: 'Lightning', stars: 5 });
  assert.ok(/not released yet/.test(early.warning) && early.not_ranked, 'its 5★ form has early numbers');
});

test('what is not out within two months has values without places', async () => {
  for (const input of [{ unit: 'Fryevia' }, { unit: 'Warrior of Light', stars: 6 }, { unit: 'Vaan', stars: 6 }]) {
    const got = await call('get_unit', { ...input, detail: 'full' });
    assert.ok(got.not_ranked && !got.ranked_among && Object.values(got.ranks).length > 10 && !Object.values(got.ranks).some(x => x.startsWith('#')), JSON.stringify(input));
  }
  const short = await call('get_unit', { unit: 'Warrior of Light', stars: 6 });
  assert.match(short.ranks.break_def, /^45%, /, 'the values of the form that was asked for');
  const undated = await call('get_unit', { unit: index.units.find(u => u.st === 'files' && !u.late).id });
  assert.ok(/no release date/.test(undated.not_ranked) && Object.values(undated.ranks).length && !Object.values(undated.ranks).some(x => x.startsWith('#')));
  const { units } = await call('compare_units', { units: ['Fryevia', 'Vaan', 'Ling'] });
  assert.deepEqual(units.map(u => Boolean(u.not_ranked)), [true, false, false]);
  const { next } = await call('new_units', { patches: 8 });
  assert.deepEqual(next.map(p => p.units.every(u => u.best_ranks || /not ranked/.test(u.warning))), [true, true, true, true, true]);
  const light = await call('get_unit', { unit: 'Warrior of Light' });
  assert.match(light.ranked_among, /as if it were out today/);
  assert.match(`${light.warning} ${light.about_its_place}`, /not released yet.*same skill as Vaan's/);
  assert.match((await call('get_unit', { unit: 'White Knight Noel', stars: 7 })).warning, /not ranked/, 'also a later form of a unit that is out');
});

test('a unit tells how much stronger a team gets, and by what', async () => {
  const vaan = await call('get_unit', { unit: 'Vaan' });
  assert.equal(vaan.overall, 1 + index.units.filter(u => u.st === 'now' && u.worth > parseInt(vaan.team_gets_stronger_by, 10)).length);
  assert.deepEqual(Object.keys(vaan.worth), ['damage', 'support', 'defence', 'healing', 'control']);
  assert.ok(Math.abs(Object.values(vaan.worth).reduce((n, x) => n + parseInt(x, 10), 0) - parseInt(vaan.team_gets_stronger_by, 10)) <= 3, 'the parts make the whole');
  assert.match(vaan.in_ten_turns[0], /^Full Break \d/);
  const later = await call('get_unit', { unit: 'Vaan', stars: 6 });
  assert.deepEqual([later.worth, later.overall, later.team_gets_stronger_by], [undefined, undefined, undefined], 'these are of his 5★ form');
  assert.match((await call('get_unit', { unit: index.units.find(u => u.st === 'files' && !u.late).id })).warning, /not released yet/);
  assert.deepEqual([-4, 0, 130].map(signed), ['-4%', '0%', '+130%']);
});

test('rankings, givers, comparisons', async () => {
  const { top, of } = await call('rank_dimension', { dimension: 'magic', limit: 3 });
  assert.deepEqual([top.length, top[0].rank, of], [3, 1, ranks.now]);
  const planned = await call('rank_dimension', { dimension: 'magic', include_planned: true });
  assert.ok(planned.of > ranks.now && !planned.top.some(x => x.unit === 'Fryevia'), 'she comes after the next two months');
  const cover = (await call('rank_dimension', { dimension: 'cover_physical', include_planned: true })).top.find(x => x.unit === 'Warrior of Light');
  assert.deepEqual([cover.not_out_before, cover.value, cover.target], ['2027-01-16', '30%', 'one ally'], 'not the cover of his 6★ form');
  const { results } = await call('who_gives', { effect: 'dispel', limit: 2 });
  assert.equal(results[0].dimension, 'dispel');
  assert.ok((await call('who_gives', { effect: 'damage' })).results.every(r => r.units_with_it), 'what nobody has does not push out the rest');
  const today = await call('rank_dimension', { dimension: 'drops' }), soon = await call('rank_dimension', { dimension: 'drops', include_planned: true });
  assert.deepEqual([today.also_in_next_months, soon.units_with_it, soon.also_in_next_months], ['1 unit of the next two months; include_planned ranks them', 1, undefined]);
  assert.match((await call('who_gives', { effect: 'reraise', include_planned: true })).results[0].also_without_rank, /^\d+ units without a rank/);
  await assert.rejects(call('who_gives', { effect: 'xyzzy' }), /list_dimensions/);
  assert.match((await call('who_gives', { effect: 'poison damage' })).note, /come closest/);
  assert.equal((await call('who_gives', { effect: 'def break' })).note, undefined);
  const { units, dimensions } = await call('compare_units', { units: ['Vaan', 'Sakura'], dimensions: ['def break', 'magic'] });
  assert.deepEqual(Object.keys((await call('compare_units', { units: ['Vaan', 'Sakura'], dimensions: ['buffs'] })).dimensions).sort(), ['buff_def', 'buff_mag', 'buff_spr']);
  assert.ok((await call('who_gives', { effect: 'cleanse' })).results.some(r => r.dimension === 'cure'), 'the key of a group');
  assert.ok('slayer_avians' in (await call('compare_units', { units: ['Vaan', 'Sakura'], dimensions: ['killers'] })).dimensions, 'a group means all of it');
  await assert.rejects(call('compare_units', { units: 'Vaan' }), /two to six units/);
  for (const [name, key] of [['compare_units', 'units'], ['open_page', 'compare']]) await assert.rejects(call(name, { [key]: index.units.slice(0, 7).map(u => u.id) }), /two to six units/, name);
  assert.match((await call('compare_units', { units: ['Chizuru', 'Vaan'], dimensions: ['dispel'] })).dimensions.dispel[0], /^#1 \(\d+ share it\) 100%/);
  const both = await call('compare_units', { units: ['Vaan', 'Sakura'], dimensions: ['def and spr buff'] });
  assert.deepEqual([Object.keys(both.dimensions), both.note], [['buff_def', 'buff_spr'], undefined]);
  assert.match((await call('compare_units', { units: ['Vaan', 'Sakura'], dimensions: ['poison damage'] })).note, /come closest/);
  assert.deepEqual([units.map(u => u.name), Object.keys(dimensions), dimensions.break_def[1]], [['Vaan', 'Sakura'], ['break_def', 'magic'], '-']);
});

test('news name the next patch, and a page can be opened', async () => {
  const { next, new: fresh } = await call('new_units', { patches: 1 });
  assert.equal(next.length, 1);
  assert.ok(fresh.length > 0 && Array.isArray(fresh[0].highlights));
  await call('open_page', { compare: ['Vaan', 'Sakura'] });
  assert.match(opened.at(-1), /^#\/compare\?u=\d{8},\d{8}$/);
  assert.deepEqual(await call('open_page', { dimension: 'dispel' }), { address: '#/rank/dispel' });
  assert.match((await call('open_page', { dimension: 'poison damage' })).note, /come closest/);
});

test('tools are offered in the form of the browser', async () => {
  const offered = [], scope = { toolManager: { registerTool: async t => offered.push(t) } };
  assert.equal(await register(all, scope), 'toolManager');
  const tool = offered.find(t => t.name === 'rank_dimension');
  assert.deepEqual([tool.naturalLanguageProperties.inputSchema.required, tool.naturalLanguageProperties.annotations.effectHint, tool.naturalLanguageProperties.outputSchema.type], [['dimension'], 'none', 'object']);
  assert.equal((await tool.execute({ dimension: 'heal', limit: 1 }, {})).top.length, 1);
  const older = [];
  assert.equal(await register(all, { document: { modelContext: { registerTool: async t => older.push(t) } } }), 'modelContext');
  assert.deepEqual([older.length, older[0].annotations.readOnlyHint, typeof older[0].inputSchema.properties], [all.length, true, 'object']);
  assert.deepEqual(offered.filter(t => t.naturalLanguageProperties.annotations.outputTrustHint === 'untrusted').map(t => t.name), ['new_units']);
  assert.equal(older.find(t => t.name === 'open_page').annotations.readOnlyHint, false);
  assert.equal(await register(all, {}), '');
});

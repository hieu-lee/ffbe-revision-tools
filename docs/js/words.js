// From the words of a person to the dimensions: "reduce def" is a DEF break, "esuna" cures, "beast killer" is a killer.
export const fold = text => text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[’']/g, '').replace(/[^a-z0-9★+]+/g, ' ').trim();

const SAME = {
  healing: 'heal', healer: 'heal', esuna: 'cure', attack: 'atk', defense: 'def', defence: 'def', spirit: 'spr', petrification: 'petrify', stone: 'petrify', paralyze: 'paralysis',
  confuse: 'confusion', thunder: 'lightning', lb: 'burst', evo: 'evocation', amplify: 'amp', revive: 'raise', mitigate: 'mitigation', resist: 'resistance', res: 'resistance', immunity: 'immune', nullify: 'immune', finish: 'finisher',
  aoe: 'area', status: 'ailment', phys: 'physical', magical: 'magic', slayer: 'killer', bird: 'avian', machina: 'machine', fairy: 'fairie', undead: 'reaper', regeneration: 'regen', tanking: 'tank',
  target: '', single: '', taunt: 'provoke', aggro: 'provoke', hate: 'provoke', threat: 'provoke', camo: 'camouflage', sustain: 'sustained', dodge: 'evasion', dodging: 'evasion', evade: 'evasion', shield: 'barrier', chaining: 'chain', summon: 'evocation', death: 'knockout', ko: 'knockout', kill: 'knockout',
  elemental: 'element', dps: 'sustained', holy: 'light', recover: 'heal', recovery: 'heal', resurrect: 'raise', resurrection: 'raise', dead: '', removal: 'remove', debuff: 'break', over: '', turn: '',
  party: '', group: '', whole: '', from: '', for: '', with: '', that: '', can: '', unit: '', best: '', good: '', skill: '', effect: '', cause: 'inflict', perfect: '', all: '', who: '', give: '', gives: '', team: '', ally: '', allie: '', enemy: '', enemie: '', to: '', of: '', the: '', a: '', an: '', and: '', it: '', is: '', against: '', by: '',
};
/** The words of a text in one form: without plural, and one word for one thing. */
export const stems = text => fold(text.replaceAll('_', ' ')).split(' ').map(w => SAME[w] ?? (/[^si]s$/.test(w) && w.length > 3 ? SAME[w.slice(0, -1)] ?? w.slice(0, -1) : w)).filter(Boolean);

const LESS = /^(reduce|lower|down|decrease|weaken|reduction|less)$/, MORE = /^(increase|raise|boost|up)$/, GONE = /^(remove|strip|cancel|clear|cleanse|heal)$/, SAFE = /^(prevent|anti|protect|protection|block|avoid|guard|safe|ward)$/,
  STATE = /^(ailment|poison|blind|sleep|silence|paralysis|confusion|disease|petrify|stop|charm|break|debuff)$/,
  RACE = /^(beast|avian|aquatic|demon|human|machine|dragon|fairie|insect|plant|reaper|race)$/,
  ELEMENT = /^(fire|ice|lightning|water|wind|earth|light|dark|element|elemental)$/;

// Words that belong together and mean something of their own.
const PHRASES = [
  // "evade physical attacks" is about those of the enemy, "attack up" is ATK, and any other "magic attack" is damage.
  [/^(?=.*\b(evad|evasion|dodg|counter|cover|protect|prevent|block|avoid|guard|mirage|mitigat))(.*)\battacks?\b/, '$2'], [/\b(draw|attract|provoke)s? (physical |magic(al)? )?(attacks?|aggro)\b/, 'provoke'],
  [/^(?!.*\b(buff|break|debuff|up|down|boost|increase|raise|more|lower|reduce|decrease|weaken|less)s?\b)(.*\b(aoe|area|physical|phys|magic|magical|hybrid|jump|esper|lb|limit burst|fire|ice|lightning|thunder|water|wind|earth|light|holy|dark|elemental))[ -]attacks?\b/, '$2 damage'],
  [/\blimit breaks?\b/, 'limit burst'], [/\b(life ?steal|(hp )?leech|vampire)\b/, 'drain'], [/\bhp (barrier|shield)\b/, 'barrier'], [/\breflect(s|ing)? magic\b/, 'reflect'], [/\btrue damage\b/, 'fixed damage'],
  [/\bpower break/, 'atk break'], [/\barmou?r break/, 'def break'], [/\bmental break/, 'spr break'], [/\bcrit(ical)?( hits?)? rate\b/, 'critical'],
  [/\bbar[ -]?(fire|ice|lightning|thunder|water|wind|earth|light|dark)\b/, '$1 resistance'], [/\bmagic(al)? def(en[sc]e)?\b/, 'spr'], [/\bmagic(al)? (attack|atk)(?= (buff|break|up|down))/, 'mag'], [/\bfull(?! break)\b/, ''],
  [/\bauto[ -]?(raise|reraise|revive|life)\b/, 'reraise'], [/\b(dual|double|w)[ -]?cast(ing)?\b/, 'multicast'], [/\b(heal(ing)? (over time|each turn|per turn)|hot|auto[ -]?(regen|heal))\b/, 'regen'],
  [/\bauto[ -]?refresh\b/, 'auto mp'], [/\bmp (regen(eration)?|over time|each turn|per turn)\b/, 'refresh'],
  [/\b(single|one)[ -]hit\b/, 'finisher'], [/\b(lb|limit burst) (fill|gauge|charge)\b/, 'gauge fill'], [/\b(esper )?orbs?\b/, 'esper gauge'], [/\b(percent|percentage|%) damage\b/, 'gravity'],
  [/\b(hit|attack|strike|damage)(s|ing)? all( enem(y|ies)| foes| targets)?$/, 'area'], [/\ball enem(y|ies) (damage|attack)s?\b/, 'area'], [/\b(break|low\w*|reduc\w*) all stats\b|\ball stats? (break|down)\b/, 'full break']];

/** The stems of a question. Some words mean another thing beside each other. */
export function asked(text) {
  let words = stems(PHRASES.reduce((t, [from, to]) => t.replace(from, to), text.toLowerCase()));
  const has = pattern => words.some(w => pattern.test(w)), change = (pattern, to) => { words = words.map(w => (pattern.test(w) ? to : w)).filter(Boolean); };
  if (has(/^dispel$/)) {
    if (has(/^(break|debuff)$/)) return ['cure', 'break'];
    change(/^(buff|effect)$/, '');
  }
  if (words.length === 2 && has(/^[hm]p$/) && (has(MORE) || has(/^buff$/))) return ['stat', words.find(w => /^[hm]p$/.test(w))]; // nobody raises them for others
  if (has(/^damage$/) && (has(ELEMENT) || has(/^burst$/))) change(MORE, 'amp');
  if (has(/^(resistance|mitigation|evasion|barrier|provoke|gauge|regen)$/)) change(MORE, ''); // "raise" is no revive here
  if (has(ELEMENT) && has(/^immune$/)) change(/^immune$/, 'resistance');
  if (has(LESS) && has(/^resistance$/) && has(/^(physical|magic)$/)) return []; // nobody does that, and mitigation is the opposite
  if (has(RACE) && has(/^(damage|resistance|mitigation)$/) || has(/^damage$/) && has(/^petrify$/)) { // that is "stone", a race too
    if (has(LESS) || has(/^(resistance|mitigation)$/)) return ['less', 'race'];
    change(MORE, '');
    change(/^damage$/, 'killer');
  }
  if (has(/^inflict$/)) change(/^ailment$/, ''); // the name of the group
  if (has(/^knockout$/) && (has(SAFE) || has(/^(immune|resistance|survive)$/))) return ['survive', 'deadly'];
  if (has(SAFE) && has(STATE)) change(SAFE, 'immune');
  if (has(/^(physical|magic)$/)) { change(SAFE, 'mitigation'); change(/^immune$/, 'mitigation'); }
  if (has(/^area$/) && words.length > 1 && !has(/^damage$/)) change(/^area$/, ''); // a heal for all is still a heal
  if (has(/^(atk|def|mag|spr|stat)$/) && has(/^(break|down|reduction|decrease)$/) || has(/^magic$/) && has(/^break$/)) {
    if (has(GONE) || has(/^cure$/)) return ['cure', 'break'];
    if (has(SAFE) || has(/^(immune|resistance)$/)) return ['immune', 'break'];
  }
  if (has(GONE) && (has(STATE) || has(/^buff$/) || !has(/^heal$/))) { // "heal poison" is a cure, "heal" is none
    if (has(/^buff$/) && !has(/^heal$/)) return ['dispel'];
    if (!has(/^buff$/)) change(GONE, 'cure');
  }
  if (has(/^stat$/) && !has(/^break$/) && (has(MORE) || has(/^buff$/))) return ['buff'];
  if (has(/^(cure|immune)$/)) change(/^stat$/, '');
  if (has(/^stat$/) && (has(LESS) || has(/^break$/))) return ['full', 'break'];
  if (has(/^magic$/) && (has(/^(break|buff)$/) || (has(LESS) || has(MORE)) && !has(/^(damage|resistance)$/))) change(/^magic$/, 'mag');
  if (has(/^restore$/)) change(/^restore$/, has(/^mp$/) ? '' : 'heal');
  if (has(/^(atk|def|mag|spr)$/)) { change(LESS, 'break'); change(MORE, 'buff'); }
  else if (has(ELEMENT) && has(/^(weakness|weak)$/) || has(LESS) && has(/^resistance$/) && !has(/^(physical|magic)$/)) { change(/^(weakness|weak|resistance)$/, ''); change(LESS, ''); words.push('imperil'); }
  else if (has(LESS) && has(ELEMENT)) { change(LESS, ''); change(/^damage$/, ''); words.push('resistance'); }
  else if (has(LESS) && !has(/^accuracy$/)) { change(LESS, ''); words.push('mitigation'); }
  else if (has(/^(physical|magic)$/)) change(/^resistance$/, 'mitigation');
  if (has(/^mitigation$/)) change(/^damage$/, '');
  if (has(/^(heal|regen)$/)) change(/^hp$/, '');
  return words;
}

/** The key of a group that a text names, such as "killer", "breaks" or "cleanse". A dimension of that name comes first. */
const groupOf = ({ dims, groups }, text) => {
  const words = asked(text), said = words.includes('area') ? [] : [stems(text), words].map(list => list.join(' ')).filter(Boolean); // "damage all enemies" is one dimension
  return dims[text] ? undefined : Object.keys(groups).find(g => g === text || [g, groups[g]].some(name => said.includes(stems(name).join(' '))));
};

/** The dimensions that have the most of these words, the best first: {keys, full}. full: they have all of them. */
function find({ dims, groups }, words) {
  const rows = Object.entries(dims).map(([key, d]) => {
    const own = new Set(stems(`${key} ${d.n}${d.g === 'ward' ? ' immune' : ''}`)), group = stems(groups[d.g]);
    const inOwn = words.filter(w => own.has(w)).length, all = words.filter(w => own.has(w) || group.includes(w)).length;
    return { key, all, inOwn, order: [inOwn, own.has(words.at(-1)) || group.includes(words.at(-1)), d.g !== 'own', d.hasAll > 0, d.main, d.g === 'inflict', -own.size].map(Number) };
  });
  const most = Math.max(...rows.map(r => r.all)), full = most === words.length;
  if (!most) return { keys: [], full: false };
  let found = rows.filter(r => r.all === most);
  if (full && found.some(r => r.inOwn === most)) found = found.filter(r => r.inOwn === most);
  if (!words.includes('own') && found.some(r => dims[r.key].g !== 'own')) found = found.filter(r => dims[r.key].g !== 'own'); // "MAG buff" asks for one for the team
  const compare = (a, b) => { const i = a.order.findIndex((x, n) => x !== b.order[n]); return i < 0 ? 0 : b.order[i] - a.order[i]; };
  return { keys: found.sort(compare).map(r => r.key), full };
}

const ALIKE = [/^(atk|def|mag|spr)$/, /^(fire|ice|lightning|water|wind|earth|light|dark)$/, /^(poison|blind|sleep|silence|paralysis|confusion|disease|petrify|stop|charm)$/];

/** Dimensions that a text means, the best first: {keys, full, sets}. full: they have all of its words. sets: lists of dimensions of which a unit
 *  needs one each, as in "fire and ice imperil". */
export function match(index, text) {
  const { dims, groups } = index, one = (keys, full = true) => ({ keys, full, sets: full ? [keys] : [] });
  if (dims[text]) return one([text]);
  const name = fold(text), named = Object.keys(dims).filter(k => [dims[k].n, `${groups[dims[k].g]} ${dims[k].n}`].some(n => fold(n) === name));
  if (named.length) return one(named);
  const words = asked(text), group = groupOf(index, text), weight = k => 2 * (dims[k].hasAll > 0) + dims[k].main;
  if (group) return one(Object.keys(dims).filter(k => dims[k].g === group).sort((a, b) => weight(b) - weight(a)));
  if (!words.length || words.some(w => /^(ignore|pierce)$/.test(w))) return one([], false); // part of an attack, no dimension: "def" alone would mislead
  const whole = find(index, words), several = ALIKE.map(kind => words.filter(w => kind.test(w))).find(list => list.length > 1);
  if (!whole.full && several) {
    const each = several.map(w => find(index, words.filter(x => x === w || !several.includes(x))));
    if (each.every(x => x.full)) return { keys: [...new Set([...each.map(x => x.keys[0]), ...each.flatMap(x => x.keys)])], full: true, sets: each.map(x => x.keys) };
  }
  return one(whole.keys, whole.full);
}

import { day, h, library } from '../ui.js';

const p = (...x) => h('p', null, ...x), a = (href, text) => h('a', { href }, text), ul = items => h('ul', { class: 'text' }, items.map(x => h('li', null, x)));

export default async function () {
  const { tables, now, all, unknown } = await library.load();
  return h('div', { class: 'prose' }, h('h1', null, 'How it works'),
    h('h2', null, 'Where the numbers come from'),
    ul([`Skills, stats, equipment and trust rewards: the tables of the game itself, as the ReVision app had them on ${day(tables)}. No number is typed by hand.`,
      h('span', null, 'Which units are out, their stars, release dates, changes by updates and the grades of the players: the public pages of ', a('https://jeu.ffberevival.fr/?lang=en', 'the project'), ', read several times a day by a scheduled job. It never talks to the game server.'),
      'When a unit comes out or an update changes it after the day of the tables, its page says so until the tables are read again.',
      'The game files already hold units that are not out. ReVision gave the units it has released their early numbers back. Some later units still have the numbers they got years after their release: they carry a warning and are not ranked.']),
    h('h2', null, 'Ranks'),
    ul([`A unit is ranked among the ${now} units that are out, each in the highest form it can have today at its highest level with all pots. "With the next two months" ranks ${all} units: also those that the schedule has for the next two months, in the form they come out with. An awakening counts from the day it is out. Units further away and later forms show their values without ranks.`,
      'The score of an effect is its value times its uptime times its reach. Reach is 1 for all allies or all enemies, 0.9 for all other allies or one enemy, 0.5 for one ally, 0.45 for one other ally, 0.25 for only itself. What only buffs, cures or wards the unit itself is no support and not ranked as such; its healing and protection of itself are. The effect with the best score counts, and a higher value that stands less often or reaches fewer is named beside it.',
      'Attacks are ranked by their damage alone. Their uptime is shown, and "Sustained damage" is the ranking that counts MP.',
      'Units with the same score share the place, and the next place counts them all: 1, 2, 2, 4. "=3" beside a place means that three units share it.',
      'The table of units first shows the main dimensions. There imperil is that of the best element, imbue the number of elements, and resistance the average of all eight.']),
    h('h2', null, 'Overall: how much stronger a team gets'),
    ul([h('span', null, h('b', null, 'Teams. '), `Each of the ${all} units joins 106 teams of a healer and four others, dealt out evenly from the ranked units; a healer takes the place of the healer. Each team meets one of 53 bosses of Story Season 1 and its first trials.`),
      h('span', null, h('b', null, 'Strength. '), 'The damage of the team in a turn, times how well it lasts through a fight of ten turns. +100% is twice as strong. Below zero the team is weaker than with a plain sixth unit of middle HP, DEF and SPR, most often because this one falls sooner.'),
      h('span', null, h('b', null, 'Plan. '), 'The unit spends its ten turns in the best way, with its MP, cooldowns and limit gauge. A song takes all of its turns. Traits are free. What protects only itself counts for the hits it takes.'),
      h('span', null, h('b', null, 'Together. '), 'Only the highest of equal buffs and breaks counts, whoever brings it. Attacks chain by the rules of the game, and the companion can be the same unit.'),
      h('span', null, h('b', null, 'Danger. '), 'Each boss is as strong as a middle team can just stand: its HP and heals last for the fight, or two units fall, whichever comes first. Healing at once after a bad turn, raising, curing and taking hits for weak units all count.')]),
    p('The stats, resistances and skills of the bosses are those of the original game, played by the rules in the files of ReVision. 7 of the 53 stand with others, which only attacks on all enemies hit as well; ordinary waves fall in a turn or so to any team and are left out. Assumed are ten turns, five turns of poison, two lost turns for an ailment, and a turn for an item that revives. Better equipment, espers and the Arena are not in it.'),
    h('h2', null, 'Uptime'),
    p('The share of 20 turns in which an effect stands when the unit does nothing but keep it up. It repeats the skill as soon as it has run out, if MP, cooldown and limit gauge allow.'),
    ul(['MP: the highest MP with pots and its own traits, plus what it restores by its own traits. No ethers, no help from others.', 'Limit gauge: 3 crystals a turn, more with traits that fill it. That is about 50 hits of the team a turn, a crystal for every third hit, shared by six units.',
      'Chance: an effect that works in 30% of the tries counts with 30%. A counter is tried once each turn, as if the unit was hit once by what it counters, and an effect that lasts can still stand from an earlier turn.', 'An effect of one moment, such as a heal, counts for the turn in which it is used. Singing and jumps keep the unit busy, which its text says.', 'Traits are always there, and those of one kind add up.', 'A skill that needs others first counts their turns, their MP and the limit gauge they wait for. Skills that need certain equipment or a certain ally are told, but not counted.']),
    h('h2', null, 'Damage'),
    p('Attack stat squared, divided by the defence of the target, times the power of the skill, times (1 + level / 100), times 0.925 for the average luck. This follows the ', a('https://jeu.ffberevival.fr/guide/combat?lang=en', 'combat guide'), ' of the project.'),
    ul(['The target has 100 DEF and 100 SPR and no weakness. No chain, killer, buff or break is counted.', 'Every unit wears the same: 100 ATK, 100 MAG, 60 DEF and 60 SPR from equipment, held in the way its traits like best.',
      'Dual wield only counts when the unit has it by itself. It doubles physical and hybrid abilities, except those that are cast several times in one turn.', 'Skills that grow with each use count at full strength, and the turns to get there lower their uptime.', 'Healing: the base value plus the percentage of half the SPR and a tenth of the MAG. A percentage of max HP counts as if that was 3,000, one of max MP as if that was 150.']),
    h('h2', null, 'For language models'),
    p('The page offers its tools through WebMCP to browsers that have it. The data also lies at stable addresses as JSON. See ', a('llms.txt', 'llms.txt'), '.'),
    unknown.length > 0 && p(`Names of the schedule that fit no unit of the game files: ${unknown.join(', ')}.`),
    h('h2', null, 'Who made it'),
    p('A fan project without any income, not made or endorsed by the ReVision project, Square Enix or gumi. Final Fantasy Brave Exvius, its art, names and data belong to Square Enix and its partners. Mistakes and wishes: ', a('https://github.com/hieu-lee/ffbe-revision-tools/issues', 'GitHub'), '.'));
}

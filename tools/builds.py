"""The builds that are worth a look for a unit: its weapon in one hand, in both, or two of them, and which materia it sets. team.py then finds the one
that helps a team most.

The weapons are those that the towns of Story Season 1 sell, the materia the trust rewards of the units that are out, at most one of each for a unit. A unit also has its own
reward when that is a weapon. Of the materia only traits count: a skill such as Barrage does the same for everybody, so it tells nothing about a unit. Armor and accessories are the same for all."""
from collections import defaultdict
from dataclasses import dataclass, field, replace
from math import sqrt

import effects as fx
import tables as t
import team
from kit import Kit
from score import Score, Weapon

SKILLS = 't42Xb3jV'  # of a materia
HANDS = {'single': 'one weapon', 'both hands': 'a weapon for both hands', 'dual': 'two weapons'}
# What armor and accessories give: with a Mythril Saber 100 ATK, with an Iron Rod 100 MAG, with a Wizard's Staff 60 SPR, as the plain equipment of score.py.
WORN = (0, 0, 55, 60, 82, 28)


@dataclass(frozen=True)
class Shelf:
    """What a unit can choose from. materia: {name: its traits [(id, table)]}"""
    materia: dict = field(default_factory=dict)
    weapons: tuple = ()

    def also(self, tables, rewards):
        """The same with more trust rewards "21:303002000:1:..": 21 is equipment, 22 materia."""
        materia, arms = dict(self.materia), {w.name: w for w in self.weapons}
        for reward in rewards:
            kind, _, rest = reward.partition(':')
            key = rest.split(':')[0]
            if kind == '21' and tables.gear.get(key, {}).get(t.GEAR_KIND) in fx.WEAPONS:
                w = weapon(tables, key, 1)
                arms.setdefault(w.name, w)
            elif kind == '22' and key in tables.materia and key in tables.materia_names:
                traits = [(s, 'ability') for s in tables.materia[key][SKILLS].split(',') if tables.abilities.get(s, {}).get(t.PASSIVE) == '1']
                if traits:
                    materia[tables.materia_names[key]] = traits
        return replace(self, materia=materia, weapons=tuple(arms.values()))


def weapon(tables, key, copies):
    row = tables.gear[key]
    _, _, atk, _, mag, spr = (int(row[k]) for k in t.GEAR_STATS)
    name = tables.gear_names.get(key, 'collab')  # what the game calls those without a name
    return Weapon('Unnamed weapon' if name == 'collab' else name, row[t.GEAR_KIND], atk, mag, spr, sum(int(x) for x in row[t.RANGE].split(',')) / 200, row[t.BOTH_HANDS] == '1', copies)


def sold(tables):
    """The weapons of the shops, as many as one likes."""
    return tuple(weapon(tables, key, 2) for key in sorted(tables.sold()) if tables.gear.get(key, {}).get(t.GEAR_KIND) in fx.WEAPONS)


def shared(tables, rewards):
    """What every unit can have: the shops, and the materia of these rewards. Not their weapons, else everybody would hold the one Excalibur."""
    return Shelf(weapons=sold(tables)).also(tables, [x for x in rewards if x.startswith('22:')])


def strikes(score):
    return score.sustained(score.attacks())


def lasts(score):
    """A rough measure of what keeps a team standing: it only chooses what team.py looks at."""
    heals = any(team.part(d) == 'healing' for d, *_ in score.kit.facts)
    return score.idle[0] * (score.idle[3] + score.idle[5]) * sqrt(score.idle[1]) * (score.healing if heals else 1)


def best(kit, style, measures, weapons):
    """([value of each measure], score) with the weapons and armor of this style that suit the unit best: by the first measure, and where that is equal by
    the next. None when it cannot hold them."""
    sets = {held: (held[1][0].range, *stats) for held, stats in Score(kit.copy(), weapons, WORN).sets if held[0] == style}
    sets = [held for held, mine in sets.items() if not any(other != mine and all(a >= b for a, b in zip(other, mine)) for other in sets.values())]
    return max((([measure(score) for measure in measures], score) for score in (Score(kit.copy(), weapons, WORN, held) for held in sets)), key=lambda x: x[0], default=None)


def matters(kit, traits, measures):
    """Whether a materia can change what is measured. Most do not, such as Dragon Killer, and need not be tried in every build."""
    new, own = kit.copy(traits), kit.unit[t.EQUIP].split(',')
    by_gear = lambda k: ({*k.equips} - {*own}, k.dual, k.stats)
    return by_gear(new) != by_gear(kit) or any(measure(Score(new.copy())) != measure(Score(kit.copy())) for measure in measures)


def filled(kit, style, measures, slots, shelf):
    """(names, score): the materia that help most, one after the other: by the first measure as long as that gains, then by the next. None when the unit
    cannot hold weapons like this, not even with a materia that lets it."""
    names, pool = [], {n: traits for n, traits in shelf.materia.items() if matters(kit, traits, measures)}
    found = lambda name=None: best(kit.copy(pool[name]) if name else kit, style, measures, shelf.weapons)

    def take(name):
        nonlocal kit
        names.append(name)
        kit = kit.copy(pool.pop(name))

    if style == 'dual' and not kit.dual and slots:
        for name in [n for n, traits in pool.items() if kit.copy(traits).dual][:1]:
            take(name)
    now = found()
    if not now and len(names) < slots:  # "Equip Dagger" for somebody who only holds bows
        able = [(more[0], name) for name, more in ((n, found(n)) for n in pool) if more]
        if able:
            take(max(able)[1])
            now = found()
    if not now:
        return None
    for i in range(len(measures)):
        while len(names) < slots and pool:
            more, name = max(((found(n), n) for n in pool), key=lambda x: x[0][0][i])
            if more[0][i] <= now[0][i] * 1.001:
                break
            now = more
            take(name)
    return names, now[1]


def builds(tables, unit, series, shelf):
    """[what team.py needs to know of the unit with a build, with `held` and `materia`]: to strike in each way it can hold weapons, and to last."""
    kit, out = Kit(tables, unit, series), {}
    for style, measures in (*((style, (strikes, lasts)) for style in HANDS), ('single', (lasts, strikes))):
        found = filled(kit, style, measures, int(unit[t.SLOTS]), shelf)
        if found:
            names, score = found
            score.own_resistance(defaultdict(list))  # sets `score.resist`, which team.kit reads
            arms = [w.name for w in score.sets[0][0][1] if w.name]
            held = HANDS[style] + (f" ({' and '.join(arms) if len(set(arms)) > 1 else f'{arms[0]} twice' if style == 'dual' else arms[0]})" if arms else '')
            out.setdefault((held, *sorted(names)), {**team.kit(score, tables), 'held': held, 'materia': names})
    return list(out.values())

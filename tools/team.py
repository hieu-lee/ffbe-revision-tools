"""What a unit is worth: how much stronger a team gets with it.

Each ranked unit joins many teams of five others, and each team meets a real boss of the story. Power of a team = its damage of a turn x how well it
lasts through the fight. The unit spends ten turns in the best way it can find. Only the highest of equal buffs and breaks counts, whoever brings
it, and what protects only the unit itself counts for the hits it takes.

data/kits.json has what the units can do (made by units.py), data/bosses.json what the bosses are like (made by bosses.py)."""
import collections
import hashlib
import json
import random
import statistics
from dataclasses import replace
from functools import lru_cache
from math import exp, log
from pathlib import Path

import effects as fx
import tables as t
from score import CRYSTALS, LUCK

ROOT = Path(__file__).parent.parent
TURNS = 10
TEAMS = 106  # two for each boss
ROUNDS = 3  # until the danger of the bosses and the usual plans fit each other
PARTS = ('damage', 'support', 'defence', 'healing', 'control')
STATS = ('atk', 'def', 'mag', 'spr')
# Assumptions; the ranking hardly moves when one of them changes by a quarter.
POISON, POISON_TURNS = .1, 5  # a tenth of the HP each turn, a rule of ReVision; how long it lasts
LOST_TURNS = 2  # of a unit that is paralysed, asleep or confused
FALLS = 2  # how many units of a middle team a boss that is just beaten knocks out
BACK, ITEM = .2, 1  # a Phoenix Down brings a unit back with 20% of its HP, and costs somebody the turn
BAD_TURNS = TURNS / 4  # after which somebody has to heal at once
ONCE = ('mirage', 'barrier', 'raise', 'reraise')  # used up, however long they would last
SHARE_OF_TURNS = {'paralysis': 1, 'confusion': 1, 'sleep': 1, 'petrify': 1, 'silence': .4, 'blind': .2, 'disease': .1}  # what an ailment takes of them


# ---------- what units.py keeps of a unit ----------

def part(d, who=''):
    """The part of the worth a dimension belongs to, None when it has none. A buff of its own attack is damage of the unit."""
    if who == 'self' and d in ('buff_atk', 'buff_mag'):
        return 'damage'
    if d in ('break_all', 'imperil_best', 'resist_all', 'ward_all', 'imbue_any', 'cover_all'):
        return None  # sums of others
    for name, starts in (('damage', ('slayer_', 'inflict_poison')), ('support', ('break_def', 'break_spr', 'imperil_', 'buff_atk', 'buff_mag', 'amp_', 'gauge', 'entrust', 'mp', 'refresh')),
                         ('healing', ('heal', 'regen', 'raise', 'reraise')), ('control', ('inflict_', 'cure_', 'ward_', 'dispel')),
                         ('defence', ('covered', 'break_atk', 'break_mag', 'buff_def', 'buff_spr', 'mitigate', 'resist_', 'provoke', 'cover_', 'mirage', 'evade_physical', 'barrier'))):
        if d.startswith(starts) and d != 'dispel_ally' and d != 'cure_break':
            return name
    return None


def repeated(frames, times):
    """The frames of an attack that is made several times, one after the other."""
    return [x + n * (frames[-1] - frames[0] + 40) for n in range(times) for x in frames]


def kit(score, tables):
    """{stats, free: what stands by itself, skills: [{n name, mp, uses, turns, fx, hit}]} of a form, as small as it goes."""
    k, by, free, skills = score.kit, {}, [], []

    def turns(use, times=0):
        """The turns that a use takes, with its part of the turn that makes it usable: half of one when a trait or a command lets the unit cast two of them, and a
        whole song."""
        row = tables.magic.get(use.key) if use.src == 'magic' else None
        school = row[t.SCHOOL] if row else '5'
        twice = [c['times'] for c in k.casts if (c['always'] or not c['turns']) and not c['use'].ready and use.src != 'burst' and
                 (school in c['schools'] and use.key not in c['never'] or use.key in c['skills'])]
        return round(max(k.sings.get(use.key, 0), max(1, use.period) / (times or max([1, *twice]))) + (1 / use.ready if use.ready else 0), 3)

    def usable(use):
        """How often it can be used, without a look at the MP."""
        n, ready, gauge = 0, use.first, 0
        for turn in range(TURNS):
            gauge = min(use.gauge, gauge + score.crystals)
            if turn >= ready and gauge >= use.gauge and (not use.uses or n < use.uses) and score.usable(use, turn):
                n, gauge, ready = n + 1, gauge - use.gauge, turn + max(use.cd, use.period, k.sings.get(use.key, 0))
        return n

    for d, v, lasts, target, use in k.facts:
        if not part(d):
            continue
        if d.startswith('resist_') and target == 'self' and use.src == 'trait' or d.startswith('ward_') and target == 'self' and use.src == 'trait':
            continue  # they are in score.resist
        d, v = ('mp', v * 1.5) if d == 'mp_percent' else (d, score.healed(v))  # of 150 MP
        if use.src in ('trait', 'start', 'turn', 'counter', 'attack'):
            if d in ONCE:
                lasts = 1
            elif use.src == 'trait':
                lasts = TURNS
            share = score.simulate(use, lasts) if use.src in ('turn', 'counter', 'attack') else min(max(1, lasts), TURNS) / TURNS * use.chance
            free.append([d, fx.tidy(v), target, round(share, 3)])
            if d.startswith('cover_') and use.key in k.covered:
                free.append([f'covered_{d[6:]}', k.covered[use.key], 'self', round(share, 3)])
        else:
            if d.startswith('cover_') and use.key in k.covered:
                by.setdefault((use.key, use.route), (use, []))[1].append([f'covered_{d[6:]}', k.covered[use.key], lasts, 'self'])
            v /= 5 if d.startswith('cover_') and target.endswith('ally') else 1  # a trait covers whoever is hit, a command the one that was chosen
            by.setdefault((use.key, use.route), (use, []))[1].append([d, fx.tidy(v * use.chance * use.luck), lasts, target])
    free += [[f'resist_{e}', v, 'self', 1] for e, v in zip(fx.ELEMENTS, score.resist['elements']) if v] + [[f'ward_{x}', min(100, v), 'self', 1] for x, v in zip(fx.STATES, score.resist['states']) if v > 0]
    struck = set()
    for a in score.attacks():
        use = a['use']
        struck.add((use.key, use.route))
        command = k.commands[use.key, use.route]
        frames = command.frames.get('', (1, []))[1]
        if '' in command.frames and not frames and a['kind'] in ('physical', 'hybrid') and all(h.over <= 1 for h, *_ in command.hits):
            # A skill without frames of its own moves like the normal attack, as often as it strikes.
            frames = repeated([int(x.split(':')[0]) for x in k.unit.get(t.FRAMES, '').split('-') if x], round(sum(h.times for h, *_ in command.hits)))
        if a['count'] == 2 and not a['burst']:  # the second round of two weapons, or of two spells
            frames = repeated(frames, 2)
        elements = {e: v / a['damage'] for e, v in a['elements'].items()}
        elements = {e: round(v / max(1, sum(elements.values())), 2) for e, v in elements.items()}  # of several elements each counts in part
        hit = {'d': round(a['damage'] * use.luck), 'p': {'physical': 1, 'magic': 0, 'evocation': 0}.get(a['kind'], .5), 'e': elements,
               'f': [] if a['jump'] else frames, **({'all': 1} if a['to'] == 'enemies' else {}), **({'grow': [round(a['grows'][0], 3), a['grows'][1]]} if a['grows'][1] else {})}
        use = replace(use, first=use.first - a['grows'][1])  # the weaker uses before it is at full strength count as well
        skills.append([use, by.get((use.key, use.route), (0, ()))[1], hit, f"{use.name}{' x%d' % a['times'] if a['times'] > 1 else ''}", turns(use, 1)])
    skills += [[use, effects, None, use.name, turns(use)] for at, (use, effects) in by.items() if at not in struck]
    basic = max(s[2] ** 2 / 100 * (1 + score.level / 100) * LUCK * (2 if h[0] == 'dual' else 1) for h, s in score.sets)
    basic *= max((b[1] for b in k.boosts if b[0] == 'basic'), default=1)
    best = max((s for _, s in score.sets), key=lambda s: s[2] + s[4])
    return {'hp': round(score.idle[0]), 'mp': round(score.idle[1]), 'regen': round(score.auto_mp, 1), 'def': round(score.idle[3] + 60), 'spr': round(score.idle[5] + 60), 'basic': round(basic),
            'base': [round(score.base[2] / best[2], 3), round(score.base[3] / (score.idle[3] + 60), 3), round(score.base[4] / best[4], 3), round(score.base[5] / (score.idle[5] + 60), 3)],
            'free': free, 'skills': [{'n': n, 'mp': round(u.mp + u.setup, 1), 'uses': usable(u), 'turns': turns_, 'fx': effects, **({'hit': hit} if hit else {})}
                                     for u, effects, hit, n, turns_ in skills if (effects or hit) and usable(u)]}


# ---------- chains: a hit of another unit within 20 frames adds 10%, on the same frame 30% more, 20% for each shared element, up to 300% ----------

@lru_cache(None)
def pair(a, b, shared, more_a, more_b):
    """(extra of a, extra of b, bonus at the end), as shares of their damage, for the best moment to start the second. more_*: how much each weighs."""
    best = (0, 0, 0, 0)
    starts = {x - y + d for x in (a[0], a[-1]) for y in (b[0], b[-1]) for d in (-20, -12, -6, -3, -1, 0, 1, 3, 6, 12, 20)} | {a[0] - b[0] + d for d in range(-4, 5)}
    for start in starts:
        bonus, last, sums = 0, None, [0, 0]
        for frame, who in sorted([(x, 0) for x in a] + [(x + start, 1) for x in b]):
            bonus = bonus + 10 + 30 * (frame == last[0]) + 20 * shared if last and last[1] != who and frame - last[0] <= 20 else 0
            last = frame, who
            sums[who] += min(bonus, 300) / 100
        extra = sums[0] / len(a), sums[1] / len(b)
        value = more_a * extra[0] + more_b * extra[1]
        if value > best[0]:
            best = value, *extra, min(bonus, 300) / 100
    return best[1:]


def chain(attacks):
    """The damage that chaining adds to a turn: two of the attacks (frames, elements, damage) make the chain, the others put their first hit on its end."""
    best = 0
    for i, (f1, e1, d1) in enumerate(attacks):
        for j, (f2, e2, d2) in enumerate(attacks[:i]):
            weight = max(d1, d2, 1)
            x, y, end = pair(f1, f2, len(e1 & e2), round(d1 / weight, 1), round(d2 / weight, 1))
            best = max(best, d1 * x + d2 * y + sum(d * (end + .1) / len(f) for k, (f, _, d) in enumerate(attacks) if k not in (i, j)))
    return best


# ---------- a team against a boss ----------

def filled(values, f):
    """The mean of f(value) over the turns, the highest values first. values: [(value, turns)]"""
    left = TURNS
    total = 0
    for v, n in sorted(values, reverse=True):
        n = min(n, left)
        total += n * f(v)
        left -= n
        if left <= 0:
            break
    return (total + left * f(0)) / TURNS


def once(v):
    return v / 100


def spread(into, effects, uses, boss):
    """Add effects to {(dimension, who has it): [(value, turns)]}."""
    for d, v, *lasts, target in effects:
        n = uses * max(1, *lasts) if lasts and d not in ONCE else uses
        if d[:6] == 'break_':
            into[d, 'foe'].append((v * (100 - boss['stats'][STATS.index(d[6:])]) / 100, n))
        else:
            into[d, 'all' if target in ('allies', 'everyone', 'other allies') else 'one' if target.endswith('ally') else 'self' if target == 'self' else 'foe'].append((v, n))


def brought(unit, plan, boss):
    """All that a unit brings in ten turns. What draws enemies and resists for itself adds up, its traits with each other and with a skill."""
    out, always = collections.defaultdict(list), collections.Counter()
    for d, v, target, share in unit['free']:
        if target == 'self' and share == 1 and d.startswith(('provoke', 'resist_')):
            always[d] += v
        elif target != 'self' or not d.startswith(('mp', 'cure_', 'slayer_')):
            spread(out, [(d, v, target)], TURNS * share, boss)
    for i, uses in plan.items():
        spread(out, [(d, v + (always[d] if target == 'self' else 0), lasts, target) for d, v, lasts, target in unit['skills'][i]['fx']], uses, boss)
    for d, v in always.items():
        out[d, 'self'].append((v, TURNS))
    return out


def drawn(own):
    """((physical, magic), (physical, magic)): the share of the hits on one unit that this one takes, a sixth or more with what draws or covers, and how
    much of it is felt, as some take less damage for others."""
    draws = min(1, filled(own.get(('provoke', 'self'), ()), once))
    cover = lambda kind: min(1, max(filled(own.get((f'cover_{kind}', w), ()), once) for w in ('one', 'all')))
    def felt(kind):
        """The part of the damage that is left, over the turns in which it covers."""
        turns = min(TURNS, sum(n for w in ('one', 'all') for _, n in own.get((f'cover_{kind}', w), ())))
        return 1 - filled(own.get((f'covered_{kind}', 'self'), ()), once) * TURNS / turns if turns else 1
    return tuple(tuple(draws + (1 - draws) * (1 / 6 + 5 / 6 * cover(kind) * x(kind)) for kind in ('physical', 'magic')) for x in (lambda kind: 1, felt))


def against(unit, hit, boss, resists=True):
    """The damage of an attack on this boss, by its race and its resistances."""
    killer = sum(v for d, v, *_ in unit['free'] if d == f"slayer_{boss['race']}") / 100
    return hit['d'] * (1 + killer) * (1 - resists * sum(q * boss['elements'].get(e, 0) for e, q in hit['e'].items()) / 100)


def damage(unit, plan, boss):
    """(physical, magic, {(what makes it more, element): part}) damage of a turn, before breaks, buffs and chains. Imperil is taken from the resistance,
    so it adds to the damage without it."""
    physical = magic = busy = 0
    elements = collections.Counter()
    for i, uses in plan.items():
        s = unit['skills'][i]
        busy += uses * s['turns']
        hit = s.get('hit')
        if not hit:
            continue
        grown = 1
        if 'grow' in hit:
            start, waits = hit['grow']
            grown = sum(min(1, start + (1 - start) * j / waits) for j in range(uses)) / uses
        d, bare = (uses * against(unit, hit, boss, resists) * grown / TURNS * (1 + boss['others'] * ('all' in hit)) for resists in (True, False))
        physical += d * hit['p'] * 100 / boss['def']
        magic += d * (1 - hit['p']) * 100 / boss['spr']
        for e, q in hit['e'].items():
            for more, x in (('amp', d), ('imperil', bare)):
                elements[more, e] += x * q * (hit['p'] * 100 / boss['def'] + (1 - hit['p']) * 100 / boss['spr'])
    return physical + max(0, TURNS - busy) * against(unit, {'d': unit['basic'], 'e': {}}, boss) / TURNS * 100 / boss['def'], magic, elements


def strike(unit, hit, boss):
    """An attack as `chain` takes it."""
    return tuple(hit['f']), frozenset(hit['e']), against(unit, hit, boss) * (hit['p'] * 100 / boss['def'] + (1 - hit['p']) * 100 / boss['spr'])


class Team:
    """Five units with what each usually does, against a boss."""

    def __init__(self, units, plans, boss):
        self.boss, n = boss, len(units)
        mean = lambda k: sum(u[k] for u in units) / n
        self.brings, self.damage, self.elements, self.strikes = collections.defaultdict(list), [0, 0], collections.Counter(), []
        self.hp, self.defence, self.spirit = mean('hp'), mean('def'), mean('spr')
        self.base = [sum(u['base'][i] for u in units) / n for i in range(4)]
        self.tank = None
        for u, plan in zip(units, plans):
            own = brought(u, plan, boss)
            for key, values in own.items():
                if key[1] != 'self':
                    self.brings[key] += values
            shares = drawn(own)
            if sum(shares[0]) > (sum(self.tank[0][0]) if self.tank else 1 / 3 + .01):
                self.tank = shares, u['hp'], u['def'], u['spr']
            physical, magic, elements = damage(u, plan, boss)
            self.damage[0] += physical
            self.damage[1] += magic
            self.elements.update(elements)
            hits = [(uses * strike(u, s['hit'], boss)[2], i) for i, uses in plan.items() for s in [u['skills'][i]] if 'hit' in s and s['hit']['f']]
            self.strikes.append((*(strike(u, u['skills'][max(hits)[1]]['hit'], boss)[:2] if hits else ((50,), frozenset())), physical + magic))
        weak = sorted(units, key=lambda u: u['hp'] * (u['def'] + u['spr']))[:2]
        self.weak = [sum(u[k] for u in weak) / 2 for k in ('hp', 'def', 'spr')]
        self.chain = chain(self.strikes)
        self.best = sum(sorted((s[2] for s in self.strikes), reverse=True)[:3]) / 3

    def chained(self, unit, skill):
        """What the chain gives to one use of a skill: with this team, or with the same unit as companion, of which half is the other one's."""
        hit = skill.get('hit')
        if not hit or not hit['f']:
            return 0
        frames, elements, d = strike(unit, hit, self.boss)
        return max(0, d * pair(frames, frames, len(elements), 1, 1)[0], chain([*self.strikes, (frames, elements, d)]) - self.chain)


def power(team, unit=None, plan=None, chained=None, only=PARTS, tell=False):
    """ln of the power of a team with a unit. only: the parts of the unit that count. tell: how many units fall, and how often over the HP of the team would last."""
    boss = team.boss
    own = {k: v for k, v in brought(unit, plan, boss).items() if part(*k) in only} if unit else {}
    both = team.brings if not own else {**team.brings, **{k: team.brings.get(k, []) + v for k, v in own.items()}}
    get = lambda d, *who: [x for w in who for x in both.get((d, w), ())]

    # ----- damage
    broken = lambda v: 1 / (1 - min(90, v) / 100)
    def buff(i):
        f = lambda v: (1 + team.base[i] * v / 100) ** 2
        return max(filled(get(f'buff_{STATS[i]}', 'all'), f), 1 + (filled(get(f'buff_{STATS[i]}', 'one'), f) - 1) / 3)  # for one of three who strike
    physical, magic = team.damage
    elements, chaining = team.elements, team.chain
    atk, mag = buff(0), buff(2)
    if unit and 'damage' in only:
        p, m, e = damage(unit, plan, boss)
        for stat, i, whole in (('atk', 0, atk), ('mag', 2, mag)):
            if own.get((f'buff_{stat}', 'self')):  # nobody else has it
                more = max(1, filled(own[f'buff_{stat}', 'self'], lambda v: (1 + unit['base'][i] * v / 100) ** 2) / whole)
                p, m = (p * more, m) if i == 0 else (p, m * more)
        physical, magic, elements = physical + p, magic + m, elements + e
        chaining += sum(uses * chained[i] for i, uses in plan.items()) / TURNS
    total = physical + magic
    out = (physical * filled(get('break_def', 'foe'), broken) * atk + magic * filled(get('break_spr', 'foe'), broken) * mag) * (1 + chaining / total)
    out *= 1 + sum(v * filled(get(f'{more}_{e}', 'foe' if more == 'imperil' else 'all'), once) for (more, e), v in elements.items()) / total
    dispels = min(1, 3 * sum(n for _, n in get('dispel', 'foe')) / TURNS)
    raised = {k: v / 100 * (1 - dispels) for k, v in boss['buffs'].items()}  # what its own buffs add
    out /= 1 + (raised['def'] + raised['spr']) / 2
    poison = min(1, sum(once(v) * n * POISON_TURNS for v, n in get('inflict_poison', 'foe')) / TURNS)
    out += poison * (100 - boss['ailments']['poison']) / 100 * POISON * boss['hp'] * .75  # of the HP that are left
    crystals = 6 * sum(v * n for v, n in get('gauge', 'all')) + sum(v * n for v, n in get('gauge', 'one')) + sum(min(10 * n, CRYSTALS * TURNS) for _, n in get('entrust', 'one'))
    crystals += CRYSTALS * TURNS * (5 * filled(get('gauge_rate', 'all'), once) + filled(get('gauge_rate', 'one'), once))
    mp = sum(x * (sum(v * n for v, n in get('mp', w)) + TURNS * filled(get('refresh', w), float)) for w, x in (('all', 3), ('one', 1)))
    bursts = CRYSTALS * 5 / 18 * max(filled(get('amp_burst', 'all'), once), filled(get('amp_burst', 'one'), once) / 5)  # stronger ones, as the five fill their gauges
    out += ((crystals / 18 + mp / 90) / TURNS + bursts) * team.best  # a limit burst more for 18 crystals, half an attack more for 45 MP

    # ----- turns that are lost to ailments
    lost = bane = 0
    for x, rate in boss['inflicts'].items():
        ward = lambda who: filled(get(f'ward_{x}', who), lambda v: min(1, v / 100))
        rate *= 1 - max(ward('all'), ward('one') / 6, ward('self') / 6)
        cures = (5 * sum(n for _, n in get(f'cure_{x}', 'all')) + sum(n for _, n in get(f'cure_{x}', 'one'))) / TURNS
        if rate > 1e-9:
            left = rate * (POISON_TURNS if x == 'poison' else LOST_TURNS) * (1 - .6 * min(1, cures / rate)) / 6  # turns of each unit, as a cure comes late
            lost, bane = (lost, left * POISON * team.hp) if x == 'poison' else (lost + left * SHARE_OF_TURNS[x], bane)
    held = 0
    for x in ('stop', 'paralysis', 'petrify', 'confusion', 'sleep'):  # the boss loses turns: not many by sleep, as a hit wakes it, and a confused one still strikes
        held += min(1, (1 if x == 'stop' else LOST_TURNS) * sum(once(v) * n for v, n in get(f'inflict_{x}', 'foe')) / TURNS) * (100 - boss['ailments'][x]) / 100 * {'confusion': .5, 'sleep': .2}.get(x, 1)

    # ----- what the boss does
    me = unit if unit and 'defence' in only else None
    for_one = lambda of: min(of('all'), 1 - (1 - of('one')) / 6)  # for all, or for one of the six
    less = lambda d: for_one(lambda who: filled(get(d, who), lambda v: 1 - min(100, v) / 100))
    at_one = sum(turn[2] for turn in boss['turns']) / len(boss['turns'])  # hits on one unit in a turn; the other actions hit all
    mirage = lambda found, share=1 / 6: 1 - min(.9, sum(v * n for v, n in found) / (max(.1, boss['actions'] - at_one + at_one * share) * TURNS))  # of the attacks that come to a unit
    squared = lambda v: (1 - v / 100) ** 2
    guard = lambda d, base: for_one(lambda who: filled(get(d, who), lambda v: 1 / (1 + base * v / 100)))
    strength = boss.get('strength', 1) * (1 - min(.5, held)) * less('mitigate')
    wall = lambda found: sum(q * filled(found(f'resist_{e}'), lambda v: min(1, v / 100)) for e, q in boss['uses'].items())
    resisted = 1 - max(wall(lambda d: get(d, 'all')), wall(lambda d: get(d, 'one')) / 6)
    a = strength * filled(get('break_atk', 'foe'), squared) * less('mitigate_physical') * for_one(lambda who: mirage(get('mirage', who))) * (1 + raised['atk'])
    m = strength * filled(get('break_mag', 'foe'), squared) * less('mitigate_magic') * (1 + raised['mag']) * resisted
    def_all, spr_all = guard('buff_def', team.base[1]), guard('buff_spr', team.base[3])
    draws, shares = drawn(own) if me else ((1 / 6, 1 / 6), (1 / 6, 1 / 6))
    tank = team.tank if team.tank and sum(team.tank[0][0]) > sum(draws) else None
    others = [(1 - x) / 5 for x in (tank[0][0] if tank else draws)]
    if tank:
        shares = others
    hp, soft_p, soft_m = team.hp, def_all / team.defence, spr_all / team.spirit
    if me:
        alone = lambda d: filled(own.get((d, 'self'), ()), lambda v: 1 - min(90, v) / 100)
        own_guard = lambda d, base: filled(own.get((d, 'self'), ()), lambda v: 1 / (1 + base * v / 100))
        hp = me['hp']
        soft_p = min(def_all, own_guard('buff_def', me['base'][1])) / me['def'] * alone('mitigate') * alone('mitigate_physical') * alone('evade_physical') * mirage(own.get(('mirage', 'self'), ()), shares[0])
        soft_m = min(spr_all, own_guard('buff_spr', me['base'][3])) / me['spr'] * alone('mitigate') * alone('mitigate_magic') * (1 - wall(lambda d: own.get((d, 'self'), ())))
    p_all, m_all, p_one, m_one = (x * y for x, y in zip(boss['mean'], (a, m, a, m)))
    taken = lambda share, p, m: max(1, bane + (p_one * share[0] + p_all) * p + (m_one * share[1] + m_all) * m)
    mine, theirs = taken(shares, soft_p, soft_m), taken(others, def_all / team.defence, spr_all / team.spirit)

    # ----- healing, and who falls
    heals = [(v, n) for v, n in get('heal', 'all')] + [(v / 3, n) for v, n in get('heal', 'one')]  # a heal for one goes where it is needed most
    steady = TURNS * (filled(get('regen', 'all'), float) + filled(get('regen', 'one'), float) / 6)
    healed = sum(v * n for v, n in heals) + steady
    self_healed = sum(v * n for v, n in own.get(('heal', 'self'), ())) + TURNS * filled(own.get(('regen', 'self'), ()), float)
    shield = sum(v * n for v, n in get('barrier', 'all')) + sum(v * n for v, n in get('barrier', 'one')) / 6
    if me:
        self_healed += sum(v * n for v, n in own.get(('barrier', 'self'), ()))
    gap = TURNS / max(1, sum(n for _, n in heals))
    at_once = sum(v * n for v, n in first(heals, BAD_TURNS)) / BAD_TURNS  # what comes back right after a bad turn
    groups = [(2, team.weak[0], def_all / team.weak[1], spr_all / team.weak[2], others, 0), (2 if tank else 3, team.hp, def_all / team.defence, spr_all / team.spirit, others, 0), (1, hp, soft_p, soft_m, shares, self_healed)]
    if tank:
        groups.append((1, tank[1], def_all / tank[2], spr_all / tank[3], tank[0][1], 0))
    falls = []
    for count, full, p, m_, share, extra in groups:
        mean = taken(share, p, m_)
        lack = max(0, mean * TURNS - healed - extra)
        missing = lack / 2 + max(0, mean * TURNS - lack - steady) / TURNS * gap / 2
        turns = []
        for all_p, all_m, hits, one_p, one_m in boss['turns']:
            base, hit = all_p * a * p + all_m * m * m_, one_p * a * p + one_m * m * m_
            s = min(1, share[0] if one_p >= one_m else share[1])
            none = (1 - s) ** hits if hits > 1 else 1 - hits * s
            one = min(1 - none, hits * s * (1 - s) ** max(0, hits - 1))
            turns.append((base + s * hits * hit, ((none, base), (one, base + hit), (1 - none - one, base + 2 * hit))))
        bad = turns[-3][0]  # the third worst of twelve
        have = max(.1 * full, full - missing - max(0, bad - mean - at_once)) + shield / TURNS
        falls.append(TURNS * count * sum(w / (1 + (have / x) ** 8) for _, cases in turns for w, x in cases if x > .3 * have) / len(turns))
    alone_back = min(falls[2], sum(n for _, n in own.get(('reraise', 'self'), ()))) if unit else 0
    falls = min(TURNS, sum(falls))
    back = [(v, n * (3 if w == 'all' else 1)) for d in ('raise', 'reraise') for w in ('one', 'all') for v, n in get(d, w)]
    back += [(v, alone_back) for v, _ in own.get(('reraise', 'self'), ())[:1]] if unit else []
    skilled = min(falls, sum(n for _, n in back))
    returned = sum(v * n for v, n in first(back, skilled)) / 100 + (falls - skilled) * BACK
    lost += (falls + (falls - skilled) * ITEM) / (6 * TURNS)
    lasting = lambda have, needs, extra=0: (have + min(healed + returned * team.hp / 6 + extra, needs * TURNS) + shield) / (needs * TURNS)
    if tell:
        return falls, lasting(team.hp, theirs)
    lasts = lambda r: -log(1 + max(r, .05) ** -2) / 2  # 1 when it lasts much longer than the fight, its share of it when it does not
    return log(out * (1 - min(.7, lost))) + 5 / 6 * lasts(lasting(team.hp, theirs)) + 1 / 6 * lasts(lasting(hp, mine, self_healed))


def first(values, uses):
    """The highest values up to so many uses."""
    out = []
    for v, n in sorted(values, reverse=True):
        if uses <= 0:
            break
        out.append((v, min(n, uses)))
        uses -= n
    return out


# ---------- the best ten turns ----------

def best_plan(team, unit):
    """({skill: uses}, ln power, chains): one use after another, each time the one that helps most, then a second look at each."""
    skills, chained = unit['skills'], [team.chained(unit, s) for s in unit['skills']]
    value = lambda plan: power(team, unit, plan, chained)
    fits = lambda i, plan, left, mp: plan.get(i, 0) < skills[i]['uses'] and skills[i]['mp'] <= mp + 1e-9 and skills[i]['turns'] <= left + 1e-9
    plan, left, mp = {}, TURNS, unit['mp'] + unit['regen'] * (TURNS - 1)
    now = value(plan)
    gains = dict.fromkeys(range(len(skills)), float('inf'))  # what each brought when it was tried last: it seldom brings more later
    while True:
        best = None
        for i in sorted(gains, key=gains.get, reverse=True):
            if best and gains[i] <= best[0]:
                break
            if fits(i, plan, left, mp):
                v = value({**plan, i: plan.get(i, 0) + 1})
                gains[i] = (v - now) / skills[i]['turns']
                if not best or gains[i] > best[0]:
                    best = gains[i], i, v
        if not best or best[0] <= 1e-6:
            break
        _, i, now = best
        plan[i] = plan.get(i, 0) + 1
        left -= skills[i]['turns']
        mp -= skills[i]['mp']
    for i in list(plan):
        for j in range(len(skills)):
            if i == j or i not in plan:
                continue
            other = {k: n - (k == i) for k, n in plan.items() if n > (k == i)}
            free, rest = left + skills[i]['turns'], mp + skills[i]['mp']
            if fits(j, other, free, rest):
                other[j] = other.get(j, 0) + 1
                v = value(other)
                if v > now + 1e-6:
                    plan, now, left, mp = other, v, free - skills[j]['turns'], rest - skills[j]['mp']
    return plan, now, chained


def deal(healers, others, count, seed):
    """Teams of one healer and five others. Each kind is shuffled and dealt out again and again, so that each unit is in as many teams as any other."""
    shuffle, decks, out = random.Random(seed), ([], []), []
    for _ in range(count):
        team = []
        for deck, ids, size in ((decks[0], healers, 1), (decks[1], others, 6)):
            while len(team) < size:
                if not deck:
                    deck += sorted(ids)
                    shuffle.shuffle(deck)
                one = deck.pop()
                if one not in team:
                    team.append(one)
        out.append(team)
    return out


def usual(bosses):
    """A boss that is the average of them all: against it the units settle what they usually do."""
    mean = lambda *path: statistics.mean(_at(b, path) for b in bosses)
    return {'race': '', 'hp': mean('hp'), 'def': statistics.median(b['def'] for b in bosses), 'spr': statistics.median(b['spr'] for b in bosses), 'actions': mean('actions'), 'others': mean('others'),
            'elements': {}, 'uses': {e: statistics.mean(b['uses'].get(e, 0) for b in bosses) for e in fx.ELEMENTS}, 'stats': [0] * 4,
            **{k: {x: mean(k, x) for x in bosses[0][k]} for k in ('ailments', 'inflicts', 'buffs')}, 'mean': [mean('mean', i) for i in range(4)],
            'turns': [[mean('turns', i, j) for j in range(5)] for i in range(12)]}


def _at(value, path):
    for key in path:
        value = value[key]
    return value


def settle(units, bosses, healers, others):
    """{id: what the unit usually does}. Gives each boss its `strength` too: what the units do depends on the danger, and the other way round."""
    plain = usual(bosses)
    middle = {'hp': 1, 'def': 1, 'spr': 1}
    for k in middle:
        middle[k] = statistics.median(u[k] for u in units.values())
    strong = sorted(units.values(), key=lambda u: -max((s['hit']['d'] for s in u['skills'] if 'hit' in s), default=0))[len(units) // 6]
    hit = max((s['hit'] for s in strong['skills'] if 'hit' in s), key=lambda h: h['d'])
    dummy = {**middle, 'free': [], 'basic': 0, 'base': [.57, .7, .6, .7], 'skills': [{'n': '', 'mp': 0, 'uses': TURNS, 'turns': 1, 'fx': [], 'hit': {'d': hit['d'] * .6, 'p': .6, 'e': {}, 'f': [50, 58, 66, 74, 82]}}]}
    alone = Team([dummy] * 5, [{0: TURNS}] * 3 + [{}] * 2, plain)
    for _ in range(ROUNDS):
        plans = {i: best_plan(alone, units[i])[0] for i in units}
        for b in bosses:  # as strong as a middle team can just stand: its HP and heals last for the fight, or two fall, whichever comes first
            tries = [Team([units[i] for i in six[:5]], [plans[i] for i in six[:5]], b) for six in deal(healers, others, 25, 3)]
            low, high = 0, 40
            for _ in range(10):
                b['strength'] = (low + high) / 2
                told = [power(x, tell=True) for x in tries]
                too_much = statistics.median(f for f, _ in told) > FALLS or statistics.median(r for _, r in told) < 1
                low, high = (low, b['strength']) if too_much else (b['strength'], high)
        plain['strength'] = statistics.median(b['strength'] for b in bosses)
    return plans


def worth(units, bosses, seed=7, teams=TEAMS):
    """{id: {'v': ln of the power with the unit / without it, 'parts': [..], 'does': [[skill, uses], ..]}}"""
    bosses, ids = [dict(b) for b in bosses], sorted(units)
    healers = [i for i in ids if units[i].get('healer')]
    others = [i for i in ids if i not in healers]
    plans = settle(units, bosses, healers, others)
    team = lambda ids_, boss: Team([units[i] for i in ids_], [plans[i] for i in ids_], boss)
    out = {i: {'v': 0, 'parts': [0] * 5, 'does': collections.Counter()} for i in ids}
    cache = {}
    for n, six in enumerate(deal(healers, others, teams, seed)):
        boss = bosses[n % len(bosses)]
        for i in ids:
            five = tuple([x for x in six[i in healers:] if x != i][:5])  # a healer takes the place of the healer
            if (n, five) not in cache:
                beside = team(five, boss)
                cache[n, five] = beside, power(beside)
            five, without = cache[n, five]
            plan, v, chained = best_plan(five, units[i])
            one = out[i]
            one['v'] += (v - without) / teams
            p = lambda only: power(five, units[i], plan, chained, only)
            none = p(())
            for k, name in enumerate(PARTS):  # by itself, and beside the others: the mean of both
                one['parts'][k] += (p((name,)) - none + v - p(tuple(x for x in PARTS if x != name))) / 2 / teams
            for k, uses in plan.items():
                one['does'][units[i]['skills'][k]['n']] += uses / teams
    return {i: {'v': round(x['v'], 4), 'parts': [round(p, 3) for p in x['parts']], 'does': [[n, round(u, 1)] for n, u in x['does'].most_common(4) if u >= .5]} for i, x in out.items()}


# ---------- kept in data/worth.json ----------

def key(chosen):
    """Changes when the units, what they can do, the bosses, or this program change."""
    return hashlib.sha256(json.dumps([chosen, (ROOT / 'data/bosses.json').read_text(encoding='utf8'), Path(__file__).read_text(encoding='utf8')], sort_keys=True).encode()).hexdigest()[:16]


def percent(v):
    return round(100 * (exp(v) - 1))

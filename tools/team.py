"""What a unit is worth: how much stronger a team gets with it.

Each ranked unit joins many teams of five others, and each team meets a real boss of the story. Power of a team = its damage of a turn x how well it
lasts through the fight. The unit spends ten turns in the best way it can find. Only the highest of equal buffs and breaks counts, whoever brings
it, and what protects only the unit itself counts for the hits it takes.

data/kits.json has what the units can do (made by units.py), data/bosses.json what the bosses are like (made by bosses.py)."""
import collections
import hashlib
import json
import os
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from functools import lru_cache, partial
from math import exp, log
from pathlib import Path

import effects as fx
import tables as t
from score import CRYSTALS, LUCK, SPARK

ROOT = Path(__file__).parent.parent
TURNS = 10
TEAMS = 106  # two for each boss
TRIALS = 6, 12  # teams that try all builds of a unit, and then those that were near the best
NEAR = .06  # what that means, in ln of the power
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
    basic = max(s[2] ** 2 / 100 * (1 + score.level / 100) * LUCK * h[1][0].range * (2 if h[0] == 'dual' else 1) for h, s in score.sets)
    basic *= max((b[1] for b in k.boosts if b[0] == 'basic'), default=1)
    best = max((s for _, s in score.sets), key=lambda s: s[2] + s[4])
    return {'hp': round(score.idle[0]), 'mp': round(score.idle[1]), 'regen': round(score.auto_mp, 1), 'def': round(score.idle[3] + 60), 'spr': round(score.idle[5] + 60), 'basic': round(basic),
            'base': [round(score.base[2] / best[2], 3), round(score.base[3] / (score.idle[3] + 60), 3), round(score.base[4] / best[4], 3), round(score.base[5] / (score.idle[5] + 60), 3)],
            'free': free, 'skills': [{'n': n, 'mp': round(u.mp + u.setup, 1), 'uses': usable(u), 'turns': turns_, 'fx': effects, **({'hit': hit} if hit else {})}
                                     for u, effects, hit, n, turns_ in skills if (effects or hit) and usable(u)]}


# ---------- chains: a hit of another unit within 20 frames adds 10%, at the same moment 30% more, 20% for each shared element, up to 300%. One of the same unit
# only keeps the chain going, a rule of ReVision ----------

@lru_cache(None)
def meetings(a, b, shared):
    """[(extra of a, extra of b, bonus at the end)], as shares of their damage, for each moment at which the second may start."""
    starts = {x - y + d for x in (a[0], a[-1]) for y in (b[0], b[-1]) for d in (-20, -12, -6, -3, -1, 0, 1, 3, 6, 12, 20)} | {a[0] - b[0] + d for d in range(-4, 5)}
    out = {}
    for start in starts:
        bonus, last, sums = 0, None, [0, 0]
        for frame, who in sorted([(x, 0) for x in a] + [(x + start, 1) for x in b]):
            if not last or frame - last[0] > SPARK:
                bonus = 0
            elif last[1] != who:
                bonus += 10 + 30 * (frame - last[0] <= 1) + 20 * shared  # one frame off is the same moment
            last = frame, who
            sums[who] += min(bonus, 300) / 100
        out[sums[0] / len(a), sums[1] / len(b), min(bonus, 300) / 100] = 1
    return list(out)


def pair(a, b, shared, more_a, more_b):
    """The best of the meetings of two attacks. more_*: how much each weighs."""
    best, found = 0, (0, 0, 0)
    for meeting in meetings(a, b, shared):
        value = more_a * meeting[0] + more_b * meeting[1]
        if value > best:
            best, found = value, meeting
    return found


@lru_cache(None)
def at_the_end(frames):
    """The part of an attack that gets the bonus of a chain when its first hit meets the end: until the first gap that is too long."""
    return next((n for n in range(1, len(frames)) if frames[n] - frames[n - 1] > SPARK), len(frames)) / len(frames)


def link(one, two, others):
    """(the damage that chaining adds to a turn when these two attacks (frames, elements, damage) make the chain and the others strike at its end, the
    bonus there)."""
    (f1, e1, d1), (f2, e2, d2) = one, two
    weight = max(d1, d2, 1)
    x, y, end = pair(f1, f2, len(e1 & e2), round(d1 / weight, 1), round(d2 / weight, 1))
    return d1 * x + d2 * y + sum([d * (end + .1) * at_the_end(f) for f, _, d in others]), end


# ---------- a team against a boss ----------

def filled(values, f, base=0):
    """The mean of f(value, base) over the turns, the highest values first. values: [(value, turns)]"""
    left = TURNS
    total = 0
    for v, n in sorted(values, reverse=True) if len(values) > 1 else values:
        n = min(n, left)
        total += n * f(v, base)
        left -= n
        if left <= 0:
            break
    return (total + left * f(0, base)) / TURNS


# What an effect of some percent does. base: how much of the stat counts for it.
def plain(v, _): return v
def once(v, _): return v / 100
def whole(v, _): return min(1, v / 100)
def left_of(v, _): return 1 - min(100, v) / 100
def squared(v, _): return (1 - v / 100) ** 2
def shielded(v, _): return 1 - min(90, v) / 100
def broken(v, _): return 1 / (1 - min(90, v) / 100)
def raised_by(v, base): return (1 + base * v / 100) ** 2
def guarded(v, base): return 1 / (1 + base * v / 100)


def pieces(unit, boss):
    """({(dimension, who has it): ((value, turns),)} that stands by itself, [[(key, value, turns of one use)] of each skill]). What draws enemies and
    resists for the unit itself adds up, its traits with each other and with a skill."""
    fixed, always = {}, collections.Counter()
    def entry(d, v, lasts, target):
        if d[:6] == 'break_':
            return (d, 'foe'), v * (100 - boss['stats'][STATS.index(d[6:])]) / 100, 1 if d in ONCE else max(1, lasts)
        who = 'all' if target in ('allies', 'everyone', 'other allies') else 'one' if target.endswith('ally') else 'self' if target == 'self' else 'foe'
        return (d, who), v, 1 if d in ONCE else max(1, lasts)
    for d, v, target, share in unit['free']:
        if target == 'self' and share == 1 and d.startswith(('provoke', 'resist_')):
            always[d] += v
        elif target != 'self' or not d.startswith(('mp', 'cure_', 'slayer_')):
            key, v, _ = entry(d, v, 1, target)
            fixed[key] = fixed.get(key, ()) + ((v, TURNS * share),)
    for d, v in always.items():
        fixed[d, 'self'] = fixed.get((d, 'self'), ()) + ((v, TURNS),)
    return fixed, [[entry(d, v + (always[d] if target == 'self' else 0), lasts, target) for d, v, lasts, target in s['fx']] for s in unit['skills']]


def brought(pieces_, plan):
    """{(dimension, who has it): ((value, turns),)}: all that a unit brings in ten turns."""
    fixed, effects = pieces_
    out = dict(fixed)
    for i, uses in plan.items():
        for key, v, n in effects[i]:
            out[key] = out.get(key, ()) + ((v, uses * n),)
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


def blows(unit, boss):
    """(damage of a turn of normal attacks, [(turns, growth, physical, magic, {(what makes it more, element): part}) of one use of each skill]), before
    breaks, buffs and chains. Imperil is taken from the resistance, so it adds to the damage without it."""
    out = []
    for s in unit['skills']:
        hit = s.get('hit')
        if not hit:
            out.append((s['turns'], None, 0, 0, {}))
            continue
        d, bare = (against(unit, hit, boss, resists) / TURNS * (1 + boss['others'] * ('all' in hit)) for resists in (True, False))
        physical, magic = hit['p'] * 100 / boss['def'], (1 - hit['p']) * 100 / boss['spr']
        out.append((s['turns'], hit.get('grow'), d * physical, d * magic, {(more, e): x * q * (physical + magic) for e, q in hit['e'].items() for more, x in (('amp', d), ('imperil', bare))}))
    return against(unit, {'d': unit['basic'], 'e': {}}, boss) * 100 / boss['def'], out


def damage(blows_, plan):
    """(physical, magic, {(what makes it more, element): part}) damage of a turn."""
    basic, skills = blows_
    physical = magic = busy = 0
    elements = {}
    for i, uses in plan.items():
        turns, grow, p, m, parts = skills[i]
        busy += uses * turns
        if grow:
            start, waits = grow
            uses = sum(min(1, start + (1 - start) * j / waits) for j in range(uses))
        physical += uses * p
        magic += uses * m
        for key, x in parts.items():
            elements[key] = elements.get(key, 0) + uses * x
    return physical + max(0, TURNS - busy) / TURNS * basic, magic, elements


def strike(unit, hit, boss):
    """An attack as `link` takes it."""
    return tuple(hit['f']), frozenset(hit['e']), against(unit, hit, boss) * (hit['p'] * 100 / boss['def'] + (1 - hit['p']) * 100 / boss['spr'])


class Team:
    """Five units with what each usually does, against a boss."""

    def __init__(self, units, plans, boss, worked=None):
        """worked: (pieces, blows) of each unit for this boss, when somebody has them already."""
        self.boss, n = boss, len(units)
        self.at_one = sum(turn[2] for turn in boss['turns']) / len(boss['turns'])  # hits on one unit in a turn; the other actions hit all
        mean = lambda k: sum(u[k] for u in units) / n
        self.brings, self.damage, self.elements, self.strikes, self.known = {}, [0, 0], collections.Counter(), [], {}
        self.hp, self.defence, self.spirit = mean('hp'), mean('def'), mean('spr')
        self.base = [sum(u['base'][i] for u in units) / n for i in range(4)]
        self.tank = None
        for u, plan, (pieces_, blows_) in zip(units, plans, worked or [(pieces(u, boss), blows(u, boss)) for u in units]):
            own = brought(pieces_, plan)
            for key, values in own.items():
                if key[1] != 'self':
                    self.brings[key] = self.brings.get(key, ()) + values
            shares = drawn(own)
            if sum(shares[0]) > (sum(self.tank[0][0]) if self.tank else 1 / 3 + .01):
                self.tank = shares, u['hp'], u['def'], u['spr']
            physical, magic, elements = damage(blows_, plan)
            self.damage[0] += physical
            self.damage[1] += magic
            self.elements.update(elements)
            hits = [(uses * strike(u, s['hit'], boss)[2], i) for i, uses in plan.items() for s in [u['skills'][i]] if 'hit' in s and s['hit']['f']]
            self.strikes.append((*(strike(u, u['skills'][max(hits)[1]]['hit'], boss)[:2] if hits else ((50,), frozenset())), physical + magic))
        weak = sorted(units, key=lambda u: u['hp'] * (u['def'] + u['spr']))[:2]
        self.weak = [sum(u[k] for u in weak) / 2 for k in ('hp', 'def', 'spr')]
        self.links = [link(one, two, [x for k, x in enumerate(self.strikes) if k not in (i, j)]) for i, one in enumerate(self.strikes) for j, two in enumerate(self.strikes[:i])]
        self.chain = max(0, *(x for x, _ in self.links))
        self.best = sum(sorted((s[2] for s in self.strikes), reverse=True)[:3]) / 3

    def chained(self, unit, skill):
        """What the chain gives to one use of a skill: with this team, or with the same unit as companion, of which half is the other one's."""
        hit = skill.get('hit')
        if not hit or not hit['f']:
            return 0
        frames, elements, d = new = strike(unit, hit, self.boss)
        finishes = max(x + d * (end + .1) * at_the_end(frames) for x, end in self.links)
        makes = max(link(new, x, self.strikes[:i] + self.strikes[i + 1:])[0] for i, x in enumerate(self.strikes))
        return max(0, d * pair(frames, frames, len(elements), 1, 1)[0], finishes - self.chain, makes - self.chain)


class Beside:
    """A unit beside a team: what is the same in every plan, and what was worked out before."""

    def __init__(self, team, unit):
        self.team, self.unit, self.pieces, self.blows, self.known = team, unit, pieces(unit, team.boss), blows(unit, team.boss), {}
        self.chained = [team.chained(unit, s) for s in unit['skills']]
        kinds = [{part(*key) for key, *_ in effects} for effects in self.pieces[1]]
        self.concerns = {f: (parts & {'damage', 'defence', *(part(*key) for key in self.pieces[0]), *(x for k in kinds for x in k)}, {i for i, k in enumerate(kinds) if k & parts})
                         for f, parts in ((lifts, {'damage', 'support', 'control'}), (stands, {'defence', 'healing', 'control'}))}  # the parts and the skills that matter

    def worked_out(self, f, plan, only):
        """f(team, what the unit brings, the unit when its own defence counts), once for all plans that are the same for it."""
        parts, skills = self.concerns[f]
        parts = parts.intersection(only)
        key = f, frozenset(parts), frozenset([(i, n) for i, n in plan.items() if i in skills])
        if key not in self.known:
            own = {k: v for k, v in brought(self.pieces, plan).items() if part(*k) in parts}
            self.known[key] = f(self.team, own, self.unit if 'defence' in parts else None)
        return self.known[key]


def power(team, one=None, plan=None, only=PARTS):
    """ln of the power of a team, with a unit beside it. only: the parts of the unit that count."""
    lifted = one.worked_out(lifts, plan, only) if one else lifts(team, {})
    atk, mag, own, gains, divided, more = lifted
    physical, magic = team.damage
    chaining, elements = team.chain, {}
    if one and 'damage' in only:
        p, m, elements = damage(one.blows, plan)
        for stat, i, whole_team in (('buff_atk', 0, atk[0]), ('buff_mag', 2, mag[0])):
            if (stat, 'self') in own:  # nobody else has it
                better = max(1, filled(own[stat, 'self'], raised_by, one.unit['base'][i]) / whole_team)
                p, m = (p * better, m) if i == 0 else (p, m * better)
        physical, magic = physical + p, magic + m
        chaining += sum(uses * one.chained[i] for i, uses in plan.items()) / TURNS
    total = physical + magic
    out = (physical * atk[1] * atk[0] + magic * mag[1] * mag[0]) * (1 + chaining / total)
    out *= 1 + sum(v * gains[key] for parts in (team.elements, elements) for key, v in parts.items() if key in gains) / total
    return log(out / divided + more) + (one.worked_out(stands, plan, only) if one else stands(team, {}))[0]


def lifts(team, own, _=None):
    """What a team and a unit beside it, that brings `own`, do for the damage: ((buff, break) of ATK and DEF, the same of MAG and SPR, own,
    {(what makes it more, element): how much}, what the boss divides it by, what comes on top)."""
    boss, (get, full) = team.boss, lookup(team, own)
    buff = lambda d, i: max(full(d, 'all', raised_by, team.base[i]), 1 + (full(d, 'one', raised_by, team.base[i]) - 1) / 3)  # for one of three who strike
    gains = {(more, e): full(f'{more}_{e}', who, once) for more, who in (('imperil', 'foe'), ('amp', 'all')) for e in fx.ELEMENTS}
    poison = min(1, sum(v / 100 * n * POISON_TURNS for v, n in get('inflict_poison', 'foe')) / TURNS)
    crystals = 6 * sum(v * n for v, n in get('gauge', 'all')) + sum(v * n for v, n in get('gauge', 'one')) + sum(min(10 * n, CRYSTALS * TURNS) for _, n in get('entrust', 'one'))
    crystals += CRYSTALS * TURNS * (5 * full('gauge_rate', 'all', once) + full('gauge_rate', 'one', once))
    mp = sum(x * (sum(v * n for v, n in get('mp', w)) + TURNS * full('refresh', w, plain)) for w, x in (('all', 3), ('one', 1)))
    bursts = CRYSTALS * 5 / 18 * max(full('amp_burst', 'all', once), full('amp_burst', 'one', once) / 5)  # stronger ones, as the five fill their gauges
    more = poison * (100 - boss['ailments']['poison']) / 100 * POISON * boss['hp'] * .75  # of the HP that are left
    more += ((crystals / 18 + mp / 90) / TURNS + bursts) * team.best  # a limit burst more for 18 crystals, half an attack more for 45 MP
    divided = 1 + (boss['buffs']['def'] + boss['buffs']['spr']) / 100 * still_raised(boss, get) / 2
    return (buff('buff_atk', 0), full('break_def', 'foe', broken)), (buff('buff_mag', 2), full('break_spr', 'foe', broken)), own, {k: v for k, v in gains.items() if v}, divided, more


def lookup(team, own):
    """Two functions: all entries (value, turns) of an effect, of the team and of the unit beside it, and the mean of what they do over the turns."""
    brings, known = team.brings, team.known

    def get(d, who):
        key = d, who
        return own[key] + brings.get(key, ()) if key in own else brings.get(key, ())

    def full(d, who, f, base=0):
        key = d, who
        if key in own:
            return filled(own[key] + brings.get(key, ()), f, base)
        key = d, who, f, base
        if key not in known:
            known[key] = filled(brings.get((d, who), ()), f, base)
        return known[key]
    return get, full


def still_raised(boss, get):
    """The part of its own buffs that a boss keeps."""
    return 1 - min(1, 3 * sum(n for _, n in get('dispel', 'foe')) / TURNS)


@lru_cache(None)
def odds(hits, share):
    """How likely none, one, or more of the hits of a turn come to a unit that takes this share of them."""
    none = (1 - share) ** hits if hits > 1 else 1 - hits * share
    one = min(1 - none, hits * share * (1 - share) ** max(0, hits - 1))
    return none, one, 1 - none - one


def ailments(team, get, full):
    """(the part of the turns of the team that is lost, HP that poison takes each turn, the part of its turns that the boss loses)."""
    boss = team.boss
    lost = bane = 0
    for x, rate in boss['inflicts'].items():
        if not rate:
            continue
        ward = f'ward_{x}'
        rate *= 1 - max(full(ward, 'all', whole), full(ward, 'one', whole) / 6, full(ward, 'self', whole) / 6)
        cures = (5 * sum(n for _, n in get(f'cure_{x}', 'all')) + sum(n for _, n in get(f'cure_{x}', 'one'))) / TURNS
        if rate > 1e-9:
            left = rate * (POISON_TURNS if x == 'poison' else LOST_TURNS) * (1 - .6 * min(1, cures / rate)) / 6  # turns of each unit, as a cure comes late
            lost, bane = (lost, left * POISON * team.hp) if x == 'poison' else (lost + left * SHARE_OF_TURNS[x], bane)
    held = 0
    for x in ('stop', 'paralysis', 'petrify', 'confusion', 'sleep'):  # the boss loses turns: not many by sleep, as a hit wakes it, and a confused one still strikes
        held += min(1, (1 if x == 'stop' else LOST_TURNS) * sum(v / 100 * n for v, n in get(f'inflict_{x}', 'foe')) / TURNS) * (100 - boss['ailments'][x]) / 100 * {'confusion': .5, 'sleep': .2}.get(x, 1)
    return lost, bane, held


def stands(team, own, me=None):
    """(ln of how well a team lasts, how many units fall, how often over the HP of the team would last). own: what a unit beside it brings, me: that
    unit, when its own defence counts."""
    boss, (get, full) = team.boss, lookup(team, own)
    raised = still_raised(boss, get) / 100

    if any(part(*key) == 'control' for key in own):
        lost, bane, held = ailments(team, get, full)
    else:
        if 'ailments' not in team.known:
            team.known['ailments'] = ailments(team, get, full)
        lost, bane, held = team.known['ailments']

    # ----- what the boss does
    for_one = lambda of: min(of('all'), 1 - (1 - of('one')) / 6)  # for all, or for one of the six
    less = lambda d: for_one(lambda who: full(d, who, left_of))
    mirage = lambda found, share=1 / 6: 1 - min(.9, sum(v * n for v, n in found) / (max(.1, boss['actions'] - team.at_one + team.at_one * share) * TURNS))  # of the attacks that come to a unit
    guard = lambda d, base: for_one(lambda who: full(d, who, guarded, base))
    strength = boss.get('strength', 1) * (1 - min(.5, held)) * less('mitigate')
    wall = lambda who: sum(q * full(f'resist_{e}', who, whole) for e, q in boss['uses'].items() if q)
    resisted = 1 - max(wall('all'), wall('one') / 6)
    a = strength * full('break_atk', 'foe', squared) * less('mitigate_physical') * for_one(lambda who: mirage(get('mirage', who))) * (1 + boss['buffs']['atk'] * raised)
    m = strength * full('break_mag', 'foe', squared) * less('mitigate_magic') * (1 + boss['buffs']['mag'] * raised) * resisted
    def_all, spr_all = guard('buff_def', team.base[1]), guard('buff_spr', team.base[3])
    draws, shares = drawn(own) if me else ((1 / 6, 1 / 6), (1 / 6, 1 / 6))
    tank = team.tank if team.tank and sum(team.tank[0][0]) > sum(draws) else None
    others = [(1 - x) / 5 for x in (tank[0][0] if tank else draws)]
    if tank:
        shares = others
    hp, soft_p, soft_m = team.hp, def_all / team.defence, spr_all / team.spirit
    if me:
        alone = lambda d: full(d, 'self', shielded)
        hp = me['hp']
        soft_p = min(def_all, full('buff_def', 'self', guarded, me['base'][1])) / me['def'] * alone('mitigate') * alone('mitigate_physical') * alone('evade_physical') * mirage(own.get(('mirage', 'self'), ()), shares[0])
        soft_m = min(spr_all, full('buff_spr', 'self', guarded, me['base'][3])) / me['spr'] * alone('mitigate') * alone('mitigate_magic') * (1 - wall('self'))
    p_all, m_all, p_one, m_one = (x * y for x, y in zip(boss['mean'], (a, m, a, m)))
    taken = lambda share, p, m: max(1, bane + (p_one * share[0] + p_all) * p + (m_one * share[1] + m_all) * m)
    mine, theirs = taken(shares, soft_p, soft_m), taken(others, def_all / team.defence, spr_all / team.spirit)

    # ----- healing, and who falls
    heals = [(v, n) for v, n in get('heal', 'all')] + [(v / 3, n) for v, n in get('heal', 'one')]  # a heal for one goes where it is needed most
    steady = TURNS * (full('regen', 'all', plain) + full('regen', 'one', plain) / 6)
    healed = sum(v * n for v, n in heals) + steady
    self_healed = sum(v * n for v, n in own.get(('heal', 'self'), ())) + TURNS * full('regen', 'self', plain)
    shield = sum(v * n for v, n in get('barrier', 'all')) + sum(v * n for v, n in get('barrier', 'one')) / 6
    if me:
        self_healed += sum(v * n for v, n in own.get(('barrier', 'self'), ()))
    gap = TURNS / max(1, sum(n for _, n in heals))
    at_once = sum(v * n for v, n in first(heals, BAD_TURNS)) / BAD_TURNS  # what comes back right after a bad turn
    groups = [(2, team.weak[0], def_all / team.weak[1], spr_all / team.weak[2], others, 0), (2 if tank else 3, team.hp, def_all / team.defence, spr_all / team.spirit, others, 0), (1, hp, soft_p, soft_m, shares, self_healed)]
    if tank:
        groups.append((1, tank[1], def_all / tank[2], spr_all / tank[3], tank[0][1], 0))
    falls = []
    for count, most, p, m_, share, extra in groups:
        mean = taken(share, p, m_)
        lack = max(0, mean * TURNS - healed - extra)
        missing = lack / 2 + max(0, mean * TURNS - lack - steady) / TURNS * gap / 2
        soft, softer, by_p, by_m = a * p, m * m_, min(1, share[0]), min(1, share[1])
        all_p, all_m, hits, one_p, one_m = boss['turns'][-3]  # the third worst of twelve
        bad = all_p * soft + all_m * softer + (by_p if one_p >= one_m else by_m) * hits * (one_p * soft + one_m * softer)
        have = max(.1 * most, most - missing - max(0, bad - mean - at_once)) + shield / TURNS
        least, died = .3 * have, 0
        for all_p, all_m, hits, one_p, one_m in boss['turns']:
            unhit, hit = all_p * soft + all_m * softer, one_p * soft + one_m * softer
            if unhit + 2 * hit > least:
                none, one, more = odds(hits, by_p if one_p >= one_m else by_m)
                died += more / (1 + (have / (unhit + 2 * hit)) ** 8)
                if unhit + hit > least:
                    died += one / (1 + (have / (unhit + hit)) ** 8)
                    if unhit > least:
                        died += none / (1 + (have / unhit) ** 8)
        falls.append(TURNS * count * died / len(boss['turns']))
    alone_back = min(falls[2], sum(n for _, n in own.get(('reraise', 'self'), ())))
    falls = min(TURNS, sum(falls))
    back = [(v, n * (3 if w == 'all' else 1)) for d in ('raise', 'reraise') for w in ('one', 'all') for v, n in get(d, w)]
    back += [(v, alone_back) for v, _ in own.get(('reraise', 'self'), ())[:1]]
    skilled = min(falls, sum(n for _, n in back))
    returned = sum(v * n for v, n in first(back, skilled)) / 100 + (falls - skilled) * BACK
    lost += (falls + (falls - skilled) * ITEM) / (6 * TURNS)
    lasting = lambda have, needs, extra=0: (have + min(healed + returned * team.hp / 6 + extra, needs * TURNS) + shield) / (needs * TURNS)
    lasts = lambda r: -log(1 + max(r, .05) ** -2) / 2  # 1 when it lasts much longer than the fight, its share of it when it does not
    whole_team = lasting(team.hp, theirs)
    return log(1 - min(.7, lost)) + 5 / 6 * lasts(whole_team) + 1 / 6 * lasts(lasting(hp, mine, self_healed)), falls, whole_team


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

def best_plan(team, unit, again=True):
    """({skill: uses}, ln power, the unit beside the team): one use after another, each time the one that helps most, then a second look at each. again:
    with that second look; without it is good enough to compare builds."""
    skills, one = unit['skills'], Beside(team, unit)
    value = lambda plan: power(team, one, plan)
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
    for i in list(plan) if again else ():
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
    return plan, now, one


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


def settle(units, bosses, healers, others, each=map, rounds=ROUNDS):
    """{id: what the unit usually does}. Gives each boss its `strength` too: what the units do depends on the danger, and the other way round."""
    average = usual(bosses)
    middle = {'hp': 1, 'def': 1, 'spr': 1}
    for k in middle:
        middle[k] = statistics.median(u[k] for u in units.values())
    strong = sorted(units.values(), key=lambda u: -max((s['hit']['d'] for s in u['skills'] if 'hit' in s), default=0))[len(units) // 6]
    hit = max((s['hit'] for s in strong['skills'] if 'hit' in s), key=lambda h: h['d'])
    dummy = {**middle, 'free': [], 'basic': 0, 'base': [.57, .7, .6, .7], 'skills': [{'n': '', 'mp': 0, 'uses': TURNS, 'turns': 1, 'fx': [], 'hit': {'d': hit['d'] * .6, 'p': .6, 'e': {}, 'f': [50, 58, 66, 74, 82]}}]}
    alone = Team([dummy] * 5, [{0: TURNS}] * 3 + [{}] * 2, average)
    tries, plans = [six[:5] for six in deal(healers, others, 25, 3)], None
    for _ in range(rounds):
        before, plans = plans, {i: best_plan(alone, units[i])[0] for i in units}
        if plans == before:
            break
        for b, strength in zip(bosses, each(partial(stands_just, units, plans, tries), bosses)):
            b['strength'] = strength
        average['strength'] = statistics.median(b['strength'] for b in bosses)
    return plans


def stands_just(units, plans, tries, boss):
    """How strong a boss is that a middle team can just stand: its HP and heals last for the fight, or two fall, whichever comes first."""
    boss = dict(boss)
    worked = {i: (pieces(units[i], boss), blows(units[i], boss)) for five in tries for i in five}
    teams = [Team([units[i] for i in five], [plans[i] for i in five], boss, [worked[i] for i in five]) for five in tries]
    half = len(teams) // 2
    low, high = 0, 40
    for _ in range(10):
        boss['strength'] = (low + high) / 2
        fallen = short = asked = 0
        while asked < len(teams) and max(fallen, short) <= half < max(fallen, short) + len(teams) - asked:  # until it is clear what most teams do
            _, falls, lasts = stands(teams[asked], {})
            fallen, short, asked = fallen + (falls > FALLS), short + (lasts < 1), asked + 1
        low, high = (low, boss['strength']) if max(fallen, short) > half else (boss['strength'], high)
    return boss['strength']


@contextmanager
def helpers():
    """A `map` over several processes: two, so that a PC stays usable, or all that a GitHub runner has."""
    jobs = int(os.environ.get('JOBS') or (os.cpu_count() if os.environ.get('CI') else 2))
    if jobs < 2:
        yield map
    else:
        with ProcessPoolExecutor(jobs) as pool:
            yield partial(pool.map, chunksize=3 if jobs == 2 else 1)  # each chunk takes all units along, but many processes need many chunks


def beside(units, plans, healers, match):
    """[(unit, the five it joins, ln of their power without it)] for a team of six and a boss."""
    six, boss = match
    cache = {}
    for i in units:
        five = tuple([x for x in six[i in healers:] if x != i][:5])  # a healer takes the place of the healer
        if five not in cache:
            team = Team([units[x] for x in five], [plans[x] for x in five], boss)
            cache[five] = team, power(team)
        yield i, *cache[five]


def try_builds(builds, units, plans, healers, match):
    """{unit: [ln of the power with each of these builds / without the unit]}. builds: {unit: {number: build}}"""
    return {i: {n: best_plan(team, b, again=False)[1] - without for n, b in builds[i].items()} for i, team, without in beside(units, plans, healers, match) if i in builds}


def fight(units, plans, healers, match):
    """[(unit, ln of the power with it / without it, [what each part of it brings], {skill: uses})] for a team of six and a boss."""
    out = []
    for i, team, without in beside(units, plans, healers, match):
        unit = units[i]
        plan, v, one = best_plan(team, unit)
        p = lambda only: power(team, one, plan, only)
        has, none = {'damage', 'defence', *(part(*key) for key in brought(one.pieces, plan))}, p(())
        # By itself, and beside the others: the mean of both.
        parts = [(p((name,)) - none + v - p(tuple(x for x in PARTS if x != name))) / 2 if name in has else 0 for name in PARTS]
        does = collections.Counter()
        for k, uses in plan.items():
            does[unit['skills'][k]['n']] += uses
        out.append((i, v - without, parts, does))
    return out


def best_builds(units, bosses, plans, healers, matches, each):
    """{id: {number of a build: ln of what it makes of the power, compared with the build that helps a team most}}, that one first. All are tried with a few
    teams, and those near the best with some more."""
    firsts, out = {i: b[0] for i, b in units.items()}, {i: {0: 0} for i in units}
    left, sums = {i: dict(enumerate(b)) for i, b in units.items() if len(b) > 1}, collections.Counter()
    fresh, asked = list(matches), 0
    for count in TRIALS:
        some = fresh[::max(1, len(fresh) // count)][:count]  # of all parts of the story
        fresh, asked = [match for match in fresh if match not in some] or some, asked + len(some)
        for told in each(partial(try_builds, left, firsts, plans, healers), some):
            for i, values in told.items():
                for n, v in values.items():
                    sums[i, n] += v
        for i, b in list(left.items()):
            top = max(b, key=lambda n: sums[i, n])
            dropped = {n: v - out[i][top] for n, v in out[i].items() if n not in b}  # they were compared with the best of the first teams
            out[i] = dict(sorted({**{n: (sums[i, n] - sums[i, top]) / asked for n in b}, **dropped}.items(), key=lambda x: -x[1]))
            left[i] = {n: x for n, x in b.items() if out[i][n] >= -NEAR}
            if len(left[i]) < 2:
                del left[i]
    return out


def worth(units, bosses, seed=7, teams=TEAMS):
    """{id: {'v': ln of the power with the unit / without it, 'parts': [..], 'does': [[skill, uses], ..], 'build': [how it holds its weapons, materia, ..],
    'others': [[about how much less a team gets from another build, in percent, *that build], ..]}} for {id: [its builds]}."""
    bosses, units = [dict(b) for b in bosses], dict(sorted(units.items()))
    healers = [i for i in units if units[i][0].get('healer')]
    others = [i for i in units if i not in healers]
    out = {i: {'v': 0, 'parts': [0] * 5, 'does': collections.Counter()} for i in units}
    told = lambda build: [build['held'], *build['materia']]
    with helpers() as each:
        chosen = {i: b[0] for i, b in units.items()}
        plans = settle(chosen, bosses, healers, others, each, rounds=1)  # near enough to compare builds
        matches = [(six, bosses[n % len(bosses)]) for n, six in enumerate(deal(healers, others, teams, seed))]
        numbers = best_builds(units, bosses, plans, healers, matches, each)
        chosen = {i: b[next(iter(numbers[i]))] for i, b in units.items()}
        plans = settle(chosen, bosses, healers, others, each)
        fights = list(each(partial(fight, chosen, plans, healers), matches))
    for i, v, parts, does in (x for some in fights for x in some):
        one = out[i]
        one['v'] += v / teams
        one['parts'] = [a + b / teams for a, b in zip(one['parts'], parts)]
        for name, uses in does.items():
            one['does'][name] += uses / teams
    return {i: {'v': round(x['v'], 4), 'parts': [round(p, 3) for p in x['parts']], 'does': [[n, round(u, 1)] for n, u in x['does'].most_common(4) if u >= .5],
                'build': told(chosen[i]), 'others': [[-percent(behind), *told(units[i][n])] for n, behind in numbers[i].items() if units[i][n] is not chosen[i]]} for i, x in out.items()}


# ---------- kept in data/worth.json ----------

def key(chosen):
    """Changes when the units, what they can do, the bosses, or this program change."""
    return hashlib.sha256(json.dumps([chosen, (ROOT / 'data/bosses.json').read_text(encoding='utf8'), Path(__file__).read_text(encoding='utf8')], sort_keys=True).encode()).hexdigest()[:16]


def percent(v):
    return round(100 * (exp(v) - 1))

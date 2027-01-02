"""Turn a kit into one number for each dimension: value, uptime, and the score that ranks are made from.

The model fight: 20 turns, six units, no potions. The unit knows everything of its form, has its highest level and all pots, and wears the same
plain equipment as every other unit. The page "How it works" of the site describes all of this in words."""
from collections import Counter, defaultdict
from dataclasses import replace
from math import ceil
from typing import NamedTuple

import effects as fx
import tables as t
from kit import Use, after, together

TURNS = 20
CRYSTALS = 3  # limit crystals a unit gets each turn: about 50 hits of the team, one crystal for three hits, shared by six
GEAR = (0, 0, 100, 60, 100, 60)  # HP MP ATK DEF MAG SPR, the same for everybody
DEFENCE = 100  # DEF and SPR of the target


class Weapon(NamedTuple):
    name: str
    kind: str
    atk: int = 0
    mag: int = 0
    spr: int = 0
    range: float = 1.15  # the middle of what it makes of physical damage: 105 to 125% for a sword, and the same middle for all that leave a hand free
    both: bool = False  # takes both hands
    copies: int = 2


# Of each type a weapon that adds nothing to GEAR. No shop has others for both hands yet, and there bows and instruments always take both.
PLAIN = tuple(Weapon('', k) for k in fx.WEAPONS if k not in ('7', '11')) + tuple(Weapon('', k, range=r, both=True) for k, r in (('7', 1.6), ('11', 1.55), ('14', 1.55)))
BARE = Weapon('', '', range=1)
LUCK = .925  # damage varies between 85 and 100%
# How much an effect is worth by whom it reaches. On allies a single target has to be repeated for each of them.
REACH = {'allies': 1, 'everyone': 1, 'other allies': .9, 'ally': .5, 'other ally': .45, 'random ally': .3, 'self': .25,
         'enemies': 1, 'enemy': .9, 'random enemy': .6}
# Dimensions in which the traits of a unit add up.
ADDING = ('slayer_', 'evade_', 'provoke', 'camouflage', 'boost_', 'auto_', 'own_gauge', 'immune_', 'chain_cap', 'doublehand', 'critical')
INDEX = {'hp': 0, 'mp': 1, 'atk': 2, 'def': 3, 'mag': 4, 'spr': 5}
# No skill of the early game is stronger, in percent of a stat and in damage of one turn: what is comes from the last years of the original game.
LATE, LATE_DAMAGE = 1200, 100000
SPARK = 20  # frames between two hits of a chain


def plain_stats(unit):
    """Stats at the highest level with all pots."""
    return [sum(int(x) for x in unit[k].split(',')[1:3]) for k in t.STATS]


class Score:
    def __init__(self, kit, weapons=None, gear=GEAR, held=None):
        """weapons: those it can choose from, None: PLAIN. gear: what all other equipment gives. held: how it is equipped, as `equipment` tells it; None: as suits each
        skill best."""
        self.weapons, self.gear = weapons or PLAIN, gear
        self.kit, self.unit = kit, kit.unit
        self.base = plain_stats(kit.unit)
        self.level = int(kit.unit[t.MAX_LEVEL])
        self.sets = [(held, self.stats(held))] if held else self.equipment()
        self.idle = self.stats()
        geared = max((stats for _, stats in self.sets), key=lambda s: s[5])
        self.healing = geared[5] / 2 + geared[4] / 10  # healing power
        self.auto_mp = self.each_turn('auto_mp', 'mp_percent') / 100 * self.idle[1] + self.each_turn('mp', 'refresh')
        self.crystals = CRYSTALS * (1 + self.each_turn('own_gauge_rate') / 100) + self.each_turn('auto_gauge', 'gauge')

        kit.facts = [(d, self.countered(v) if d.startswith('counter_') and use.src == 'trait' else v, *rest, self.timed(use)) for d, v, *rest, use in kit.facts]
        for c in kit.commands.values():
            c.use, c.hits = self.timed(c.use), [(h, target, self.timed(use), elements) for h, target, use, elements in c.hits]
        for cast in kit.casts:
            cast['use'] = self.timed(cast['use'])

    def each_turn(self, *dimensions):
        """What the traits of the unit give to itself in a turn, on average."""
        return sum(self.healed(v) * self.simulate(self.timed(use), turns) for d, v, turns, target, use in self.kit.facts
                   if d in dimensions and use.src in ('trait', 'start', 'turn', 'counter') and target in ('self', 'allies', 'everyone'))

    def healed(self, value):
        """A value of healing, (base, percent of the healing power, share), as a number."""
        return (value[0] + value[1] / 100 * self.healing) * value[2] if isinstance(value, tuple) else value

    def countered(self, percent):
        """The chance of a counter with the traits that raise it."""
        return min(100, percent * (1 + sum(b[1] for b in self.kit.boosts if b[0] == 'counter') / 100))

    def timed(self, use):
        """A use with what only the whole unit tells: how often it counters, and how long a skill that a limit burst gives waits for the gauge."""
        if use.src == 'counter':
            return replace(use, chance=self.countered(use.chance * 100) / 100)
        if not use.charge:
            return use
        fill = ceil(use.charge / self.crystals)
        return replace(use, first=max(use.first, fill), cycle=max(use.cycle, fill), charge=0)

    # ---------- stats ----------

    def equipment(self):
        """Every way to be equipped that matters: (style, weapons, armor types). One piece for the head, one for the body, and a shield only beside a single
        weapon that leaves a hand free."""
        can = {*self.unit[t.EQUIP].split(','), *self.kit.equips}
        wanted = {need.rpartition(' ')[2] for kind, need, _ in self.kit.stats if kind == 'percent' and need} & can
        some = lambda kinds: [()] + [(k,) for k in kinds if k in wanted]
        armor = [head + body for head in some(('40', '41')) for body in some(('50', '51', '52', '53'))]
        arms = [w for w in self.weapons if w.kind in can]
        named = wanted | {w for kind, need, _ in self.kit.stats if kind == 'gear' for w in need[1]}
        free, both = (self.choice([w for w in arms if w.both == b], named) for b in (False, True))
        out = [('single', (w,), a + shield) for w in free or [BARE] * (not arms) for a in armor for shield in some(('30', '31'))]
        out += [('both hands', (w,), a) for w in both for a in armor]
        if self.kit.dual:
            pairs = self.choice([w for w in arms if not w.both and w.kind in self.kit.dual], named)
            out += [('dual', (a, b), c) for i, a in enumerate(pairs) for b in pairs[i:] if a is not b or a.copies > 1 for c in armor]
        different = {}  # most of them come to the same
        for held in out:
            stats = self.stats(held)
            different.setdefault((held[0], held[1][0].range, *stats), (held, stats))
        return list(different.values())

    @staticmethod
    def choice(weapons, named):
        """The weapons that can be of use: those of which no two others are as good in everything. A type that a trait names is its own matter."""
        out, as_good = [], lambda a, b: all(x >= y for x, y in zip(a[2:6], b[2:6]))
        for i, w in enumerate(weapons):
            others = [o for n, o in enumerate(weapons) if n != i and (o.kind == w.kind or w.kind not in named) and as_good(o, w) and (n < i or not as_good(w, o))]
            if sum(o.copies for o in others) < 2:
                out.append(w)
        return out

    def stats(self, held=None):
        """Stats with traits and equipment; without `held` only what the unit has by itself."""
        style, arms, armor = held or ('', (), ())
        kinds = {w.kind for w in arms if w.kind}
        alone = style in ('single', 'both hands') and not {'30', '31'} & set(armor)  # no shield and no second weapon
        meets = {'free hand': alone and style == 'single', 'no shield': alone, 'single': style in ('single', 'both hands'), 'dual': style == 'dual'}
        total, flat, worn = [0] * 6, [0] * 6, [0] * 6
        for kind, need, values in self.kit.stats:
            if kind == 'gear':
                how, wanted = need
                if meets[how] and (not wanted or set(wanted) & kinds):
                    worn = [a + b for a, b in zip(worn, values)]
                continue
            if need:
                two, _, piece = need.rpartition(' ')
                if two and not alone or not (piece in kinds or piece in armor or piece == '0' and kinds or piece == '60' and held):
                    continue
            if kind == 'percent':
                total = [a + b for a, b in zip(total, values)]
            else:
                flat = [a + b for a, b in zip(flat, values)]
        # Each of two weapons strikes without the ATK of the other one, so the middle of both counts. Their MAG and SPR add up.
        gear = [g + more for g, more in zip(self.gear, (0, 0, sum(w.atk for w in arms) / max(1, len(arms)), 0, sum(w.mag for w in arms), sum(w.spr for w in arms)))]
        return [b * (1 + min(400, p) / 100) + f + (g * (1 + min(300, w) / 100) if held else 0) for b, p, f, w, g in zip(self.base, total, flat, worn, gear)]

    # ---------- time ----------

    @staticmethod
    def usable(use, turn):
        """Whether the skill that has to come first still allows this one."""
        return turn >= use.first and (not use.ready or (turn - use.first) % use.cycle < use.ready)

    def simulate(self, use, turns=1):
        """Share of the 20 turns in which an effect of `turns` turns stands when the unit repeats the skill as soon as it can and has to."""
        if use.src == 'trait':
            return 1
        if use.src == 'start':
            return min(max(1, turns), TURNS) / TURNS * use.chance
        if use.src in ('turn', 'counter', 'attack'):  # tried once each turn
            return 1 - (1 - use.chance) ** min(max(1, turns), TURNS) if use.src != 'attack' else use.chance
        mp, gauge, left, ready, used, stands = self.idle[1], 0, 0, use.first, 0, 0
        cost = use.mp + use.setup
        for turn in range(TURNS):
            if turn:
                mp = min(self.idle[1], mp + self.auto_mp)
            gauge = min(use.gauge, gauge + self.crystals)  # what a full gauge gets is lost
            if not left and turn >= ready and mp >= cost and gauge >= use.gauge and (not use.uses or used < use.uses) and self.usable(use, turn):
                mp -= cost
                gauge -= use.gauge
                used += 1
                ready = turn + max(use.cd, use.period)
                left = max(1, turns)
            if left:
                stands += 1
                left -= 1
        return stands / TURNS * use.chance * use.luck

    # ---------- damage ----------

    def hit(self, hit, stats, sid, weapon=1):
        """Damage of one Hit, without chain, killers, or weakness. weapon: what the range of the weapon does to what is physical."""
        more = sum(b[1] for b in self.kit.boosts if b[0] == 'skills' and (sid in b[2] or b[3] == {'physical': '1', 'magic': '2', 'hybrid': '3'}.get(hit.kind)))
        total = 0
        for stat, power in hit.power.items():
            value = min(stats[1] * hit.of_mp[0], hit.of_mp[1]) if stat == 'mp' else stats[INDEX[stat]]
            power += (more if hit.kind != 'hybrid' else more / 2) + hit.ramp[0] * hit.ramp[1]
            total += power / 100 * value * value / DEFENCE * (weapon if hit.kind == 'physical' or hit.kind == 'hybrid' and stat != 'mag' else 1)
        total *= (1 + self.level / 100) * LUCK / (1 - min(hit.ignore, 99) / 100) * hit.chance
        return total * (1 + sum(b[1] for b in self.kit.boosts if b[0] == 'jump' and hit.jump or b[0] == 'evocation' and hit.kind == 'evocation') / 100)

    def attack(self, command, held, stats, alone=True):
        """What one use of a command deals, with two weapons twice where that works: (damage, {element: its part}). alone: not cast together with others."""
        burst = command.use.src == 'burst'
        total, parts = 0, Counter()
        more = 1 + sum(b[1] for b in self.kit.boosts if b[0] == 'burst') / 100 if burst else 1
        for hit, target, use, elements in command.hits:
            if target not in fx.FOES and target != 'everyone':
                continue
            d = self.hit(hit, stats, command.use.key, held[1][0].range) * use.chance * more
            if held[0] == 'dual' and alone and not burst and hit.kind in ('physical', 'hybrid'):
                d *= 2
            total += d
            for i in elements:
                parts[fx.ELEMENTS[i]] += d
        return total, parts

    def attacks(self):
        """[{damage, use, kinds, area, hits, ..}]: every command with its best weapons, and what multicasts make of them."""
        out = []
        for c in self.kit.commands.values():
            if c.use.src in ('counter', 'start', 'turn'):
                continue
            held, (damage, parts) = max(((h, self.attack(c, h, stats)) for h, stats in self.sets), key=lambda x: x[1][0])
            if damage <= 0:
                continue
            # Skills cast together strike once each, also with two weapons.
            once, parts_once = max((self.attack(c, h, stats, alone=False) for h, stats in self.sets), key=lambda x: x[0])
            kinds = Counter()
            for h, _, use, _ in c.hits:
                kinds[h.kind] += sum(h.power.values()) * use.chance
            targets = [target for _, target, *_ in c.hits]
            waits = max((h.ramp[1] for h, *_ in c.hits), default=0)
            power = sum(sum(h.power.values()) for h, *_ in c.hits)
            start = power / (power + sum(h.ramp[0] * h.ramp[1] for h, *_ in c.hits))  # how much of its full strength the first use has
            twice = 2 if held[0] == 'dual' and c.use.src != 'burst' and kinds.most_common(1)[0][0] in ('physical', 'hybrid') else 1
            fades = next((h.of_mp for h, *_ in c.hits if h.of_mp), ())
            ranged = {'physical': 1, 'hybrid': .5}.get(kinds.most_common(1)[0][0], 0)  # how much of it the range of the weapon changes
            out.append({'damage': damage, 'weapon': 1 + ranged * (held[1][0].range - 1), 'fades': fades, 'grows': (start, waits), 'use': replace(c.use, first=c.use.first + waits), 'kind': kinds.most_common(1)[0][0], 'school': c.school,
                        'to': 'enemies' if all(x in ('enemies', 'everyone') for x in targets) else 'random enemy' if set(targets) == {'random enemy'} else 'enemy', 'elements': parts, 'count': twice, 'once': (once, parts_once),
                        'run': self.run(c.frames[''][1]) if '' in c.frames else 0,  # nobody can chain what comes at random
                        'one': all(len(frames) == 1 for _, frames in c.frames.values()) and all(h.times == 1 for h, *_ in c.hits),
                        'jump': any(h.jump for h, *_ in c.hits), 'burst': c.use.src == 'burst', 'name': c.use.name, 'times': 1})
        for cast in self.kit.casts:
            fits = [a for a in out if a['times'] == 1 and not a['burst'] and not a['jump'] and
                    (a['school'] in cast['schools'] and a['use'].key not in cast['never'] or a['use'].key in cast['skills'])]
            for a in fits:
                use = replace(a['use'], mp=a['use'].mp * cast['times'], note=f"{cast['times']} times in one turn by {cast['use'].name}")
                by = cast['use']
                if not cast['always'] and cast['turns']:
                    use = together(use, self.timed(after(Use('', '', ''), by, cast['turns'])))
                else:  # the command itself is the way to cast twice, but another skill may have to give it first
                    use = together(use, by)
                damage, parts = a['once']
                out.append({**a, 'elements': {n: d * cast['times'] for n, d in parts.items()}, 'damage': damage * cast['times'], 'use': use, 'times': cast['times'], 'count': cast['times']})
        return out

    @staticmethod
    def run(frames):
        """The most hits of one skill that follow each other fast enough for a chain."""
        best = now = 1 if frames else 0
        for a, b in zip(frames, frames[1:]):
            now = now + 1 if b - a <= SPARK else 1
            best = max(best, now)
        return best

    def sustained(self, attacks):
        """Average damage of a turn over the fight: limit bursts when the gauge is full, else the best mix of two skills, and normal attacks in the
        turns that are left. A mix is a point (x uses, y uses) under the limits of turns, MP and uses; the best one is a corner of that area."""
        basic = max(stats[2] ** 2 / DEFENCE * (1 + self.level / 100) * LUCK * h[1][0].range * (2 if h[0] == 'dual' else 1) for h, stats in self.sets)
        basic *= max((b[1] for b in self.kit.boosts if b[0] == 'basic'), default=1)
        purse = self.idle[1] + self.auto_mp * (TURNS - 1)
        options = [('', 0, 0, 1, 0)]  # skill, damage beyond normal attacks, MP, turns, uses
        for a in attacks:
            u = a['use']
            if not a['burst']:
                start, waits = a['grows']
                u = replace(u, first=u.first - waits)  # here the weaker uses before it is at full strength count as well
                busy = u.period + (1 / u.ready if u.ready else 0)  # with its share of the turns that make it usable
                uses = ceil(sum(self.usable(u, turn) for turn in range(TURNS)) / max(u.cd, u.period))
                uses = min(uses, u.uses or uses)
                row = max(1, int(min(uses, purse / u.mp if u.mp else uses)))
                average = sum(min(1, start + (1 - start) * i / waits) for i in range(row)) / row if waits else 1
                if a['fades']:  # less with every use, as it comes from the MP that are left
                    part, most = a['fades']
                    values = [min(part * max(0, self.idle[1] - i * u.mp), most) for i in range(row)]
                    average = sum(v * v for v in values) / row / max(values) ** 2
                # Options with one name exclude each other: two skills that grow with each use in a row, or one skill once and twice a turn.
                options.append(('grows' if waits else u.key, a['damage'] * average * u.luck - busy * basic, u.mp + u.setup, busy, uses))
        options = [o for o in options if o[1] > 0 or not o[0]]

        def fill(turns):
            best = 0
            for i, (k1, d1, c1, t1, n1) in enumerate(options):
                for k2, d2, c2, t2, n2 in options[:i + 1]:
                    if k1 == k2 and k1:
                        n2 = 0
                    most = min(n1, turns / t1, purse / c1 if c1 else n1)
                    corners = [0, most]
                    if c1 and c2:
                        corners.append((purse - n2 * c2) / c1)
                    corners.append((turns - n2 * t2) / t1)
                    if c1 * t2 != c2 * t1:
                        corners.append((purse * t2 - turns * c2) / (c1 * t2 - c2 * t1))
                    for x in corners:
                        if 0 <= x <= most:
                            y = min(n2, (turns - x * t1) / t2, (purse - x * c1) / c2 if c2 else n2)
                            best = max(best, x * d1 + max(0, y) * d2)
            return best + turns * basic

        best = fill(TURNS)
        for a in attacks:
            if a['burst'] and a['use'].gauge:
                n = TURNS // ceil(a['use'].gauge / self.crystals)
                best = max(best, n * a['damage'] + fill(TURNS - n))
        return best / TURNS

    def late(self):
        """Whether the files hold the numbers the unit got years after its release. ReVision gives units their early numbers when it brings them."""
        boost = max([b[1] for b in self.kit.boosts if b[0] == 'skills'] + [v for d, v, *_ in self.kit.facts if d == 'boost_skill'], default=0)
        return boost >= LATE or any(a['damage'] >= LATE_DAMAGE * a['weapon'] for a in self.attacks()) or any(sum(h.power.values()) + h.ramp[0] * h.ramp[1] >= LATE for c in self.kit.commands.values() for h, *_ in c.hits)

    # ---------- dimensions ----------

    def dimensions(self):
        """{dimension: entry}, entry = {v value, u uptime, s score, by skill, to target, t turns, mp, g gauge, cd, max: a higher but rarer value}."""
        found = defaultdict(list)
        def add(dimension, value, turns, target, use, score=None):
            up = self.simulate(use, turns)
            if value > 0 and up > 0:
                entry = {'v': fx.tidy(value), 'u': round(up, 3), 's': value * up * (1 if dimension == 'esper_gauge' else REACH[target]) if score is None else score, 'by': use.name, 'to': target}
                entry |= {k: v for k, v in (('t', turns), ('mp', use.mp), ('g', use.gauge), ('cd', use.cd if use.cd > 1 else 0), ('note', use.note)) if v}
                if use.src in ('trait', 'start', 'turn', 'counter'):
                    entry['src'] = use.src
                found[dimension].append(entry)

        groups = defaultdict(dict)
        for d, value, turns, target, use in self.kit.facts:
            value = self.healed(value)
            if d == 'mp_percent':
                d, value = 'mp', value / 100 * 150
            if target == 'self':
                if d.startswith('buff_'):
                    d = 'self_' + d[5:]
                elif d in ('mp', 'gauge', 'gauge_rate', 'refresh', 'raise', 'dispel_ally', 'killer_physical', 'killer_magic') or \
                        d.startswith(('ward_', 'cure', 'resist_', 'amp_', 'imbue_')):
                    continue  # only helps the unit itself: shown at the skill, not ranked as support
            add(d, value, turns, target, use)
            for family, members, name in (('break_', ('atk', 'def', 'mag', 'spr'), 'break_all'), ('resist_', fx.ELEMENTS, 'resist_all'), ('ward_', fx.STATES, 'ward_all'),
                                          ('imbue_', fx.ELEMENTS, 'imbue_any'), ('imperil_', fx.ELEMENTS, 'imperil_best')):
                if d.startswith(family) and d[len(family):] in members:
                    key = (name, target, use, turns)
                    groups[key][d] = max(groups[key].get(d, 0), value)
        for (name, target, use, turns), values in groups.items():
            many = list(values.values())
            if name == 'break_all':
                if len(many) == 4:
                    add(name, min(many), turns, target, use)
            else:
                add(name, {'resist_all': sum(many) / 8, 'ward_all': sum(many) / 8, 'imbue_any': len(many), 'imperil_best': max(many)}[name], turns, target, use)

        attacks = self.attacks()
        for a in attacks:
            u, d = a['use'], a['damage']
            keys = ['burst'] if a['burst'] else [a['kind']] + ['area'] * (a['to'] == 'enemies') + ['jump'] * a['jump'] + ['finisher'] * (a['one'] and a['count'] == 1)
            for k in keys:
                add(k, round(d), 0, a['to'], u, d)
            for n, part in a['elements'].items():
                add(f'damage_{n}', round(part), 0, a['to'], u, part)
            hits = a['run'] * a['count']
            if hits > 1 and not a['burst']:
                add('chain', hits, 0, a['to'], u, hits)
        if attacks:
            found['sustained'] = [{'v': round(self.sustained(attacks)), 'u': 1, 's': self.sustained(attacks), 'by': 'best mix of its skills', 'to': 'enemy'}]

        own = lambda d, value, by: found[d].append({'v': fx.tidy(round(value)), 'u': 1, 's': round(value), 'by': by, 'to': 'self', 'src': 'trait'})
        for name, i in INDEX.items():
            own(f'stat_{name}', self.idle[i], 'stats and traits')
        own('bulk_physical', self.idle[0] * (self.idle[3] + GEAR[3]) / 1000, 'HP and DEF')
        own('bulk_magic', self.idle[0] * (self.idle[5] + GEAR[5]) / 1000, 'HP and SPR')
        self.own_resistance(found)
        hands = [self.best(d, found.pop(d)) for d in ('doublehand_atk', 'doublehand_mag') if d in found]  # each stat has its own sum
        found['doublehand'] = [max(hands, key=lambda e: e['s'])] if hands else []
        return {d: self.best(d, entries) for d, entries in found.items() if entries}

    def own_resistance(self, found):
        states = [int(x) for x in self.unit[t.RES_STATE].split(',')]
        elements = [int(x) for x in self.unit[t.RES_ELEMENT].split(',')]
        for d, v, _, _, use in self.kit.facts:
            for group, names, prefix in ((states, fx.STATES, 'immune_'), (elements, fx.ELEMENTS, 'own_')):
                if d.startswith(prefix) and d[len(prefix):] in names and use.src == 'trait':
                    group[names.index(d[len(prefix):])] += v
        entry = lambda v: {'v': fx.tidy(v), 'u': 1, 's': v, 'by': 'traits', 'to': 'self', 'src': 'trait'}
        for n, v in zip(fx.STATES, states):
            found.pop(f'immune_{n}', None)
            if v > 0:
                found[f'immune_{n}'] = [entry(min(100, v))]
        for n in fx.ELEMENTS:
            found.pop(f'own_{n}', None)
        if sum(v >= 100 for v in states):
            found['immune_all'] = [entry(sum(v >= 100 for v in states))]
        if sum(elements) > 0:
            found['own_resist'] = [entry(sum(elements) / 8)]
        self.resist = {'elements': elements, 'states': states}

    @staticmethod
    def best(dimension, entries):
        """The entry with the highest score. Traits of one kind add up, and what makes enemies aim at the unit also adds up with a skill. A higher
        value that stands less often is kept as `max`."""
        traits = [e for e in entries if e.get('src') == 'trait']
        if traits and dimension.startswith(ADDING):
            total = {**traits[0], 'v': fx.tidy(sum(e['v'] for e in traits)), 's': sum(e['s'] for e in traits), 'by': ', '.join(dict.fromkeys(e['by'] for e in traits))}
            others = [e for e in entries if e not in traits]
            if dimension == 'provoke':
                others = [{**e, 'v': min(100, fx.tidy(e['v'] + total['v'])), 's': min(100 * REACH[e['to']], e['s'] + total['s']), 'by': f"{e['by']}, {total['by']}"} for e in others]
            entries = [*others, total]
        top = max(entries, key=lambda e: (e['s'], e['u'], -e.get('mp', 0)))
        peak = max(entries, key=lambda e: (e['v'], e['s']))
        out = {**top, 's': round(top['s'], 3)}
        if peak['v'] > top['v']:
            out['max'] = {k: peak[k] for k in ('v', 'u', 'by', 'to')}
        return out

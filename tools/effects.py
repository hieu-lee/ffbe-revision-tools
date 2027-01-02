"""What one effect of a skill does: an English line, facts for the dimensions, hits, and the skills it starts.

A skill row holds effects as "type@type", their parameters as "a,b,c@a,b,c". Every type has one handler below, so the words and the
numbers of the site cannot disagree. A fact is (dimension, value, turns), and a target when it is another one than that of the effect; 99 turns means until the unit is
knocked out."""
from dataclasses import dataclass, field

ELEMENTS = ('fire', 'ice', 'lightning', 'water', 'wind', 'earth', 'light', 'dark')
STATES = ('poison', 'blind', 'sleep', 'silence', 'paralysis', 'confusion', 'disease', 'petrify')
RACES = ('beasts', 'avians', 'aquatics', 'demons', 'humans', 'machines', 'dragons', 'fairies', 'insects', 'stones', 'plants', 'reapers')
STATS = ('atk', 'def', 'mag', 'spr')  # the order of most effects
WEAPONS = {'1': 'dagger', '2': 'sword', '3': 'great sword', '4': 'katana', '5': 'staff', '6': 'rod', '7': 'bow', '8': 'axe', '9': 'hammer',
           '10': 'spear', '11': 'instrument', '12': 'whip', '13': 'throwing weapon', '14': 'gun', '15': 'mace', '16': 'fist'}
EQUIPMENT = {'0': 'any weapon', **WEAPONS, '30': 'light shield', '31': 'heavy shield', '40': 'hat', '41': 'helm', '50': 'clothes',
             '51': 'light armor', '52': 'heavy armor', '53': 'robe', '60': 'accessory'}
SCHOOLS = {'1': 'white magic', '2': 'black magic', '3': 'green magic', '4': 'blue magic', '5': 'abilities'}
FOREVER = 99
FOES = ('enemy', 'enemies', 'random enemy')
REFERENCE_HP = 3000  # turns "% of max HP" into HP, to compare it with other healing
TARGETS = {('1', '1'): 'enemy', ('1', '2'): 'enemies', ('1', '3'): 'random enemy', ('2', '1'): 'ally', ('2', '2'): 'allies', ('2', '3'): 'random ally',
           ('5', '1'): 'other ally', ('5', '2'): 'other allies', ('5', '3'): 'other ally', ('6', '1'): 'ally', ('6', '2'): 'allies',
           ('4', '2'): 'everyone', ('4', '1'): 'everyone'}


def num(text):
    try:
        x = float(text)
    except ValueError:
        return 0
    return int(x) if x == int(x) else x


def is_skill(text):
    return text.isdigit() and len(text) >= 5 and text != '99999'


def tidy(x):
    return int(x) if x == int(x) else round(x, 2)


def turns(x):
    return FOREVER if x < 0 or x >= FOREVER else int(x)


def lasting(n):
    return ' until knocked out' if n >= FOREVER else f" for {n} turn{'s' * (n != 1)}" if n > 0 else ''


def later(n):
    return lasting(n) + (' from the next one on' if 0 < n < FOREVER else '')


def spread(a, b):
    return f'{tidy(a)}' if a == b or not b else f'{tidy(a)} to {tidy(b)}'


def often(n):
    return f"{tidy(n)} time{'s' * (n != 1)}"


def listed(words, last='and'):
    words = list(words)
    return f' {last} '.join(filter(None, (', '.join(words[:-1]), words[-1]))) if words else ''


def grouped(values, names, unit='%', signed=True):
    """{name: value} in words, equal values together: "ATK/MAG +20%"."""
    same = {}
    for name, v in zip(names, values):
        if v:
            same.setdefault(v, []).append(name)
    if len(same) == 1 and len(next(iter(same.values()))) == 8:
        same = {next(iter(same)): ['all elements' if names is ELEMENTS else 'all ailments']}
    return ', '.join(f"{'/'.join(n)} {tidy(v):+}{unit}" if signed else f"{'/'.join(n)} {tidy(v)}{unit}" for v, n in same.items())


upper = tuple(s.upper() for s in STATS)


@dataclass
class Hit:
    """One damaging effect. power: {stat: multiplier}; `ignore` percent of DEF or SPR; `ramp`: (more each time in a row, how often)."""
    kind: str  # physical, magic, hybrid, evocation
    power: dict
    ignore: float = 0
    ramp: tuple = (0, 0)
    chance: float = 1
    jump: bool = False
    wait: int = 0  # turns until it lands
    away: bool = False  # the unit is gone until then
    over: int = 1  # turns over which the damage comes
    times: float = 1  # attacks that the frames do not tell apart
    of_mp: tuple = ()  # damage from the MP that are left: (share, at most)


@dataclass
class Link:
    """A skill that this effect starts or makes usable."""
    skill: str
    how: str  # now, unlock, combo, ally, start, turn, counter, attack, burst
    note: str = ''
    changes: dict = field(default_factory=dict)


@dataclass
class Out:
    text: str = ''
    facts: list = field(default_factory=list)
    hits: list = field(default_factory=list)
    links: list = field(default_factory=list)
    sings: int = 0  # turns in which the singer cannot act


class Effect:
    def __init__(self, kind, params, target='self', passive=False, cls='4', elements=(), names=None):
        self.kind, self.params, self.target, self.passive, self.cls = kind, params, target, passive, cls
        self.elements = elements
        self.names = names or {}  # {'skill': {}, 'item': {}, 'esper': {}, 'unit': {}}

    def text(self, i):
        return self.params[i - 1] if 0 < i <= len(self.params) else ''

    def __getitem__(self, i):
        """Parameter i, counted from 1 as in the game's own explanations."""
        return num(self.text(i))

    def first(self, n):
        return [self[i + 1] for i in range(n)]

    def ids(self, i):
        return [x for x in self.text(i).split('&') if x not in ('', '0', '-1', 'none')]

    def name(self, group, key):
        return self.names.get(group, {}).get(key) or f'unnamed {group}'

    @property
    def foe(self):
        return self.target in FOES

    @property
    def damage(self):
        return {'1': 'physical', '2': 'magic', '3': 'hybrid'}.get(self.cls, 'typeless')

    @property
    def element(self):
        return ('/'.join(ELEMENTS[i] for i in self.elements) + ' ') if self.elements else ''

    def skill_list(self, start):
        """The skills of a list written into the parameters from `start` on ("a,b" or "a&b"), and what follows it. Its length is not told."""
        end = start
        while end < len(self.params) and all(is_skill(x) for x in self.params[end].split('&')):
            end += 1
        return [x for p in self.params[start:end] for x in p.split('&')], self.params[end:]

    def after_this_turn(self, n):
        """Turns in which something the unit has just made possible can be used: the game counts the present turn as the first."""
        return FOREVER if n >= FOREVER else max(1, n - 1) if self.target == 'self' else max(1, n)


def knocks_out_itself(e):
    """Whether the unit is gone after this effect, so that it can do it only once."""
    itself = e.target == 'self'
    return e.kind == '11' or e.kind == '35' and itself and e[1] >= 100 or e.kind == '9' and itself and e[1] >= 100 or e.kind == '81' and e[8] >= 100


HANDLERS = {}


def on(passive, *kinds):
    def add(f):
        for k in kinds:
            HANDLERS[passive, k] = f
        return f
    return add


def read(e):
    """The Out of an effect; an empty one when it does nothing by itself, None when the type is not known."""
    f = HANDLERS.get((e.passive, e.kind))
    return f(e) if f else None


# ---------- damage ----------

def strike(e, power, stat, extra='', **more):
    """A hit for `power` percent of a stat."""
    if not power:
        return Out()
    names = {'atk': 'ATK', 'mag': 'MAG', 'def': 'DEF', 'spr': 'SPR', 'hybrid': 'ATK and MAG', 'mp': 'MP'}
    odd = {'atk': 'physical', 'mag': 'magic'}.get(stat, stat) != e.damage
    kind = 'magic' if e.damage == 'typeless' and stat in ('mag', 'spr') else 'physical' if e.damage == 'typeless' else e.damage
    parts = {'atk': power / 2, 'mag': power / 2} if stat == 'hybrid' else {stat: power}
    text = f"{tidy(power)}% {e.element}{e.damage + ' ' if e.damage != 'typeless' else ''}damage{f' from {names[stat]}' if odd else ''}{extra}"
    return Out(text, hits=[Hit(kind, parts, **more)])


@on(False, '1')
def _(e):
    return strike(e, e[7] * e[6] / 100 if e[6] else e[7], 'atk', f', accuracy +{e[8]}%' if e[8] else '')


@on(False, '15')
def _(e):
    return strike(e, e[6], 'mag')


@on(False, '21')
def _(e):
    return strike(e, e[3], 'atk', f', ignores {tidy(abs(e[4]))}% DEF', ignore=abs(e[4]))


@on(False, '70')
def _(e):
    return strike(e, e[3], 'mag', f', ignores {tidy(abs(e[4]))}% SPR', ignore=abs(e[4]))


@on(False, '22', '23')
def _(e):
    race = RACES[e[1] - 1] if 0 < e[1] <= 12 else 'a certain race'
    return strike(e, 100, 'atk' if e.kind == '22' else 'mag', f' ({tidy(e[4])}% against {race})')


@on(False, '40')
def _(e):
    out = strike(e, (e[9] + e[10]) / 2, 'hybrid')
    for hit in out.hits:
        hit.power = {'atk': e[9] / 2, 'mag': e[10] / 2}
    return out


@on(False, '42')
def _(e):
    times = (e[3] + e[4]) / 2
    out = strike(e, e[5] * times, 'atk', times=times)
    out.text = f"{spread(e[3], e[4])} attacks of {tidy(e[5])}% {e.element}{e.damage} damage each"
    return out


@on(False, '43')
def _(e):
    chance = 100 - e[4]
    return strike(e, e[3] * 1.5, 'atk', f' (critical, {tidy(chance)}% success)' if chance < 100 else ' (critical)', chance=chance / 100)


@on(False, '81')
def _(e):
    return strike(e, e[7], 'atk', f', costs the unit {tidy(e[8])}% of its max HP')


@on(False, '102')
def _(e):
    return multicast(e, e[4], e.text(1), e.ids(2), never=e.ids(3)) if len(e.params) > 3 else strike(e, e[3], 'def')


@on(False, '103')
def _(e):
    return strike(e, e[3], 'spr')


@on(False, '105')
def _(e):
    return Out(f'{tidy(e[3])}% {e.element}damage from {tidy(e[1])}% of MP (up to {tidy(e[2])})', hits=[Hit('physical' if e.cls == '1' else 'magic', {'mp': e[3]}, of_mp=(e[1] / 100, e[2]))])


@on(False, '124')
def _(e):
    weight = [num(x) for x in e.text(10).split(':')]
    mag, spr = (weight + [100 - weight[0]])[:2] if len(weight) == 2 else (weight[0], 100 - weight[0])
    power = {k: v for k, v in (('mag', e[8] * mag / 100), ('spr', e[9] * spr / 100)) if v}
    words = ' and '.join(f'{tidy(v)}% from {k.upper()}' for k, v in power.items())
    return Out(f'{e.element}evocation damage: {words}', hits=[Hit('evocation', power)])


@on(False, '72')
def _(e):
    step, times = (e[4] + e[5]) / 2 if e[5] else e[4], max(0, e[6] - 1)
    return strike(e, e[3] + step, 'mag', f', +{tidy(step)}% for each use in a row, up to {tidy(e[3] + step + step * times)}%', ramp=(step, times))


@on(False, '126')
def _(e):
    step, times = (e[5] + e[6]) / 2 if e[6] else e[5], max(0, e[7] - 1)
    return strike(e, e[4] + step, STATS[e[1] - 1] if 0 < e[1] < 5 else 'atk',
                  f', +{tidy(step)}% for each use in a row, up to {tidy(e[4] + step + step * times)}%', ramp=(step, times))


@on(False, '52')
def _(e):
    if len(e.params) < 5:
        return multicast(e, e[2], {'0': '1&2&3', '1': '2', '2': '1', '3': '3'}.get(e.text(1), ''))
    return strike(e, e[5], 'atk', f' by a jump that lands after {spread(e[3], e[4])} turn(s)', jump=True, wait=int((e[3] + e[4]) / 2 + .5), away=True)


@on(False, '134')
def _(e):
    return strike(e, e[5], 'atk', f' by a jump; use it again to land after {spread(e[3], e[4])} turn(s)', jump=True, wait=int(e[3]), away=True)


@on(False, '13')
def _(e):
    return strike(e, e[6], 'atk', f' after {tidy(e[1])} turn(s)', wait=int(e[1]))


@on(False, '25')
def _(e):
    out = strike(e, e[2], {'2': 'mag', '3': 'hybrid', '4': 'mag'}.get(e.cls, 'atk'), f', absorbs {tidy(e[1])}% of it as HP')
    out.facts = [('drain', e[1], 0)]
    return out


@on(False, '10')
def _(e):
    return Out(f"{tidy(e[2])}% {e.damage} damage to MP{f', absorbs {tidy(e[1])}% of it' if e[1] else ''}", [('osmose', e[1], 0)] if e[1] else [])


@on(False, '9')
def _(e):
    if e.target == 'self':
        return Out(f'costs the unit {spread(e[1], e[2])}% of its current HP')
    return Out(f"{e.element}{e.damage} damage of {spread(e[1], e[2])}% of the target's current HP", [('gravity', (e[1] + e[2]) / 2, 0)] if e.foe else [])


@on(False, '39')
def _(e):
    whose = ("the unit's current HP", "the unit's max HP", "the target's current HP", "the target's max HP")
    return Out(f'costs {tidy(e[2])}% of {whose[int(e[1]) % 4]}; damage of {tidy(e[4])}% of {whose[int(e[3]) % 4]}', [('gravity', e[4], 0)] if e[3] == 2 and e.foe else [])


@on(False, '41')
def _(e):
    if e.target == 'self':
        return Out(f'costs the unit {tidy(e[1])} HP')
    return Out(f'{tidy(e[1])} fixed {e.element}damage', [('fixed', e[1], 0)] if e.foe else [])


@on(False, '35')
def _(e):
    if e.target == 'self':
        return Out('knocks out the unit itself' + (f' ({tidy(e[1])}% chance)' if e[1] < 100 else ''))
    return Out(f'{tidy(e[1])}% chance to knock out at once', [('ko', e[1], 0)] if e.foe else [])


@on(False, '112', '113')
def _(e):
    out = strike(e, e[1], 'atk' if e.kind == '112' else 'mag', f", or {tidy(abs(e[2]))}% chance to knock out at once{f', ignores {tidy(abs(e[4]))}% DEF/SPR' if e[4] else ''}",
                 ignore=abs(e[4]))
    out.facts = [('ko', abs(e[2]), 0)]
    return out


@on(False, '139', '131')
def _(e):
    lasts = turns(e[5] if e.kind == '139' else e[4])
    if e.kind == '139' and e[3] and not e[2]:
        return Out(f'{tidy(e[3])} fixed {e.element}damage each turn{lasting(lasts)}')
    out = strike(e, e[2], STATS[int(e[1]) - 1] if 0 < e[1] < 5 else 'atk', f"{lasting(lasts)}{' while singing' if e.kind == '131' else ''}, each turn", over=max(1, min(lasts, 20)))
    for hit in out.hits:
        hit.power = {k: v * hit.over for k, v in hit.power.items()}
    out.sings = lasts if e.kind == '131' else 0
    return out


@on(False, '1010')
def _(e):
    much = f'{tidy(e[2])}% of max HP' if e[2] else f'{tidy(e[1])}'
    return Out(f'{much} as damage each turn{lasting(turns(e[3]))}')


@on(False, '1012')
def _(e):
    return Out(f'hex: {tidy(e[1])}% chance, {tidy(e[4])} damage a turn for each ailment and break on the target{lasting(turns(e[2]))}', [('hex', e[4] * e[1] / 100, turns(e[2]))])


@on(False, '159')
def _(e):
    return strike(e, e[4], STATS[int(e[3]) - 1] if 0 < e[3] < 5 else 'atk')


@on(False, '20', '90')
def _(e):
    stat, other = ('ATK', 'DEF') if e.kind == '20' else ('MAG', 'SPR')
    what = ' for the next normal attack' if e.kind == '20' else ' for the next ability'
    return Out(f'stores {stat} +{tidy(e[1])}% (up to {tidy(e[2])}%){what}' + (f', {other} -{tidy(e[3])}% meanwhile' if e[3] else ''), [(f'store_{stat.lower()}', e[1], 0)])


# ---------- buffs and breaks ----------

@on(False, '3', '58')
def _(e):
    v, lasts = e.first(4), turns(e[5])
    if not any(v):
        return Out()
    sing = ' (sings, cannot act meanwhile)' if e.kind == '58' else ''
    facts = [(f'break_{s}', -x, lasts) for s, x in zip(STATS, v) if x < 0] if e.foe else [(f'buff_{s}', x, lasts) for s, x in zip(STATS, v) if x > 0]
    return Out(grouped(v, upper) + lasting(lasts) + sing, facts, sings=lasts if sing else 0)


@on(False, '24')
def _(e):
    v, lasts = [-abs(x) for x in e.first(4)], turns(e[5])
    if not any(v):
        return Out()
    return Out(grouped(v, upper) + lasting(lasts), [(f'break_{s}', -x, lasts) for s, x in zip(STATS, v) if x] if e.foe or e.target == 'everyone' else [])


@on(False, '33')
def _(e):
    v, lasts = e.first(8), turns(e[10])
    if not any(v):
        return Out()
    facts = [(f'imperil_{n}', -x, lasts) for n, x in zip(ELEMENTS, v) if x < 0] if e.foe or e.target == 'everyone' else \
        [(f'resist_{n}', x, lasts) for n, x in zip(ELEMENTS, v) if x > 0]
    return Out(f'resistance {grouped(v, ELEMENTS)}{lasting(lasts)}', facts)


@on(False, '95')
def _(e):
    which = [n for i, n in enumerate(ELEMENTS) if e[i + 1]]
    return Out(f"adds {'/'.join(which)} to physical attacks{lasting(turns(e[9]))}", [(f'imbue_{n}', 1, turns(e[9])) for n in which])


@on(False, '149')
def _(e):
    v = [num(x) for x in e.text(2).split('&')][:8]
    kind = 'magic' if e[1] == 1 else 'abilities'
    return Out(f'{grouped(v, ELEMENTS)} damage of limit bursts and {kind}{lasting(turns(e[4]))}', [(f'amp_{n}', x, turns(e[4])) for n, x in zip(ELEMENTS, v) if x > 0])


@on(False, '120')
def _(e):
    return Out(f'limit burst damage {tidy(e[1]):+}%{lasting(turns(e[2]))}', [('amp_burst', e[1], turns(e[2]))])


@on(False, '171')
def _(e):
    return Out(f'power of limit bursts +{tidy(e[4] / 1)}%{lasting(turns(e[5]))}')


def boosted(e):
    """(skills, [class, types, percent, ..]) of an effect that raises the power of a list of skills, or of all skills of a class."""
    skills, rest = e.skill_list(0)
    return (skills, rest) if skills else ([], e.params[1:])


@on(False, '136')
def _(e):
    skills, rest = boosted(e)
    more, lasts = num(rest[2]) if len(rest) > 2 else 0, turns(num(rest[3])) if len(rest) > 3 else 0
    if not more:
        return Out()
    names = listed(dict.fromkeys(e.name('skill', s) for s in skills)) or 'its abilities'
    return Out(f'power of {names} +{tidy(more)}%{lasting(lasts)}', [('boost_skill', more, lasts)])


def races(e, slots):
    """({race: percent}, what follows) of the first `slots` places: "race&percent", "race,percent", or "-1" for none."""
    out, i = {}, 0
    for _ in range(slots):
        race, _, x = e.text(i + 1).partition('&')
        i += 1
        if num(race) > 0:
            if not x:
                x = e.text(i + 1)
                i += 1
            if num(x) and num(race) <= 12:
                out[int(num(race))] = num(x)
    return out, e.params[i:]


@on(False, '92', '93')
def _(e):
    (found, rest), kind = races(e, 8), 'physical' if e.kind == '92' else 'magic'
    words, lasts = grouped([found.get(i + 1, 0) for i in range(12)], RACES), turns(num(rest[0])) if rest else 0
    return Out(f'{kind} damage against {words}{lasting(lasts)}', [(f'killer_{kind}', max(found.values()), lasts)]) if found else Out()


@on(False, '153', '154')
def _(e):
    (found, rest), kind = races(e, 6), 'physical' if e.kind == '153' else 'magic'
    words, lasts = grouped([found.get(i + 1, 0) for i in range(12)], RACES, signed=False), turns(num(rest[1])) if len(rest) > 1 else 0
    return Out(f'{kind} damage from {words} less{lasting(lasts)}', [('guard_race', max(found.values()), lasts)]) if found else Out()


@on(False, '163')
def _(e):
    return Out(f"weapon resistance -{tidy(e[3])}%{lasting(turns(e[5]))}")


# ---------- protection ----------

@on(False, '101', '18', '19')
def _(e):
    kind, dim = {'101': ('', 'mitigate'), '18': ('physical ', 'mitigate_physical'), '19': ('magic ', 'mitigate_magic')}[e.kind]
    return Out(f'{kind}damage taken -{tidy(e[1])}%{lasting(turns(e[2]))}', [(dim, e[1], turns(e[2]))]) if e[1] else Out()


@on(False, '127')
def _(e):
    return Out(f'barrier against {tidy(e[1])} damage{lasting(turns(e[2]))}', [('barrier', e[1], turns(e[2]))])


def covering(e, who, low, high, chance, lasts, kind):
    dims = {0: ('cover_physical', 'cover_magic'), 1: ('cover_physical',), 2: ('cover_magic',)}[int(kind)]
    names = {0: 'all', 1: 'physical', 2: 'magic'}[int(kind)]
    out = Out(f"{tidy(chance)}% chance to take {names} damage for {who}{f', reduced by {spread(low, high)}%' if high else ''}{lasting(lasts)}",
              [(d, chance, lasts, 'allies' if who.startswith('all') else 'ally') for d in dims])
    out.covered = (low + high) / 2  # percent less for what it takes
    return out


@on(False, '96')
def _(e):
    sex = {1: 'female ', 2: 'male '}.get(e[2], '')
    out = covering(e, f"{'all' if e[1] else 'one'} {sex}{'allies' if e[1] else 'ally'}", e[3], e[4], e[5], turns(e[7]), e[9])
    if e[1] and not sex:
        out.facts += [('cover_all', e[5], turns(e[7]), 'allies')]
    return out


@on(False, '118')
def _(e):
    return covering(e, 'one chosen ally', e[1], e[2], e[3], turns(e[4]), e[6])


@on(True, '8', '59')
def _(e):
    return covering(e, {1: 'a female ally', 2: 'a male ally'}.get(e[1], 'an ally'), e[3], e[4], e[5], 0, 1 if e.kind == '8' else 2)


@on(False, '61')
def _(e):
    return Out(f'chance to be targeted {tidy(e[1]):+}%{lasting(turns(e[2]))}', [('provoke', e[1], turns(e[2]))] if e[1] > 0 else [])


@on(True, '24')
def _(e):
    return Out(f'chance to be targeted +{tidy(e[1])}%', [('provoke', e[1], 0)])


@on(True, '25')
def _(e):
    return Out(f'chance to be targeted -{tidy(e[1])}%', [('camouflage', e[1], 0)])


@on(False, '54')
def _(e):
    n = abs(e[1])
    return Out(f"mirage: evades {tidy(n)} physical attack{'s' * (n != 1)}{lasting(turns(e[2]))}", [('mirage', n, turns(e[2]))])


@on(True, '22')
def _(e):
    return Out(f'physical evasion +{tidy(e[1])}%', [('evade_physical', e[1], 0)])


@on(True, '54')
def _(e):
    parts = [x for x in (f'physical evasion +{tidy(e[1])}%' if e[1] > 0 else '', f'magic evasion +{tidy(e[2])}%' if e[2] > 0 else '') if x]
    return Out(', '.join(parts), [(d, x, 0) for d, x in (('evade_physical', e[1]), ('evade_magic', e[2])) if x > 0])


@on(False, '53')
def _(e):
    if len(e.params) > 3:
        return multicast(e, e[1], '', e.skill_list(3)[0] or e.ids(4))
    return Out(f'leaves the battle for {spread(e[1], e[2])} turns', [('hide', (e[1] + e[2]) / 2, 0)])


@on(True, '51')
def _(e):
    return Out(f'{tidy(e[2])}% chance to survive a deadly hit when above {tidy(e[1])}% HP ({tidy(e[4])} time{"s" * (e[4] != 1)})', [('survive', e[2], 0)])


@on(False, '84')
def _(e):
    return Out(f'nullifies {tidy(e[3])} spell(s) of anybody{lasting(turns(e[1]))}', [('runic', e[3], turns(e[1]))])


@on(False, '86')
def _(e):
    n = 'all' if e[2] < 0 else tidy(e[2])
    return Out(f'reflects {n} spell(s){lasting(turns(e[3]))}', [('reflect', 99 if e[2] < 0 else e[2], turns(e[3]))])


@on(False, '162')
def _(e):
    parts = grouped(e.first(2), ('physical accuracy', 'magic accuracy'))
    return Out(parts + lasting(turns(e[3])), [('accuracy_down', -min(e.first(2)), turns(e[3]))] if min(e.first(2)) < 0 else [])


# ---------- states ----------

@on(False, '7')
def _(e):
    v, lasts = e.first(8), turns(e[10])
    return Out(f'resistance to {grouped(v, STATES)}{lasting(lasts)}', [(f'ward_{n}', x, lasts) for n, x in zip(STATES, v) if x > 0]) if any(v) else Out()


@on(False, '89')
def _(e):
    v, lasts = e.first(6), turns(e[7])
    names = ('ATK break', 'DEF break', 'MAG break', 'SPR break', 'stop', 'charm')
    dims = ('ward_break',) * 4 + ('ward_stop', 'ward_charm')
    facts = {}
    for d, x in zip(dims, v):
        if x > 0:
            facts[d] = facts.get(d, 0) + (x / 4 if d == 'ward_break' else x)
    return Out(f'resistance to {grouped(v, names)}{lasting(lasts)}', [(d, x, lasts) for d, x in facts.items()]) if any(v) else Out()


@on(False, '6')
def _(e):
    v = e.first(8)
    return Out(f'inflicts {grouped(v, STATES, signed=False)}', [(f'inflict_{n}', x, 0) for n, x in zip(STATES, v) if x > 0] if e.foe or e.target == 'everyone' else []) if any(v) else Out()


@on(False, '34')
def _(e):
    v, most = e.first(8), int(abs(e[10]))
    real, count = [], [1.0]  # count[n]: chance that n of the ailments before this one were inflicted; they are tried in this order
    for x in (min(100, x) / 100 for x in v):
        real.append(tidy(100 * x * sum(count[:most])))
        count = [a * (1 - x) + b * x for a, b in zip([*count, 0], [0, *count])]
    return Out(f'inflicts {grouped(v, STATES, signed=False)} (at most {tidy(most)} of them)', [(f'inflict_{n}', x, 0) for n, x in zip(STATES, real) if x > 0] if e.foe else [])


@on(False, '88')
def _(e):
    return Out(f'inflicts stop {tidy(e[1])}%{lasting(turns(e[2]))}', [('inflict_stop', e[1], turns(e[2]))] if e.foe else [])


@on(False, '60')
def _(e):
    return Out(f'inflicts charm {tidy(e[2])}%{lasting(turns(e[1]))}', [('inflict_charm', e[2], turns(e[1]))] if e.foe else [])


@on(False, '68')
def _(e):
    return Out(f'berserk: attacks by itself with ATK +{tidy(e[2])}%{lasting(turns(e[1]))}', [('berserk', e[2], turns(e[1]))])


@on(False, '1011')
def _(e):
    return Out(f'the unit cannot act for the next {tidy(e[1] - 1)} turn(s)') if e[1] > 1 else Out()


def cures(states):
    states = list(states)
    return [('cure', len(states), 0)] * bool(states) + [(f'cure_{n}', 1, 0) for n in states]


@on(False, '5')
def _(e):
    which = {int(x) for x in map(num, e.params) if 0 < x <= 8}
    if not which:
        return Out()
    return Out('cures ' + ('all ailments' if len(which) == 8 else listed(STATES[i - 1] for i in sorted(which))), cures(STATES[i - 1] for i in sorted(which)) if not e.foe else [])


@on(False, '148')
def _(e):
    which = [n for n, x in zip(STATES, e.text(1).split('&')) if num(x)]
    return Out('cures ' + listed(which + (['zombie'] if e[2] else [])), cures(which))


@on(False, '111')
def _(e):
    stats, other = [n for n, x in zip(upper, e.first(4)) if x], [n for i, n in ((5, 'stop'), (6, 'charm')) if e[i]]
    parts = ([f"{'/'.join(stats)} breaks"] if stats else []) + other
    return Out(f'removes {listed(parts)}', ([('cure_break', len(stats), 0)] if stats else []) + [(f'cure_{n}', 1, 0) for n in other]) if parts else Out()


@on(False, '133')
def _(e):
    return Out('takes the breaks of the target on itself', [('cure_break', sum(1 for x in e.first(4) if x), 0)])


@on(False, '59')
def _(e):
    kind, limit = int(e[1]), abs(e[2]) if e[2] > 0 else 0
    what = {1: 'buffs', 2: 'breaks, stop, charm and berserk'}.get(kind, 'buffs and breaks')
    facts = []
    if e.foe and kind != 2:
        facts = [('dispel', 50 if limit else 100, 0)]
    elif not e.foe and kind == 2:
        facts = [('cure_break', 4, 0), ('cure_stop', 1, 0), ('cure_charm', 1, 0)]
    elif not e.foe and kind == 0:
        facts = [('dispel_ally', 100, 0)]
    return Out(f"removes {f'{tidy(limit)} of ' if limit else ''}all {what}" if limit else f'removes all {what}', facts)


@on(False, '141')
def _(e):
    ids = {num(x) for x in e.ids(1)}
    if ids <= set(range(27, 35)):
        return Out('removes resistance buffs of ' + ('all elements' if len(ids) == 8 else listed(ELEMENTS[i - 27] for i in sorted(ids))), [('dispel', 30, 0)] if e.foe else [])
    return Out('removes certain effects', [('dispel', 30, 0)] if e.foe else [])


# ---------- healing and gauges ----------

@on(False, '2', '38')
def _(e):
    if not e[3] and not e[4]:
        return Out()
    chance = f', {tidy(e[5])}% chance' if e.kind == '38' and e[5] < 100 else ''
    return Out(f"heals {tidy(e[3])} HP{f' + {tidy(e[4])}% of healing power' if e[4] else ''}{chance}", [('heal', (e[3], e[4], e[5] / 100 if chance else 1), 0)] if not e.foe else [])


@on(False, '16')
def _(e):
    return Out(f'heals {tidy(e[1])} HP', [('heal', (e[1], 0, 1), 0)])


@on(False, '17')
def _(e):
    return Out(f'restores {tidy(e[1])} MP', [('mp', e[1], 0)])


@on(False, '65')
def _(e):
    return Out(listed([f'{tidy(x)} {n}' for x, n in ((e[1], 'HP'), (e[2], 'MP')) if x]) + ' restored', [('heal', (e[1], 0, 1), 0)] * bool(e[1]) + [('mp', e[2], 0)] * bool(e[2]))


@on(False, '26', '64')
def _(e):
    if not e[1] and not e[2]:
        return Out()  # the blank of a random list: "No effect"
    if e.kind == '26':
        hp, mp, chance = (e[1] + e[2]) / 2, 0, e[3] / 100 if e[3] else 1
        words = f"heals {spread(e[1], e[2])}% of max HP{f' ({tidy(e[3])}% chance)' if chance < 1 else ''}"
    else:
        hp, mp, chance = e[1], e[2], 1
        words = 'restores ' + listed([f'{tidy(x)}% of max {n}' for x, n in ((hp, 'HP'), (mp, 'MP')) if x])
    return Out(words, [('heal', (hp * REFERENCE_HP / 100, 0, chance), 0)] * bool(hp) + [('mp_percent', mp, 0)] * bool(mp))


@on(False, '8', '56')
def _(e):
    lasts = turns(e[4])
    per = 1 if lasts >= FOREVER else max(1, lasts)
    sing = ' (sings, cannot act meanwhile)' if e.kind == '56' else ''
    return Out(f"heals {tidy(e[3] / per)} HP{f' + {tidy(e[1] / per)}% of healing power' if e[1] else ''} each turn{lasting(lasts)}{sing}", [('regen', (e[3] / per, e[1] / per, 1), lasts)], sings=lasts if sing else 0)


@on(False, '30', '57')
def _(e):
    lasts = turns(e[4])
    per = 1 if lasts >= FOREVER else max(1, lasts)
    sing = ' (sings, cannot act meanwhile)' if e.kind == '57' else ''
    return Out(f"restores {tidy(e[3] / per)} MP{f' + {tidy(e[1] / per)}% of healing power' if e[1] else ''} each turn{lasting(lasts)}{sing}", [('refresh', (e[3] / per, e[1] / per, 1), lasts)], sings=lasts if sing else 0)


@on(False, '4')
def _(e):
    return Out(f'revives with {tidy(e[1])}% HP', [('raise', e[1], 0)]) if e[1] else Out()


@on(False, '27')
def _(e):
    return Out(f'revives by itself with {tidy(e[1])}% HP when knocked out{lasting(turns(e[2]))}', [('reraise', e[1], turns(e[2]))])


@on(False, '11')
def _(e):
    return Out(f"knocks out the unit itself; the target gets {listed([f'{tidy(x)}% {n}' for x, n in ((e[1], 'HP'), (e[2], 'MP')) if x])}", [('sacrifice', e[1], 0)])


@on(False, '125', '1003')
def _(e):
    low, high = abs(e[1]) / 100, abs(e[2]) / 100
    if e.kind == '1003':
        low = high = abs(e[1]) / 100 if e[1] else 0
        if e[2]:
            return Out(f'fills {tidy(e[2])}% of the limit gauge', [('gauge', e[2] / 5, 0)])  # a gauge of 20 crystals
    if low >= 100:
        return Out('fills the limit gauge completely', [('gauge', 20, 0)])
    return Out(f'fills the limit gauge by {spread(low, high)} crystals', [('gauge', (low + high) / 2, 0)])


@on(False, '31')
def _(e):
    return Out('gives its own limit gauge to the target', [('entrust', 1, 0)])


@on(False, '63')
def _(e):
    return Out(f'limit gauge fills {tidy(e[1])}% faster{lasting(turns(e[2]))}', [('gauge_rate', e[1], turns(e[2]))])


@on(False, '32')
def _(e):
    return Out(f'fills the esper gauge by {spread(e[1], e[2])}', [('esper_gauge', (e[1] + e[2]) / 2, 0)])


@on(False, '83')
def _(e):
    return Out(f'sets current HP to {tidy(e[1])}')


@on(False, '1005')
def _(e):
    who = {0: 'itself', 1: 'all other allies', 2: 'all allies'}.get(e[1], 'allies')
    return Out(f'copies {"the buffs of the target" if e.foe else "its own buffs"} to {who}{lasting(turns(e[2]))}', [('share', 1, turns(e[2]), 'allies' if e[1] == 2 else 'other allies')] if e[1] else [])


# ---------- utility ----------

@on(False, '37')
def _(e):
    return Out('steals an item', [('steal', 1, 0)])


@on(False, '76')
def _(e):
    return Out('steals gil', [('pilfer', 1, 0)])


@on(False, '47')
def _(e):
    return Out('shows HP, stats and resistances of the enemy', [('libra', 1, 0)])


@on(False, '51')
def _(e):
    return Out('escapes from the battle', [('escape', 1, 0)])


@on(False, '50')
def _(e):
    return Out('throws items', [('throw', 1, 0)])


@on(False, '48')
def _(e):
    return Out('uses drinks', [('drink', 1, 0)])


@on(False, '28')
def _(e):
    names = listed(e.name('item', p) for p in e.params if num(p))
    return Out(f'uses {names} on all allies', [('salve', len([p for p in e.params if num(p)]), 0)])


@on(False, '119', '123')
def _(e):
    whose = ' when an ally is hit' if e.kind == '123' else ''
    return Out(f'{tidy(e[1])}% chance to counter physical hits{whose}{lasting(turns(e[4]))}', [('counter_physical', e[1], turns(e[4]))])


@on(False, '1013')
def _(e):
    return Out(f'can be aimed at {tidy(e[1])} enemies')


@on(False, '1009')
def _(e):
    return Out()


@on(False, '160')
def _(e):
    return Out('sets an area effect')


# ---------- skills that start others ----------

def multicast(e, times, schools='', skills=(), turns_=0, never=()):
    schools = [s for s in schools.split('&') if s in SCHOOLS and not (s == '5' and skills)]  # abilities: the listed ones, or all without a list
    words = [SCHOOLS[s] for s in schools if s != '5'] + ['its abilities'] * ('5' in schools)
    named = list(dict.fromkeys(e.name('skill', s) for s in skills))
    words += named if len(named) <= 6 else [*named[:6], f'{len(named) - 6} more']
    turns_ = e.after_this_turn(turns_) if turns_ else 0
    without = f" (not {listed(dict.fromkeys(e.name('skill', s) for s in never), 'or')})" if '5' in schools and never else ''
    out = Out(f"casts {listed(words)}{without} {tidy(times)} times in one turn{later(turns_)}", [('multicast', times, turns_)])
    out.cast = {'times': int(times), 'schools': schools, 'skills': list(skills), 'never': list(never), 'turns': turns_}
    return out


@on(False, '44')
def _(e):
    return multicast(e, 2, '2')


@on(False, '45')
def _(e):
    return multicast(e, 2, '1&2&3')


@on(False, '98')
def _(e):
    skills, rest = e.skill_list(3)
    return multicast(e, e[1], '', skills or e.ids(4), turns(num(rest[0])) if rest else 1)


@on(False, '97')
def _(e):
    return multicast(e, e[2], {'0': '1&2&3', '1': '2', '2': '1', '3': '3'}.get(e.text(1), ''), (), turns(e[4]))


@on(False, '168')
def _(e):
    return multicast(e, e[4], e.text(1), e.ids(2), turns(e[7]), e.ids(3))


@on(False, '1006')
@on(True, '1006')
def _(e):
    return multicast(e, e[1], '', e.skill_list(1)[0])


@on(True, '52')
def _(e):
    return multicast(e, e[2], {'0': '1&2&3', '1': '2', '2': '1', '3': '3'}.get(e.text(1), ''))


@on(True, '53')
def _(e):
    return multicast(e, e[1], '', e.skill_list(3)[0] or e.ids(4))


@on(True, '102')
def _(e):
    return multicast(e, e[4], e.text(1), e.ids(2), never=e.ids(3))


@on(True, '98')
def _(e):
    if len(e.params) > 5:
        return multicast(e, e[1], '', e.skill_list(3)[0])
    return Out(f"chain limit +{tidy(e[2])}%{f' with {weapons(e.ids(1))}' if e.ids(1) else ''}", [('chain_cap', e[2], 0)])


def marked(e):
    """(skills, what follows) of "2,2,501540,501550,..": one mark for each skill, then the skills."""
    return e.skill_list(next((i for i, x in enumerate(e.params) if is_skill(x.split('&')[0])), len(e.params)))


@on(False, '100')
def _(e):
    skills, rest = marked(e)  # then how many times, and turns
    times, lasts = (turns(num(x)) for x in (rest + ['99', '1'])[:2])
    times = times or FOREVER
    ready = min(e.after_this_turn(lasts), times)
    limit = f' ({often(times)})' if times < FOREVER else ''
    return Out(f"makes {listed(dict.fromkeys(e.name('skill', x) for x in skills))} usable{limit}{later(e.after_this_turn(lasts))}",
               links=[Link(x, 'unlock', changes={'ready': ready}) for x in skills])


@on(False, '99')
def _(e):
    before, rest = marked(e)  # then a mark and what it becomes after one of them, a mark and what it is else
    after = listed(dict.fromkeys(e.name('skill', s) for s in before), 'or')
    combo, plain = ([x for x in rest[i].split('&') if is_skill(x)] if len(rest) > i else [] for i in (1, 3))
    return Out(links=[Link(x, 'now') for x in plain] + [Link(x, 'combo', f'after {after}', {'after': before}) for x in combo])


@on(False, '130')
def _(e):
    # "4:1": after a use it has to load for 4 turns, and it starts with 1 of them loaded. Older rows have "4,1". Without a second number it starts loaded.
    wait, loaded = [int(num(x)) for x in (*e.text(3).split(':'), e.text(4) or e.text(3))[:2]]
    first = max(0, wait - loaded)
    note = f"every {wait + 1} turns{f', first on turn {first + 1}' if first else ''}"
    return Out(links=[Link(x, 'now', note, {'cd': wait + 1, 'first': first}) for x in e.ids(1)])


@on(False, '157')
def _(e):
    return Out(links=[Link(x, 'now', f'{often(e[4])} a battle', {'uses': int(e[4])}) for x in e.ids(1)])


@on(False, '132')
def _(e):
    chance = '' if e[4] >= 100 else f'{tidy(e[4])}% chance '
    return Out(links=[Link(x, 'now', f"{chance}{tidy(e[3])} turn(s) later", {'delay': int(e[3]), 'chance': min(1, e[4] / 100)}) for x in e.ids(1)])


@on(False, '71')
def _(e):
    return Out(links=[Link(x, 'now') for x in e.ids(1)])


@on(False, '29', '82')
def _(e):
    pairs = [(p.split('&') + ['0'])[:2] for p in e.params if '&' in p]
    if not pairs:
        pairs = [(e.params[i], e.params[i + 1]) for i in range(0, len(e.params) - 1, 2)]
    total = sum(num(c) for _, c in pairs) or 100
    return Out('one of these at random:', links=[Link(s, 'now', f'{tidy(num(c))}%', {'chance': num(c) / max(100, total)}) for s, c in pairs if num(s)])


@on(True, '35', '56')
def _(e):
    return Out(links=[Link(x, 'start', 'at the start of the battle and when revived') for x in e.ids(1)])


@on(True, '103')
def _(e):
    return Out(links=[Link(x, 'start', 'at the start of the battle') for x in e.ids(1)])


@on(True, '66')
def _(e):
    return Out(links=[Link(x, 'turn', f"at the start of each turn{f' ({tidy(e[2])}%)' if e[2] < 100 else ''}", {'chance': min(1, e[2] / 100)}) for x in e.ids(1)])


@on(True, '12', '41', '49', '50')
def _(e):
    kind = 'physical' if e.kind in ('12', '49') else 'magic'
    most = e[3] if e.kind in ('12', '41') else e[4]
    limit = f', {often(most)} a turn at most' if most else ''
    skills = e.ids(3) if e.kind in ('49', '50') else []
    out = Out(f"{tidy(e[1])}% chance to counter {kind} hits{'' if skills else ' with a normal attack'}{limit}", [(f'counter_{kind}', e[1], 0)])
    out.links = [Link(x, 'counter', f'when hit by {kind} damage', {'chance': e[1] / 100}) for x in skills]
    return out


@on(True, '100')
def _(e):
    arm = f'with {EQUIPMENT[e.text(4)]} ' if e[4] and e.text(4) in EQUIPMENT else ''
    return Out(links=[Link(x, 'attack', f'{arm}instead of the normal attack') for x in e.ids(1)])


@on(True, '72')
def _(e):
    return Out(links=[Link(x, 'burst', 'changes the limit burst') for x in e.ids(1)])


@on(True, '10002')
def _(e):
    who = e.names.get('unit', {}).get(e.text(1), 'a certain unit')
    return Out(links=[Link(x, 'ally', f'while {who} is in the battle') for i in (3, 4) for x in e.ids(i)])


# ---------- traits ----------

def weapons(ids):
    return ' or '.join(EQUIPMENT.get(i, '?') for i in ids)


SIX = ('HP', 'MP', 'ATK', 'DEF', 'MAG', 'SPR')


@on(True, '1')
def _(e):
    crit = f'critical hits of normal attacks +{tidy(e[7])}%' if e[7] else ''
    out = Out(', '.join(filter(None, (grouped([e[5], e[6], *e.first(4)], SIX), crit))), [('critical', e[7], 0)] if e[7] > 0 else [])
    out.stats = [('percent', None, [e[5], e[6], *e.first(4)])]
    return out


@on(True, '89')
def _(e):
    v = [e[5], e[6], *e.first(4)]
    out = Out(grouped(v, SIX, unit=''))
    out.stats = [('flat', None, v)]
    return out


@on(True, '6')
def _(e):
    v = [e[6], e[7], e[2], e[3], e[4], e[5]]
    arm = ('a two-handed ' if e[8] else '') + EQUIPMENT.get(e.text(1), '?')
    out = Out(f'{grouped(v, SIX)} with {arm}')
    out.stats = [('percent', ('two-handed ' if e[8] else '') + e.text(1), v)]
    return out


@on(True, '19')
def _(e):
    return Out(f'ATK +{tidy(e[1])}% with bare hands')


@on(True, '10004')
def _(e):
    elements, (hp, mp, atk, mag, defence, spr) = with_weapons(e, 6)
    which = '/'.join(ELEMENTS[int(num(x)) - 1] for x in elements)
    return Out(f'{grouped([num(x) for x in (hp, mp, atk, defence, mag, spr)], SIX)} with {'an' if which[0] in 'aeiou' else 'a'} {which} weapon')


LAST_STAND = {**{str(1 + i): n for i, n in enumerate(upper)}, **{str(5 + i): n for i, n in enumerate(upper)}, '47': 'limit gauge rate', '20': 'HP each turn', '22': 'MP each turn', '56': 'mirage', '57': 'physical damage reduction',
              '58': 'magic damage reduction', '215': 'HP barrier', '221': 'limit burst damage', **{str(12 + i): f'resistance to {n}' for i, n in enumerate(STATES)},
              **{str(23 + i): f'{n} resistance' for i, n in enumerate(ELEMENTS)}, **{str(63 + i): f'physical damage against {n}' for i, n in enumerate(RACES)},
              **{str(75 + i): f'magic damage against {n}' for i, n in enumerate(RACES)}, **{str(95 + i): f'resistance to {n} breaks' for i, n in enumerate(upper)}}


@on(True, '4', '10006')
def _(e):
    ids = e.text(1).split('&')
    what = '/'.join(dict.fromkeys(LAST_STAND.get(x, 'an effect') for x in ids))
    limit = f', {often(e[3])} a battle' if e[3] < 100 else ''
    lasts = turns(e[6]) if e[6] else FOREVER
    return Out(f"{what} {'-' if ids[0] in ('5', '6', '7', '8') else '+'}{tidy(abs(e[2]))}{'' if ids[0] in ('20', '22', '56', '215') else '%'} when HP is {f'above {tidy(e[4] - 1)}' if e[5] == 1 else f'below {tidy(e[4])}'}%{lasting(lasts)}{limit}",
               [('last_stand', abs(e[2]), 0)] if e[5] == 0 and ids[0] in ('1', '3') else [])


def with_one_weapon(both):
    """(in words, as score.py takes it): a trait for one weapon and no shield. both: also when the weapon takes both hands."""
    return ('with one weapon and no shield', 'no shield') if both else ('with a weapon in one hand and nothing in the other', 'free hand')


@on(True, '13', '70')
def _(e):
    words, how = with_one_weapon(e[3] > 0)
    stat = 'ATK' if e.kind == '13' else 'MAG'
    out = Out(f"doublehand: {stat} of equipment +{tidy(e[1])}%{f', accuracy +{tidy(e[2])}%' if e[2] > 0 else ''} {words}", [(f'doublehand_{stat.lower()}', e[1], 0)])
    out.stats = [('gear', (how, []), [0, 0, e[1] if stat == 'ATK' else 0, 0, e[1] if stat == 'MAG' else 0, 0])]
    return out


@on(True, '10003')
def _(e):
    v = [e[1], e[2], e[3], e[5], e[4], e[6]]
    words, how = with_one_weapon(e[7] > 0)
    out = Out(f'doublehand: {grouped(v, SIX)} of equipment {words}', [(f'doublehand_{n}', x, 0) for n, x in (('atk', v[2]), ('mag', v[4])) if x > 0])
    out.stats = [('gear', (how, []), v)]
    return out


@on(True, '69', '99')
def _(e):
    v = [0] * 6
    if 0 < e[1] < 5:
        v[int(e[1]) + 1] = e[2]
    arms = [x for x in e.ids(3) if x in WEAPONS] if e.kind == '99' else []
    arms = arms if len(arms) < len(WEAPONS) else []  # all of them: any weapon
    out = Out(f"{grouped(v, SIX)} of equipment with {'two weapons' if e.kind == '69' else 'one ' + (weapons(arms) or 'weapon')}")
    out.stats = [('gear', ('dual' if e.kind == '69' else 'single', arms), v)]
    return out


@on(True, '14')
def _(e):
    which = [p for p in e.params if p in WEAPONS]
    out = Out(f"dual wield: can hold two weapons{f' ({weapons(which)})' if which else ''}", [('dual_wield', 1, 0)])
    out.dual = which or list(WEAPONS)
    return out


@on(True, '5')
def _(e):
    out = Out(f'can equip {weapons(p for p in e.params if num(p))}')
    out.equips = [p for p in e.params if num(p)]
    return out


@on(True, '11', '105')
def _(e):
    many = [e.text(i).split('&') for i in (1, 2, 3 if e.kind == '11' else 2)]
    phys = {int(num(r)): num(x) for r, x in zip(many[0], many[1])}
    mag = {int(num(r)): num(x) for r, x in zip(many[0], many[2])}
    parts, facts = [], []
    for kind, found in (('physical and magic', phys), ) if phys == mag else (('physical', phys), ('magic', mag)):
        words = grouped([found.get(i + 1, 0) for i in range(12)], RACES)
        if words:
            parts.append(f'{kind} damage against {words}')
    for race in set(phys) | set(mag):
        if 0 < race <= 12 and max(phys.get(race, 0), mag.get(race, 0)) > 0:
            facts.append((f'slayer_{RACES[race - 1]}', max(phys.get(race, 0), mag.get(race, 0)), 0))
    return Out(', '.join(parts), facts)


def with_weapons(e, count):
    """(weapon types, the last `count` parameters): the types stand first, as "1,2,3" or "1&2&3"."""
    return [x for p in e.params[:-count] for x in p.split('&')], e.params[-count:]


@on(True, '75')
def _(e):
    arms, values = with_weapons(e, 3)
    out = HANDLERS[True, '11'](Effect('11', values, passive=True))
    return Out(f'{out.text} with {weapons(arms)}')


@on(True, '76')
def _(e):
    arms, values = with_weapons(e, 8)
    return Out(f'resistance {grouped([num(x) for x in values], ELEMENTS)} with {weapons(arms)}')


@on(True, '2')
def _(e):
    v = e.first(8)
    return Out(f'resistance to {grouped(v, STATES)}', [(f'immune_{n}', x, 0) for n, x in zip(STATES, v) if x > 0]) if any(v) else Out()


@on(True, '55')
def _(e):
    v = e.first(6)
    names = ('ATK break', 'DEF break', 'MAG break', 'SPR break', 'stop', 'charm')
    facts = [('immune_break', sum(max(0, x) for x in v[:4]) / 4, 0)] if any(x > 0 for x in v[:4]) else []
    return Out(f'resistance to {grouped(v, names)}', facts + [(f'immune_{n}', x, 0) for n, x in zip(('stop', 'charm'), v[4:]) if x > 0])


@on(True, '3')
def _(e):
    v = e.first(8)
    return Out(f'resistance {grouped(v, ELEMENTS)}', [(f'own_{n}', x, 0) for n, x in zip(ELEMENTS, v) if x]) if any(v) else Out()


@on(True, '42')
def _(e):
    which = [n for i, n in enumerate(ELEMENTS) if e[i + 1]]
    return Out(f"{'/'.join(which)} damage heals the unit", [('absorb', len(which), 0)])


@on(True, '17')
def _(e):
    out = Out(f'jump damage +{tidy(e[1])}%', [('boost_jump', e[1], 0)])
    out.boost = ('jump', e[1])
    return out


@on(True, '68')
def _(e):
    out = Out(f'limit burst damage +{tidy(e[1])}%', [('boost_burst', e[1], 0)])
    out.boost = ('burst', e[1])
    return out


@on(True, '21', '64')
def _(e):
    which = f" of {e.name('esper', e.text(2))}" if e[2] else ''
    out = Out(f'evocation damage{which} +{tidy(e[1])}%', [('boost_esper', e[1], 0)])
    if e.kind == '64':
        out.boost = ('evocation', e[1])
    return out


@on(True, '61')
def _(e):
    return Out('can evoke the esper of any ally', [('evoker', 1, 0)])


@on(True, '63')
def _(e):
    return Out(f"{grouped([e[5], e[6], *e.first(4)], SIX)} from {e.name('esper', e.text(7)) if e[7] else 'the equipped esper'}", [('esper_stats', max(e.first(4)), 0)])


@on(True, '73')
def _(e):
    skills, rest = boosted(e)
    cls, more = rest[0] if rest else '0', num(rest[2]) if len(rest) > 2 else 0
    which = listed(dict.fromkeys(e.name('skill', s) for s in skills)) or {'1': 'physical abilities', '2': 'magic abilities', '3': 'hybrid abilities'}.get(cls, 'certain abilities')
    out = Out(f'power of {which} +{tidy(more)}%')
    out.boost = ('skills', more, skills, cls if not skills else '')
    return out


@on(True, '32')
def _(e):
    return Out(f'restores {tidy(e[1])}% of max MP each turn', [('auto_mp', e[1], 0)])


@on(True, '33')
def _(e):
    return Out(f'fills its limit gauge by {tidy(e[1] / 100)} crystal(s) each turn', [('auto_gauge', e[1] / 100, 0)])


@on(True, '31')
def _(e):
    return Out(f'its limit gauge fills {tidy(e[1])}% faster', [('own_gauge_rate', e[1], 0)])


@on(True, '30')
def _(e):
    return Out(f"gains {tidy(e[1])}% of the MP that enemies spend on magic that hits it")


@on(True, '28')
def _(e):
    return Out(f"guarding heals {tidy(e[2])} HP{f' + {tidy(e[1])}% of healing power' if e[1] else ''}")


@on(True, '20')
def _(e):
    out = Out(f'counters {tidy(e[1])}% more often')
    out.boost = ('counter', e[1])
    return out


@on(True, '44')
def _(e):
    out = Out(f'normal attack hits {tidy(e[1])} times')
    out.boost = ('basic', e[1])
    return out


@on(True, '26')
def _(e):
    return Out(f'starts berserk with ATK +{tidy(e[1])}%{lasting(turns(e[2]))}')


@on(True, '77')
def _(e):
    return Out(f'abilities cost {tidy(e[1])}% less')


@on(True, '81')
def _(e):
    return Out('chain limit +200% with two weapons', [('chain_cap', 200, 0)])


@on(True, '48')
def _(e):
    return Out(f'songs cost {tidy(e[1])}% less MP')


@on(True, '9')
def _(e):
    return Out(f'potions and ethers restore {tidy(e[1])}% more', [('pharmacology', e[1], 0)])


@on(True, '10')
def _(e):
    return Out(f"uses {e.name('item', e.text(1))} by itself when HP is {'above' if e[4] else 'below'} {tidy(e[3] - 1)}%", [('auto_item', 1, 0)])


@on(True, '36')
def _(e):
    return Out('uses items by itself to cure ailments', [('auto_item', 1, 0)])


@on(True, '18')
def _(e):
    return Out('cures ailments after the battle')


@on(True, '29')
def _(e):
    parts = [f'{spread(a, b)} {n}' for a, b, n in ((e[1], e[2], 'HP'), (e[3], e[4], 'MP')) if a]
    return Out(f'restores {listed(parts)} every {tidy(e[5])} steps on maps', [('walk', e[3] or e[1], 0)])


@on(True, '16')
def _(e):
    return Out(listed([f'stealing {n} +{tidy(x)}%' for x, n in ((e[1], 'items'), (e[2], 'rare items')) if x]), [('steal_rate', max(e[1], e[2]), 0)])


@on(True, '46')
def _(e):
    return Out('stealing also takes gil', [('pilfer', 1, 0)])


@on(True, '37')
def _(e):
    return Out(f'gil from battles +{tidy(min(100, e[1]))}%', [('gil', min(100, e[1]), 0)])


@on(True, '47')
def _(e):
    return Out(listed([n for x, n in ((e[1], 'item drops'), (e[2], 'rare item drops')) if x]) + ' more often', [('drops', max(e[1], e[2]), 0)])


@on(True, '45')
def _(e):
    return Out(f'unit EXP +{tidy(e[1])}%', [('exp', e[1], 0)])


@on(True, '43')
def _(e):
    return Out(f"random fights {'-' if e[1] < 0 else '+'}{tidy(abs(e[1]))}%", [('encounter', -e[1], 0)] if e[1] < 0 else [])

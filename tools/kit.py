"""Everything a unit can do in one of its forms: its skills in words, and each fact with the way it comes into play."""
from copy import copy
from dataclasses import dataclass, field, replace

import effects as fx
import tables as t


@dataclass(frozen=True)
class Use:
    """How an effect comes into play. key: the command it belongs to; what is done by one command happens together."""
    key: str
    name: str
    src: str  # ability, magic, burst, trait, start, turn, counter, attack
    mp: float = 0
    gauge: float = 0  # crystals of the limit gauge
    cd: int = 1  # usable every n turns
    first: int = 0  # turns before the first use
    uses: int = 0  # per battle, 0: no limit
    chance: float = 1
    period: int = 1  # turns one use keeps the unit busy (jumps, combos)
    ready: int = 0  # another skill has to be used first and makes this one usable for so many turns, 0: always usable
    cycle: int = 1  # turns until that other skill can be used again
    setup: float = 0  # MP of that other skill for each turn it gives
    charge: float = 0  # crystals of that other skill, when it is a limit burst
    luck: float = 1  # share of the turns in which it is there at all, when that other skill comes by chance
    given: str = ''  # that other skill
    route: int = 0  # a skill can be reached in several ways, which do not add up
    branch: str = ''  # which of several random effects
    note: str = ''


def after(use, enabler, ready):
    """The use of a skill that `enabler` makes usable for `ready` turns after its own."""
    use = replace(use, given=enabler.key)
    if enabler.src in ('turn', 'counter'):  # tried again every turn
        return replace(use, first=max(use.first, enabler.first + 1), luck=1 - (1 - enabler.chance) ** min(ready, fx.FOREVER))
    if enabler.src == 'start':  # once
        return replace(use, ready=ready, cycle=fx.FOREVER + ready)
    if ready >= fx.FOREVER:
        return replace(use, first=max(use.first, enabler.first + 1), charge=enabler.gauge)
    return replace(use, first=max(use.first, enabler.first + 1), ready=ready, cycle=max(ready + 1, enabler.cd), setup=enabler.mp / ready,
                   luck=enabler.chance, charge=enabler.gauge)


def together(use, other):
    """`use` with what `other` has to wait for as well: the rarer of both windows, and the MP and luck of both unless one skill gives both."""
    same = use.given == other.given != ''
    rarer = min((u for u in (use, other) if u.ready), key=lambda u: u.ready / u.cycle, default=use)
    return replace(use, first=max(use.first, other.first), ready=rarer.ready, cycle=rarer.cycle, charge=max(use.charge, other.charge),
                   setup=max(use.setup, other.setup) if same else use.setup + other.setup, luck=min(use.luck, other.luck) if same else use.luck * other.luck)


@dataclass
class Command:
    use: Use
    school: str = ''  # 1 white, 2 black, 3 green, 4 blue, 5 ability
    hits: list = field(default_factory=list)  # (Hit, target, Use, elements)
    frames: dict = field(default_factory=dict)  # branch: (chance, frames of its hits)


class Kit:
    def __init__(self, tables, unit, series=None):
        """series: every list of skills the unit learns from; the game keeps a new one for forms that the server does not have yet."""
        self.t, self.unit, self.series = tables, unit, series or [unit[t.SERIES]]
        self.names = {'skill': tables.skill_names, 'item': tables.item_names, 'esper': tables.esper_names, 'unit': tables.names}
        self.told = None  # ids of the skills it has or can get; a combo needs one of them
        self.combos = {}  # skill that only comes after others: those others
        self.learnt = {s for s, *_ in self.learned()}
        self.read()
        self.told = self.walked
        self.read()

    def read(self):
        """Go through all skills once."""
        self.facts = []  # (dimension, value, turns, target, Use)
        self.commands, self.routes, self.walked = {}, 0, set()
        self.sings = {}  # {command: turns of its song, in which the unit cannot act}
        self.covered = {}  # {command: percent less damage for what it takes in the place of others}
        self.casts = []  # multicasts: {times, schools, skills, never, turns, use, always}
        self.stats, self.boosts, self.dual, self.equips = [], [], [], []  # equips: types of equipment beside those of the unit
        self.unknown = set()
        self.burst = self.unit[t.BURST]
        self.skills = [s for s in (self.root(*x) for x in self.learned()) if s]
        self.burst_skill = self.root(self.burst, 0, 'burst')

    def copy(self, skills=()):
        """The same kit, to be changed without a trace in this one, with more skills [(id, table)] from materia."""
        new = copy(self)
        for name in ('facts', 'stats', 'boosts', 'dual', 'equips'):
            setattr(new, name, list(getattr(self, name)))
        new.commands = {k: replace(c, hits=list(c.hits), frames=dict(c.frames)) for k, c in self.commands.items()}
        new.casts, new.sings, new.covered, new.walked = [dict(c) for c in self.casts], dict(self.sings), dict(self.covered), set(self.walked)
        for skill, kind in skills:
            new.root(skill, 0, kind)
        return new

    def learned(self):
        """[(skill, level, table)] this form knows at its highest level, in the order it learns them."""
        rarity, top, out = int(self.unit[t.RARITY]), int(self.unit[t.MAX_LEVEL]), {}
        for r in (r for s in self.series for r in self.t.learned[s]):
            stars, level = int(r[t.FROM_RARITY] or 0), int(r[t.LEVEL] or 0)
            if stars > rarity or stars == rarity and level > top or int(r.get(t.VISION) or 0):
                continue
            for key, kind in ((t.NEW_MAGIC, 'magic'), (t.NEW_ABILITIES, 'ability')):
                for skill in filter(lambda s: s not in ('', '0'), r[key].split(',')):
                    out.setdefault(skill, (stars, level, kind))
        return [(s, (stars, level), kind) for s, (stars, level, kind) in sorted(out.items(), key=lambda x: (x[1][0], x[1][1]))]

    def row(self, skill, kind):
        t_ = self.t
        order = {'burst': (t_.bursts, t_.abilities), 'magic': (t_.magic, t_.abilities)}.get(kind, (t_.abilities, t_.magic, t_.bursts))
        return next((table[skill] for table in order if skill in table), None)

    def root(self, skill, learned, kind):
        row = self.row(skill, kind)
        if not row:
            return None
        passive = row.get(t.PASSIVE) == '1' and kind != 'burst'
        name = self.t.burst_names.get(skill) if kind == 'burst' else self.t.skill_names.get(skill)
        use = Use(skill, name or 'Unnamed skill', 'trait' if passive else kind, route=self.route())
        node = self.walk(skill, use, kind, ())
        if node and learned:
            node['stars'], node['level'] = learned
        return node

    def route(self):
        self.routes += 1
        return self.routes

    def walk(self, skill, use, kind, seen, locked=False):
        """The skill as {n, mp, lines, sub, ..}; its facts and hits are added to the kit on the way. locked: only told, as it needs certain equipment
        or company."""
        row = self.row(skill, kind)
        if not row or skill in seen or len(seen) > 5:
            return None
        self.walked.add(skill)
        burst = row is self.t.bursts.get(skill)
        passive = row.get(t.PASSIVE) == '1' and not burst
        params, gauge = row[t.PARAMS], 0
        node = {'id': skill, 'n': (self.t.burst_names if burst else self.t.skill_names).get(skill) or use.name}
        if burst:
            levels = sorted(self.t.burst_levels[skill], key=lambda r: int(r[t.LEVEL]))
            if levels:
                params, gauge = levels[-1][t.PARAMS], int(levels[-1][t.GAUGE]) / 100
                node['levels'] = len(levels)
                node['gauge'] = fx.tidy(gauge)
        mp = fx.num(row.get(t.MP) or '0')
        if mp and not use.mp and use.src not in ('start', 'turn', 'counter', 'attack'):
            use = replace(use, mp=mp)
        if gauge:
            use = replace(use, gauge=gauge)
        if use.mp:
            node['mp'] = use.mp
        school = row.get(t.SCHOOL) or '5'
        node['kind'] = 'trait' if passive else 'burst' if burst else fx.SCHOOLS.get(school, 'abilities') if school != '5' else 'ability'
        need = self.need(row)
        if need:
            node['needs'] = need
            locked = True
        elements = tuple(i for i, x in enumerate(row.get(t.ELEMENTS, '').split(',')) if x not in ('', '0'))
        scopes, counts, frames = ((row.get(k) or '').split('@') for k in (t.SCOPE, t.COUNT, t.FRAMES))
        nth = lambda values, i: values[min(i, len(values) - 1)]
        lines, sub, params, unread, hits = [], [], params.split('@'), False, []
        effects = []
        for i, kind_ in enumerate(row[t.TYPES].split('@')):
            if not kind_ or kind_ == '0':
                continue
            target = 'self' if passive else fx.TARGETS.get((nth(scopes, i), nth(counts, i)), 'self')
            if target in ('ally', 'other ally') and use.src in ('start', 'turn', 'counter'):
                target = 'self'  # nobody chooses an ally there: "Auto-Protect" protects the unit
            e = fx.Effect(kind_, ''.join(params[i].split() if i < len(params) else ()).split(','), target, passive, row.get(t.CLASS, '4'), elements, self.names)
            effects.append((i, e))
        if any(fx.knocks_out_itself(e) for _, e in effects) and not passive:
            use = replace(use, uses=1)
        for i, e in effects:
            out = fx.read(e)
            if out is None:
                self.unknown.add((passive, e.kind))
                unread = True
                continue
            if out.text:
                lines.append(['' if passive else e.target, out.text])
            own = [int(h.split(':')[0]) for h in nth(frames, i).split('-') if h.split(':')[0].isdigit()] if out.hits else []
            hits += own
            if not locked:
                self.collect(e, out, use, school, elements, own)
            for link in out.links:
                child = self.follow(link, use, seen + (skill,), locked)
                same = next((x for x in sub if child and {**x, 'how': ''} == {**child, 'how': ''}), None)
                if same and child != same:  # the same answer to physical and to magic hits is told once
                    same['how'] = f"{same['how']}, or {child['how']}"
                elif child and not same:
                    sub.append(child)
        for r in self.t.families.get(skill, ()):
            family = self.t.family_names.get(r['wNqUFdyn'])
            if family and family not in node.setdefault('families', []):
                node['families'].append(family)
        if hits:
            node['frames'] = sorted(hits)
        if unread or not lines and not sub:  # the game's own words, without numbers
            text = self.t.short.get(skill)
            if text and text != 'None':
                lines.append(['', text])
        node['lines'] = lines
        if sub:
            node['sub'] = sub
        return node

    def need(self, row):
        """The equipment a skill needs, in words."""
        out = []
        for part in filter(None, (row.get(t.NEEDS) or '').split(',')):
            p = part.split('@')
            kind, _, key = (p[1] if len(p) > 1 else '').partition(':')
            if p[0] == '6':
                name = (self.t.gear_names if kind == '21' else self.t.materia_names).get(key)
            elif p[0] == '8':
                name = self.t.esper_names.get(kind)
            else:
                name = None
            if name not in out:
                out.append(name)
        return ' or '.join(filter(None, out)) or ('certain equipment' if out else '')

    def collect(self, e, out, use, school, elements, frames):
        for dimension, value, turns, *target in out.facts:
            self.facts.append((dimension, value, turns, *(target or [e.target]), use))
        self.stats += getattr(out, 'stats', [])
        self.dual += getattr(out, 'dual', [])
        self.equips += getattr(out, 'equips', [])
        if hasattr(out, 'boost'):
            self.boosts.append(out.boost)
        if out.sings:
            self.sings[use.key] = max(self.sings.get(use.key, 0), out.sings)
        if getattr(out, 'covered', 0):
            self.covered[use.key] = out.covered
        if hasattr(out, 'cast'):
            self.casts.append({**out.cast, 'use': use, 'always': e.passive})
        if out.hits:
            command = self.commands.setdefault((use.key, use.route), Command(use, school))
            command.use = replace(use, chance=1, first=max(command.use.first, use.first), period=max(command.use.period, use.period), **({'note': 'average of its random effects'} if use.branch else {}))
            for hit in out.hits:
                command.hits.append((hit, e.target, use, elements))
                if hit.away:
                    command.use = replace(command.use, period=max(command.use.period, use.period + hit.wait))
                elif hit.wait:
                    command.use = replace(command.use, first=max(command.use.first, use.first + hit.wait))
            command.frames[use.branch] = use.chance, sorted(command.frames.get(use.branch, (1, []))[1] + frames)

    def path(self, skill, seen=()):
        """(turns, MP, cooldown) of using a skill once, with all that has to come before it."""
        row = self.row(skill, 'ability') or {}
        mp, cd, own = fx.num(row.get(t.MP) or '0'), 1, 1
        for kind, params in zip(row.get(t.TYPES, '').split('@'), row.get(t.PARAMS, '').split('@')):
            if kind == '130':
                cd = int(fx.num(params.split(',')[2].split(':')[0])) + 1
            own = max([own] + [1 + hit.wait for hit in getattr(fx.read(fx.Effect(kind, params.split(','), 'enemy')), 'hits', ()) if hit.away])  # a jump
        before = [self.path(x, (*seen, skill)) for x in self.combos.get(skill, ()) if x not in seen and x != skill and x in (self.told or ())]
        if skill in self.learnt or not before:
            return own, mp, cd
        turns, more, wait = min(before)
        return turns + own, mp + more, max(cd, wait)

    def follow(self, link, use, seen, locked):
        name = self.t.skill_names.get(link.skill) or self.t.burst_names.get(link.skill) or use.name
        changes = dict(link.changes)
        delay = changes.pop('delay', 0)
        changes['chance'] = use.chance * changes.get('chance', 1)
        note = ', '.join(filter(None, (use.note, link.note)))
        if link.how == 'now':
            new = replace(use, note=note, branch=f'{use.branch}/{link.skill}' if link.changes.get('chance', 1) < 1 else use.branch, **changes)
            new = replace(new, first=new.first + delay)
        elif link.how in ('unlock', 'combo', 'ally'):  # a command of its own
            new = replace(use, key=link.skill, name=name, src='ability', mp=0, gauge=0, note=note or f'after {use.name}', chance=1, cd=1, branch='', route=self.route())
            if link.how == 'unlock':
                new = after(new, use, changes['ready'])
            elif link.how == 'combo':
                self.combos.setdefault(link.skill, changes['after'])
                before = [self.path(x) for x in changes['after'] if self.told is None or x in self.told]
                if before:
                    turns, mp, cd = min(before)
                    new = replace(new, first=max(turns, use.first), period=turns + 1, setup=mp, cd=cd)
                locked = locked or not before
            else:
                locked = True
        elif link.how == 'burst':
            row = self.t.bursts.get(link.skill)
            if row and not locked:
                self.burst = link.skill
            return {'id': link.skill, 'n': self.t.burst_names.get(link.skill, name), 'kind': 'burst', 'lines': [['', 'takes the place of the limit burst']], 'how': link.note} if row else None
        else:
            new = replace(use, key=f'{link.how}:{link.skill}', src=link.how, route=self.route(), uses=1 if link.how == 'start' else 0, note=note, mp=0, **changes)
        node = self.walk(link.skill, new, 'ability', seen, locked)
        if node and link.note:
            node['how'] = link.note
        return node

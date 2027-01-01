"""Make data/bosses.json: what the bosses of Story Season 1 and of its first trials are like, for the score of team.py.

usage: python3 tools/bosses.py <folder with the battle tables, *.tsv> <folder with mst_decoded/ and text_decoded/> <field_group_bindings.json>

ReVision's own files have the rules by which the monsters act, but not their stats: those come from the battle tables of the original game. Only
the small profiles are kept here. What a boss does in a turn is found by playing its rules 300 times, with its HP falling evenly over ten turns."""
import collections
import json
import random
import sys
from pathlib import Path

import effects as fx
import tables as t
from team import filled, plain
from units import dump

ROOT = Path(__file__).parent.parent
RACES = ['', *fx.RACES]
TURNS, FIGHTS = 10, 300
LEVELS, LEAST_HP = range(25, 71), 38000
OPTIONAL = {'1310506', '1121106'}  # thieves and wolves that nobody has to fight
MONSTER, NAME, HP, ATK, DEF, MAG, SPR, LEVEL = 'xqartN26', 'G4L0YIB2', 'fh31sk7B', '9NBV1XCS', 'Pn5w9dfh', '84FJM3PD', 'T8xMDAZ4', '7wV3QZ80'
ELEMENTS, AILMENTS, BREAKS, ACTIONS, RACE, MIND, SET = 'hn42BL3Q', 'D9Nb7jgd', 'Rcqa1Zt7', '4Y2DGP7m', 'a9qg8vnP', '8a6gAwN9', 'A5x02C6a'


def table(folder, name):
    with open(Path(folder) / f'{name}.tsv', encoding='utf8') as file:
        fields = json.loads(file.readline()[1:])['fields']
        return [dict(zip(fields, line.rstrip('\n').split('\t'))) for line in file]


def chosen(folder, bindings):
    """{monster: (its row, the HP of all in its fight)}: the strongest of each fight of the story whose level and HP are those of a boss."""
    parts, groups, lots, fights = (collections.defaultdict(list) for _ in range(4))
    for r in table(folder, 'F_MONSTER_PARTS_MST'):
        parts[r[MONSTER]].append(r)
    for r in table(folder, 'F_BATTLE_GROUP_MST'):
        groups[r['2fY1IomW']].append(r[MONSTER])
    for r in table(folder, 'F_BATTLE_LOTTERY_MST'):
        lots[r['c2gnh6Jd']].append(r['2fY1IomW'])
    for r in table(folder, 'F_MISSION_PHASE_MST'):
        fights[r['qo3PECw6']] += lots.get(r['6uIYE15X'], [])
    bound = json.loads(Path(bindings).read_text(encoding='utf8'))
    for mission, found in bound['missions'].items():
        fights[mission] += map(str, found)
    for name in (k for k in bound if k.endswith('scenario_links')):
        for mission, links in bound[name].items():
            fights[mission] += [str(x['group']) for x in links]
    out = {}
    for mission in sorted((m for m in fights if len(m) == 7 and m[:2] in ('11', '12', '13') and m not in OPTIONAL), key=int):
        for group in sorted(set(fights[mission])):
            hp = [max(int(p[HP]) for p in parts[i]) for i in groups.get(group, ()) if i in parts]
            rows = [p for i in groups.get(group, ()) for p in parts.get(i, ())]
            boss = max(rows, key=lambda p: int(p[HP]), default=None)
            if boss and int(boss[LEVEL]) in LEVELS and int(boss[HP]) >= LEAST_HP:
                out.setdefault(boss[MONSTER], (boss, sum(hp)))
    return out


def acts(rules, skills, row, seed=1):
    """A list of skills for each turn of 300 fights, by the rules of the monster: for each action the first one that holds. 'attack' is a normal attack."""
    chance, turns = random.Random(seed), []
    least, most = (int(x) for x in row[ACTIONS].split(','))
    for _ in range(FIGHTS):
        flags, used = set(), collections.Counter()
        for turn in range(TURNS):
            flags -= set(range(11, 21))  # these are gone when the turn ends
            hp, did = 100 * (1 - (turn + .5) / TURNS), []
            for _ in range(chance.randint(least, most)):
                does = 'attack'
                did.append(does)
                for n, r in enumerate(rules):
                    others, _, own = r['B2FW5Qjq'].partition('#')
                    terms = [(k, v.split(',')[0]) for k, _, v in (x.partition(':') for x in own.split('@')) if k not in ('non', '')]
                    skill = next((int(v) for k, v in terms if k == 'skill'), 0)
                    told = {'flg_off': lambda v: v not in flags, 'flg_on': lambda v: v in flags, 'hp_pr_under': lambda v: hp < v, 'hp_pr_over': lambda v: hp > v, 'limited_act': lambda v: used[n] < v,
                            'act': lambda v: turn + 1 == v, 'actbetween': lambda v: (turn + 1) % max(1, v) == 0, 'stup_buff': bool, 'stdown_buff': bool}
                    party = [x.split(':')[2] for x in others.split('@') if x.count(':') == 3 and x.split(':')[2] != 'non']  # what the other side did: nobody knows, so every second time
                    if not all(told[k](int(v)) for k, v in terms if k in told) or 'alive' in party or any(chance.random() < .5 for _ in party):
                        continue
                    if skill and (skill > len(skills) or not skills[skill - 1]) or chance.random() * 100 >= float(r['ixDq7yJ8'] or 100):
                        continue
                    does, _, changes = r['z5hB3P01'].partition('@')
                    used[n] += 1
                    values = [int(x) for x in changes.split('@')[0].split(',') if x]
                    for flag, to in zip(values[::2], values[1::2]):
                        if flag > 0:
                            (flags.add if to else flags.discard)(flag)
                    if does == 'skill':
                        did[-1] = skills[skill - 1] if skill else chance.choice([s for s in skills if s] or ['attack'])
                    elif does != 'attack':
                        did.pop()
                    break
                if does not in ('attack', 'skill'):
                    break  # it ends its turn
            turns.append(did)
    return turns


def effects(row):
    """[(effect, what it does)] of a skill of a monster; `enemy` is one of the player's units."""
    out, nth = [], lambda values, i: values[min(i, len(values) - 1)]
    params, scopes, counts = (row[k].split('@') for k in (t.PARAMS, t.SCOPE, t.COUNT))
    for i, kind in enumerate(row[t.TYPES].split('@')):
        target = {('1', '1'): 'enemy', ('1', '2'): 'enemies', ('1', '3'): 'random enemy'}.get((nth(scopes, i), nth(counts, i)), 'self')
        e = fx.Effect(kind, (params[i] if i < len(params) else '').split(','), target, cls=row.get(t.CLASS, '4'), elements=tuple(j for j, x in enumerate(row[t.ELEMENTS].split(',')) if x not in ('', '0')))
        done = fx.read(e)
        if done:
            out.append((e, done))
    return out


def profile(name, row, together, rules, skills, known):
    level = 1 + int(row[LEVEL]) / 100
    atk, mag = int(row[ATK]) ** 2 * level, int(row[MAG]) ** 2 * level
    turns = acts(rules, skills, row)
    rate = {s: n / len(turns) for s, n in collections.Counter(s for did in turns for s in did).items()}
    one = {'attack': [0, 0, 1, atk, 0]}  # what one use deals: physical and magic to all, whether it hits one unit, physical and magic of that
    inflicts, buffs, uses, magic = collections.Counter(), collections.defaultdict(list), collections.Counter(), 0
    for s in rate.keys() - {'attack'}:
        hit = one[s] = [0, 0, 0, 0, 0]
        for e, done in effects(known[s]):
            for h in done.hits if e.foe else ():
                kind = 0 if h.kind in ('physical', 'hybrid') else 1
                d = sum(h.power.values()) / 100 / (1 - min(h.ignore, 99) / 100) * h.chance * (mag if kind else atk)
                hit[kind + 3 * (e.target != 'enemies')] += d
                hit[2] = max(hit[2], e.target != 'enemies')
                if kind:
                    whole = rate[s] * d * (5 if e.target == 'enemies' else 1)
                    magic += whole
                    for x in e.elements:
                        uses[fx.ELEMENTS[x]] += whole / len(e.elements)
            for d, v, lasts, *_ in done.facts:
                if e.foe and d.startswith('inflict_'):
                    inflicts[d[8:]] += rate[s] * v / 100 * (5 if e.target == 'enemies' else 1)
                elif not e.foe and d.startswith('buff_'):
                    buffs[d[5:]].append((v, rate[s] * max(1, lasts) * TURNS))
    sums = sorted(([sum(one[s][i] for s in did) for i in range(5)] for did in turns), key=lambda x: x[0] + x[1] + (x[3] + x[4]) / 3)
    mean = lambda rows, i: sum(r[i] for r in rows) / len(rows)
    parts = [sums[i * len(sums) // 12:(i + 1) * len(sums) // 12] for i in range(12)]  # from the mildest twelfth of the turns to the worst
    resists = [int(x) for x in row[AILMENTS].split(',')], [int(x) for x in row[BREAKS].split(',')]
    bounded = lambda x: max(0, min(100, x))
    return {'n': name, 'level': int(row[LEVEL]), 'hp': int(row[HP]), 'def': int(row[DEF]), 'spr': int(row[SPR]), 'actions': round(len([s for d in turns for s in d]) / len(turns), 1), 'race': RACES[int(row[RACE])],
            'others': round(together / int(row[HP]) - 1, 2), 'elements': {e: int(x) for e, x in zip(fx.ELEMENTS, row[ELEMENTS].split(',')) if int(x)},
            'ailments': {**{x: bounded(v) for x, v in zip(fx.STATES, resists[0])}, 'stop': bounded(resists[1][4])}, 'stats': [bounded(x) for x in resists[1][:4]],
            'inflicts': {x: round(inflicts[x], 2) for x in fx.STATES}, 'buffs': {x: round(min(100, filled(buffs[x], plain))) for x in ('atk', 'def', 'mag', 'spr')}, 'uses': {e: round(v / magic, 2) for e, v in uses.items()},
            'mean': [round(mean(sums, i)) for i in (0, 1, 3, 4)],
            'turns': [[round(mean(p, 0)), round(mean(p, 1)), round(mean(p, 2), 2), round(mean(p, 3) / max(mean(p, 2), .01)), round(mean(p, 4) / max(mean(p, 2), .01))] for p in parts]}


def main(battle, game, bindings):
    rules = collections.defaultdict(list)
    for line in (Path(game) / 'mst_decoded/F_AI_MST.ndjson').read_text(encoding='utf8').splitlines():
        r = json.loads(line)
        rules[r[MIND]].append(r)
    names = {}
    for line in (Path(game) / 'text_decoded/F_TEXT_MONSTER_NAME.ndjson').read_text(encoding='utf8').splitlines():
        r = json.loads(line)
        names[r['key'].rsplit('_', 1)[1]] = r['v'][0]
    sets = {r[SET]: r['7qxLC5hP'].split(',') for r in table(battle, 'F_MONSTER_SKILL_SET_MST')}
    known = {r['6E5u1xrs']: r for r in table(battle, 'F_MONSTER_SKILL_MST')}
    out = [profile(names.get(i, row[NAME]), row, together, rules[row[MIND]], [s if s in known else '' for s in sets.get(row[SET], ())], known) for i, (row, together) in chosen(battle, bindings).items()]
    dump(out, ROOT / 'data/bosses.json')
    print(f'{len(out)} bosses')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])

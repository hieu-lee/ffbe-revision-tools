"""Build docs/data/units/<id>.json, one file for each unit of the game's files, and data/kits.json from the plain master tables.

usage: python3 tools/units.py <folder with mst_decoded/ and text_decoded/> [date of the tables, YYYY-MM-DD]

This needs the tables, so it runs on a PC that has the game. Everything after it (what is out, ranks, pages) needs only its result:
run tools/build.py next."""
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import effects as fx
import tables as t
from builds import builds, shared
from kit import Kit
from score import Score

ROOT = Path(__file__).parent.parent
ROLES = {'1': 'physical attacker', '2': 'magic attacker', '3': 'physical tank', '4': 'magic tank', '5': 'healer', '6': 'support', '7': 'breaker', '8': 'versatile'}
STATS = ('hp', 'mp', 'atk', 'def', 'mag', 'spr')


def dump(value, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf8')


def pool(tables):
    """{first 8 digits of the id: {stars: unit row}}: every unit that can be summoned or earned below Neo Vision. Pots, moogles and guests are none."""
    forms = defaultdict(dict)
    for i, u in tables.units.items():
        if u[t.SHIFTED] == '0' and u[t.VISION] == '0' and tables.names.get(i, '<')[0] != '<' and int(i[:8]) < 70000000:
            forms[i[:8]][int(u[t.RARITY])] = u
    return {b: dict(sorted(f.items())) for b, f in forms.items() if min(f) <= 5 and any(tables.learned[u[t.SERIES]] for u in f.values())}


def cap(forms):
    """The highest stars the server knows for a unit: forms it has not opened stand in a list of skills of their own."""
    first = next(iter(forms.values()))[t.SERIES]
    return max(s for s, u in forms.items() if u[t.SERIES] == first)


def reward(tables, text):
    """The trust reward "21:303002000:1:.." as {n name, type, lines}."""
    kind, _, rest = text.partition(':')
    key = rest.split(':')[0]
    if kind == '21' and key in tables.gear:
        r = tables.gear[key]
        stats = dict(zip(STATS, (int(r[k]) for k in t.GEAR_STATS)))
        lines = [', '.join(f'{k.upper()} +{v}' for k, v in stats.items() if v)]
        element = [fx.ELEMENTS[i] for i, x in enumerate(r[t.ELEMENTS].split(',')) if x == '1']
        lines += [f"{'/'.join(element)} element"] if element else []
        if r[t.BOTH_HANDS] == '1':
            lines.append('two-handed')
        for field, names in ((t.RES_ELEMENT, fx.ELEMENTS), (t.RES_STATE, fx.STATES)):
            found = fx.grouped([int(x) for x in r[field].split(',')], names)
            lines += [f'resistance {found}'] if found else []
        name, what = tables.gear_names.get(key), fx.EQUIPMENT.get(r[t.GEAR_KIND], 'equipment')
    elif kind == '22' and key in tables.materia:
        r, lines = tables.materia[key], []
        name, what = tables.materia_names.get(key), 'materia'
    else:
        return None
    for field, kind in (('t42Xb3jV', 'ability'), ('GiBvPK84', 'magic')):
        for skill in filter(None, r[field].split(',')):
            lines += describe(tables, skill, kind)
    return {'n': name if name and name != 'collab' else 'Unnamed reward', 'type': what, 'lines': [x for x in lines if x]}


def describe(tables, skill, kind):
    """A skill of a piece of equipment in lines."""
    unit = {t.BURST: '', t.SERIES: '', t.RARITY: '7', t.MAX_LEVEL: '120'}
    node = Kit(tables, unit).root(skill, 0, kind)
    if not node:
        return []

    def words(n):
        return [f'{to}: {text}' if to and to != 'self' else text for to, text in n['lines']] + \
            [f"[{': '.join(filter(None, (s.get('how'), s['n'])))}: {'; '.join(words(s))}]" for s in n.get('sub', ())]
    return [x[1:-1] if x[0] == '[' else x for x in words(node) if x] if node['kind'] == 'trait' else [f"{node['n']}: {'; '.join(words(node))}"]


def magic(unit):
    """Magic of which level can be set as materia."""
    return {fx.SCHOOLS[str(i + 1)].split()[0]: int(x) for i, x in enumerate(unit[t.AFFINITY].split(',')) if int(x or 0)}


def build(tables, base, forms, unread, kits, shelf):
    """The file of a unit. The builds of the forms with numbers that will stay go into `kits`, for team.py. shelf: the materia and weapons that every unit can have."""
    series = list(dict.fromkeys(u[t.SERIES] for u in forms.values()))
    top = cap(forms)
    last = forms[max(forms)]
    out = {'id': base, 'n': tables.names[last[t.UNIT]], 'min': min(forms), 'cap': top,
           'sex': {'1': 'male', '2': 'female'}.get(last[t.SEX], 'other'), 'roles': [ROLES[r] for r in last[t.ROLES].split(',') if r in ROLES],
           'tags': [n for n in (tables.tag_names.get(x) for x in last[t.TAGS].split(',')) if n and n.lower() not in fx.ELEMENTS and n not in ('Male', 'Female')]}
    trust = reward(tables, forms[top][t.TRUST])
    if trust:
        out['trust'] = trust
    out['forms'] = []
    skills = {}
    for stars, u in forms.items():
        kit = Kit(tables, u, series)
        unread |= kit.unknown
        for s in kit.skills:
            skills[s['id']] = s
        if stars < min(top, 5):  # what it was on the way; nobody ranks it. A unit of 6★ may come out with 5★ first
            continue
        score = Score(kit)
        dims = score.dimensions()
        stats = {n: [int(x) for x in u[k].split(',')[1:3]] for n, k in zip(STATS, t.STATS)}
        out['forms'].append({
            's': stars, 'id': u[t.UNIT], 'level': int(u[t.MAX_LEVEL]), 'stats': stats, 'slots': int(u[t.SLOTS]),
            'equip': [fx.EQUIPMENT[x] for x in u[t.EQUIP].split(',') if x in fx.EQUIPMENT], 'magic': magic(u),
            'elements': {n: v for n, v in zip(fx.ELEMENTS, score.resist['elements']) if v},
            'states': {n: v for n, v in zip(fx.STATES, score.resist['states']) if v},
            'burst': kit.burst_skill, 'dims': dims,
            **({'late': True} if score.late() else {})})
        if not score.late():
            kits.setdefault(base, {})[str(stars)] = [b | ({'healer': 1} if 'healer' in out['roles'] else {}) for b in builds(tables, u, series, shelf.also(tables, [forms[top][t.TRUST]]))]
    out['skills'] = sorted(skills.values(), key=lambda s: (s['stars'], s['level']))
    return out


def every(tables, released, unread, kits):
    """{id: the file of the unit}. released: ids of the units that are out, whose trust rewards all others can have."""
    found = pool(tables)
    shelf = shared(tables, [found[i][cap(found[i])][t.TRUST] for i in sorted(released) if i in found])
    return {base: build(tables, base, forms, unread, kits, shelf) for base, forms in found.items()}


def content(unit):
    """What the game tells about a unit, without what is calculated from it."""
    return {**unit, 'forms': [{k: v for k, v in f.items() if k not in ('dims', 'late')} for f in unit['forms']]}


def compare(before, after, day):
    """Events for the units that are new or have other numbers than in the files before."""
    changed = [(i, 'has new numbers in the game files' if i in before else 'is new in the game files') for i, u in after.items() if i not in before or content(before[i]) != content(u)]
    if len(changed) > 60:
        return [{'d': day, 't': 'data', 'id': '', 'n': 'Game files', 'x': f'have new numbers for {len(changed)} units'}]
    return [{'d': day, 't': 'data', 'id': i, 'n': after[i]['n'], 'x': x} for i, x in changed]


def main(folder, when=None):
    if when and not re.fullmatch(r'\d{4}-\d\d-\d\d', when):
        raise SystemExit(f'not a date: {when}')
    when = when or date.today().isoformat()
    tables, out = t.Tables(folder), ROOT / 'docs/data/units'
    unread, kits = set(), {}  # effect types that effects.py does not know
    released = json.loads((ROOT / 'data/status.json').read_text(encoding='utf8'))['units']
    units = every(tables, released, unread, kits)
    before = {p.stem: json.loads(p.read_text(encoding='utf8')) for p in out.glob('*.json')}
    known, history = ROOT / 'data/tables.json', ROOT / 'data/history.json'
    if before and known.exists() and json.loads(known.read_text(encoding='utf8'))['tables'] < when:  # else only the wording of this program changed
        events = compare(before, units, when) + (json.loads(history.read_text(encoding='utf8')) if history.exists() else [])
        history.write_text(json.dumps(sorted(events, key=lambda e: e['d'], reverse=True), ensure_ascii=False, indent=1) + '\n', encoding='utf8')
    for i in before.keys() - units.keys():
        (out / f'{i}.json').unlink()
    for i, u in units.items():
        dump(u, out / f'{i}.json')
    dump({'tables': when, 'units': len(units)}, known)
    (ROOT / 'data/kits.json').write_text('{\n' + ',\n'.join(f'{json.dumps(i)}:{json.dumps(k, ensure_ascii=False, separators=(",", ":"))}' for i, k in kits.items()) + '\n}\n', encoding='utf8')  # a line for each unit
    kinds = sorted('passive ' * passive + kind for passive, kind in unread)
    print(f"{len(units)} units, effect types not read: {', '.join(kinds) or 'none'}")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:3])

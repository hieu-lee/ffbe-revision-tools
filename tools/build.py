"""Join what the units can do (docs/data/units) with what is out and planned (data/status.json) into the files the site and its readers load:
docs/data/index.json, ranks.json (units that are out), ranks-all.json (with the planned ones), new.json and chains.json. Ranks are made anew each time.

usage: python3 tools/build.py"""
import json
import re
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple

import team
from dims import DIMS, GROUPS, MAIN
from effects import STATES

ROOT = Path(__file__).parent.parent
NEAR = 2  # the ranking with planned units looks so many months ahead
NOTES = {('20100010', 5): 'His Full Break is the same skill as Vaan\'s, 30% on all four stats for three turns. He stands above Vaan as he deals more damage himself. None of his 6★ skills counts yet.'}  # (unit, stars): what its page says about its place
WORTH = ROOT / 'data/worth.json'
TARGET = {'self': 'itself', 'ally': 'one ally', 'other ally': 'another ally', 'allies': 'all allies', 'other allies': 'all other allies', 'everyone': 'everyone',
          'enemy': 'one enemy', 'enemies': 'all enemies', 'random enemy': 'enemies at random', 'random ally': 'a random ally'}


def read(path, default=None):
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else default


def dump(value, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf8')


# ---------- names, forms ----------

def finder(units):
    """name -> id. "Lenna" of the schedule is "Lenna (FFV)" in the game; of two units with one name the older one is meant."""
    exact, loose = defaultdict(list), defaultdict(list)
    for i, u in units.items():
        name = u['n'].casefold().replace('’', "'")
        exact[name].append(i)
        loose[name.split(' (')[0]].append(i)
    def find(name):
        key = name.casefold().replace('’', "'")
        return min(exact.get(key) or loose.get(key) or [None], key=lambda i: (len(i or ''), i or ''))
    return find


def form(unit, stars):
    """The form with these stars, else the nearest one below. None: the files only have higher ones."""
    return max((f for f in unit['forms'] if f['s'] <= stars), key=lambda f: f['s'], default=None)


def plan(schedule, find):
    """({id: first date}, {id: {stars: date}}, names without a unit)"""
    dates, stars, unknown = {}, defaultdict(dict), []
    for patch in schedule:
        for item in patch['items']:
            for name in item.get('names', []):
                i = find(name)
                if i:
                    dates.setdefault(i, patch['date'])
                elif name not in unknown:
                    unknown.append(name)
            for name, s in item.get('stars', []):
                i = find(name)
                if i:
                    stars[i].setdefault(s, patch['date'])
                elif name not in unknown:
                    unknown.append(name)
    for i, s in stars.items():  # some only have a date for an awakening
        dates.setdefault(i, min(s.values()))
    return dates, stars, unknown


# ---------- ranks ----------

def ranks(pool):
    """{dimension: [entry with id, r rank, tie how many share it]} for {id: {dimension: entry}}, best first. Equal scores share a rank, and the
    next one counts them all: 1, 2, 2, 4."""
    out = {}
    for d in DIMS:
        rows = sorted(((e[d]['s'], i) for i, e in pool.items() if d in e), key=lambda x: (-x[0], x[1]))
        if not rows:
            continue
        table, scores = [], [s for s, _ in rows]
        for s, i in rows:
            entry = {'id': i, 'r': scores.index(s) + 1, **pool[i][d]}
            if scores.count(s) > 1:
                entry['tie'] = scores.count(s)
            table.append(entry)
        out[d] = table
    return out


def places(scores):
    ordered = sorted(scores.values(), reverse=True)
    return {i: ordered.index(x) + 1 for i, x in scores.items()}


def would(dims, table):
    """{dimension: entry with r and tie}: the place a unit that is not out would take among those that are."""
    out = {}
    for d, e in dims.items():
        scores = [x['s'] for x in table.get(d, [])]
        out[d] = {**e, 'r': 1 + sum(s > e['s'] for s in scores)}
        if e['s'] in scores:
            out[d]['tie'] = 1 + scores.count(e['s'])
    return out


def best(own):
    """The places worth telling: [[dimension, rank, tie]], main dimensions first at the same rank. A place that many share says little."""
    rows = [(e['r'] + (e.get('tie', 1) - 1) / 2, d not in MAIN, list(DIMS).index(d), d, e) for d, e in own.items()
            if e['r'] <= 10 and e.get('tie', 1) <= 5 and DIMS[d][0] not in ('utility', 'own', 'immune', 'counter') and d not in ('hide', 'camouflage', *(f'cure_{n}' for n in STATES))]
    found, seen = [], set()
    for _, _, _, d, e in sorted(rows, key=lambda x: x[:3]):
        key = (DIMS[d][0], e['by']) if DIMS[d][0] in ('imperil', 'imbue', 'resist', 'element', 'ward', 'inflict') else d  # one skill counts once
        if key not in seen:
            seen.add(key)
            found.append([d, e['r'], e.get('tie', 1)])
    return found[:8]


# ---------- highlights ----------

def amount(d, v):
    unit = DIMS[d][2]
    if unit == '%':
        return f'{v:g}%'
    return f'{v:,.0f}' if unit in ('dmg', 'hp', 'pts', 'mp') else f'{v:g}' + (f' {unit}' if unit not in ('', 'x') else '')


def when(e):
    if e.get('src') == 'trait':
        return 'trait'
    return 'every turn' if e['u'] >= .995 else f"{e['u'] * 100:.0f}% of the turns"


LINES = (('Buffs the team', 'buff_atk buff_def buff_mag buff_spr share'), ('Amplifies', 'amp_burst amp_fire amp_ice amp_lightning amp_water amp_wind amp_earth amp_light '
         'amp_dark killer_physical killer_magic'), ('Breaks', 'break_atk break_def break_mag break_spr'),
         ('Imperils', 'imperil_fire imperil_ice imperil_lightning imperil_water imperil_wind imperil_earth imperil_light imperil_dark'),
         ('Imbues', 'imbue_fire imbue_ice imbue_lightning imbue_water imbue_wind imbue_earth imbue_light imbue_dark'),
         ('Raises resistance', 'resist_fire resist_ice resist_lightning resist_water resist_wind resist_earth resist_light resist_dark'),
         ('Protects', 'mitigate mitigate_physical mitigate_magic barrier cover_physical cover_magic provoke mirage'),
         ('Heals', 'heal regen raise reraise mp refresh gauge gauge_rate esper_gauge'), ('Removes', 'cure cure_break cure_stop dispel'),
         ('Wards off', 'ward_poison ward_blind ward_sleep ward_silence ward_paralysis ward_confusion ward_disease ward_petrify ward_break ward_stop ward_charm'),
         ('Inflicts', 'inflict_poison inflict_blind inflict_sleep inflict_silence inflict_paralysis inflict_confusion inflict_disease inflict_petrify inflict_stop inflict_charm'))
# How a value is told where "name value" would read badly.
SAY = {'heal': '{} HP', 'regen': '{} HP each turn', 'raise': 'revives with {} HP', 'reraise': 'reraise with {} HP', 'mp': '{} MP', 'refresh': '{} MP each turn', 'gauge': 'limit gauge {}',
       'gauge_rate': 'limit gauge {} faster', 'esper_gauge': 'esper gauge {}', 'cure': '{} ailments', 'cure_break': '{} breaks', 'cure_stop': 'stop', 'dispel': 'dispels enemies',
       'provoke': 'provokes {}', 'mirage': 'mirage x{}', 'barrier': 'barrier of {}', 'share': 'copies buffs'}


def highlights(dims):
    """What the unit is good for, in a few lines."""
    out = []
    attacks = [(dims[d]['s'], d) for d in ('physical', 'magic', 'hybrid', 'evocation') if d in dims]
    if attacks:
        d = max(attacks)[1]
        e = dims[d]
        twice = f" ({e['note']})" if 'times in one turn' in e.get('note', '') else ''
        out.append(f"Attacks: {e['by']}{twice}, {e['v']:,} {d} damage to {TARGET[e['to']]}, {when(e)}.")
    if 'burst' in dims:
        e = dims['burst']
        out.append(f"Limit burst: {e['by']}, {e['v']:,} damage to {TARGET[e['to']]}, {when(e)}.")
    if 'chain' in dims and dims['chain']['v'] >= 4:
        out.append(f"Chains: {dims['chain']['v']} hits with {dims['chain']['by']}.")
    for title, keys in LINES:
        by = defaultdict(list)
        for d in keys.split():
            if d in dims:
                by[dims[d]['by'], when(dims[d]), dims[d]['to']].append(d)
        parts = []
        for (skill, often, to), ds in by.items():
            same, said = defaultdict(list), []
            for d in ds:
                if d in SAY:
                    said.append(SAY[d].format(amount(d, dims[d]['v'])))
                    continue
                name = re.sub('^More | (buff|break|imperil|imbue|resistance)$|^Resistance to ', '', DIMS[d][1])
                same['' if DIMS[d][2] == '' else amount(d, dims[d]['v'])].append(name if name[1:2].isupper() else name[0].lower() + name[1:])
            if 'cure' in ds and 1 < len(states := [n for n in STATES if dims.get(f'cure_{n}', {}).get('by') == skill]) < 8:
                said[0] += f" ({'/'.join(states)})"
            what = ', '.join([('all elements' if len(n) == 8 else '/'.join(n)) + (f' {v}' if v else '') for v, n in same.items()] + said)
            more = [f"{amount(ds[0], m['v'])}{'' if m['to'] == to else f' for {TARGET[m['to']]}'} with {m['by']}" for m in (dims[d].get('max') for d in ds) if m and len(ds) == 1]
            parts.append(f"{what} ({', '.join([skill, TARGET[to], often, *more])})")
        if parts:
            out.append(f'{title}: {"; ".join(parts[:4])}.')
    if 'multicast' in dims:
        out.append(f"Uses {dims['multicast']['v']:g} skills in one turn with {dims['multicast']['by']}.")
    return out


# ---------- all together ----------

def months_after(day, months):
    """The same day some months later, or the last one of that month: "2026-12-31" and 2 give "2027-02-28"."""
    year, month, date_ = (int(x) for x in day.split('-'))
    year, month = year + (month - 1 + months) // 12, (month - 1 + months) % 12 + 1
    return f'{year}-{month:02}-{min(date_, monthrange(year, month)[1]):02}'


class Planned(NamedTuple):
    units: dict  # without those of which the files only have higher forms
    released: dict
    now: dict  # {id: dims} of the units that are out and ranked
    both: dict  # the same with those of the next two months
    soon: dict  # {id: date}
    most: object  # most(id): the stars a unit has today, or comes out with
    schedule: list
    coming: list
    window: list
    stars: dict
    unknown: list


def planned(units, status):
    """What follows from the schedule and the units that are out: which form of which unit is ranked, and the patches to come."""
    find = finder(units)
    dates, stars, unknown = plan(status['schedule'], find)
    units = {i: u for i, u in units.items() if form(u, status['units'].get(i, {}).get('max', 9))}  # numbers of more stars than it has would mislead
    released = {i: s for i, s in status['units'].items() if i in units}
    today = {i: form(units[i], s['max']) for i, s in released.items()}
    now = {i: f['dims'] for i, f in today.items() if not f.get('late')}  # numbers that will not stay are not ranked
    soon = {i: d for i, d in dates.items() if i not in status['units']}
    schedule = []
    for p in status['schedule']:
        ids = list(dict.fromkeys(filter(None, (find(n) for item in p['items'] for n in item.get('names', [])))))
        ups = [[find(n), s] for item in p['items'] for n, s in item.get('stars', []) if find(n)]
        schedule.append({'date': p['date'], 'name': p['name'], 'units': ids, 'stars': ups, 'other': [('Espers ' if x['kind'] == 'esper' else '') + x['text'] for x in p['items'] if x['kind'] not in ('banner', 'awakening')]})
    most = lambda i: status['units'][i]['max'] if i in status['units'] else units[i]['cap']
    recent = (date.fromisoformat(status['day']) - timedelta(days=7)).isoformat()  # a patch can be some days late
    missing = lambda p: any(i not in status['units'] for i in p['units']) or any(i in status['units'] and s > most(i) for i, s in p['stars'])
    coming = [p for p in schedule if p['date'] > status['day'] or p['date'] >= recent[:len(p['date'])] and missing(p)]
    limit = months_after(status['day'], NEAR)
    window = [p for p in coming if p['date'] <= limit[:len(p['date'])]]
    near = {i: form(units[i], most(i)) for p in window for i in p['units'] if i not in status['units']}
    both = now | {i: f['dims'] for i, f in near.items() if not f.get('late')}
    return Planned(units, released, now, both, soon, most, schedule, coming, window, stars, unknown)


def worths(units, status):
    """{key, units: {id: what team.py says about it}} for the units that are ranked, as it is kept in data/worth.json. It is calculated again only when
    something in it has changed: that takes about half a minute."""
    p, kits = planned(units, status), read(ROOT / 'data/kits.json')
    chosen = {i: kits[i][max((s for s in kits[i] if int(s) <= p.most(i)), key=int)] for i in p.both}
    key, kept = team.key(chosen), read(WORTH, {})
    if kept.get('key') != key:
        print(f'{len(chosen)} units in {team.TEAMS} teams', flush=True)
        kept = {'key': key, 'units': team.worth(chosen, read(ROOT / 'data/bosses.json'))}
    return kept


def site(units, status, history, tables, worth):
    """{file name: content}. worth: the units that `worths` gives."""
    units, released, now, both, soon, most, schedule, coming, window, stars, unknown = planned(units, status)
    tables_now, tables_all = ranks(now), ranks(both)
    place_now, place_all = (places({i: team.percent(worth[i]['v']) for i in pool if i in worth}) for pool in (now, both))
    own = defaultdict(dict)
    for d, rows in tables_now.items():
        for e in rows:
            own[e['id']][d] = e
    changed = {u['id']: (p['version'], p['date']) for p in reversed(status['patches']) for u in p['units'] if not u['new']}
    order = {d: n for n, d in enumerate(d for d in DIMS if any(d in f['dims'] for u in units.values() for f in u['forms']))}
    rows = []
    for i, u in units.items():
        s = status['units'].get(i)
        top = most(i)
        f = form(u, top)
        row = {'id': i, 'n': u['n'], 'st': 'now' if s else 'soon' if i in soon else 'files', 'min': s['min'] if s else u['min'], 'max': top, 'img': f['id'], 'roles': u['roles'],
               'el': [d[7:] for d in f['dims'] if d.startswith('damage_')], 'has': sorted(order[d] for d in f['dims'])}
        if s:
            row['since'] = s['since']
            if i in place_now:
                row |= {'place': place_now[i], 'tie': list(place_now.values()).count(place_now[i])}
            if s['since'] > tables['tables']:
                row['early'] = True  # the numbers are older than its release
            if s.get('away'):
                row['away'] = s['away']
            if i in status['grades']:
                row['grade'] = status['grades'][i]
            if i in changed:
                row['changed'] = list(changed[i])
                if changed[i][1] > tables['tables']:
                    row['stale'] = True  # the numbers are older than the change
        elif i in soon:
            row['date'] = soon[i]
        nexts = sorted([k, d] for k, d in stars.get(i, {}).items() if k > top)
        if nexts:
            row['next'] = nexts
        if f.get('late'):
            row['late'] = True
        if row['st'] != 'files':
            row['hl'] = highlights(f['dims'])
            if i in both:
                row['top'] = best(own[i] if s else would(f['dims'], tables_now))
            if i in place_all:
                whole, total = team.percent(worth[i]['v']), sum(worth[i]['parts'])
                each = whole / total if abs(total) > .05 else 100  # near zero the parts are percents by themselves
                row |= {'placeAll': place_all[i], 'tieAll': list(place_all.values()).count(place_all[i]), 'worth': whole, 'does': worth[i]['does'], 'build': worth[i]['build'], 'others': [f"{', '.join(build)}: {f'about {less}% less' if less else 'about the same'}" for less, *build in worth[i]['others']],
                        'parts': [round(each * x) for x in worth[i]['parts']]}
                if (i, top) in NOTES:
                    row['note'] = NOTES[i, top]
        rows.append(row)
    for i, s in status['units'].items():  # out, but not in the files that this site was made from
        if i not in units:
            rows.append({'id': i, 'n': s['n'], 'st': 'now', 'min': s['min'], 'max': s['max'], 'since': s['since'], 'roles': [], 'el': [], 'has': [], 'nodata': True})
    rows.sort(key=lambda r: ({'now': 0, 'soon': 1, 'files': 2}[r['st']], r.get('place', 999), r.get('date', ''), r['n']))
    base = {'data': status['changed'], 'tables': tables['tables'], 'now': len(now), 'all': len(both)}
    index = {**base, 'groups': GROUPS, 'dims': {d: {'g': g, 'n': n, 'u': x, 'main': d in MAIN, 'has': len(tables_now.get(d, ())), 'hasAll': len(tables_all.get(d, ()))}
                                                for d, (g, n, x) in DIMS.items() if d in order},
             'units': rows, 'schedule': schedule, 'unknown': unknown}
    byid = {r['id']: r for r in rows}
    brief = lambda i: {k: byid[i][k] for k in ('id', 'n', 'min', 'max', 'roles', 'date', 'since', 'late', 'early', 'stale', 'nodata', 'top', 'hl') if k in byid[i]}
    latest = max((r['since'] for r in rows if r['st'] == 'now'), default='')
    new = {**base, 'latest': latest, 'units': [brief(r['id']) for r in rows if r['st'] == 'now' and r['since'] == latest],
           'history': history[:200],
           'next': [{**p, 'units': [brief(i) for i in p['units']]} for p in coming[:max(4, len(window))]]}
    return {'index.json': index, 'ranks.json': {**base, 'dims': tables_now}, 'ranks-all.json': {**base, 'dims': tables_all}, 'new.json': new,
            'chains.json': {**base, 'patterns': chains(units, [*released, *soon])}}


def chains(units, ids):
    """[{hits, frames, by: [[id, skill, stars]]}]: skills of different units that hit on the same frames, so that they chain when tapped together."""
    groups = defaultdict(dict)
    for i in ids:
        def walk(skill, stars):
            if len(skill.get('frames', [])) >= 3 and skill['kind'] != 'burst':
                pattern, name = groups[tuple(f - skill['frames'][0] for f in skill['frames'])], (i, skill['n'])
                pattern[name] = min(stars, pattern.get(name, stars))
            for s in skill.get('sub', ()):
                walk(s, stars)
        for skill in units[i]['skills']:
            walk(skill, skill['stars'])
    return [{'hits': len(p), 'frames': list(p), 'by': [[*name, stars] for name, stars in by.items()]}
            for p, by in sorted(groups.items(), key=lambda x: (-len(x[0]), x[0])) if len({i for i, _ in by}) > 1]


def load():
    units = {p.stem: read(p) for p in sorted((ROOT / 'docs/data/units').glob('*.json'))}
    return units, read(ROOT / 'data/status.json'), read(ROOT / 'data/history.json', []), read(ROOT / 'data/tables.json')


def main():
    found = load()
    kept = worths(*found[:2])
    files = site(*found, kept['units'])
    dump(kept, WORTH)
    for name, value in files.items():
        dump(value, ROOT / 'docs/data' / name)
    return files


if __name__ == '__main__':
    out = main()['index.json']
    print(f"{out['now']} units out, {out['all']} with the planned ones, {len(out['dims'])} dimensions, not found: {', '.join(out['unknown']) or 'none'}")

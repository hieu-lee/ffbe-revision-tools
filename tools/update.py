"""The update job: read the public pages of the project, note what changed, and build the site data anew.

usage: python3 tools/update.py [folder with saved pages]

It asks for four pages with a pause between them and never talks to the game server. When a page looks wrong it changes nothing and fails."""
import http.client
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import build
import web

ROOT = Path(__file__).parent.parent
AGENT = 'Mozilla/5.0 (compatible; fan-site-updater)'
LAUNCH = '2026-12-19'
PAUSE = 5
MANY = 20


def fetch(pages, folder=None):
    out = {}
    for name, path in pages.items():
        if folder:
            out[name] = (Path(folder) / f'{name}.html').read_text(encoding='utf8')
            continue
        if out:
            time.sleep(PAUSE)
        request = urllib.request.Request(web.SITE + path, headers={'User-Agent': AGENT})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                out[name] = answer.read().decode('utf8')
        except (OSError, http.client.HTTPException, UnicodeDecodeError) as problem:  # also a page that breaks off
            if name != 'grades':  # those are nice to have
                raise
            print('::warning::no grades:', problem)  # GitHub shows it at the run
            out[name] = ''
    return out


def merge(old, collection, schedule, patches, grades, today, names):
    """(status, events): what we know now, and what is different from before. `old` is None at the first run. names: {id: name} of the game's files."""
    first = not old
    old = old or {'units': {}, 'schedule': [], 'patches': [], 'grades': {}}
    here = [i for i, u in old['units'].items() if not u.get('away')]
    if sum(i in collection for i in here) < .7 * len(here):
        raise web.PageChanged('most units have vanished from the collection')
    events, units = [], {}
    fresh = {u['id']: p['date'] for p in patches for u in p['units'] if u['new']}
    for i, c in collection.items():
        was = old['units'].get(i)
        since = was['since'] if was else fresh.get(i, LAUNCH if first else today)
        units[i] = {**c, 'since': since}
        if not was:
            if not first or since != LAUNCH:
                events.append({'d': since, 't': 'new', 'id': i, 'n': c['n'], 'x': 'is out, ' + (f"{c['min']}★ to {c['max']}★" if c['min'] < c['max'] else f"{c['max']}★")})
        elif c['max'] > was['max']:
            events.append({'d': today, 't': 'stars', 'id': i, 'n': c['n'], 'x': f"can now be awakened to {c['max']}★ (before {was['max']}★)"})
        if was and was.get('away'):
            events.append({'d': today, 't': 'back', 'id': i, 'n': c['n'], 'x': 'can be had again'})
    for i, was in old['units'].items():
        if i not in units:  # an event is over; players still own the unit, so it stays in the ranks
            units[i] = {**was, 'away': was.get('away') or today}
            if not was.get('away'):
                events.append({'d': today, 't': 'away', 'id': i, 'n': was['n'], 'x': 'can no longer be had'})
    known = {p['version'] for p in old['patches']}
    for p in patches:
        if p['version'] not in known:
            events += [{'d': p['date'], 't': 'change', 'id': u['id'], 'n': u['n'], 'x': f"changed by update {p['version']}: {u['text']}"} for u in p['units'] if not u['new']]
    if not first:
        find = build.finder({i: {'n': n} for i, n in names.items()})
        before, stars_before, _ = build.plan(old['schedule'], find)
        after, stars_after, _ = build.plan(schedule, find)
        moved = []
        for i, d in after.items():
            if i not in units and before.get(i) != d:
                moved.append({'d': today, 't': 'plan', 'id': i, 'n': names[i], 'x': f"is planned for {d}{f' (before {before[i]})' if i in before else ''}"})
        for i, s in stars_after.items():
            for k, d in s.items():
                if stars_before.get(i, {}).get(k) != d and k > units.get(i, {}).get('max', 0):
                    moved.append({'d': today, 't': 'plan', 'id': i, 'n': names[i], 'x': f'{k}★ is planned for {d}'})
        if len(moved) > MANY:  # the whole schedule moved: one line, or nothing else would be left of the news
            moved = [{'d': today, 't': 'plan', 'id': '', 'n': 'The schedule', 'x': f'has new dates for {len({e["id"] for e in moved})} units'}]
        events += moved
        for i, u in units.items():  # the collection no longer tells the stars of a unit that is gone, but its owners can awaken it on the day
            opened = [k for k, d in stars_after.get(i, {}).items() if u['max'] < k and d <= today[:len(d)]] if u.get('away') else []
            if opened:
                units[i] = {**u, 'max': max(opened)}
                events.append({'d': today, 't': 'stars', 'id': i, 'n': u['n'], 'x': f'can now be awakened to {max(opened)}★, as the schedule says'})
    status = {'units': dict(sorted(units.items())), 'schedule': schedule, 'patches': patches}
    same = all(status[k] == old.get(k) for k in status)
    status['changed'] = old['changed'] if same and 'changed' in old else today
    # Somebody votes every hour. New grades alone are no reason to publish more than once a day. Without any the page has a problem.
    keep = same and old.get('day') == today or not grades
    status |= {'grades': old['grades'] if keep else dict(sorted(grades.items())), 'day': today}
    return status, sorted(events, key=lambda e: (e['d'], e['id']), reverse=True)


def main(folder=None):
    pages = fetch(web.PAGES, folder)
    today = datetime.now(timezone.utc).date().isoformat()
    units, old, history, tables = build.load()
    try:
        grades = web.grades(pages['grades'])
    except (web.PageChanged, ValueError) as problem:  # no reason to miss a new unit
        print('::warning::grades stay as they were:', problem)
        grades = {}
    whole = {name: web.whole(page) for name, page in pages.items() if name != 'grades'}
    status, events = merge(old, web.collection(whole['collection']), web.planning(whole['planning']), web.patches(whole['patches']), grades,
                           today, {i: u['n'] for i, u in units.items()})
    history = sorted(events + history, key=lambda e: e['d'], reverse=True)[:1000]
    worth = build.worths(units, status)
    files = build.site(units, status, history, tables, worth['units'])  # everything is made before anything is written
    check(files)
    (ROOT / 'data').mkdir(exist_ok=True)
    text = lambda x: json.dumps(x, ensure_ascii=False, indent=1) + '\n'
    (ROOT / 'data/status.json').write_text(text(status), encoding='utf8')
    (ROOT / 'data/history.json').write_text(text(history), encoding='utf8')
    build.dump(worth, build.WORTH)
    for name, value in files.items():
        build.dump(value, ROOT / 'docs/data' / name)
    # Tells visitors that the job runs. It is published but not committed, as it changes every time.
    build.dump({'checked': datetime.now(timezone.utc).isoformat(timespec='minutes')}, ROOT / 'docs/data/checked.json')
    for e in events:
        print(e['d'], e['n'], e['x'])
    print(f"{len(events)} changes, {files['index.json']['now']} units out, not found: {', '.join(files['index.json']['unknown']) or 'none'}")


def check(files):
    """Stop before bad data gets published."""
    index, ranks = files['index.json'], files['ranks.json']['dims']
    ids = [u['id'] for u in index['units']]
    problems = []
    if len(ids) != len(set(ids)):
        problems.append('a unit is there twice')
    if index['now'] < 40:
        problems.append(f"only {index['now']} units are out")
    for d in ('physical', 'magic', 'heal', 'buff_atk', 'break_def', 'cure', 'dispel'):
        if not ranks.get(d):
            problems.append(f'nobody has {d}')
    for d, rows in ranks.items():
        if [e['s'] for e in rows] != sorted((e['s'] for e in rows), reverse=True) or rows[0]['r'] != 1 or not all(0 < e['u'] <= 1 for e in rows):
            problems.append(f'ranks of {d}')
    if problems:
        raise SystemExit('not published: ' + '; '.join(problems))


if __name__ == '__main__':
    main(*sys.argv[1:2])

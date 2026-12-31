"""Read the public pages of the FFBE ReVision project: which units are out, what comes next, what an update changed, and the grades of the players.

Every function takes the text of a page and gives plain data, so that tests can use saved pages."""
import html
import json
import re

SITE = 'https://jeu.ffberevival.fr'
PAGES = {'collection': '/collection?lang=en', 'planning': '/planning?lang=en', 'patches': '/tier-list/patch?lang=en', 'grades': '/tier-list?lang=en'}
MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')


class PageChanged(Exception):
    """A page does not look as expected: better no update than a wrong one."""


def plain(text):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', text)).split())


def whole(page):
    """A page that was cut off looks like one where things are gone."""
    if '</html>' not in page:
        raise PageChanged('the page is not complete')
    return page


def items(text, name):
    """The <li> elements of a class, as (classes, content). None may be left out: a page that is built in another way has to be noticed."""
    found = [(classes.split(), body) for classes, body in re.findall(r'<li\b[^>]*\bclass="([^"]*)"[^>]*>(.*?)</li>', text, re.S)]
    if len(found) != len(re.findall(r'<li\b', text)) or not all(name in classes for classes, _ in found):
        raise PageChanged(f'a list of "{name}": {plain(text)[:200]}')
    return found


def collection(page):
    """{id: {n, min, max}} of the units one can get today."""
    out = {}
    sections = re.findall(r'<h2>[^<]*<small>(\d+)</small></h2>\s*<ul class="units">(.*?)</ul>', page, re.S)
    rows = [body for _, part in sections for _, body in items(part, 'unit')]
    if len(rows) != sum(int(n) for n, _ in sections) or len(sections) != page.count('<section'):
        raise PageChanged('the collection does not have as many units as it says')
    for item in rows:
        picture, name, stars = re.search(r'/img/(\d{9})\.png', item), re.search(r'<strong>(.*?)</strong>', item, re.S), re.search(r'class="stars">(.*?)<', item)
        if not picture or not name or not stars:
            raise PageChanged(f'a unit of the collection: {item[:200]}')
        numbers = [int(x) for x in re.findall(r'\d+', html.unescape(stars[1]))]
        if not numbers or not all(1 <= x <= 7 for x in numbers):
            raise PageChanged(f'stars of a unit: {stars[1]}')
        out[picture[1][:8]] = {'n': plain(name[1]), 'min': min(numbers), 'max': max(numbers)}
    if len(out) < 40:
        raise PageChanged(f'only {len(out)} units in the collection')
    return out


def planning(page):
    """[{date, name, items: [{kind, text, names, stars}]}]: the schedule, oldest first. A date is YYYY-MM-DD, or YYYY-MM."""
    out = []
    for article in re.findall(r'<article.*?</article>', page, re.S):
        when, name = re.search(r'datetime="(\d{4}-\d\d-\d\d)"', article), re.search(r'class="name">(.*?)<', article)
        month = name and re.fullmatch(r'(\w+) (\d{4})', plain(name[1]))
        if when:
            day = when[1]
        elif month and month[1] in MONTHS:  # far away: only the month is told
            day = f'{month[2]}-{MONTHS.index(month[1]) + 1:02}'
        else:
            raise PageChanged(f'date of a patch: {plain(article)[:200]}')
        rows = []
        for classes, body in items(article, 'item'):
            kind = next((c for c in classes if c != 'item'), '')
            label = re.search(r'<span class="label">(.*)</span>', body, re.S)
            if not label:
                raise PageChanged(f'an item of the schedule: {body[:200]}')
            text = plain(label[1])
            item = {'kind': kind, 'text': text}
            if kind == 'banner':
                item['names'] = [n.strip() for n in text.split(' · ')[-1].split(',') if not n.lower().endswith(' summon')]  # "Anniversary summon" is no unit
            elif kind == 'awakening':
                item['stars'] = [[n.strip(), int(s)] for s, names in re.findall(r'(\d)★ ?: ?([^·]+)', text) for n in names.split(',')]
            else:
                item['names'] = re.findall(r"\(([A-Z][\w' ]*?) (?:dropped|as a|from the)\b", text)
            rows.append({k: v for k, v in item.items() if v})
        out.append({'date': day, 'name': plain(name[1]), 'items': rows})
    if len(out) < 3 or not any(item.get('names') for p in out for item in p['items'] if item['kind'] == 'banner'):
        raise PageChanged(f'only {len(out)} patches in the schedule')
    return sorted(out, key=lambda p: p['date'])


def patches(page):
    """[{version, date, units: [{id, n, new, text}]}]: what each update did to units, latest first."""
    out = []
    for head, body in re.findall(r'<h2 class="patch-head"[^>]*>(.*?)</h2>\s*<div class="patch-body">(.*?)</div>\s*(?=<h2|<div class="about")', page, re.S):
        title = re.search(r'Update ([\d.]+) · (\d+) (\w+) (\d{4})', plain(head))
        if not title or title[3] not in MONTHS:
            raise PageChanged(f'title of an update: {plain(head)}')
        units = []
        for section, rows in re.findall(r'<h3>(.*?)</h3>\s*<ul class="patch-list">(.*?)</ul>', body, re.S):
            for i, name, text in re.findall(r'unit=(\d{8})">(.*?)</a><p>(.*?)</p>', rows, re.S):
                units.append({'id': i, 'n': plain(name), 'new': 'new' in section.lower(), 'text': plain(text)})
        if len(units) != body.count('<li'):
            raise PageChanged(f'units of update {title[1]}')
        out.append({'version': title[1], 'date': f'{title[4]}-{MONTHS.index(title[3]) + 1:02}-{int(title[2]):02}', 'units': units})
    if not out or len(out) != page.count('class="patch-head"'):
        raise PageChanged(f'only {len(out)} updates found')
    return out


def grades(page):
    """{id: {pve: [grade, votes], arena: .., duel: ..}}: median of the votes of the players, out of 10."""
    start = page.find('{"units":[')
    if start < 0:
        raise PageChanged('no grades found')
    data, _ = json.JSONDecoder().raw_decode(page[start:])
    out = {}
    try:
        for u in data['units']:
            found = {mode: [float(r['md']), r['v']] for mode, r in u['res'].items() if r.get('md') and r.get('v')}
            if found:
                out[u['s']] = found
    except (KeyError, TypeError, AttributeError, ValueError) as problem:
        raise PageChanged(f'grades: {problem!r}') from problem
    return out

"""The update job: reading the pages, noticing what is new, and refusing pages that look wrong."""
import contextlib
import copy
import http.client
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'test')]
import build  # noqa: E402
import frozen  # noqa: E402
import update  # noqa: E402
import web  # noqa: E402

UNIT = '<li class="unit" data-name="x"><span class="pic"><img src="/collection/img/{id}.png" alt=""></span><strong>{name}</strong><span class="stars">{stars}</span></li>'
PLANNING = '''<article class="patch is-next" id="p2"><header><span class="name">Patch 2</span><time datetime="2027-01-02">Saturday, 2 January 2027</time></header>
<ul><li class="item raid"><span class="tag k-raid">Raid</span><span class="label">Dread Frost Arrives</span></li><li class="item banner"><span class="tag k-banner">Summon</span><span class="label"><b>FF VI</b> · Locke, Rosa</span></li><li class="item banner"><span class="label">Anniversary summon</span></li></ul></article>
<article class="patch"><header><span class="name">Patch 3</span><time datetime="2027-01-16">Saturday</time></header><ul><li class="item collab"><span class="label">Terra Battle: The Spearmaiden (Samatha dropped by the boss)</span></li>
<li class="item awakening"><span class="label">6★: Cecil, Rosa · 5★: Kain, Rosa</span></li></ul></article>
<article class="patch later-month"><header><span class="name">January 2029</span></header><ul><li class="item awakening"><span class="label">6★: Miyuki</span></li></ul></article>'''
PATCHES = '''<h2 class="patch-head" id="v1.1.0"><span>Update 1.1.0 · 26 December 2026</span><a href="#">2 units</a></h2>
<div class="patch-body"><h3>New units</h3>
<ul class="patch-list"><li><div><a href="/tier-list?lang=en&amp;unit=30200080">Santa Roselia</a><p>New unit.</p></div></li></ul>
<h3>Rebalanced units</h3>
<ul class="patch-list"><li><div><a href="/tier-list?lang=en&amp;unit=10000010">Rain</a><p>lowers one enemy&#39;s stats</p></div></li></ul></div>
<div class="about"><p>Back</p></div>'''


def collection(rows, more=40):
    fill = [(f'9{n:07}2', f'Filler {n}', '1★ – 2★') for n in range(more)]
    rows = [*rows, *fill]
    return f'<section><h2>Up to 5★ <small>{len(rows)}</small></h2><ul class="units">' + ''.join(UNIT.format(id=i, name=n, stars=s) for i, n, s in rows) + '</ul></section>'


class Pages(unittest.TestCase):
    def test_collection(self):
        found = web.collection(collection([('205000105', 'Bartz', '3★ – 5★'), ('302000705', 'White Knight&#39;s Noel', '5★')]))
        self.assertEqual((found['20500010'], found['30200070']), ({'n': 'Bartz', 'min': 3, 'max': 5}, {'n': "White Knight's Noel", 'min': 5, 'max': 5}))

    def test_a_page_without_units_is_refused(self):
        for page in ('<html>Maintenance</html>', collection([('205000105', 'Bartz', 'soon')]),
                     collection([('205000105', 'Bartz', '5★')]).replace('class="unit"', 'class="card"', 1), collection([]).replace('<small>40<', '<small>41<')):
            with self.assertRaises(web.PageChanged):
                web.collection(page)

    def test_schedule(self):
        patches = web.planning(PLANNING)
        self.assertEqual([p['date'] for p in patches], ['2027-01-02', '2027-01-16', '2029-01'])
        self.assertEqual(patches[0]['items'][1]['names'], ['Locke', 'Rosa'])
        self.assertEqual((patches[1]['items'][0]['names'], patches[1]['items'][1]['stars']), (['Samatha'], [['Cecil', 6], ['Rosa', 6], ['Kain', 5], ['Rosa', 5]]))

    def test_a_page_that_was_cut_off_is_refused(self):
        self.assertEqual(web.whole('<html></html>'), '<html></html>')
        with self.assertRaises(web.PageChanged):
            web.whole('<html><li>')

    def test_a_schedule_that_is_built_in_another_way_is_refused(self):
        self.assertEqual(web.planning(PLANNING.replace('<li class', '<li data-x="1" class')), web.planning(PLANNING))
        for page in (PLANNING.replace('item banner', 'entry banner'), PLANNING.replace('datetime="2027-01-02"', '').replace('Patch 2', 'Soon'), ''):
            with self.assertRaises(web.PageChanged):
                web.planning(page)

    def test_updates(self):
        self.assertEqual(web.patches(PATCHES), [{'version': '1.1.0', 'date': '2026-12-26', 'units': [
            {'id': '30200080', 'n': 'Santa Roselia', 'new': True, 'text': 'New unit.'}, {'id': '10000010', 'n': 'Rain', 'new': False, 'text': "lowers one enemy's stats"}]}])

    def test_an_update_that_runs_into_the_next_one_is_refused(self):
        two = PATCHES.replace('<div class="about">', '<p>note</p>' + PATCHES.split('<div class="about">')[0] + '<div class="about">')
        with self.assertRaises(web.PageChanged):
            web.patches(two)

    def test_grades(self):
        page = '<script>const { units } = {"units":[{"s":"10000010","res":{"pve":{"md":"6.5","v":16},"arena":{"md":null,"v":0}}}],"page":{}};</script>'
        self.assertEqual(web.grades(page), {'10000010': {'pve': [6.5, 16]}})
        for broken in ('', page.replace('{"pve":{"md":"6.5","v":16},"arena":{"md":null,"v":0}}', '[]')):
            with self.assertRaises(web.PageChanged):
                web.grades(broken)


class Fetching(unittest.TestCase):
    def test_only_the_grades_may_break_off(self):
        class Answer(io.BytesIO):
            def read(self, *_):
                raise http.client.IncompleteRead(b'<html')
        for name, stops in (('grades', False), ('patches', True)):
            with mock.patch('urllib.request.urlopen', return_value=Answer()), contextlib.redirect_stdout(io.StringIO()) as said:
                if stops:
                    self.assertRaises(http.client.IncompleteRead, update.fetch, {name: 'x'})
                else:
                    self.assertEqual(update.fetch({name: 'x'}), {name: ''})
                    self.assertIn('::warning::no grades', said.getvalue())


class Changes(unittest.TestCase):
    names = {'20400010': 'Cecil', '20600020': 'Locke', '20400030': 'Rosa', '30200080': 'Santa Roselia', '10000010': 'Rain'}

    def run_job(self, old, rows, today='2027-01-02', planning=PLANNING, patches=PATCHES, grades=None):
        return update.merge(old, web.collection(collection(rows)), web.planning(planning), web.patches(patches), grades or {}, today, self.names)

    def setUp(self):
        self.rows = [('204000105', 'Cecil', '3★ – 5★'), ('302000805', 'Santa Roselia', '4★ – 5★')]
        self.old, self.first = self.run_job(None, self.rows, '2026-12-31')

    def test_the_first_run_dates_units_by_the_updates(self):
        self.assertEqual((self.old['units']['20400010']['since'], self.old['units']['30200080']['since']), ('2026-12-19', '2026-12-26'))
        self.assertEqual([(e['t'], e['n']) for e in self.first], [('new', 'Santa Roselia'), ('change', 'Rain')])

    def test_nothing_new_changes_nothing(self):
        status, events = self.run_job(copy.deepcopy(self.old), self.rows)
        self.assertEqual((events, status['changed']), ([], '2026-12-31'))

    def test_a_new_unit_and_a_new_awakening(self):
        status, events = self.run_job(self.old, [('204000106', 'Cecil', '3★ – 6★'), *self.rows[1:], ('206000205', 'Locke', '3★ – 5★')])
        self.assertEqual({(e['t'], e['n'], e['x']) for e in events}, {('new', 'Locke', 'is out, 3★ to 5★'), ('stars', 'Cecil', 'can now be awakened to 6★ (before 5★)')})
        self.assertEqual((status['units']['20600020']['since'], status['units']['20400010']['max'], status['changed']), ('2027-01-02', 6, '2027-01-02'))

    def test_a_unit_of_an_event_that_ended_stays(self):
        status, events = self.run_job(self.old, self.rows[:1])
        self.assertEqual((status['units']['30200080']['away'], [e['t'] for e in events]), ('2027-01-02', ['away']))
        status, events = self.run_job(status, self.rows, '2027-12-24')
        self.assertEqual(([e['t'] for e in events], 'away' in status['units']['30200080']), (['back'], False))

    def test_a_date_that_moves(self):
        _, events = self.run_job(self.old, self.rows, planning=PLANNING.replace('2027-01-02', '2027-01-09'))
        self.assertEqual({(e['n'], e['x']) for e in events}, {('Locke', 'is planned for 2027-01-09 (before 2027-01-02)'), ('Rosa', 'is planned for 2027-01-09 (before 2027-01-02)')})

    def test_a_schedule_that_moves_as_a_whole_is_one_line(self):
        names = {f'7{n:07}': f'Planned {n}' for n in range(30)}
        listed = ', '.join(names.values())
        page = lambda day: PLANNING.replace('Locke, Rosa', listed).replace('2027-01-02', day)
        run = lambda old, day, when: update.merge(old, web.collection(collection(self.rows)), web.planning(page(day)), web.patches(PATCHES), {}, when, {**self.names, **names})
        status, _ = run(None, '2027-01-02', '2026-12-31')
        self.assertEqual([(e['n'], e['x']) for e in run(status, '2027-01-09', '2027-01-01')[1]], [('The schedule', 'has new dates for 30 units')])

    def test_a_unit_that_is_gone_gets_its_stars_from_the_schedule(self):
        planning = PLANNING.replace('Cecil, Rosa', 'Santa Roselia')
        status, _ = self.run_job(self.old, self.rows[:1], '2027-01-10', planning=planning)
        self.assertEqual(status['units']['30200080']['max'], 5)
        status, events = self.run_job(status, self.rows[:1], '2027-01-16', planning=planning)
        self.assertEqual((status['units']['30200080']['max'], [(e['t'], e['n']) for e in events]), (6, [('stars', 'Santa Roselia')]))

    def test_votes_alone_are_published_once_a_day(self):
        grade = {'10000010': {'pve': [9.0, 1]}}
        self.assertEqual(self.run_job(self.old, self.rows, '2026-12-31', grades=grade)[0]['grades'], {})
        self.assertEqual(self.run_job(self.old, self.rows, '2027-01-01', grades=grade)[0]['grades'], grade)

    def test_without_grades_the_old_ones_stay(self):
        grade = {'10000010': {'pve': [9.0, 1]}}
        status = self.run_job(self.old, self.rows, grades=grade)[0]
        self.assertEqual(self.run_job(status, self.rows, '2027-01-09')[0]['grades'], grade)

    def test_units_that_left_long_ago_do_not_stop_the_job(self):
        old = copy.deepcopy(self.old)
        for n in range(60):
            old['units'][f'8{n:07}'] = {'n': f'Guest {n}', 'min': 5, 'max': 5, 'since': '2026-12-19', 'away': '2026-12-31'}
        self.assertEqual(len(self.run_job(old, self.rows)[0]['units']), 102)

    def test_a_skill_of_two_forms_chains_once(self):
        def unit(*forms):
            return {'skills': [{'n': 'Tigerclaw Fist', 'kind': 'ability', 'stars': stars, 'frames': [40, 50, 60]} for stars in forms]}
        self.assertEqual(build.chains({'a': unit(6, 5), 'b': unit(5)}, ['a', 'b']),
                         [{'hits': 3, 'frames': [0, 10, 20], 'by': [['a', 'Tigerclaw Fist', 5], ['b', 'Tigerclaw Fist', 5]]}])
        self.assertEqual(build.chains({'a': unit(6, 5)}, ['a']), [], 'no partner')

    def test_a_collection_that_lost_most_units_is_refused(self):
        with self.assertRaises(web.PageChanged):
            update.merge(self.old, {'20400010': {'n': 'Cecil', 'min': 3, 'max': 5}}, [], [], {}, '2027-01-02', self.names)


class Site(unittest.TestCase):
    """The real units with a changed status: what the job does on the day a unit comes out."""

    def setUp(self):
        self.units, self.status, _, self.tables = frozen.load()

    def test_a_unit_that_comes_out_gets_ranked_at_once(self):
        before = build.site(self.units, self.status, [], self.tables, frozen.WORTH)['index.json']
        planned = next(u for u in before['units'] if u['st'] == 'soon' and not u.get('late'))
        status = copy.deepcopy(self.status)
        status['patches'].insert(0, {'version': '9.9', 'date': '2099-01-01', 'units': [{'id': planned['id'], 'n': planned['n'], 'new': True, 'text': 'New unit.'}]})
        status['units'][planned['id']] = {'n': planned['n'], 'min': planned['min'], 'max': planned['max'], 'since': '2099-01-01'}
        files = build.site(self.units, status, [], self.tables, frozen.WORTH)
        row = next(u for u in files['index.json']['units'] if u['id'] == planned['id'])
        self.assertEqual((row['st'], files['index.json']['now']), ('now', before['now'] + 1))
        self.assertEqual((row.get('early'), row.get('stale')), (True, None), 'it came out after the tables were read, but no update changed it')
        self.assertEqual([[d, r] for d, r, _ in row['top']], [[d, r] for d, r, _ in planned['top']], 'it takes the places that were foretold')
        self.assertEqual([u['id'] for u in files['new.json']['units']], [planned['id']])
        update.check(files)

    def test_a_unit_with_numbers_that_will_not_stay_is_not_ranked_when_it_comes_out(self):
        some = next(iter(self.status['units']))
        units = {**self.units, some: {**self.units[some], 'forms': [{**f, 'late': True} for f in self.units[some]['forms']]}}
        files = build.site(units, self.status, [], self.tables, frozen.WORTH)
        row = next(u for u in files['index.json']['units'] if u['id'] == some)
        self.assertEqual((row['st'], row.get('place'), row.get('top')), ('now', None, None))
        self.assertFalse(any(e['id'] == some for rows in files['ranks.json']['dims'].values() for e in rows))

    def planned(self, day, out=(), stars=None):
        """({name: row}, {planned units that are ranked}) on a day on which the patches of the days `out` have come. stars: {name: stars it has by then}."""
        status, find = copy.deepcopy(self.status) | {'day': day}, build.finder(self.units)
        for patch in status['schedule']:
            for name in (n for item in patch['items'] for n in item.get('names', ()) if patch['date'] in out):
                unit = self.units[find(name)]
                status['units'].setdefault(unit['id'], {'n': unit['n'], 'min': unit['min'], 'max': (stars or {}).get(name, unit['cap']), 'since': patch['date']})
        files = build.site(self.units, status, [], self.tables, frozen.WORTH)
        rows = {u['n']: u for u in files['index.json']['units']}
        ranked = {n for n, u in rows.items() if u['st'] == 'soon' and 'placeAll' in u}
        ids = {e['id'] for table in files['ranks-all.json']['dims'].values() for e in table}
        self.assertEqual(ranked, {n for n, u in rows.items() if u['id'] in ids and u['st'] != 'now'}, 'places and tables tell the same')
        self.assertTrue(all(('top' in u) == (n in ranked) for n, u in rows.items() if u['st'] == 'soon'))
        self.next = files['new.json']['next'][0]['date']
        told = {u['id'] for p in files['new.json']['next'] for u in p['units']}
        self.assertTrue(all(rows[n]['id'] in told for n in ranked), 'the news name every unit that is ranked ahead')
        self.breaks = {e['id']: e['v'] for e in files['ranks-all.json']['dims']['break_def']}
        return rows, ranked

    def test_two_months_later(self):
        for day, limit in (('2027-01-01', '2027-03-01'), ('2026-12-31', '2027-02-28'), ('2027-12-31', '2028-02-29'), ('2027-11-15', '2028-01-15')):
            self.assertEqual(build.months_after(day, 2), limit)

    def test_planned_units_are_ranked_two_months_ahead_with_the_form_they_come_out_with(self):
        rows, ranked = self.planned('2026-12-31')
        self.assertEqual({rows[n]['date'] for n in ranked}, {'2027-01-02', '2027-01-16', '2027-01-30', '2027-02-13', '2027-02-27'})
        self.assertTrue({'Hayate', 'Ling', 'Marie', 'Cupid Luna'} <= ranked and not {'Fryevia', 'Amarant'} & ranked, 'one is too far away, one has late numbers')
        light = rows['Warrior of Light']
        self.assertEqual((light['max'], light['next'], self.breaks[light['id']]), (5, [[6, '2028-02-12']], 30), 'his 6★ form would break 45%')
        self.assertEqual((rows['Fryevia']['date'], len(rows['Fryevia']['hl']) > 0), ('2027-03-27', True), 'one that is far away keeps its data')

    def test_the_window_moves_every_day_and_keeps_a_late_patch(self):
        self.assertNotIn('Fryevia', self.planned('2027-01-26')[1])
        self.assertIn('Fryevia', self.planned('2027-01-27')[1])
        self.assertIn('Hayate', self.planned('2027-01-02')[1], 'on its day the patch is not out yet')
        self.assertIn('Hayate', self.planned('2027-01-09')[1], 'a week late')
        self.assertNotIn('Hayate', self.planned('2027-01-10')[1], 'nobody knows when it comes')
        rows, ranked = self.planned('2027-01-09', ['2027-01-02'])
        self.assertEqual((rows['Hayate']['st'], 'Hayate' in ranked, 'placeAll' in rows['Hayate']), ('now', False, True))

    def test_a_patch_is_over_though_it_awakens_a_unit_that_is_not_out(self):
        out = [p['date'] for p in self.status['schedule'] if p['date'] <= '2028-01-29']
        rows = self.planned('2028-01-31', out, {'Tilith': 6})[0]
        self.assertEqual((rows['Maxwell']['st'], rows['Maxwell']['next']), ('soon', [[6, '2028-01-29']]))
        self.assertEqual(self.next, '2028-02-12')

    def test_numbers_that_will_not_stay_are_not_ranked_in_the_window(self):
        rows, ranked = self.planned('2027-03-01', [p['date'] for p in self.status['schedule'] if p['date'] < '2027-03-01'])
        self.assertEqual((rows['Lightning']['date'], rows['Lightning']['late']), ('2027-03-13', True))
        self.assertTrue(ranked and 'Lightning' not in ranked)

    def test_an_awakening_counts_when_it_is_out(self):
        before = [p['date'] for p in self.status['schedule'] if p['date'] < '2028-02-12']
        for stars, value in ((5, 30), (6, 45)):  # the collection says how many stars it has
            light = self.planned('2028-02-11', before, {'Warrior of Light': stars})[0]['Warrior of Light']
            self.assertEqual((light['st'], light['max'], self.breaks[light['id']]), ('now', stars, value))

    def test_the_worth_is_calculated_again_when_something_changed(self):
        light, before = '20100010', [p['date'] for p in self.status['schedule'] if p['date'] < '2028-02-12']
        for stars in (5, 6):
            status = copy.deepcopy(self.status) | {'day': '2028-02-12'}
            status['units'][light] = {'n': 'Warrior of Light', 'min': 5, 'max': stars, 'since': before[0]}
            told = {light: {'v': .5, 'parts': [.5, 0, 0, 0, 0], 'does': [], 'build': ['one weapon'], 'others': []}}
            with mock.patch('team.worth', return_value=told) as worth, contextlib.redirect_stdout(io.StringIO()):
                kept = build.worths(self.units, status)
            self.assertEqual(kept['units'], told)
            self.assertEqual(worth.call_args.args[0][light], build.read(ROOT / 'data/kits.json')[light][str(stars)])
            with mock.patch('build.read', side_effect=lambda path, *more, read=build.read: kept if path == build.WORTH else read(path, *more)), mock.patch('team.worth') as worth:
                self.assertEqual(build.worths(self.units, status), kept)
            worth.assert_not_called()

    def test_units_with_the_same_percent_share_the_place(self):
        one, two = [u['id'] for u in build.site(self.units, self.status, [], self.tables, frozen.WORTH)['index.json']['units'] if 'place' in u][:2]
        worth = {**frozen.WORTH, one: {**frozen.WORTH[one], 'v': 2.0001}, two: {**frozen.WORTH[two], 'v': 2}}
        rows = {u['id']: u for u in build.site(self.units, self.status, [], self.tables, worth)['index.json']['units']}
        self.assertEqual([(rows[i]['place'], rows[i]['tie']) for i in (one, two)], [(1, 2), (1, 2)])

    def test_a_unit_that_brings_nothing_has_parts_too(self):
        some = next(iter(self.status['units']))
        worth = {**frozen.WORTH, some: {'v': 0, 'parts': [.1, 0, -.1, 0, 0], 'does': [], 'build': ['one weapon'], 'others': [[3, 'two weapons', 'Dual Wield'], [0, 'one weapon', 'Doublehand']]}}
        row = next(u for u in build.site(self.units, self.status, [], self.tables, worth)['index.json']['units'] if u['id'] == some)
        self.assertEqual((row['worth'], row['parts']), (0, [10, 0, -10, 0, 0]))
        self.assertEqual((row['build'], row['others']), (['one weapon'], ['two weapons, Dual Wield: about 3% less', 'one weapon, Doublehand: about the same']))

    def test_a_unit_with_fewer_stars_than_the_files_know_has_no_numbers(self):
        status = copy.deepcopy(self.status)
        some = next(i for i, s in status['units'].items() if s['max'] == 5)
        status['units'][some]['max'] = 4
        row = next(u for u in build.site(self.units, status, [], self.tables, frozen.WORTH)['index.json']['units'] if u['id'] == some)
        self.assertTrue(row['nodata'])

    def test_a_patch_that_is_long_over_is_not_next(self):
        status = copy.deepcopy(self.status) | {'day': '2027-03-01'}
        status['schedule'] = web.planning(PLANNING.replace('2027-01-16', '2027-03-13'))
        site = lambda: build.site(self.units, status, [], self.tables, frozen.WORTH)
        self.assertEqual([p['date'] for p in site()['new.json']['next']], ['2027-03-13', '2029-01'])
        status['schedule'][1]['items'] = [{'kind': 'banner', 'text': 'Vaan', 'names': ['Vaan']}]
        self.assertEqual(site()['new.json']['next'][0]['date'], '2027-03-13', 'a banner of units that are out is also next')
        status['day'] = '2027-03-13'
        self.assertEqual(site()['new.json']['next'][0]['date'], '2029-01', 'until its day')

    def test_a_unit_with_a_date_for_its_awakening_only_is_planned(self):
        status = copy.deepcopy(self.status) | {'schedule': web.planning(PLANNING.replace('Miyuki', 'Maxwell'))}
        row = next(u for u in build.site(self.units, status, [], self.tables, frozen.WORTH)['index.json']['units'] if u['n'] == 'Maxwell')
        self.assertEqual((row['st'], row['date'], row['next']), ('soon', '2029-01', [[6, '2029-01']]))

    def test_a_unit_without_data_is_shown_without_ranks(self):
        status = copy.deepcopy(self.status)
        status['units']['99999999'] = {'n': 'Nobody Knows', 'min': 5, 'max': 5, 'since': '2099-01-01'}
        files = build.site(self.units, status, [], self.tables, frozen.WORTH)
        update.check(files)
        self.assertTrue(next(u for u in files['index.json']['units'] if u['id'] == '99999999')['nodata'])
        self.assertFalse(any(e['id'] == '99999999' for rows in files['ranks.json']['dims'].values() for e in rows))

    def test_a_change_after_the_game_files_is_marked(self):
        status = copy.deepcopy(self.status)
        some = next(iter(status['units']))
        status['patches'].insert(0, {'version': '9.9', 'date': '2099-01-01', 'units': [{'id': some, 'n': 'x', 'new': False, 'text': 'stronger'}]})
        rows = build.site(self.units, status, [], self.tables, frozen.WORTH)['index.json']['units']
        self.assertTrue(next(r for r in rows if r['id'] == some)['stale'])

    def test_what_is_published_belongs_together(self):
        found = build.load()
        with mock.patch('team.worth', side_effect=AssertionError('data/worth.json is old: run python3 tools/build.py')):
            worth = build.worths(*found[:2])['units']
        for name, value in build.site(*found, worth).items():
            self.assertEqual(json.loads((ROOT / 'docs/data' / name).read_text(encoding='utf8')), json.loads(json.dumps(value)), f'{name}: run python3 tools/build.py')


if __name__ == '__main__':
    unittest.main()

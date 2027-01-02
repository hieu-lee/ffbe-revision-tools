"""Weapons and materia of a unit, on the small game of test_score."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent / 'tools'))
import builds  # noqa: E402
import tables as t  # noqa: E402
from score import Weapon  # noqa: E402
from test_score import Game, skill  # noqa: E402

HIT = {'100': skill('1', '0,0,0,0,0,0,200,0', cls='1', frames='10:100:1:1')}
TRAITS = {'dual': skill('14', 'none', passive=True), 'atk': skill('1', '30,0,0,0,0,0', passive=True), 'hp': skill('1', '0,0,0,0,10,0', passive=True), 'dragons': skill('11', '7,50,50', passive=True),
          'katana': skill('6', '4,50,0,0,0,0,0,0', passive=True), 'equip 1': skill('5', '1', passive=True), 'equip 3': skill('5', '3', passive=True)}
KNIFE, SWORD, KATANA, BOW, GUN = (Weapon(n, k, 45, range=r, both=r > 1.5) for n, k, r in (('Knife', '1', 1.15), ('Sword', '2', 1.15), ('Katana', '4', 1.15), ('Bow', '7', 1.6), ('Gun', '14', 1.55)))
EXCALIBUR = Weapon('Excalibur', '3', 120, copies=1)


def made(pool, equip='1', slots='4', weapons=(KNIFE, SWORD, KATANA, BOW, GUN)):
    """[(how the weapons are held, materia, damage of the attack)] of each build."""
    game = Game(HIT, unit={t.SLOTS: slots, t.EQUIP: equip})
    game.tables.abilities.update(TRAITS)
    shelf = builds.Shelf({n: [(n, 'ability')] for n in pool}, weapons)
    return [(b['held'], b['materia'], next(s['hit']['d'] for s in b['skills'] if s['n'] == 'Skill 100')) for b in builds.builds(game.tables, game.tables.units['100000105'], None, shelf)]


class Builds(unittest.TestCase):
    def test_two_weapons_cost_a_slot(self):
        # 100 ATK and as much of a knife and the other equipment, once with 30% more
        self.assertEqual(made(('atk', 'dual'), slots='1'), [('one weapon (Knife)', ['atk'], 2026), ('two weapons (Knife twice)', ['dual'], 3064)])
        self.assertEqual(made(('atk', 'dual'), slots='0'), [('one weapon (Knife)', [], 1532)])

    def test_what_helps_most_comes_first_and_the_build_that_lasts_turns_it_around(self):
        self.assertEqual(made(('hp', 'atk', 'dual'), slots='2'), [('one weapon (Knife)', ['atk', 'hp'], 2026), ('two weapons (Knife twice)', ['dual', 'atk'], 4052)])
        self.assertEqual([b[1] for b in made(('hp', 'atk'), slots='1')], [['atk'], ['hp']])
        self.assertEqual(made(('dragons',))[0][1], [], 'one race alone is not worth a slot')

    def test_a_trait_for_a_type_of_weapon(self):
        for build in made(('hp', 'katana'), '2,4'):
            self.assertEqual((build[0], set(build[1])), ('one weapon (Katana)', {'hp', 'katana'}), 'also the build that lasts holds what its materia want')
        self.assertEqual(made(('katana',), '2')[0][1], [])

    def test_the_best_of_the_weapons_for_both_hands(self):
        self.assertEqual(made(('dual', 'atk'), '7'), [('a weapon for both hands (Bow)', ['atk'], 2819)], 'nobody holds two bows')
        self.assertEqual(made((), '7,14'), [('a weapon for both hands (Bow)', [], 2131)], 'a gun is a little weaker')

    def test_there_is_one_of_each_reward(self):
        self.assertEqual(made(('dual',), '1,3', weapons=(KNIFE, EXCALIBUR))[1][0], 'two weapons (Knife and Excalibur)')

    def test_a_materia_opens_another_type_of_weapon(self):
        two = {b[0]: b[1] for b in made(('equip 3', 'dual'), '1', weapons=(KNIFE, EXCALIBUR))}
        self.assertEqual(two['two weapons (Knife and Excalibur)'], ['dual', 'equip 3'])
        bow = {b[0]: b[1] for b in made(('equip 1', 'dual'), '7')}
        self.assertEqual(bow['two weapons (Knife twice)'], ['dual', 'equip 1'], 'who only holds bows needs both')

    def test_the_shelf_takes_weapons_and_traits(self):
        tables = Game({**HIT, '200': TRAITS['dual']}).tables
        tables.materia.update({'7': {builds.SKILLS: '200'}, '8': {builds.SKILLS: '100'}, '9': {builds.SKILLS: ''}})
        tables.materia_names.update({'7': 'Dual Wield', '8': 'Barrage', '9': 'Firaga'})
        row = lambda kind, both='0': {**dict.fromkeys(t.GEAR_STATS, '0'), '9NBV1XCS': '76', '84FJM3PD': '41', t.GEAR_KIND: kind, t.BOTH_HANDS: both, t.RANGE: '135,175'}
        tables.gear.update({'1': row('11', '1'), '2': row('60')})
        tables.gear['3'] = row('1')
        tables.gear_names.update({'1': 'Dream Harp', '2': 'Ribbon', '3': 'collab'})
        shelf = builds.Shelf(weapons=(KNIFE,)).also(tables, ['22:7:1', '22:8:1', '22:9:1', '22:1:1', '21:1:1', '21:2:1', ''])
        self.assertEqual(shelf, builds.Shelf({'Dual Wield': [('200', 'ability')]}, (KNIFE, Weapon('Dream Harp', '11', 76, 41, 0, 1.55, True, 1))))
        self.assertEqual(builds.weapon(tables, '3', 1).name, 'Unnamed weapon')

    def test_everybody_has_the_shops_of_season_1_and_the_materia_of_others(self):
        tables = Game({**HIT, '200': TRAITS['dual']}).tables
        rows = {'TOWN': [{'Gh92V3Tx': 'a', '9Pb24aSy': '1'}, {'Gh92V3Tx': 'b', '9Pb24aSy': '3'}], 'TOWN_STORE': [{'Z20mNDvL': 's', 'Gh92V3Tx': 'a'}, {'Z20mNDvL': 't', 'Gh92V3Tx': 'b'}],
                'STORE_ITEM': [{'Z20mNDvL': shop, 'YWF08vZS': kind, '6uIYE15X': key} for shop, kind, key in (('s', '21', '1'), ('s', '20', '2'), ('t', '21', '2'), ('s', '21', '4'))]}
        row = lambda kind: {**dict.fromkeys(t.GEAR_STATS, '0'), '9NBV1XCS': '45', t.GEAR_KIND: kind, t.BOTH_HANDS: '0', t.RANGE: '105,125'}
        tables.gear.update({'1': row('2'), '2': row('2'), '3': row('3'), '4': row('40')})
        tables.gear_names.update({'1': 'Sword', '2': 'Later Sword', '3': 'Excalibur', '4': 'Hat'})
        tables.materia['7'] = {builds.SKILLS: '200'}
        tables.materia_names['7'] = 'Dual Wield'
        with mock.patch.object(tables, 'rows', side_effect=rows.__getitem__):
            self.assertEqual(builds.shared(tables, ['22:7:1', '21:3:1']), builds.Shelf({'Dual Wield': [('200', 'ability')]}, (SWORD,)))


if __name__ == '__main__':
    unittest.main()

"""Uptime, damage and ranks, on a small game made here."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent / 'tools'))
import build  # noqa: E402
import tables as t  # noqa: E402
import units  # noqa: E402
from builds import Shelf  # noqa: E402
from kit import Kit  # noqa: E402
from score import PLAIN, Score, Weapon  # noqa: E402

UNIT = {t.UNIT: '100000105', t.SERIES: '100000103', t.RARITY: '5', t.VISION: '0', t.SHIFTED: '0', t.MAX_LEVEL: '80', t.SEX: '1', t.ROLES: '1', t.EQUIP: '1,2,40', t.TAGS: '',
        t.SLOTS: '4', t.AFFINITY: '0,4,0,0', t.TRUST: '', t.BURST: '900', 'em5hx4FX': '1,2100,900,0', 'L0MX7edB': '1,100,0,0', 'o7Ynu1XP': '1,100,0,0', '6tyb58Kc': '1,100,0,0',
        'Y9H6TWnv': '1,100,0,0', 'sa8Ewx3H': '1,100,0,0', t.RES_ELEMENT: '0,0,0,0,0,0,0,0', t.RES_STATE: '100,0,0,0,0,0,0,0'}


def skill(types, params, scope='1', count='1', mp=0, passive=False, cls='4', frames='', elements='', school=''):
    row = {t.TYPES: types, t.PARAMS: params, t.SCOPE: scope, t.COUNT: count, t.MP: str(mp), t.PASSIVE: '1' if passive else '2', t.CLASS: cls, t.FRAMES: frames, t.ELEMENTS: elements, t.NEEDS: ''}
    return {**row, t.SCHOOL: school} if school else row


class Game:
    """A folder with tables of one unit that knows the given skills."""

    def __init__(self, abilities, magic=None, unit=None):
        magic, burst = magic or {}, {t.BURST: '900', **skill('1', '0,0,0,0,0,0,300,0', cls='1')}
        rows = {'UNIT': [UNIT | (unit or {})], 'ABILITY': [{t.ABILITY: k, **v} for k, v in abilities.items()], 'MAGIC': [{t.MAGIC: k, **v} for k, v in magic.items()], 'LIMITBURST': [burst],
                'LIMITBURST_LV': [{t.BURST: '900', t.LEVEL: '1', t.GAUGE: '1500', t.PARAMS: '0,0,0,0,0,0,300,0'}], 'EQUIP_ITEM': [], 'MATERIA': [], 'CHAIN_FAMILY_DETAIL': [],
                'UNIT_SERIES_LV_ACQUIRE': [{t.SERIES: '100000103', t.FROM_RARITY: '5', t.LEVEL: '1', t.NEW_ABILITIES: ','.join(abilities), t.NEW_MAGIC: ','.join(magic)}]}
        texts = {'UNITS_NAME': {'100000105': 'Tester'}, 'ABILITY_NAME': {k: f'Skill {k}' for k in abilities}, 'MAGIC_NAME': {k: f'Spell {k}' for k in magic}, 'LIMIT_BURST_NAME': {'900': 'Burst'}}
        with tempfile.TemporaryDirectory() as folder:
            for sub in ('mst_decoded', 'text_decoded'):
                (Path(folder) / sub).mkdir()
            for name, lines in rows.items():
                (Path(folder) / f'mst_decoded/F_{name}_MST.ndjson').write_text(''.join(json.dumps(r) + '\n' for r in lines))
            for name in ('UNITS_NAME', 'ABILITY_NAME', 'MAGIC_NAME', 'LIMIT_BURST_NAME', 'ABILITY_EXPLAIN_SHORT', 'MAGIC_EXPLAIN_SHORT', 'ITEM_EQUIP_NAME', 'MATERIA_NAME', 'ITEM_NAME',
                         'BEAST_NAME', 'CHAIN_FAMILY_NAME', 'UNIT_SUB_CATEGORY_NAME'):
                (Path(folder) / f'text_decoded/F_TEXT_{name}.ndjson').write_text(''.join(json.dumps({'key': f'X_{k}', 'v': [v]}) + '\n' for k, v in texts.get(name, {}).items()))
            self.tables = t.Tables(folder)

    def dims(self):
        return Score(Kit(self.tables, self.tables.units['100000105'])).dimensions()


BUFF = '0,0,40,40,3,1'


class Uptime(unittest.TestCase):
    def up(self, mp, more=None, **kw):
        return Game({'100': skill('3', BUFF, '2', '2', mp, **kw), **(more or {})}).dims()['buff_mag']['u']

    def test_mp_limits_how_long_a_buff_stands(self):
        self.assertEqual(self.up(10), 1, '100 MP pay the seven casts that 20 turns need')
        self.assertEqual(self.up(48), .3, 'two casts of three turns each')

    def test_own_mp_recovery_counts(self):
        refresh = {'200': skill('32', '10', passive=True)}
        self.assertEqual(self.up(48, refresh), .8, '100 MP and ten more each turn: casts on turns 1, 4, 7, 11, 15 and 20')
        for given in (skill('17', '10', '3'), skill('64', '0,10', '3')):
            self.assertEqual(self.up(48, {'200': skill('66', '300,100,0', passive=True), '300': given}), .8, 'the same from a skill that comes by itself each turn')

    def test_limit_bursts_wait_for_the_gauge(self):
        self.assertEqual(Game({'100': skill('3', BUFF, '2', '2')}).dims()['burst']['u'], .2, '15 crystals at 3 a turn: turns 5, 10, 15 and 20')
        song = {'200': skill('66', '300,100,0', passive=True), '300': skill('125', '300,300', '2', '2')}
        self.assertEqual(Game({'100': skill('3', BUFF, '2', '2'), **song}).dims()['burst']['u'], .3, 'and three more by a trait: every third turn')

    def test_a_full_gauge_does_not_grow(self):
        game = Game({'100': skill('31', '100', passive=True)}, unit={'o7Ynu1XP': '1,1,0,0'})
        game.tables.burst_levels['900'][0][t.GAUGE] = '1400'
        self.assertEqual(game.dims()['burst']['u'], .3, '6 crystals a turn, 14 for a burst: every third turn')

    def test_a_skill_that_costs_the_unit_its_life_works_once(self):
        # Zidane, Sacrifice (217410): all his HP for 30% HP and MP of the others
        dims = Game({'100': skill('9@64', '100,100,100,1@30,30', '3@5', '1@2')}).dims()
        self.assertEqual((dims['mp']['v'], dims['mp']['u']), (45, .05))
        self.assertEqual(Game({'100': skill('81', '0,0,0,0,0,0,900,100', cls='1')}).dims()['physical']['u'], .05)
        self.assertEqual(Game({'100': skill('81', '0,0,0,0,0,0,900,99', cls='1')}).dims()['physical']['u'], 1)

    def test_a_cooldown_leaves_gaps(self):
        game = Game({'100': skill('130', '101,1,4:4,0'), '101': skill('3', BUFF, '2', '2')})
        kit = Kit(game.tables, game.tables.units['100000105'])
        kit.facts = [f for f in kit.facts if f[4].cd > 1]
        self.assertEqual(Score(kit).dimensions()['buff_mag']['u'], .6, 'three of every five turns')

    def test_the_better_of_two_buffs_counts_and_the_higher_one_is_told(self):
        dims = Game({'100': skill('3', '0,0,30,0,3,1', '2', '2', 5), '101': skill('3', '0,0,60,0,3,1', '2', '2', 60)}).dims()
        self.assertEqual((dims['buff_mag']['v'], dims['buff_mag']['max']['v'], dims['buff_mag']['max']['u']), (30, 60, .15))

    def test_a_buff_for_itself_is_no_support(self):
        dims = Game({'100': skill('3', BUFF, '3', '1')}).dims()
        self.assertNotIn('buff_mag', dims)
        self.assertEqual(dims['self_mag']['v'], 40)


class Weapons(unittest.TestCase):
    """What a weapon does to the same attack. Without its range it deals 1,332."""
    hit = skill('1', '0,0,0,0,0,0,200,0', cls='1')

    def damage(self, equip, abilities=None, kind='physical'):
        return Game({'100': self.hit, **(abilities or {})}, {'300': skill('15', '0,0,0,0,0,200,0', cls='2', school='2')}, {t.EQUIP: equip}).dims()[kind]['v']

    def test_a_weapon_for_both_hands_strikes_harder(self):
        self.assertEqual([self.damage(x) for x in ('', '1', '7', '14')], [1332, 1532, 2131, 2065], 'bare hands, 115%, a bow with 160% and a gun with 155%')

    def test_the_range_counts_for_the_atk_half_of_a_hybrid_attack(self):
        hybrid = {'100': skill('40', '0,0,0,0,0,0,0,0,200,200', cls='3')}
        self.assertEqual([self.damage(x, hybrid, 'hybrid') for x in ('', '7')], [1332, 1732], '160% of one half')

    def test_two_weapons_need_a_hand_for_each(self):
        dual = {'200': skill('14', 'none', passive=True)}
        self.assertEqual([self.damage(x, dual) for x in ('1', '7', '14')], [3064, 2131, 3064], 'nobody holds two bows')

    def test_doublehand_needs_a_weapon_that_leaves_a_hand_free(self):
        for one_hand, any_weapon in ((('13', '50,0,0'), ('13', '50,0,2')), (('10003', '0,0,50,0,0,0'), ('10003', '0,0,50,0,0,0,1'))):
            self.assertEqual([self.damage(x, {'200': skill(*one_hand, passive=True)}) for x in ('1', '7')], [2393, 2131])
            self.assertEqual([self.damage(x, {'200': skill(*any_weapon, passive=True)}) for x in ('1', '7')], [2393, 3330], 'the better trait also counts with a bow')

    def test_magic_takes_the_mag_of_two_weapons_but_strikes_once(self):
        game = Game({'200': skill('14', 'none', passive=True)}, {'300': skill('15', '0,0,0,0,0,200,0', cls='2', school='2')}, {t.EQUIP: '6'})
        rod = Weapon('Rod', '6', mag=20)
        found = {held[0]: stats[4] for held, stats in Score(Kit(game.tables, game.tables.units['100000105']), (rod,)).sets}
        self.assertEqual(found, {'single': 220, 'dual': 240})
        self.assertEqual(self.damage('6', {'200': skill('14', 'none', passive=True)}, 'magic'), 1332)


class Damage(unittest.TestCase):
    def setUp(self):
        plain = mock.patch('score.PLAIN', tuple(w._replace(range=1) for w in PLAIN))  # without the range of the weapon
        plain.start()
        self.addCleanup(plain.stop)

    def test_the_formula(self):
        # (100 ATK + 100 equipment)² / 100 DEF x 200% x 1.8 for level 80 x 0.925
        self.assertEqual(Game({'100': skill('1', '0,0,0,0,0,0,200,0', cls='1')}).dims()['physical']['v'], 1332)
        self.assertEqual(Game({'100': skill('21', '0,0,200,-50', cls='1')}).dims()['physical']['v'], 2664, 'half the DEF, twice the damage')

    def test_traits_for_weapons_and_two_weapons(self):
        hit, dagger, dual = skill('1', '0,0,0,0,0,0,200,0', cls='1'), skill('6', '1,100,0,0,0,0,0,0', passive=True), skill('14', 'none', passive=True)
        self.assertEqual(Game({'100': hit, '200': dagger}).dims()['physical']['v'], 2997, '100 ATK twice, and 100 of equipment')
        self.assertEqual(Game({'100': hit, '200': dagger}, unit={t.EQUIP: '2'}).dims()['physical']['v'], 1332, 'it cannot hold a dagger')
        self.assertEqual(Game({'100': hit, '201': dual}).dims()['physical']['v'], 2664)

    def test_one_piece_of_armor_for_each_part_of_the_body(self):
        hit = skill('1', '0,0,0,0,0,0,200,0', cls='1')
        traits = {'200': skill('6', '50,50,0,0,0,0,0,0', passive=True), '201': skill('6', '51,50,0,0,0,0,0,0', passive=True), '202': skill('6', '40,50,0,0,0,0,0,0', passive=True)}
        damage = Game({'100': hit, **traits}, unit={t.EQUIP: '1,40,50,51'}).dims()['physical']['v']
        self.assertEqual(damage, 2997, 'clothes or light armor, and a hat: ATK +100%')

    def test_a_shield_leaves_no_hand_free(self):
        hit, shield, free = skill('1', '0,0,0,0,0,0,200,0', cls='1'), skill('6', '30,60,0,0,0,0,0,0', passive=True), skill('13', '100,0,0', passive=True)
        self.assertEqual(Game({'100': hit, '200': shield, '201': free}, unit={t.EQUIP: '1,30'}).dims()['physical']['v'], 2997, 'twice the equipment is better than 60%')

    def test_a_dualcast_that_another_skill_gives(self):
        game = Game({'100': skill('100', '2,100101,99999,4,1', '3'), '100101': skill('45', 'none')}, {'300': skill('15', '0,0,0,0,0,100,0', cls='2', school='2')})
        game.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100'
        self.assertEqual((game.dims()['magic']['v'], game.dims()['magic']['u']), (1332, .75), 'three of every four turns')

    def test_a_multicast_of_a_skill_that_another_one_gives(self):
        # Skill 100 gives the attack for one turn and rests for seven. Skill 200 lets the unit cast it twice for three turns.
        hit = skill('1', '0,0,0,0,0,0,900,0', cls='1')
        game = Game({'100': skill('130', '100100,1,7:7,0'), '100100': skill('100', '2,100101,99999,1,1', '3', mp=5), '100101': hit, '200': skill('98', '2,200,-1,100101,3', '3')}, unit={t.BURST: '0'})
        game.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100,200'
        found = {(a['times'], a['use'].ready, a['use'].cycle, a['use'].setup) for a in Score(Kit(game.tables, game.tables.units['100000105'])).attacks()}
        self.assertEqual(found, {(1, 1, 8, 5), (2, 1, 8, 5)}, 'cast twice it comes no more often')

    def test_what_a_skill_costs_the_unit_is_no_damage(self):
        dims = Game({'100': skill('41', '2000,0', '3'), '101': skill('35', '100', '3'), '102': skill('41', '1000,0')}).dims()
        self.assertEqual((dims['fixed']['v'], 'ko' in dims), (1000, False))

    def test_skills_cast_together_strike_once_with_two_weapons(self):
        hit, dual = skill('1', '0,0,0,0,0,0,200,0', cls='1', frames='10:50:1:1-20:50:1:1'), skill('14', 'none', passive=True)
        dims = Game({'100200': hit, '201': dual, '202': skill('53', '3,202,-1,100200,0', passive=True)}).dims()
        self.assertEqual((dims['physical']['v'], dims['chain']['v']), (3996, 6), 'three strikes, not six')

    def test_a_multicast_of_some_abilities_or_of_all_but_some(self):
        strong, weak = skill('1', '0,0,0,0,0,0,300,0', cls='1'), skill('1', '0,0,0,0,0,0,200,0', cls='1')
        for params, damage in (('5,0,0,2', 3996), ('5,100200,0,2', 2664), ('5,0,100100,2', 2664)):
            game = Game({'100100': strong, '100200': weak, '300': skill('102', params, passive=True)})
            self.assertEqual(game.dims()['physical']['v'], damage, params)

    def test_an_attack_names_whom_it_hits(self):
        for count, dimensions in (('1', {'physical': 'enemy'}), ('2', {'physical': 'enemies', 'area': 'enemies'}), ('3', {'physical': 'random enemy'})):
            dims = Game({'100': skill('1', '0,0,0,0,0,0,900,0', '1', count, cls='1')}).dims()
            self.assertEqual({d: dims[d]['to'] for d in ('physical', 'area') if d in dims}, dimensions)

    def test_a_boost_of_skills_written_with_a_tab(self):
        hit = skill('1', '0,0,0,0,0,0,200,0', cls='1')
        self.assertEqual(Game({'100100': hit, '100200': hit, '300': skill('73', '100100&100200\t,0,0,100', passive=True)}).dims()['physical']['v'], 1998)

    def test_traits_give_400_percent_at_most_and_fixed_values_on_top(self):
        percent, fixed = skill('1', '450,0,0,0,0,0', passive=True), skill('89', '100,0,0,0,0,0,-1', passive=True)
        atk = lambda **traits: Game({'100': skill('1', '0,0,0,0,0,0,200,0', cls='1'), **traits}).dims()['stat_atk']['v']
        self.assertEqual((atk(a200=percent), atk(a200=percent, a201=fixed)), (500, 600))

    def test_several_attacks_in_one_frame_are_no_single_hit(self):
        for times, found in ((1, True), (3, False)):
            self.assertEqual('finisher' in Game({'100': skill('42', f'0,0,{times},{times},60,0', cls='1', frames='10:100:1:1')}, unit={t.BURST: '0'}).dims(), found)

    def test_doublehand_adds_up_for_each_stat(self):
        dims = Game({'200': skill('13', '100,0,0', passive=True), '201': skill('70', '50,0,0', passive=True), '202': skill('10003', '0,0,50,50,0,0', passive=True)}).dims()
        self.assertEqual((dims['doublehand']['v'], dims['doublehand']['by']), (150, 'Skill 200, Skill 202'))
        self.assertFalse({'doublehand_atk', 'doublehand_mag'} & set(dims))

    def test_dualcast_doubles_magic_and_its_cost(self):
        game = Game({'200': skill('52', '1,2,200', passive=True)}, {'300': skill('15', '0,0,0,0,0,100,0', mp=20, cls='2', school='2', frames='70:100:1:1')})
        magic = game.dims()['magic']
        self.assertEqual((magic['v'], magic['mp'], magic['u']), (1332, 40, .1))
        self.assertEqual(game.dims()['finisher']['v'], 666, 'two spells are not one hit')

    def test_sustained_damage_mixes_what_the_mp_allow(self):
        dims = Game({'100': skill('1', '0,0,0,0,0,0,1000,0', cls='1', mp=50)}, unit={t.BURST: '0'}).dims()
        self.assertEqual(dims['sustained']['v'], round(666 * (2 * 10 + 18) / 20), 'two strong hits, 18 normal ones')

    def test_sustained_damage_counts_the_turns_a_skill_takes(self):
        none = {t.BURST: '0'}
        jump = Game({'100': skill('52', '0,0,1,1,400', cls='1')}, unit=none).dims()['sustained']['v']
        self.assertEqual(jump, 1332, '400% every second turn, and nothing while it is in the air')
        rest = Game({'100': skill('130', '100101,1,9:9,0'), '100101': skill('1', '0,0,0,0,0,0,1000,0', cls='1')}, unit=none)
        rest.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100'
        self.assertEqual(rest.dims()['sustained']['v'], round(666 * (2 * 10 + 18) / 20), 'two uses in 20 turns with ten between them')

    def test_jump_boosts_add_up(self):
        jump, boost = skill('52', '0,0,1,1,100', cls='1'), [skill('17', x, passive=True) for x in ('100', '160')]
        self.assertEqual(Game({'100': jump, '200': boost[0], '201': boost[1]}).dims()['jump']['v'], round(666 * 3.6))

    def test_skills_that_grow_need_their_turns(self):
        grows = lambda: skill('72', '0,0,0,200,200,10', cls='2', school='')
        one = Game({'100': grows()}, unit={t.BURST: '0'}).dims()
        self.assertEqual((one['magic']['v'], one['magic']['u']), (13320, .55), '2000% after nine uses')
        self.assertEqual(one['sustained']['v'], round(13320 * (.1 + .2 + .3 + .4 + .5 + .6 + .7 + .8 + .9 + 11) / 20))
        self.assertEqual(Game({'100': grows(), '101': grows()}, unit={t.BURST: '0'}).dims()['sustained']['v'], one['sustained']['v'], 'two of them cannot take turns')

    def test_what_has_to_be_enabled_takes_a_turn_and_mp(self):
        hit = skill('1', '0,0,0,0,0,0,400,0', cls='1')
        game = Game({'100': skill('100', '2,100101,99999,3,1', '3', mp=10), '100101': hit}, unit={t.BURST: '0'})
        game.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100'
        dims = game.dims()
        self.assertEqual((dims['physical']['u'], dims['physical']['v']), (.65, 2664), 'turns 2 and 3, 5 and 6, ..')
        self.assertEqual(dims['sustained']['v'], 1748, 'thirteen hits, and half a turn that is left')

    def test_skills_that_need_equipment_are_told_but_not_counted(self):
        game = Game({'100': skill('130', '100101,1,2:2,0') | {t.NEEDS: '6@21:301000200'}, '100101': skill('24', '-50,0,0,0,3,1')})
        game.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100'
        kit = Kit(game.tables, game.tables.units['100000105'])
        self.assertEqual((kit.skills[0]['needs'], kit.skills[0]['sub'][0]['lines']), ('certain equipment', [['enemy', 'ATK -50% for 3 turns']]))
        self.assertNotIn('break_atk', Score(kit).dimensions())

    def test_a_combo_needs_the_skill_before_it(self):
        weak, strong = (skill('1', f'0,0,0,0,0,0,{x},0', cls='1') for x in (200, 300))
        game = Game({'100': skill('99', '2,100300,2,100102,2,100101'), '100101': weak, '100102': strong, '100300': skill('6', '10,0,0,0,0,0,0,0,1')})
        learn = game.tables.learned['100000103'][0]
        learn[t.NEW_ABILITIES] = '100'
        self.assertEqual(game.dims()['physical']['v'], 1332, 'nothing it knows leads to the stronger one')
        learn[t.NEW_ABILITIES] = '100,100300'
        self.assertEqual((game.dims()['physical']['v'], game.dims()['physical']['u']), (1998, .5))
        # Three in a row, 10 + 20 + 30 MP: the last one comes on every third turn, but 100 MP are only one row.
        hit = lambda power, mp: skill('1', f'0,0,0,0,0,0,{power},0', cls='1', mp=mp)
        row = Game({'100001': hit(100, 10), '100200': skill('99', '2,100001,2,100002,2,100001'), '100002': hit(200, 20), '100300': skill('99', '2,100002,2,100003,2,100001'),
                    '100003': hit(900, 30)}, unit={t.BURST: '0'})
        row.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100001,100200,100300'
        dims = row.dims()
        self.assertEqual((dims['physical']['v'], dims['physical']['u'], dims['physical']['by']), (5994, .05, 'Skill 100003'))
        # The same row of jumps that land a turn later: two turns for each, so the last one comes on turns 5, 11 and 17.
        jump = lambda power: skill('52', f'0,0,1,1,{power}', cls='1')
        row = Game({'100001': jump(100), '100200': skill('99', '2,100001,2,100002,2,100001'), '100002': jump(200), '100300': skill('99', '2,100002,2,100003,2,100001'), '100003': jump(900)},
                   unit={t.BURST: '0'})
        row.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100001,100200,100300'
        self.assertEqual((row.dims()['jump']['v'], row.dims()['jump']['u']), (5994, .15))

    def test_a_skill_that_a_limit_burst_gives_waits_for_the_gauge(self):
        game = Game({'100101': skill('24', '-50,0,0,0,1,1')})
        game.tables.learned['100000103'][0][t.NEW_ABILITIES] = ''
        game.tables.bursts['900'] |= {t.TYPES: '100', t.SCOPE: '3'}
        game.tables.burst_levels['900'][0][t.PARAMS] = '2,100101,99999,3,1'
        self.assertEqual(game.dims()['break_atk']['u'], .3, '15 crystals: the burst on turns 5, 10 and 15, and two turns after each')

    def test_damage_from_mp_fades(self):
        dims = Game({'100': skill('105', '100,300,1000', cls='1', mp=25)}, unit={t.BURST: '0'}).dims()
        self.assertEqual(dims['physical']['v'], 1665, 'from 100 MP')
        self.assertEqual(dims['sustained']['v'], round((1665 * (1 + .75 ** 2 + .5 ** 2 + .25 ** 2) + 16 * 666) / 20))

    def test_a_cure_as_a_counter_counts(self):
        game = Game({'100': skill('49', '40,3,100101', passive=True), '100101': skill('5', '1,2,3,4,5,6,7,8', '3')})
        game.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100'
        self.assertNotIn('cure', game.dims(), 'a cure for itself is no support')
        game.tables.abilities['100101'][t.SCOPE] = '2'
        game.tables.abilities['100101'][t.COUNT] = '2'
        self.assertEqual(game.dims()['cure']['u'], .4)
        both = Game({'100': skill('49@50', '40,3,100101@40,3,100101', passive=True), '100101': skill('5', '1,2,3,4,5,6,7,8', '3')})
        sub = Kit(both.tables, both.tables.units['100000105']).skills[0]['sub']
        self.assertEqual([x['how'] for x in sub], ['when hit by physical damage, or when hit by magic damage'])

    def test_a_trait_that_counters_more_often(self):
        game = Game({'100': skill('49', '30,3,100101', passive=True), '100101': skill('5', '1,2,3,4,5,6,7,8', '2', '2'), '102': skill('20', '100', passive=True)})
        game.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100,102'
        dims = game.dims()
        self.assertEqual((dims['counter_physical']['v'], dims['cure']['u']), (60, .6))

    def test_provoking_adds_up(self):
        dims = Game({'100': skill('24', '30', passive=True), '101': skill('61', '40,3', '3')}).dims()
        self.assertEqual((dims['provoke']['v'], dims['provoke']['u'], dims['provoke']['by']), (70, 1, 'Skill 101, Skill 100'))
        self.assertEqual(Game({'100': skill('24', '50', passive=True), '101': skill('61', '70,3', '3')}).dims()['provoke']['v'], 100)

    def test_a_trait_for_itself_does_not_beat_the_same_from_a_skill(self):
        trait, active = (Game({'100': x}).dims()['provoke'] for x in (skill('24', '50', passive=True), skill('61', '50,3', '3')))
        self.assertEqual((trait['s'], active['s']), (12.5, 12.5))

    def test_a_skill_that_is_reached_twice_hits_once(self):
        hit = skill('1', '0,0,0,0,0,0,200,0', cls='1', frames='10:50:1:1-20:50:1:1')
        dims = Game({'100': skill('100', '2,100101,99999,99999,1', '3'), '100101': hit}).dims()
        self.assertEqual((dims['physical']['v'], dims['chain']['v']), (1332, 2))

    def test_random_effects_are_an_average_and_no_chain(self):
        fire = skill('1', '0,0,0,0,0,0,200,0', cls='1', frames='10:100:1:1', elements='1,0,0,0,0,0,0,0')
        game = Game({'100': skill('29', '100101&25,100102&75,0,0'), '100101': fire, '100102': skill('1', '0,0,0,0,0,0,200,0', cls='1', frames='12:100:1:1')})
        game.tables.learned['100000103'][0][t.NEW_ABILITIES] = '100'
        dims = game.dims()
        self.assertEqual((dims['physical']['v'], dims['damage_fire']['v'], 'chain' in dims), (1332, 333, False))

    def test_magic_at_the_start_of_the_battle_is_for_the_unit_itself(self):
        game = Game({'100': skill('35', '30090', passive=True)}, {'30090': skill('3', '0,20,0,0,3,1', '2', '1')})
        game.tables.learned['100000103'][0][t.NEW_MAGIC] = ''
        dims = game.dims()
        self.assertEqual(('buff_def' in dims, dims['self_def']['u']), (False, .15))

    def test_chains_break_when_hits_are_too_far_apart(self):
        frames = '10:20:1:1-20:20:1:1-30:20:1:1-90:20:1:1-100:20:1:1'
        self.assertEqual(Game({'100': skill('1', '0,0,0,0,0,0,200,0', cls='1', frames=frames)}).dims()['chain']['v'], 3)

    def test_immunity_adds_gear_free_resistances(self):
        self.assertEqual(Game({'200': skill('2', '0,100,0,0,0,0,0,0', passive=True)}).dims()['immune_all']['v'], 2)


class Pool(unittest.TestCase):
    def test_forms_in_a_list_of_their_own_are_not_open_yet(self):
        rows = {5: {t.SERIES: 'a'}, 6: {t.SERIES: 'b'}}
        self.assertEqual((units.cap(rows), units.cap({5: {t.SERIES: 'a'}, 6: {t.SERIES: 'a'}})), (5, 6))

    def test_a_unit_file_is_complete(self):
        game = Game({'100': skill('3', BUFF, '2', '2', 10)})
        unit = units.build(game.tables, '10000010', units.pool(game.tables)['10000010'], set(), {}, Shelf())
        self.assertEqual((unit['n'], unit['cap'], unit['skills'][0]['lines'], unit['forms'][0]['stats']['hp']), ('Tester', 5, [['allies', 'MAG/SPR +40% for 3 turns']], [2100, 900]))

    def test_a_build_has_the_reward_of_the_unit_and_of_those_that_are_out(self):
        game = Game({'100': skill('1', '0,0,0,0,0,0,200,0', cls='1')})
        tables, rewards = game.tables, {'100000105': '1', '100000205': '2', '100000305': '3'}  # of the unit, of one that is out, of one that is not
        for unit, key in rewards.items():
            tables.units[unit] = {**UNIT, t.UNIT: unit, t.TRUST: f'22:{key}:1'}
            tables.names[unit] = unit
            tables.abilities[f'50{key}'] = skill('1', '20,0,0,0,0,0', passive=True)
            tables.materia[key], tables.materia_names[key] = {'t42Xb3jV': f'50{key}', 'GiBvPK84': ''}, f'Materia {key}'
        kits = {}
        with mock.patch.object(tables, 'sold', return_value=()):
            units.every(tables, ['10000020'], set(), kits)
        self.assertEqual({i: sorted(k['5'][0]['materia']) for i, k in kits.items()}, {'10000010': ['Materia 1', 'Materia 2'], '10000020': ['Materia 2'], '10000030': ['Materia 2', 'Materia 3']})

    def test_a_trust_reward_says_when_its_effects_come(self):
        hit = skill('1', '0,0,0,0,0,0,200,0', cls='1')
        game = Game({'100200': hit, '100300': skill('99', '2,100200,2,100200,2,100400'), '100400': hit, '300': skill('49', '30,3,100200', passive=True)})
        game.tables.materia['7'], game.tables.materia['8'] = {'t42Xb3jV': '100300', 'GiBvPK84': ''}, {'t42Xb3jV': '300', 'GiBvPK84': ''}
        game.tables.materia_names['8'] = 'collab'
        combo, counter = (units.reward(game.tables, f'22:{i}:1') for i in (7, 8))
        self.assertEqual(combo['lines'], ['Skill 100300: [Skill 100400: enemy: 200% physical damage]; [after Skill 100200: Skill 100200: enemy: 200% physical damage]'])
        self.assertEqual((counter['n'], counter['lines']), ('Unnamed reward', ['30% chance to counter physical hits', 'when hit by physical damage: Skill 100200: enemy: 200% physical damage']))

    def test_effect_types_nobody_knows_are_told(self):
        game, unread = Game({'100': skill('99999', '1,2')}), set()
        units.build(game.tables, '10000010', units.pool(game.tables)['10000010'], unread, {}, Shelf())
        self.assertEqual(unread, {(False, '99999')})

    def test_each_line_names_its_own_target(self):
        # Sakura, Bright Flash: damage to the enemies, protection for the allies
        game = Game({'100': skill('1@7', '0,0,0,0,0,0,200,0@0,0,0,0,0,100,0,0,1,3', '1@2', '2@2', cls='1')})
        kit = Kit(game.tables, game.tables.units['100000105'])
        self.assertEqual(kit.skills[0]['lines'], [['enemies', '200% physical damage'], ['allies', 'resistance to confusion +100% for 3 turns']])

    def test_new_game_files_tell_what_changed(self):
        unit = lambda mp, dims: {'n': 'Tester', 'skills': [{'n': 'Focus', 'mp': mp}], 'forms': [{'s': 5, 'dims': dims}]}
        before = {'1': unit(48, {'a': 1}), '2': unit(48, {'a': 1})}
        events = units.compare(before, {'1': unit(48, {'a': 2}), '2': unit(24, {'a': 1}), '3': unit(9, {})}, '2027-01-02')
        self.assertEqual([(e['id'], e['x']) for e in events], [('2', 'has new numbers in the game files'), ('3', 'is new in the game files')])


class Ranks(unittest.TestCase):
    def test_ties_share_a_place(self):
        entry = lambda s: {'physical': {'v': s, 'u': 1, 's': s, 'by': 'x', 'to': 'enemy'}}
        table = build.ranks({'a': entry(50), 'b': entry(90), 'c': entry(50), 'd': entry(10)})
        self.assertEqual([(e['id'], e['r'], e.get('tie')) for e in table['physical']], [('b', 1, None), ('a', 2, 2), ('c', 2, 2), ('d', 4, None)])
        self.assertEqual(build.would(entry(60), table)['physical']['r'], 2)
        self.assertEqual(build.places({'a': 5, 'b': 9, 'c': 5}), {'a': 2, 'b': 1, 'c': 2})


if __name__ == '__main__':
    unittest.main()

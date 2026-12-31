"""What the parameters of the game mean. The rows are real ones; their numbers were checked against the texts of the game."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / 'tools'))
from effects import Effect, read  # noqa: E402

NAMES = {'skill': {'100001': 'Firaga', '100002': 'Holy', '20440': 'Ultima'}}


def effect(kind, params, target='self', passive=False, cls='4', elements=()):
    return read(Effect(kind, params.split(','), target, passive, cls, elements, NAMES))


class Words(unittest.TestCase):
    def check(self, out, text, facts=None):
        self.assertEqual(out.text, text)
        if facts is not None:
            self.assertEqual(out.facts, facts)

    def test_damage(self):
        out = effect('70', '0,0,230,-25', 'enemy', cls='2')
        self.check(out, '230% magic damage, ignores 25% SPR')
        self.assertEqual((out.hits[0].kind, out.hits[0].power, out.hits[0].ignore), ('magic', {'mag': 230}, 25))
        out = effect('40', '0,0,0,0,0,0,0,0,220,220', 'enemy', cls='3', elements=(3,))
        self.check(out, '220% water hybrid damage')
        self.assertEqual(out.hits[0].power, {'atk': 110, 'mag': 110})
        self.assertEqual(effect('40', '0,0,0,0,0,0,0,0,290,290', 'enemies', cls='2', elements=(2,)).text, '290% lightning magic damage from ATK and MAG')
        out = effect('1', '0,0,0,0,0,0,180,0', 'enemies', cls='1')
        self.assertEqual(out.hits[0].power, {'atk': 180})
        self.check(effect('72', '0,0,100,100,100,5', 'enemy', cls='2'), '200% magic damage, +100% for each use in a row, up to 600%')

    def test_a_jump_lands_later_and_a_school_of_magic_shares_its_number(self):
        self.assertEqual((effect('52', '0,0,1,1,180', 'enemy', cls='1').hits[0].wait, effect('52', '0,0,1,1,180', 'enemy', cls='1').hits[0].jump), (1, True))
        self.check(effect('52', '2,3,504220', passive=True), 'casts white magic 3 times in one turn')

    def test_buffs_and_breaks_depend_on_the_side(self):
        self.check(effect('3', '0,0,40,40,3,1', 'allies'), 'MAG/SPR +40% for 3 turns', [('buff_mag', 40, 3), ('buff_spr', 40, 3)])
        self.check(effect('24', '-30,-30,-30,-30,3,1', 'enemy'), 'ATK/DEF/MAG/SPR -30% for 3 turns', [(f'break_{s}', 30, 3) for s in ('atk', 'def', 'mag', 'spr')])
        self.check(effect('33', '0,0,-40,0,0,0,0,0,1,3', 'enemies'), 'resistance lightning -40% for 3 turns', [('imperil_lightning', 40, 3)])
        self.check(effect('33', '70,0,0,0,0,0,0,0,1,3', 'allies'), 'resistance fire +70% for 3 turns', [('resist_fire', 70, 3)])
        self.check(effect('3', '-40,0,-40,0,3,1', 'enemy'), 'ATK/MAG -40% for 3 turns', [('break_atk', 40, 3), ('break_mag', 40, 3)])
        self.assertEqual(effect('3', '40,-10,0,0,3,1', 'allies').facts, [('buff_atk', 40, 3)])
        self.assertEqual(effect('24', '-10,0,0,0,3,1', 'self').facts, [], 'a break on itself is a price, not a gift')

    def test_killers_in_both_ways_to_write_them(self):
        for params in ('7,200,-1,-1,-1,-1,-1,-1,-1,2,1', '7&200,-1,-1,-1,-1,-1,-1,-1,2,1'):
            self.check(effect('92', params), 'physical damage against dragons +200% for 2 turns', [('killer_physical', 200, 2)])
        self.check(effect('93', '4&130,11&130,-1,-1,-1,-1,-1,-1,3,1', 'allies'), 'magic damage against demons/plants +130% for 3 turns', [('killer_magic', 130, 3)])
        self.check(effect('154', '5&10,6&10,-1,-1,-1,-1,0,5,1', 'allies'), 'magic damage from humans/machines 10% less for 5 turns', [('guard_race', 10, 5)])

    def test_a_stance_that_counters_lasts(self):
        self.check(effect('119', '50,1,150,5,1'), '50% chance to counter physical hits for 5 turns', [('counter_physical', 50, 5)])

    def test_critical_hits(self):
        self.check(effect('1', '20,0,0,0,0,0,40', passive=True), 'ATK +20%, critical hits of normal attacks +40%', [('critical', 40, 0)])

    def test_ailments(self):
        self.check(effect('5', '1,2,3,4,5,6,7,8', 'allies'), 'cures all ailments')
        self.assertEqual(effect('5', '8,0,0,0,0,0,0,0', 'ally').facts, [('cure', 1, 0), ('cure_petrify', 1, 0)])
        self.check(effect('5', '1,2,3,4,5,6,0,0', 'ally'), 'cures poison, blind, sleep, silence, paralysis and confusion',
                   [('cure', 6, 0)] + [(f'cure_{n}', 1, 0) for n in ('poison', 'blind', 'sleep', 'silence', 'paralysis', 'confusion')])
        self.check(effect('6', '59,0,0,0,0,0,0,0,1', 'enemies'), 'inflicts poison 59%', [('inflict_poison', 59, 0)])
        self.check(effect('88', '30,3', 'enemy'), 'inflicts stop 30% for 3 turns', [('inflict_stop', 30, 3)])

    def test_dispel_tells_buffs_from_breaks(self):
        self.check(effect('59', 'none', 'enemy'), 'removes all buffs and breaks', [('dispel', 100, 0)])
        self.check(effect('59', '1,0', 'enemy'), 'removes all buffs', [('dispel', 100, 0)])
        self.assertIn(('cure_break', 4, 0), effect('59', '2,0', 'allies').facts)
        self.assertEqual(effect('59', '2,0', 'enemy').facts, [], 'taking breaks from an enemy helps nobody')
        self.assertEqual(effect('141', '27&28&29&30&31&32&33&34,0', 'enemy').text, 'removes resistance buffs of all elements')

    def test_healing_and_gauges(self):
        self.check(effect('2', '0,0,400,300,100', 'allies'), 'heals 400 HP + 300% of healing power', [('heal', (400, 300, 1), 0)])
        self.check(effect('8', '400,1,200,3', 'ally'), 'heals 66.67 HP + 133.33% of healing power each turn for 3 turns')
        self.assertEqual(effect('125', '500,500', 'ally').facts, [('gauge', 5, 0)])
        self.check(effect('32', '3,3', 'self'), 'fills the esper gauge by 3', [('esper_gauge', 3, 0)])

    def test_what_a_counter_does_says_when(self):
        link, = effect('49', '20,3,100001,0', passive=True).links
        self.assertEqual((link.how, link.note, link.changes['chance']), ('counter', 'when hit by physical damage', .2))
        self.assertEqual(effect('4', '0', 'ally').text, '', 'nobody is revived with nothing')

    def test_copied_buffs_go_to_allies(self):
        # Xon, Twist of Fate (910171): "Apply an enemy's boosts .. to all allies"
        self.check(effect('1005', '2,2,100,54;55', 'enemy'), 'copies the buffs of the target to all allies for 2 turns', [('share', 1, 2, 'allies')])
        self.assertEqual(effect('1005', '1,2,100,54;55').text, 'copies its own buffs to all other allies for 2 turns')

    def test_protection(self):
        self.check(effect('101', '30,1,1', 'allies'), 'damage taken -30% for 1 turn', [('mitigate', 30, 1)])
        self.assertEqual(effect('8', '1,100,0,0,5', passive=True).text, '5% chance to take physical damage for a female ally')
        self.assertEqual(effect('96', '1,0,50,50,50,100,3,1,0').facts, [(d, 50, 3, 'allies') for d in ('cover_physical', 'cover_magic', 'cover_all')])
        self.assertEqual(effect('8', '0,0,0,0,30', passive=True).facts, [('cover_physical', 30, 0, 'ally')])
        self.check(effect('54', '-2,3'), 'mirage: evades 2 physical attacks for 3 turns', [('mirage', 2, 3)])

    def test_lists_of_skills_without_a_length(self):
        out = effect('53', '2,503330,-1,100001,100002,1', passive=True)
        self.assertEqual((out.text, out.cast['skills']), ('casts Firaga and Holy 2 times in one turn', ['100001', '100002']))
        out = effect('100', '2,2,2,100001,100002,99999,4,1')
        self.assertEqual((out.text, [x.skill for x in out.links]), ('makes Firaga and Holy usable for 3 turns from the next one on', ['100001', '100002']))
        # The list can start at every place, its marks can be joined, and "9999" and the id of the skill itself are no part of it.
        for params, text in (('2,20440,9999,4,1', 'makes Ultima usable for 3 turns from the next one on'), ('2&2,100001&100002,9999,9999,1,912599', 'makes Firaga and Holy usable until knocked out'),
                             ('2,100001,1,4,1,3', 'makes Firaga usable (1 time) for 3 turns from the next one on')):
            self.assertEqual(effect('100', params).text, text)

    def test_a_limited_number_of_ailments(self):
        facts = dict((d, v) for d, v, _ in effect('34', '50,50,50,0,0,0,0,50,1,1', 'enemies').facts)
        self.assertEqual(facts, {'inflict_poison': 50, 'inflict_blind': 25, 'inflict_sleep': 12.5, 'inflict_petrify': 6.25}, 'one at most, tried in this order')

    def test_power_of_listed_skills(self):
        for params in ('100001,100002,0,0,150', '100001&100002,0,0,150'):
            out = effect('73', params, passive=True)
            self.assertEqual((out.text, out.boost), ('power of Firaga and Holy +150%', ('skills', 150, ['100001', '100002'], '')))
        self.assertEqual(effect('73', '0,2,0,20', passive=True).text, 'power of magic abilities +20%')
        self.assertEqual(effect('136', '100001,0,0,300,3,1').text, 'power of Firaga +300% for 3 turns')

    def test_traits_for_several_weapons(self):
        self.assertEqual(effect('75', '1,2,3,1,75,75', passive=True).text, 'physical and magic damage against beasts +75% with dagger or sword or great sword')
        self.assertEqual(effect('75', '12,7,100,0', passive=True).text, 'physical damage against dragons +100% with whip')
        self.assertEqual(effect('76', '1,2,3,50,0,0,0,0,0,0,0', passive=True).text, 'resistance fire +50% with dagger or sword or great sword')

    def test_a_command_that_casts_several_times(self):
        for passive in (False, True):
            out = effect('1006', '4,100001,100002', passive=passive)
            self.assertEqual((out.text, out.cast['times'], out.cast['turns']), ('casts Firaga and Holy 4 times in one turn', 4, 0))

    def test_a_multicast_of_abilities_means_the_listed_ones(self):
        for params, text in (('5,100001&100002,0,3', 'casts Firaga and Holy 3 times in one turn'), ('2&5,100002,0,3', 'casts black magic and Holy 3 times in one turn'),
                             ('5,0,0,3', 'casts its abilities 3 times in one turn'), ('5,0,100001&100002,3', 'casts its abilities (not Firaga or Holy) 3 times in one turn')):
            self.assertEqual(effect('102', params, passive=True).text, text)
            self.assertEqual(effect('168', f'{params},0,0,1').cast, effect('102', params, passive=True).cast | {'turns': 1})

    def test_the_blank_of_a_random_list_heals_nobody(self):
        out = effect('26', '0,0,100', 'allies')
        self.assertEqual((out.text, out.facts), ('', []))

    def test_traits_for_weapons_of_an_element(self):
        self.assertEqual(effect('10004', '1,2,3,0,0,60,0,0,0', passive=True).text, 'ATK +60% with a fire/ice/lightning weapon')
        self.assertEqual(effect('10004', '1,0,20,0,40,10,0', passive=True).text, 'MP +20%, DEF +10%, MAG +40% with a fire weapon')

    def test_dual_wield_of_some_weapons(self):
        out = effect('14', '1,12,13', passive=True)
        self.assertEqual((out.text, out.dual), ('dual wield: can hold two weapons (dagger or whip or throwing weapon)', ['1', '12', '13']))

    def test_combos(self):
        for params in ('2,100001,2,100002,2,20440', '2,2,2,300001,300002,100001,2,100002,2,20440'):
            links = effect('99', params).links
            self.assertEqual([(x.skill, x.how) for x in links], [('20440', 'now'), ('100002', 'combo')])
            self.assertTrue(links[1].note.endswith('Firaga') and links[1].changes['after'][-1] == '100001')
        self.assertEqual(effect('99', '2,2,2,100001,20440,100002,2,100002,2,100001').links[1].note, 'after Firaga, Ultima or Holy')

    def test_boosts_at_low_hp_end(self):
        self.assertEqual(effect('4', '3,100,9999,30,0,3', passive=True).text, 'MAG +100% when HP is below 30% for 3 turns')
        self.assertEqual(effect('4', '1,50,1,50,0,-1', passive=True).text, 'ATK +50% when HP is below 50% until knocked out, 1 time a battle')

    def test_a_boost_for_one_kind_of_weapon(self):
        self.assertEqual(effect('99', '2,100,8', passive=True).text, 'DEF +100% of equipment with one axe')
        self.assertEqual(effect('99', '1,200,' + '&'.join(str(i + 1) for i in range(16)), passive=True).text, 'ATK +200% of equipment with one weapon')

    def test_cooldowns(self):
        first = lambda params: effect('130', params).links[0].changes
        self.assertEqual(first('100001,1,2:2,1'), {'cd': 3, 'first': 0})
        self.assertEqual(first('100001,1,2:0,1'), {'cd': 3, 'first': 2})
        self.assertEqual(first('100001,1,3'), {'cd': 4, 'first': 0})
        self.assertEqual([first(f'100001,1,4,{x}')['first'] for x in ('0,1', '4,1', '4', '0')], [4, 0, 0, 4], 'rows in the older form')
        self.assertEqual(effect('130', '100001,1,6:1,1').links[0].note, 'every 7 turns, first on turn 6')

    def test_an_unknown_effect_is_told_apart_from_an_empty_one(self):
        self.assertIsNone(effect('987654', '1'))
        self.assertEqual(effect('3', '0,0,0,0,3,1', 'allies').text, '')


if __name__ == '__main__':
    unittest.main()

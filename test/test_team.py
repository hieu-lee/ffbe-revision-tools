"""What a unit is worth to a team: the rules of the fight on small teams, and the real units against real bosses."""
import json
import sys
import unittest
from math import exp, log
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import bosses  # noqa: E402
import test_score  # noqa: E402
import team  # noqa: E402
from kit import Kit  # noqa: E402
from score import Score  # noqa: E402
from team import Team, best_plan, power  # noqa: E402

NONE = dict.fromkeys(('poison', 'blind', 'sleep', 'silence', 'paralysis', 'confusion', 'disease', 'petrify'), 0)


def boss(**more):
    """One that hits one unit for 40,000 / DEF in a turn and all of them for 20,000 / SPR."""
    return {'race': 'beasts', 'hp': 100000, 'def': 100, 'spr': 100, 'actions': 2, 'others': 0, 'elements': {}, 'ailments': {**NONE, 'stop': 100}, 'stats': [0] * 4, 'inflicts': NONE, 'uses': {},
            'buffs': dict.fromkeys(('atk', 'def', 'mag', 'spr'), 0), 'mean': [0, 20000, 40000, 0], 'turns': [[0, 20000, 1, 40000, 0]] * 12, **more}


def unit(*skills, free=(), **more):
    return {'hp': 3000, 'mp': 100, 'regen': 0, 'def': 200, 'spr': 200, 'basic': 0, 'base': [.5] * 4, 'free': list(free), 'skills': list(skills), **more}


def skill(*effects, mp=0, uses=10, **hit):
    return {'n': 'Skill', 'mp': mp, 'uses': uses, 'turns': 1, 'fx': list(effects), **({'hit': {'d': 1000, 'p': 1, 'e': {}, 'f': [], **hit}} if hit else {})}


FIGHTER = unit(skill(d=1000))


def five(against=None, *others):
    """Five units that strike for 1,000 a turn each; some of them can be others, who use their first skill every turn."""
    members = [*others, *[FIGHTER] * (5 - len(others))]
    return Team(members, [{0: 10} if u['skills'] else {} for u in members], against or boss())


def gain(one, plan=None, team_=None, only=team.PARTS):
    """How many times as strong the team gets."""
    team_ = team_ or five()
    return exp(power(team_, team.Beside(team_, one), {0: 10} if plan is None else plan, only) - power(team_))


class Fight(unittest.TestCase):
    def test_a_break_counts_as_the_damage_formula_says(self):
        self.assertAlmostEqual(gain(unit(skill(['break_def', 30, 3, 'enemy'])), only=('support',)), 1 / .7, places=3)
        self.assertAlmostEqual(gain(unit(skill(['break_def', 30, 3, 'enemy'])), {0: 1}, only=('support',)), .7 + .3 / .7, places=3, msg='three turns of ten')
        self.assertAlmostEqual(gain(unit(skill(['break_spr', 30, 3, 'enemy'])), only=('support',)), 1, places=6, msg='nobody uses magic')
        self.assertAlmostEqual(gain(unit(skill(['break_def', 30, 3, 'enemy'])), team_=five(boss(stats=[0, 100, 0, 0])), only=('support',)), 1, places=6, msg='the boss is immune')

    def test_a_buff_raises_the_base_part_of_the_stat(self):
        self.assertAlmostEqual(gain(unit(skill(['buff_atk', 40, 3, 'allies'])), only=('support',)), 1.2 ** 2, places=3)
        self.assertAlmostEqual(gain(unit(skill(['buff_atk', 40, 3, 'ally'])), only=('support',)), 1 + (1.2 ** 2 - 1) / 3, places=3)

    def test_only_the_highest_of_equal_effects_counts(self):
        breaker = unit(skill(['break_def', 30, 3, 'enemy']))
        self.assertAlmostEqual(gain(breaker, team_=five(None, breaker), only=('support',)), 1, places=6)
        self.assertAlmostEqual(gain(unit(skill(['break_def', 45, 3, 'enemy'])), team_=five(None, breaker), only=('support',)), .7 / .55, places=3)

    def test_attacks_on_all_enemies_hit_those_beside_the_boss(self):
        one, every = (gain(unit(skill(d=1000, **more)), team_=five(boss(others=1))) for more in ({}, {'all': 1}))
        self.assertAlmostEqual((every - 1) / (one - 1), 2, places=3)

    def test_what_protects_only_the_unit_counts_for_the_hits_it_takes(self):
        steel = [['mitigate_physical', 75, 1, 'self'], ['mitigate_magic', 75, 1, 'self']]
        hard = boss(mean=[0, 20000, 120000, 0], turns=[[0, 20000, 1, 120000, 0]] * 12)
        alone, drawing = (gain(unit(skill(*steel), free=free), team_=five(hard)) for free in ((), [['provoke', 70, 'self', 1]]))
        everybody = gain(unit(skill(*[[d, v, n, 'allies'] for d, v, n, _ in steel])), team_=five(hard))
        self.assertTrue(1 < alone < drawing < everybody, (alone, drawing, everybody))

    def test_weak_units_fall_less_often_behind_a_cover(self):
        weak, tank = unit(skill(d=1000), hp=1200), unit(hp=6000)
        hard = boss(mean=[0, 0, 200000, 0], turns=[[0, 0, 1, 200000, 0]] * 12)
        self.assertGreater(gain({**tank, 'free': [['cover_physical', 50, 'ally', 1]]}, {}, five(hard, weak)), gain(tank, {}, five(hard, weak)) + .01)

    def test_what_a_unit_has_for_itself_adds_up(self):
        draws = lambda *traits: team.drawn(team.brought(team.pieces(unit(skill(['provoke', 40, 3, 'self']), free=[['provoke', v, 'self', 1] for v in traits]), boss()), {0: 10}))[0][1]
        self.assertAlmostEqual(draws(), .4 + .6 / 6)
        self.assertAlmostEqual(draws(20, 10), .7 + .3 / 6)
        light = boss(mean=[0, 120000, 0, 0], turns=[[0, 120000, 0, 0, 0]] * 12, uses={'light': 1})
        weak, plain, strong = (gain(unit(free=[['resist_light', v, 'self', 1]]), {}, five(light)) for v in (-50, 0, 50))
        self.assertTrue(weak < plain < strong)

    def test_a_cover_with_less_damage_is_better(self):
        hard = boss(mean=[0, 0, 200000, 0], turns=[[0, 0, 1, 200000, 0]] * 12)
        cover = [['cover_physical', 75, 'ally', 1]]
        self.assertGreater(gain(unit(free=[*cover, ['covered_physical', 50, 'self', 1]]), {}, five(hard)), gain(unit(free=cover), {}, five(hard)) + .01)

    def test_less_damage_counts_only_for_the_turns_of_the_cover(self):
        guard = unit(skill(['cover_physical', 100, 4, 'allies'], ['covered_physical', 80, 4, 'self'], ['cover_magic', 100, 2, 'allies'], ['covered_magic', 80, 2, 'self']))
        true, felt = team.drawn(team.brought(team.pieces(guard, boss()), {0: 1}))
        for kind, share in ((0, .4), (1, .2)):
            self.assertAlmostEqual(true[kind], 1 / 6 + 5 / 6 * share)
            self.assertAlmostEqual(felt[kind], 1 / 6 + 5 / 6 * share * .2, msg='a fifth of the damage')

    def test_a_stop_lasts_as_long_as_it_says(self):
        weak = boss(ailments={**NONE, 'stop': 0})
        stop, paralysis = (gain(unit(skill([d, 100, n, 'enemy'])), {0: 1}, five(weak)) for d, n in (('inflict_stop', 2), ('inflict_paralysis', 0)))
        self.assertAlmostEqual(stop, paralysis, places=9, msg='two turns are lost')
        self.assertGreater(stop, 1)

    def test_a_dispel_takes_the_buffs_of_the_boss_away(self):
        proud = boss(buffs={'atk': 0, 'def': 100, 'mag': 0, 'spr': 100})
        once, often = (gain(unit(skill(['dispel', 1, 0, 'enemy'])), {0: n}, five(proud), ('control',)) for n in (1, 4))
        self.assertAlmostEqual(once, 2 / 1.7, places=3, msg='three turns of ten')
        self.assertAlmostEqual(often, 2, places=3)

    def test_a_gauge_that_is_given_away_was_filled_before(self):
        three, ten = (gain(unit(skill(['entrust', 1, 0, 'other ally'])), {0: n}) for n in (3, 10))
        self.assertTrue(1 < three)
        self.assertAlmostEqual(three, ten, places=9)

    def test_stronger_limit_bursts_help_the_team(self):
        one, every = (gain(unit(skill(['amp_burst', 50, 3, target]))) for target in ('ally', 'allies'))
        self.assertTrue(1 < one < every, (one, every))

    def test_healing_helps_as_long_as_something_is_missing(self):
        hard = boss(mean=[0, 80000, 0, 0], turns=[[0, 80000, 0, 0, 0]] * 12)
        heals = [gain(unit(skill(['heal', v, 0, 'allies'])), {0: n}, five(hard)) for v, n in ((500, 2), (1000, 2), (1000, 4), (1000, 8))]
        self.assertTrue(1 < heals[0] < heals[1] < heals[2], heals)
        self.assertAlmostEqual(heals[3], heals[2], delta=.02, msg='nobody can get more than the boss took')

    def test_one_great_heal_after_a_bad_turn_is_better_than_small_ones(self):
        bad = boss(mean=[0, 110000, 0, 0], turns=[[0, 2000, 0, 0, 0]] * 9 + [[0, 440000, 0, 0, 0]] * 3)
        big = {**FIGHTER, 'hp': 6000}
        great, small = (gain(unit(skill(['heal', v, 0, 'allies'])), {0: n}, five(bad, big, big, big, big, big)) for v, n in ((1600, 2), (320, 10)))
        self.assertGreater(great, small)

    def test_raising_saves_the_turn_of_an_item(self):
        deadly = boss(mean=[0, 0, 400000, 0], turns=[[0, 0, 1, 400000, 0]] * 12)
        raises = [gain(unit(skill(['raise', v, 0, 'ally'])), {0: 3}, five(deadly)) for v in (30, 80)]
        self.assertTrue(1 < raises[0] < raises[1], raises)
        self.assertAlmostEqual(gain(unit(skill(['raise', 80, 0, 'ally'])), {0: 3}), 1, places=3, msg='nobody falls')

    def test_cures_and_wards_give_turns_back(self):
        nasty = five(boss(inflicts={**NONE, 'paralysis': 1}))
        cure, ward = (gain(unit(skill(e)), team_=nasty) for e in (['cure_paralysis', 1, 0, 'allies'], ['ward_paralysis', 100, 3, 'allies']))
        self.assertTrue(1.1 < cure < ward, (cure, ward))
        self.assertAlmostEqual(gain(unit(skill(['cure_blind', 1, 0, 'allies'])), team_=nasty), 1, places=6)


    def test_what_is_used_up_does_not_grow_with_its_turns(self):
        hard, deadly = boss(mean=[0, 80000, 0, 0], turns=[[0, 80000, 0, 0, 0]] * 12), boss(mean=[0, 0, 400000, 0], turns=[[0, 0, 1, 400000, 0]] * 12)
        for d, v, target, fight in (('barrier', 1000, 'allies', hard), ('barrier', 1000, 'ally', hard), ('mirage', 1, 'self', deadly), ('reraise', 50, 'self', deadly)):
            short, long = (gain(unit(skill([d, v, n, target])), {0: 2}, five(fight)) for n in (1, 5))
            self.assertAlmostEqual(short, long, places=9, msg=d)
            self.assertGreater(short, 1.001, d)

    def test_magic_cover_and_single_bars_help(self):
        magic = boss(mean=[0, 0, 0, 200000], turns=[[0, 0, 1, 0, 200000]] * 12, uses={'fire': 1})
        weak, tank = unit(skill(d=1000), hp=1200), unit(hp=6000)
        self.assertGreater(gain({**tank, 'free': [['cover_magic', 50, 'ally', 1]]}, {}, five(magic, weak)), gain(tank, {}, five(magic, weak)) + .01)
        nobody, one, itself, every = (gain(unit(skill(*([['resist_fire', 50, 3, x]] if x else []))), team_=five(magic)) for x in ('', 'ally', 'self', 'allies'))
        self.assertTrue(nobody < one < every and nobody < itself < every, (nobody, one, itself, every))

    def test_what_helps_one_or_all_allies_counts_for_them(self):
        hard = boss(mean=[0, 20000, 120000, 0], turns=[[0, 20000, 1, 120000, 0]] * 12)
        for d, v in (('mirage', 1), ('mitigate', 30), ('mitigate_physical', 30), ('buff_def', 50)):
            one, every = (gain(unit(skill([d, v, 3, target])), {0: 4}, five(hard)) for target in ('ally', 'allies'))
            self.assertTrue(1 < one < every, (d, one, every))

    def test_a_reraise_of_its_own_brings_back_only_the_unit(self):
        deadly = boss(mean=[0, 0, 400000, 0], turns=[[0, 0, 1, 400000, 0]] * 12)
        itself, ally = (gain(unit(skill(['reraise', 80, 3, target])), {0: 5}, five(deadly)) for target in ('self', 'ally'))
        self.assertTrue(1 < itself < ally, (itself, ally))

    def test_only_one_refresh_and_one_regen_stand_at_a_time(self):
        for d, v in (('refresh', 30), ('regen', 300)):
            two, ten = (gain(unit(skill([d, v, 5, 'allies'])), {0: n}, five(boss(mean=[0, 80000, 0, 0]))) for n in (2, 10))
            self.assertAlmostEqual(two, ten, places=9, msg=d)

    def test_an_attack_of_several_elements_meets_the_mean_of_the_resistances(self):
        wall = boss(elements={'fire': 50, 'earth': 100})
        d = lambda elements: team.damage(team.blows(unit(skill(d=1000, e=elements)), wall), {0: 10})[0]
        self.assertAlmostEqual(d({'fire': .5, 'earth': .5}), 250)
        self.assertAlmostEqual(d({'fire': 1}), 500)

    def test_imperil_is_taken_from_the_resistance(self):
        fire = unit(skill(['imperil_fire', 50, 3, 'enemy'], d=1000, e={'fire': 1}), basic=0)
        for resists, times in ((0, 1.5), (50, 2)):
            alone = Team([fire] * 5, [{0: 10}] * 5, boss(elements={'fire': resists}))
            bare = Team([unit(skill(d=1000, e={'fire': 1}))] * 5, [{0: 10}] * 5, boss(elements={'fire': resists}))
            self.assertAlmostEqual(exp(power(alone) - power(bare)), times, places=3)

    def test_a_buff_of_the_own_attack_is_damage(self):
        proud = unit(skill(['buff_atk', 100, 3, 'self'], d=1000))
        self.assertAlmostEqual(gain(proud, only=('support',)), 1, places=9)
        plain = unit(skill(d=1000))
        self.assertAlmostEqual((gain(proud, only=('damage',)) - 1) / (gain(plain, only=('damage',)) - 1), 1.5 ** 2, places=3)


def kit_of(game):
    score = Score(Kit(game.tables, game.tables.units['100000105']))
    score.dimensions()  # finds the resistances too
    return team.kit(score, game.tables)


class Kits(unittest.TestCase):
    """What units.py keeps for the calculation, from rows of the tables."""

    def kit(self, abilities, magic=None, **unit_):
        game = test_score.Game(abilities, magic, **unit_)
        return kit_of(game)

    def test_the_chance_of_a_counter_counts_once(self):
        free = self.kit({'100': test_score.skill('49', '20,3,100101', passive=True), '100101': test_score.skill('24', '-40,0,0,0,3,1')})['free']
        self.assertEqual([x for x in free if x[0] == 'break_atk'], [['break_atk', 40, 'enemy', .488]], 'it stands for three turns, tried each turn')

    def test_an_attack_has_the_damage_that_the_unit_page_tells(self):
        game = test_score.Game({'100': test_score.skill('1', '0,0,0,0,0,0,200,0', cls='1')}, unit={test_score.t.BURST: '0'})
        self.assertEqual(kit_of(game)['skills'][0]['hit']['d'], game.dims()['physical']['v'])

    def test_elements_share_an_attack(self):
        kit = self.kit({'100': test_score.skill('1', '0,0,0,0,0,0,200,0', cls='1', elements='1,0,0,0,0,1,0,0')})
        self.assertEqual(kit['skills'][0]['hit']['e'], {'fire': .5, 'earth': .5})

    def test_what_is_there_at_the_start_is_used_once(self):
        free = self.kit({'100': test_score.skill('35', '30090', passive=True)}, {'30090': test_score.skill('54', '1,1,99', '3', school='1')})['free']
        self.assertEqual([x for x in free if x[0] == 'mirage'], [['mirage', 1, 'self', .1]])

    def test_a_start_of_three_turns_is_three_of_ten(self):
        free = self.kit({'100': test_score.skill('35', '30090', passive=True)}, {'30090': test_score.skill('3', '0,20,0,0,3,1', '3', school='1')})['free']
        self.assertEqual([x for x in free if x[0] == 'buff_def'], [['buff_def', 20, 'self', .3]])

    def test_a_skill_that_another_one_gives_takes_its_turn_too(self):
        game = test_score.Game({'100': test_score.skill('100', '2,100101,99999,1,1', '3', mp=5), '100101': test_score.skill('1', '0,0,0,0,0,0,900,0', cls='1')}, unit={test_score.t.BURST: '0'})
        game.tables.learned['100000103'][0][test_score.t.NEW_ABILITIES] = '100'
        skills = kit_of(game)['skills']
        self.assertEqual([(s['turns'], s['mp'], s['uses']) for s in skills if s['n'] == 'Skill 100101'], [(2, 5, 5)])

    def test_a_skill_that_grows_is_used_from_the_first_turn_on(self):
        skills = self.kit({'100': test_score.skill('72', '0,0,0,200,200,10', cls='2', school='')})['skills']
        self.assertEqual([(s['uses'], s['hit']['grow'][1]) for s in skills if 'grow' in s.get('hit', {})], [(10, 9)])

    def test_two_casts_in_one_turn_keep_the_effects(self):
        bolt = test_score.skill('15@33', '0,0,0,0,0,100,0@-30,0,0,0,0,0,0,0,1,3', '1@1', '1@1', mp=5, cls='2', school='2')
        skills = self.kit({'200': test_score.skill('52', '1,2,200', passive=True)}, {'300': bolt})['skills']
        self.assertEqual([(s['n'], s['mp'], [e[0] for e in s['fx']]) for s in skills if s['mp']], [('Spell 300', 5, ['imperil_fire']), ('Spell 300 x2', 10, ['imperil_fire'])])


    def test_two_spells_in_one_turn_also_heal_and_protect(self):
        cure = test_score.skill('2', '0,0,100,100,1', '2', '1', mp=3, school='1')
        turns = lambda way: [s['turns'] for s in self.kit({'200': way}, {'300': cure})['skills'] if s['n'] == 'Spell 300']
        self.assertEqual((turns(test_score.skill('52', '2,2,200', passive=True)), turns(test_score.skill('52', '2,2,200', '3')), turns(test_score.skill('13', '1,0,0', passive=True))), ([.5], [.5], [1]))

    def test_who_sings_cannot_act_meanwhile(self):
        sung, plain = ({s['n']: (s['turns'], s['uses']) for s in self.kit({'100': test_score.skill(kind, '40,0,0,0,3,1', '3', '2')})['skills']} for kind in ('58', '3'))
        self.assertEqual(([*sung.values()][-1], [*plain.values()][-1]), ((3, 4), (1, 10)))

    def test_a_skill_without_its_own_moves_hits_like_the_normal_attack(self):
        attack = test_score.skill('1', '0,0,0,0,0,0,200,0', cls='1')
        frames = lambda row, **unit_: self.kit({'100': {**row, test_score.t.FRAMES: ''}}, unit=unit_)['skills'][0]['hit']['f']
        normal = {test_score.t.FRAMES: '15:60:3:2-36:40:3:2'}
        self.assertEqual((frames(attack, **normal), frames(attack)), ([15, 36], []))
        self.assertEqual(frames(test_score.skill('42', '0,0,3,3,80,0', '1', '3', cls='1'), **normal), [15, 36, 76, 97, 137, 158], 'three attacks')
        self.assertEqual(frames(test_score.skill('139', '0,1,100,0,3,0', cls='1'), **normal), [], 'damage of later turns does not chain')

    def test_normal_attacks_that_hit_more_often_are_stronger(self):
        some = {'100': test_score.skill('1', '0,0,0,0,0,0,200,0', cls='1')}
        self.assertAlmostEqual(self.kit({**some, '200': test_score.skill('44', '2', passive=True)})['basic'] / self.kit(some)['basic'], 2, places=2)

    def test_own_resistances_and_less_damage_for_covered_hits_are_kept(self):
        wall = test_score.skill('8', '0,0,50,50,75,1,0', passive=True)
        free = self.kit({'100': wall}, unit={test_score.t.RES_ELEMENT: '0,0,0,0,0,0,-50,50'})['free']
        self.assertEqual({(d, v, who) for d, v, who, _ in free}, {('cover_physical', 75, 'ally'), ('covered_physical', 50, 'self'), ('resist_light', -50, 'self'), ('resist_dark', 50, 'self'), ('ward_poison', 100, 'self')})


class Chains(unittest.TestCase):
    def test_a_chain_meets_the_resistances_and_the_race_too(self):
        fire = unit(skill(d=1000, e={'fire': 1}, f=[10, 20, 30]), free=[['slayer_beasts', 50, 'self', 1]])
        chained = lambda fire_, race: five(boss(elements={'fire': fire_}, race=race)).chained(fire, fire['skills'][0])
        lifts = chained(100, 'humans')  # the others: also hits without damage make a chain
        self.assertAlmostEqual(chained(50, 'humans') - lifts, (chained(0, 'humans') - lifts) / 2)
        self.assertAlmostEqual(chained(0, 'beasts') - lifts, (chained(0, 'humans') - lifts) * 1.5)

    def test_hits_of_two_units_build_the_bonus(self):
        none = frozenset()
        self.assertEqual(team.pair((10,), (10,), 0, 1, 1)[:2], (0, .4), 'on the same frame: 10% and 30%')
        self.assertEqual(team.pair((10,), (10,), 1, 1, 1)[1], .6, 'and 20% for the same element')
        kunai = (42, 50, 58, 66, 74, 82)
        self.assertEqual(team.pair(kunai, kunai, 0, 1, 1)[2], 2.9)
        self.assertEqual(team.pair(kunai + tuple(range(90, 200, 8)), kunai + tuple(range(90, 200, 8)), 0, 1, 1)[2], 3, 'not more than 300%')

    def test_hits_of_one_unit_keep_the_bonus_but_do_not_raise_it(self):
        self.assertEqual([round(x, 9) for x in team.pair((10,), (10, 20, 30), 0, 0, 1)], [0, .4, .4])
        self.assertEqual(team.pair((10,), (10, 40), 0, 0, 1)[1], .2, 'a gap of more than 20 frames ends the chain')
        self.assertEqual(team.at_the_end((0, 3, 6)), 1)
        self.assertEqual(team.at_the_end((0, 3, 6, 46, 49, 52)), .5, 'the second round of two weapons comes too late')

    def test_the_third_strikes_at_the_end_of_the_chain(self):
        kunai, one = ((42, 50, 58, 66, 74, 82), frozenset(), 1000), ((40,), frozenset(), 3000)
        self.assertGreater(team.link(kunai, kunai, [one])[0] - team.link(kunai, kunai, [])[0], 2.9 * 3000)
        finisher, chains = unit(skill(d=3000, f=[40])), unit(skill(d=1000, f=[42, 50, 58, 66, 74, 82]))
        alone, behind = (five(None, *some).chained(finisher, finisher['skills'][0]) for some in ((), (chains, chains)))
        self.assertGreater(behind, alone + 2 * 3000)

    def test_a_unit_makes_the_chain_with_whom_it_fits_best(self):
        odd, fits = (unit(skill(d=1000, f=f)) for f in ([10, 90], [42, 50, 58, 66]))
        new = unit(skill(d=1000, f=[42, 50, 58, 66]))
        group = five(None, fits)
        makes, _ = team.link(((42, 50, 58, 66), frozenset(), 1000), group.strikes[0], group.strikes[1:])
        self.assertAlmostEqual(group.chained(new, new['skills'][0]), makes - group.chain)
        self.assertGreater(makes - group.chain, five(None, odd).chained(new, new['skills'][0]))


class Plans(unittest.TestCase):
    def test_mp_turns_and_uses_limit_the_plan(self):
        strong, weak = skill(mp=30, d=5000), skill(d=1000)
        self.assertEqual(best_plan(five(), unit(strong, weak))[0], {0: 3, 1: 7}, '100 MP')
        self.assertEqual(best_plan(five(), unit({**strong, 'mp': 0, 'uses': 2}, weak))[0], {0: 2, 1: 8})

    def test_a_break_is_renewed_when_it_runs_out_and_not_more_often(self):
        plan = best_plan(five(), unit(skill(['break_def', 50, 5, 'enemy']), skill(d=1000)))[0]
        self.assertEqual(plan, {0: 2, 1: 8})

    def test_teams_are_dealt_evenly_with_one_healer(self):
        healers, others = ['a', 'b'], list('cdefghijkl')
        teams = team.deal(healers, others, 20, 1)
        self.assertTrue(all(x[0] in healers and len(set(x)) == 6 and not set(x[1:]) & set(healers) for x in teams))
        self.assertEqual({sum(i in x for x in teams) for i in others}, {10})

    def test_units_prepare_for_the_danger_of_the_bosses(self):
        shell = skill(['mitigate', 40, 3, 'allies'], mp=10)
        units = {**{f'f{n}': {**FIGHTER, 'skills': [skill(d=1000 + 10 * n)]} for n in range(6)}, 'guard': unit(skill(d=1000), shell), 'healer': unit(skill(['heal', 800, 0, 'allies']), healer=True)}
        weak = [boss(mean=[0, 1000, 2000, 0], turns=[[0, 1000, 1, 2000, 0]] * 12)]  # it gets stronger until a middle team just stands
        plans = team.settle(units, weak, ['healer'], [i for i in units if i != 'healer'])
        self.assertTrue(5 < weak[0]['strength'] < 40, weak[0]['strength'])
        self.assertGreater(plans['guard'].get(1, 0), 0, 'the guard protects the team')

    def test_a_boss_that_hits_one_unit_hard_is_as_strong_as_two_falls(self):
        units = {f'f{n}': {**FIGHTER, 'hp': 1500} for n in range(6)} | {'healer': unit(skill(['heal', 3000, 0, 'allies']), hp=1500, healer=True)}
        hard = boss(mean=[0, 0, 40000, 0], turns=[[0, 0, 1, 40000, 0]] * 12)
        plans, tries = {i: {0: 10} for i in units}, [['healer', 'f0', 'f1', 'f2', 'f3']]
        group = Team([units[i] for i in tries[0]], [plans[i] for i in tries[0]], hard)
        hard['strength'] = strength = team.stands_just(units, plans, tries, hard)
        _, falls, lasts = team.stands(group, {})
        self.assertAlmostEqual(falls, team.FALLS, delta=.05)
        self.assertGreater(lasts, 1, 'the HP of the team would last')
        hard['strength'] = strength + .1
        self.assertGreater(team.stands(group, {})[1], team.FALLS)

    def test_skills_with_one_name_are_told_together(self):
        twins = unit(skill(d=3000) | {'uses': 2}, skill(d=2000) | {'uses': 3}, skill(d=1000) | {'n': 'Other'})
        units = {**{f'f{n}': FIGHTER for n in range(6)}, 'twins': twins}
        (does,) = [does for i, _, _, does in team.fight(units, {i: {0: 10} if i != 'twins' else {0: 2} for i in units}, [], ([f'f{n}' for n in range(6)], boss())) if i == 'twins']
        self.assertEqual(does, {'Skill': 5, 'Other': 5})

    def test_the_parts_make_the_whole(self):
        units = {str(i): unit(skill(d=800 + 100 * i, f=[40 + i])) for i in range(6)} | {'b': unit(skill(['break_def', 40, 3, 'enemy'], ['break_atk', 40, 3, 'enemy'], d=500)), 'h': unit(skill(['heal', 900, 0, 'allies']), skill(d=300), healer=1)}
        units = {i: [{**u, 'held': '', 'materia': []}] for i, u in units.items()}
        found = team.worth(units, [boss(), boss(race='demons')], teams=6)
        self.assertEqual(found, team.worth(units, [boss(), boss(race='demons')], teams=6), 'the same each time')
        for i, x in found.items():
            self.assertAlmostEqual(sum(x['parts']), x['v'], delta=.1 * abs(x['v']) + .02, msg=i)
        strongest = lambda i: team.PARTS[max(range(5), key=found[i]['parts'].__getitem__)]
        self.assertEqual((strongest('5'), strongest('h')), ('damage', 'healing'))
        self.assertTrue(found['b']['parts'][1] > .2 and found['b']['parts'][2] > .1, found['b'])
        self.assertEqual(team.percent(log(2.3)), 130)

    def test_the_build_that_helps_most_is_taken(self):
        build = lambda d, held: {**unit(skill(d=d, f=[40])), 'held': held, 'materia': [held]}
        units = {str(i): [build(800 + 100 * i, 'plain')] for i in range(6)} | {'h': [unit(skill(['heal', 900, 0, 'allies']), healer=1, held='staff', materia=[])]}
        units['5'] = [build(500, 'weak'), build(2500, 'strong'), build(2000, 'nearly')]
        found = team.worth(units, [boss()], teams=6)
        self.assertEqual((found['5']['build'], [x[1:] for x in found['5']['others']], found['0']['build'], found['0']['others']), (['strong', 'strong'], [['nearly', 'nearly'], ['weak', 'weak']], ['plain', 'plain'], []))
        self.assertTrue(0 < found['5']['others'][0][0] < found['5']['others'][1][0] < 50)
        self.assertEqual(found['5']['v'], team.worth(units | {'5': [build(2500, 'strong')]}, [boss()], teams=6)['5']['v'])

    def test_a_build_that_is_dropped_early_is_compared_with_the_best_one_of_the_end(self):
        rounds = [{0: 1, 1: .97, 2: .8}] * team.TRIALS[0] + [{0: 1, 1: 1.3}] * team.TRIALS[1]
        with mock.patch('team.try_builds', side_effect=[{'a': x} for x in rounds]):
            found = team.best_builds({'a': ['x', 'y', 'z'], 'b': ['x']}, [], {}, [], list(range(106)), map)
        self.assertEqual((list(found['a']), found['b']), ([1, 2, 0], {0: 0}))
        self.assertAlmostEqual(found['a'][2], .8 - .97)
        self.assertAlmostEqual(found['a'][0], -(.3 * 12 - .03 * 6) / 18)


class Real(unittest.TestCase):
    def setUp(self):
        self.kits, self.bosses = (json.loads((ROOT / f'data/{x}.json').read_text(encoding='utf8')) for x in ('kits', 'bosses'))

    def test_full_break_is_the_same_for_vaan_and_the_warrior_of_light(self):
        vaan, light = (next(s for s in self.kits[i]['5'][0]['skills'] if s['n'] == 'Full Break') for i in ('21200010', '20100010'))
        self.assertEqual((vaan['fx'], vaan['mp']), ([[f'break_{s}', 30, 3, 'enemy'] for s in ('atk', 'def', 'mag', 'spr')], 14))
        self.assertEqual((light['fx'], light['mp']), (vaan['fx'], 14))

    def test_a_kit_has_the_numbers_of_the_unit_page(self):
        cloud, page = self.kits['20300080']['5'], json.loads((ROOT / 'docs/data/units/20300080.json').read_text(encoding='utf8'))
        form = next(f for f in page['forms'] if f['s'] == 5)
        self.assertEqual((page['n'], form['slots'], {*map(len, (b['materia'] for b in cloud))}, cloud[0]['hp']), ('Cloud of Darkness', 0, {0}, form['dims']['stat_hp']['v']))

    def test_xiao_breaks_rocks_with_both_of_two_weapons(self):
        one, two = ([(b, next(s['hit'] for s in b['skills'] if s['n'] == 'Rockbreaker')) for b in self.kits['10000400']['5'] if b['held'].startswith(x)][0] for x in ('one weapon', 'two weapons'))
        self.assertEqual((len(one[1]['f']), len(two[1]['f'])), (3, 6))
        self.assertIn('Kaiser Knuckles', two[0]['held'], 'her own reward')

    def test_the_bosses_are_whole(self):
        self.assertEqual(len(self.bosses), 53)
        for b in self.bosses:
            self.assertTrue(b['hp'] >= 38000 and len(b['turns']) == 12 and sum(b['mean']) > 0 and 0 <= sum(b['uses'].values()) <= 1.05, b['n'])


class Minds(unittest.TestCase):
    def test_a_buff_of_a_boss_stands_once(self):
        made = self.profile(test_score.skill('3', '50,0,0,0,5,1', '3', '1'), 'actbetween:2@skill:1')
        self.assertEqual(made['buffs'], {'atk': 50, 'def': 0, 'mag': 0, 'spr': 0}, 'five turns, every second turn')

    def test_a_boss_can_ignore_defence(self):
        plain, sharp = (self.profile(test_score.skill('21', f'0,0,100,{x}', '1', '1', cls='1'), 'skill:1')['mean'][2] for x in (0, -50))
        self.assertAlmostEqual(sharp / plain, 2, places=3)

    def profile(self, skill, when):
        row = {bosses.ATK: '100', bosses.MAG: '100', bosses.DEF: '100', bosses.SPR: '100', bosses.HP: '50000', bosses.LEVEL: '30', bosses.RACE: '1', bosses.ACTIONS: '1,1',
               bosses.ELEMENTS: ','.join('0' * 8), bosses.AILMENTS: ','.join('0' * 8), bosses.BREAKS: ','.join('0' * 5)}
        rule = {'B2FW5Qjq': f'0:non:non:non@#{when}', 'z5hB3P01': 'skill@', 'ixDq7yJ8': '100.00'}
        return bosses.profile('X', row, 50000, [rule], ['1'], {'1': skill})

    def test_a_rule_can_end_the_turn(self):
        rule = {'B2FW5Qjq': '0:non:non:non@#act:1@', 'z5hB3P01': 'turn_end@', 'ixDq7yJ8': '100.00'}
        self.assertEqual(bosses.acts([rule], [], {bosses.ACTIONS: '3,3'})[:2], [[], ['attack'] * 3])

    def test_a_boss_acts_by_its_rules(self):
        rule = lambda terms, does='skill@', chance='100.00': {'B2FW5Qjq': f'0:non:non:non@#{terms}@', 'z5hB3P01': does, 'ixDq7yJ8': chance}
        rules = [rule('hp_pr_under:50@flg_off:11@skill:1', 'skill@11,1'), rule('act:1@skill:2'), rule('non:0', 'attack@')]
        turns = bosses.acts(rules, ['100', '200'], {bosses.ACTIONS: '2,2'})
        self.assertEqual(turns[:10], [['200', '200']] + [['attack', 'attack']] * 4 + [['100', 'attack']] * 5, 'the first skill once a turn below half of its HP')


if __name__ == '__main__':
    unittest.main()

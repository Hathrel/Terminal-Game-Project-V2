"""Verify the playable world, persistence, and terminal loop."""

import json
import unittest
import random
from pathlib import Path
from unittest.mock import patch

from combat import ActionEvent, AttackEvent, CombatAction, CombatResult, DefenseReaction
from equipment.armor import Chest, Feet, Hands, Helmet, Legs, ShieldArm, Shoulders
from equipment.materials import Bronze, Iron, Steel, Wood
from equipment.weapons import Dagger, Fists, Knife, Spear
from game import ActivityType, ChallengeResponse, ChallengeService, GameState, Observation, WorldActivity, load_game, save_game
from game.catalog import ARMOR_TYPES, WEAPON_TYPES, create_catalog, create_market_stock, equipment_tier
from game.narration import WorldNarrator
from game.player_actions import equip_item
from game.bouts import BettingOdds
from game.terminal import TerminalGame
from personalities import PROFILES
from utils import Stat_Enum, WeaponSlot
from world import TimeKeeping
from world.scenes import Direction

class GameStateTests(unittest.TestCase):
    def setUp(self):
        self.game = GameState.new("Test Player")

    def test_world_rooms_include_horizontal_and_vertical_routes(self):
        stable = self.game.rooms["stable"]
        gate = self.game.rooms["arena_gate"]

        self.assertIs(stable.north, gate)
        self.assertIs(stable.east, self.game.rooms["market"])
        self.assertIs(stable.west, self.game.rooms["training"])
        self.assertIs(gate.up, self.game.rooms["gallery"])

    def test_new_world_begins_with_eight_active_gladiators(self):
        self.assertEqual(len(self.game.active_gladiators), 8)

    def test_personality_registry_and_individual_build_plans_are_broad(self):
        self.assertGreaterEqual(len(PROFILES), 12)
        self.assertTrue(all(
            set(fighter.development_priorities)
            == {"strength", "dexterity", "agility", "fortitude", "luck"}
            for fighter in self.game.opponents
        ))

    def test_new_gladiators_begin_with_wooden_knives(self):
        self.assertTrue(all(
            isinstance(fighter.inventory.main_weapon, Knife)
            and isinstance(fighter.inventory.main_weapon.material, Wood)
            and isinstance(fighter.inventory.off_hand_weapon, Fists)
            for fighter in self.game.active_gladiators
        ))

    def test_catalog_contains_spears_and_complete_armor_material_sets(self):
        catalog = create_catalog()

        self.assertTrue(any(isinstance(item, Spear) for item in catalog))
        for armor_type, _ in ARMOR_TYPES:
            materials = {
                type(item.material)
                for item in catalog
                if isinstance(item, armor_type)
            }
            self.assertTrue({Bronze, Iron}.issubset(materials))
        for weapon_type, _ in WEAPON_TYPES:
            self.assertTrue(any(isinstance(item, weapon_type) for item in catalog))

    def test_random_market_stock_guarantees_a_spear_and_entry_weapon(self):
        stock = create_market_stock(create_catalog(), randomizer=random.Random(71))

        self.assertEqual(len(stock), 32)
        self.assertEqual(len({item.id for item in stock}), 32)
        self.assertEqual(len({(type(item), type(item.material)) for item in stock}), 15)
        self.assertTrue(all(equipment_tier(item) == 0 for item in stock))
        self.assertTrue(any(isinstance(item, Spear) for item in stock))
        self.assertTrue(any(
            hasattr(item, "attack") and isinstance(item.material, Wood)
            for item in stock
        ))

    def test_market_quality_tracks_stable_level_with_a_rare_two_tier_find(self):
        catalog = create_catalog()
        randomizer = random.Random(22)
        with patch.object(randomizer, "random", return_value=0.0):
            early_stock = create_market_stock(
                catalog,
                randomizer=randomizer,
                stable_level=1
            )
        mature_stock = create_market_stock(
            catalog,
            randomizer=random.Random(23),
            stable_level=8
        )

        self.assertEqual(sum(equipment_tier(item) == 2 for item in early_stock), 1)
        self.assertFalse(any(equipment_tier(item) in (1, 3) for item in early_stock))
        self.assertTrue(any(equipment_tier(item) == 3 for item in mature_stock))

    def test_bout_economy_scales_with_stable_and_rewards_close_pairings(self):
        first, second = self.game.active_gladiators[:2]
        early_reward, _, early_close_bonus = self.game.bout_rewards(
            first,
            second,
            "knockout"
        )
        early_purse = self.game.streak_purse_growth()
        for fighter in self.game.active_gladiators:
            fighter.progression.restore(8, 0, 0)
        mature_reward, _, mature_close_bonus = self.game.bout_rewards(
            first,
            second,
            "knockout"
        )
        mature_purse = self.game.streak_purse_growth()
        second.progression.restore(15, 0, 0)
        _, _, mismatch_bonus = self.game.bout_rewards(first, second, "knockout")

        self.assertGreater(mature_reward, early_reward)
        self.assertGreater(mature_purse, early_purse)
        self.assertGreater(mature_close_bonus, mismatch_bonus)

    def test_age_curve_has_a_prime_and_accelerating_late_decline(self):
        fighter = self.game.player
        expected = {
            18: -1,
            20: 0,
            25: 1,
            37: 0,
            42: -1,
            47: -2,
            52: -3,
            57: -5,
            62: -7,
            67: -10,
            72: -14
        }

        for age, modifier in expected.items():
            fighter.age = age
            self.assertEqual(fighter.physical_age_modifier, modifier)

    def test_year_allows_eighty_world_turns_for_the_finite_arena(self):
        TimeKeeping.reset()

        TimeKeeping.advance_time(79)
        self.assertEqual(TimeKeeping.year(), 83)
        TimeKeeping.advance_time()

        self.assertEqual(TimeKeeping.year(), 84)

    def test_absolute_world_turn_stays_monotonic_at_longer_season_boundary(self):
        TimeKeeping.restore(83, 0, TimeKeeping.SEASON_LENGTH)
        before = self.game._world_turn_number()

        TimeKeeping.advance_time()

        self.assertEqual(self.game._world_turn_number(), before + 1)

    def test_npc_can_refuse_retirement_and_die_of_old_age_on_birthday(self):
        fighter = self.game.opponents[0]
        fighter.age = 64
        TimeKeeping.restore(83, 3, TimeKeeping.SEASON_LENGTH)

        with patch.object(self.game, "_try_npc_challenge", return_value=set()), \
             patch.object(self.game, "_run_npc_routines"), \
             patch.object(self.game, "_consider_npc_retirement"), \
             patch("game.game_state.randint", side_effect=[100, 1]):
            self.game.advance_time()

        self.assertEqual(fighter.age, 65)
        self.assertFalse(fighter.alive)
        self.assertFalse(fighter.retired)
        self.assertIsNone(self.game.locations.location_of(fighter))
        self.assertIn("died of old age", self.game.events.history(fighter.name)[-1].message)

    def test_newcomers_remain_possible_above_the_preferred_population(self):
        self.game.add_new_gladiator()
        before = len(self.game.active_gladiators)

        with patch("game.game_state.randint", side_effect=[1, 20, 100]):
            newcomers = self.game._consider_new_arrivals()

        self.assertEqual(len(newcomers), 1)
        self.assertEqual(len(self.game.active_gladiators), before + 1)
        self.assertIs(self.game.locations.location_of(newcomers[0]), self.game.rooms["stable"])
        self.assertEqual(self.game.observed_activities(), [])

    def test_newcomer_chance_curves_up_as_population_falls_below_eight(self):
        chances = [self.game._newcomer_chance()]
        for fighter in self.game.opponents[:3]:
            fighter.retired = True
            self.game.locations.remove(fighter)
            chances.append(self.game._newcomer_chance())

        self.assertEqual(len(self.game.active_gladiators), 5)
        self.assertEqual(chances, [2, 5, 14, 29])

    def test_one_recruitment_round_can_add_multiple_newcomers(self):
        for fighter in self.game.opponents[:3]:
            fighter.retired = True
            self.game.locations.remove(fighter)

        with patch("game.game_state.randint", side_effect=[29, 20, 1, 21, 100]):
            newcomers = self.game._consider_new_arrivals()

        self.assertEqual(len(newcomers), 2)
        self.assertEqual(len(self.game.active_gladiators), 7)
        self.assertTrue(all(
            self.game.locations.location_of(fighter) is self.game.rooms["stable"]
            for fighter in newcomers
        ))

    def test_training_is_location_gated_and_awards_experience(self):
        with self.assertRaises(RuntimeError):
            self.game.train()

        self.game.move_player(Direction.WEST)
        self.game.train()

        self.assertGreater(self.game.player.progression.current_experience, 0)

    def test_infirmary_attendants_provide_a_noticeable_rest_bonus(self):
        stable_fighter, infirmary_fighter = self.game.opponents[:2]
        stable_fighter.take_damage(80)
        infirmary_fighter.take_damage(80)
        self.game.locations.move(infirmary_fighter, Direction.SOUTH)

        stable_recovery = self.game._complete_rest(stable_fighter)
        infirmary_recovery = self.game._complete_rest(infirmary_fighter)

        self.assertEqual(infirmary_recovery - stable_recovery, 25)

    def test_world_turn_silently_recovers_out_of_combat_gladiators(self):
        self.game.player.take_damage(5)
        before = self.game.player.current_health

        self.game.move_player(Direction.NORTH)

        self.assertEqual(self.game.player.current_health, before + 1)

    def test_npc_uses_stable_for_manageable_wounds(self):
        fighter = self.game.opponents[0]
        fighter.personality = "balanced"
        fighter.take_damage(40)
        before = fighter.current_health

        self.game._run_npc_routines(set())

        self.assertIs(self.game.locations.location_of(fighter), self.game.rooms["stable"])
        self.assertGreater(fighter.current_health, before)

    def test_npc_seeks_infirmary_for_serious_wounds(self):
        fighter = self.game.opponents[0]
        fighter.personality = "balanced"
        fighter.take_damage(60)
        before = fighter.current_health

        self.game._run_npc_routines(set())

        self.assertIs(self.game.locations.location_of(fighter), self.game.rooms["infirmary"])
        self.assertEqual(fighter.current_health, before)

    def test_market_purchase_creates_independent_item(self):
        self.game.player.inventory.money = 1000
        self.game.move_player(Direction.EAST)
        prototype = self.game.catalog[0]

        self.assertTrue(self.game.buy(0))
        purchased = list(self.game.player.inventory.inventory.values())[0]
        self.assertNotEqual(purchased.id, prototype.id)
        self.assertNotIn(prototype, self.game.catalog)

    def test_market_refresh_replaces_stock_only_at_new_year(self):
        TimeKeeping.reset(83, 3, 13)
        self.game.catalog = []
        replacement = [self.game.catalog_pool[-1]]
        with (
            patch("game.game_state.create_market_stock", return_value=replacement) as restock,
            patch.object(self.game, "_run_npc_routines"),
        ):
            self.game.advance_time(7)
            restock.assert_not_called()
            self.assertEqual(self.game.catalog, [])
            self.assertEqual(self.game.market_turns_until_refresh(), 1)
            self.game.advance_time()
            restock.assert_called_once_with(
                self.game.catalog_pool,
                stable_level=self.game.average_stable_level
            )
        self.assertEqual(self.game.catalog, replacement)
        self.assertEqual(self.game.market_turns_until_refresh(), 80)

    def test_market_transactions_do_not_advance_world_time(self):
        self.game.player.inventory.money = 1000
        self.game.move_player(Direction.EAST)
        before = TimeKeeping.snapshot()

        self.assertTrue(self.game.buy(0))
        purchased = next(iter(self.game.player.inventory.inventory.values()))
        self.assertTrue(self.game.sell(purchased))

        self.assertEqual(TimeKeeping.snapshot(), before)

    def test_npc_buys_and_equips_an_available_weapon_from_shared_stock(self):
        fighter = self.game.opponents[0]
        weapon = Dagger("Dagger", Bronze())
        duplicate = weapon.copy()
        self.game.catalog = [weapon, duplicate]
        fighter.inventory.money = weapon.value
        self.game.locations.move(fighter, Direction.EAST)

        self.assertTrue(self.game._npc_shop(fighter))

        self.assertNotIsInstance(fighter.inventory.main_weapon, Fists)
        self.assertEqual(fighter.inventory.main_weapon.name, weapon.name)
        self.assertEqual(self.game.catalog, [duplicate])

        self.game.locations.move(self.game.player, Direction.EAST)
        self.game.player.inventory.money = duplicate.value
        self.assertTrue(self.game.buy(0))
        self.assertEqual(self.game.catalog, [])

    def test_fight_updates_records_rewards_and_event_log(self):
        opponent = self.game.opponents[0]
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(opponent, Direction.NORTH)

        result = self.game.fight(
            opponent,
            lambda fighter, other: CombatAction.ATTACK,
            seed=42
        )

        self.assertEqual(result.winner.wins, 1)
        self.assertEqual(result.loser.losses, 1)
        self.assertEqual(result.winner.annual_fights, 1)
        self.assertEqual(result.loser.annual_fights, 1)
        self.assertTrue(self.game.events.recent(1, "match"))

    def test_terminal_player_bout_is_also_visible_to_gallery_spectators(self):
        opponent, spectator = self.game.opponents[:2]
        self.game.locations.move(spectator, Direction.NORTH)
        self.game.locations.move(spectator, Direction.UP)
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(opponent, Direction.NORTH)
        live_bouts = []

        self.game.fight(
            opponent,
            lambda fighter, other: CombatAction.YIELD,
            seed=42,
            observer=lambda events: live_bouts.append(self.game.live_bout)
        )

        self.assertEqual(len(live_bouts), 1)
        self.assertIsNotNone(live_bouts[0])
        self.assertEqual(live_bouts[0].spectator_rounds[spectator.id], 1)
        self.assertIsNone(self.game.live_bout)

    def test_npc_bout_uses_same_world_results(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)

        result = self.game.simulate_npc_bout(first, second, seed=77)

        self.assertEqual(result.winner.wins, 1)
        self.assertEqual(result.loser.losses, 1)
        self.assertTrue(self.game.events.recent(1, "match"))

    def test_defeating_a_streaking_fighter_claims_and_resets_their_purse(self):
        champion = self.game.opponents[0]
        challenger = self.game.player
        champion.win_streak = 4
        champion.streak_purse = 60
        money_before = challenger.inventory.money
        result = CombatResult(challenger, champion, "yield", 3, 17, [])
        winner_reward, _, _ = self.game.bout_rewards(challenger, champion, "yield")
        purse_growth = self.game.streak_purse_growth()

        self.game._apply_fight_result(result)

        self.assertEqual(result.streak_purse_award, 60)
        self.assertEqual(challenger.inventory.money, money_before + winner_reward + 60)
        self.assertEqual(challenger.win_streak, 1)
        self.assertEqual(challenger.streak_purse, purse_growth)
        self.assertEqual(champion.win_streak, 0)
        self.assertEqual(champion.streak_purse, 0)
        self.assertIn("claiming 60 coins", self.game.events.recent(1, "match")[0].message)

    def test_player_streak_purse_is_paid_when_an_npc_defeats_them(self):
        challenger = self.game.opponents[0]
        self.game.player.win_streak = 2
        self.game.player.streak_purse = 30
        money_before = challenger.inventory.money
        winner_reward, _, _ = self.game.bout_rewards(
            challenger,
            self.game.player,
            "yield"
        )

        self.game._apply_fight_result(
            CombatResult(challenger, self.game.player, "yield", 4, 23, [])
        )

        self.assertEqual(challenger.inventory.money, money_before + winner_reward + 30)
        self.assertEqual(self.game.player.win_streak, 0)
        self.assertEqual(self.game.player.streak_purse, 0)

    def test_challenge_target_scoring_considers_purse_level_health_and_personality(self):
        challenger, ordinary, lucrative = self.game.opponents[:3]
        challenger.personality = "opportunistic"
        lucrative.progression.restore(challenger.progression.level + 2, 0, 0)
        lucrative.win_streak = 4
        lucrative.streak_purse = 60

        ordinary_score = self.game._challenge_target_score(challenger, ordinary)
        lucrative_score = self.game._challenge_target_score(challenger, lucrative)

        self.assertGreater(lucrative_score, ordinary_score)
        challenger.personality = "cowardly"
        self.assertLess(
            self.game._challenge_target_score(challenger, lucrative),
            self.game._challenge_target_score(challenger, ordinary)
        )

    def test_challenge_target_scoring_avoids_a_large_equipment_disadvantage(self):
        challenger, opponent = self.game.opponents[:2]
        score_unarmed = self.game._challenge_target_score(challenger, opponent)
        spear = Spear("Spear", Steel())
        opponent.inventory.unequip_weapon(WeaponSlot.MAIN_HAND)
        opponent.inventory.add(spear)
        opponent.inventory.equip_weapon(spear, WeaponSlot.MAIN_HAND)

        score_armed = self.game._challenge_target_score(challenger, opponent)

        self.assertLess(score_armed, score_unarmed)

    def test_scheduled_gladiators_walk_to_the_gate_one_connection_at_a_time(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(first, Direction.EAST)
        self.game.locations.move(second, Direction.WEST)
        self.game.schedule_bout(first, second)
        self.game._start_next_scheduled_bout()

        self.game.advance_time()

        self.assertIs(self.game.locations.location_of(first), self.game.rooms["stable"])
        self.assertIs(self.game.locations.location_of(second), self.game.rooms["stable"])
        self.assertIsNone(self.game.active_bout)

        self.game.advance_time()

        self.assertIsNotNone(self.game.active_bout)
        self.assertIs(self.game.locations.location_of(first), self.game.rooms["sands"])
        self.assertIs(self.game.locations.location_of(second), self.game.rooms["sands"])

    def test_wounded_called_gladiator_reports_instead_of_ignoring_deadline(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(first, Direction.WEST)
        first.take_damage(first.current_health - 20)
        self.game.schedule_bout(first, second)
        self.game._start_next_scheduled_bout()

        self.game._run_npc_routines(set())

        self.assertIs(self.game.locations.location_of(first), self.game.rooms["stable"])

    def test_only_next_scheduled_pair_is_committed_to_gate(self):
        first, second, later, partner = self.game.opponents[:4]
        self.game.schedule_bout(first, second)
        self.game.schedule_bout(later, partner)
        self.game._start_next_scheduled_bout()

        with patch.object(self.game, "_npc_destination", return_value=self.game.rooms["training"]):
            with patch("game.game_state.randint", return_value=100):
                self.game._run_npc_routines(set())

        self.assertIs(self.game.locations.location_of(first), self.game.rooms["arena_gate"])
        self.assertIs(self.game.locations.location_of(second), self.game.rooms["arena_gate"])
        self.assertIs(self.game.locations.location_of(later), self.game.rooms["training"])
        self.assertIs(self.game.locations.location_of(partner), self.game.rooms["training"])

    def test_called_bout_allows_two_turns_then_forfeits_on_the_third(self):
        player = self.game.player
        opponent = self.game.opponents[0]
        self.game.schedule_bout(player, opponent)
        self.game._start_next_scheduled_bout()
        ticket = self.game.bout_queue[0]
        called_at = self.game._world_turn_number()
        starting_experience = player.progression.current_experience
        starting_money = player.inventory.money

        self.assertEqual(ticket.report_deadline, called_at + 2)
        with patch("game.game_state.randint", return_value=100):
            self.game.advance_time(2)

        self.assertIn(ticket, self.game.bout_queue)
        self.assertEqual(player.losses, 0)

        with patch("game.game_state.randint", return_value=100):
            self.game.advance_time()

        self.assertNotIn(ticket, self.game.bout_queue)
        self.assertEqual(player.losses, 1)
        self.assertEqual(player.annual_fights, 0)
        self.assertEqual(player.progression.current_experience, starting_experience)
        self.assertEqual(player.inventory.money, starting_money)
        self.assertEqual(opponent.wins, 1)
        self.assertEqual(opponent.annual_fights, 1)

    def test_player_can_use_both_reporting_turns_to_reach_gate(self):
        player = self.game.player
        opponent = self.game.opponents[0]
        self.game.locations.move(player, Direction.WEST)
        self.game.schedule_bout(player, opponent)

        with patch("game.game_state.randint", return_value=100):
            self.game.wait()
            self.assertIn("within 2 turns", self.game.player_reporting_notice())
            self.game.move_player(Direction.EAST)
            self.assertIn("within 1 turn.", self.game.player_reporting_notice())
            self.game.move_player(Direction.NORTH)

        ticket = self.game.bout_queue[0]
        self.assertEqual(self.game._world_turn_number(), ticket.report_deadline)
        self.assertIs(self.game.locations.location_of(player), self.game.rooms["arena_gate"])
        self.assertEqual(player.losses, 0)
        self.assertIn("Enter your bout", self.game.player_reporting_notice())

    def test_arena_master_card_prioritizes_without_erasing_exhibition(self):
        first, second = self.game.player, self.game.opponents[0]
        self.game.schedule_bout(first, second)
        exhibition = self.game.bout_queue[0]
        self.game._start_next_scheduled_bout()
        original_locations = {
            fighter: self.game.locations.location_of(fighter)
            for fighter in (first, second)
        }
        TimeKeeping.reset(83, 0, 5)

        card = self.game._consider_arena_master_card()

        self.assertIsNotNone(card)
        self.assertTrue(card.organizer_bout)
        self.assertIs(self.game.bout_queue[0], card)
        self.assertIn(exhibition, self.game.bout_queue)
        self.assertFalse(exhibition.called)
        self.assertIsNone(exhibition.report_deadline)
        self.assertIn("queued at #2", self.game.player_reporting_notice())
        self.assertEqual(
            original_locations,
            {fighter: self.game.locations.location_of(fighter) for fighter in (first, second)}
        )
        self.game.bout_queue.pop(0)
        self.game._start_next_scheduled_bout()
        self.assertEqual(exhibition.report_deadline, self.game._world_turn_number() + 2)
        self.assertIn("within 2 turns", self.game.player_reporting_notice())

        TimeKeeping.reset(83, 0, 15)
        self.game._consider_arena_master_card()

        self.assertEqual(self.game.annual_postponement_count(first), 2)
        self.assertEqual(self.game.annual_postponement_count(second), 2)
        self.assertEqual(self.game.annual_fight_requirement(first), 1)
        self.assertEqual(first.annual_fights, 0)
        self.game._check_annual_quotas()
        self.assertTrue(first.archive_eligible)
        self.assertEqual(self.game.annual_postponement_count(first), 0)

    def test_arena_master_schedules_two_cards_per_season(self):
        TimeKeeping.reset(83, 0, 5)
        self.game._consider_arena_master_card()
        TimeKeeping.reset(83, 0, 15)
        self.game._consider_arena_master_card()
        self.game._consider_arena_master_card()

        organizer_bouts = [bout for bout in self.game.bout_queue if bout.organizer_bout]
        self.assertEqual(len(organizer_bouts), 2)
        self.assertEqual(self.game.arena_master_cards_scheduled, 2)

    def test_completed_bout_exits_through_gate_instead_of_returning_to_old_rooms(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        self.game.start_npc_bout(first, second, seed=77)

        while self.game.active_bout is not None:
            self.game._advance_active_bout()

        for fighter in (first, second):
            if fighter.alive:
                self.assertIs(
                    self.game.locations.location_of(fighter),
                    self.game.rooms["arena_gate"]
                )

    def test_new_gladiators_receive_no_free_catch_up_experience(self):
        self.game.player.progression.restore(8, 40, 0)

        newcomer = self.game.add_new_gladiator()

        self.assertEqual(newcomer.progression.level, 1)
        self.assertEqual(newcomer.progression.current_experience, 0)

    def test_player_and_npc_training_use_the_same_progression_rule(self):
        npc = self.game.opponents[0]
        random.seed(104)
        self.game._complete_training(self.game.player)
        random.seed(104)
        self.game._complete_training(npc)

        self.assertEqual(
            npc.progression.current_experience,
            self.game.player.progression.current_experience
        )
        self.assertTrue(self.game.events.history(npc.name))

    def test_movement_does_not_create_experience(self):
        npc = self.game.opponents[0]
        experience = npc.progression.current_experience

        self.game._move_npc_toward(npc, self.game.rooms["market"])

        self.assertEqual(npc.progression.current_experience, experience)

    def test_even_berserker_rejects_hopeless_mismatch(self):
        challenger = self.game.player
        opponent = self.game.opponents[0]
        challenger.progression.restore(8, 0, 0)
        opponent.personality = "berserker"

        decision = ChallengeService.consider(challenger, opponent)

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.response, ChallengeResponse.OUTMATCHED)

    def test_gladiator_rejects_a_hopeless_equipment_mismatch(self):
        challenger = self.game.player
        opponent = self.game.opponents[0]
        for item_type, name in (
            (Helmet, "Helmet"),
            (Shoulders, "Pauldrons"),
            (Chest, "Chest Armor"),
            (Hands, "Gloves"),
            (Legs, "Leg Armor"),
            (Feet, "Boots"),
            (ShieldArm, "Shield")
        ):
            item = item_type(name, Iron())
            challenger.inventory.add(item)
            equip_item(challenger, item)

        decision = ChallengeService.consider(challenger, opponent)

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.response, ChallengeResponse.OUTMATCHED)
        self.assertFalse(ChallengeService.is_reasonable_target(opponent, challenger))

    def test_underleveled_training_gets_catchup_and_leader_gets_penalty(self):
        trailing = self.game.player
        leader = self.game.opponents[0]
        leader.progression.restore(8, 0, 0)
        for fighter in self.game.opponents[1:]:
            fighter.progression.restore(4, 0, 0)

        self.assertGreater(self.game.average_stable_level, trailing.progression.level)
        self.assertGreater(self.game.training_experience(trailing), 4)
        self.assertLess(self.game.training_experience(leader), 4)
        self.assertGreaterEqual(self.game.training_experience(leader), 1)
        self.assertLess(10 * 4, 70)

    def test_rejected_challenge_is_not_repeated_during_cooldown(self):
        challenger = self.game.player
        opponent = self.game.opponents[0]
        challenger.progression.restore(8, 0, 0)

        first_answer = self.game.consider_challenge(challenger, opponent)
        second_answer = self.game.consider_challenge(challenger, opponent)

        self.assertFalse(first_answer.accepted)
        self.assertEqual(first_answer.response, ChallengeResponse.OUTMATCHED)
        self.assertFalse(second_answer.accepted)
        self.assertEqual(second_answer.response, ChallengeResponse.RECENTLY_DECLINED)
        self.assertNotIn(
            "accepted",
            WorldNarrator.challenge(
                self.game,
                opponent,
                second_answer,
                self.game.rooms["stable"]
            ).lower()
        )

    def test_unique_refusers_reduce_any_gladiators_annual_quota(self):
        player = self.game.player
        first, second = self.game.opponents[:2]
        player.progression.restore(8, 0, 0)

        self.game.consider_challenge(player, first)
        self.game.consider_challenge(player, first)
        self.game.consider_challenge(player, second)

        self.assertEqual(self.game.annual_refusal_count(player), 2)
        self.assertEqual(self.game.annual_fight_requirement(player), 1)

        npc = first
        target = self.game.opponents[2]
        npc.progression.restore(8, 0, 0)
        self.game.consider_challenge(npc, target)

        self.assertEqual(self.game.annual_refusal_count(npc), 1)
        self.assertEqual(self.game.annual_fight_requirement(npc), 2)

    def test_annual_quota_fits_the_finite_arena_throughput(self):
        fighter = self.game.player

        for entry_season, expected in ((0, 3), (1, 2), (2, 2), (3, 1)):
            fighter.entry_season = entry_season
            self.assertEqual(self.game.annual_fight_requirement(fighter), expected)

    def test_queued_bout_counts_as_progress_at_year_end(self):
        player = self.game.player
        player.annual_fights = 2
        self.game.schedule_bout(player, self.game.opponents[0])

        self.assertEqual(self.game.annual_commitment_credit(player), 1)
        self.assertEqual(self.game.annual_fight_progress(player), 3)

        self.game._check_annual_quotas()

        self.assertTrue(player.archive_eligible)
        self.assertNotIn(player.id, self.game.carried_annual_commitments)

    def test_carried_bout_counts_once_when_it_is_completed(self):
        player = self.game.player
        opponent = self.game.opponents[0]
        player.annual_fights = 2
        opponent.annual_fights = 3
        self.game.schedule_bout(player, opponent)
        self.game._check_annual_quotas()

        self.game._apply_fight_result(
            CombatResult(player, opponent, "yield", 4, 17, [])
        )

        self.assertNotIn(player.id, self.game.carried_annual_commitments)
        self.assertEqual(player.annual_fights, 1)

    def test_forfeit_revokes_provisional_prior_year_credit(self):
        player = self.game.player
        opponent = self.game.opponents[0]
        player.annual_fights = 2
        opponent.annual_fights = 3
        self.game.schedule_bout(player, opponent)
        self.game._start_next_scheduled_bout()
        self.game._check_annual_quotas()

        with patch("game.game_state.randint", return_value=100):
            self.game.advance_time(3)

        self.assertTrue(player.archive_eligible)
        self.assertNotIn(player.id, self.game.carried_annual_commitments)
        self.assertEqual(player.annual_fights, 0)

    def test_refusal_adjusted_quota_never_falls_below_one(self):
        player = self.game.player
        while len(self.game.opponents) < 10:
            self.game.add_new_gladiator()
        self.game.challenge_refusals_this_year[player.id] = {
            fighter.id for fighter in self.game.opponents
        }

        self.assertEqual(self.game.annual_fight_requirement(player), 1)

    def test_npc_target_score_does_not_reward_farming_refusals(self):
        challenger, opponent = self.game.opponents[:2]
        before = self.game._challenge_target_score(challenger, opponent)
        self.game.challenge_refusals_this_year[challenger.id] = {
            fighter.id for fighter in self.game.opponents if fighter is not challenger
        }

        self.assertEqual(
            self.game._challenge_target_score(challenger, opponent), before
        )

    def test_annual_refusal_adjustments_reset_after_quota_check(self):
        player = self.game.player
        self.game.challenge_refusals_this_year[player.id] = {
            self.game.opponents[0].id
        }
        player.annual_fights = self.game.annual_fight_requirement(player)

        self.game._check_annual_quotas()

        self.assertEqual(self.game.annual_refusal_count(player), 0)
        self.assertTrue(player.archive_eligible)

    def test_player_refusal_blocks_that_npc_without_blocking_other_targets(self):
        challenger, other = self.game.opponents[:2]
        self.game.pending_player_challenges.append(challenger)

        self.game.respond_to_challenge(challenger, False)

        self.assertGreater(
            self.game.challenge_cooldowns[(challenger.id, self.game.player.id)],
            self.game._world_turn_number()
        )
        self.assertNotIn(
            (challenger.id, other.id),
            self.game.challenge_cooldowns
        )
        self.assertEqual(self.game.annual_refusal_count(challenger), 1)
        self.assertEqual(self.game.annual_fight_requirement(challenger), 2)

    def test_three_scheduled_bouts_finish_before_player_is_called(self):
        game = GameState.new("Queued Player", npc_count=7)
        fighters = game.opponents
        game.schedule_bout(fighters[0], fighters[1])
        game.schedule_bout(fighters[2], fighters[3])
        game.schedule_bout(fighters[4], fighters[5])
        game.schedule_bout(game.player, fighters[6])

        with patch.object(game, "_consider_arena_master_card", return_value=None):
            for _ in range(100):
                game.advance_time()
                if (
                    game.bout_queue
                    and game.bout_queue[0].called
                    and game.player in (
                        game.bout_queue[0].first,
                        game.bout_queue[0].second
                    )
                ):
                    break

        matches = game.events.recent(10, "match")
        self.assertEqual(len(matches), 3)
        self.assertTrue(game.bout_queue[0].called)
        self.assertIn(game.player, (game.bout_queue[0].first, game.bout_queue[0].second))

    def test_market_hears_only_events_emitted_by_the_real_active_bout(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.EAST)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        self.game.start_npc_bout(first, second, seed=77)

        while self.game.active_bout is not None:
            self.game._advance_active_bout()

        heard = self.game.observed_activities()
        result = next(
            activity for activity in heard
            if activity.activity_type == ActivityType.BOUT_RESULT
        )
        narration = " ".join(WorldNarrator.activity(result))

        self.assertIn(result.actor.name, self.game.events.recent(1, "match")[0].message)
        self.assertTrue(any(word in narration for word in ("arena", "stands", "passages")))

    def test_visible_bout_result_announces_a_claimed_streak_purse(self):
        winner, loser = self.game.opponents[:2]
        activity = WorldActivity(
            ActivityType.BOUT_RESULT,
            winner,
            Observation.DISTANT,
            self.game.rooms["sands"],
            None,
            loser,
            "yield",
            (),
            (),
            45
        )

        narration = " ".join(WorldNarrator.activity(activity))

        self.assertIn("45-coin purse", narration)

    def test_market_does_not_hear_routine_bout_exchanges(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.EAST)
        routine = AttackEvent(1, first, second, 14, 18, 12, True, damage=10)

        self.game._emit_activity(
            ActivityType.BOUT_ROUND,
            first,
            target=second,
            detail="1",
            attacks=(routine,)
        )

        self.assertEqual(self.game.observed_activities(), [])

        critical = AttackEvent(2, first, second, 30, 34, 12, True, damage=10)
        self.game._emit_activity(
            ActivityType.BOUT_ROUND,
            first,
            target=second,
            detail="2",
            attacks=(critical,)
        )

        heard = self.game.observed_activities()
        self.assertEqual(len(heard), 1)
        self.assertEqual(heard[0].observation, Observation.OVERHEARD)

    def test_save_and_load_preserves_an_occupied_sands_without_origins(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(self.game.player, Direction.UP)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        self.game.start_npc_bout(first, second, seed=91)
        self.game.player.inventory.money = 20
        self.game.place_wager(self.game.player, first, 5)
        self.game.active_bout.advance()
        self.game.active_bout.observed_rounds = 2
        self.game.active_bout.observation_interval = 4
        self.game.active_bout.spectator_rounds[self.game.player.id] = 3
        self.game.active_bout.spectator_experience[self.game.player.id] = 1

        save_path = Path.cwd() / ".test_active_save.json"
        try:
            save_game(self.game, save_path)
            loaded = load_game(save_path)
        finally:
            save_path.unlink(missing_ok=True)

        self.assertIsNotNone(loaded.active_bout)
        self.assertEqual(len(loaded.rooms["sands"].occupants), 2)
        self.assertEqual(len(loaded.active_bout.engine.actions), 2)
        self.assertEqual(loaded.active_bout.observed_rounds, 2)
        self.assertEqual(loaded.active_bout.observation_interval, 4)
        self.assertEqual(loaded.active_bout.spectator_rounds[loaded.player.id], 3)
        self.assertEqual(loaded.active_bout.spectator_experience[loaded.player.id], 1)
        self.assertEqual(loaded.active_bout.wagers[loaded.player.id].amount, 5)
        self.assertEqual(
            loaded.active_bout.odds[first.id],
            self.game.active_bout.odds[first.id]
        )
        while loaded.active_bout is not None:
            loaded._advance_active_bout()
        for fighter in (first, second):
            loaded_fighter = next(item for item in loaded.gladiators if item.id == fighter.id)
            if loaded_fighter.alive:
                self.assertIs(
                    loaded.locations.location_of(loaded_fighter),
                    loaded.rooms["arena_gate"]
                )

    def test_npc_uses_gate_clerk_to_challenge_player_in_another_room(self):
        challenger = self.game.opponents[0]
        gate = self.game.rooms["arena_gate"]
        self.game.locations.move(challenger, Direction.NORTH)
        self.game.locations.move(self.game.player, Direction.EAST)

        def choose_for_scene(sequence):
            if gate in sequence:
                return gate
            if challenger in sequence:
                return challenger
            if self.game.player in sequence:
                return self.game.player
            return sequence[0]

        with patch("game.game_state.randint", return_value=1), patch(
            "game.game_state.choice", side_effect=choose_for_scene
        ):
            self.game._try_npc_challenge()

        challenge = next(
            activity for activity in self.game.observed_activities()
            if activity.activity_type == ActivityType.CHALLENGE
        )
        self.assertIn(challenger, self.game.pending_player_challenges)
        self.assertEqual(challenge.observation, Observation.ARRIVAL)
        self.assertIn("runner finds", " ".join(WorldNarrator.activity(challenge)))

    def test_one_world_turn_advances_active_bout_three_or_four_rounds(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=42)

        self.game.advance_time()

        self.assertIn(bout.engine.round_number, (3, 4))

    def test_watching_advances_one_round_and_only_ticks_world_at_cadence(self):
        first, second = self.game.opponents[:2]
        for fighter in (first, second):
            fighter.personality = "berserker"
            fighter.stats.assign_stat(Stat_Enum.FORTITUDE, 20)
            fighter.current_health = fighter.max_health
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=42)
        before = TimeKeeping.snapshot()

        for expected_round in range(1, bout.observation_interval):
            self.game.watch_bout()
            self.assertEqual(bout.engine.round_number, expected_round)
            self.assertEqual(TimeKeeping.snapshot(), before)

        self.game.watch_bout()

        self.assertEqual(bout.engine.round_number, 3)
        self.assertNotEqual(TimeKeeping.snapshot(), before)

    def test_gallery_spectators_earn_tiny_capped_experience(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(self.game.player, Direction.UP)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=42)
        before = self.game.player.progression.current_experience

        for _ in range(20):
            self.game._award_gallery_experience(bout)

        self.assertEqual(
            self.game.player.progression.current_experience - before,
            3
        )
        self.assertEqual(bout.spectator_experience[self.game.player.id], 3)

    def test_gallery_luck_bonus_rolls_once_after_a_qualifying_bout(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(self.game.player, Direction.UP)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=42)
        for _ in range(4):
            self.game._award_gallery_experience(bout)
        before = self.game.player.progression.current_experience

        with patch.object(
            self.game.player.stats, "luck_boost", return_value=10
        ) as luck_roll:
            self.game._award_gallery_luck_bonus(bout)

        luck_roll.assert_called_once_with(exp=True)
        self.assertEqual(
            self.game.player.progression.current_experience - before,
            10
        )

    def test_gallery_wager_can_be_increased_and_pays_real_result(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(self.game.player, Direction.UP)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=42)
        self.game.player.inventory.money = 100

        self.game.place_wager(self.game.player, first, 10)
        self.game.place_wager(self.game.player, first, 5)

        self.assertEqual(self.game.player.inventory.money, 85)
        self.assertEqual(bout.wagers[self.game.player.id].amount, 15)
        with self.assertRaises(RuntimeError):
            self.game.place_wager(self.game.player, second, 1)

        self.game._settle_wagers(
            bout, CombatResult(first, second, "yield", 5, 42, [])
        )
        self.assertEqual(self.game.player.inventory.money, 115)

    def test_opening_odds_determine_payout_and_late_bets_are_closed(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(self.game.player, Direction.UP)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=51)
        bout.odds[first.id] = BettingOdds(2, 1)
        self.game.player.inventory.money = 40

        self.game.place_wager(self.game.player, first, 10)
        bout.advance()

        with self.assertRaisesRegex(RuntimeError, "first exchange"):
            self.game.place_wager(self.game.player, first, 1)

        self.game._settle_wagers(
            bout, CombatResult(first, second, "yield", 1, 51, [])
        )
        self.assertEqual(self.game.player.inventory.money, 60)

    def test_winning_wager_is_paid_after_player_leaves_gallery(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(self.game.player, Direction.UP)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=42)
        self.game.player.inventory.money = 100
        self.game.place_wager(self.game.player, first, 10)
        self.game.observed_activities()
        self.game.locations.move(self.game.player, Direction.DOWN)

        self.game._settle_wagers(
            bout, CombatResult(first, second, "yield", 5, 42, [])
        )

        self.assertEqual(self.game.player.inventory.money, 110)
        notice = next(
            activity for activity in self.game.observed_activities()
            if activity.activity_type == ActivityType.WAGER_RESULT
        )
        self.assertEqual(notice.observation, Observation.NOTIFIED)
        message = " ".join(WorldNarrator.activity(notice)).lower()
        self.assertTrue(any(word in message for word in ("runner", "clerk", "word arrives")))

    def test_losing_wager_notice_finds_player_after_they_leave(self):
        first, second = self.game.opponents[:2]
        self.game.locations.move(self.game.player, Direction.NORTH)
        self.game.locations.move(self.game.player, Direction.UP)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=42)
        self.game.player.inventory.money = 100
        self.game.place_wager(self.game.player, second, 10)
        self.game.observed_activities()
        self.game.locations.move(self.game.player, Direction.DOWN)

        self.game._settle_wagers(
            bout, CombatResult(first, second, "yield", 5, 42, [])
        )

        self.assertEqual(self.game.player.inventory.money, 90)
        notice = next(
            activity for activity in self.game.observed_activities()
            if activity.activity_type == ActivityType.WAGER_RESULT
        )
        self.assertEqual(notice.observation, Observation.NOTIFIED)
        self.assertIn("10", " ".join(WorldNarrator.activity(notice)))

    def test_cowardly_gallery_gladiator_bets_on_clear_advantage(self):
        spectator, first, second = self.game.opponents[:3]
        spectator.personality = "cowardly"
        spectator.inventory.money = 20
        first.progression.level = 5
        self.game.locations.move(spectator, Direction.NORTH)
        self.game.locations.move(spectator, Direction.UP)
        self.game.locations.move(first, Direction.NORTH)
        self.game.locations.move(second, Direction.NORTH)
        bout = self.game.start_npc_bout(first, second, seed=42)

        with patch("game.game_state.randint", return_value=1):
            placed = self.game._npc_consider_wager(spectator)

        self.assertTrue(placed)
        self.assertEqual(bout.wagers[spectator.id].fighter_id, first.id)
        self.assertLess(spectator.inventory.money, 20)

    def test_save_preserves_rejection_memory_and_pending_offer(self):
        refused, waiting = self.game.opponents[:2]
        self.game._remember_rejection(refused, self.game.player)
        self.game.pending_player_challenges.append(waiting)
        self.game.challenge_refusals_this_year[self.game.player.id] = {refused.id}

        save_path = Path.cwd() / ".test_challenge_save.json"
        try:
            save_game(self.game, save_path)
            loaded = load_game(save_path)
        finally:
            save_path.unlink(missing_ok=True)

        loaded_refused = next(item for item in loaded.gladiators if item.id == refused.id)
        loaded_waiting = next(item for item in loaded.gladiators if item.id == waiting.id)
        self.assertIn(
            (loaded_refused.id, loaded.player.id),
            loaded.challenge_cooldowns
        )
        self.assertIn(loaded_waiting, loaded.pending_player_challenges)
        self.assertEqual(loaded.annual_refusal_count(loaded.player), 1)

    def test_save_preserves_arena_authority_and_reporting_deadline(self):
        opponent = self.game.opponents[0]
        self.game.schedule_bout(self.game.player, opponent)
        ticket = self.game.bout_queue[0]
        ticket.organizer_bout = True
        self.game._start_next_scheduled_bout()
        self.game.arena_master_cards_scheduled = 1
        self.game.carried_annual_commitments.add(self.game.player.id)
        self.game.arena_postponements_this_year[self.game.player.id] = 2

        save_path = Path.cwd() / ".test_reporting_save.json"
        try:
            save_game(self.game, save_path)
            loaded = load_game(save_path)
        finally:
            save_path.unlink(missing_ok=True)

        loaded_ticket = loaded.bout_queue[0]
        self.assertTrue(loaded_ticket.organizer_bout)
        self.assertTrue(loaded_ticket.called)
        self.assertEqual(loaded_ticket.called_at, ticket.called_at)
        self.assertEqual(loaded_ticket.report_deadline, ticket.report_deadline)
        self.assertEqual(loaded.arena_master_season, self.game.arena_master_season)
        self.assertEqual(loaded.arena_master_cards_scheduled, 1)
        self.assertIn(loaded.player.id, loaded.carried_annual_commitments)
        self.assertEqual(loaded.annual_postponement_count(loaded.player), 2)

    def test_old_impossible_quota_saves_restore_active_career_eligibility(self):
        save_path = Path.cwd() / ".test_old_calendar_save.json"
        try:
            for version in (1, 2, 3):
                with self.subTest(version=version):
                    self.game.player.archive_eligible = False
                    save_game(self.game, save_path)
                    data = json.loads(save_path.read_text(encoding="utf-8"))
                    data["version"] = version
                    save_path.write_text(json.dumps(data), encoding="utf-8")

                    loaded = load_game(save_path)

                    self.assertTrue(loaded.player.archive_eligible)
        finally:
            save_path.unlink(missing_ok=True)

    def test_save_and_load_preserves_world_state(self):
        self.game.move_player(Direction.WEST)
        self.game.train()
        self.game.player.inventory.money = 123
        self.game.player.win_streak = 3
        self.game.player.streak_purse = 45

        save_path = Path.cwd() / ".test_save.json"
        try:
            save_game(self.game, save_path)
            loaded = load_game(save_path)
        finally:
            save_path.unlink(missing_ok=True)

        self.assertEqual(loaded.player.id, self.game.player.id)
        self.assertEqual(loaded.player.inventory.money, 123)
        self.assertEqual(
            loaded.player.progression.current_experience,
            self.game.player.progression.current_experience
        )
        self.assertEqual(loaded.locations.location_of(loaded.player).name, "Training Yard")
        self.assertEqual(len(loaded.gladiators), len(self.game.gladiators))
        self.assertEqual(len(loaded.events.events), len(self.game.events.events))
        self.assertEqual(loaded.player.win_streak, 3)
        self.assertEqual(loaded.player.streak_purse, 45)
        self.assertEqual(
            [item.id for item in loaded.catalog],
            [item.id for item in self.game.catalog]
        )
        self.assertEqual(loaded.market_turns_until_refresh(), self.game.market_turns_until_refresh())

    def test_load_repairs_a_fighter_resurrected_after_recorded_death(self):
        fallen = self.game.opponents[0]
        save_path = Path.cwd() / ".test_resurrected_save.json"
        try:
            save_game(self.game, save_path)
            data = json.loads(save_path.read_text(encoding="utf-8"))
            for fighter_data in data["gladiators"]:
                if fighter_data["id"] == str(fallen.id):
                    fighter_data["current_health"] = 40
                    fighter_data["conscious"] = False
                    fighter_data["location"] = "arena_gate"
                    fighter_data.pop("dead", None)
            data["events"].append({
                "year": 83,
                "season": "Ver",
                "turn": 2,
                "category": "match",
                "message": f"{self.game.player.name} defeated {fallen.name} by death in 4 rounds.",
                "participants": [self.game.player.name, fallen.name]
            })
            save_path.write_text(json.dumps(data), encoding="utf-8")

            loaded = load_game(save_path)
        finally:
            save_path.unlink(missing_ok=True)

        loaded_fallen = next(item for item in loaded.gladiators if item.id == fallen.id)
        self.assertEqual(loaded_fallen.current_health, 0)
        self.assertFalse(loaded_fallen.alive)
        self.assertIsNone(loaded.locations.location_of(loaded_fallen))
        self.assertNotIn(loaded_fallen, loaded.active_gladiators)

    def test_load_rebuilds_streak_purses_for_legacy_saves(self):
        winner = self.game.player
        loser = self.game.opponents[0]
        save_path = Path.cwd() / ".test_legacy_streak_save.json"
        try:
            save_game(self.game, save_path)
            data = json.loads(save_path.read_text(encoding="utf-8"))
            for fighter_data in data["gladiators"]:
                fighter_data.pop("win_streak", None)
                fighter_data.pop("streak_purse", None)
            for turn in (2, 3):
                data["events"].append({
                    "year": 83,
                    "season": "Ver",
                    "turn": turn,
                    "category": "match",
                    "message": f"{winner.name} defeated {loser.name} by yield in 3 rounds.",
                    "participants": [winner.name, loser.name]
                })
            save_path.write_text(json.dumps(data), encoding="utf-8")

            loaded = load_game(save_path)
        finally:
            save_path.unlink(missing_ok=True)

        self.assertEqual(loaded.player.win_streak, 2)
        self.assertEqual(loaded.player.streak_purse, 30)

    def test_save_and_load_preserves_a_disarmed_weapon(self):
        weapon = Dagger("Dagger", Bronze())
        self.game.player.inventory.add(weapon)
        self.game.player.inventory.equip_weapon(weapon, WeaponSlot.MAIN_HAND)
        self.game.player.inventory.unequip_weapon(WeaponSlot.MAIN_HAND)
        self.game.player.disarmed_weapon_id = weapon.id
        save_path = Path.cwd() / ".test_disarmed_save.json"
        try:
            save_game(self.game, save_path)
            loaded = load_game(save_path)
        finally:
            save_path.unlink(missing_ok=True)

        self.assertEqual(loaded.player.disarmed_weapon_id, weapon.id)
        self.assertEqual(
            loaded.player.inventory.get_inventory(weapon.id).name,
            weapon.name
        )

class TerminalTests(unittest.TestCase):
    def test_wait_at_gate_gives_opponent_time_to_report(self):
        game = GameState.new("Waiting Fighter")
        player = game.player
        opponent = game.opponents[0]
        gate = game.rooms["arena_gate"]
        game.locations.move(player, Direction.NORTH)
        game.schedule_bout(player, opponent)
        game._start_next_scheduled_bout()
        ticket = game.bout_queue[0]
        before = game._world_turn_number()
        output: list[str] = []
        terminal = TerminalGame(output_function=output.append)
        terminal.game = game

        with patch("game.game_state.randint", return_value=100):
            self.assertTrue(terminal._handle_command("wait"))

        self.assertEqual(game._world_turn_number(), before + 1)
        self.assertIs(game.locations.location_of(player), gate)
        self.assertIs(game.locations.location_of(opponent), gate)
        self.assertIn(ticket, game.bout_queue)
        self.assertIn("one turn", output[-1])

        self.assertTrue(terminal._handle_command("wait"))
        self.assertEqual(game._world_turn_number(), before + 1)
        self.assertIn("Enter your called bout", output[-1])
        self.assertEqual(player.losses, 0)

    def test_defend_prompts_for_a_specific_reaction(self):
        game = GameState.new("Guard Student")
        weapon = Dagger("Dagger", Bronze())
        game.player.inventory.add(weapon)
        game.player.inventory.equip_weapon(weapon, WeaponSlot.MAIN_HAND)
        answers = iter(["defend", "riposte"])
        output: list[str] = []
        terminal = TerminalGame(lambda prompt: next(answers), output.append)
        terminal.game = game

        choice = terminal._choose_combat_action(game.player, game.opponents[0])

        self.assertEqual(choice.action, CombatAction.DEFEND)
        self.assertEqual(choice.reaction, DefenseReaction.RIPOSTE)
        self.assertIn("weapon hand", output[-1])

    def test_npc_defense_is_visible_in_player_combat_output(self):
        game = GameState.new("Guard Watcher")
        opponent = game.opponents[0]
        output: list[str] = []
        terminal = TerminalGame(output_function=output.append)
        terminal.game = game

        terminal._show_combat_events([
            ActionEvent(1, opponent, CombatAction.DEFEND)
        ])

        self.assertIn(opponent.name, output[0])
        self.assertIn("guard", output[0])

    def test_spend_confirmation_expands_stat_abbreviation(self):
        answers = iter(["spend for", "quit"])
        output: list[str] = []

        TerminalGame(lambda prompt: next(answers), output.append).run(
            GameState.new("Stat Tester")
        )

        transcript = "\n".join(output)
        self.assertIn("Your fortitude has increased.", transcript)
        self.assertNotIn("Your for has increased.", transcript)

    def test_roster_and_inspection_do_not_expose_personality_labels(self):
        game = GameState.new("Quiet Observer")
        game.opponents[0].personality = "berserker"
        output: list[str] = []
        terminal = TerminalGame(output_function=output.append)
        terminal.game = game

        terminal._roster()
        terminal._show_fighter(game.opponents[0])
        description = WorldNarrator.fighter(game.player, game.opponents[0])
        transcript = "\n".join(output) + description

        self.assertNotIn("berserker", transcript.lower())
        self.assertNotIn("temperament:", transcript.lower())

    def test_scripted_terminal_session_can_inspect_and_quit(self):
        answers = iter(["look", "stats", "roster", "quit"])
        output: list[str] = []
        terminal = TerminalGame(lambda prompt: next(answers), output.append)

        terminal.run(GameState.new("Terminal Player"))

        transcript = "\n".join(output)
        self.assertIn("Gladiator Stable", transcript)
        self.assertIn("Terminal Player", transcript)
        self.assertIn("record", transcript)

    def test_game_start_and_room_entry_describe_the_world(self):
        answers = iter(["east", "quit"])
        output: list[str] = []
        game = GameState.new("Livia Testa")
        opponent_name = game.opponents[0].name

        TerminalGame(lambda prompt: next(answers), output.append).run(game)

        transcript = "\n".join(output)
        self.assertIn("Year 83", transcript)
        self.assertIn("arena", transcript.lower())
        self.assertIn("sweat, leather", transcript)
        self.assertIn(opponent_name, transcript)
        self.assertIn("north to Arena Gate", transcript)
        self.assertIn("Equipment Market", transcript)
        self.assertIn("Oil, hot metal, and charcoal", transcript)

    def test_player_cannot_talk_to_a_fighter_in_another_room(self):
        game = GameState.new("Livia Testa")
        answers = iter(["talk 1", "quit"])
        output: list[str] = []
        opponent_name = game.opponents[0].name
        game.locations.move(game.opponents[0], Direction.EAST)

        TerminalGame(lambda prompt: next(answers), output.append).run(game)

        self.assertIn(f"{opponent_name} is not here.", output)


class NarrationTests(unittest.TestCase):
    def test_similar_attacks_have_varied_but_informative_prose(self):
        game = GameState.new("Narrator Test")
        attacker = game.player
        defender = game.opponents[0]
        first = AttackEvent(1, attacker, defender, 10, 15, 10, True, damage=4)
        second = AttackEvent(2, attacker, defender, 11, 16, 10, True, damage=4)

        first_description = WorldNarrator.attack(first)
        second_description = WorldNarrator.attack(second)

        self.assertNotEqual(first_description, second_description)
        self.assertIn("4 damage", first_description[0])
        self.assertIn("4 damage", second_description[0])

    def test_perfect_attack_keeps_fighter_name_capitalized(self):
        game = GameState.new("Marcus Aurelius")
        defender = game.opponents[0]
        event = AttackEvent(
            1, game.player, defender, 30, 35, 10, True, damage=12
        )

        description = WorldNarrator.attack(event)[0]

        self.assertIn("Marcus Aurelius", description)
        self.assertNotIn("marcus Aurelius", description)

    def test_round_descriptions_rotate_without_hiding_health(self):
        game = GameState.new("Narrator Test")
        opponent = game.opponents[0]

        first = WorldNarrator.round_status(game.player, opponent, 1)
        second = WorldNarrator.round_status(game.player, opponent, 2)

        self.assertNotEqual(first, second)
        self.assertIn(str(game.player.current_health), first)
        self.assertIn(str(opponent.current_health), first)

    def test_failed_riposte_is_narrated_before_damage(self):
        game = GameState.new("Riposte Reader")
        event = AttackEvent(
            1,
            game.opponents[0],
            game.player,
            20,
            24,
            12,
            True,
            damage=14,
            defense_reaction=DefenseReaction.RIPOSTE
        )

        description = WorldNarrator.attack(event)

        self.assertGreaterEqual(len(description), 2)
        self.assertTrue(any(word in description[0] for word in ("bind", "trap", "catch")))
        self.assertIn("14 damage", description[1])

    def test_conversation_varies_and_can_reveal_character_without_a_label(self):
        game = GameState.new("Listener")
        fighter = game.opponents[0]
        fighter.personality = "opportunistic"
        versions = set()
        for turn in range(1, 11):
            TimeKeeping.restore(83, 0, turn)
            versions.add(" ".join(WorldNarrator.conversation(game, fighter)))

        with patch.object(WorldNarrator, "_reveals_character", return_value=True):
            revealing = " ".join(WorldNarrator.conversation(game, fighter))

        self.assertGreater(len(versions), 2)
        self.assertNotIn("opportunistic", revealing.lower())
        self.assertTrue(any(
            clue in revealing.lower()
            for clue in (
                "armor", "coin", "advantage", "wounds", "weighing",
                "mistake", "patient", "confidence", "attention", "beat them"
            )
        ))

    def test_challenge_answers_vary_and_character_remains_inferred(self):
        game = GameState.new("Challenger")
        fighter = game.opponents[0]
        fighter.personality = "cowardly"
        versions = set()
        for turn in range(1, 11):
            TimeKeeping.restore(83, 0, turn)
            versions.add(WorldNarrator._challenge_reply(
                fighter,
                ChallengeResponse.RELUCTANT,
                "test"
            ))

        self.assertGreater(len(versions), 2)
        self.assertTrue(all("cowardly" not in version.lower() for version in versions))
        self.assertTrue(any(
            clue in " ".join(versions).lower()
            for clue in ("exits", "guard", "risk", "wounded side")
        ))

if __name__ == "__main__":
    unittest.main()

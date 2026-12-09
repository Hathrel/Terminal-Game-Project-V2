"""Verify shared player and NPC combat resolution."""

import unittest
from unittest.mock import patch

from combat import (
    ActionEvent,
    CombatAction,
    CombatChoice,
    CombatEngine,
    DefenseReaction,
    NPCController,
    Personality
)
from equipment.armor import Chest, Feet, Hands, Helmet, Legs, ShieldArm, Shoulders
from equipment.weapons import Fists
from entities import Human
from equipment.materials import Bronze, Steel, Wood
from equipment.weapons import Dagger
from utils import Armor_Slot, Controller_Type, WeaponSlot

def create_fighter(name: str) -> Human:
    fighter = Human(name, 20, Controller_Type.AI)
    dagger = Dagger("Dagger", Bronze())
    fighter.inventory.add(dagger)
    fighter.inventory.equip_weapon(dagger, WeaponSlot.MAIN_HAND)
    return fighter

class CombatTests(unittest.TestCase):
    def test_body_armor_breaks_out_of_its_slot_after_absorbing_damage(self):
        attacker = create_fighter("Attacker")
        defender = create_fighter("Defender")
        chest = Chest("Chest Armor", Bronze())
        chest.current_durability = 1
        defender.inventory.add(chest)
        defender.inventory.equip_armor(chest, Armor_Slot.CHEST)
        engine = CombatEngine(attacker, defender, seed=4)

        with patch("combat.engine.random.randint", side_effect=[30, 100, 11]):
            engine._attack(attacker, defender)

        self.assertIn(chest.name, engine.events[0].equipment_broken)
        self.assertIsNone(defender.inventory.armor.chest_slot)
        self.assertIs(defender.inventory.get_inventory(chest.id), chest)

    def test_armor_cannot_absorb_more_than_seventy_percent_of_a_strike(self):
        attacker = create_fighter("Attacker")
        defender = create_fighter("Defender")
        for item_type, slot in (
            (Helmet, Armor_Slot.HEAD),
            (Shoulders, Armor_Slot.SHOULDERS),
            (Chest, Armor_Slot.CHEST),
            (Hands, Armor_Slot.HANDS),
            (Legs, Armor_Slot.LEGS),
            (Feet, Armor_Slot.FEET)
        ):
            item = item_type(item_type.__name__, Steel())
            defender.inventory.add(item)
            defender.inventory.equip_armor(item, slot)
        engine = CombatEngine(attacker, defender, seed=4)

        with patch("combat.engine.random.randint", side_effect=[30, 100, 11]):
            engine._attack(attacker, defender)

        event = engine.events[0]
        self.assertEqual(event.raw_damage, 22)
        self.assertEqual(event.armor_absorbed, 15)
        self.assertEqual(event.damage, 7)

    def test_weapon_breaks_out_of_its_slot_during_combat(self):
        attacker = create_fighter("Attacker")
        defender = create_fighter("Defender")
        weapon = attacker.inventory.main_weapon
        weapon.current_durability = 1
        engine = CombatEngine(attacker, defender, seed=4)

        with patch("combat.engine.random.randint", side_effect=[30, 100, 1]):
            engine._attack(attacker, defender)

        self.assertIn(weapon.name, engine.events[0].equipment_broken)
        self.assertIsInstance(attacker.inventory.main_weapon, Fists)
        self.assertIs(attacker.inventory.get_inventory(weapon.id), weapon)

    def test_shield_breaks_out_of_its_slot_during_combat(self):
        attacker = create_fighter("Attacker")
        defender = create_fighter("Defender")
        shield = ShieldArm("Shield", Wood())
        shield.current_durability = 1
        defender.inventory.add(shield)
        defender.inventory.equip_armor(shield, Armor_Slot.SHIELD)
        engine = CombatEngine(attacker, defender, seed=4)
        defender.is_defending = True
        engine._reactions[defender] = DefenseReaction.DODGE

        with (
            patch("combat.engine.random.randint", side_effect=[30, 100]),
            patch.object(shield, "block", return_value=True)
        ):
            engine._attack(attacker, defender)

        self.assertIn(shield.name, engine.events[0].equipment_broken)
        self.assertIsNone(defender.inventory.armor.shield_slot)
        self.assertIs(defender.inventory.get_inventory(shield.id), shield)

    def test_round_records_both_combatant_actions(self):
        first = create_fighter("First")
        second = create_fighter("Second")
        engine = CombatEngine(first, second, seed=5)

        engine.resolve_round(CombatAction.ATTACK, CombatAction.DEFEND)

        self.assertEqual(len(engine.actions), 2)
        self.assertTrue(all(isinstance(event, ActionEvent) for event in engine.actions))
        self.assertEqual(engine.actions[1].actor, second)
        self.assertEqual(engine.actions[1].action, CombatAction.DEFEND)

    def test_defending_improves_attack_target_and_dodge_chance(self):
        attacker = create_fighter("Attacker")
        defender = create_fighter("Defender")
        attacker.stats.restore({
            "strength": 1,
            "dexterity": 20,
            "agility": 1,
            "fortitude": 1,
            "luck": 1
        })
        engine = CombatEngine(attacker, defender, seed=9)

        events = engine.resolve_round(CombatAction.ATTACK, CombatAction.DEFEND)
        attack = next(event for event in events if event.defender is defender)

        self.assertEqual(attack.defense_bonus, 3)
        self.assertEqual(attack.defense_target, defender.defense + 3)
        self.assertEqual(attack.dodge_chance, 12)

    def test_seeded_combat_completes_and_records_attacks(self):
        first = create_fighter("First")
        second = create_fighter("Second")
        controller = NPCController(Personality.BALANCED)

        result = CombatEngine(first, second, seed=12345).run(
            controller.choose_action,
            controller.choose_action
        )

        self.assertIn(result.winner, (first, second))
        self.assertIn(result.loser, (first, second))
        self.assertIsNot(result.winner, result.loser)
        self.assertGreater(result.rounds, 0)
        self.assertGreater(len(result.events), 0)
        self.assertEqual(result.seed, 12345)
        self.assertEqual(result.events[0].weapon_name, "Bronze Dagger")
        self.assertEqual(result.events[0].attack_style, "blade")

    def test_yield_ends_bout_without_attack(self):
        first = create_fighter("First")
        second = create_fighter("Second")
        engine = CombatEngine(first, second, seed=1)

        events = engine.resolve_round(CombatAction.YIELD, CombatAction.ATTACK)

        self.assertEqual(events, [])
        self.assertTrue(engine.complete)
        self.assertEqual(engine.result.reason, "yield")
        self.assertIs(engine.result.winner, second)

    def test_completed_bout_rejects_additional_rounds(self):
        first = create_fighter("First")
        second = create_fighter("Second")
        engine = CombatEngine(first, second, seed=1)
        engine.resolve_round(CombatAction.YIELD, CombatAction.ATTACK)

        with self.assertRaises(RuntimeError):
            engine.resolve_round(CombatAction.ATTACK, CombatAction.ATTACK)

    def test_parry_turns_a_landed_attack_without_dealing_damage(self):
        attacker = create_fighter("Attacker")
        defender = create_fighter("Defender")
        engine = CombatEngine(attacker, defender, seed=4)
        defender.is_defending = True
        engine._reactions[defender] = DefenseReaction.PARRY

        with patch("combat.engine.random.randint", side_effect=[30, 1]):
            engine._attack(attacker, defender)

        event = engine.events[0]
        self.assertTrue(event.hit)
        self.assertTrue(event.parried)
        self.assertEqual(event.defense_reaction, DefenseReaction.PARRY)
        self.assertEqual(event.damage, 0)

    def test_riposte_disarms_and_recovery_spends_a_later_action(self):
        attacker = create_fighter("Attacker")
        defender = create_fighter("Defender")
        dropped_weapon = attacker.inventory.main_weapon
        engine = CombatEngine(attacker, defender, seed=4)
        defender.is_defending = True
        engine._reactions[defender] = DefenseReaction.RIPOSTE

        with patch("combat.engine.random.randint", side_effect=[30, 1]):
            engine._attack(attacker, defender)

        event = engine.events[0]
        self.assertTrue(event.riposted)
        self.assertEqual(event.disarmed_weapon, dropped_weapon.name)
        self.assertIsInstance(attacker.inventory.main_weapon, Fists)
        self.assertIs(attacker.inventory.get_inventory(dropped_weapon.id), dropped_weapon)
        self.assertEqual(attacker.disarmed_weapon_id, dropped_weapon.id)

        engine.resolve_round(
            CombatChoice(CombatAction.RECOVER_WEAPON),
            CombatChoice(CombatAction.DEFEND, DefenseReaction.DODGE)
        )

        self.assertIsInstance(attacker.inventory.main_weapon, Fists)
        self.assertEqual(attacker.disarmed_weapon_id, dropped_weapon.id)
        engine.resolve_round(
            CombatChoice(CombatAction.DEFEND, DefenseReaction.RECOVER_WEAPON),
            CombatChoice(CombatAction.DEFEND, DefenseReaction.DODGE)
        )
        self.assertIs(attacker.inventory.main_weapon, dropped_weapon)
        self.assertIsNone(attacker.disarmed_weapon_id)
        recovery = next(
            action for action in engine.actions
            if action.actor is attacker and action.action == CombatAction.RECOVER_WEAPON
        )
        self.assertEqual(recovery.weapon_name, "")

    def test_counter_uses_one_half_sized_attack_roll(self):
        attacker = create_fighter("Attacker")
        defender = create_fighter("Defender")
        engine = CombatEngine(attacker, defender, seed=4)
        defender.is_defending = True
        engine._reactions[defender] = DefenseReaction.COUNTER

        with patch("combat.engine.random.randint", side_effect=[1, 15, 100, 1]):
            engine._attack(attacker, defender)

        self.assertEqual(len(engine.events), 2)
        counter = engine.events[1]
        self.assertTrue(counter.counterattack)
        self.assertIs(counter.attacker, defender)
        self.assertEqual(counter.attack_roll, 15)

if __name__ == "__main__":
    unittest.main()

"""Verify core entity, equipment, progression, and naming behavior."""

import unittest

from entities import Human
from equipment.armor import Helmet
from equipment.materials import Bronze, Leather, Wood
from equipment.weapons import Dagger, Fists, Knife
from game.player_actions import equip_item
from utils import Armor_Slot, Controller_Type, Name_Generator, Stat_Enum, WeaponSlot

class FoundationTests(unittest.TestCase):
    def test_wooden_knife_is_a_real_upgrade_over_fists(self):
        knife = Knife("Knife", Wood())
        fists = Fists()

        self.assertGreater(knife.damage, fists.damage)
        self.assertGreaterEqual(knife.attack, fists.attack)
        self.assertGreater(
            knife.damage + knife.attack * 2,
            fists.damage + fists.attack * 2
        )

    def test_fortitude_increase_cannot_resurrect_a_dead_fighter(self):
        fighter = Human("Fallen", 20, Controller_Type.AI)
        fighter.take_damage(fighter.current_health)

        self.assertTrue(fighter.spend_stat_point(Stat_Enum.FORTITUDE))

        self.assertEqual(fighter.current_health, 0)
        self.assertFalse(fighter.alive)

    def test_item_copy_has_independent_identity_and_durability(self):
        original = Dagger("Dagger", Bronze())
        copied = original.copy()

        copied.damage_item(3)

        self.assertNotEqual(original.id, copied.id)
        self.assertEqual(original.current_durability, original.max_durability)
        self.assertEqual(copied.current_durability, copied.max_durability - 3)

    def test_durability_reports_broken_at_zero(self):
        dagger = Dagger("Dagger", Bronze())

        dagger.damage_item(dagger.max_durability)

        self.assertTrue(dagger.broken)
        self.assertEqual(dagger.condition, 0.0)

    def test_inventory_buys_and_sells_exact_instances(self):
        fighter = Human("Buyer", 20, Controller_Type.PLAYER)
        prototype = Dagger("Dagger", Bronze())
        fighter.inventory.money = prototype.value

        self.assertTrue(fighter.inventory.buy(prototype))
        purchased = fighter.inventory.get_inventory(Dagger)[0]
        self.assertIsNot(purchased, prototype)
        self.assertEqual(fighter.inventory.money, 0)

        purchased.damage_item(purchased.max_durability // 2)
        self.assertTrue(fighter.inventory.sell(purchased))
        self.assertGreater(fighter.inventory.money, 0)
        self.assertEqual(fighter.inventory.get_inventory(Dagger), [])

    def test_equipping_transfers_item_out_of_storage(self):
        fighter = Human("Fighter", 20, Controller_Type.PLAYER)
        dagger = Dagger("Dagger", Bronze())
        fighter.inventory.add(dagger)

        fighter.inventory.equip_weapon(dagger, WeaponSlot.MAIN_HAND)

        self.assertIs(fighter.inventory.main_weapon, dagger)
        self.assertNotIn(dagger.id, fighter.inventory.inventory)

    def test_broken_equipment_is_unequipped_and_cannot_be_reused(self):
        fighter = Human("Fighter", 20, Controller_Type.PLAYER)
        dagger = Dagger("Dagger", Bronze())
        helmet = Helmet("Helmet", Leather())
        fighter.inventory.add(dagger)
        fighter.inventory.add(helmet)
        fighter.inventory.equip_weapon(dagger, WeaponSlot.MAIN_HAND)
        fighter.inventory.equip_armor(helmet, Armor_Slot.HEAD)

        dagger.damage_item(dagger.max_durability)
        helmet.damage_item(helmet.max_durability)

        self.assertTrue(fighter.inventory.unequip_broken(dagger))
        self.assertTrue(fighter.inventory.unequip_broken(helmet))
        self.assertIsInstance(fighter.inventory.main_weapon, Fists)
        self.assertIsNone(fighter.inventory.armor.head_slot)
        self.assertFalse(equip_item(fighter, dagger))
        self.assertFalse(equip_item(fighter, helmet))

    def test_health_caps_and_damage_never_goes_negative(self):
        fighter = Human("Fighter", 20, Controller_Type.PLAYER)

        fighter.take_damage(fighter.max_health - 1)
        fighter.recover_health(1000)
        self.assertEqual(fighter.current_health, fighter.max_health)

        fighter.take_damage(1000)
        self.assertEqual(fighter.current_health, 0)
        self.assertFalse(fighter.conscious_alive)

        fighter.recover_health(1000)
        self.assertEqual(fighter.current_health, 0)

    def test_progression_spends_only_available_points(self):
        fighter = Human("Fighter", 20, Controller_Type.PLAYER)

        self.assertTrue(fighter.progression.spend_point(Stat_Enum.STRENGTH, 2))
        self.assertEqual(fighter.stats.strength, 3)
        self.assertFalse(fighter.progression.spend_point(Stat_Enum.STRENGTH))

    def test_name_pool_is_large_and_unique(self):
        original_names = Name_Generator.used_names
        Name_Generator.used_names = []
        try:
            names = {Name_Generator.assign_name() for _ in range(250)}
        finally:
            Name_Generator.used_names = original_names

        self.assertEqual(len(names), 250)
        self.assertGreater(
            len(Name_Generator.praenomina)
            * len(Name_Generator.nomina)
            * len(Name_Generator.cognomina),
            1_000_000
        )
        self.assertTrue(all(len(name.split()) == 3 for name in names))

    def test_name_suggestion_does_not_reserve_an_abandoned_default(self):
        original_names = Name_Generator.used_names
        Name_Generator.used_names = ["Marcus Varro"]
        try:
            suggestion = Name_Generator.suggest_name()

            self.assertNotEqual(suggestion, "Marcus Varro")
            self.assertEqual(Name_Generator.used_names, ["Marcus Varro"])
        finally:
            Name_Generator.used_names = original_names

if __name__ == "__main__":
    unittest.main()

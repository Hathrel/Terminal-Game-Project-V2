"""Compare visible equipment without coupling fighters to challenge policy."""

from entities import Human
from equipment.weapons import Fists


def equipment_rating(fighter: Human) -> int:
    """Return a compact estimate of a fighter's currently equipped combat value."""
    inventory = fighter.inventory
    weapons = [inventory.main_weapon]
    if not isinstance(inventory.off_hand_weapon, Fists):
        weapons.append(inventory.off_hand_weapon)

    weapon_rating = sum(
        0 if weapon.broken else weapon.damage + weapon.attack * 2
        for weapon in weapons
    )
    armor_rating = inventory.armor.armor * 2 + inventory.armor.defense * 3
    return weapon_rating + armor_rating


def equipment_gap(first: Human, second: Human) -> int:
    """Return how far the first fighter's equipped value exceeds the second's."""
    return equipment_rating(first) - equipment_rating(second)

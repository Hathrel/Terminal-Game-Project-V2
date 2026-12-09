"""Build the equipment pool and draw finite market stock from it."""

from random import Random

from entities import Item, Weapon
from equipment.armor import Chest, Feet, Hands, Helmet, Legs, ShieldArm, Shoulders
from equipment.materials import Bronze, Iron, Leather, Steel, Wood
from equipment.weapons import (
    Dagger,
    Knife,
    OneHandedMace,
    OneHandedSword,
    Spear,
    TwoHandedMace,
    TwoHandedSword
)

WEAPON_TYPES = (
    (Knife, "Knife"),
    (Dagger, "Dagger"),
    (OneHandedMace, "Mace"),
    (TwoHandedMace, "Great Mace"),
    (OneHandedSword, "Longsword"),
    (TwoHandedSword, "Greatsword"),
    (Spear, "Spear")
)

ARMOR_TYPES = (
    (Helmet, "Helmet"),
    (Shoulders, "Pauldrons"),
    (Chest, "Chest Armor"),
    (Hands, "Gloves"),
    (Legs, "Leg Armor"),
    (Feet, "Boots"),
    (ShieldArm, "Shield")
)

DEFAULT_MARKET_STOCK = 32
_MARKET_RANDOM = Random()

def create_catalog() -> list[Item]:
    """Return every sensible equipment and material combination in price order."""
    items = [
        item_type(name, material_type())
        for material_type in (Wood, Iron, Bronze, Steel)
        for item_type, name in WEAPON_TYPES
    ]
    items.extend(
        item_type(name, material_type())
        for material_type in (Leather, Iron, Bronze, Steel)
        for item_type, name in ARMOR_TYPES
    )
    # Wooden shields provide a cheap first defensive purchase without creating
    # implausible wooden helmets or leather swords.
    items.append(ShieldArm("Shield", Wood()))
    return sorted(items, key=lambda item: item.value)


def create_market_stock(
    catalog: list[Item],
    size: int = DEFAULT_MARKET_STOCK,
    randomizer: Random = _MARKET_RANDOM
) -> list[Item]:
    """Draw distinct offers and extra copies of ordinary equipment."""
    if size <= 0 or not catalog:
        return []
    weapons = [item for item in catalog if isinstance(item, Weapon)]
    armor = [item for item in catalog if not isinstance(item, Weapon)]
    steel_armor = [item for item in armor if isinstance(item.material, Steel)]
    ordinary_armor = [item for item in armor if not isinstance(item.material, Steel)]
    # Keep the strongest armor scarce even with more offers on the racks.
    armor = ordinary_armor + randomizer.sample(steel_armor, min(2, len(steel_armor)))
    stock_size = min(size - size // 4, len(weapons) + len(armor))
    weapon_count = min(len(weapons), max(1, stock_size // 2))
    armor_count = min(len(armor), stock_size - weapon_count)
    weapon_count = min(len(weapons), stock_size - armor_count)
    selected_weapons: list[Item] = []
    wooden_weapons = [item for item in weapons if isinstance(item.material, Wood)]
    if weapon_count and wooden_weapons:
        selected_weapons.append(randomizer.choice(wooden_weapons))
    spears = [
        item for item in weapons
        if isinstance(item, Spear) and item not in selected_weapons
    ]
    if len(selected_weapons) < weapon_count and spears:
        selected_weapons.append(randomizer.choice(spears))
    remaining_weapons = [item for item in weapons if item not in selected_weapons]
    selected_weapons.extend(randomizer.sample(
        remaining_weapons,
        weapon_count - len(selected_weapons)
    ))
    stock = selected_weapons + randomizer.sample(armor, armor_count)
    repeatable = [item for item in stock if not isinstance(item.material, Steel)]
    stock.extend(randomizer.choices(repeatable or stock, k=size - len(stock)))
    return sorted((item.copy() for item in stock), key=lambda item: item.value)

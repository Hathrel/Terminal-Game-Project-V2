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
RARE_HIGH_TIER_CHANCE = 0.03
_MARKET_RANDOM = Random()

MATERIAL_TIERS = {
    Wood: 0,
    Leather: 0,
    Iron: 1,
    Bronze: 2,
    Steel: 3
}


def equipment_tier(item: Item) -> int:
    """Return the market tier represented by an item's material."""
    return MATERIAL_TIERS[type(item.material)]


def market_tier_for_level(stable_level: float) -> int:
    """Unlock better ordinary stock as the stable itself becomes stronger."""
    if stable_level >= 8:
        return 3
    if stable_level >= 5:
        return 2
    if stable_level >= 3:
        return 1
    return 0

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
    randomizer: Random = _MARKET_RANDOM,
    stable_level: float = 1.0
) -> list[Item]:
    """Draw stock appropriate to the stable, with a rare distant-tier find."""
    if size <= 0 or not catalog:
        return []
    ordinary_tier = market_tier_for_level(stable_level)
    eligible = [item for item in catalog if equipment_tier(item) <= ordinary_tier]
    if not eligible:
        return []
    weapons = [item for item in eligible if isinstance(item, Weapon)]
    armor = [item for item in eligible if not isinstance(item, Weapon)]
    stock_size = min(size - size // 4, len(eligible))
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

    # An exceptional caravan can carry one item exactly two tiers beyond the
    # normal pool. It is intentionally rare, and never becomes repeat stock.
    rare_tier = ordinary_tier + 2
    rare_candidates = [
        item for item in catalog
        if rare_tier <= 3 and equipment_tier(item) == rare_tier
    ]
    if rare_candidates and len(stock) < size and randomizer.random() < RARE_HIGH_TIER_CHANCE:
        stock.append(randomizer.choice(rare_candidates))

    repeatable = [item for item in stock if equipment_tier(item) <= ordinary_tier]
    stock.extend(randomizer.choices(repeatable or stock, k=size - len(stock)))
    return sorted((item.copy() for item in stock), key=lambda item: item.value)

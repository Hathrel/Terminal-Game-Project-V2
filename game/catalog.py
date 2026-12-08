"""Create the equipment offered by the market."""

from entities import Item
from equipment.armor import Chest, Feet, Hands, Helmet, Legs, ShieldArm, Shoulders
from equipment.materials import Bronze, Iron, Leather, Steel
from equipment.weapons import Dagger, Knife, OneHandedMace, OneHandedSword, TwoHandedSword

def create_catalog() -> list[Item]:
    """Return reusable catalog prototypes in price order."""
    items: list[Item] = [
        Knife("Knife", Bronze()),
        Dagger("Dagger", Bronze()),
        OneHandedMace("Mace", Bronze()),
        OneHandedSword("Longsword", Bronze()),
        TwoHandedSword("Greatsword", Bronze()),
        Helmet("Helmet", Leather()),
        Shoulders("Pauldrons", Leather()),
        Chest("Chest Armor", Leather()),
        Hands("Gloves", Leather()),
        Legs("Leg Armor", Leather()),
        Feet("Boots", Leather()),
        ShieldArm("Shield", Leather()),
        Helmet("Helmet", Iron()),
        Chest("Chest Armor", Iron()),
        ShieldArm("Shield", Iron()),
        Helmet("Helmet", Steel()),
        Chest("Chest Armor", Steel()),
        ShieldArm("Shield", Steel())
    ]
    return sorted(items, key=lambda item: item.value)

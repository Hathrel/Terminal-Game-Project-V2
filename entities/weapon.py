"""Model weapon attacks, damage, and knockout checks."""

from __future__ import annotations

from typing import TYPE_CHECKING
from .items import Item
from utils import roll_dice, BreakableItem
from math import floor
from sys import maxsize


if TYPE_CHECKING:
    from equipment.materials import Material


class Weapon(Item, BreakableItem):
    """A material-scaled weapon with attack, damage, and handedness."""

    def __init__(self, name: str, damage: int, attack: int, value: int, durability: int, material: Material, two_handed: bool):
        """Initialize a weapon's ratings, durability, material, and handedness."""
        self._base_name = name
        super().__init__(" ".join([material.name, name]).strip(), floor(value * material.value_modifier))
        BreakableItem.__init__(
            self,
            maxsize if durability == maxsize
            else max(1, floor(durability * material.durability_modifier))
        )
        self._material: Material = material
        self._damage: int = damage
        self._attack: int = attack
        self._two_handed: bool = two_handed

    @property
    def material(self):
        """Return the material that determines the weapon's modifiers."""
        return self._material

    @property
    def __stat_mod(self):
        """Return the weapon material's statistic multiplier."""
        return self.material.stat_mod

    @property
    def damage(self):
        """Return damage scaled by the weapon's material."""
        return floor(self._damage * self.__stat_mod)

    @property
    def attack(self):
        """Return attack accuracy scaled by the weapon's material."""
        return floor(self._attack * self.__stat_mod)

    @property
    def two_handed(self):
        """Return whether the weapon occupies both hands."""
        return self._two_handed

    def roll_attack(self, defense: int) -> bool:
        """Add the attack bonus to a 30-sided roll and compare it with defense."""
        return roll_dice(30) + self.attack >= defense

    def roll_damage(self, armor: int) -> int:
        """Roll weapon damage, add base damage, and subtract target armor."""
        return max(roll_dice(max(self.damage, 1)) + self.damage - armor, 0)

class Blunt():
    """A weapon that can knock out a target on a hit."""

    def __init__(self, knockout_chance: int):
        """Initialize the weapon with a percentile knockout chance."""
        self.knockout = knockout_chance

    def roll_knockout(self, hit: bool) -> bool:
        """Roll for a knockout after a hit and return False on a miss."""
        if hit:
            return self.knockout >= roll_dice(100)
        return False

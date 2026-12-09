"""Model worn armor and its durability rules."""

from __future__ import annotations

from typing import TYPE_CHECKING
from math import floor
from .items import Item
from utils import BreakableItem

if TYPE_CHECKING:
    from equipment.materials import Material


class Armor(Item, BreakableItem):
    """A wearable item that contributes defense and armor."""

    def __init__(self, name: str, defense: int, armor: int, value: int, durability: int, material: Material):
        """Initialize material-scaled value and durability with armor ratings."""
        self._base_name = name
        super().__init__(" ".join([material.name, name]).strip(), floor(value * material.value_modifier))
        BreakableItem.__init__(self, max(1, floor(durability * material.durability_modifier)))
        self._material: Material = material
        self._defense: int = defense
        self._armor: int = armor

    @property
    def material(self):
        """Return the material that determines the armor's modifiers."""
        return self._material

    @property
    def __stat_mod(self):
        """Return the armor material's statistic multiplier."""
        return self.material.armor_modifier

    @property
    def defense(self):
        """Return defense scaled by the armor's material."""
        if self.broken:
            return 0
        return round(self.scaled_defense)

    @property
    def scaled_defense(self) -> float:
        """Return unrounded defense so a complete suit scales smoothly."""
        if self.broken:
            return 0.0
        return self._defense * self.__stat_mod

    @property
    def armor(self):
        """Return damage protection scaled by the armor's material."""
        if self.broken:
            return 0
        return round(self.scaled_armor)

    @property
    def scaled_armor(self) -> float:
        """Return unrounded protection so a complete suit scales smoothly."""
        if self.broken:
            return 0.0
        return self._armor * self.__stat_mod

    def __repr__(self):
        """Return the armor's name."""
        return self.name

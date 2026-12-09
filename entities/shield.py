"""Model shields, blocking rolls, and shield durability."""

from __future__ import annotations

from typing import TYPE_CHECKING
from .items import Item
from utils import roll_dice, BreakableItem
from math import floor

if TYPE_CHECKING:
    from equipment.materials import Material


class Shield(Item, BreakableItem):
    """A shield that contributes defense and can block while defending."""

    def __init__(self, name: str, defense: int, value: int, durability: int, material: Material):
        """Initialize a shield with material-scaled value and durability."""
        self._base_name = name
        super().__init__(" ".join([material.name, name]).strip(), floor(value * material.value_modifier))
        BreakableItem.__init__(self, max(1, floor(durability * material.durability_modifier)))
        self._material = material
        self._block_chance: int = material.block_chance
        self._defense: int = defense

    @property
    def material(self):
        """Return the material that determines the shield's modifiers."""
        return self._material

    @property
    def __stat_mod(self):
        """Return the shield material's statistic multiplier."""
        return self.material.armor_modifier

    @property
    def defense(self):
        """Return defense scaled by the shield's material."""
        if self.broken:
            return 0
        return round(self.scaled_defense)

    @property
    def scaled_defense(self) -> float:
        """Return unrounded defense for aggregate equipment calculations."""
        if self.broken:
            return 0.0
        return self._defense * self.__stat_mod

    @property
    def block_chance(self):
        """Return the shield material's percentile block chance."""
        if self.broken:
            return 0
        return self._block_chance

    def block(self, blocking: bool) -> bool:
        """Roll to block if blocking is active, otherwise return False."""
        if blocking and not self.broken:
            return roll_dice(100) <= self.block_chance
        else:
            return False

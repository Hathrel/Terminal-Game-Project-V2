"""Define one- and two-handed blunt mace weapons."""

from ...entities import Weapon, Blunt
from ..materials import Material

class OneHandedMace(Weapon, Blunt):
    """A one-handed mace with a knockout chance."""

    def __init__(self, name: str, material: Material, damage: int = 24, attack: int = 4, value: int = 50, durability: int = 45, knockout_chance: int = 8):
        """Initialize a one-handed mace with its default ratings."""
        super().__init__(name, damage, attack, value, durability, material, False)
        Blunt.__init__(self, knockout_chance)

class TwoHandedMace(Weapon, Blunt):
    """A two-handed mace with a knockout chance."""

    def __init__(self, name: str, material: Material, damage: int = 30, attack: int = 2, value: int = 80, durability: int = 60, knockout_chance: int = 10):
        """Initialize a two-handed mace with its default ratings."""
        super().__init__(name, damage, attack, value, durability, material, True)
        Blunt.__init__(self, knockout_chance)

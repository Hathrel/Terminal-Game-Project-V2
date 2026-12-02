"""Define one- and two-handed swords."""

from ...entities import Weapon
from ..materials import Material

class OneHandedSword(Weapon):
    """A one-handed sword weapon."""

    def __init__(self, name: str, material: Material, damage: int = 26, attack: int = 5, value: int = 60, durability: int = 40):
        """Initialize a one-handed sword with its default ratings."""
        super().__init__(name, damage, attack, value, durability, material, False)

class TwoHandedSword(Weapon):
    """A two-handed sword weapon."""

    def __init__(self, name: str, material: Material, damage: int = 32, attack: int = 3, value: int = 100, durability: int = 50):
        """Initialize a two-handed sword with its default ratings."""
        super().__init__(name, damage, attack, value, durability, material, True)

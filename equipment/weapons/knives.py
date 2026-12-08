"""Define one-handed knives."""

from entities import Weapon
from ..materials import Material

class Knife(Weapon):
    """A one-handed knife weapon."""

    def __init__(self, name: str, material: Material, damage: int = 16, attack: int = 3, value: int = 25, durability: int = 20):
        """Initialize a knife with material-scaled default ratings."""
        super().__init__(name, damage, attack, value, durability, material, False)

class Dagger(Weapon):
    """A balanced one-handed starting weapon."""

    def __init__(self, name: str, material: Material, damage: int = 18, attack: int = 4, value: int = 30, durability: int = 25):
        """Initialize a dagger with material-scaled default ratings."""
        super().__init__(name, damage, attack, value, durability, material, False)

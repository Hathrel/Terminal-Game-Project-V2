"""Define chest armor."""

from ..materials import Material
from ...entities import Armor

class Chest(Armor):
    """Armor worn in the chest slot."""

    def __init__(self, name: str, material: Material, defense: int = 4, armor: int = 8, value: int = 80, durability: int = 40):
        """Initialize chest armor with material-scaled default ratings."""
        super().__init__(name, defense, armor, value, durability, material)

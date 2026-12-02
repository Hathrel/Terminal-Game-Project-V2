"""Define foot armor."""

from ..materials import Material
from ...entities import Armor

class Feet(Armor):
    """Armor worn in the feet slot."""

    def __init__(self, name: str, material: Material, defense: int = 2, armor: int = 4, value: int = 20, durability: int = 10):
        """Initialize foot armor with material-scaled default ratings."""
        super().__init__(name, defense, armor, value, durability, material)

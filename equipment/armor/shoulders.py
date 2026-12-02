"""Define shoulder armor."""

from ..materials import Material
from ...entities import Armor

class Shoulders(Armor):
    """Armor worn in the shoulders slot."""

    def __init__(self, name: str, material: Material, defense: int = 2, armor: int = 4, value: int = 30, durability: int = 20):
        """Initialize shoulder armor with material-scaled default ratings."""
        super().__init__(name, defense, armor, value, durability, material)

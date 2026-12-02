"""Define hand armor."""

from ..materials import Material
from ...entities import Armor

class Hands(Armor):
    """Armor worn in the hands slot."""

    def __init__(self, name: str, material: Material, defense: int = 1, armor: int = 4, value: int = 20, durability: int = 10):
        """Initialize hand armor with material-scaled default ratings."""
        super().__init__(name, defense, armor, value, durability, material)

"""Define head armor."""

from ..materials import Material
from ...entities import Armor

class Helmet(Armor):
    """Armor worn in the head slot."""

    def __init__(self, name: str, material: Material, defense: int = 2, armor: int = 4, value: int = 30, durability: int = 20):
        """Initialize a helmet with material-scaled default ratings."""
        super().__init__(name, defense, armor, value, durability, material)

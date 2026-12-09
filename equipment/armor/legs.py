"""Define leg armor."""

from ..materials import Material
from entities import Armor

class Legs(Armor):
    """Armor worn in the legs slot."""

    def __init__(self, name: str, material: Material, defense: int = 2, armor: int = 3, value: int = 60, durability: int = 30):
        """Initialize leg armor with material-scaled default ratings."""
        super().__init__(name, defense, armor, value, durability, material)

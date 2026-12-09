"""Define head armor."""

from ..materials import Material
from entities import Armor
from utils import roll_dice

class Helmet(Armor):
    """Armor worn in the head slot."""

    def __init__(self, name: str, material: Material, defense: int = 1, armor: int = 2, value: int = 30, durability: int = 20):
        """Initialize a helmet with material-scaled default ratings."""
        super().__init__(name, defense, armor, value, durability, material)

    @property
    def knockout_resistance(self) -> int:
        """Return material-based resistance to a knockout."""
        resistance = {
            "Leather": 10,
            "Iron": 30,
            "Bronze": 45,
            "Steel": 60
        }
        return 0 if self.broken else resistance.get(self.material.name, 0)

    def prevent_knockout(self) -> bool:
        """Roll the helmet's independent knockout protection."""
        return roll_dice(100) <= self.knockout_resistance

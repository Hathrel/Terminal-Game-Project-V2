"""Define shields equipped in the shield-arm slot."""

from ...entities import Shield
from ..materials import Material

class ShieldArm(Shield):
    """A shield carried in the shield-arm slot."""

    def __init__(self,name: str, material: Material, defense: int = 5, value: int = 40, durability: int = 40):
        """Initialize a shield with material-scaled default ratings."""
        super().__init__(name, defense, value, durability, material) 

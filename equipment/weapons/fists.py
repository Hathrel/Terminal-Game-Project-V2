"""Define the indestructible fists used for unarmed combat."""

from ...entities import Weapon, Blunt
from ..materials import NoMaterial
from sys import maxsize

class Fists(Weapon, Blunt):
    """The fallback blunt weapon available to every unarmed hand."""

    def __init__(self):
        """Initialize unarmed attacks with fixed ratings and knockout chance."""
        super().__init__(name="Fists", damage=4, attack=3, value=0, durability=maxsize, material=NoMaterial(), two_handed=False)
        Blunt.__init__(self,4)

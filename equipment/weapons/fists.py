from ...entities import Weapon, Blunt
from ..materials import NoMaterial
from sys import maxsize

class Fists(Weapon, Blunt):
    def __init__(self):
        super().__init__(name="Fists", damage=4, attack=3, value=0, durability=maxsize, material=NoMaterial(), two_handed=False)
        Blunt.__init__(self,4)

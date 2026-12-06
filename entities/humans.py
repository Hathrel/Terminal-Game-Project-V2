"""Model human characters, their attributes, and combat state."""

from progression import Progression
from stats import StatBlock
from .entity import Entity
from utils import Controller_Type
from world import AgingEntity

class Human(Entity, AgingEntity):
    """A human character with attributes, health, and an inventory."""

    def __init__(self, name: str, age: int, controller: Controller_Type):
        """Initialize a level-one character with default attributes and an empty inventory."""
        from equipment import Inventory

        super().__init__(name)
        AgingEntity.__init__(self, age)
        self.stats: StatBlock = StatBlock()
        self.progression = Progression(self.stats)
        self.current_health = self.max_health
        self.conscious: bool = True
        self.controller: Controller_Type = controller
        self.is_defending = False
        self.inventory: Inventory = Inventory() 

    @property
    def max_health(self) -> int:
        return self.stats.health_bonus + 90

    @property
    def defense(self) -> int:
        return self.inventory.armor.defense + self.stats.fortitude_mod

# -------------Checks---------------

    @property
    def alive(self) -> bool:
        """Return whether the character has positive health."""
        return self.current_health > 0

    @property 
    def conscious_alive(self) -> bool:
        """Return whether the character is both conscious and alive."""
        return self.conscious and self.alive


# ------------Actions---------------

    def defend(self):
        """Enter the defending state if the character is conscious and alive."""
        if self.conscious_alive:
            self.is_defending = True

    def recover_health(self, amount: int = 30):
        if self.current_health < self.max_health:
            self.current_health += amount 
        if self.current_health > self.max_health:
            self.current_health = self.max_health

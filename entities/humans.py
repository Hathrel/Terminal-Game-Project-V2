"""Model human characters, their attributes, and combat state."""

from progression import Progression
from stats import StatBlock
from .entity import Entity
from utils import Controller_Type
from world import AgingEntity, TimeKeeping
from uuid import UUID

class Human(Entity, AgingEntity):
    """A human character with attributes, health, and an inventory."""

    def __init__(
        self,
        name: str,
        age: int,
        controller: Controller_Type,
        birth_season: int = 0,
        entity_id: UUID | None = None,
        personality: str = "balanced",
        development_priorities: tuple[str, ...] | list[str] | None = None
        , aspiration: str = "glory"
    ):
        """Initialize a level-one character with default attributes and an empty inventory."""
        from equipment import Inventory

        Entity.__init__(self, name, entity_id)
        AgingEntity.__init__(self, age, birth_season)
        self.stats: StatBlock = StatBlock()
        self.progression = Progression(self.stats)
        self.current_health = self.max_health
        self.conscious: bool = True
        self.controller: Controller_Type = controller
        self.personality = personality
        self.development_priorities = tuple(development_priorities or ())
        self.aspiration = aspiration
        self.is_defending = False
        self.disarmed_weapon_id: UUID | None = None
        self.inventory: Inventory = Inventory()
        self.wins: int = 0
        self.losses: int = 0
        self.kills: int = 0
        self.win_streak: int = 0
        self.streak_purse: int = 0
        self.career_earnings: int = 0
        self.annual_fights: int = 0
        self.archive_eligible: bool = True
        self.retired: bool = False
        self.entry_season: int = birth_season

    @property
    def max_health(self) -> int:
        return max(self.stats.health_bonus + 90 + self.physical_age_modifier * 5, 30)

    @property
    def physical_age_modifier(self) -> int:
        """Return the curved physical effect of youth, prime, and decline."""
        if self.age <= 18:
            return -1
        if self.age <= 23:
            return 0
        if self.age <= 34:
            return 1
        if self.age <= 39:
            return 0
        if self.age <= 44:
            return -1
        if self.age <= 49:
            return -2
        if self.age <= 54:
            return -3
        if self.age <= 59:
            return -5
        if self.age <= 64:
            return -7
        if self.age <= 69:
            return -10
        return -14

    @property
    def age_condition(self) -> str:
        """Describe the fighter's current place on the physical age curve."""
        if self.age <= 18:
            return "still filling out"
        if self.age <= 23:
            return "approaching their prime"
        if self.age <= 34:
            return "in their physical prime"
        if self.age <= 39:
            return "seasoned but still strong"
        if self.age <= 49:
            return "in gradual physical decline"
        if self.age <= 59:
            return "well past their physical prime"
        return "carrying the heavy cost of age"

    @property
    def natural_death_chance(self) -> int:
        """Return annual natural mortality using widening late-life age bands."""
        if self.age < 55:
            return 0
        if self.age <= 59:
            return 2
        if self.age <= 64:
            return 6
        if self.age <= 69:
            return 14
        if self.age <= 74:
            return 28
        if self.age <= 79:
            return 45
        return 65

    @property
    def defense(self) -> int:
        return max(
            1,
            10 + self.inventory.armor.defense + self.stats.agility_mod + self.physical_age_modifier
        )

    @property
    def armor(self) -> int:
        """Return flat damage mitigation from functioning armor."""
        return self.inventory.armor.armor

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
        """Restore health without exceeding the current maximum."""
        if not self.alive:
            return
        self.current_health = min(self.current_health + max(amount, 0), self.max_health)

    def spend_stat_point(self, stat, amount: int = 1) -> bool:
        """Spend progression points and preserve health gained from Fortitude."""
        was_alive = self.alive
        maximum_before = self.max_health
        if not self.progression.spend_point(stat, amount):
            return False
        # Increasing maximum health must never restore a dead entity. This also
        # keeps post-bout NPC progression from turning a fatality into an
        # unconscious, recoverable fighter.
        if was_alive and self.max_health > maximum_before:
            self.current_health += self.max_health - maximum_before
        return True

    def take_damage(self, amount: int) -> int:
        """Apply non-negative damage and return the health lost."""
        health_before = self.current_health
        self.current_health = max(self.current_health - max(amount, 0), 0)
        if not self.alive:
            self.conscious = False
            TimeKeeping._unregister(self)
        return health_before - self.current_health

    def restore_for_fight(self):
        """Clear transient combat state without healing injuries."""
        self.conscious = self.alive
        self.is_defending = False

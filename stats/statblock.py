from utils import roll_dice, Stat_Enum
from .stat import Stat

STAT_MAP: dict[str, Stat_Enum] = {
            "strength": Stat_Enum.STRENGTH,
            "str": Stat_Enum.STRENGTH,
            "dexterity": Stat_Enum.DEXTERITY,
            "dex": Stat_Enum.DEXTERITY,
            "agility": Stat_Enum.AGILITY,
            "agi": Stat_Enum.AGILITY,
            "fortitude": Stat_Enum.FORTITUDE,
            "for": Stat_Enum.FORTITUDE,
            "luck": Stat_Enum.LUCK,
            "luc": Stat_Enum.LUCK
        }

class StatBlock:
    def __init__(self):
        self._strength: Stat = Stat(2)
        self._dexterity: Stat = Stat()
        self._agility: Stat = Stat()
        self._fortitude: Stat = Stat()
        self._luck: Stat = Stat(1)

    def __luck_roll(self):
        return min(self.luck, 65) >= roll_dice(100)

    # --------Base Stats--------

    @property
    def strength(self) -> int:
        return self._strength.base

    @property
    def dexterity(self) -> int:
        return self._dexterity.base

    @property
    def agility(self) -> int:
        return self._agility.base

    @property
    def fortitude(self) -> int:
        return self._fortitude.base

    @property
    def luck(self) -> int:
        return self._luck.base

    # --------Stat Modifiers--------

    @property
    def strength_mod(self) -> int:
        return self._strength.modifier

    @property
    def dexterity_mod(self) -> int:
        return self._dexterity.modifier

    @property
    def agility_mod(self) -> int:
        return self._agility.modifier

    @property
    def fortitude_mod(self) -> int:
        return self._fortitude.modifier

    # --------Bonus Rolls--------

    @property
    def second_attack_roll(self) -> bool:
        """Roll for a second attack using dexterity and luck, capped at 65 percent."""
        return min(self.dexterity_mod * self.luck, 65) >= roll_dice(100)

    @property
    def instinct_block_roll(self) -> bool:
        """Roll for an instinctive block using agility and luck, capped at 65 percent."""
        return min(self.agility_mod * self.luck, 65) >= roll_dice(100)

    @property
    def fortitude_recovery(self) -> int:
        """Roll for recovery and return fortitude on success or zero on failure."""
        if min(self.fortitude_mod * self.luck, 65) >= roll_dice(100):
            return self.fortitude
        else:
            return 0

    @property
    def health_bonus(self) -> int:
        return self.fortitude * 10

    def luck_boost(self, exp: bool = False) -> int:
        return 0 if not self.__luck_roll() else (
                self.luck if not exp else self.luck * 10
                )

    def assign_stat(self, target_stat: Stat_Enum, points: int = 1):
        match target_stat:
            case Stat_Enum.STRENGTH:
                self._strength.assign(points)
                return #stat context?
            case Stat_Enum.DEXTERITY:
                self._dexterity.assign(points)
                return #stat context?
            case Stat_Enum.AGILITY:
                self._agility.assign(points)
                return #stat context?
            case Stat_Enum.FORTITUDE:
                self._fortitude.assign(points)
                return #stat context?
            case Stat_Enum.LUCK:
                self._luck.assign(points)
                return #stat context?
            case _:
                raise ValueError("A valid statistic is required.")

    def as_dict(self) -> dict[str, int]:
        """Return base statistics in a persistence-friendly form."""
        return {
            "strength": self.strength,
            "dexterity": self.dexterity,
            "agility": self.agility,
            "fortitude": self.fortitude,
            "luck": self.luck
        }

    def restore(self, values: dict[str, int]):
        """Restore base statistics from saved state."""
        self._strength.set_base(values["strength"])
        self._dexterity.set_base(values["dexterity"])
        self._agility.set_base(values["agility"])
        self._fortitude.set_base(values["fortitude"])
        self._luck.set_base(values["luck"])


                

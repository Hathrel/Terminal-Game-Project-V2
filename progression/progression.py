from stats import StatBlock
from utils import Stat_Enum


class Progression:
    def __init__(self, stats: StatBlock):
        self.level: int = 1
        self.stats: StatBlock = stats
        self._current_experience: int = 0
        self._bonus_points = 2

    @property
    def next_level_requirement(self) -> int:
        return 100 + (self.level - 1) * 10

    @property
    def current_experience(self) -> int:
        return self._current_experience

    @property
    def bonus_points(self) -> int:
        return self._bonus_points

    def __level_up(self):
        self.level += 1
        if self.level % 3 == 0:
            self._bonus_points += 1

    def gain_exp(self, amount: int, apply_luck: bool = True) -> int:
        """Award experience and return the number of levels gained."""
        starting_level = self.level
        luck_bonus = self.stats.luck_boost(exp=True) if apply_luck else 0
        self._current_experience += amount + luck_bonus
        while self._current_experience >= self.next_level_requirement:
            self._current_experience -= self.next_level_requirement
            self.__level_up()
        return self.level - starting_level

    def spend_point(self, stat: Stat_Enum, amount: int = 1) -> bool:
        """Spend available points and report whether the assignment succeeded."""
        if amount < 1 or self._bonus_points < amount:
            return False
        self._bonus_points -= amount
        self.stats.assign_stat(stat, amount)
        return True

    def restore(self, level: int, experience: int, bonus_points: int):
        """Restore progression values from saved state."""
        self.level = max(level, 1)
        self._current_experience = max(experience, 0)
        self._bonus_points = max(bonus_points, 0)

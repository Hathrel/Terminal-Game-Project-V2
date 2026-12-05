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

    def __level_up(self):
        self.level += 1
        if self.level % 3 == 0:
            self._bonus_points += 1

    def gain_exp(self, amount: int):
        self._current_experience += amount + self.stats.luck_boost(exp=True)
        while self._current_experience >= self.next_level_requirement:
            self._current_experience -= self.next_level_requirement
            self.__level_up()

    def spend_point(self, stat: Stat_Enum, amount: int = 1):
        if self._bonus_points >= amount:
            self._bonus_points -= amount
            self.stats.assign_stat(stat, amount)

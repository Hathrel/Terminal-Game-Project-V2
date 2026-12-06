from .calendar import TimeKeeping

class SeasonOutOfBoundsException(Exception):
    def __init__(self, message: str | None = None):
        error_m = (message if message is not None else
                   "An aging entity was defined with a birth season out of bounds.")
        super().__init__(error_m)

class AgingEntity:
    def __init__(self, age: int = 0, birth_season: int = 0):
        if birth_season not in TimeKeeping.SEASON_MAP:
            raise SeasonOutOfBoundsException()

        self.age = age
        self._birth_season = birth_season
        TimeKeeping._register(self, birth_season)

    @property
    def birth_season(self) -> str:
        return TimeKeeping.SEASON_MAP[self._birth_season]

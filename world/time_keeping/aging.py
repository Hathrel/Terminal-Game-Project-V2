from time_keeping import TimeKeeping

class SeasonOutOfBoundsException(Exception):
    def __init__(self, message: str | None = None):
        error_m = (message if message is not None else
                   "An aging entity was defined with a birth season out of bounds.")
        super().__init__(error_m)

class AgingEntity:
    def __init__(self, age: int = 0, birth_season: int = 0):
        self.age: int = age
        if birth_season > 4:
            raise SeasonOutOfBoundsException()
        else:
            TimeKeeping._register(self, birth_season)

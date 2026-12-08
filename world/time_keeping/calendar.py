from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .aging import AgingEntity

class TimeKeeping:
    SEASON_LENGTH: int = 20
    _year: int = 83
    _season: int = 0
    __turn: int = 1
    __season_change: int = SEASON_LENGTH
    __aging_entities: dict[AgingEntity, int] = {}

    SEASON_MAP: dict[int, str] = {
        0: "Ver",
        1: "Aestas",
        2: "Autumnus",
        3: "Hiems"
    }

    @staticmethod
    def season(as_int: bool = False) -> str | int:
        return TimeKeeping.SEASON_MAP[TimeKeeping._season] if not as_int else TimeKeeping._season
    
    @staticmethod
    def year():
        return TimeKeeping._year

    @staticmethod
    def turn() -> int:
        return TimeKeeping.__turn

    @staticmethod
    def _register(entity: AgingEntity, birth_season: int):
        TimeKeeping.__aging_entities[entity] = birth_season

    @staticmethod
    def _unregister(entity: AgingEntity):
        """Stop aging a career which has ended in death or retirement."""
        TimeKeeping.__aging_entities.pop(entity, None)

    @staticmethod
    def advance_time(turns: int = 1):
        """Advance one or more action equivalents."""
        for _ in range(max(turns, 0)):
            TimeKeeping.__turn += 1
            if TimeKeeping.__turn > TimeKeeping.__season_change:
                TimeKeeping._season += 1
                TimeKeeping.__turn = 1

                if TimeKeeping._season == len(TimeKeeping.SEASON_MAP):
                    TimeKeeping._season = 0
                    TimeKeeping._year += 1

                for entity, season in list(TimeKeeping.__aging_entities.items()):
                    if season == TimeKeeping.season(True):
                        entity.age += 1

    @staticmethod
    def snapshot() -> dict[str, int]:
        """Return the current calendar state."""
        return {
            "year": TimeKeeping._year,
            "season": TimeKeeping._season,
            "turn": TimeKeeping.__turn
        }

    @staticmethod
    def restore(year: int, season: int, turn: int):
        """Restore a validated calendar state."""
        if season not in TimeKeeping.SEASON_MAP:
            raise ValueError("Invalid season value.")
        TimeKeeping._year = year
        TimeKeeping._season = season
        TimeKeeping.__turn = max(1, min(turn, TimeKeeping.__season_change))

    @staticmethod
    def reset(year: int = 83, season: int = 0, turn: int = 1):
        """Reset the calendar and its aging registry."""
        TimeKeeping.__aging_entities = {}
        TimeKeeping.restore(year, season, turn)

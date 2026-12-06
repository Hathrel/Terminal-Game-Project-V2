from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .aging import AgingEntity

SEASON_MAP: dict[int, str] = {
    0: "Ver",
    1: "Aestas",
    2: "Autumnus",
    3: "Hiems"
}

class TimeKeeping:
    _year: int = 83
    _season: int = 0
    __turn: int = 0
    __season_change: int = 12
    __aging_entities: dict[AgingEntity, int] = {}

    @staticmethod
    def season(as_int: bool = False) -> str | int:
        return SEASON_MAP[TimeKeeping._season] if not as_int else TimeKeeping._season

    @staticmethod
    def year():
        return TimeKeeping._year

    @staticmethod
    def _register(entity: AgingEntity, birth_season: int):
        TimeKeeping.__aging_entities[entity] = birth_season

    @staticmethod
    def __age_entities():
        for entity in TimeKeeping.__aging_entities:
            entity.age += 1

    @staticmethod
    def advance_time():
        TimeKeeping.__turn += 1
        if TimeKeeping.__turn > TimeKeeping.__season_change:
            TimeKeeping._season += 1
            TimeKeeping.__turn = 0
            for entity, season in TimeKeeping.__aging_entities.items():
                if season == TimeKeeping.season(True):
                    entity.age += 1
            
        if TimeKeeping._season > 4:
            TimeKeeping._season = 0
            TimeKeeping._year += 1

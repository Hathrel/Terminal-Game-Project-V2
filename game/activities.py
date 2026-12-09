"""Describe transient world actions that a nearby player may witness."""

from dataclasses import dataclass
from enum import Enum

from combat import ActionEvent, AttackEvent
from entities import Human
from world.scenes import Scene


class ActivityType(Enum):
    MOVE = "move"
    TRAIN = "train"
    REST = "rest"
    SHOP = "shop"
    CHALLENGE = "challenge"
    BOUT_SCHEDULED = "bout_scheduled"
    ARENA_CARD = "arena_card"
    BOUT_CALLED = "bout_called"
    BOUT_POSTPONED = "bout_postponed"
    BOUT_FORFEIT = "bout_forfeit"
    DEPART_FOR_BOUT = "depart_for_bout"
    LEAVE_SANDS = "leave_sands"
    BOUT_RESULT = "bout_result"
    BOUT_ROUND = "bout_round"
    SPECTATE = "spectate"
    WAGER = "wager"
    WAGER_WITHDRAWN = "wager_withdrawn"
    WAGER_ODDS = "wager_odds"
    WAGER_RESULT = "wager_result"


class Observation(Enum):
    UNSEEN = "unseen"
    PRESENT = "present"
    ARRIVAL = "arrival"
    DEPARTURE = "departure"
    DISTANT = "distant"
    OVERHEARD = "overheard"
    NOTIFIED = "notified"


@dataclass(frozen=True)
class WorldActivity:
    """Record one short-lived action independently of its prose."""

    activity_type: ActivityType
    actor: Human
    observation: Observation
    origin: Scene | None = None
    destination: Scene | None = None
    target: Human | None = None
    detail: str = ""
    attacks: tuple[AttackEvent, ...] = ()
    actions: tuple[ActionEvent, ...] = ()
    amount: int = 0

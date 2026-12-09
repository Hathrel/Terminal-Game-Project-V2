"""Define combat choices, defensive reactions, and NPC personality types."""

from dataclasses import dataclass
from enum import Enum, auto

class CombatAction(Enum):
    """Identify an action available during a combat round."""

    ATTACK = auto()
    DEFEND = auto()
    RECOVER_WEAPON = auto()
    YIELD = auto()

class DefenseReaction(Enum):
    """Identify the reaction prepared as the second half of a defense action."""

    PARRY = auto()
    DODGE = auto()
    RIPOSTE = auto()
    COUNTER = auto()
    RECOVER_WEAPON = auto()
    SWITCH_WEAPON = auto()

@dataclass(frozen=True)
class CombatChoice:
    """Pair a primary combat action with its optional defensive reaction."""

    action: CombatAction
    reaction: DefenseReaction | None = None

class Personality(Enum):
    """Identify broad tendencies used by autonomous gladiators."""

    BERSERKER = auto()
    COWARDLY = auto()
    OPPORTUNISTIC = auto()
    BALANCED = auto()
    DUELIST = auto()
    TACTICIAN = auto()
    SENTINEL = auto()
    SHOWMAN = auto()
    SURVIVOR = auto()
    ASPIRANT = auto()
    GAMBLER = auto()
    STOIC = auto()

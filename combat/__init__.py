"""Expose shared combat actions, controllers, events, and resolution."""

from .actions import CombatAction, CombatChoice, DefenseReaction, Personality
from .controller import NPCController
from .engine import CombatEngine
from .results import ActionEvent, AttackEvent, CombatResult

__all__ = [
    "ActionEvent",
    "AttackEvent",
    "CombatAction",
    "CombatChoice",
    "CombatEngine",
    "CombatResult",
    "DefenseReaction",
    "NPCController",
    "Personality"
]

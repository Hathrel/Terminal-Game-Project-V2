"""Define structured combat events and completed fight results."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from entities import Human
    from .actions import CombatAction, DefenseReaction

@dataclass
class ActionEvent:
    """Record the action a combatant committed to for one round."""

    round_number: int
    actor: Human
    action: CombatAction
    reaction: DefenseReaction | None = None
    weapon_name: str = ""

@dataclass
class AttackEvent:
    """Describe one attack and every defense applied to it."""

    round_number: int
    attacker: Human
    defender: Human
    attack_roll: int
    attack_total: int
    defense_target: int
    hit: bool
    dodged: bool = False
    blocked: bool = False
    raw_damage: int = 0
    armor_absorbed: int = 0
    damage: int = 0
    knockout: bool = False
    knockout_prevented: bool = False
    equipment_broken: list[str] = field(default_factory=list)
    weapon_name: str = "weapon"
    attack_style: str = "weapon"
    defense_bonus: int = 0
    dodge_chance: int = 0
    parried: bool = False
    riposted: bool = False
    reaction_chance: int = 0
    disarmed_weapon: str = ""
    counterattack: bool = False
    defense_reaction: DefenseReaction | None = None

@dataclass
class CombatResult:
    """Describe the final outcome of a bout."""

    winner: Human
    loser: Human
    reason: str
    rounds: int
    seed: int
    events: list[AttackEvent]
    actions: list[ActionEvent] = field(default_factory=list)
    streak_purse_award: int = 0

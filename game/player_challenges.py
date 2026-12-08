"""Resolve a player's challenge without depending on either presentation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from entities import Human
from world.scenes import Scene

from .challenges import ChallengeDecision

if TYPE_CHECKING:
    from .game_state import GameState


@dataclass(frozen=True)
class PlayerChallengeOutcome:
    """Describe the answer and any arena booking produced by one challenge."""

    opponent: Human
    origin: Scene
    decision: ChallengeDecision
    schedule_position: int | None


def issue_player_challenge(game: GameState, opponent: Human) -> PlayerChallengeOutcome:
    """Validate, answer, and possibly schedule one player-issued challenge."""
    origin = game.locations.location_of(game.player)
    if origin not in (game.rooms["stable"], game.rooms["arena_gate"]):
        raise RuntimeError(
            "Issue a challenge face-to-face in the Stable or through the Arena Gate clerk."
        )
    if origin is game.rooms["stable"] and game.locations.location_of(opponent) is not origin:
        raise RuntimeError(
            f"{opponent.name} is not in the Stable. Find them, or register the challenge "
            "at the Arena Gate."
        )
    if game.scheduled_position(game.player) is not None:
        raise RuntimeError("You already have a bout on the arena schedule.")
    if game.scheduled_position(opponent) is not None:
        raise RuntimeError(f"{opponent.name} is already committed to another bout.")

    decision = game.consider_challenge(game.player, opponent)
    position = game.schedule_bout(game.player, opponent) if decision.accepted else None
    return PlayerChallengeOutcome(opponent, origin, decision, position)

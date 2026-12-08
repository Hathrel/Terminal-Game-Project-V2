"""Decide whether an autonomous gladiator accepts a voluntary challenge."""

from dataclasses import dataclass
from enum import Enum

from entities import Human
from .equipment_assessment import equipment_gap


class ChallengeResponse(Enum):
    """Identify the reason behind a gladiator's answer."""

    EAGER = "eager"
    ACCEPTED = "accepted"
    RELUCTANT = "reluctant"
    TOO_INJURED = "too_injured"
    OUTMATCHED = "outmatched"
    UNAVAILABLE = "unavailable"
    RECENTLY_DECLINED = "recently_declined"


@dataclass(frozen=True)
class ChallengeDecision:
    """Report whether a challenge was accepted and why."""

    accepted: bool
    response: ChallengeResponse


class ChallengeService:
    """Apply health, experience, and personality to voluntary challenges."""

    EQUIPMENT_TOLERANCE = {
        "berserker": 70,
        "cowardly": 30,
        "opportunistic": 50,
        "balanced": 45
    }

    @classmethod
    def is_reasonable_target(cls, challenger: Human, opponent: Human) -> bool:
        """Return whether the challenger would initiate this visible gear mismatch."""
        disadvantage = equipment_gap(opponent, challenger)
        return disadvantage < cls.EQUIPMENT_TOLERANCE[challenger.personality]

    @classmethod
    def consider(cls, challenger: Human, opponent: Human) -> ChallengeDecision:
        if not opponent.conscious_alive:
            return ChallengeDecision(False, ChallengeResponse.UNAVAILABLE)

        health = opponent.current_health / opponent.max_health
        level_difference = challenger.progression.level - opponent.progression.level
        # Positive means the challenger is visibly better equipped than the
        # fighter deciding whether to accept.
        gear_difference = equipment_gap(challenger, opponent)
        equipment_tolerance = cls.EQUIPMENT_TOLERANCE[opponent.personality]

        if opponent.personality == "berserker":
            if level_difference >= 4 or gear_difference >= equipment_tolerance:
                return ChallengeDecision(False, ChallengeResponse.OUTMATCHED)
            return ChallengeDecision(True, ChallengeResponse.EAGER)

        if opponent.personality == "cowardly":
            if health < 0.8:
                return ChallengeDecision(False, ChallengeResponse.TOO_INJURED)
            if level_difference >= 2 or gear_difference >= equipment_tolerance:
                return ChallengeDecision(False, ChallengeResponse.OUTMATCHED)
            return ChallengeDecision(True, ChallengeResponse.RELUCTANT)

        if opponent.personality == "opportunistic":
            if health < 0.5 and level_difference >= 0:
                return ChallengeDecision(False, ChallengeResponse.TOO_INJURED)
            if level_difference >= 3 or gear_difference >= equipment_tolerance:
                return ChallengeDecision(False, ChallengeResponse.OUTMATCHED)
            if level_difference < 0:
                return ChallengeDecision(True, ChallengeResponse.EAGER)
            return ChallengeDecision(True, ChallengeResponse.ACCEPTED)

        if health < 0.5:
            return ChallengeDecision(False, ChallengeResponse.TOO_INJURED)
        if level_difference >= 3 or gear_difference >= equipment_tolerance:
            return ChallengeDecision(False, ChallengeResponse.OUTMATCHED)
        return ChallengeDecision(True, ChallengeResponse.ACCEPTED)

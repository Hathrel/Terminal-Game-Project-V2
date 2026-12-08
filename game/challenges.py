"""Decide whether an autonomous gladiator accepts a voluntary challenge."""

from dataclasses import dataclass
from enum import Enum

from entities import Human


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

    @staticmethod
    def consider(challenger: Human, opponent: Human) -> ChallengeDecision:
        if not opponent.conscious_alive:
            return ChallengeDecision(False, ChallengeResponse.UNAVAILABLE)

        health = opponent.current_health / opponent.max_health
        level_difference = challenger.progression.level - opponent.progression.level

        if opponent.personality == "berserker":
            if level_difference >= 4:
                return ChallengeDecision(False, ChallengeResponse.OUTMATCHED)
            return ChallengeDecision(True, ChallengeResponse.EAGER)

        if opponent.personality == "cowardly":
            if health < 0.8:
                return ChallengeDecision(False, ChallengeResponse.TOO_INJURED)
            if level_difference >= 2:
                return ChallengeDecision(False, ChallengeResponse.OUTMATCHED)
            return ChallengeDecision(True, ChallengeResponse.RELUCTANT)

        if opponent.personality == "opportunistic":
            if health < 0.5 and level_difference >= 0:
                return ChallengeDecision(False, ChallengeResponse.TOO_INJURED)
            if level_difference >= 3:
                return ChallengeDecision(False, ChallengeResponse.OUTMATCHED)
            if level_difference < 0:
                return ChallengeDecision(True, ChallengeResponse.EAGER)
            return ChallengeDecision(True, ChallengeResponse.ACCEPTED)

        if health < 0.5:
            return ChallengeDecision(False, ChallengeResponse.TOO_INJURED)
        if level_difference >= 3:
            return ChallengeDecision(False, ChallengeResponse.OUTMATCHED)
        return ChallengeDecision(True, ChallengeResponse.ACCEPTED)

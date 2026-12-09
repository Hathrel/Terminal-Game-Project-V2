"""Keep an autonomous arena bout alive across world turns."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from combat import ActionEvent, AttackEvent, CombatEngine, CombatResult, NPCController
from entities import Human


@dataclass
class ScheduledBout:
    """Reserve one future use of the sacred sands."""

    first: Human
    second: Human
    player_bout: bool = False
    called: bool = False
    organizer_bout: bool = False
    called_at: int | None = None
    report_deadline: int | None = None
    wagers: dict[UUID, BoutWager] = field(default_factory=dict)
    odds: dict[UUID, BettingOdds] = field(default_factory=dict)

    def call(self, world_turn: int, grace_turns: int = 2) -> None:
        """Notify both fighters and start their shared reporting clock."""
        self.called = True
        self.called_at = world_turn
        self.report_deadline = world_turn + grace_turns

    def postpone(self) -> None:
        """Suspend a call displaced by a higher-priority arena card."""
        self.called = False
        self.called_at = None
        self.report_deadline = None


@dataclass
class BoutWager:
    """Hold one spectator's accumulating stake on one fighter."""

    fighter_id: UUID
    amount: int


@dataclass(frozen=True)
class BettingOdds:
    """Lock the profit returned for each unit staked at bout opening."""

    numerator: int
    denominator: int

    @property
    def label(self) -> str:
        return f"{self.numerator}:{self.denominator}"

    def payout(self, stake: int) -> int:
        """Return the original stake plus winnings, rounded down to whole coins."""
        return stake + max(1, stake * self.numerator // self.denominator)


@dataclass
class PlayerBout:
    """Expose a player fight to the same living world as any other bout."""

    engine: CombatEngine
    spectator_rounds: dict[UUID, int] = field(default_factory=dict)
    spectator_experience: dict[UUID, int] = field(default_factory=dict)
    wagers: dict[UUID, BoutWager] = field(default_factory=dict)
    odds: dict[UUID, BettingOdds] = field(default_factory=dict)

    @property
    def first(self) -> Human:
        return self.engine.first

    @property
    def second(self) -> Human:
        return self.engine.second

    @property
    def result(self) -> CombatResult | None:
        return self.engine.result


@dataclass
class ActiveBout:
    """Own a running NPC fight while both fighters occupy the sands."""

    engine: CombatEngine
    first_controller: NPCController
    second_controller: NPCController
    observed_rounds: int = 0
    observation_interval: int = 0
    spectator_rounds: dict[UUID, int] = field(default_factory=dict)
    spectator_experience: dict[UUID, int] = field(default_factory=dict)
    wagers: dict[UUID, BoutWager] = field(default_factory=dict)
    odds: dict[UUID, BettingOdds] = field(default_factory=dict)

    def __post_init__(self):
        if self.observation_interval not in (3, 4):
            self.observation_interval = 3 + (self.engine.seed % 2)

    @property
    def first(self) -> Human:
        return self.engine.first

    @property
    def second(self) -> Human:
        return self.engine.second

    @property
    def result(self) -> CombatResult | None:
        return self.engine.result

    def advance(self) -> tuple[list[AttackEvent], list[ActionEvent]]:
        """Resolve one round, leaving the bout active if neither fighter has won."""
        action_start = len(self.engine.actions)
        attacks = self.engine.resolve_round(
            self.first_controller.choose_turn(self.first, self.second),
            self.second_controller.choose_turn(self.second, self.first)
        )
        return attacks, self.engine.actions[action_start:]

    def record_observed_round(self) -> bool:
        """Record watched combat time and report when one world turn has elapsed."""
        self.observed_rounds += 1
        if self.observed_rounds < self.observation_interval:
            return False
        self.observed_rounds -= self.observation_interval
        self.observation_interval = 7 - self.observation_interval
        return True

"""Keep an autonomous arena bout alive across world turns."""

from dataclasses import dataclass

from combat import ActionEvent, AttackEvent, CombatEngine, CombatResult, NPCController
from entities import Human


@dataclass
class ScheduledBout:
    """Reserve one future use of the sacred sands."""

    first: Human
    second: Human
    player_bout: bool = False
    called: bool = False


@dataclass
class ActiveBout:
    """Own a running NPC fight while both fighters occupy the sands."""

    engine: CombatEngine
    first_controller: NPCController
    second_controller: NPCController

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

"""Run repeatable baseline fights for combat balancing."""

from dataclasses import dataclass
from statistics import mean, median

from combat import CombatEngine, NPCController, Personality
from entities import Human
from equipment.materials import Bronze
from equipment.weapons import Dagger
from utils import Controller_Type, WeaponSlot

@dataclass
class SimulationReport:
    fights: int
    mean_rounds: float
    median_rounds: float
    minimum_rounds: int
    maximum_rounds: int
    outcomes: dict[str, int]

def run_baseline(fights: int = 100, starting_seed: int = 1) -> SimulationReport:
    """Run equally equipped balanced fighters through repeatable bouts."""
    if fights < 1:
        raise ValueError("At least one fight is required.")

    round_counts: list[int] = []
    outcomes: dict[str, int] = {}
    for offset in range(fights):
        first = _create_fighter(f"First {offset}")
        second = _create_fighter(f"Second {offset}")
        controller = NPCController(Personality.BALANCED)
        result = CombatEngine(first, second, starting_seed + offset).run(
            controller.choose_turn,
            controller.choose_turn
        )
        round_counts.append(result.rounds)
        outcomes[result.reason] = outcomes.get(result.reason, 0) + 1

    return SimulationReport(
        fights,
        mean(round_counts),
        median(round_counts),
        min(round_counts),
        max(round_counts),
        outcomes
    )

def _create_fighter(name: str) -> Human:
    fighter = Human(name, 20, Controller_Type.AI)
    dagger = Dagger("Dagger", Bronze())
    fighter.inventory.add(dagger)
    fighter.inventory.equip_weapon(dagger, WeaponSlot.MAIN_HAND)
    return fighter

if __name__ == "__main__":
    print(run_baseline())

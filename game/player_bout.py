"""Advance a player bout one UI-selected round at a time."""

from __future__ import annotations

from dataclasses import dataclass

from combat import ActionEvent, AttackEvent, CombatChoice, CombatEngine, CombatResult, NPCController
from world.scenes import Direction

from .bouts import PlayerBout
from .game_state import ArenaSands, GameState, PERSONALITY_MAP
from .logging_config import app_logger


@dataclass(frozen=True)
class PlayerRound:
    """The structured result of one clickable combat choice."""

    actions: tuple[ActionEvent, ...]
    attacks: tuple[AttackEvent, ...]
    result: CombatResult | None


class PlayerBoutSession:
    """Own a live player bout while leaving input and drawing to the interface."""

    def __init__(self, game: GameState, opponent, seed: int | None = None, scheduled=None):
        self.game = game
        self.player = game.player
        self.opponent = opponent
        self.engine = CombatEngine(self.player, opponent, seed)
        self.bout = PlayerBout(
            self.engine,
            wagers=scheduled.wagers if scheduled is not None else {},
            odds=(
                scheduled.odds if scheduled is not None
                else game._opening_odds(self.player, opponent)
            )
        )
        self.game.player_bout = self.bout
        self.npc = NPCController(PERSONALITY_MAP[opponent.personality])
        self.world_turns = 0
        self._next_world_turn = 4
        self._next_interval = 3
        self._finalized = False

    @classmethod
    def from_called_bout(cls, game: GameState, seed: int | None = None) -> PlayerBoutSession:
        """Validate the arena queue and move its called pair onto the sands."""
        if game.live_bout is not None:
            raise RuntimeError("Another bout still occupies the sacred sands.")
        if not game.bout_queue or game.player not in (
            game.bout_queue[0].first,
            game.bout_queue[0].second
        ):
            raise RuntimeError("Your bout has not yet reached the front of the schedule.")
        scheduled = game.bout_queue[0]
        if not scheduled.called:
            raise RuntimeError("Your bout is next, but the arena officials have not called it yet.")
        if (
            scheduled.report_deadline is not None
            and game._world_turn_number() > scheduled.report_deadline
        ):
            game._expire_overdue_bout()
            raise RuntimeError("The reporting deadline has passed. The bout was forfeited.")
        gate = game.rooms["arena_gate"]
        if game.locations.location_of(game.player) is not gate:
            raise RuntimeError("Report to the Arena Gate before entering your called bout.")
        opponent = scheduled.second if scheduled.first is game.player else scheduled.first
        if game.locations.location_of(opponent) is not gate:
            raise RuntimeError(f"{opponent.name} has not yet reached the Arena Gate.")
        if not game.player.conscious_alive or not opponent.conscious_alive:
            raise RuntimeError("Both fighters must be conscious before entering the sands.")

        game.bout_queue.pop(0)
        sands = game.rooms["sands"]
        assert isinstance(sands, ArenaSands)
        sands.active_bout = True
        sands.admit(game.player, opponent)
        game.locations.move(game.player, Direction.NORTH)
        game.locations.move(opponent, Direction.NORTH)
        app_logger().info("Player bout entered sands player=%s opponent=%s", game.player.name, opponent.name)
        return cls(game, opponent, seed, scheduled)

    @property
    def complete(self) -> bool:
        return self.engine.complete

    @property
    def result(self) -> CombatResult | None:
        return self.engine.result

    def advance(self, player_choice: CombatChoice) -> PlayerRound:
        """Resolve one round and finish world consequences when the bout ends."""
        if self.complete:
            raise RuntimeError("This bout is already complete.")
        action_start = len(self.engine.actions)
        attacks = self.engine.resolve_round(
            player_choice,
            self.npc.choose_turn(self.opponent, self.player)
        )
        actions = tuple(self.engine.actions[action_start:])
        self.game._award_gallery_experience(self.bout)

        if not self.engine.complete and self.engine.round_number >= self._next_world_turn:
            self.game.advance_time()
            self.world_turns += 1
            self._next_world_turn += self._next_interval
            self._next_interval = 4 if self._next_interval == 3 else 3

        if self.engine.complete:
            self._finalize()
        return PlayerRound(actions, tuple(attacks), self.engine.result)

    def _finalize(self) -> None:
        if self._finalized:
            return
        self._finalized = True
        result = self.engine.result
        assert result is not None
        self.game._apply_fight_result(result)
        self.game._award_gallery_luck_bonus(self.bout)
        self.game._settle_wagers(self.bout, result)
        self.game.player_bout = None
        sands = self.game.rooms["sands"]
        assert isinstance(sands, ArenaSands)
        sands.active_bout = False
        for fighter in (self.player, self.opponent):
            if self.game.locations.location_of(fighter) is sands:
                self.game.locations.move(fighter, Direction.SOUTH)
            if (
                (not fighter.alive or fighter.retired)
                and self.game.locations.location_of(fighter) is not None
            ):
                self.game.locations.remove(fighter)
        if self.world_turns == 0:
            self.game.advance_time()

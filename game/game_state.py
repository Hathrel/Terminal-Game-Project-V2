"""Coordinate locations, careers, combat, time, and world actions."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from random import choice, randint

from combat import CombatAction, CombatChoice, CombatEngine, CombatResult, NPCController, Personality
from entities import Human, Item, Weapon
from equipment.materials import Bronze
from equipment.weapons import Dagger, Fists
from utils import Controller_Type, Name_Generator, Stat_Enum, WeaponSlot
from world import TimeKeeping
from world.scenes import Direction, LocationManager, Scene
from .activities import ActivityType, Observation, WorldActivity
from .bouts import ActiveBout, ScheduledBout
from .catalog import create_catalog
from .challenges import ChallengeService
from .events import EventLog, WorldEvent
from .logging_config import app_logger

PlayerChooser = Callable[[Human, Human], CombatAction | CombatChoice]
RoundObserver = Callable[[list], None]

PERSONALITY_MAP: dict[str, Personality] = {
    "berserker": Personality.BERSERKER,
    "cowardly": Personality.COWARDLY,
    "opportunistic": Personality.OPPORTUNISTIC,
    "balanced": Personality.BALANCED
}

STABLE_REST_BASE = 25
INFIRMARY_ATTENDANT_BONUS = 25
PASSIVE_RECOVERY = 1
PREFERRED_STABLE_POPULATION = 8
NEWCOMER_BASE_CHANCE = 2
MAX_NEWCOMERS_PER_ROUND = 4
STREAK_PURSE_PER_WIN = 15

class ArenaSands(Scene):
    """The exclusive location in which one bout occurs at a time."""

    def __init__(self):
        super().__init__(
            "Sacred Arena Sands",
            "White sand blazes beneath the open sky, scarred by sandals and darkened "
            "where rakes could not quite hide old blood. Tier upon tier of faces rises "
            "around the killing ground, and the crowd's roar presses against you like heat."
        )
        self.active_bout = False
        self._admitted: set = set()

    def admit(self, *entities):
        """Authorize specific fighters to cross the guarded arena threshold."""
        self._admitted.update(entity.id for entity in entities)

    def can_enter(self, entity, origin) -> bool:
        return (
            self.contains(entity)
            or entity.id in self._admitted and len(self.occupants) < 2
        )

    def on_enter(self, entity, origin):
        self._admitted.discard(entity.id)

class GameState:
    """Own the playable state and coordinate otherwise isolated systems."""

    def __init__(self, player: Human, gladiators: list[Human] | None = None):
        self.player = player
        self.gladiators = gladiators if gladiators is not None else [player]
        if player not in self.gladiators:
            self.gladiators.insert(0, player)

        self.locations = LocationManager()
        self.rooms = self._create_rooms()
        self.events = EventLog()
        self.catalog = create_catalog()
        self.finished = False
        self._advancing = False
        self.active_bout: ActiveBout | None = None
        self.bout_queue: list[ScheduledBout] = []
        self._activities: list[WorldActivity] = []
        self.challenge_cooldowns: dict[tuple, int] = {}
        self.pending_player_challenges: list[Human] = []

    @classmethod
    def new(cls, player_name: str, age: int = 20, npc_count: int = 7) -> GameState:
        """Create a new world with a player and autonomous opponents."""
        TimeKeeping.reset()
        Name_Generator.used_names = [player_name]
        player = Human(
            player_name,
            age,
            Controller_Type.PLAYER,
            TimeKeeping.season(True),
            personality="balanced"
        )
        game = cls(player)
        game._equip_starting_weapon(player)
        game.locations.place(player, game.rooms["stable"])

        for _ in range(max(npc_count, 1)):
            game.add_new_gladiator()

        game._record("arrival", f"{player.name} entered the gladiator stable.", player)
        app_logger().info("Created new career player=%s opponents=%s", player.name, npc_count)
        return game

    @classmethod
    def new_game_plus(
        cls,
        retired_game: GameState,
        reset_age: int = 20,
        npc_count: int = 7
    ) -> GameState:
        """Begin a harder world around a retired player while preserving their career."""
        player = retired_game.player
        if not player.retired or not player.alive:
            raise ValueError("New Game+ requires a living, retired player gladiator.")

        TimeKeeping.reset()
        Name_Generator.used_names = [player.name]
        player.age = reset_age
        player._birth_season = TimeKeeping.season(True)
        player.entry_season = TimeKeeping.season(True)
        player.retired = False
        player.conscious = True
        player.is_defending = False
        player.disarmed_weapon_id = None
        player.current_health = player.max_health
        player.annual_fights = 0
        player.archive_eligible = True
        TimeKeeping._register(player, player._birth_season)

        game = cls(player)
        game.locations.place(player, game.rooms["stable"])
        for _ in range(max(npc_count, 1)):
            fighter = game.add_new_gladiator()
            level_advantage = randint(1, 3)
            target_level = player.progression.level + level_advantage
            player_stats = player.stats.as_dict()
            strengthened = {
                name: max(value, fighter.stats.as_dict()[name])
                for name, value in player_stats.items()
            }
            preferred = {
                "berserker": "strength",
                "cowardly": "fortitude",
                "opportunistic": "dexterity",
                "balanced": "agility"
            }[fighter.personality]
            strengthened[preferred] += level_advantage
            fighter.stats.restore(strengthened)
            fighter.progression.restore(target_level, randint(0, 75), 0)
            fighter.current_health = fighter.max_health

        game._record(
            "arrival",
            f"{player.name} returned to the stable for a new campaign.",
            player
        )
        app_logger().info(
            "Created New Game+ player=%s level=%s reset_age=%s opponents=%s",
            player.name,
            player.progression.level,
            reset_age,
            npc_count
        )
        return game

    def _create_rooms(self) -> dict[str, Scene]:
        stable = Scene(
            "Gladiator Stable",
            "A low stone vault holds rows of straw pallets and battered footchests. "
            "Lamplight trembles over old weapon scars in the walls; the air carries "
            "sweat, leather, and the quiet scrape of men tending their gear."
        )
        arena_gate = Scene(
            "Arena Gate",
            "An iron-bound gate fills the northern arch. Fine sand grits beneath your "
            "sandals, shaken loose whenever the crowd thunders beyond the bars, while "
            "guards wait beside the chains that raise the portcullis."
        )
        sands = ArenaSands()
        market = Scene(
            "Equipment Market",
            "Striped awnings shade racks of bronze and leather. Oil, hot metal, and "
            "charcoal mingle in the air as a merchant watches every hand that passes "
            "near his wares."
        )
        training = Scene(
            "Training Yard",
            "Dust hangs above a hard-packed yard enclosed by sun-warmed walls. A scarred "
            "practice post leans at its center, surrounded by splintered shields and the "
            "steady thud of distant drills."
        )
        infirmary = Scene(
            "Infirmary",
            "Narrow cots line a cool, limewashed chamber. Bundles of bitter herbs hang "
            "from the rafters, unable to mask the sharper smells of vinegar, blood, and "
            "freshly boiled linen."
        )
        gallery = Scene(
            "Spectator Gallery",
            "Stone benches descend toward the arena far below. Sunlight flashes on helmets "
            "and raised cups while vendors, gamblers, and citizens merge into a restless "
            "murmur that can become a roar without warning."
        )

        stable.connect(arena_gate, Direction.NORTH)
        arena_gate.connect(sands, Direction.NORTH)
        arena_gate.connect(gallery, Direction.UP)
        stable.connect(market, Direction.EAST)
        stable.connect(training, Direction.WEST)
        stable.connect(infirmary, Direction.SOUTH)

        return {
            "stable": stable,
            "arena_gate": arena_gate,
            "sands": sands,
            "market": market,
            "training": training,
            "infirmary": infirmary,
            "gallery": gallery
        }

    @property
    def active_gladiators(self) -> list[Human]:
        return [fighter for fighter in self.gladiators if fighter.alive and not fighter.retired]

    @property
    def opponents(self) -> list[Human]:
        return [fighter for fighter in self.active_gladiators if fighter is not self.player]

    def add_new_gladiator(self) -> Human:
        """Generate, equip, and place an autonomous gladiator."""
        personality = choice(list(PERSONALITY_MAP))
        fighter = Human(
            Name_Generator.assign_name(),
            randint(18, 35),
            Controller_Type.AI,
            TimeKeeping.season(True),
            personality=personality
        )
        self._equip_starting_weapon(fighter)
        self.gladiators.append(fighter)
        self.locations.place(fighter, self.rooms["stable"])
        self._record("arrival", f"{fighter.name} joined the stable.", fighter)
        return fighter

    def move_player(self, direction: Direction) -> Scene:
        """Move the player one connected room and advance the world."""
        origin = self.locations.location_of(self.player)
        assert origin is not None
        if origin.get_exit(direction) is self.rooms["sands"]:
            raise RuntimeError(
                "Arena guards bar the way onto the sands. Fight through a sanctioned "
                "challenge, or stay at the gate and 'watch' the current bout."
            )
        self.locations.move(self.player, direction)
        self.advance_time()
        location = self.locations.location_of(self.player)
        assert location is not None
        return location

    def train(self, fighter: Human | None = None) -> int:
        """Award safe training experience and advance world time."""
        target = fighter if fighter is not None else self.player
        if self.locations.location_of(target) is not self.rooms["training"]:
            raise RuntimeError("Training is only available in the Training Yard.")
        levels = self._complete_training(target)
        self.advance_time()
        return levels

    def rest(self, fighter: Human | None = None) -> int:
        """Recover health and advance world time."""
        target = fighter if fighter is not None else self.player
        if self.locations.location_of(target) not in (
            self.rooms["stable"], self.rooms["infirmary"]
        ):
            raise RuntimeError("Rest is only available in the Stable or Infirmary.")
        before = target.current_health
        self._complete_rest(target)
        self.advance_time()
        return target.current_health - before

    def buy(self, catalog_index: int) -> bool:
        """Purchase a catalog item while visiting the market."""
        if self.locations.location_of(self.player) is not self.rooms["market"]:
            raise RuntimeError("Purchases are only available in the Equipment Market.")
        if catalog_index < 0 or catalog_index >= len(self.catalog):
            return False
        item = self.catalog[catalog_index]
        if self.player.inventory.buy(item):
            self._record("purchase", f"{self.player.name} purchased {item.name}.", self.player)
            return True
        return False

    def sell(self, item: Item) -> bool:
        """Sell an exact item while visiting the market."""
        if self.locations.location_of(self.player) is not self.rooms["market"]:
            raise RuntimeError("Sales are only available in the Equipment Market.")
        if self.player.inventory.sell(item):
            if self.player.disarmed_weapon_id == item.id:
                self.player.disarmed_weapon_id = None
            self._record("sale", f"{self.player.name} sold {item.name}.", self.player)
            return True
        return False

    def fight(
        self,
        opponent: Human,
        player_chooser: PlayerChooser | None = None,
        seed: int | None = None,
        observer: RoundObserver | None = None
    ) -> CombatResult:
        """Run one exclusive arena bout and apply its world consequences."""
        sands = self.rooms["sands"]
        assert isinstance(sands, ArenaSands)
        if sands.active_bout or self.active_bout is not None:
            raise RuntimeError("The sacred sands are already occupied by a bout.")
        if opponent not in self.opponents:
            raise ValueError("That gladiator is not available to fight.")
        if not self.player.conscious_alive:
            raise RuntimeError("The player cannot fight in their current condition.")

        gate = self.rooms["arena_gate"]
        if self.locations.location_of(self.player) is not gate:
            raise RuntimeError("Report to the Arena Gate before entering a bout.")
        if self.locations.location_of(opponent) is not gate:
            raise RuntimeError(f"{opponent.name} has not reached the Arena Gate.")

        sands.active_bout = True
        sands.admit(self.player, opponent)
        self.locations.move(self.player, Direction.NORTH)
        self.locations.move(opponent, Direction.NORTH)
        world_turns = 0

        try:
            engine = CombatEngine(self.player, opponent, seed)
            npc = NPCController(PERSONALITY_MAP[opponent.personality])
            player_action = player_chooser if player_chooser is not None else NPCController().choose_turn
            next_world_turn = 4
            next_interval = 3

            def observe_round(events):
                nonlocal world_turns, next_world_turn, next_interval
                if observer is not None:
                    observer(events)
                if engine.round_number >= next_world_turn:
                    self.advance_time()
                    world_turns += 1
                    next_world_turn += next_interval
                    next_interval = 4 if next_interval == 3 else 3

            result = engine.run(player_action, npc.choose_turn, observer=observe_round)
            self._apply_fight_result(result)
        finally:
            sands.active_bout = False
            for fighter in (self.player, opponent):
                if self.locations.location_of(fighter) is sands:
                    self.locations.move(fighter, Direction.SOUTH)
                if (not fighter.alive or fighter.retired) and self.locations.location_of(fighter) is not None:
                    self.locations.remove(fighter)

        if world_turns == 0:
            self.advance_time()
        return result

    def simulate_npc_bout(self, first: Human, second: Human, seed: int | None = None) -> CombatResult:
        """Resolve an autonomous bout without player involvement."""
        sands = self.rooms["sands"]
        assert isinstance(sands, ArenaSands)
        if sands.active_bout:
            raise RuntimeError("The sacred sands are already occupied by a bout.")
        if first is second or first not in self.opponents or second not in self.opponents:
            raise ValueError("Both fighters must be available NPC gladiators.")

        gate = self.rooms["arena_gate"]
        if self.locations.location_of(first) is not gate or self.locations.location_of(second) is not gate:
            raise RuntimeError("Both gladiators must reach the Arena Gate before their bout.")
        sands.active_bout = True

        sands.admit(first, second)
        for fighter in (first, second):
            self.locations.move(fighter, Direction.NORTH)

        try:
            first_controller = NPCController(PERSONALITY_MAP[first.personality])
            second_controller = NPCController(PERSONALITY_MAP[second.personality])
            result = CombatEngine(first, second, seed).run(
                first_controller.choose_turn,
                second_controller.choose_turn
            )
            self._apply_fight_result(result)
        finally:
            sands.active_bout = False
            for fighter in (first, second):
                if self.locations.location_of(fighter) is sands:
                    self.locations.move(fighter, Direction.SOUTH)
                if (not fighter.alive or fighter.retired) and self.locations.location_of(fighter) is not None:
                    self.locations.remove(fighter)

        return result

    def retire_player(self) -> bool:
        """Retire through age or purchase the player's freedom."""
        cost = self.freedom_cost(self.player)
        if self.player.age < 50 and self.player.inventory.money < cost:
            return False
        if self.player.age < 50:
            self.player.inventory.money -= cost
        self.player.retired = True
        TimeKeeping._unregister(self.player)
        if self.locations.location_of(self.player) is not None:
            self.locations.remove(self.player)
        self.finished = True
        self._record("retirement", f"{self.player.name} retired from the arena.", self.player)
        app_logger().info(
            "Player retired name=%s age=%s record=%s-%s",
            self.player.name, self.player.age, self.player.wins, self.player.losses
        )
        return True

    @staticmethod
    def freedom_cost(fighter: Human) -> int:
        """Return a declining buyout cost that reaches zero at age fifty."""
        return max(0, (50 - fighter.age) * 20)

    def advance_time(self, actions: int = 1):
        """Advance the calendar and every autonomous life in the arena."""
        app_logger().debug(
            "Advance world actions=%s from=%s", actions, TimeKeeping.snapshot()
        )
        if self._advancing:
            TimeKeeping.advance_time(actions)
            return

        self._advancing = True
        starting_year = TimeKeeping.year()
        try:
            for _ in range(max(actions, 0)):
                ages_before = {
                    fighter.id: fighter.age for fighter in self.active_gladiators
                }
                TimeKeeping.advance_time()
                birthdays = [
                    fighter for fighter in self.active_gladiators
                    if fighter.age > ages_before.get(fighter.id, fighter.age)
                ]
                self._process_birthdays(birthdays)
                self._apply_passive_recovery()
                now = self._world_turn_number()
                self.challenge_cooldowns = {
                    pair: expiry for pair, expiry in self.challenge_cooldowns.items()
                    if expiry > now
                }
                player_location = self.locations.location_of(self.player)
                self.pending_player_challenges = [
                    fighter for fighter in self.pending_player_challenges
                    if fighter.conscious_alive
                    and not fighter.retired
                    and self.locations.location_of(fighter) is player_location
                ]
                bout_was_active = self.active_bout is not None
                if bout_was_active:
                    self._advance_active_bout()

                acted = self._try_npc_challenge()
                self._run_npc_routines(acted)

                sands = self.rooms["sands"]
                assert isinstance(sands, ArenaSands)
                if not bout_was_active and self.active_bout is None and not sands.active_bout:
                    self._start_next_scheduled_bout()

                self._consider_npc_retirement()

            if TimeKeeping.year() != starting_year:
                self._check_annual_quotas()
        finally:
            self._advancing = False
            app_logger().debug("World advanced to=%s", TimeKeeping.snapshot())

    def observed_activities(self) -> list[WorldActivity]:
        """Return and clear transient activities the player could perceive."""
        activities = [
            activity for activity in self._activities
            if activity.observation != Observation.UNSEEN
        ]
        self._activities.clear()
        return activities

    def active_bout_status(self) -> ActiveBout | None:
        """Return the single bout currently occupying the sacred sands."""
        return self.active_bout

    def schedule_bout(self, first: Human, second: Human) -> int:
        """Add an accepted challenge to the finite arena schedule."""
        if first is second:
            raise ValueError("A gladiator cannot be scheduled to fight itself.")
        scheduled = {
            fighter
            for bout in self.bout_queue
            for fighter in (bout.first, bout.second)
        }
        if self.active_bout is not None:
            scheduled.update((self.active_bout.first, self.active_bout.second))
        if first in scheduled or second in scheduled:
            raise RuntimeError("One of those gladiators is already committed to a scheduled bout.")
        if first not in self.active_gladiators or second not in self.active_gladiators:
            raise RuntimeError("Both gladiators must have active careers to schedule a bout.")
        self.bout_queue.append(ScheduledBout(
            first,
            second,
            first is self.player or second is self.player
        ))
        app_logger().info(
            "Scheduled bout position=%s first=%s second=%s",
            len(self.bout_queue), first.name, second.name
        )
        return len(self.bout_queue)

    def consider_challenge(self, challenger: Human, opponent: Human):
        """Resolve a challenge and remember a refusal for the challenger."""
        from .challenges import ChallengeDecision, ChallengeResponse

        key = (challenger.id, opponent.id)
        if self.challenge_cooldowns.get(key, 0) > self._world_turn_number():
            return ChallengeDecision(False, ChallengeResponse.RECENTLY_DECLINED)
        decision = ChallengeService.consider(challenger, opponent)
        app_logger().debug(
            "Challenge challenger=%s opponent=%s response=%s",
            challenger.name, opponent.name, decision.response.value
        )
        if not decision.accepted:
            self._remember_rejection(challenger, opponent)
        return decision

    def respond_to_challenge(self, challenger: Human, accepted: bool) -> int | None:
        """Let the player accept or refuse an NPC's outstanding challenge."""
        if challenger not in self.pending_player_challenges:
            raise RuntimeError(f"{challenger.name} has not offered you a challenge.")
        self.pending_player_challenges.remove(challenger)
        if not accepted:
            self._remember_rejection(challenger, self.player)
            return None
        return self.schedule_bout(challenger, self.player)

    def _remember_rejection(self, challenger: Human, opponent: Human):
        self.challenge_cooldowns[(challenger.id, opponent.id)] = (
            self._world_turn_number() + 8
        )

    @staticmethod
    def _world_turn_number() -> int:
        snapshot = TimeKeeping.snapshot()
        return ((snapshot["year"] * 4 + snapshot["season"]) * 10) + snapshot["turn"]

    def scheduled_position(self, fighter: Human) -> int | None:
        for position, bout in enumerate(self.bout_queue, 1):
            if fighter in (bout.first, bout.second):
                return position
        return None

    def begin_player_bout(
        self,
        player_chooser: PlayerChooser,
        observer: RoundObserver | None = None,
        seed: int | None = None
    ) -> CombatResult:
        """Begin the called player bout from the gate when the sands are free."""
        if self.active_bout is not None:
            raise RuntimeError("Another bout still occupies the sacred sands.")
        if not self.bout_queue or self.player not in (
            self.bout_queue[0].first,
            self.bout_queue[0].second
        ):
            raise RuntimeError("Your bout has not yet reached the front of the schedule.")
        if not self.bout_queue[0].called:
            raise RuntimeError("Your bout is next, but the arena officials have not called it yet.")
        if self.locations.location_of(self.player) is not self.rooms["arena_gate"]:
            raise RuntimeError("Report to the Arena Gate before entering your called bout.")
        scheduled = self.bout_queue.pop(0)
        opponent = scheduled.second if scheduled.first is self.player else scheduled.first
        if self.locations.location_of(opponent) is not self.rooms["arena_gate"]:
            self.bout_queue.insert(0, scheduled)
            raise RuntimeError(f"{opponent.name} has not yet reached the Arena Gate.")
        return self.fight(opponent, player_chooser, seed, observer)

    def watch_bout(self) -> ActiveBout:
        """Spend one world action watching the current bout from outside the sands."""
        location = self.locations.location_of(self.player)
        if location not in (self.rooms["arena_gate"], self.rooms["gallery"]):
            raise RuntimeError("Watch the sacred sands from the Arena Gate or Spectator Gallery.")
        if self.active_bout is None:
            raise RuntimeError("The sacred sands are empty. There is no bout to watch.")
        bout = self.active_bout
        self.advance_time()
        return bout

    def start_npc_bout(
        self,
        first: Human,
        second: Human,
        seed: int | None = None
    ) -> ActiveBout:
        """Put two NPCs on the finite arena sands and leave their bout running."""
        sands = self.rooms["sands"]
        assert isinstance(sands, ArenaSands)
        if sands.active_bout or self.active_bout is not None:
            raise RuntimeError("The sacred sands are already occupied by a bout.")
        if first is second or first not in self.opponents or second not in self.opponents:
            raise ValueError("Both fighters must be available NPC gladiators.")
        if not first.conscious_alive or not second.conscious_alive:
            raise RuntimeError("Both gladiators must be conscious before entering the sands.")

        gate = self.rooms["arena_gate"]
        if self.locations.location_of(first) is not gate or self.locations.location_of(second) is not gate:
            raise RuntimeError("Both gladiators must reach the Arena Gate before their bout.")

        sands.active_bout = True
        sands.admit(first, second)
        self.locations.move(first, Direction.NORTH)
        self.locations.move(second, Direction.NORTH)

        self.active_bout = ActiveBout(
            CombatEngine(first, second, seed),
            NPCController(PERSONALITY_MAP[first.personality]),
            NPCController(PERSONALITY_MAP[second.personality])
        )
        return self.active_bout

    def _advance_active_bout(self):
        bout = self.active_bout
        if bout is None:
            return
        rounds = randint(3, 4)
        for _ in range(rounds):
            attacks, actions = bout.advance()
            self._emit_activity(
                ActivityType.BOUT_ROUND,
                bout.first,
                origin=self.rooms["sands"],
                target=bout.second,
                detail=str(bout.engine.round_number),
                attacks=tuple(attacks),
                actions=tuple(actions)
            )
            if bout.result is not None:
                self._finish_active_bout(bout)
                break

    def _finish_active_bout(self, bout: ActiveBout):
        result = bout.result
        assert result is not None
        sands = self.rooms["sands"]
        assert isinstance(sands, ArenaSands)

        self._apply_fight_result(result)
        self._emit_activity(
            ActivityType.BOUT_RESULT,
            result.winner,
            origin=sands,
            target=result.loser,
            detail=result.reason,
            amount=result.streak_purse_award
        )

        sands.active_bout = False
        self.active_bout = None
        gate = self.rooms["arena_gate"]
        for fighter in (bout.first, bout.second):
            if self.locations.location_of(fighter) is sands:
                self.locations.move(fighter, Direction.SOUTH)
            if fighter.alive and not fighter.retired:
                self._emit_activity(
                    ActivityType.LEAVE_SANDS,
                    fighter,
                    origin=sands,
                    destination=gate,
                    detail=(
                        "winner" if fighter is result.winner
                        else f"loser:{result.reason}"
                    )
                )
            elif self.locations.location_of(fighter) is not None:
                self.locations.remove(fighter)

    def _try_npc_challenge(self) -> set:
        """Let co-located NPCs initiate one voluntary bout."""
        if randint(1, 100) > 40:
            return set()

        unavailable = {
            fighter
            for bout in self.bout_queue
            for fighter in (bout.first, bout.second)
        }
        if self.active_bout is not None:
            unavailable.update((self.active_bout.first, self.active_bout.second))
        unavailable.update(self.pending_player_challenges)

        meeting_rooms = (self.rooms["stable"], self.rooms["arena_gate"])
        possible_rooms = [
            room for room in meeting_rooms
            if len([
                occupant for occupant in room.occupants
                if isinstance(occupant, Human)
                and occupant is not self.player
                and occupant.conscious_alive
                and occupant not in unavailable
            ]) >= 1
            and (
                room is self.rooms["arena_gate"]
                or len([
                    occupant for occupant in room.occupants
                    if isinstance(occupant, Human)
                    and occupant.conscious_alive
                    and occupant not in unavailable
                ]) >= 2
            )
        ]
        if not possible_rooms:
            return set()

        room = choice(possible_rooms)
        fighters = [
            occupant for occupant in room.occupants
            if isinstance(occupant, Human)
            and occupant is not self.player
            and occupant.conscious_alive
            and occupant not in unavailable
        ]
        challenger = choice(fighters)
        challenge_drive = {
            "berserker": 85,
            "cowardly": 25,
            "opportunistic": 60,
            "balanced": 50
        }[challenger.personality]
        if randint(1, 100) > challenge_drive:
            return set()

        target_pool = (
            self.active_gladiators
            if room is self.rooms["arena_gate"]
            else list(room.occupants)
        )
        possible_opponents = [
            fighter for fighter in target_pool
            if isinstance(fighter, Human)
            if fighter is not challenger
            and fighter.conscious_alive
            and fighter not in unavailable
            and abs(
                fighter.progression.level - challenger.progression.level
            ) <= 2
            and self.challenge_cooldowns.get(
                (challenger.id, fighter.id), 0
            ) <= self._world_turn_number()
        ]
        if not possible_opponents:
            return set()
        target_scores = {
            fighter: self._challenge_target_score(challenger, fighter)
            for fighter in possible_opponents
        }
        app_logger().debug(
            "Challenge target scores challenger=%s candidates=%s",
            challenger.name,
            ", ".join(
                f"{fighter.name}:{target_scores[fighter]}(purse={fighter.streak_purse})"
                for fighter in possible_opponents
            )
        )
        best_score = max(target_scores.values())
        opponent = choice([
            fighter for fighter in possible_opponents
            if target_scores[fighter] == best_score
        ])
        opponent_location = self.locations.location_of(opponent)
        remote_destination = (
            opponent_location
            if room is self.rooms["arena_gate"] and opponent_location is not room
            else None
        )
        if opponent is self.player:
            self.pending_player_challenges.append(challenger)
            self._emit_activity(
                ActivityType.CHALLENGE,
                challenger,
                origin=room,
                destination=remote_destination,
                target=opponent,
                detail="awaiting_player"
            )
            return {challenger.id, opponent.id}

        decision = self.consider_challenge(challenger, opponent)

        self._emit_activity(
            ActivityType.CHALLENGE,
            challenger,
            origin=room,
            destination=remote_destination,
            target=opponent,
            detail=decision.response.value
        )
        acted = {challenger.id, opponent.id}
        if not decision.accepted:
            return acted

        position = self.schedule_bout(challenger, opponent)
        self._emit_activity(
            ActivityType.BOUT_SCHEDULED,
            challenger,
            origin=room,
            destination=remote_destination,
            target=opponent,
            detail=str(position)
        )
        return acted

    @staticmethod
    def _challenge_target_score(challenger: Human, opponent: Human) -> int:
        """Balance experience, visible condition, and streak money when choosing a target."""
        purse_weight = {
            "berserker": 100,
            "cowardly": 40,
            "opportunistic": 150,
            "balanced": 80
        }[challenger.personality]
        level_gap = abs(opponent.progression.level - challenger.progression.level)
        health_percent = opponent.current_health * 100 // max(opponent.max_health, 1)
        visible_vulnerability = (100 - health_percent) // 4
        purse_appeal = opponent.streak_purse * purse_weight // 100
        return purse_appeal + visible_vulnerability - level_gap * 30

    def _start_next_scheduled_bout(self):
        """Call the next valid scheduled bout when the arena becomes free."""
        while self.bout_queue:
            scheduled = self.bout_queue[0]
            if not scheduled.first.conscious_alive or not scheduled.second.conscious_alive:
                self.bout_queue.pop(0)
                continue
            if scheduled.first.retired or scheduled.second.retired:
                self.bout_queue.pop(0)
                continue
            break
        if not self.bout_queue:
            return

        scheduled = self.bout_queue[0]
        if scheduled.player_bout:
            opponent = (
                scheduled.second if scheduled.first is self.player
                else scheduled.first
            )
            if self.locations.location_of(opponent) is not self.rooms["arena_gate"]:
                return
            if not scheduled.called:
                scheduled.called = True
                self._emit_activity(
                    ActivityType.BOUT_CALLED,
                    opponent,
                    origin=self.locations.location_of(self.player),
                    target=self.player
                )
            return

        gate = self.rooms["arena_gate"]
        if (
            self.locations.location_of(scheduled.first) is not gate
            or self.locations.location_of(scheduled.second) is not gate
        ):
            return
        self.bout_queue.pop(0)
        self._emit_activity(
            ActivityType.DEPART_FOR_BOUT,
            scheduled.first,
            origin=gate,
            destination=self.rooms["sands"],
            target=scheduled.second
        )
        self.start_npc_bout(scheduled.first, scheduled.second)

    def _run_npc_routines(self, acted: set):
        """Move free NPCs through recovery, training, commerce, and leisure."""
        reporting_to_gate = set()
        if self.bout_queue:
            reporting_to_gate.update(
                fighter for fighter in (
                    self.bout_queue[0].first,
                    self.bout_queue[0].second
                )
                if fighter is not self.player
            )
        for fighter in list(self.opponents):
            if fighter.id in acted or self.locations.location_of(fighter) is self.rooms["sands"]:
                continue
            if not fighter.conscious_alive:
                continue

            location = self.locations.location_of(fighter)
            if location is None:
                continue

            health = fighter.current_health / fighter.max_health
            recovery_threshold = {
                "berserker": 0.4,
                "cowardly": 0.85,
                "opportunistic": 0.65,
                "balanced": 0.7
            }[fighter.personality]
            infirmary_threshold = {
                "berserker": 0.25,
                "cowardly": 0.55,
                "opportunistic": 0.4,
                "balanced": 0.45
            }[fighter.personality]
            if health < recovery_threshold:
                if location is self.rooms["infirmary"]:
                    recovered = self._complete_rest(fighter)
                    self._emit_activity(
                        ActivityType.REST,
                        fighter,
                        origin=location,
                        detail=str(recovered)
                    )
                elif (
                    location is self.rooms["stable"]
                    and health >= infirmary_threshold
                ):
                    recovered = self._complete_rest(fighter)
                    self._emit_activity(
                        ActivityType.REST,
                        fighter,
                        origin=location,
                        detail=str(recovered)
                    )
                else:
                    destination = (
                        self.rooms["infirmary"]
                        if health < infirmary_threshold
                        else self.rooms["stable"]
                    )
                    self._move_npc_toward(fighter, destination)
                continue

            # A schedule creates a destination, never a teleport. Only the next pair
            # reports to the gate; later scheduled fighters continue ordinary lives.
            # Recovery takes priority so a wounded fighter cannot become trapped there.
            if fighter in reporting_to_gate:
                if location is not self.rooms["arena_gate"]:
                    self._move_npc_toward(fighter, self.rooms["arena_gate"])
                continue

            training_drive = {
                "berserker": 85,
                "cowardly": 45,
                "opportunistic": 55,
                "balanced": 70
            }[fighter.personality]
            if location is self.rooms["training"] and randint(1, 100) <= training_drive:
                levels = self._complete_training(fighter)
                self._spend_npc_points(fighter)
                self._emit_activity(
                    ActivityType.TRAIN,
                    fighter,
                    origin=location,
                    detail=str(levels)
                )
                continue

            if location is self.rooms["market"]:
                if self._npc_shop(fighter):
                    continue
                self._move_npc_toward(fighter, self.rooms["stable"])
                continue

            if location is self.rooms["infirmary"]:
                self._move_npc_toward(fighter, self.rooms["stable"])
                continue

            if location is self.rooms["arena_gate"] and randint(1, 100) <= 25:
                continue

            destination = self._npc_destination(fighter)
            if destination is not location:
                self._move_npc_toward(fighter, destination)

    def _npc_destination(self, fighter: Human) -> Scene:
        """Choose a destination using broad personality priorities."""
        roll = randint(1, 100)
        peers = [
            other.progression.level for other in self.active_gladiators
            if other is not fighter
        ]
        roster_level = round(sum(peers) / len(peers)) if peers else 1
        if fighter.progression.level < roster_level:
            # A lagging gladiator knows it. Personality decides whether preparation
            # means practice first or seeking a fair opponent at the arena gate.
            training_cutoff = {
                "berserker": 60,
                "cowardly": 80,
                "opportunistic": 65,
                "balanced": 72
            }[fighter.personality]
            key = "training" if roll <= training_cutoff else "arena_gate"
        elif fighter.personality == "berserker":
            key = "training" if roll <= 42 else "arena_gate" if roll <= 82 else "market"
        elif fighter.personality == "cowardly":
            key = "training" if roll <= 30 else "market" if roll <= 50 else "gallery" if roll <= 75 else "arena_gate"
        elif fighter.personality == "opportunistic":
            key = "market" if roll <= 38 else "arena_gate" if roll <= 70 else "training" if roll <= 90 else "gallery"
        else:
            key = "training" if roll <= 35 else "arena_gate" if roll <= 65 else "market" if roll <= 82 else "gallery"
        if key == "market" and fighter.inventory.money <= 0:
            key = "training"
        return self.rooms[key]

    def _move_npc_toward(self, fighter: Human, destination: Scene):
        origin = self.locations.location_of(fighter)
        if origin is None or origin is destination:
            return
        routes = deque([(origin, [])])
        visited = {origin}
        while routes:
            room, path = routes.popleft()
            for direction in Direction:
                neighbor = room.get_exit(direction)
                if neighbor is None or neighbor in visited or neighbor is self.rooms["sands"]:
                    continue
                next_path = path + [direction]
                if neighbor is destination:
                    self.locations.move(fighter, next_path[0])
                    self._emit_activity(
                        ActivityType.MOVE,
                        fighter,
                        origin=origin,
                        destination=self.locations.location_of(fighter)
                    )
                    return
                visited.add(neighbor)
                routes.append((neighbor, next_path))

    def _npc_shop(self, fighter: Human) -> bool:
        current = fighter.inventory.main_weapon
        affordable = [
            item for item in self.catalog
            if isinstance(item, Weapon)
            and item.value <= fighter.inventory.money
            and item.damage + item.attack > current.damage + current.attack
        ]
        if not affordable:
            return False
        prototype = max(affordable, key=lambda item: item.damage + item.attack)
        previous_ids = set(fighter.inventory.inventory)
        if not fighter.inventory.buy(prototype):
            return False
        purchased = next(
            item for item_id, item in fighter.inventory.inventory.items()
            if item_id not in previous_ids
        )
        if not isinstance(current, Fists):
            fighter.inventory.unequip_weapon(WeaponSlot.MAIN_HAND)
        fighter.inventory.equip_weapon(purchased, WeaponSlot.MAIN_HAND)
        fighter.disarmed_weapon_id = None
        self._record("purchase", f"{fighter.name} purchased {purchased.name}.", fighter)
        self._emit_activity(
            ActivityType.SHOP,
            fighter,
            origin=self.rooms["market"],
            detail=purchased.name
        )
        return True

    def _complete_training(self, fighter: Human) -> int:
        """Apply the one training action shared by player and NPC controllers."""
        levels = fighter.progression.gain_exp(25)
        self._record("training", f"{fighter.name} trained at the practice dummy.", fighter)
        return levels

    def _complete_rest(self, fighter: Human) -> int:
        """Apply the one recovery action shared by player and NPC controllers."""
        before = fighter.current_health
        location = self.locations.location_of(fighter)
        recovery = STABLE_REST_BASE + fighter.stats.fortitude
        if location is self.rooms["infirmary"]:
            recovery += INFIRMARY_ATTENDANT_BONUS
        fighter.recover_health(recovery)
        fighter.conscious = fighter.alive
        return fighter.current_health - before

    def _apply_passive_recovery(self):
        """Silently heal every living gladiator who is currently outside combat."""
        sands = self.rooms["sands"]
        for fighter in self.active_gladiators:
            if self.locations.location_of(fighter) is not sands:
                fighter.recover_health(PASSIVE_RECOVERY)

    def _emit_activity(
        self,
        activity_type: ActivityType,
        actor: Human,
        origin: Scene | None = None,
        destination: Scene | None = None,
        target: Human | None = None,
        detail: str = "",
        attacks: tuple = (),
        actions: tuple = (),
        amount: int = 0
    ):
        player_location = self.locations.location_of(self.player)
        if activity_type in (ActivityType.BOUT_ROUND, ActivityType.BOUT_RESULT):
            if player_location in (self.rooms["arena_gate"], self.rooms["gallery"]):
                observation = Observation.DISTANT
            elif activity_type == ActivityType.BOUT_RESULT or any(
                attack.attack_roll == 30
                or (attack.counterattack and attack.hit)
                or attack.damage >= max(18, attack.defender.max_health // 4)
                or attack.knockout
                or attack.knockout_prevented
                or attack.equipment_broken
                or attack.disarmed_weapon
                for attack in attacks
            ):
                observation = Observation.OVERHEARD
            else:
                observation = Observation.UNSEEN
        elif destination is not None and player_location is destination:
            observation = Observation.ARRIVAL
        elif origin is not None and player_location is origin:
            observation = (
                Observation.DEPARTURE
                if activity_type == ActivityType.MOVE
                else Observation.PRESENT
            )
        else:
            observation = Observation.UNSEEN
        self._activities.append(WorldActivity(
            activity_type,
            actor,
            observation,
            origin,
            destination,
            target,
            detail,
            attacks,
            actions,
            amount
        ))

    def _apply_fight_result(self, result: CombatResult):
        winner = result.winner
        loser = result.loser
        claimed_streak_purse = loser.streak_purse
        winner.wins += 1
        loser.losses += 1
        winner.win_streak += 1
        winner.streak_purse += STREAK_PURSE_PER_WIN
        loser.win_streak = 0
        loser.streak_purse = 0
        result.streak_purse_award = claimed_streak_purse
        winner.annual_fights += 1
        loser.annual_fights += 1

        winner_reward = 35 + claimed_streak_purse
        loser_reward = 10 if result.reason != "yield" else 5
        winner.inventory.money += winner_reward
        loser.inventory.money += loser_reward
        winner.career_earnings += winner_reward
        loser.career_earnings += loser_reward
        winner.progression.gain_exp(70)
        loser.progression.gain_exp(30 if result.reason != "yield" else 15)
        self._adapt_npc(winner, result)
        self._adapt_npc(loser, result)

        if result.reason == "death":
            winner.kills += 1
            if loser is self.player:
                self.finished = True
        elif loser.alive:
            loser.conscious = True

        purse_note = (
            f", claiming {claimed_streak_purse} coins from the streak purse"
            if claimed_streak_purse else ""
        )
        self._record(
            "match",
            f"{winner.name} defeated {loser.name} by {result.reason} in "
            f"{result.rounds} rounds{purse_note}.",
            winner,
            loser
        )
        app_logger().info(
            "Bout result winner=%s loser=%s reason=%s rounds=%s seed=%s streak_purse=%s",
            result.winner.name,
            result.loser.name,
            result.reason,
            result.rounds,
            result.seed,
            claimed_streak_purse
        )
        self._collect_dropped_weapon(winner)
        self._collect_dropped_weapon(loser)

    @staticmethod
    def _collect_dropped_weapon(fighter: Human):
        """Return arena-floor equipment after a bout has ended."""
        if fighter.disarmed_weapon_id is None:
            return
        item = fighter.inventory.get_inventory(fighter.disarmed_weapon_id)
        if (
            fighter.alive
            and isinstance(item, Weapon)
            and isinstance(fighter.inventory.main_weapon, Fists)
        ):
            fighter.inventory.equip_weapon(item, WeaponSlot.MAIN_HAND)
        fighter.disarmed_weapon_id = None

    def _check_annual_quotas(self):
        requirements = {0: 10, 1: 8, 2: 6, 3: 5}
        for fighter in self.active_gladiators:
            required = requirements.get(fighter.entry_season, 10)
            if fighter.annual_fights < required:
                fighter.archive_eligible = False
            fighter.annual_fights = 0
            fighter.entry_season = 0

    def _newcomer_chance(self) -> int:
        """Return the owner's curved recruitment chance for the current roster."""
        population = len(self.active_gladiators)
        if population > PREFERRED_STABLE_POPULATION:
            return 1

        shortage = PREFERRED_STABLE_POPULATION - population
        return min(NEWCOMER_BASE_CHANCE + 3 * shortage ** 2, 95)

    @staticmethod
    def _additional_newcomer_chance(population: int, arrivals: int) -> int:
        """Return the chance that another recruit joins the current arrival group."""
        open_places = max(
            0,
            PREFERRED_STABLE_POPULATION - (population + arrivals)
        )
        return min(10 + open_places * 12, 70)

    def _consider_new_arrivals(self) -> list[Human]:
        """Possibly add a small group of ordinary newcomers without a roster cap."""
        if randint(1, 100) > self._newcomer_chance():
            return []

        starting_population = len(self.active_gladiators)
        arrivals = [self.add_new_gladiator()]
        while len(arrivals) < MAX_NEWCOMERS_PER_ROUND:
            followup_chance = self._additional_newcomer_chance(
                starting_population,
                len(arrivals)
            )
            if randint(1, 100) > followup_chance:
                break
            arrivals.append(self.add_new_gladiator())
        return arrivals

    def _equip_starting_weapon(self, fighter: Human):
        dagger = Dagger("Dagger", Bronze())
        fighter.inventory.add(dagger)
        fighter.inventory.equip_weapon(dagger, WeaponSlot.MAIN_HAND)

    def _spend_npc_points(self, fighter: Human):
        preferred_stats = {
            "berserker": Stat_Enum.STRENGTH,
            "cowardly": Stat_Enum.FORTITUDE,
            "opportunistic": Stat_Enum.DEXTERITY,
            "balanced": Stat_Enum.AGILITY
        }
        while fighter.progression.bonus_points > 0:
            fighter.spend_stat_point(preferred_stats[fighter.personality])

    def _adapt_npc(self, fighter: Human, result: CombatResult):
        """Spend NPC points using personality and recent bout evidence."""
        if fighter.controller != Controller_Type.AI or not fighter.alive:
            return

        attacks = [event for event in result.events if event.attacker is fighter]
        hit_rate = (
            sum(1 for event in attacks if event.hit) / len(attacks)
            if attacks else 1.0
        )
        damage_taken = sum(event.damage for event in result.events if event.defender is fighter)

        if hit_rate < 0.4:
            preferred = Stat_Enum.DEXTERITY
        elif damage_taken >= fighter.max_health // 2:
            preferred = Stat_Enum.FORTITUDE
        else:
            preferred = {
                "berserker": Stat_Enum.STRENGTH,
                "cowardly": Stat_Enum.AGILITY,
                "opportunistic": Stat_Enum.DEXTERITY,
                "balanced": Stat_Enum.FORTITUDE
            }[fighter.personality]

        while fighter.progression.bonus_points > 0:
            fighter.spend_stat_point(preferred)

    def _consider_npc_retirement(self):
        """Let eligible NPCs purchase freedom, then consider an ordinary arrival."""
        for fighter in list(self.opponents):
            cost = self.freedom_cost(fighter)
            buys_freedom = (
                fighter.personality in ("cowardly", "opportunistic") and
                fighter.inventory.money >= cost and
                35 <= fighter.age < 50
            )
            if buys_freedom:
                fighter.inventory.money -= cost
                fighter.retired = True
                TimeKeeping._unregister(fighter)
                if self.locations.location_of(fighter) is not None:
                    self.locations.remove(fighter)
                self._record("retirement", f"{fighter.name} retired from the arena.", fighter)
        self._consider_new_arrivals()

    def _process_birthdays(self, fighters: list[Human]):
        """Apply curved aging, annual retirement decisions, and natural mortality."""
        retirement_chance = {
            "berserker": 25,
            "cowardly": 75,
            "opportunistic": 60,
            "balanced": 50
        }
        for fighter in list(fighters):
            fighter.current_health = min(fighter.current_health, fighter.max_health)

            if (
                fighter.controller == Controller_Type.AI
                and fighter.age >= 50
                and randint(1, 100) <= retirement_chance[fighter.personality]
            ):
                fighter.retired = True
                TimeKeeping._unregister(fighter)
                if self.locations.location_of(fighter) is not None:
                    self.locations.remove(fighter)
                self._record(
                    "retirement",
                    f"{fighter.name} chose retirement at age {fighter.age}.",
                    fighter
                )
                continue

            mortality = fighter.natural_death_chance
            if mortality and randint(1, 100) <= mortality:
                fighter.take_damage(fighter.current_health)
                if self.locations.location_of(fighter) is not None:
                    self.locations.remove(fighter)
                if fighter is self.player:
                    self.finished = True
                self._record(
                    "death",
                    f"{fighter.name} died of old age at {fighter.age}.",
                    fighter
                )

    def _record(self, category: str, message: str, *fighters: Human):
        self.events.record(WorldEvent(
            TimeKeeping.year(),
            str(TimeKeeping.season()),
            TimeKeeping.turn(),
            category,
            message,
            [fighter.name for fighter in fighters]
        ))

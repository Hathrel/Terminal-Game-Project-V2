"""Coordinate locations, careers, combat, time, and world actions."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from math import ceil, floor
from random import choice, randint
import json
from pathlib import Path
from uuid import UUID

from combat import CombatAction, CombatChoice, CombatEngine, CombatResult, NPCController, Personality
from entities import Armor, Human, Item, Shield, Weapon
from equipment.armor import Chest, Feet, Hands, Helmet, Legs, ShieldArm, Shoulders
from equipment.materials import Wood
from equipment.weapons import Dagger, Fists, Knife
from personalities import PERSONALITY_KEYS, personality_profile, weighted_destination
from utils import Armor_Slot, Controller_Type, Name_Generator, Stat_Enum, WeaponSlot
from world import TimeKeeping
from world.scenes import Direction, LocationManager, Scene
from .activities import ActivityType, Observation, WorldActivity
from .bouts import ActiveBout, BettingOdds, BoutWager, PlayerBout, ScheduledBout
from .catalog import create_catalog, create_market_stock
from .challenges import ChallengeService
from .equipment_assessment import equipment_gap, equipment_rating
from .events import EventLog, WorldEvent
from .logging_config import app_logger
from .hall_of_legends import induct

PlayerChooser = Callable[[Human, Human], CombatAction | CombatChoice]
RoundObserver = Callable[[list], None]

PERSONALITY_MAP: dict[str, Personality] = {
    key: Personality[key.upper()] for key in PERSONALITY_KEYS
}

ASPIRATIONS = {
    "berserker": ("legend", "legend", "survival"),
    "cowardly": ("survival", "survival", "freedom"),
    "opportunistic": ("freedom", "wealth", "legend"),
    "duelist": ("legend", "mastery", "freedom"),
    "showman": ("legend", "wealth", "legend"),
    "sentinel": ("survival", "freedom", "mastery"),
    "survivor": ("survival", "freedom", "survival"),
    "tactician": ("mastery", "freedom", "legend"),
    "balanced": ("freedom", "legend", "survival"),
}

STABLE_REST_BASE = 25
INFIRMARY_ATTENDANT_BONUS = 25
PASSIVE_RECOVERY = 1
PREFERRED_STABLE_POPULATION = 8
NEWCOMER_BASE_CHANCE = 2
MAX_NEWCOMERS_PER_ROUND = 4
LETHAL_YEAR_DEATH_THRESHOLD = 3
# Kept for reconstructing purses in saves made before purses were serialized.
STREAK_PURSE_PER_WIN = 15
TRAINING_BASE_EXPERIENCE = 4
TRAINING_LEVEL_ADJUSTMENT = 1
SPECTATOR_ROUNDS_PER_EXPERIENCE = 4
SPECTATOR_EXPERIENCE_CAP = 3
ANNUAL_FIGHT_REQUIREMENTS = {0: 3, 1: 2, 2: 2, 3: 1}
REPORTING_GRACE_TURNS = 2
ARENA_MASTER_CARD_TURNS = (5, 15)

ARMOR_SLOT_BY_TYPE = {
    Helmet: (Armor_Slot.HEAD, "head_slot"),
    Shoulders: (Armor_Slot.SHOULDERS, "shoulder_slot"),
    Chest: (Armor_Slot.CHEST, "chest_slot"),
    Hands: (Armor_Slot.HANDS, "hands_slot"),
    Legs: (Armor_Slot.LEGS, "legs_slot"),
    Feet: (Armor_Slot.FEET, "boots_slot"),
    ShieldArm: (Armor_Slot.SHIELD, "shield_slot")
}


@dataclass(frozen=True)
class TrainingResult:
    """Describe the experience earned and levels gained in one drill."""

    experience: int
    levels: int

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
        self.story_log: list[dict[str, str | int]] = []
        self.yearly_deaths = 0
        self.story_log_path = Path("logs") / "story_log.jsonl"
        self.story_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.story_log_path.write_text("", encoding="utf-8")
        self.catalog_pool = create_catalog()
        self.catalog = create_market_stock(
            self.catalog_pool,
            stable_level=self.average_stable_level
        )
        self.finished = False
        self._advancing = False
        self.active_bout: ActiveBout | None = None
        self.player_bout: PlayerBout | None = None
        self.bout_queue: list[ScheduledBout] = []
        self._activities: list[WorldActivity] = []
        self.challenge_cooldowns: dict[tuple, int] = {}
        self.pending_player_challenges: list[Human] = []
        self.challenge_refusals_this_year: dict[UUID, set[UUID]] = {}
        self.arena_postponements_this_year: dict[UUID, int] = {}
        self.carried_annual_commitments: set[UUID] = set()
        self.arena_master_season = (TimeKeeping.year(), TimeKeeping.season(True))
        self.arena_master_cards_scheduled = 0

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
        cls._equip_starter_weapon(player)
        game = cls(player)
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
            preferred = personality_profile(fighter.personality).stat_priorities[0]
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
        hall = Scene(
            "Hall of Legends",
            "Beneath the stable, oil lamps burn before carved names and bronze plaques. "
            "The air is cool, still, and heavy with the memory of fighters who bought their freedom."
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
        stable.connect(hall, Direction.DOWN)

        return {
            "stable": stable,
            "arena_gate": arena_gate,
            "sands": sands,
            "market": market,
            "training": training,
            "infirmary": infirmary,
            "gallery": gallery,
            "hall": hall
        }

    @property
    def active_gladiators(self) -> list[Human]:
        return [fighter for fighter in self.gladiators if fighter.alive and not fighter.retired]

    @property
    def opponents(self) -> list[Human]:
        return [fighter for fighter in self.active_gladiators if fighter is not self.player]

    def add_new_gladiator(self) -> Human:
        """Generate, equip, and place a new autonomous gladiator."""
        personality = choice(list(PERSONALITY_MAP))
        priorities = list(personality_profile(personality).stat_priorities)
        fighter = Human(
            Name_Generator.assign_name(),
            randint(18, 35),
            Controller_Type.AI,
            TimeKeeping.season(True),
            personality=personality,
            development_priorities=priorities
        )
        fighter.aspiration = choice(ASPIRATIONS.get(personality, ("freedom",)))
        # Temperament supplies the bias, not an identical build script.  UUID
        # bits provide persistent variety without consuming world-event rolls.
        selector = fighter.id.int
        for index in range(1, len(priorities)):
            if (selector >> (index * 3)) & 0b111 <= 2:
                priorities[index - 1], priorities[index] = priorities[index], priorities[index - 1]
        fighter.development_priorities = tuple(priorities)
        self._equip_starter_weapon(fighter)
        self.gladiators.append(fighter)
        self.locations.place(fighter, self.rooms["stable"])
        self._record("arrival", f"{fighter.name} joined the stable.", fighter)
        return fighter

    @staticmethod
    def _equip_starter_weapon(fighter: Human) -> None:
        """Issue the same basic wooden knife to every new career."""
        knife = Knife("Knife", Wood())
        fighter.inventory.add(knife)
        fighter.inventory.equip_weapon(knife, WeaponSlot.MAIN_HAND)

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

    def wait(self) -> None:
        """Spend one world turn in place while waiting for the next event."""
        gate = self.rooms["arena_gate"]
        if self.bout_queue and self.locations.location_of(self.player) is gate:
            scheduled = self.bout_queue[0]
            if scheduled.called and self.player in (scheduled.first, scheduled.second):
                opponent = scheduled.second if scheduled.first is self.player else scheduled.first
                if self.locations.location_of(opponent) is gate:
                    raise RuntimeError("Your opponent is ready at the Arena Gate. Enter your called bout.")
        self.advance_time()

    def train(self, fighter: Human | None = None) -> TrainingResult:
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
            self.catalog.pop(catalog_index)
            self._record("purchase", f"{self.player.name} purchased {item.name}.", self.player)
            return True
        return False

    def sell(self, item: Item) -> bool:
        """Sell an exact item while visiting the market."""
        if self.locations.location_of(self.player) is not self.rooms["market"]:
            raise RuntimeError("Sales are only available in the Equipment Market.")
        if self.player.inventory.sell(item):
            self.catalog.append(item)
            self.catalog.sort(key=lambda stock_item: stock_item.value)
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
        observer: RoundObserver | None = None,
        scheduled: ScheduledBout | None = None
    ) -> CombatResult:
        """Run one exclusive arena bout and apply its world consequences."""
        sands = self.rooms["sands"]
        assert isinstance(sands, ArenaSands)
        if sands.active_bout or self.live_bout is not None:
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
            bout = PlayerBout(
                engine,
                wagers=scheduled.wagers if scheduled is not None else {},
                odds=(
                    scheduled.odds if scheduled is not None
                    else self._opening_odds(self.player, opponent)
                )
            )
            self.player_bout = bout
            npc = NPCController(PERSONALITY_MAP[opponent.personality])
            player_action = player_chooser if player_chooser is not None else NPCController().choose_turn
            next_world_turn = 4
            next_interval = 3

            def observe_round(events):
                nonlocal world_turns, next_world_turn, next_interval
                if observer is not None:
                    observer(events)
                self._award_gallery_experience(bout)
                if not engine.complete and engine.round_number >= next_world_turn:
                    self.advance_time()
                    world_turns += 1
                    next_world_turn += next_interval
                    next_interval = 4 if next_interval == 3 else 3

            result = engine.run(player_action, npc.choose_turn, observer=observe_round)
            self._apply_fight_result(result)
            self._award_gallery_luck_bonus(bout)
            self._settle_wagers(bout, result)
        finally:
            self.player_bout = None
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
        if self.locations.location_of(self.player) is not self.rooms["hall"]:
            return False
        cost = self.freedom_cost(self.player)
        if self.player.age < 50 and self.player.inventory.money < cost:
            return False
        if self.player.age < 50:
            self.player.inventory.money -= cost
        self.player.retired = True
        if self.player.win_streak >= 7:
            outcome = "retired" if self.player.age >= 50 else "purchased freedom"
            induct(self.player, self, outcome, f"Year {TimeKeeping.year()}, {TimeKeeping.season()}, turn {TimeKeeping.turn()}")
        else:
            Name_Generator.release_name(self.player.name)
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

    def advance_time(self, actions: int = 1, progress_active_bout: bool = True):
        """Advance the calendar and every autonomous life in the arena."""
        app_logger().debug(
            "Advance world actions=%s from=%s", actions, TimeKeeping.snapshot()
        )
        if self._advancing:
            TimeKeeping.advance_time(actions)
            return

        self._advancing = True
        try:
            for _ in range(max(actions, 0)):
                previous_year = TimeKeeping.year()
                ages_before = {
                    fighter.id: fighter.age for fighter in self.active_gladiators
                }
                TimeKeeping.advance_time()
                if TimeKeeping.year() != previous_year:
                    self.yearly_deaths = 0
                    # Judge the year before anyone can earn credit in the new one.
                    # A genuinely queued or active bout still counts as a commitment.
                    self._check_annual_quotas()
                    self.catalog = create_market_stock(
                        self.catalog_pool,
                        stable_level=self.average_stable_level
                    )
                    app_logger().info(
                        "Market stock refreshed items=%s stable_level=%.2f",
                        len(self.catalog),
                        self.average_stable_level
                    )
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
                self._consider_arena_master_card()
                if self.active_bout is not None and progress_active_bout:
                    self._advance_active_bout()

                self._expire_overdue_bout()

                acted = self._try_npc_challenge()
                self._run_npc_routines(acted)

                sands = self.rooms["sands"]
                assert isinstance(sands, ArenaSands)
                if self.active_bout is None and not sands.active_bout:
                    self._start_next_scheduled_bout()

                self._consider_npc_retirement()
                self._refresh_scheduled_odds()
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

    @property
    def live_bout(self) -> ActiveBout | PlayerBout | None:
        """Return whoever is fighting, without granting the player special status."""
        return self.active_bout if self.active_bout is not None else self.player_bout

    def schedule_bout(self, first: Human, second: Human) -> int:
        """Add an accepted challenge to the finite arena schedule."""
        if first is second:
            raise ValueError("A gladiator cannot be scheduled to fight itself.")
        scheduled = {
            fighter
            for bout in self.bout_queue
            for fighter in (bout.first, bout.second)
        }
        if self.live_bout is not None:
            scheduled.update((self.live_bout.first, self.live_bout.second))
        if first in scheduled or second in scheduled:
            raise RuntimeError("One of those gladiators is already committed to a scheduled bout.")
        if first not in self.active_gladiators or second not in self.active_gladiators:
            raise RuntimeError("Both gladiators must have active careers to schedule a bout.")
        ticket = ScheduledBout(
            first,
            second,
            first is self.player or second is self.player,
            odds=self._opening_odds(first, second)
        )
        self.bout_queue.append(ticket)
        app_logger().info(
            "Scheduled bout position=%s first=%s second=%s",
            len(self.bout_queue), first.name, second.name
        )
        return len(self.bout_queue)

    def _consider_arena_master_card(self) -> ScheduledBout | None:
        """Schedule each due compulsory card, retrying later if no pair exists."""
        season = (TimeKeeping.year(), TimeKeeping.season(True))
        if season != self.arena_master_season:
            self.arena_master_season = season
            self.arena_master_cards_scheduled = 0

        due = sum(
            TimeKeeping.turn() >= scheduled_turn
            for scheduled_turn in ARENA_MASTER_CARD_TURNS
        )
        arranged = None
        while self.arena_master_cards_scheduled < due:
            arranged = self._arrange_arena_master_bout()
            if arranged is None:
                break
            self.arena_master_cards_scheduled += 1
        return arranged

    def _arrange_arena_master_bout(self) -> ScheduledBout | None:
        """Choose an even, healthy, appealing compulsory pairing."""
        occupied = set()
        if self.live_bout is not None:
            occupied.update((self.live_bout.first, self.live_bout.second))
        candidates = [
            fighter for fighter in self.active_gladiators
            if fighter not in occupied and fighter.conscious_alive
        ]
        if len(candidates) < 2:
            return None

        committed = {
            fighter
            for bout in self.bout_queue
            for fighter in (bout.first, bout.second)
        }
        uncommitted = [fighter for fighter in candidates if fighter not in committed]
        selection_pool = uncommitted if len(uncommitted) >= 2 else candidates
        existing_pairs = {
            frozenset((bout.first.id, bout.second.id)) for bout in self.bout_queue
        }
        pairs = [
            (first, second)
            for index, first in enumerate(selection_pool)
            for second in selection_pool[index + 1:]
        ]
        fresh_pairs = [
            pair for pair in pairs
            if frozenset((pair[0].id, pair[1].id)) not in existing_pairs
        ]
        if fresh_pairs:
            pairs = fresh_pairs
        if not pairs:
            return None

        scores = {
            pair: self._arena_master_match_score(*pair)
            for pair in pairs
        }
        best_score = max(scores.values())
        first, second = choice([
            pair for pair, score in scores.items() if score == best_score
        ])
        ticket = ScheduledBout(
            first,
            second,
            first is self.player or second is self.player,
            organizer_bout=True,
            odds=self._opening_odds(first, second)
        )
        insert_at = next(
            (
                index for index, queued in enumerate(self.bout_queue)
                if not queued.organizer_bout
            ),
            len(self.bout_queue)
        )
        displaced = [
            queued for queued in self.bout_queue[insert_at:]
            if queued.called
        ]
        for queued in displaced:
            queued.postpone()
            for fighter in (queued.first, queued.second):
                self.arena_postponements_this_year[fighter.id] = (
                    self.annual_postponement_count(fighter) + 1
                )
            self._emit_activity(
                ActivityType.BOUT_POSTPONED,
                queued.first,
                origin=self.locations.location_of(queued.first),
                target=queued.second
            )
            app_logger().info(
                "Exhibition postponed first=%s second=%s reason=arena_master_priority",
                queued.first.name,
                queued.second.name
            )
        self.bout_queue.insert(insert_at, ticket)
        self._record(
            "arena_card",
            f"The arena master ordered {first.name} to fight {second.name}.",
            first,
            second
        )
        self._emit_activity(
            ActivityType.ARENA_CARD,
            first,
            origin=self.rooms["arena_gate"],
            target=second,
            detail=str(insert_at + 1),
            amount=best_score
        )
        app_logger().info(
            "Arena master card first=%s second=%s score=%s position=%s",
            first.name,
            second.name,
            best_score,
            insert_at + 1
        )
        return ticket

    def _arena_master_match_score(self, first: Human, second: Human) -> int:
        """Rate competitive balance, readiness, spectacle, and neglected careers."""
        def health_percent(fighter: Human) -> int:
            return fighter.current_health * 100 // max(fighter.max_health, 1)

        def effective_power(fighter: Human) -> int:
            stats = fighter.stats.as_dict()
            physical = (
                stats["strength"] * 3
                + stats["dexterity"] * 3
                + stats["agility"] * 3
                + stats["fortitude"] * 2
                + stats["luck"]
            )
            return (
                fighter.progression.level * 12
                + physical
                + equipment_rating(fighter)
                + health_percent(fighter) // 3
                + fighter.physical_age_modifier * 3
            )

        first_health = health_percent(first)
        second_health = health_percent(second)
        power_gap = abs(effective_power(first) - effective_power(second))
        readiness = min(first_health, second_health)
        spectacle = (
            min(first.progression.level, second.progression.level) * 4
            + (equipment_rating(first) + equipment_rating(second)) // 3
            + first.win_streak * 3
            + second.win_streak * 3
        )
        average_annual_fights = (
            sum(fighter.annual_fights for fighter in self.active_gladiators)
            / max(len(self.active_gladiators), 1)
        )
        first_need = max(0, round(average_annual_fights - first.annual_fights))
        second_need = max(0, round(average_annual_fights - second.annual_fights))
        first_refusals = self.annual_refusal_count(first)
        second_refusals = self.annual_refusal_count(second)
        # Annual activity is a scheduling signal, not an archive requirement.
        # Pull neglected careers toward the sands without blindly matching the
        # weakest fighter against the strongest.
        neglected = (
            min(first_need, second_need) * 80
            + (first_need + second_need) * 35
            + (first_refusals + second_refusals) * 45
        )
        recent_rematch = any(
            event.category == "match"
            and {first.name, second.name}.issubset(event.participants)
            for event in self.events.recent(12, "match")
        )
        return (
            readiness * 3
            + spectacle
            + neglected
            - power_gap * 5
            - (80 if recent_rematch else 0)
        )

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
            if decision.response not in (
                    ChallengeResponse.UNAVAILABLE,
                    ChallengeResponse.RECENTLY_DECLINED
            ):
                self._record_challenge_refusal(challenger, opponent)
        return decision

    def respond_to_challenge(self, challenger: Human, accepted: bool) -> int | None:
        """Let the player accept or refuse an NPC's outstanding challenge."""
        if challenger not in self.pending_player_challenges:
            raise RuntimeError(f"{challenger.name} has not offered you a challenge.")
        self.pending_player_challenges.remove(challenger)
        if not accepted:
            self._remember_rejection(challenger, self.player)
            self._record_challenge_refusal(challenger, self.player)
            return None
        return self.schedule_bout(challenger, self.player)

    def _remember_rejection(self, challenger: Human, opponent: Human):
        self.challenge_cooldowns[(challenger.id, opponent.id)] = (
            self._world_turn_number() + 8
        )

    def _record_challenge_refusal(self, challenger: Human, opponent: Human):
        """Count one unique annual refusal without influencing challenge AI."""
        refusals = self.challenge_refusals_this_year.setdefault(
            challenger.id, set()
        )
        before = len(refusals)
        refusals.add(opponent.id)
        if len(refusals) != before:
            app_logger().info(
                "Annual quota refusal challenger=%s refuser=%s unique_refusals=%s",
                challenger.name,
                opponent.name,
                len(refusals)
            )

    @staticmethod
    def _world_turn_number() -> int:
        snapshot = TimeKeeping.snapshot()
        return (
            (snapshot["year"] * 4 + snapshot["season"])
            * TimeKeeping.SEASON_LENGTH
        ) + snapshot["turn"]

    @staticmethod
    def calendar_label(world_turn: int) -> str:
        """Render an absolute world turn as a readable reporting deadline."""
        zero_based = max(0, world_turn - 1)
        year_length = TimeKeeping.SEASON_LENGTH * 4
        year, within_year = divmod(zero_based, year_length)
        season, turn = divmod(within_year, TimeKeeping.SEASON_LENGTH)
        return f"Year {year}, {TimeKeeping.SEASON_MAP[season]}, turn {turn + 1}"

    def market_turns_until_refresh(self) -> int:
        """Return the number of world turns until the first turn of next year."""
        seasons_remaining = len(TimeKeeping.SEASON_MAP) - TimeKeeping.season(True)
        return seasons_remaining * TimeKeeping.SEASON_LENGTH - TimeKeeping.turn() + 1

    def player_reporting_notice(self) -> str | None:
        """Show the current reporting window anywhere the player can act."""
        for position, bout in enumerate(self.bout_queue, start=1):
            if self.player in (bout.first, bout.second):
                break
        else:
            return None
        opponent = bout.second if bout.first is self.player else bout.first
        if position > 1 or not bout.called or bout.report_deadline is None:
            return f"Bout vs. {opponent.name} queued at #{position}. Wait for the call before reporting."
        gate = self.rooms["arena_gate"]
        if self.locations.location_of(self.player) is gate:
            if self.locations.location_of(opponent) is gate:
                return "Bout called. Enter your bout at the Arena Gate."
        turns = bout.report_deadline - self._world_turn_number()
        if turns <= 0:
            return "Bout called. This is the reporting deadline at the Arena Gate."
        unit = "turn" if turns == 1 else "turns"
        return f"Bout called. Report to the Arena Gate within {turns} {unit}."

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
        if self.live_bout is not None:
            raise RuntimeError("Another bout still occupies the sacred sands.")
        if not self.bout_queue or self.player not in (
            self.bout_queue[0].first,
            self.bout_queue[0].second
        ):
            raise RuntimeError("Your bout has not yet reached the front of the schedule.")
        if not self.bout_queue[0].called:
            raise RuntimeError("Your bout is next, but the arena officials have not called it yet.")
        if (
            self.bout_queue[0].report_deadline is not None
            and self._world_turn_number() > self.bout_queue[0].report_deadline
        ):
            self._expire_overdue_bout()
            raise RuntimeError("The reporting deadline has passed. The bout was forfeited.")
        if self.locations.location_of(self.player) is not self.rooms["arena_gate"]:
            raise RuntimeError("Report to the Arena Gate before entering your called bout.")
        scheduled = self.bout_queue.pop(0)
        opponent = scheduled.second if scheduled.first is self.player else scheduled.first
        if self.locations.location_of(opponent) is not self.rooms["arena_gate"]:
            self.bout_queue.insert(0, scheduled)
            raise RuntimeError(f"{opponent.name} has not yet reached the Arena Gate.")
        return self.fight(opponent, player_chooser, seed, observer, scheduled)

    def watch_bout(self) -> ActiveBout:
        """Observe one combat round, advancing the world after three or four rounds."""
        location = self.locations.location_of(self.player)
        if location not in (self.rooms["arena_gate"], self.rooms["gallery"]):
            raise RuntimeError("Watch the sacred sands from the Arena Gate or Spectator Gallery.")
        if self.active_bout is None:
            raise RuntimeError("The sacred sands are empty. There is no bout to watch.")
        bout = self.active_bout
        self._advance_active_bout_round(bout)
        if bout.record_observed_round():
            self.advance_time(progress_active_bout=False)
        return bout

    def place_wager(self, bettor: Human, fighter: Human, amount: int) -> BoutWager:
        """Place or increase a wager on a queued or live bout without time passing."""
        bout = next(
            (ticket for ticket in self.bout_queue if fighter in (ticket.first, ticket.second)),
            None
        )
        if bout is None and self.live_bout is not None and fighter in (
            self.live_bout.first, self.live_bout.second
        ):
            bout = self.live_bout
        if bout is None:
            raise RuntimeError("That gladiator has no bout open for wagering.")
        if self.locations.location_of(bettor) is not self.rooms["gallery"]:
            raise RuntimeError("Wagers are taken only from the Spectator Gallery.")
        if bettor in (bout.first, bout.second):
            raise RuntimeError("Gladiators cannot wager on their own bouts.")
        if fighter not in (bout.first, bout.second):
            raise ValueError("Choose one of the two gladiators in that bout.")
        if hasattr(bout, "engine") and bout.engine.round_number > 0:
            raise RuntimeError("The bookmaker closed the slate at the first exchange.")
        if not isinstance(amount, int) or amount <= 0:
            raise ValueError("A wager must be a positive number of coins.")
        if amount > bettor.inventory.money:
            raise RuntimeError(f"{bettor.name} does not have {amount} coins to wager.")

        wager = bout.wagers.get(bettor.id)
        if wager is not None and wager.fighter_id != fighter.id:
            raise RuntimeError(
                f"{bettor.name}'s existing wager backs the other fighter and cannot be switched."
            )
        bettor.inventory.money -= amount
        if wager is None:
            wager = BoutWager(fighter.id, amount)
            bout.wagers[bettor.id] = wager
        else:
            wager.amount += amount
        self._record(
            "wager",
            f"{bettor.name} wagered {amount} coins on {fighter.name}.",
            bettor,
            fighter
        )
        app_logger().info(
            "Gallery wager bettor=%s fighter=%s added=%s total=%s",
            bettor.name,
            fighter.name,
            amount,
            wager.amount
        )
        self._emit_activity(
            ActivityType.WAGER,
            bettor,
            origin=self.rooms["gallery"],
            target=fighter,
            detail=str(wager.amount),
            amount=amount
        )
        return wager

    def withdraw_wager(self, bettor: Human, fighter: Human) -> int:
        """Return a scheduled stake in full while the betting slate remains open."""
        if self.locations.location_of(bettor) is not self.rooms["gallery"]:
            raise RuntimeError("Wagers can be withdrawn only from the Spectator Gallery.")
        bout = next(
            (
                ticket for ticket in self.bout_queue
                if any(wager.fighter_id == fighter.id for wager in ticket.wagers.values())
                and bettor.id in ticket.wagers
            ),
            None
        )
        if bout is None:
            raise RuntimeError(f"{bettor.name} has no scheduled wager on {fighter.name}.")
        wager = bout.wagers.pop(bettor.id)
        bettor.inventory.money += wager.amount
        self._record(
            "wager",
            f"{bettor.name} withdrew {wager.amount} coins from {fighter.name}.",
            bettor,
            fighter
        )
        self._emit_activity(
            ActivityType.WAGER_WITHDRAWN,
            bettor,
            origin=self.rooms["gallery"],
            target=fighter,
            amount=wager.amount
        )
        return wager.amount

    def _refresh_scheduled_odds(self) -> None:
        """Reprice queued bouts and notify every bettor whose quoted return changed."""
        fighters_by_id = {fighter.id: fighter for fighter in self.gladiators}
        for bout in self.bout_queue:
            new_odds = self._opening_odds(bout.first, bout.second)
            old_odds = bout.odds or new_odds
            if new_odds == old_odds:
                bout.odds = new_odds
                continue
            bout.odds = new_odds
            for bettor_id, wager in bout.wagers.items():
                old = old_odds.get(wager.fighter_id)
                new = new_odds.get(wager.fighter_id)
                bettor = fighters_by_id.get(bettor_id)
                backed = fighters_by_id.get(wager.fighter_id)
                if bettor is None or backed is None or old is None or new is None or old == new:
                    continue
                self._record(
                    "odds",
                    f"Odds on {backed.name} moved from {old.label} to {new.label} for {bettor.name}.",
                    bettor,
                    backed
                )
                self._emit_activity(
                    ActivityType.WAGER_ODDS,
                    bettor,
                    origin=self.rooms["gallery"],
                    target=backed,
                    detail=f"{old.label}|{new.label}",
                    amount=wager.amount
                )

    @classmethod
    def _opening_odds(cls, first: Human, second: Human) -> dict[UUID, BettingOdds]:
        """Price both fighters once from relative strength and opening condition."""
        def conditioned_strength(fighter: Human) -> float:
            health = fighter.current_health / max(fighter.max_health, 1)
            return cls.fighter_strength(fighter) * (.55 + .45 * health)

        first_score = conditioned_strength(first)
        second_score = conditioned_strength(second)
        total = max(first_score + second_score, 1)

        def price(probability: float) -> BettingOdds:
            if probability >= .72:
                return BettingOdds(1, 3)
            if probability >= .62:
                return BettingOdds(1, 2)
            if probability >= .55:
                return BettingOdds(2, 3)
            if probability >= .45:
                return BettingOdds(1, 1)
            if probability >= .38:
                return BettingOdds(3, 2)
            if probability >= .28:
                return BettingOdds(2, 1)
            return BettingOdds(3, 1)

        return {
            first.id: price(first_score / total),
            second.id: price(second_score / total)
        }

    def start_npc_bout(
        self,
        first: Human,
        second: Human,
        seed: int | None = None,
        scheduled: ScheduledBout | None = None
    ) -> ActiveBout:
        """Put two NPCs on the finite arena sands and leave their bout running."""
        sands = self.rooms["sands"]
        assert isinstance(sands, ArenaSands)
        if sands.active_bout or self.live_bout is not None:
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
            NPCController(PERSONALITY_MAP[second.personality]),
            wagers=scheduled.wagers if scheduled is not None else {},
            odds=(
                scheduled.odds if scheduled is not None
                else self._opening_odds(first, second)
            )
        )
        return self.active_bout

    def _advance_active_bout(self):
        bout = self.active_bout
        if bout is None:
            return
        rounds = randint(3, 4)
        for _ in range(rounds):
            self._advance_active_bout_round(bout)
            if bout.result is not None:
                break

    def _advance_active_bout_round(self, bout: ActiveBout):
        """Resolve and expose exactly one round of the given autonomous bout."""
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
        self._award_gallery_experience(bout)
        if bout.result is not None:
            self._finish_active_bout(bout)

    def _award_gallery_experience(self, bout: ActiveBout | PlayerBout):
        """Turn sustained gallery attention into a tiny, capped experience award."""
        for fighter in tuple(self.rooms["gallery"].occupants):
            if not isinstance(fighter, Human) or fighter not in self.active_gladiators:
                continue
            rounds = bout.spectator_rounds.get(fighter.id, 0) + 1
            bout.spectator_rounds[fighter.id] = rounds
            earned = bout.spectator_experience.get(fighter.id, 0)
            if (
                rounds % SPECTATOR_ROUNDS_PER_EXPERIENCE != 0
                or earned >= SPECTATOR_EXPERIENCE_CAP
            ):
                continue
            fighter.progression.gain_exp(1, apply_luck=False)
            bout.spectator_experience[fighter.id] = earned + 1
            app_logger().debug(
                "Gallery experience spectator=%s bout=%s/%s round=%s base_total=%s",
                fighter.name,
                bout.first.name,
                bout.second.name,
                bout.engine.round_number,
                earned + 1
            )
            self._emit_activity(
                ActivityType.SPECTATE,
                fighter,
                origin=self.rooms["gallery"],
                detail=str(earned + 1),
                amount=1
            )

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
        self._award_gallery_luck_bonus(bout)
        self._settle_wagers(bout, result)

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

    def _award_gallery_luck_bonus(self, bout: ActiveBout | PlayerBout):
        """Give each qualifying spectator one serendipity roll after the bout."""
        fighters_by_id = {fighter.id: fighter for fighter in self.active_gladiators}
        for fighter_id, base_experience in bout.spectator_experience.items():
            fighter = fighters_by_id.get(fighter_id)
            if fighter is None or base_experience <= 0:
                continue
            luck_bonus = fighter.stats.luck_boost(exp=True)
            if luck_bonus <= 0:
                continue
            fighter.progression.gain_exp(luck_bonus, apply_luck=False)
            app_logger().info(
                "Gallery serendipity spectator=%s bout=%s/%s luck_bonus=%s",
                fighter.name,
                bout.first.name,
                bout.second.name,
                luck_bonus
            )
            self._emit_activity(
                ActivityType.SPECTATE,
                fighter,
                origin=self.rooms["gallery"],
                detail=str(base_experience),
                amount=luck_bonus
            )

    def _refund_scheduled_wagers(self, bout: ScheduledBout) -> None:
        """Return every stake when a queued contest disappears without a winner."""
        fighters_by_id = {fighter.id: fighter for fighter in self.gladiators}
        for bettor_id, wager in bout.wagers.items():
            bettor = fighters_by_id.get(bettor_id)
            if bettor is not None:
                bettor.inventory.money += wager.amount
        bout.wagers.clear()

    def _settle_wagers(
        self,
        bout: ActiveBout | PlayerBout | ScheduledBout,
        result: CombatResult
    ):
        """Settle every wager regardless of where its bettor went afterward."""
        fighters_by_id = {fighter.id: fighter for fighter in self.gladiators}
        for bettor_id, wager in bout.wagers.items():
            bettor = fighters_by_id.get(bettor_id)
            backed = fighters_by_id.get(wager.fighter_id)
            if bettor is None or backed is None:
                continue
            won = backed is result.winner
            odds = bout.odds.get(backed.id, BettingOdds(1, 1))
            payout = odds.payout(wager.amount) if won else 0
            bettor.inventory.money += payout
            detail = "won" if won else "lost"
            self._record(
                "wager",
                (
                    f"{bettor.name} won {payout} coins backing {backed.name}."
                    if won else
                    f"{bettor.name} lost {wager.amount} coins backing {backed.name}."
                ),
                bettor,
                backed
            )
            app_logger().info(
                "Gallery wager settled bettor=%s fighter=%s result=%s stake=%s payout=%s",
                bettor.name,
                backed.name,
                detail,
                wager.amount,
                payout
            )
            self._emit_activity(
                ActivityType.WAGER_RESULT,
                bettor,
                origin=self.rooms["gallery"],
                target=backed,
                detail=detail,
                amount=payout if won else wager.amount
            )

    def _try_npc_challenge(self) -> set:
        """Let co-located NPCs initiate one voluntary bout."""
        if randint(1, 100) > 40:
            return set()

        unavailable = {
            fighter
            for bout in self.bout_queue
            for fighter in (bout.first, bout.second)
        }
        if self.live_bout is not None:
            unavailable.update((self.live_bout.first, self.live_bout.second))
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
        challenge_drive = personality_profile(challenger.personality).challenge_drive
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
            and ChallengeService.is_reasonable_target(challenger, fighter)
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
        profile = personality_profile(challenger.personality)
        purse_weight = profile.purse_weight
        level_gap = abs(opponent.progression.level - challenger.progression.level)
        health_percent = opponent.current_health * 100 // max(opponent.max_health, 1)
        visible_vulnerability = (100 - health_percent) // 4
        purse_appeal = opponent.streak_purse * purse_weight // 100
        caution = profile.gear_caution
        gear_advantage = equipment_gap(challenger, opponent) * caution // 100
        return purse_appeal + visible_vulnerability + gear_advantage - level_gap * 30

    def _start_next_scheduled_bout(self):
        """Call the front bout, then begin it once both fighters report."""
        while self.bout_queue:
            scheduled = self.bout_queue[0]
            if not scheduled.first.conscious_alive or not scheduled.second.conscious_alive:
                self._refund_scheduled_wagers(self.bout_queue.pop(0))
                continue
            if scheduled.first.retired or scheduled.second.retired:
                self._refund_scheduled_wagers(self.bout_queue.pop(0))
                continue
            break
        if not self.bout_queue:
            return

        scheduled = self.bout_queue[0]
        if not scheduled.called:
            scheduled.call(self._world_turn_number(), REPORTING_GRACE_TURNS)
            self._emit_activity(
                ActivityType.BOUT_CALLED,
                scheduled.first,
                origin=self.rooms["arena_gate"],
                target=scheduled.second,
                detail=self.calendar_label(scheduled.report_deadline),
                amount=int(scheduled.organizer_bout)
            )
            app_logger().info(
                "Bout called first=%s second=%s authority=%s called_at=%s deadline=%s",
                scheduled.first.name,
                scheduled.second.name,
                "arena_master" if scheduled.organizer_bout else "exhibition",
                scheduled.called_at,
                scheduled.report_deadline
            )

        gate = self.rooms["arena_gate"]
        if (
            self.locations.location_of(scheduled.first) is not gate
            or self.locations.location_of(scheduled.second) is not gate
        ):
            return

        if scheduled.player_bout:
            # The player must still choose to cross the threshold before the
            # reporting deadline; NPC bouts begin as soon as both arrive.
            return
        self.bout_queue.pop(0)
        self._emit_activity(
            ActivityType.DEPART_FOR_BOUT,
            scheduled.first,
            origin=gate,
            destination=self.rooms["sands"],
            target=scheduled.second
        )
        self.start_npc_bout(scheduled.first, scheduled.second, scheduled=scheduled)

    def _expire_overdue_bout(self) -> bool:
        """Resolve a called bout whose two-turn reporting window has closed."""
        if not self.bout_queue:
            return False
        scheduled = self.bout_queue[0]
        if (
            not scheduled.called
            or scheduled.report_deadline is None
            or self._world_turn_number() <= scheduled.report_deadline
        ):
            return False

        gate = self.rooms["arena_gate"]
        present = [
            fighter for fighter in (scheduled.first, scheduled.second)
            if self.locations.location_of(fighter) is gate
        ]
        if len(present) == 2 and scheduled.player_bout:
            # Both reported, but the player spent another world turn instead
            # of answering the gate official's final call.
            no_shows = [self.player]
            winner = scheduled.second if scheduled.first is self.player else scheduled.first
        elif len(present) == 1:
            winner = present[0]
            no_shows = [
                fighter for fighter in (scheduled.first, scheduled.second)
                if fighter is not winner
            ]
        else:
            winner = None
            no_shows = [scheduled.first, scheduled.second]

        self.bout_queue.pop(0)
        # A missed call costs a quarter of the bout's winner purse.  The amount
        # is intentionally meaningful at every stable level without bankrupting
        # a fighter who is already struggling.
        scheduled_purse = self.bout_rewards(
            scheduled.first, scheduled.second, "forfeit"
        )[0]
        absence_fine = max(1, scheduled_purse // 4)
        if winner is not None:
            winner.wins += 1
            self._credit_completed_fight(winner)
        for fighter in no_shows:
            if winner is not None:
                fighter.losses += 1
            fighter.win_streak = 0
            fighter.streak_purse = 0
            fighter.inventory.money = max(0, fighter.inventory.money - absence_fine)
            if fighter.id in self.carried_annual_commitments:
                # The previous year accepted this called bout provisionally.
                # A no-show means it never became a qualifying fight.
                fighter.archive_eligible = False
                self.carried_annual_commitments.discard(fighter.id)

        if winner is None:
            message = (
                f"{scheduled.first.name} and {scheduled.second.name} both forfeited "
                f"by failing to report to the Arena Gate. The bout is a draw; each is fined {absence_fine} coins."
            )
        else:
            message = (
                f"{winner.name} received a forfeit victory when "
                f"{no_shows[0].name} failed to report to the Arena Gate. "
                f"The absent fighter is fined {absence_fine} coins."
            )
        self._record("forfeit", message, scheduled.first, scheduled.second)
        self._emit_activity(
            ActivityType.BOUT_FORFEIT,
            no_shows[0],
            origin=gate,
            target=winner if winner is not None else no_shows[-1],
            detail="double" if winner is None else "single",
            amount=absence_fine
        )
        app_logger().info(
            "Bout forfeited first=%s second=%s winner=%s deadline=%s no_shows=%s",
            scheduled.first.name,
            scheduled.second.name,
            winner.name if winner is not None else "none",
            scheduled.report_deadline,
            ",".join(fighter.name for fighter in no_shows)
        )
        if winner is None:
            self._refund_scheduled_wagers(scheduled)
        else:
            self._settle_wagers(
                scheduled,
                CombatResult(winner, no_shows[0], "forfeit", 0, 0, [])
            )
        return True

    def _run_npc_routines(self, acted: set):
        """Move free NPCs through recovery, training, commerce, and leisure."""
        reporting_to_gate = set()
        if self.bout_queue and self.bout_queue[0].called:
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

            # A called fighter has exactly two turns to reach the gate. That
            # obligation outranks recovery and ordinary autonomous decisions.
            if fighter in reporting_to_gate:
                if location is not self.rooms["arena_gate"]:
                    self._move_npc_toward(fighter, self.rooms["arena_gate"])
                continue

            health = fighter.current_health / fighter.max_health
            profile = personality_profile(fighter.personality)
            recovery_threshold = profile.recovery_threshold
            infirmary_threshold = profile.infirmary_threshold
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

            training_drive = profile.training_drive
            if location is self.rooms["training"] and randint(1, 100) <= training_drive:
                result = self._complete_training(fighter)
                self._spend_npc_points(fighter)
                self._emit_activity(
                    ActivityType.TRAIN,
                    fighter,
                    origin=location,
                    detail=str(result.experience)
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

            if location is self.rooms["gallery"] and self.bout_queue:
                self._npc_consider_wager(fighter)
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
        profile = personality_profile(fighter.personality)
        # Aspirations bias the destination without overriding immediate needs.
        if fighter.aspiration == "legend" and randint(1, 100) <= 28:
            key = "arena_gate"
        elif fighter.aspiration == "freedom" and fighter.inventory.money < self.freedom_cost(fighter):
            key = "market"
        elif fighter.aspiration == "survival" and fighter.current_health < fighter.max_health * .65:
            key = "infirmary"
        elif fighter.aspiration == "mastery" and randint(1, 100) <= 24:
            key = "training"
        else:
            key = None
        if key is None and fighter.progression.level < roster_level:
            # A lagging gladiator knows it. Personality decides whether preparation
            # means practice first or seeking a fair opponent at the arena gate.
            key = weighted_destination(profile.lagging_destinations, roll)
        else:
            key = weighted_destination(profile.destinations, roll)
        can_afford_weapon = any(
            isinstance(item, Weapon)
            and item.value <= fighter.inventory.money
            and item.damage + item.attack * 2
            > fighter.inventory.main_weapon.damage + fighter.inventory.main_weapon.attack * 2
            for item in self.catalog
        )
        if isinstance(fighter.inventory.main_weapon, Fists) and can_afford_weapon:
            key = "market"
        if key == "market" and fighter.inventory.money <= 0:
            key = "training"
        return self.rooms[key]

    def _npc_consider_wager(self, fighter: Human) -> bool:
        """Let an idle gallery spectator evaluate the scheduled betting slate."""
        available = [
            bout for bout in self.bout_queue
            if fighter not in (bout.first, bout.second)
        ]
        if self.live_bout is not None and fighter not in (
            self.live_bout.first, self.live_bout.second
        ) and getattr(self.live_bout, "engine", None) is not None:
            if self.live_bout.engine.round_number == 0:
                available.append(self.live_bout)
        if not available or fighter.inventory.money <= 0:
            return False
        profile = personality_profile(fighter.personality)
        wager_drive = profile.wager_drive
        if any(fighter.id in bout.wagers for bout in available):
            wager_drive //= 2
        if randint(1, 100) > wager_drive:
            return False

        def prospect(target: Human) -> int:
            health = target.current_health * 100 // max(target.max_health, 1)
            return target.progression.level * 20 + equipment_rating(target) + health

        choices = []
        for bout in available:
            first_score = prospect(bout.first)
            second_score = prospect(bout.second)
            first_odds = bout.odds.get(bout.first.id, BettingOdds(1, 1))
            second_odds = bout.odds.get(bout.second.id, BettingOdds(1, 1))
            # Every spectator sees the posted price, but temperament decides
            # whether safety or a lucrative underdog matters more.
            first_value = first_score * (
                100 + first_odds.numerator * profile.purse_weight / first_odds.denominator
            )
            second_value = second_score * (
                100 + second_odds.numerator * profile.purse_weight / second_odds.denominator
            )
            target = bout.first if first_value >= second_value else bout.second
            value = max(first_value, second_value)
            choices.append((value, bout, target, abs(first_score - second_score)))
        _, bout, target, advantage = max(choices, key=lambda option: option[0])
        existing = bout.wagers.get(fighter.id)
        if existing is not None:
            if existing.fighter_id != target.id:
                backed = bout.first if existing.fighter_id == bout.first.id else bout.second
                self.withdraw_wager(fighter, backed)
                return True
        elif advantage < profile.wager_min_advantage:
            return False

        divisor, maximum = profile.wager_divisor, profile.wager_maximum
        amount = min(maximum, max(1, fighter.inventory.money // divisor))
        self.place_wager(fighter, target, amount)
        return True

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
        candidates: list[tuple[int, Item, Armor_Slot | None]] = []
        current_weapon = fighter.inventory.main_weapon
        current_weapon_rating = current_weapon.damage + current_weapon.attack * 2
        profile = personality_profile(fighter.personality)
        for item in self.catalog:
            if item.value > fighter.inventory.money:
                continue
            if isinstance(item, Weapon):
                gain = item.damage + item.attack * 2 - current_weapon_rating
                if gain > 0:
                    candidates.append((gain, item, None))
                if (
                    isinstance(item, (Knife, Dagger))
                    and not fighter.inventory.main_weapon.two_handed
                    and isinstance(fighter.inventory.off_hand_weapon, Fists)
                    and profile.key in {
                        "duelist", "opportunistic", "berserker", "showman", "tactician"
                    }
                ):
                    offhand_gain = max(1, (item.damage + item.attack * 2) // 2)
                    candidates.append((offhand_gain, item, WeaponSlot.OFF_HAND))
                continue
            if isinstance(item, Shield) and current_weapon.two_handed:
                continue
            if not isinstance(item, (Armor, Shield)):
                continue
            slot, attribute = ARMOR_SLOT_BY_TYPE[type(item)]
            equipped = getattr(fighter.inventory.armor, attribute)
            current_rating = (
                0 if equipped is None
                else getattr(equipped, "armor", 0) * 2 + equipped.defense * 3
            )
            item_rating = getattr(item, "armor", 0) * 2 + item.defense * 3
            if item_rating > current_rating:
                candidates.append((item_rating - current_rating, item, slot))

        if not candidates:
            return False
        if isinstance(current_weapon, Fists):
            weapon_upgrades = [
                candidate for candidate in candidates
                if isinstance(candidate[1], Weapon)
            ]
            if weapon_upgrades:
                candidates = weapon_upgrades
        # A clear main-hand upgrade takes precedence; dual wielding is an
        # alternative when the existing weapon is already serviceable.
        main_gains = [
            gain for gain, item, slot in candidates
            if isinstance(item, Weapon) and slot is None
        ]
        if main_gains:
            candidates = [
                candidate for candidate in candidates
                if candidate[2] is None
            ]
        def purchase_score(candidate):
            gain, item, _ = candidate
            interest = profile.weapon_interest if isinstance(item, Weapon) else profile.armor_interest
            savings_pressure = item.value * profile.thrift // 100
            return gain * interest - savings_pressure

        _, prototype, armor_slot = max(
            candidates,
            key=lambda candidate: (purchase_score(candidate), -candidate[1].value)
        )
        previous_ids = set(fighter.inventory.inventory)
        if not fighter.inventory.buy(prototype):
            return False
        self.catalog.remove(prototype)
        purchased = next(
            item for item_id, item in fighter.inventory.inventory.items()
            if item_id not in previous_ids
        )
        if isinstance(purchased, Weapon) and armor_slot == WeaponSlot.OFF_HAND:
            fighter.inventory.equip_weapon(purchased, WeaponSlot.OFF_HAND)
        elif isinstance(purchased, Weapon):
            if not isinstance(current_weapon, Fists):
                fighter.inventory.unequip_weapon(WeaponSlot.MAIN_HAND)
            fighter.inventory.equip_weapon(purchased, WeaponSlot.MAIN_HAND)
        else:
            assert armor_slot is not None
            _, attribute = ARMOR_SLOT_BY_TYPE[type(purchased)]
            if getattr(fighter.inventory.armor, attribute) is not None:
                fighter.inventory.unequip_armor(armor_slot)
            fighter.inventory.equip_armor(purchased, armor_slot)
        fighter.disarmed_weapon_id = None
        self._record("purchase", f"{fighter.name} purchased {purchased.name}.", fighter)
        self._emit_activity(
            ActivityType.SHOP,
            fighter,
            origin=self.rooms["market"],
            detail=purchased.name
        )
        return True

    @property
    def average_stable_level(self) -> float:
        """Return the mean level of every active gladiator in the stable roster."""
        roster = self.active_gladiators
        if not roster:
            return 1.0
        return sum(member.progression.level for member in roster) / len(roster)

    @staticmethod
    def fighter_strength(fighter: Human) -> int:
        """Estimate visible fighting strength for matchmaking and prize scaling."""
        attributes = sum(fighter.stats.as_dict().values())
        return fighter.progression.level * 12 + attributes * 2 + equipment_rating(fighter)

    def matchup_closeness(self, first: Human, second: Human) -> float:
        """Return zero for a mismatch and one for evenly matched gladiators."""
        first_strength = self.fighter_strength(first)
        second_strength = self.fighter_strength(second)
        return 1.0 - abs(first_strength - second_strength) / max(
            first_strength,
            second_strength,
            1
        )

    def streak_purse_growth(self) -> int:
        """Scale newly posted bounty money with the strength of the stable."""
        return max(4, round(4 + (self.average_stable_level - 1) * 2))

    def bout_rewards(
        self,
        winner: Human,
        loser: Human,
        reason: str
    ) -> tuple[int, int, int]:
        """Return winner, loser, and close-match bonus before streak claims."""
        stable_level = max(self.average_stable_level, 1.0)
        winner_base = round(10 + stable_level * 4)
        close_bonus = round((2 + stable_level) * self.matchup_closeness(winner, loser))
        winner_reward = winner_base + close_bonus
        loser_reward = max(2, round(winner_base / 4))
        if reason == "yield":
            loser_reward = max(1, loser_reward // 2)
        if self.yearly_deaths >= LETHAL_YEAR_DEATH_THRESHOLD:
            effective_level = max(
                self.average_stable_level,
                max(
                    (fighter.progression.level for fighter in self.active_gladiators),
                    default=self.average_stable_level
                )
            )
            if winner.progression.level < effective_level:
                winner_reward += 10
            if loser.progression.level < effective_level:
                loser_reward += 10
        return winner_reward, loser_reward, close_bonus

    def training_experience(self, fighter: Human) -> int:
        """Scale practice exponentially toward the roster benchmark."""
        return self._scaled_experience(
            fighter,
            TRAINING_BASE_EXPERIENCE,
            self._experience_benchmark(),
        )

    def _experience_benchmark(self) -> float:
        benchmark = self.average_stable_level
        if self.yearly_deaths >= LETHAL_YEAR_DEATH_THRESHOLD:
            benchmark = max(
                benchmark,
                max((member.progression.level for member in self.active_gladiators), default=benchmark),
            )
        return benchmark

    def _scaled_experience(self, fighter: Human, base: int, benchmark: float) -> int:
        """Boost fighters below the benchmark and taper veterans above it."""
        difference = benchmark - fighter.progression.level
        if difference >= 1:
            return max(1, base * (2 ** floor(difference)))
        if difference <= -1:
            return max(1, floor(base * (0.5 ** floor(-difference))))
        return max(1, base)

    @staticmethod
    def _combat_experience(base: int, fighter: Human, opponent: Human) -> int:
        """Reward underdogs for difficult opponents and taper safe victories."""
        level_gap = opponent.progression.level - fighter.progression.level
        multiplier = max(0.0, 1.0 + (0.25 * level_gap))
        return max(1, floor(base * multiplier))

    def _complete_training(self, fighter: Human) -> TrainingResult:
        """Apply the one training action shared by player and NPC controllers."""
        experience = self.training_experience(fighter)
        levels = fighter.progression.gain_exp(experience)
        self._record("training", f"{fighter.name} trained at the practice dummy.", fighter)
        return TrainingResult(experience, levels)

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
        if activity_type in (
            ActivityType.ARENA_CARD,
            ActivityType.BOUT_CALLED,
            ActivityType.BOUT_POSTPONED,
            ActivityType.BOUT_FORFEIT
        ) and self.player in (actor, target):
            observation = Observation.NOTIFIED
        elif (
            activity_type in (ActivityType.WAGER_RESULT, ActivityType.WAGER_ODDS)
            and actor is self.player
            and player_location is not origin
        ):
            observation = Observation.NOTIFIED
        elif activity_type in (ActivityType.BOUT_ROUND, ActivityType.BOUT_RESULT):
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
        legendary_death = (
            result.reason == "death"
            and loser.win_streak >= 10
        )
        if legendary_death:
            # Capture the champion before applying the death's ordinary loss;
            # the final bout is not part of the Hall record.
            induct(loser, self, "died",
                   f"Year {TimeKeeping.year()}, {TimeKeeping.season()}, turn {TimeKeeping.turn()}",
                   winner.name)
        elif result.reason == "death":
            Name_Generator.release_name(loser.name)
        winner_reward, loser_reward, close_match_bonus = self.bout_rewards(
            winner,
            loser,
            result.reason
        )
        winner.wins += 1
        loser.losses += 1
        winner.win_streak += 1
        winner.streak_purse += self.streak_purse_growth()
        loser.win_streak = 0
        loser.streak_purse = 0
        result.streak_purse_award = claimed_streak_purse
        self._credit_completed_fight(winner)
        self._credit_completed_fight(loser)

        winner_reward += claimed_streak_purse
        winner.inventory.money += winner_reward
        loser.inventory.money += loser_reward
        winner.career_earnings += winner_reward
        loser.career_earnings += loser_reward
        combat_benchmark = self._experience_benchmark()
        winner_experience = self._combat_experience(
            self._scaled_experience(winner, 70, combat_benchmark), loser, winner
        )
        loser_experience = self._combat_experience(
            self._scaled_experience(
            loser,
            30 if result.reason != "yield" else 15,
            combat_benchmark,
            ), winner, loser
        )
        winner.progression.gain_exp(winner_experience)
        loser.progression.gain_exp(loser_experience)
        self._adapt_npc(winner, result)
        self._adapt_npc(loser, result)

        if result.reason == "death":
            self.yearly_deaths += 1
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
            f"{result.rounds} rounds{purse_note}. The close-match premium was "
            f"{close_match_bonus} coins.",
            winner,
            loser
        )
        app_logger().info(
            "Bout result winner=%s loser=%s reason=%s rounds=%s seed=%s "
            "streak_purse=%s close_bonus=%s winner_reward=%s loser_reward=%s",
            result.winner.name,
            result.loser.name,
            result.reason,
            result.rounds,
            result.seed,
            claimed_streak_purse,
            close_match_bonus,
            winner_reward,
            loser_reward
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
        for fighter in self.active_gladiators:
            fighter.annual_fights = 0
            fighter.entry_season = 0
        self.challenge_refusals_this_year.clear()
        self.arena_postponements_this_year.clear()

    def _credit_completed_fight(self, fighter: Human) -> None:
        """Credit a bout once, satisfying a prior-year commitment first."""
        if fighter.id in self.carried_annual_commitments:
            self.carried_annual_commitments.discard(fighter.id)
            return
        fighter.annual_fights += 1

    def annual_fight_requirement(self, fighter: Human) -> int:
        """Return the current calendar year's prorated archive quota."""
        requirement = ANNUAL_FIGHT_REQUIREMENTS.get(fighter.entry_season, 3)
        requirement -= self.annual_refusal_count(fighter)
        requirement -= self.annual_postponement_count(fighter)
        return max(1, requirement)

    def annual_fight_progress(self, fighter: Human) -> int:
        """Count completed fights plus one bout delayed by the finite arena."""
        return fighter.annual_fights + self.annual_commitment_credit(fighter)

    def annual_commitment_credit(self, fighter: Human) -> int:
        """Keep an accepted or active bout from expiring at the year boundary."""
        if fighter.id in self.carried_annual_commitments:
            return 0
        if any(fighter in (bout.first, bout.second) for bout in self.bout_queue):
            return 1
        bout = self.live_bout
        return int(bout is not None and fighter in (bout.first, bout.second))

    def annual_refusal_count(self, fighter: Human) -> int:
        """Count unique gladiators who refused this fighter in the current year."""
        return len(self.challenge_refusals_this_year.get(fighter.id, set()))

    def annual_postponement_count(self, fighter: Human) -> int:
        """Count calls the arena master withdrew this calendar year."""
        return self.arena_postponements_this_year.get(fighter.id, 0)

    def _newcomer_chance(self) -> int:
        """Return the owner's curved recruitment chance for the current roster."""
        population = len(self.active_gladiators)
        lethal_year_bonus = (
            min(self.yearly_deaths * 10, 50)
            if self.yearly_deaths >= LETHAL_YEAR_DEATH_THRESHOLD else 0
        )
        if population > PREFERRED_STABLE_POPULATION:
            return min(1 + lethal_year_bonus, 70)

        shortage = PREFERRED_STABLE_POPULATION - population
        return min(NEWCOMER_BASE_CHANCE + 3 * shortage ** 2 + lethal_year_bonus, 95)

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

    def _spend_npc_points(self, fighter: Human):
        while fighter.progression.bonus_points > 0:
            fighter.spend_stat_point(self._next_development_stat(fighter))

    @staticmethod
    def _next_development_stat(fighter: Human) -> Stat_Enum:
        """Choose the stat furthest behind this gladiator's individual build plan."""
        priorities = fighter.development_priorities or personality_profile(
            fighter.personality
        ).stat_priorities
        values = fighter.stats.as_dict()
        weights = {
            name: len(priorities) - rank
            for rank, name in enumerate(priorities)
        }
        chosen = min(priorities, key=lambda name: values[name] / weights[name])
        return Stat_Enum[chosen.upper()]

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
            preferred = self._next_development_stat(fighter)

        while fighter.progression.bonus_points > 0:
            fighter.spend_stat_point(preferred)

    def _consider_npc_retirement(self):
        """Let eligible NPCs purchase freedom, then consider an ordinary arrival."""
        for fighter in list(self.opponents):
            cost = self.freedom_cost(fighter)
            profile = personality_profile(fighter.personality)
            buys_freedom = (
                profile.freedom_age is not None
                and fighter.inventory.money >= cost
                and profile.freedom_age <= fighter.age < 50
            )
            if fighter.aspiration == "survival":
                buys_freedom = buys_freedom and fighter.age >= 30
            elif fighter.aspiration == "legend":
                buys_freedom = False
            if buys_freedom:
                if self.locations.location_of(fighter) is not self.rooms["hall"]:
                    # Freedom is a ceremony, not a teleport.  The gladiator
                    # must travel to the Hall of Legends before concluding
                    # their career.
                    self._move_npc_toward(fighter, self.rooms["hall"])
                    continue
                fighter.inventory.money -= cost
                fighter.retired = True
                if fighter.win_streak >= 7:
                    induct(fighter, self, "purchased freedom",
                           f"Year {TimeKeeping.year()}, {TimeKeeping.season()}, turn {TimeKeeping.turn()}")
                else:
                    Name_Generator.release_name(fighter.name)
                TimeKeeping._unregister(fighter)
                if self.locations.location_of(fighter) is not None:
                    self.locations.remove(fighter)
                self._record("retirement", f"{fighter.name} retired from the arena.", fighter)
        self._consider_new_arrivals()

    def _process_birthdays(self, fighters: list[Human]):
        """Apply curved aging, annual retirement decisions, and natural mortality."""
        for fighter in list(fighters):
            fighter.current_health = min(fighter.current_health, fighter.max_health)

            if (
                fighter.controller == Controller_Type.AI
                and fighter.age >= 50
                and randint(1, 100) <= personality_profile(fighter.personality).retirement_chance
            ):
                if self.locations.location_of(fighter) is not self.rooms["hall"]:
                    self._move_npc_toward(fighter, self.rooms["hall"])
                    continue
                fighter.retired = True
                if fighter.win_streak >= 7:
                    induct(fighter, self, "retired",
                           f"Year {TimeKeeping.year()}, {TimeKeeping.season()}, turn {TimeKeeping.turn()}")
                else:
                    Name_Generator.release_name(fighter.name)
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
                self.yearly_deaths += 1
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
        entry = {
            "year": TimeKeeping.year(), "season": str(TimeKeeping.season()),
            "turn": TimeKeeping.turn(), "category": category, "message": message
        }
        self.story_log.append(entry)
        with self.story_log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self.events.record(WorldEvent(
            TimeKeeping.year(),
            str(TimeKeeping.season()),
            TimeKeeping.turn(),
            category,
            message,
            [fighter.name for fighter in fighters]
        ))

    def record_story(self, message: str, category: str = "story"):
        """Append displayed narration to the current session transcript."""
        entry = {
            "year": TimeKeeping.year(), "season": str(TimeKeeping.season()),
            "turn": TimeKeeping.turn(), "category": category, "message": message
        }
        self.story_log.append(entry)
        with self.story_log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")

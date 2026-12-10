"""Save and restore the persistent gladiator world."""

from __future__ import annotations

import json
import random
from pathlib import Path
from uuid import UUID

from combat import ActionEvent, AttackEvent, CombatAction, CombatEngine, DefenseReaction, NPCController
from entities import Human, Item
from equipment.armor import Chest, Feet, Hands, Helmet, Legs, ShieldArm, Shoulders
from equipment.materials import Bronze, Iron, Leather, Steel, Wood
from equipment.weapons import Dagger, Fists, Knife, OneHandedMace, OneHandedSword, Spear, TwoHandedMace, TwoHandedSword
from utils import Armor_Slot, Controller_Type, Name_Generator, WeaponSlot
from world import TimeKeeping
from .bouts import ActiveBout, BettingOdds, BoutWager, ScheduledBout
from .events import EventLog, WorldEvent
from .game_state import ArenaSands, GameState, PERSONALITY_MAP, STREAK_PURSE_PER_WIN
from .logging_config import app_logger

ITEM_TYPES: dict[str, type[Item]] = {
    item_type.__name__: item_type for item_type in (
        Chest,
        Dagger,
        Feet,
        Hands,
        Helmet,
        Knife,
        Legs,
        OneHandedMace,
        OneHandedSword,
        ShieldArm,
        Shoulders,
        Spear,
        TwoHandedMace,
        TwoHandedSword
    )
}

MATERIAL_TYPES = {
    material.__name__: material for material in (Wood, Leather, Iron, Bronze, Steel)
}

ARMOR_SLOTS: dict[Armor_Slot, str] = {
    Armor_Slot.HEAD: "head_slot",
    Armor_Slot.SHOULDERS: "shoulder_slot",
    Armor_Slot.CHEST: "chest_slot",
    Armor_Slot.HANDS: "hands_slot",
    Armor_Slot.LEGS: "legs_slot",
    Armor_Slot.FEET: "boots_slot",
    Armor_Slot.SHIELD: "shield_slot"
}

def save_game(game: GameState, path: str | Path):
    """Write the complete playable world to a JSON file."""
    save_path = Path(path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "version": 4,
        "calendar": TimeKeeping.snapshot(),
        "player_id": str(game.player.id),
        "gladiators": [_serialize_human(fighter, game) for fighter in game.gladiators],
        "events": [event.as_dict() for event in game.events.events],
        "finished": game.finished,
        "yearly_deaths": game.yearly_deaths,
        "challenge_cooldowns": [
            {
                "challenger_id": str(challenger_id),
                "opponent_id": str(opponent_id),
                "expires": expires
            }
            for (challenger_id, opponent_id), expires in game.challenge_cooldowns.items()
        ],
        "pending_player_challenges": [
            str(fighter.id) for fighter in game.pending_player_challenges
        ],
        "challenge_refusals_this_year": [
            {
                "challenger_id": str(challenger_id),
                "refuser_ids": [str(fighter_id) for fighter_id in refuser_ids]
            }
            for challenger_id, refuser_ids
            in game.challenge_refusals_this_year.items()
        ],
        "arena_postponements_this_year": {
            str(fighter_id): count
            for fighter_id, count in game.arena_postponements_this_year.items()
        },
        "carried_annual_commitments": [
            str(fighter_id) for fighter_id in game.carried_annual_commitments
        ],
        "market": {
            "stock": [_serialize_item(item) for item in game.catalog]
        },
        "bout_queue": [
            {
                "first_id": str(bout.first.id),
                "second_id": str(bout.second.id),
                "player_bout": bout.player_bout,
                "called": bout.called,
                "organizer_bout": bout.organizer_bout,
                "called_at": bout.called_at,
                "report_deadline": bout.report_deadline,
                "wagers": [
                    {
                        "bettor_id": str(bettor_id),
                        "fighter_id": str(wager.fighter_id),
                        "amount": wager.amount
                    }
                    for bettor_id, wager in bout.wagers.items()
                ],
                "odds": {
                    str(fighter_id): {
                        "numerator": odds.numerator,
                        "denominator": odds.denominator
                    }
                    for fighter_id, odds in bout.odds.items()
                }
            }
            for bout in game.bout_queue
        ],
        "arena_master": {
            "year": game.arena_master_season[0],
            "season": game.arena_master_season[1],
            "cards_scheduled": game.arena_master_cards_scheduled
        },
        "active_bout": _serialize_active_bout(game)
    }
    save_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    app_logger().info(
        "Saved game path=%s player=%s gladiators=%s",
        save_path.resolve(), game.player.name, len(game.gladiators)
    )

def load_game(path: str | Path) -> GameState:
    """Restore a world previously written by save_game."""
    save_path = Path(path)
    data = json.loads(save_path.read_text(encoding="utf-8"))
    save_version = data.get("version", 1)
    if save_version not in (1, 2, 3, 4):
        raise ValueError("Unsupported save version.")

    calendar = data["calendar"]
    TimeKeeping.reset(calendar["year"], calendar["season"], calendar["turn"])

    # Early saves could contain a fighter who had a recorded arena death but
    # received health from a post-bout Fortitude increase. Treat the permanent
    # world record as authoritative and repair those saves on load.
    dead_names = recorded_dead_names(data.get("events", []))
    legacy_streaks = recorded_win_streaks(data.get("events", []))
    for fighter_data in data["gladiators"]:
        streak = legacy_streaks.get(fighter_data["name"].casefold(), 0)
        fighter_data.setdefault("win_streak", streak)
        fighter_data.setdefault("streak_purse", streak * STREAK_PURSE_PER_WIN)
        if fighter_data.get("dead", False) or fighter_data["name"].casefold() in dead_names:
            fighter_data["current_health"] = 0
            fighter_data["conscious"] = False
            fighter_data["location"] = None

    gladiators = [_deserialize_human(fighter_data) for fighter_data in data["gladiators"]]
    player_id = UUID(data["player_id"])
    player = next(fighter for fighter in gladiators if fighter.id == player_id)
    game = GameState(player, gladiators)
    if save_version < 4:
        # Earlier careers were judged against quotas the finite arena could not
        # physically supply. Living careers receive a clean historical ledger;
        # completed careers and permanent records are left untouched.
        for fighter in game.active_gladiators:
            fighter.archive_eligible = True
    game.finished = data.get("finished", False)
    market_data = data.get("market")
    if market_data is not None:
        game.catalog = [
            _deserialize_item(item_data)
            for item_data in market_data.get("stock", [])
        ]

    for fighter, fighter_data in zip(gladiators, data["gladiators"]):
        room_name = fighter_data.get("location")
        if room_name is not None and fighter.alive and not fighter.retired:
            if room_name == "sands":
                sands = game.rooms["sands"]
                assert isinstance(sands, ArenaSands)
                sands.admit(fighter)
            game.locations.place(fighter, game.rooms[room_name])

    game.events = EventLog()
    for event_data in data.get("events", []):
        game.events.record(WorldEvent(**event_data))
    game.yearly_deaths = data.get("yearly_deaths", 0)

    fighters_by_id = {str(fighter.id): fighter for fighter in gladiators}
    game.challenge_cooldowns = {
        (UUID(item["challenger_id"]), UUID(item["opponent_id"])): item["expires"]
        for item in data.get("challenge_cooldowns", [])
    }
    game.pending_player_challenges = [
        fighters_by_id[fighter_id]
        for fighter_id in data.get("pending_player_challenges", [])
        if fighter_id in fighters_by_id
    ]
    game.challenge_refusals_this_year = {
        UUID(item["challenger_id"]): {
            UUID(fighter_id) for fighter_id in item.get("refuser_ids", [])
        }
        for item in data.get("challenge_refusals_this_year", [])
    }
    game.arena_postponements_this_year = {
        UUID(fighter_id): count
        for fighter_id, count in data.get("arena_postponements_this_year", {}).items()
        if fighter_id in fighters_by_id
    }
    game.carried_annual_commitments = {
        UUID(fighter_id)
        for fighter_id in data.get("carried_annual_commitments", [])
        if fighter_id in fighters_by_id
    }
    for bout_data in data.get("bout_queue", []):
        called = bout_data.get("called", False)
        called_at = bout_data.get("called_at")
        report_deadline = bout_data.get("report_deadline")
        if called and called_at is None:
            called_at = game._world_turn_number()
            report_deadline = called_at + 2
        first = fighters_by_id[bout_data["first_id"]]
        second = fighters_by_id[bout_data["second_id"]]
        game.bout_queue.append(ScheduledBout(
            first=first,
            second=second,
            player_bout=bout_data.get("player_bout", False),
            called=called,
            organizer_bout=bout_data.get("organizer_bout", False),
            called_at=called_at,
            report_deadline=report_deadline,
            wagers={
                UUID(wager_data["bettor_id"]): BoutWager(
                    UUID(wager_data["fighter_id"]), wager_data["amount"]
                )
                for wager_data in bout_data.get("wagers", [])
            },
            odds={
                UUID(fighter_id): BettingOdds(
                    odds_data["numerator"], odds_data["denominator"]
                )
                for fighter_id, odds_data in bout_data.get("odds", {}).items()
            } or game._opening_odds(first, second)
        ))

    arena_master = data.get("arena_master")
    if arena_master is not None:
        game.arena_master_season = (
            arena_master.get("year", TimeKeeping.year()),
            arena_master.get("season", TimeKeeping.season(True))
        )
        game.arena_master_cards_scheduled = arena_master.get("cards_scheduled", 0)
    else:
        # Do not ambush a legacy career with retroactive cards immediately on load.
        game.arena_master_season = (TimeKeeping.year(), TimeKeeping.season(True))
        game.arena_master_cards_scheduled = sum(
            TimeKeeping.turn() >= turn for turn in (5, 15)
        )

    active_data = data.get("active_bout")
    if active_data is not None:
        first = fighters_by_id[active_data["first_id"]]
        second = fighters_by_id[active_data["second_id"]]
        engine = CombatEngine(first, second, active_data["seed"])
        engine.round_number = active_data["round_number"]
        engine.events = [
            _deserialize_attack(event_data, fighters_by_id)
            for event_data in active_data.get("events", [])
        ]
        engine.actions = [
            _deserialize_action(event_data, fighters_by_id)
            for event_data in active_data.get("actions", [])
        ]
        game.active_bout = ActiveBout(
            engine,
            NPCController(PERSONALITY_MAP[first.personality]),
            NPCController(PERSONALITY_MAP[second.personality]),
            observed_rounds=active_data.get("observed_rounds", 0),
            observation_interval=active_data.get("observation_interval", 0),
            spectator_rounds={
                UUID(fighter_id): rounds
                for fighter_id, rounds in active_data.get("spectator_rounds", {}).items()
            },
            spectator_experience={
                UUID(fighter_id): experience
                for fighter_id, experience in active_data.get("spectator_experience", {}).items()
            },
            wagers={
                UUID(wager_data["bettor_id"]): BoutWager(
                    UUID(wager_data["fighter_id"]), wager_data["amount"]
                )
                for wager_data in active_data.get("wagers", [])
            },
            odds={
                UUID(fighter_id): BettingOdds(
                    odds_data["numerator"], odds_data["denominator"]
                )
                for fighter_id, odds_data in active_data.get("odds", {}).items()
            } or game._opening_odds(first, second)
        )
        sands = game.rooms["sands"]
        assert isinstance(sands, ArenaSands)
        sands.active_bout = True
        random.setstate(_nested_tuple(active_data["random_state"]))

    Name_Generator.used_names = [fighter.name for fighter in gladiators]
    app_logger().info(
        "Loaded game path=%s player=%s gladiators=%s",
        save_path.resolve(), game.player.name, len(game.gladiators)
    )
    return game

def _serialize_active_bout(game: GameState) -> dict | None:
    bout = game.active_bout
    if bout is None:
        return None
    return {
        "first_id": str(bout.first.id),
        "second_id": str(bout.second.id),
        "seed": bout.engine.seed,
        "round_number": bout.engine.round_number,
        "observed_rounds": bout.observed_rounds,
        "observation_interval": bout.observation_interval,
        "spectator_rounds": {
            str(fighter_id): rounds
            for fighter_id, rounds in bout.spectator_rounds.items()
        },
        "spectator_experience": {
            str(fighter_id): experience
            for fighter_id, experience in bout.spectator_experience.items()
        },
        "wagers": [
            {
                "bettor_id": str(bettor_id),
                "fighter_id": str(wager.fighter_id),
                "amount": wager.amount
            }
            for bettor_id, wager in bout.wagers.items()
        ],
        "odds": {
            str(fighter_id): {
                "numerator": odds.numerator,
                "denominator": odds.denominator
            }
            for fighter_id, odds in bout.odds.items()
        },
        "events": [_serialize_attack(event) for event in bout.engine.events],
        "actions": [_serialize_action(event) for event in bout.engine.actions],
        "random_state": random.getstate()
    }

def _serialize_attack(event: AttackEvent) -> dict:
    return {
        "round_number": event.round_number,
        "attacker_id": str(event.attacker.id),
        "defender_id": str(event.defender.id),
        "attack_roll": event.attack_roll,
        "attack_total": event.attack_total,
        "defense_target": event.defense_target,
        "hit": event.hit,
        "dodged": event.dodged,
        "blocked": event.blocked,
        "raw_damage": event.raw_damage,
        "armor_absorbed": event.armor_absorbed,
        "damage": event.damage,
        "knockout": event.knockout,
        "knockout_prevented": event.knockout_prevented,
        "equipment_broken": event.equipment_broken,
        "weapon_name": event.weapon_name,
        "attack_style": event.attack_style,
        "defense_bonus": event.defense_bonus,
        "dodge_chance": event.dodge_chance,
        "parried": event.parried,
        "riposted": event.riposted,
        "reaction_chance": event.reaction_chance,
        "disarmed_weapon": event.disarmed_weapon,
        "counterattack": event.counterattack,
        "defense_reaction": event.defense_reaction.name if event.defense_reaction is not None else None
    }

def _serialize_action(event: ActionEvent) -> dict:
    return {
        "round_number": event.round_number,
        "actor_id": str(event.actor.id),
        "action": event.action.name,
        "reaction": event.reaction.name if event.reaction is not None else None,
        "weapon_name": event.weapon_name
    }

def _deserialize_action(data: dict, fighters: dict[str, Human]) -> ActionEvent:
    return ActionEvent(
        data["round_number"],
        fighters[data["actor_id"]],
        CombatAction[data["action"]],
        DefenseReaction[data["reaction"]] if data.get("reaction") else None,
        data.get("weapon_name", "")
    )

def _deserialize_attack(data: dict, fighters: dict[str, Human]) -> AttackEvent:
    return AttackEvent(
        round_number=data["round_number"],
        attacker=fighters[data["attacker_id"]],
        defender=fighters[data["defender_id"]],
        attack_roll=data["attack_roll"],
        attack_total=data["attack_total"],
        defense_target=data["defense_target"],
        hit=data["hit"],
        dodged=data.get("dodged", False),
        blocked=data.get("blocked", False),
        raw_damage=data.get("raw_damage", 0),
        armor_absorbed=data.get("armor_absorbed", 0),
        damage=data.get("damage", 0),
        knockout=data.get("knockout", False),
        knockout_prevented=data.get("knockout_prevented", False),
        equipment_broken=data.get("equipment_broken", []),
        weapon_name=data.get("weapon_name", "weapon"),
        attack_style=data.get("attack_style", "weapon"),
        defense_bonus=data.get("defense_bonus", 0),
        dodge_chance=data.get("dodge_chance", 0),
        parried=data.get("parried", False),
        riposted=data.get("riposted", False),
        reaction_chance=data.get("reaction_chance", 0),
        disarmed_weapon=data.get("disarmed_weapon", ""),
        counterattack=data.get("counterattack", False),
        defense_reaction=(
            DefenseReaction[data["defense_reaction"]]
            if data.get("defense_reaction") else None
        )
    )

def _room_key(game: GameState, room) -> str:
    return next(key for key, candidate in game.rooms.items() if candidate is room)

def _nested_tuple(value):
    if isinstance(value, list):
        return tuple(_nested_tuple(item) for item in value)
    return value

def _serialize_human(fighter: Human, game: GameState) -> dict:
    location = game.locations.location_of(fighter)
    room_name = next(
        (key for key, room in game.rooms.items() if room is location),
        None
    )
    return {
        "id": str(fighter.id),
        "name": fighter.name,
        "age": fighter.age,
        "birth_season": fighter._birth_season,
        "entry_season": fighter.entry_season,
        "controller": fighter.controller.name,
        "personality": fighter.personality,
        "aspiration": fighter.aspiration,
        "development_priorities": list(fighter.development_priorities),
        "stats": fighter.stats.as_dict(),
        "progression": {
            "stat_point_rate": 2,
            "level": fighter.progression.level,
            "experience": fighter.progression.current_experience,
            "bonus_points": fighter.progression.bonus_points
        },
        "current_health": fighter.current_health,
        "dead": not fighter.alive,
        "conscious": fighter.conscious,
        "wins": fighter.wins,
        "losses": fighter.losses,
        "kills": fighter.kills,
        "win_streak": fighter.win_streak,
        "streak_purse": fighter.streak_purse,
        "career_earnings": fighter.career_earnings,
        "annual_fights": fighter.annual_fights,
        "archive_eligible": fighter.archive_eligible,
        "retired": fighter.retired,
        "disarmed_weapon_id": str(fighter.disarmed_weapon_id) if fighter.disarmed_weapon_id else None,
        "inventory": _serialize_inventory(fighter),
        "location": room_name
    }

def _deserialize_human(data: dict) -> Human:
    fighter = Human(
        data["name"],
        data["age"],
        Controller_Type[data["controller"]],
        data["birth_season"],
        UUID(data["id"]),
        data.get("personality", "balanced"),
        development_priorities=data.get("development_priorities"),
        aspiration=data.get("aspiration", "glory")
    )
    fighter.entry_season = data.get("entry_season", data["birth_season"])
    fighter.stats.restore(data["stats"])
    progression = data["progression"]
    bonus_points = progression["bonus_points"]
    if progression.get("stat_point_rate") != 2:
        level = max(1, progression["level"])
        bonus_points += max(0, level // 2 - level // 3)
    fighter.progression.restore(
        progression["level"],
        progression["experience"],
        bonus_points
    )
    fighter.current_health = min(data["current_health"], fighter.max_health)
    fighter.conscious = data["conscious"] and fighter.alive
    fighter.wins = data.get("wins", 0)
    fighter.losses = data.get("losses", 0)
    fighter.kills = data.get("kills", 0)
    fighter.win_streak = data.get("win_streak", 0)
    fighter.streak_purse = data.get("streak_purse", 0)
    fighter.career_earnings = data.get("career_earnings", 0)
    fighter.annual_fights = data.get("annual_fights", 0)
    fighter.archive_eligible = data.get("archive_eligible", True)
    fighter.retired = data.get("retired", False)
    _restore_inventory(fighter, data["inventory"])
    fighter.disarmed_weapon_id = (
        UUID(data["disarmed_weapon_id"]) if data.get("disarmed_weapon_id") else None
    )
    if not fighter.alive or fighter.retired:
        TimeKeeping._unregister(fighter)
    return fighter

def recorded_dead_names(events: list[dict]) -> set[str]:
    """Return unique fighter names whose world history contains a death."""
    dead: set[str] = set()
    for event in events:
        participants = event.get("participants", [])
        message = str(event.get("message", ""))
        if event.get("category") == "match" and " by death " in message:
            if len(participants) >= 2:
                dead.add(str(participants[1]).casefold())
        elif event.get("category") == "death" and participants:
            dead.add(str(participants[0]).casefold())
    return dead

def recorded_win_streaks(events: list[dict]) -> dict[str, int]:
    """Rebuild current streaks for saves created before purses were persisted."""
    streaks: dict[str, int] = {}
    for event in events:
        participants = event.get("participants", [])
        if event.get("category") != "match" or len(participants) < 2:
            continue
        winner = str(participants[0]).casefold()
        loser = str(participants[1]).casefold()
        streaks[winner] = streaks.get(winner, 0) + 1
        streaks[loser] = 0
    return streaks

def _serialize_inventory(fighter: Human) -> dict:
    inventory = fighter.inventory
    carried = [_serialize_item(item) for item in inventory.inventory.values()]
    weapons = {}
    if not isinstance(inventory.main_weapon, Fists):
        weapons["main"] = _serialize_item(inventory.main_weapon)
    if not isinstance(inventory.off_hand_weapon, Fists):
        weapons["off"] = _serialize_item(inventory.off_hand_weapon)

    armor = {}
    for slot, attribute in ARMOR_SLOTS.items():
        item = getattr(inventory.armor, attribute)
        if item is not None:
            armor[slot.name] = _serialize_item(item)

    return {
        "money": inventory.money,
        "carried": carried,
        "weapons": weapons,
        "armor": armor
    }

def _restore_inventory(fighter: Human, data: dict):
    inventory = fighter.inventory
    inventory.money = data.get("money", 0)

    for item_data in data.get("carried", []):
        inventory.add(_deserialize_item(item_data))

    main_weapon = data.get("weapons", {}).get("main")
    if main_weapon is not None:
        item = _deserialize_item(main_weapon)
        inventory.add(item)
        inventory.equip_weapon(item, WeaponSlot.MAIN_HAND)

    off_weapon = data.get("weapons", {}).get("off")
    if off_weapon is not None:
        item = _deserialize_item(off_weapon)
        inventory.add(item)
        inventory.equip_weapon(item, WeaponSlot.OFF_HAND)

    for slot_name, item_data in data.get("armor", {}).items():
        item = _deserialize_item(item_data)
        inventory.add(item)
        inventory.equip_armor(item, Armor_Slot[slot_name])

def _serialize_item(item: Item) -> dict:
    data = {
        "id": str(item.id),
        "type": type(item).__name__,
        "name": item._base_name,
        "material": type(item.material).__name__
    }
    if hasattr(item, "current_durability"):
        data["current_durability"] = item.current_durability
        data["max_durability"] = item.max_durability
    return data

def _deserialize_item(data: dict) -> Item:
    item_type = ITEM_TYPES[data["type"]]
    material_type = MATERIAL_TYPES[data["material"]]
    item = item_type(data["name"], material_type())
    item._id = UUID(data["id"])
    if "current_durability" in data:
        item.current_durability = data["current_durability"]
        item.max_durability = data["max_durability"]
    return item

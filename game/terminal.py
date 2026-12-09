"""Provide the playable terminal interface for the simulator."""

from __future__ import annotations

import shlex
from pathlib import Path
from collections.abc import Callable

from combat import ActionEvent, AttackEvent, CombatAction, CombatChoice, DefenseReaction
from dialogue import ArmorContext, WeaponContext
from entities import Armor, Shield, Weapon
from equipment.armor import Chest, Feet, Hands, Helmet, Legs, ShieldArm, Shoulders
from equipment.weapons import Fists
from utils import Armor_Slot, Name_Generator, Stat_Enum, WeaponSlot
from world import TimeKeeping
from world.scenes import Direction, MissingExitException
from .game_state import GameState
from .narration import WorldNarrator
from .persistence import load_game, save_game
from .player_challenges import issue_player_challenge

InputFunction = Callable[[str], str]
OutputFunction = Callable[[str], None]

DIRECTION_COMMANDS = {
    "north": Direction.NORTH,
    "n": Direction.NORTH,
    "south": Direction.SOUTH,
    "s": Direction.SOUTH,
    "east": Direction.EAST,
    "e": Direction.EAST,
    "west": Direction.WEST,
    "w": Direction.WEST,
    "up": Direction.UP,
    "u": Direction.UP,
    "down": Direction.DOWN,
    "d": Direction.DOWN
}

STAT_COMMANDS = {
    "strength": Stat_Enum.STRENGTH,
    "str": Stat_Enum.STRENGTH,
    "dexterity": Stat_Enum.DEXTERITY,
    "dex": Stat_Enum.DEXTERITY,
    "agility": Stat_Enum.AGILITY,
    "agi": Stat_Enum.AGILITY,
    "fortitude": Stat_Enum.FORTITUDE,
    "for": Stat_Enum.FORTITUDE,
    "luck": Stat_Enum.LUCK,
    "luc": Stat_Enum.LUCK
}

class TerminalGame:
    """Translate terminal commands into isolated game-system calls."""

    def __init__(
        self,
        input_function: InputFunction = input,
        output_function: OutputFunction = print,
        save_path: str | Path = "savegame.json"
    ):
        self.input = input_function
        self.output = output_function
        self.save_path = Path(save_path)
        self.game: GameState | None = None
        self._returning_to_game = False
        self._combat_round = 0

    def run(self, game: GameState | None = None):
        """Open the game loop until the player quits or their career ends."""
        if game is not None:
            self._returning_to_game = False
            self.game = game
        else:
            self.game = self._start_game()
        self.output("\nGLADIATOR SIMULATOR")
        self.output(WorldNarrator.opening(self.game, self._returning_to_game))
        self.output("Type 'help' for available commands.")
        self._look()

        while not self.game.finished:
            notice = self.game.player_reporting_notice()
            if notice:
                self.output(notice)
            try:
                command = self.input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                self.output("\nLeaving the arena.")
                break

            if not command:
                continue
            keep_playing = self._handle_command(command)
            self._show_world_activities()
            if not keep_playing:
                break

        if self.game.finished:
            if self.game.player.retired:
                self.output("Your gladiator's active career has ended in retirement.")
            elif not self.game.player.alive:
                self.output("Your gladiator has died. Their history remains in the world log.")

    def _start_game(self) -> GameState:
        if self.save_path.exists():
            answer = self.input("Load the existing save? [Y/n] ").strip().lower()
            if answer in ("", "y", "yes"):
                self._returning_to_game = True
                return load_game(self.save_path)

        suggested_name = Name_Generator.suggest_name()
        name = self.input(f"Gladiator name [{suggested_name}]: ").strip() or suggested_name
        return GameState.new(name)

    def _handle_command(self, command_string: str) -> bool:
        assert self.game is not None
        try:
            parts = shlex.split(command_string)
        except ValueError as error:
            self.output(str(error))
            return True

        command = parts[0].lower()
        arguments = parts[1:]

        try:
            if command in DIRECTION_COMMANDS:
                self.game.move_player(DIRECTION_COMMANDS[command])
                self._look()
            elif command == "go" and arguments:
                direction = DIRECTION_COMMANDS.get(arguments[0].lower())
                if direction is None:
                    self.output("That is not a valid direction.")
                else:
                    self.game.move_player(direction)
                    self._look()
            elif command in ("look", "l"):
                self._look_at(arguments) if arguments else self._look()
            elif command == "help":
                self._help()
            elif command == "stats":
                self._stats(arguments)
            elif command == "inspect":
                self._inspect(arguments)
            elif command == "roster":
                self._roster()
            elif command == "inventory":
                self._inventory()
            elif command == "equipment":
                self._equipment()
            elif command == "challenge":
                self._challenge(arguments)
            elif command in ("accept", "decline"):
                self._answer_challenge(command == "accept", arguments)
            elif command == "schedule":
                self._schedule()
            elif command in ("fight", "enter"):
                self._begin_called_bout()
            elif command == "watch":
                self._watch()
            elif command == "wait":
                self.game.wait()
                self.output("You wait in place for one turn.")
            elif command == "wager":
                self._wager(arguments)
            elif command == "train":
                result = self.game.train()
                self.output(WorldNarrator.player_training(
                    self.game.player, result.levels, result.experience
                ))
            elif command == "rest":
                resting_place = self.game.locations.location_of(self.game.player)
                recovered = self.game.rest()
                self.output(WorldNarrator.player_rest(
                    self.game.player,
                    recovered,
                    resting_place is self.game.rooms["infirmary"]
                ))
            elif command == "market":
                self._market()
            elif command == "buy":
                self._buy(arguments)
            elif command == "sell":
                self._sell(arguments)
            elif command == "equip":
                self._equip(arguments)
            elif command == "unequip":
                self._unequip(arguments)
            elif command == "spend":
                self._spend(arguments)
            elif command == "log":
                self._log(arguments)
            elif command == "history":
                self._history(arguments)
            elif command == "talk":
                self._talk(arguments)
            elif command == "save":
                path = Path(arguments[0]) if arguments else self.save_path
                save_game(self.game, path)
                self.output(f"The record keeper dries the ink and closes the ledger. Game saved to {path}.")
            elif command == "retire":
                self._retire()
            elif command in ("quit", "exit"):
                return False
            else:
                self.output("Unknown command. Type 'help' for assistance.")
        except (RuntimeError, ValueError, MissingExitException) as error:
            self.output(str(error))
        return True

    def _look(self):
        assert self.game is not None
        location = self.game.locations.location_of(self.game.player)
        assert location is not None
        self.output(f"\n{location.name}")
        self.output(WorldNarrator.room(self.game, location))

    def _help(self):
        self.output(
            "Commands:\n"
            "  north/south/east/west/up/down - move through a connected room\n"
            "  wait - spend one turn in your current room\n"
            "  look, look <fighter>, stats [fighter], inspect <fighter>\n"
            "  roster, inventory, equipment\n"
            "  challenge <fighter> - propose and schedule a bout\n"
            "  accept [fighter], decline [fighter] - answer an offered challenge\n"
            "  schedule, watch, wager <fighter> <coins>, fight\n"
            "  train, rest, market, buy <number>, sell <number>\n"
            "  equip <number> [main|off], unequip <slot>, spend <stat>\n"
            "  log [matches|deaths], history <name>, talk <number>\n"
            "  save [path], retire, quit"
        )

    def _stats(self, arguments: list[str]):
        assert self.game is not None
        fighter = self.game.player
        if arguments:
            fighter = self._roster_fighter(arguments)
        self._show_fighter(fighter)

    def _show_fighter(self, fighter):
        commitment = self.game.annual_commitment_credit(fighter)
        commitment_note = " (includes one committed bout)" if commitment else ""
        health_line = (
            f"HP {fighter.current_health}/{fighter.max_health}"
            if fighter is self.game.player else
            f"Maximum HP {fighter.max_health}; present wounds are not entered in the public ledger"
        )
        self.output(
            f"{fighter.name} | Age {fighter.age} | Level {fighter.progression.level}\n"
            f"{health_line} | Coins {fighter.inventory.money}\n"
            f"Age condition: {fighter.age_condition} "
            f"({fighter.physical_age_modifier:+d} physical modifier)\n"
            f"STR {fighter.stats.strength}  DEX {fighter.stats.dexterity}  "
            f"AGI {fighter.stats.agility}  FOR {fighter.stats.fortitude}  LUCK {fighter.stats.luck}\n"
            f"Record {fighter.wins}-{fighter.losses}, Kills {fighter.kills} | "
            f"Streak {fighter.win_streak}, Purse {fighter.streak_purse} coins | "
            f"Unspent points {fighter.progression.bonus_points}\n"
            f"Hall status: {'eligible' if fighter.win_streak >= 7 else 'not yet eligible'} | "
            f"Challenges refused this year: {self.game.annual_refusal_count(fighter)}"
        )

    def _inspect(self, arguments: list[str]):
        assert self.game is not None
        if not arguments:
            raise ValueError("Provide a gladiator name.")
        fighter = self._named_fighter(arguments, self.game.gladiators)
        self._show_fighter(fighter)
        status = "retired" if fighter.retired else "dead" if not fighter.alive else "active"
        hall_status = fighter.win_streak >= 7
        self.output(
            f"Career status: {status}; Hall status: {'eligible' if hall_status else 'not yet eligible'}; "
            f"Hall induction eligibility: {hall_status} (requires a 7-win streak)."
        )

    def _roster(self):
        assert self.game is not None
        self.output(f"Active stable average: level {self.game.average_stable_level:.1f}.")
        for index, fighter in enumerate(self.game.opponents, 1):
            location = self.game.locations.location_of(fighter)
            scheduled = self.game.scheduled_position(fighter)
            if self.game.active_bout is not None and fighter in (
                self.game.active_bout.first, self.game.active_bout.second
            ):
                activity = "fighting on the sands"
            elif scheduled is not None:
                activity = f"scheduled bout {scheduled}"
            else:
                activity = location.name if location is not None else "whereabouts unknown"
            self.output(
                f"{index}. {fighter.name} - level {fighter.progression.level}, "
                f"maximum HP {fighter.max_health}, "
                f"record {fighter.wins}-{fighter.losses}, streak {fighter.win_streak}, "
                f"purse {fighter.streak_purse} coins, {activity}"
            )

    def _inventory(self):
        assert self.game is not None
        items = list(self.game.player.inventory.inventory.values())
        self.output(f"Coins: {self.game.player.inventory.money}")
        if not items:
            self.output("Your footchest is empty.")
        for index, item in enumerate(items, 1):
            condition = ""
            if hasattr(item, "current_durability"):
                condition = f" ({item.current_durability}/{item.max_durability})"
            self.output(f"{index}. {item.name}{condition}")

    def _equipment(self):
        assert self.game is not None
        inventory = self.game.player.inventory
        self.output(f"Main hand: {inventory.main_weapon.name}")
        self.output(f"Off hand: {inventory.off_hand_weapon.name}")
        for slot in Armor_Slot:
            attribute = {
                Armor_Slot.HEAD: "head_slot",
                Armor_Slot.SHOULDERS: "shoulder_slot",
                Armor_Slot.CHEST: "chest_slot",
                Armor_Slot.HANDS: "hands_slot",
                Armor_Slot.LEGS: "legs_slot",
                Armor_Slot.FEET: "boots_slot",
                Armor_Slot.SHIELD: "shield_slot"
            }[slot]
            item = getattr(inventory.armor, attribute)
            self.output(f"{slot.name.title()}: {item.name if item is not None else 'empty'}")

    def _challenge(self, arguments: list[str]):
        assert self.game is not None
        if not arguments:
            self._roster()
            arguments = self._prompt_for_fighter("Challenge whom? ")
        opponent = self._roster_fighter(arguments)
        outcome = issue_player_challenge(self.game, opponent)
        for index, paragraph in enumerate(WorldNarrator.player_challenge(self.game, outcome)):
            self.output(("\n" if index == 0 else "") + paragraph)

    def _answer_challenge(self, accepted: bool, arguments: list[str]):
        assert self.game is not None
        offers = self.game.pending_player_challenges
        if not offers:
            raise RuntimeError("No gladiator is waiting for your answer.")
        if arguments:
            challenger = self._named_fighter(arguments, offers)
        elif len(offers) == 1:
            challenger = offers[0]
        else:
            names = ", ".join(fighter.name for fighter in offers)
            raise RuntimeError(f"Name the challenger you are answering: {names}.")

        position = self.game.respond_to_challenge(challenger, accepted)
        if position is None:
            self.output(WorldNarrator.challenge_refusal(self.game.player, challenger))
        else:
            self.output(WorldNarrator.challenge_scheduled(challenger, position))

    def _begin_called_bout(self):
        assert self.game is not None
        if not self.game.bout_queue or self.game.player not in (
            self.game.bout_queue[0].first,
            self.game.bout_queue[0].second
        ):
            raise RuntimeError("Your bout has not been called to the sands.")
        scheduled = self.game.bout_queue[0]
        opponent = scheduled.second if scheduled.first is self.game.player else scheduled.first
        origin = self.game.locations.location_of(self.game.player)
        assert origin is not None
        if not scheduled.called:
            raise RuntimeError("Your bout is next, but the arena officials have not called it yet.")
        if origin is not self.game.rooms["arena_gate"]:
            raise RuntimeError("Report to the Arena Gate before entering your called bout.")
        if self.game.active_bout is not None:
            raise RuntimeError("Another bout still occupies the sacred sands. Use 'watch' or 'wait'.")
        self._combat_round = 0
        self.output("\n" + WorldNarrator.combat_opening(self.game.player, opponent))
        result = self.game.begin_player_bout(
            self._choose_combat_action,
            observer=self._show_combat_events
        )
        ending = WorldNarrator.combat_ending(result)
        aftermath = WorldNarrator.combat_aftermath(self.game.player, origin, result)
        self.output(ending)
        self.output(aftermath)
        self.game.record_story(ending, "combat")
        self.game.record_story(aftermath, "combat")

    def _schedule(self):
        assert self.game is not None
        if self.game.active_bout is not None:
            self.output(
                f"On the sands now: {self.game.active_bout.first.name} against "
                f"{self.game.active_bout.second.name}, round {self.game.active_bout.engine.round_number}."
            )
        else:
            self.output("The sacred sands are currently empty.")
        if not self.game.bout_queue:
            self.output("No later bouts are written on the schedule.")
            return
        self.output("Upcoming bouts:")
        for position, bout in enumerate(self.game.bout_queue, 1):
            authority = " [ARENA MASTER]" if bout.organizer_bout else " [EXHIBITION]"
            called = (
                f" - CALLED; report by {self.game.calendar_label(bout.report_deadline)}"
                if bout.called and bout.report_deadline is not None else ""
            )
            self.output(
                f"  {position}. {bout.first.name} against {bout.second.name}"
                f"{authority}{called}"
            )

    def _watch(self):
        assert self.game is not None
        bout = self.game.active_bout_status()
        if bout is None:
            raise RuntimeError("The sacred sands are empty. There is no bout to watch.")
        self.output(WorldNarrator.watch_bout(self.game.player, bout))
        self.game.watch_bout()

    def _wager(self, arguments: list[str]):
        assert self.game is not None
        bout = self.game.active_bout_status()
        if bout is None:
            if not self.game.bout_queue:
                raise RuntimeError("There are no scheduled bouts open for wagering.")
            self.output("Future bouts open for wagering:")
            for position, scheduled in enumerate(self.game.bout_queue, 1):
                self.output(
                    f"{position}. {scheduled.first.name} ({scheduled.odds[scheduled.first.id].label}) "
                    f"against {scheduled.second.name} ({scheduled.odds[scheduled.second.id].label})"
                )
            self.output("Use 'wager <fighter> <coins>' to choose a fighter by name.")
            if not arguments:
                return
            try:
                amount = int(arguments[-1])
            except ValueError as error:
                raise ValueError("The wager must end with a number of coins.") from error
            fighter = self._named_fighter(arguments[:-1], [
                fighter for bout in self.game.bout_queue
                for fighter in (bout.first, bout.second)
            ])
            self.game.place_wager(self.game.player, fighter, amount)
            return
        fighters = [bout.first, bout.second]
        existing = bout.wagers.get(self.game.player.id)
        if not arguments:
            first_odds = bout.odds[bout.first.id].label
            second_odds = bout.odds[bout.second.id].label
            self.output(
                f"1. {bout.first.name} - {first_odds}\n"
                f"2. {bout.second.name} - {second_odds}\n"
                f"Coins available: {self.game.player.inventory.money}"
            )
            if existing is not None:
                backed = next(fighter for fighter in fighters if fighter.id == existing.fighter_id)
                self.output(f"Your current wager is {existing.amount} coins on {backed.name}.")
            if bout.engine.round_number > 0:
                self.output("The opening odds remain posted, but betting closed at the first exchange.")
            else:
                self.output("Use 'wager <fighter> <coins>' to place or increase a wager.")
            return
        if len(arguments) < 2:
            raise ValueError("Name a fighter and the number of coins to wager.")
        try:
            amount = int(arguments[-1])
        except ValueError as error:
            raise ValueError("The wager must end with a number of coins.") from error
        reference = arguments[:-1]
        try:
            index = int(" ".join(reference)) - 1
        except ValueError:
            fighter = self._named_fighter(reference, fighters)
        else:
            if not 0 <= index < len(fighters):
                raise ValueError("Choose fighter 1 or 2 from the live bout.")
            fighter = fighters[index]
        self.game.place_wager(self.game.player, fighter, amount)

    def _choose_combat_action(self, fighter, opponent) -> CombatChoice:
        self._combat_round += 1
        while True:
            self.output(f"\nRound {self._combat_round}")
            self.output(WorldNarrator.round_status(fighter, opponent, self._combat_round))
            actions = "attack/defend/recover/yield" if fighter.disarmed_weapon_id else "attack/defend/yield"
            answer = self.input(f"Action [{actions}]: ").strip().lower()
            if answer in ("attack", "a"):
                return CombatChoice(CombatAction.ATTACK)
            if answer in ("defend", "d"):
                reaction = self._choose_defense_reaction(fighter)
                combat_choice = CombatChoice(CombatAction.DEFEND, reaction)
                self.output(WorldNarrator.chosen_action(combat_choice, self._combat_round))
                return combat_choice
            if answer in ("recover", "r") and fighter.disarmed_weapon_id is not None:
                combat_choice = CombatChoice(CombatAction.RECOVER_WEAPON)
                self.output(WorldNarrator.chosen_action(combat_choice, self._combat_round))
                return combat_choice
            if answer in ("yield", "y"):
                self.output(WorldNarrator.chosen_action(CombatAction.YIELD, self._combat_round))
                return CombatChoice(CombatAction.YIELD)
            self.output(f"Choose {actions.replace('/', ', ')}.")

    def _choose_defense_reaction(self, fighter) -> DefenseReaction:
        armed = not isinstance(fighter.inventory.main_weapon, Fists)
        choices = "parry/dodge/riposte/counter" if armed else "dodge/counter"
        while True:
            answer = self.input(f"Ready [{choices}]: ").strip().lower()
            reactions = {
                "parry": DefenseReaction.PARRY,
                "p": DefenseReaction.PARRY,
                "dodge": DefenseReaction.DODGE,
                "d": DefenseReaction.DODGE,
                "riposte": DefenseReaction.RIPOSTE,
                "r": DefenseReaction.RIPOSTE,
                "counter": DefenseReaction.COUNTER,
                "c": DefenseReaction.COUNTER
            }
            reaction = reactions.get(answer)
            if reaction is not None and (armed or reaction in (DefenseReaction.DODGE, DefenseReaction.COUNTER)):
                return reaction
            if not armed and reaction in (DefenseReaction.PARRY, DefenseReaction.RIPOSTE):
                self.output("You need a weapon in hand to attempt that reaction.")
            else:
                self.output(f"Choose {choices.replace('/', ', ')}.")

    def _show_combat_events(self, events: list[ActionEvent | AttackEvent]):
        for event in events:
            if isinstance(event, ActionEvent):
                if event.actor is not self.game.player:
                    description = WorldNarrator.combat_action(event)
                    if description:
                        self.output(description)
                        self.game.record_story(description, "combat")
                continue
            for line in WorldNarrator.attack(event):
                self.output(line)
                self.game.record_story(line, "combat")

    def _show_world_activities(self):
        assert self.game is not None
        activities = self.game.observed_activities()
        if not activities:
            return
        self.output("\nAround you, the world moves on:")
        for activity in activities:
            for line in WorldNarrator.activity(activity):
                self.output(line)

    def _market(self):
        assert self.game is not None
        if self.game.locations.location_of(self.game.player) is not self.game.rooms["market"]:
            raise RuntimeError("Visit the Equipment Market to browse its stock.")
        self.output(WorldNarrator.market_browse(self.game.player))
        self.output(
            f"The annual restock is in {self.game.market_turns_until_refresh()} "
            "world turn(s)."
        )
        if not self.game.catalog:
            self.output("The racks have been picked clean until then.")
            return
        for index, item in enumerate(self.game.catalog, 1):
            self.output(f"{index}. {item.name} - {item.value} coins")

    def _buy(self, arguments: list[str]):
        assert self.game is not None
        index = self._number_argument(arguments) - 1
        item = self.game.catalog[index] if 0 <= index < len(self.game.catalog) else None
        if self.game.buy(index):
            assert item is not None
            self.output(WorldNarrator.purchase(self.game.player, item))
        else:
            self.output("You cannot complete that purchase.")

    def _sell(self, arguments: list[str]):
        assert self.game is not None
        items = list(self.game.player.inventory.inventory.values())
        index = self._number_argument(arguments) - 1
        if index < 0 or index >= len(items):
            raise ValueError("Choose an item from your inventory.")
        item = items[index]
        if self.game.sell(item):
            self.output(WorldNarrator.sale(self.game.player, item))

    def _equip(self, arguments: list[str]):
        assert self.game is not None
        items = list(self.game.player.inventory.inventory.values())
        index = self._number_argument(arguments) - 1
        if index < 0 or index >= len(items):
            raise ValueError("Choose an item from your inventory.")
        item = items[index]
        inventory = self.game.player.inventory

        if isinstance(item, Weapon):
            slot = WeaponSlot.OFF_HAND if len(arguments) > 1 and arguments[1].lower() == "off" else WeaponSlot.MAIN_HAND
            result = inventory.equip_weapon(item, slot)
            context = result.get_context(WeaponContext)
            if context is not None and context.success_status and slot == WeaponSlot.MAIN_HAND:
                self.game.player.disarmed_weapon_id = None
        elif isinstance(item, (Armor, Shield)):
            slot_map = {
                Helmet: Armor_Slot.HEAD,
                Shoulders: Armor_Slot.SHOULDERS,
                Chest: Armor_Slot.CHEST,
                Hands: Armor_Slot.HANDS,
                Legs: Armor_Slot.LEGS,
                Feet: Armor_Slot.FEET,
                ShieldArm: Armor_Slot.SHIELD
            }
            slot = next(slot for item_type, slot in slot_map.items() if isinstance(item, item_type))
            result = inventory.equip_armor(item, slot)
            context = result.get_context(ArmorContext)
        else:
            raise ValueError("That item cannot be equipped.")

        self.output(WorldNarrator.equipment_change(
            self.game.player,
            item,
            context is not None and context.success_status
        ))

    def _unequip(self, arguments: list[str]):
        assert self.game is not None
        if not arguments:
            raise ValueError("Specify a slot to unequip.")
        slot_name = arguments[0].lower()
        if slot_name in ("main", "off"):
            slot = WeaponSlot.MAIN_HAND if slot_name == "main" else WeaponSlot.OFF_HAND
            result = self.game.player.inventory.unequip_weapon(slot)
            context = result.get_context(WeaponContext)
        else:
            armor_slots = {slot.name.lower(): slot for slot in Armor_Slot}
            if slot_name not in armor_slots:
                raise ValueError("Unknown equipment slot.")
            result = self.game.player.inventory.unequip_armor(armor_slots[slot_name])
            context = result.get_context(ArmorContext)
        self.output(WorldNarrator.equipment_removed(
            self.game.player,
            context is not None and context.success_status
        ))

    def _spend(self, arguments: list[str]):
        assert self.game is not None
        if not arguments or arguments[0].lower() not in STAT_COMMANDS:
            raise ValueError("Choose strength, dexterity, agility, fortitude, or luck.")
        stat_name = arguments[0].lower()
        if self.game.player.spend_stat_point(STAT_COMMANDS[stat_name]):
            display_name = STAT_COMMANDS[stat_name].name.lower()
            self.output(WorldNarrator.stat_increase(self.game.player, display_name))
        else:
            self.output("You do not have an available attribute point.")

    def _log(self, arguments: list[str]):
        assert self.game is not None
        category = None
        if arguments and arguments[0].lower() in ("matches", "match"):
            category = "match"
        elif arguments and arguments[0].lower() in ("deaths", "death"):
            events = [
                event for event in self.game.events.events
                if event.category == "death" or " by death " in event.message
            ]
            self._show_events(events[-10:])
            return
        self._show_events(self.game.events.recent(10, category))

    def _history(self, arguments: list[str]):
        assert self.game is not None
        if not arguments:
            raise ValueError("Provide a gladiator name.")
        self._show_events(self.game.events.history(" ".join(arguments)))

    def _show_events(self, events):
        if not events:
            self.output("No matching events were found.")
        for event in events:
            self.output(f"{event.year} {event.season} {event.turn}: {event.message}")

    def _talk(self, arguments: list[str]):
        assert self.game is not None
        if not arguments:
            nearby = [
                fighter for fighter in self.game.opponents
                if self.game.locations.location_of(fighter) is self.game.locations.location_of(self.game.player)
            ]
            if not nearby:
                raise RuntimeError("No other gladiators are close enough to speak with.")
            self.output("Nearby gladiators:")
            for fighter in nearby:
                self.output(f"  [{self.game.opponents.index(fighter) + 1}] {fighter.name}")
            arguments = self._prompt_for_fighter("Talk to whom? ")
        fighter = self._roster_fighter(arguments)
        if self.game.locations.location_of(fighter) is not self.game.locations.location_of(self.game.player):
            raise RuntimeError(f"{fighter.name} is not here.")
        for line in WorldNarrator.conversation(self.game, fighter):
            self.output(line)

    def _retire(self):
        assert self.game is not None
        cost = self.game.freedom_cost(self.game.player)
        if self.game.retire_player():
            self.output(WorldNarrator.retirement(self.game.player))
        else:
            self.output(f"Freedom costs {cost} coins. You cannot yet afford it.")

    def _look_at(self, arguments: list[str]):
        assert self.game is not None
        if arguments and arguments[0].lower() == "at":
            arguments = arguments[1:]
        if not arguments:
            self._look()
            return
        fighter = self._roster_fighter(arguments)
        player_location = self.game.locations.location_of(self.game.player)
        live = self.game.live_bout
        if live is not None and fighter in (live.first, live.second) and player_location in (
            self.game.rooms["gallery"], self.game.rooms["arena_gate"]
        ):
            opponent = live.second if fighter is live.first else live.first
            self.output("\n" + WorldNarrator.bout_fighter(fighter, opponent))
            return
        if self.game.locations.location_of(fighter) is not player_location:
            raise RuntimeError(f"You do not see {fighter.name} here.")
        self.output("\n" + WorldNarrator.fighter(self.game.player, fighter))

    def _roster_fighter(self, reference: list[str] | str):
        assert self.game is not None
        values = [reference] if isinstance(reference, str) else reference
        value = " ".join(values).strip()
        if not value:
            raise ValueError("Choose a gladiator by name or roster number.")
        try:
            index = int(value) - 1
        except ValueError:
            return self._named_fighter(values, self.game.opponents)
        if 0 <= index < len(self.game.opponents):
            return self.game.opponents[index]
        raise ValueError("Choose a gladiator by name or a visible roster number.")

    @staticmethod
    def _named_fighter(reference: list[str], fighters: list):
        value = " ".join(reference).strip().casefold()
        exact = [fighter for fighter in fighters if fighter.name.casefold() == value]
        if exact:
            return exact[0]
        partial = [
            fighter for fighter in fighters
            if fighter.name.casefold().startswith(value)
            or value in (part.casefold() for part in fighter.name.split())
        ]
        if len(partial) == 1:
            return partial[0]
        if len(partial) > 1:
            names = ", ".join(fighter.name for fighter in partial)
            raise ValueError(f"That name is ambiguous: {names}.")
        raise ValueError("No gladiator with that name was found.")

    def _prompt_for_fighter(self, prompt: str) -> list[str]:
        answer = self.input(prompt).strip()
        if not answer:
            raise ValueError("Choose a gladiator by name or roster number.")
        try:
            return shlex.split(answer)
        except ValueError as error:
            raise ValueError(str(error)) from error

    @staticmethod
    def _number_argument(arguments: list[str]) -> int:
        if not arguments:
            raise ValueError("A numbered selection is required.")
        try:
            return int(arguments[0])
        except ValueError as error:
            raise ValueError("A numbered selection is required.") from error


if __name__ == "__main__":
    TerminalGame().run()

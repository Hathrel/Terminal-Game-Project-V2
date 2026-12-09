"""Verify graphical-interface support without requiring a display."""

import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

from combat import CombatAction, CombatChoice
from equipment.armor import Helmet
from equipment.materials import Bronze
from equipment.weapons import Dagger, Fists
from game import GameState, load_game, save_game
from game.player_bout import PlayerBoutSession
from game.events import WorldEvent
from game.narration import WorldNarrator
from game.player_actions import equip_item, unequip_armor, unequip_weapon
from game.pygame_app import ClickTarget, GRAPHICAL_COMMANDS, PygameGame, pygame
from game.save_library import SaveLibrary
from game.settings import GameSettings
from game.terminal import TerminalGame
from utils import Armor_Slot, Stat_Enum, WeaponSlot
from world import TimeKeeping
from world.scenes import Direction

TEST_DATA = Path(__file__).parent / ".test_data"


class SaveLibraryTests(unittest.TestCase):
    def tearDown(self):
        for path in TEST_DATA.glob("interface_*.json"):
            path.unlink(missing_ok=True)
        for path in TEST_DATA.glob("interface_*_saves"):
            shutil.rmtree(path, ignore_errors=True)

    def test_save_summary_exposes_menu_metadata(self):
        game = GameState.new("Menu Champion")
        game.player.wins = 9
        game.player.losses = 3
        game.player.kills = 2
        game.player.age = 31
        game.player.progression.restore(7, 22, 1)
        library = SaveLibrary(TEST_DATA)
        path = TEST_DATA / "interface_summary.json"
        save_game(game, path)

        summary = library.read_summary(path)

        self.assertEqual(summary.gladiator_name, "Menu Champion")
        self.assertEqual(summary.record, "9-3 | 2 kills")
        self.assertEqual(summary.age, 31)
        self.assertEqual(summary.level, 7)

    def test_save_summary_treats_a_recorded_death_as_permanent(self):
        game = GameState.new("Archive Ghost")
        game.player.current_health = 30
        game.player.conscious = False
        game.events.record(WorldEvent(
            83, "Ver", 4, "match",
            f"An Opponent defeated {game.player.name} by death in 4 rounds.",
            ["An Opponent", game.player.name]
        ))
        library = SaveLibrary(TEST_DATA)
        path = TEST_DATA / "interface_dead_summary.json"
        save_game(game, path)

        summary = library.read_summary(path)

        self.assertFalse(summary.alive)

    def test_save_library_renames_duplicates_and_deletes_inside_its_directory(self):
        game = GameState.new("File Keeper")
        library = SaveLibrary(TEST_DATA)
        path = TEST_DATA / "interface_files.json"
        save_game(game, path)

        renamed = library.rename(path, "interface_favored")
        duplicate = library.duplicate(renamed)

        self.assertTrue(renamed.exists())
        self.assertTrue(duplicate.exists())
        library.delete(duplicate)
        self.assertFalse(duplicate.exists())

    def test_deleted_legacy_import_is_not_recreated_on_the_next_startup(self):
        source = TEST_DATA / "interface_legacy_source.json"
        save_game(GameState.new("Legacy Champion"), source)
        library = SaveLibrary(TEST_DATA / "interface_legacy_saves")

        imported = library.import_legacy(source)
        self.assertIsNotNone(imported)
        library.delete(imported)

        imported_again = library.import_legacy(source)

        self.assertIsNone(imported_again)
        self.assertFalse((library.directory / source.name).exists())

    def test_existing_legacy_copy_gets_a_migration_receipt(self):
        source = TEST_DATA / "interface_existing_source.json"
        save_game(GameState.new("Existing Champion"), source)
        library = SaveLibrary(TEST_DATA / "interface_existing_saves")
        destination = library.directory / source.name
        shutil.copy2(source, destination)

        self.assertEqual(library.import_legacy(source), destination.resolve())
        library.delete(destination)

        self.assertIsNone(library.import_legacy(source))


class NewGamePlusTests(unittest.TestCase):
    def test_new_game_plus_restores_youth_and_builds_stronger_peers(self):
        retired = GameState.new("Returned Veteran")
        player = retired.player
        player.stats.restore({
            "strength": 7,
            "dexterity": 5,
            "agility": 4,
            "fortitude": 6,
            "luck": 3
        })
        player.progression.restore(8, 44, 0)
        player.wins = 12
        player.losses = 4
        player.age = 51
        player.retired = True
        retired.finished = True
        TimeKeeping._unregister(player)

        game = GameState.new_game_plus(retired)

        self.assertIs(game.player, player)
        self.assertEqual(game.player.age, 20)
        self.assertEqual(game.player.progression.level, 8)
        self.assertEqual(game.player.stats.strength, 7)
        self.assertEqual((game.player.wins, game.player.losses), (12, 4))
        self.assertFalse(game.player.retired)
        self.assertFalse(game.finished)
        self.assertTrue(all(
            opponent.progression.level > game.player.progression.level
            for opponent in game.opponents
        ))
        self.assertTrue(all(
            game.locations.location_of(opponent) is game.rooms["stable"]
            for opponent in game.opponents
        ))

    def test_new_game_plus_rejects_an_active_career(self):
        with self.assertRaises(ValueError):
            GameState.new_game_plus(GameState.new("Still Active"))


class PlayerBoutSessionTests(unittest.TestCase):
    def test_clickable_round_session_applies_shared_world_result(self):
        game = GameState.new("Round Player")
        opponent = game.opponents[0]
        game.locations.move(game.player, Direction.NORTH)
        game.locations.move(opponent, Direction.NORTH)
        game.schedule_bout(game.player, opponent)
        game.bout_queue[0].called = True

        session = PlayerBoutSession.from_called_bout(game, seed=41)
        outcome = session.advance(CombatChoice(CombatAction.YIELD))

        self.assertIsNotNone(outcome.result)
        self.assertIs(outcome.result.winner, opponent)
        self.assertEqual(game.player.losses, 1)
        self.assertEqual(opponent.wins, 1)
        self.assertIs(game.locations.location_of(game.player), game.rooms["arena_gate"])
        self.assertIsNot(game.locations.location_of(opponent), game.rooms["sands"])

    def test_npc_spectator_treats_player_bout_as_a_live_arena_event(self):
        game = GameState.new("Round Player")
        opponent, spectator = game.opponents[:2]
        spectator.personality = "cowardly"
        spectator.inventory.money = 20
        opponent.progression.level = 5
        game.locations.move(spectator, Direction.NORTH)
        game.locations.move(spectator, Direction.UP)
        game.locations.move(game.player, Direction.NORTH)
        game.locations.move(opponent, Direction.NORTH)
        game.schedule_bout(game.player, opponent)
        game.bout_queue[0].called = True

        session = PlayerBoutSession.from_called_bout(game, seed=41)
        self.assertEqual(game.annual_commitment_credit(game.player), 1)
        with patch("game.game_state.randint", return_value=1):
            placed = game._npc_consider_wager(spectator)

        self.assertTrue(placed)
        self.assertIs(game.live_bout, session.bout)
        self.assertIn(spectator.id, session.bout.wagers)
        wager = session.bout.wagers[spectator.id]
        expected_money = 20 - wager.amount
        if wager.fighter_id == opponent.id:
            expected_money += session.bout.odds[opponent.id].payout(wager.amount)

        session.advance(CombatChoice(CombatAction.YIELD))

        self.assertEqual(session.bout.spectator_rounds[spectator.id], 1)
        self.assertEqual(spectator.inventory.money, expected_money)
        self.assertIsNone(game.live_bout)


class SettingsTests(unittest.TestCase):
    def tearDown(self):
        (TEST_DATA / "interface_settings.json").unlink(missing_ok=True)

    def test_settings_round_trip_without_world_save(self):
        path = TEST_DATA / "interface_settings.json"
        expected = GameSettings(True, 1.35, False, False)
        expected.save(path)

        loaded = GameSettings.load(path)

        self.assertEqual(loaded, expected)


class GraphicalCommandParityTests(unittest.TestCase):
    @staticmethod
    def _room_app():
        pygame.font.init()
        app = PygameGame.__new__(PygameGame)
        app.game = GameState.new("Room Observer")
        app.settings = GameSettings(False, 1.0, False, False)
        app.screen = pygame.Surface((1280, 760))
        app.buttons = []
        app.story = [WorldNarrator.room(app.game, app.game.rooms["stable"])]
        app.story_scroll = 0
        app.story_started = 0
        app.story_reveal_from = 0
        app.room_people_offset = 0
        app.room_people_rect = None
        app.selected_fighter = None
        app.history_fighter = None
        app.context_anchor = None
        app.view = "room"
        app.list_offset = 0
        app._make_fonts()
        return app

    def test_every_terminal_and_combat_command_has_a_graphical_route(self):
        terminal_commands = {
            "north", "south", "east", "west", "up", "down", "go",
            "look", "l", "help", "stats", "inspect", "roster",
            "inventory", "equipment", "challenge", "accept", "decline",
            "schedule", "fight", "enter", "watch", "wait", "wager", "train", "rest",
            "market", "buy", "sell", "equip", "unequip", "spend",
            "log", "history", "talk", "save", "retire", "quit", "exit",
            "attack", "defend", "yield", "recover", "parry", "dodge",
            "riposte", "counter"
        }

        self.assertEqual(GRAPHICAL_COMMANDS, terminal_commands)

    def test_new_game_page_is_populated_with_a_generated_default_name(self):
        app = PygameGame.__new__(PygameGame)
        app.input_value = ""

        with patch(
            "game.pygame_app.Name_Generator.suggest_name",
            return_value="Aulus Vindex"
        ):
            app._open_page("new")

        self.assertEqual(app.input_value, "Aulus Vindex")
        self.assertTrue(app.input_active)

    def test_terminal_blank_name_uses_a_generated_default(self):
        game = TerminalGame(
            input_function=lambda _prompt: "",
            save_path=TEST_DATA / "missing_default_name_save.json"
        )

        with patch(
            "game.terminal.Name_Generator.suggest_name",
            return_value="Lucius Falco"
        ):
            started = game._start_game()

        self.assertEqual(started.player.name, "Lucius Falco")

    @unittest.skipIf(pygame is None, "Pygame is not available")
    def test_long_button_labels_fit_at_the_largest_text_scale(self):
        pygame.font.init()
        app = PygameGame.__new__(PygameGame)
        app.font_button = pygame.font.SysFont("cinzel,georgia", int(16 * 1.35), bold=True)
        app.font_small = pygame.font.SysFont("palatinolinotype,georgia", int(15 * 1.35))

        rendered = app._render_button_label(
            "East · Equipment Market",
            (255, 255, 255),
            236
        )

        self.assertLessEqual(rendered.get_width(), 236)

    @unittest.skipIf(pygame is None, "Pygame is not available")
    def test_arena_master_schedule_entries_wrap_inside_the_panel(self):
        app = self._room_app()
        first, second = app.game.opponents[:2]
        first._name = "Quintus Aurelius Longinus"
        second._name = "Tiberius Claudius Maximus"
        app.game.schedule_bout(first, second)
        bout = app.game.bout_queue[0]
        bout.organizer_bout = True
        bout.call(app.game._world_turn_number(), 2)
        width = 260

        name_lines, status_lines = app._schedule_entry_lines(1, bout, width)

        self.assertGreater(len(name_lines) + len(status_lines), 2)
        self.assertTrue(all(
            app.font_subheading.size(line)[0] <= width for line in name_lines
        ))
        self.assertTrue(all(
            app.font_small.size(line)[0] <= width - 18 for line in status_lines
        ))

    def test_shared_equipment_actions_can_remove_weapon_and_armor(self):
        game = GameState.new("Equipment Keeper")
        player = game.player
        dagger = Dagger("Dagger", Bronze())
        player.inventory.add(dagger)
        player.inventory.equip_weapon(dagger, WeaponSlot.MAIN_HAND)
        helmet = Helmet("Helmet", Bronze())
        player.inventory.add(helmet)

        self.assertTrue(equip_item(player, helmet))
        self.assertTrue(unequip_armor(player, Armor_Slot.HEAD))
        self.assertIsNone(player.inventory.armor.head_slot)
        self.assertIn(helmet.id, player.inventory.inventory)

        self.assertTrue(unequip_weapon(player, WeaponSlot.MAIN_HAND))
        self.assertIsInstance(player.inventory.main_weapon, Fists)
        self.assertIn(dagger.id, player.inventory.inventory)

    @unittest.skipIf(pygame is None, "Pygame is not available")
    def test_nearby_names_open_the_full_fighter_and_room_context(self):
        app = self._room_app()
        nearby = app._nearby_gladiators()
        story_rect = pygame.Rect(25, 25, 620, 650)

        app._draw_story(story_rect, True)

        story_links = [target for target in app.buttons if target.label in {
            fighter.name for fighter in nearby
        }]
        self.assertTrue(story_links)
        story_links[0].action()
        self.assertEqual(app.view, "fighter_context")
        self.assertIn(app.selected_fighter, nearby)

        app.buttons.clear()

        def capture_button(rect, label, action, enabled=True, selected=False, danger=False):
            app.buttons.append(ClickTarget(rect, action, enabled, label))

        app._button = capture_button
        app._draw_fighter_context_menu()
        labels = {target.label for target in app.buttons}

        self.assertTrue({
            "LOOK", "TALK", "STATS / INSPECT", "HISTORY", "CHALLENGE", "REST"
        } <= labels)

    @unittest.skipIf(pygame is None, "Pygame is not available")
    def test_nearby_sidebar_lists_every_gladiator_in_the_room(self):
        app = self._room_app()
        expected = {fighter.name for fighter in app._nearby_gladiators()}

        def capture_button(rect, label, action, enabled=True, selected=False, danger=False):
            app.buttons.append(ClickTarget(rect, action, enabled, label))

        app._button = capture_button
        app._draw_room_people(pygame.Rect(700, 25, 200, 650), True)

        labels = {target.label for target in app.buttons}
        self.assertEqual(labels, expected)

    @unittest.skipIf(pygame is None, "Pygame is not available")
    def test_repeated_management_actions_leave_their_panel_open(self):
        app = self._room_app()
        app.notice = ""
        app.notice_until = 0
        app.view = "stats"

        app._spend_stat(Stat_Enum.STRENGTH, "strength")

        self.assertEqual(app.view, "stats")
        self.assertIn("remains open", app.notice)

    @unittest.skipIf(pygame is None, "Pygame is not available")
    def test_challenge_answer_matches_terminal_and_holds_graphical_focus(self):
        path = TEST_DATA / "interface_challenge_parity.json"
        base = GameState.new("Challenge Speaker")
        base.opponents[0].personality = "balanced"
        opponent_name = base.opponents[0].name
        save_game(base, path)
        try:
            terminal_game = load_game(path)
            graphical_game = load_game(path)
            terminal_output = []
            terminal = TerminalGame(output_function=terminal_output.append)
            terminal.game = terminal_game

            terminal._challenge([opponent_name])

            app = self._room_app()
            app.game = graphical_game
            app.selected_fighter = next(
                fighter for fighter in graphical_game.opponents
                if fighter.name == opponent_name
            )
            app._challenge_selected()

            expected = [paragraph.lstrip("\n") for paragraph in terminal_output]
            self.assertEqual(app.challenge_response, expected)
            self.assertEqual(app.view, "challenge_response")
            self.assertTrue(any(
                opponent_name in paragraph and '"' in paragraph
                for paragraph in app.challenge_response
            ))
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()

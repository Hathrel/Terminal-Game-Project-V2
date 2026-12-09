"""Pygame presentation and event loop for the Gladiator Simulator."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from random import Random
from typing import Callable

try:
    import pygame
except ImportError:  # The terminal adapter remains usable without the optional UI dependency.
    pygame = None

from combat import CombatAction, CombatChoice, DefenseReaction
from entities import Armor, Human, Shield, Weapon
from equipment.weapons import Fists
from utils import Armor_Slot, Name_Generator, Stat_Enum, WeaponSlot
from world import TimeKeeping
from world.scenes import Direction

from .game_state import GameState
from .hall_of_legends import records as hall_records
from .activities import ActivityType
from .logging_config import app_logger, configure_logging
from .narration import WorldNarrator
from .persistence import load_game, save_game
from .player_actions import equip_item, unequip_armor, unequip_weapon
from .player_bout import PlayerBoutSession
from .player_challenges import issue_player_challenge
from .save_library import SaveLibrary, SaveSummary
from .settings import GameSettings


# This is the parity contract with TerminalGame. Aliases share a graphical route
# because the graphical interface expresses intent with buttons instead of words.
GRAPHICAL_COMMAND_GROUPS = (
    (("north", "south", "east", "west", "up", "down", "go"), "room direction buttons"),
    (("look", "l"), "Look Around and nearby-fighter Look buttons"),
    (("help",), "Escape menu / Help"),
    (("stats", "spend"), "Stats and fighter inspection screens"),
    (("inspect", "history"), "Gladiator Archive"),
    (("roster", "talk", "challenge"), "Roster fighter actions"),
    (("inventory", "equip", "sell"), "Footchest item actions"),
    (("equipment", "unequip"), "Equipment screen"),
    (("accept", "decline"), "Answer Challenge screen"),
    (("schedule",), "Arena Schedule screen"),
    (("fight", "enter"), "Enter Called Bout button"),
    (("watch",), "Watch Bout button"),
    (("wait",), "Wait One Turn button"),
    (("wager",), "Spectator Gallery wager screen"),
    (("train",), "Training Yard action"),
    (("rest",), "Stable and Infirmary action"),
    (("market", "buy"), "Equipment Market"),
    (("log",), "World Log filters"),
    (("save",), "Escape menu"),
    (("retire",), "Career screen"),
    (("quit", "exit"), "Escape menu"),
    (("attack", "defend", "yield", "recover"), "combat action buttons"),
    (("parry", "dodge", "riposte", "counter"), "defense reaction buttons")
)
GRAPHICAL_COMMANDS = frozenset(
    command
    for commands, _route in GRAPHICAL_COMMAND_GROUPS
    for command in commands
)


@dataclass
class ClickTarget:
    rect: object
    action: Callable[[], None]
    enabled: bool = True
    label: str = ""


class PygameGame:
    """Draw and drive the shared world through a mouse-first Pygame interface."""

    WIDTH = 1280
    HEIGHT = 760
    FPS = 60

    INK = (52, 35, 25)
    MUTED_INK = (104, 76, 54)
    PARCHMENT = (223, 199, 151)
    PALE_PARCHMENT = (239, 221, 181)
    DARK = (24, 19, 19)
    DARK_RED = (91, 24, 27)
    RED = (139, 38, 37)
    GOLD = (199, 154, 63)
    PALE_GOLD = (230, 202, 128)
    STONE = (67, 61, 57)
    GREEN = (68, 111, 70)
    DISABLED = (88, 78, 70)

    def __init__(
        self,
        save_directory: str | Path = "saves",
        settings_path: str | Path = "settings.json"
    ):
        if pygame is None:
            raise RuntimeError(
                "Pygame is not installed. Run 'python -m pip install -r requirements.txt' "
                "with Python 3.11-3.13, or launch the terminal interface with '--terminal'."
            )
        self.settings_path = Path(settings_path)
        self.settings = GameSettings.load(self.settings_path)
        configure_logging(self.settings.debug_logging)
        self.library = SaveLibrary(save_directory)
        self.library.import_legacy()

        pygame.init()
        pygame.display.set_caption("Sacred Sands")
        self.windowed_size = (self.WIDTH, self.HEIGHT)
        self.screen = self._create_display()
        self.clock = pygame.time.Clock()
        self.running = True
        self.page = "menu"
        self.page_return = "menu"
        self.view = "room"
        self.game: GameState | None = None
        self.current_save: Path | None = None
        self.selected_save: Path | None = None
        self.selected_fighter = None
        self.inspection_return_view = "room"
        self.view_history: list[str] = []
        self.history_fighter = None
        self.context_anchor = None
        self.selected_index = 0
        self.list_offset = 0
        self.room_people_offset = 0
        self.room_people_rect = None
        self.log_filter = "all"
        self.input_value = ""
        self.input_active = False
        self.confirm_delete: Path | None = None
        self.confirm_quit = False
        self.confirm_quit_desktop = False
        self.buttons: list[ClickTarget] = []
        self.story: list[str] = []
        self.story_scroll = 0
        self.story_started = 0
        self.story_reveal_from = 0
        self.challenge_response: list[str] = []
        self.notice = ""
        self.notice_until = 0
        self.clicked_button = ""
        self.clicked_button_rect = None
        self.clicked_button_until = 0
        self.scroll_dragging = False
        self.scrollbar_track = None
        self.pending_bout_notice: list[str] | None = None
        self.pending_challenge_notice: Human | None = None
        self.pending_arena_notice: list[str] | None = None
        self.session: PlayerBoutSession | None = None
        self.combat_done = False
        self.defense_menu = False
        self._make_fonts()
        self._make_background()
        app_logger().info("Pygame application initialized")

    def _create_display(self):
        if self.settings.fullscreen:
            return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        return pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)

    def _make_fonts(self) -> None:
        scale = self.settings.text_scale
        self.font_title = pygame.font.SysFont("cinzel,georgia,timesnewroman", int(52 * scale), bold=True)
        self.font_heading = pygame.font.SysFont("cinzel,georgia,timesnewroman", int(28 * scale), bold=True)
        self.font_subheading = pygame.font.SysFont("palatinolinotype,georgia", int(21 * scale), bold=True)
        self.font_body = pygame.font.SysFont("palatinolinotype,georgia", int(18 * scale))
        self.font_small = pygame.font.SysFont("palatinolinotype,georgia", int(15 * scale))
        self.font_button = pygame.font.SysFont("cinzel,georgia", int(16 * scale), bold=True)

    def _make_background(self) -> None:
        width, height = self.screen.get_size()
        surface = pygame.Surface((width, height))
        surface.fill(self.DARK)
        for y in range(height):
            shade = int(22 + 16 * (y / max(height, 1)))
            pygame.draw.line(surface, (shade, max(shade - 5, 0), max(shade - 6, 0)), (0, y), (width, y))
        randomizer = Random(83)
        for _ in range(max(600, width * height // 1200)):
            x = randomizer.randrange(width)
            y = randomizer.randrange(height)
            tone = randomizer.choice(((70, 55, 46), (32, 27, 25), (90, 67, 47)))
            surface.set_at((x, y), tone)
        column_width = max(52, width // 18)
        for x in (25, width - column_width - 25):
            pygame.draw.rect(surface, (57, 52, 48), (x, 60, column_width, height - 90), border_radius=8)
            pygame.draw.rect(surface, (93, 80, 67), (x + 8, 60, 7, height - 90), border_radius=3)
            pygame.draw.rect(surface, (32, 29, 28), (x + column_width - 12, 60, 7, height - 90), border_radius=3)
            pygame.draw.rect(surface, (77, 68, 61), (x - 10, 45, column_width + 20, 23), border_radius=4)
        self.background = surface

    def run(self) -> None:
        """Run until the window closes or Quit is selected."""
        while self.running:
            self._handle_events()
            self.buttons.clear()
            self.screen.blit(self.background, (0, 0))
            try:
                self._draw()
            except Exception:
                app_logger().exception("Unhandled drawing error page=%s view=%s", self.page, self.view)
                self.notice = "The interface encountered an error. See logs/gladiator.log."
                self.notice_until = pygame.time.get_ticks() + 5000
                self.page = "menu"
            self._draw_notice()
            pygame.display.flip()
            self.clock.tick(self.FPS)
        pygame.quit()

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.VIDEORESIZE and not self.settings.fullscreen:
                self.windowed_size = (max(event.w, 1100), max(event.h, 760))
                self.screen = pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
                self._make_background()
            elif event.type == pygame.KEYDOWN:
                self._handle_key(event)
            elif event.type == pygame.MOUSEWHEEL:
                if self.page in ("game", "combat") and self.view == "room":
                    if self.room_people_rect is not None and self.room_people_rect.collidepoint(pygame.mouse.get_pos()):
                        self.room_people_offset = max(0, self.room_people_offset - event.y)
                    else:
                        # Clamp against the actual wrapped story height so
                        # rolling the wheel cannot move past either end.
                        height = self.screen.get_height()
                        # Match the story panel geometry in _draw_game_frame.
                        # Mirror _draw_game_frame's responsive story panel:
                        # people_sidebar.x is width - 570, then the story
                        # panel ends 85px before it.
                        story_rect = pygame.Rect(65, 95, self.screen.get_width() - 655, height - 145).inflate(-38, -34)
                        story_rect.width = max(1, story_rect.width - 18)
                        story_text = "\n\n".join(self.story)
                        nearby = self._nearby_gladiators() if self.game is not None else []
                        lines = self._wrap_story_lines(story_text, story_rect.w, nearby) if nearby else self._wrap_lines(
                            story_text, self.font_body, story_rect.w
                        )
                        capacity = max(1, story_rect.h // self.font_body.get_linesize())
                        maximum = max(0, len(lines) - capacity)
                        # The newest story remains anchored at the bottom at
                        # offset zero.  Rolling upward returns toward that
                        # anchored view rather than dropping the latest line
                        # out of sight.
                        self.story_scroll = max(0, min(maximum, self.story_scroll - event.y * 3))
                else:
                    self.list_offset = max(0, self.list_offset - event.y)
            elif event.type == pygame.MOUSEMOTION and self.scroll_dragging:
                total, visible = self._scroll_counts()
                if total > visible:
                    top = 105 + 90 + 24
                    bottom = self.screen.get_height() - 110 - 70 - 70
                    ratio = (event.pos[1] - top) / max(1, bottom - top)
                    self.list_offset = round(max(0.0, min(1.0, ratio)) * (total - visible))
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.scrollbar_track is not None and self.scrollbar_track.collidepoint(event.pos):
                    self.scroll_dragging = True
                    total, visible = self._scroll_counts()
                    if total > visible:
                        ratio = (event.pos[1] - self.scrollbar_track.y) / max(1, self.scrollbar_track.h)
                        self.list_offset = round(max(0.0, min(1.0, ratio)) * (total - visible))
                # Give immediate tactile feedback while the mouse button is held.
                for target in reversed(self.buttons):
                    if target.enabled and target.rect.collidepoint(event.pos):
                        self.clicked_button = target.label
                        self.clicked_button_rect = target.rect.copy() if hasattr(target.rect, "copy") else target.rect
                        self.clicked_button_until = pygame.time.get_ticks() + 260
                        break
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.scroll_dragging = False
                if self.pending_bout_notice is not None or self.pending_challenge_notice is not None or self.pending_arena_notice is not None:
                    for target in reversed(self.buttons):
                        if (
                            target.enabled
                            and target.rect.collidepoint(event.pos)
                            and target.label in ("I UNDERSTAND", "ACCEPT", "DECLINE")
                        ):
                            app_logger().debug(
                                "UI popup button click label=%s page=%s view=%s",
                                target.label, self.page, self.view
                            )
                            target.action()
                            break
                    continue
                for target in reversed(self.buttons):
                    if target.enabled and target.rect.collidepoint(event.pos):
                        app_logger().debug(
                            "UI button click label=%s page=%s view=%s",
                            target.label, self.page, self.view
                        )
                        try:
                            target.action()
                        except Exception as error:
                            app_logger().exception("UI action failed page=%s view=%s", self.page, self.view)
                            self._flash(str(error))
                        break

    def _handle_key(self, event) -> None:
        if event.key == pygame.K_ESCAPE:
            if self.pending_bout_notice is not None or self.pending_challenge_notice is not None or self.pending_arena_notice is not None:
                return
            if self.page in ("game", "combat"):
                if self.confirm_quit:
                    self.confirm_quit = False
                    return
                if self.view == "more":
                    self.view = self.view_history.pop() if self.view_history else "room"
                else:
                    self.view_history.append(self.view)
                    self.view = "more"
                self.input_active = False
            elif self.page != "menu" and self.page != "combat":
                self.page = "menu"
                self.input_active = False
            return
        if not self.input_active:
            if self.pending_bout_notice is not None and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.pending_bout_notice = None
            return
        if event.key == pygame.K_RETURN:
            if self.page == "new":
                self._start_new_game()
            elif self.page == "manage" and self.selected_save:
                self._apply_rename()
        elif event.key == pygame.K_BACKSPACE:
            self.input_value = self.input_value[:-1]
        elif event.unicode and event.unicode.isprintable() and len(self.input_value) < 36:
            self.input_value += event.unicode

    def _draw(self) -> None:
        if self.page == "menu":
            self._draw_menu()
        elif self.page == "new":
            self._draw_new_game()
        elif self.page in ("load", "plus", "manage"):
            self._draw_save_browser()
        elif self.page == "settings":
            self._draw_settings()
        elif self.page == "hall":
            self._draw_hall()
        elif self.page == "game":
            self._draw_game()
        elif self.page == "combat":
            self._draw_combat()

    def _draw_header(self, title: str, subtitle: str = "") -> None:
        width = self.screen.get_width()
        title_surface = self.font_title.render(title, True, self.PALE_GOLD)
        self.screen.blit(title_surface, ((width - title_surface.get_width()) // 2, 38))
        pygame.draw.line(self.screen, self.GOLD, (width // 2 - 260, 101), (width // 2 + 260, 101), 2)
        if subtitle:
            sub = self.font_small.render(subtitle, True, (190, 174, 151))
            self.screen.blit(sub, ((width - sub.get_width()) // 2, 110))

    def _panel(self, rect, pale: bool = False) -> None:
        shadow = rect.move(7, 8)
        pygame.draw.rect(self.screen, (10, 8, 8), shadow, border_radius=8)
        pygame.draw.rect(self.screen, self.PALE_PARCHMENT if pale else self.PARCHMENT, rect, border_radius=8)
        pygame.draw.rect(self.screen, self.GOLD, rect, 2, border_radius=8)
        pygame.draw.rect(self.screen, (110, 70, 38), rect.inflate(-10, -10), 1, border_radius=5)

    def _button(
        self,
        rect,
        label: str,
        action: Callable[[], None],
        enabled: bool = True,
        selected: bool = False,
        danger: bool = False
    ) -> None:
        mouse = pygame.mouse.get_pos()
        hovered = enabled and rect.collidepoint(mouse)
        recently_clicked = (
            enabled
            and label == self.clicked_button
            and self.clicked_button_rect == rect
            and pygame.time.get_ticks() < self.clicked_button_until
        )
        if not enabled:
            color = self.DISABLED
        elif recently_clicked:
            color = self.GOLD
        elif danger:
            color = (132, 39, 39) if not hovered else (166, 52, 47)
        elif selected or recently_clicked:
            color = self.GOLD
        else:
            color = self.DARK_RED if not hovered else self.RED
        pygame.draw.rect(self.screen, (12, 10, 9), rect.move(3, 4), border_radius=5)
        pygame.draw.rect(self.screen, color, rect, border_radius=5)
        pygame.draw.rect(self.screen, self.PALE_GOLD if enabled else (125, 116, 107), rect, 1, border_radius=5)
        text_color = self.INK if selected or recently_clicked else ((243, 225, 184) if enabled else (155, 146, 137))
        rendered = self._render_button_label(label, text_color, rect.w - 12)
        self.screen.blit(rendered, rendered.get_rect(center=rect.center))
        self.buttons.append(ClickTarget(rect, action, enabled, label))

    def _render_button_label(self, label: str, color, max_width: int):
        """Render a complete button label, shrinking it only when space requires it."""
        rendered = self.font_button.render(label, True, color)
        if rendered.get_width() <= max_width:
            return rendered

        rendered = self.font_small.render(label, True, color)
        if rendered.get_width() <= max_width:
            return rendered

        scale = max_width / rendered.get_width()
        fitted_height = max(1, round(rendered.get_height() * scale))
        return pygame.transform.smoothscale(rendered, (max_width, fitted_height))

    def _draw_menu(self) -> None:
        width, height = self.screen.get_size()
        self._draw_header("SACRED SANDS", "Fortune favors no one. The sands remember everyone.")
        panel = pygame.Rect(width // 2 - 260, 170, 520, min(575, height - 185))
        self._panel(panel)
        options = (
            ("CONTINUE", self._continue_game, bool(self.library.summaries())),
            ("SAVE GAME", self._save_current, self.game is not None),
            ("NEW GAME", lambda: self._open_page("new"), True),
            ("LOAD GAME", lambda: self._open_page("load"), bool(self.library.summaries())),
            ("NEW GAME +", lambda: self._open_page("plus"), any(s.eligible_for_new_game_plus for s in self.library.summaries())),
            ("SAVE FILES", lambda: self._open_page("manage"), bool(self.library.summaries())),
            ("SETTINGS", lambda: self._open_page("settings"), True),
            ("HALL OF LEGENDS", lambda: self._open_page("hall"), bool(hall_records())),
            ("QUIT", self._quit, True)
        )
        y = panel.y + 33
        for index, (label, action, enabled) in enumerate(options):
            if index == 1:
                y += 35  # Keep Continue visually distinct from career controls.
            if index == len(options) - 1:
                y += 35  # Keep Quit apart from the career/session actions.
            self._button(pygame.Rect(panel.x + 75, y, panel.w - 150, 40), label, action, enabled)
            y += 46

    def _open_page(self, page: str) -> None:
        if page == "hall" and self.page != "hall":
            self.page_return = self.page
        self.page = page
        self.view = "room"
        self.selected_save = None
        self.list_offset = 0
        self.confirm_delete = None
        self.input_active = page == "new"
        self.input_value = (
            Name_Generator.suggest_name()
            if page == "new" else self.input_value
        )

    def _draw_new_game(self) -> None:
        width = self.screen.get_width()
        self._draw_header("NEW CAREER", "A name is the first wager placed against oblivion.")
        panel = pygame.Rect(width // 2 - 330, 190, 660, 340)
        self._panel(panel, True)
        prompt = self.font_heading.render("Name your gladiator", True, self.INK)
        self.screen.blit(prompt, (panel.x + 55, panel.y + 45))
        input_rect = pygame.Rect(panel.x + 55, panel.y + 110, panel.w - 110, 58)
        pygame.draw.rect(self.screen, (250, 237, 204), input_rect, border_radius=4)
        pygame.draw.rect(self.screen, self.RED if self.input_active else self.MUTED_INK, input_rect, 2, border_radius=4)
        value = self.input_value
        color = self.INK
        rendered = self.font_subheading.render(value, True, color)
        self.screen.blit(rendered, (input_rect.x + 16, input_rect.centery - rendered.get_height() // 2))
        self._button(pygame.Rect(panel.x + 55, panel.y + 220, 250, 50), "ENTER THE STABLE", self._start_new_game)
        self._button(pygame.Rect(panel.x + 320, panel.y + 220, 140, 50), "REROLL NAME", self._reroll_name)
        self._button(pygame.Rect(panel.right - 185, panel.y + 220, 130, 50), "BACK", lambda: self._open_page("menu"))

    def _reroll_name(self) -> None:
        """Offer another unused generated name without consuming a turn or name."""
        previous = self.input_value
        for _ in range(8):
            candidate = Name_Generator.suggest_name()
            if candidate != previous:
                self.input_value = candidate
                return
        self.input_value = Name_Generator.suggest_name()

    def _start_new_game(self) -> None:
        name = self.input_value.strip() or Name_Generator.suggest_name()
        Name_Generator.reserve_manual_name(name)
        self.game = GameState.new(name)
        self.current_save = None
        self.page = "game"
        self.view = "room"
        self.input_active = False
        self._set_story(WorldNarrator.opening(self.game), WorldNarrator.room(self.game, self.game.rooms["stable"]))
        app_logger().info("UI began new career player=%s", name)

    def _draw_save_browser(self) -> None:
        summaries = self.library.summaries()
        if self.page == "plus":
            summaries = [summary for summary in summaries if summary.eligible_for_new_game_plus]
        title = {"load": "LOAD GAME", "plus": "NEW GAME +", "manage": "SAVE FILES"}[self.page]
        subtitle = {
            "load": "Select a career ledger to reopen.",
            "plus": "A retired champion returns young; the stable will not be merciful.",
            "manage": "Rename, duplicate, or remove career ledgers."
        }[self.page]
        self._draw_header(title, subtitle)
        width, height = self.screen.get_size()
        panel = pygame.Rect(max(100, width // 2 - 500), 150, min(1000, width - 200), height - 205)
        self._panel(panel, True)
        visible_count = max(3, min(7, (panel.h - 120) // 62))
        max_offset = max(0, len(summaries) - visible_count)
        self.list_offset = min(self.list_offset, max_offset)
        y = panel.y + 25
        for summary in summaries[self.list_offset:self.list_offset + visible_count]:
            selected = self.selected_save == summary.path
            card = pygame.Rect(panel.x + 30, y, panel.w - 60, 52)
            fill = (226, 194, 128) if selected else (205, 180, 134)
            if card.collidepoint(pygame.mouse.get_pos()):
                fill = (233, 205, 150)
            pygame.draw.rect(self.screen, fill, card, border_radius=4)
            pygame.draw.rect(self.screen, self.RED if selected else self.MUTED_INK, card, 2, border_radius=4)
            name = self.font_subheading.render(summary.gladiator_name, True, self.INK)
            status = "RETIRED" if summary.retired else "DEAD" if not summary.alive else "ACTIVE"
            details = self.font_small.render(
                f"Record {summary.record}     Age {summary.age}     Level {summary.level}     {status}",
                True,
                self.MUTED_INK
            )
            self.screen.blit(name, (card.x + 15, card.y + 4))
            # Keep the record on its own line.  Long three-part Roman names
            # otherwise collide with the summary text inside the compact card.
            self.screen.blit(details, (card.x + 15, card.y + 30))
            self.buttons.append(ClickTarget(card, lambda path=summary.path: self._select_save(path)))
            y += 62
        if not summaries:
            message = self.font_subheading.render("No eligible career ledgers were found.", True, self.MUTED_INK)
            self.screen.blit(message, message.get_rect(center=panel.center))

        bottom = panel.bottom - 68
        if self.page == "load":
            self._button(pygame.Rect(panel.x + 30, bottom, 210, 44), "LOAD SELECTED", self._load_selected, self.selected_save is not None)
        elif self.page == "plus":
            self._button(pygame.Rect(panel.x + 30, bottom, 240, 44), "BEGIN NEW GAME +", self._start_new_game_plus, self.selected_save is not None)
        else:
            self._draw_file_actions(panel, bottom)
        self._button(pygame.Rect(panel.right - 175, bottom, 145, 44), "BACK", lambda: self._open_page("menu"))
        if self.confirm_delete is not None:
            self._draw_delete_confirmation()

    def _select_save(self, path: Path) -> None:
        self.selected_save = path
        self.input_value = path.stem
        self.input_active = False

    def _draw_file_actions(self, panel, y: int) -> None:
        enabled = self.selected_save is not None
        self._button(pygame.Rect(panel.x + 25, y, 115, 44), "LOAD", self._load_selected, enabled)
        self._button(pygame.Rect(panel.x + 150, y, 125, 44), "DUPLICATE", self._duplicate_selected, enabled)
        self._button(pygame.Rect(panel.x + 285, y, 110, 44), "RENAME", self._begin_rename, enabled)
        self._button(pygame.Rect(panel.x + 405, y, 105, 44), "DELETE", self._request_delete, enabled, danger=True)
        if self.input_active:
            input_rect = pygame.Rect(panel.x + 525, y, 235, 44)
            pygame.draw.rect(self.screen, (250, 237, 204), input_rect, border_radius=4)
            pygame.draw.rect(self.screen, self.RED, input_rect, 2, border_radius=4)
            rendered = self.font_small.render(self.input_value, True, self.INK)
            self.screen.blit(rendered, (input_rect.x + 10, input_rect.centery - rendered.get_height() // 2))
            self._button(pygame.Rect(panel.x + 770, y, 95, 44), "APPLY", self._apply_rename)

    def _begin_rename(self) -> None:
        if self.selected_save:
            self.input_value = self.selected_save.stem
            self.input_active = True

    def _apply_rename(self) -> None:
        if not self.selected_save:
            return
        previous = self.selected_save.resolve()
        self.selected_save = self.library.rename(self.selected_save, self.input_value)
        if self.current_save and self.current_save.resolve() == previous:
            self.current_save = self.selected_save
        self.input_active = False
        self._flash("Save renamed.")

    def _duplicate_selected(self) -> None:
        if self.selected_save:
            self.selected_save = self.library.duplicate(self.selected_save)
            self._flash("Save duplicated.")

    def _request_delete(self) -> None:
        self.confirm_delete = self.selected_save

    def _draw_delete_confirmation(self) -> None:
        width, height = self.screen.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 160))
        self.screen.blit(shade, (0, 0))
        box = pygame.Rect(width // 2 - 260, height // 2 - 110, 520, 220)
        self._panel(box, True)
        warning = self.font_subheading.render("Burn this career ledger permanently?", True, self.INK)
        self.screen.blit(warning, warning.get_rect(center=(box.centerx, box.y + 65)))
        self._button(pygame.Rect(box.x + 55, box.bottom - 75, 170, 44), "DELETE", self._confirm_delete, danger=True)
        self._button(pygame.Rect(box.right - 225, box.bottom - 75, 170, 44), "CANCEL", self._cancel_delete)

    def _confirm_delete(self) -> None:
        if self.confirm_delete:
            deleting = self.confirm_delete.resolve()
            self.library.delete(deleting)
            if self.current_save and self.current_save.resolve() == deleting:
                self.current_save = None
            self.selected_save = None
        self.confirm_delete = None
        self._flash("Save deleted.")

    def _cancel_delete(self) -> None:
        self.confirm_delete = None

    def _load_selected(self) -> None:
        if not self.selected_save:
            return
        self.game = load_game(self.selected_save)
        self.current_save = self.selected_save
        self.page = "game"
        self.view = "room"
        location = self.game.locations.location_of(self.game.player)
        if location is None:
            self._set_story(
                WorldNarrator.opening(self.game, True),
                "This career has ended. Its record remains available from the main menu."
            )
        else:
            self._set_story(WorldNarrator.opening(self.game, True), WorldNarrator.room(self.game, location))

    def _start_new_game_plus(self) -> None:
        if not self.selected_save:
            return
        retired = load_game(self.selected_save)
        self.game = GameState.new_game_plus(retired)
        self.current_save = self.library.path_for(f"{self.game.player.name}_NG_plus")
        save_game(self.game, self.current_save)
        self.page = "game"
        self.view = "room"
        self._set_story(
            f"{self.game.player.name} returns to the arena with an old champion's instincts in a young body. "
            "No one in this stable is a novice, and several are already stronger.",
            WorldNarrator.room(self.game, self.game.rooms["stable"])
        )

    def _draw_settings(self) -> None:
        width = self.screen.get_width()
        self._draw_header("SETTINGS", "Presentation changes; the arena rules remain the same.")
        panel = pygame.Rect(width // 2 - 360, 170, 720, 440)
        self._panel(panel, True)
        rows = (
            ("DISPLAY", "FULLSCREEN" if self.settings.fullscreen else "WINDOWED", self._toggle_fullscreen),
            ("TEXT SIZE", f"{int(self.settings.text_scale * 100)}%", self._cycle_text_scale),
            ("TEXT REVEAL", "STYLED" if self.settings.typewriter_text else "IMMEDIATE", self._toggle_typewriter),
            ("DEBUG LOGS", "ENABLED" if self.settings.debug_logging else "DISABLED", self._toggle_logging)
        )
        y = panel.y + 55
        for label, value, action in rows:
            rendered = self.font_subheading.render(label, True, self.INK)
            self.screen.blit(rendered, (panel.x + 70, y + 10))
            self._button(pygame.Rect(panel.right - 300, y, 220, 46), value, action)
            y += 72
        self._button(pygame.Rect(panel.centerx - 100, panel.bottom - 70, 200, 44), "BACK", self._save_settings)

    def _draw_hall(self) -> None:
        width, height = self.screen.get_size()
        self._draw_header("HALL OF LEGENDS", "The arena remembers those who earned a place beyond ordinary careers.")
        panel = pygame.Rect(width // 2 - 430, 150, 860, min(530, height - 180))
        self._panel(panel, True)
        raw_entries = hall_records()
        # Older archives may contain repeated inscriptions from before the
        # duplicate guard was added.  Keep the visible hall readable without
        # mutating the persistent record here.
        entries = []
        seen = set()
        for entry in raw_entries:
            key = entry.get("id") or (entry.get("name"), entry.get("date"), entry.get("outcome"))
            if key in seen:
                continue
            seen.add(key)
            entries.append(entry)
        if not entries:
            self._draw_wrapped("No legends have yet been inscribed.", pygame.Rect(panel.x + 45, panel.y + 85, panel.w - 90, 50), self.font_body, self.INK)
        else:
            y = panel.y + 75
            for entry in entries:
                outcome = entry.get("outcome", "retired")
                if outcome in ("death", "died"):
                    detail = (
                        f"Age at death: {entry.get('age', '?')}\n"
                        f"Record: {entry.get('wins', 0)} Wins, {entry.get('losses', 0)} Losses\n"
                        f"Killed By: {entry.get('killed_by') or 'Unknown'}"
                    )
                else:
                    detail = (
                        f"Age at Conclusion: {entry.get('age', '?')}\n"
                        f"Record: {entry.get('wins', 0)} Wins, {entry.get('losses', 0)} Losses\n"
                        f"Outcome: {outcome.title()}"
                    )
                self._draw_wrapped(f"{entry.get('name', 'Unknown')}\n{detail}\nDate: {entry.get('date', '')}", pygame.Rect(panel.x + 45, y, panel.w - 90, 120), self.font_body, self.INK)
                y += 130
                if y > panel.bottom - 70:
                    break
        self._button(
            pygame.Rect(panel.centerx - 100, panel.bottom - 58, 200, 42),
            "BACK",
            lambda: self._open_page(self.page_return)
        )

    def _toggle_fullscreen(self) -> None:
        self.settings.fullscreen = not self.settings.fullscreen
        self.screen = self._create_display()
        self._make_background()

    def _cycle_text_scale(self) -> None:
        choices = (0.8, 1.0, 1.15, 1.35)
        closest = min(range(len(choices)), key=lambda index: abs(choices[index] - self.settings.text_scale))
        self.settings.text_scale = choices[(closest + 1) % len(choices)]
        self._make_fonts()

    def _toggle_typewriter(self) -> None:
        self.settings.typewriter_text = not self.settings.typewriter_text

    def _toggle_logging(self) -> None:
        self.settings.debug_logging = not self.settings.debug_logging
        configure_logging(self.settings.debug_logging)

    def _save_settings(self) -> None:
        self.settings.save(self.settings_path)
        self._open_page("menu")

    def _draw_game(self) -> None:
        if self.game is None:
            self.page = "menu"
            return
        self._draw_game_frame(register_actions=self.view == "room")
        if self.view != "room":
            self._draw_game_overlay()
        if self.pending_bout_notice is not None:
            self._draw_bout_notice()
        elif self.pending_challenge_notice is not None:
            self._draw_challenge_notice()
        elif self.pending_arena_notice is not None:
            self._draw_arena_notice()
        if self.confirm_quit:
            self._draw_quit_confirmation()

    def _draw_game_frame(self, register_actions: bool = True) -> None:
        assert self.game is not None
        width, height = self.screen.get_size()
        location = self.game.locations.location_of(self.game.player)
        location_name = location.name if location else "Career Archive"
        heading = self.font_heading.render(location_name.upper(), True, self.PALE_GOLD)
        self.screen.blit(heading, (90, 28))
        date = self.font_small.render(
            f"Year {TimeKeeping.year()} · {TimeKeeping.season()} · Turn {TimeKeeping.turn()}",
            True,
            (193, 174, 146)
        )
        self.screen.blit(date, (90, 64))
        sidebar = pygame.Rect(width - 350, 95, 290, height - 145)
        people_sidebar = pygame.Rect(sidebar.x - 220, 95, 200, height - 145)
        story_rect = pygame.Rect(65, 95, people_sidebar.x - 85, height - 145)
        self._panel(story_rect, True)
        story_content = story_rect.inflate(-38, -34)
        # Reserve a narrow gutter so wrapped prose never runs underneath the
        # story scrollbar.
        story_content.width = max(1, story_content.width - 18)
        notice = self.game.player_reporting_notice()
        if notice:
            for line in self._wrap_lines(notice, self.font_small, story_content.w):
                rendered = self.font_small.render(line, True, self.INK)
                self.screen.blit(rendered, story_content.topleft)
                story_content.top += rendered.get_height()
                story_content.height -= rendered.get_height()
            story_content.top += 10
            story_content.height -= 10
        self._draw_story(story_content, register_actions)
        self._panel(people_sidebar)
        self._draw_room_people(people_sidebar, register_actions)
        self._panel(sidebar)
        self._draw_player_status(sidebar)
        if register_actions:
            self._draw_world_actions(sidebar)

    def _nearby_gladiators(self) -> list[Human]:
        """Return active NPC gladiators sharing the player's current room."""
        assert self.game is not None
        location = self.game.locations.location_of(self.game.player)
        if location is None:
            return []
        return [
            occupant for occupant in location.occupants
            if isinstance(occupant, Human)
            and occupant is not self.game.player
            and occupant in self.game.opponents
        ]

    def _draw_room_people(self, sidebar, interactive: bool) -> None:
        """Keep nearby gladiators visible and directly available from the room screen."""
        self.room_people_rect = sidebar if interactive else None
        heading = self.font_small.render("HERE WITH YOU", True, self.INK)
        self.screen.blit(heading, (sidebar.x + 16, sidebar.y + 18))
        pygame.draw.line(
            self.screen,
            (135, 99, 57),
            (sidebar.x + 15, sidebar.y + 48),
            (sidebar.right - 15, sidebar.y + 48),
            1
        )
        fighters = self._nearby_gladiators()
        if not fighters:
            self._draw_wrapped(
                "No other gladiators are present.",
                pygame.Rect(sidebar.x + 16, sidebar.y + 68, sidebar.w - 32, 80),
                self.font_small,
                self.MUTED_INK
            )
            return

        row_height = 38
        visible_count = max(1, (sidebar.h - 105) // row_height)
        self.room_people_offset = min(
            self.room_people_offset,
            max(0, len(fighters) - visible_count)
        )
        y = sidebar.y + 62
        for fighter in fighters[self.room_people_offset:self.room_people_offset + visible_count]:
            row = pygame.Rect(sidebar.x + 12, y, sidebar.w - 24, 31)
            if interactive:
                self._button(
                    row,
                    fighter.name,
                    lambda value=fighter, anchor=row: self._open_fighter_context(value, anchor)
                )
            else:
                rendered = self._render_button_label(fighter.name, self.MUTED_INK, row.w)
                self.screen.blit(rendered, rendered.get_rect(midleft=(row.x + 4, row.centery)))
            y += row_height

        remaining = len(fighters) - self.room_people_offset - visible_count
        if remaining > 0:
            more = self.font_small.render(f"Mouse wheel · {remaining} more", True, self.MUTED_INK)
            self.screen.blit(more, (sidebar.x + 16, sidebar.bottom - 29))

    def _draw_player_status(self, sidebar) -> None:
        assert self.game is not None
        player = self.game.player
        name_width = sidebar.w - 44
        name = self.font_subheading.render(player.name, True, self.INK)
        if name.get_width() > name_width:
            # Long Roman names should remain legible without escaping the
            # status panel.  Scale only the name, leaving the rest of the HUD
            # at its normal size.
            scale = name_width / name.get_width()
            name = pygame.transform.smoothscale(
                name,
                (name_width, max(1, round(name.get_height() * scale)))
            )
        self.screen.blit(name, (sidebar.x + 22, sidebar.y + 20))
        health_ratio = player.current_health / max(player.max_health, 1)
        bar = pygame.Rect(sidebar.x + 22, sidebar.y + 58, sidebar.w - 44, 18)
        pygame.draw.rect(self.screen, (86, 55, 42), bar, border_radius=4)
        fill = bar.copy()
        fill.w = int(bar.w * health_ratio)
        pygame.draw.rect(self.screen, self.GREEN if health_ratio > .4 else self.RED, fill, border_radius=4)
        hp = self.font_small.render(f"Health {player.current_health}/{player.max_health}", True, self.INK)
        self.screen.blit(hp, (bar.x, bar.bottom + 5))
        facts = (
            f"Level {player.progression.level}   Age {player.age}",
            f"Record {player.wins}-{player.losses}   Kills {player.kills}",
            f"Streak {player.win_streak}   Purse {player.streak_purse}",
            f"Coins {player.inventory.money}   Points {player.progression.bonus_points}",
            f"Weapon: {player.inventory.main_weapon.name}"
        )
        y = sidebar.y + 108
        for fact in facts:
            line = self.font_small.render(fact, True, self.INK)
            self.screen.blit(line, (sidebar.x + 22, y))
            y += 21
        pygame.draw.line(self.screen, (135, 99, 57), (sidebar.x + 20, y + 3), (sidebar.right - 20, y + 3), 1)

    def _draw_world_actions(self, sidebar) -> None:
        assert self.game is not None
        game = self.game
        location = game.locations.location_of(game.player)
        if location is None or game.finished:
            self._button(pygame.Rect(sidebar.x + 25, sidebar.bottom - 58, sidebar.w - 50, 40), "QUIT", self._return_to_menu)
            return
        actions: list[tuple[str, Callable[[], None], bool]] = []
        for direction in Direction:
            destination = location.get_exit(direction)
            if destination is not None and destination is not game.rooms["sands"]:
                label = f"{direction.name.title()} · {destination.name}"
                actions.append((label, lambda value=direction: self._move(value), True))
        actions.extend(self._special_room_actions())
        actions.extend((
            ("WAIT ONE TURN", self._wait, True),
            ("LOOK", lambda: self._open_view("look"), True),
            ("ROSTER", lambda: self._open_view("roster"), True),
            ("INVENTORY", lambda: self._open_view("inventory"), True),
            ("STATS", lambda: self._open_view("stats"), True),
            ("CAREER", lambda: self._open_view("career"), True)
        ))
        start_y = sidebar.y + 224
        button_h = 31
        gap = 6
        available = sidebar.bottom - start_y - 18
        if len(actions) * (button_h + gap) > available:
            button_h = max(22, available // len(actions) - 4)
            gap = 4
        y = start_y
        for label, action, enabled in actions:
            if y + button_h > sidebar.bottom - 12:
                break
            self._button(pygame.Rect(sidebar.x + 21, y, sidebar.w - 42, button_h), label, action, enabled)
            y += button_h + gap

    def _special_room_actions(self) -> list[tuple[str, Callable[[], None], bool]]:
        """Return actions supplied by the room instead of the general interface."""
        assert self.game is not None
        game = self.game
        location = game.locations.location_of(game.player)
        actions: list[tuple[str, Callable[[], None], bool]] = []
        if location in (game.rooms["stable"], game.rooms["infirmary"]):
            actions.append(("REST", self._rest, True))
        if location is game.rooms["training"]:
            actions.append(("TRAIN", self._train, True))
        if location is game.rooms["market"]:
            actions.append(("MARKET", lambda: self._open_view("market"), True))
        if location in (game.rooms["arena_gate"], game.rooms["gallery"]):
            actions.append(("WATCH BOUT", self._watch, game.active_bout is not None))
        if location is game.rooms["gallery"]:
            wager_open = bool(game.bout_queue) or (
                game.active_bout is not None
                and game.active_bout.engine.round_number == 0
            )
            actions.append(("PLACE / RAISE WAGER", lambda: self._open_view("wager"), wager_open))
        if location is game.rooms["arena_gate"]:
            called = bool(game.bout_queue and game.bout_queue[0].called and game.player in (
                game.bout_queue[0].first, game.bout_queue[0].second
            ))
            actions.append(("ENTER CALLED BOUT", self._begin_combat, called))
            actions.append(("SCHEDULE", lambda: self._open_view("schedule"), True))
        if game.pending_player_challenges:
            actions.append(("ANSWER CHALLENGE", lambda: self._open_view("challenges"), True))
        return actions

    def _open_view(self, view: str) -> None:
        if self.view != view:
            self.view_history.append(self.view)
        self.view = view
        self.selected_fighter = None
        self.context_anchor = None
        self.selected_index = 0
        self.list_offset = 0

    def _draw_game_overlay(self) -> None:
        if self.view == "fighter_context":
            self._draw_fighter_context_menu()
            return
        width, height = self.screen.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 155))
        self.screen.blit(shade, (0, 0))
        if self.view == "more":
            # The escape menu is deliberately compact and single-column so
            # its actions read as one orderly list rather than a dashboard.
            box = pygame.Rect(width // 2 - 310, 75, 620, height - 110)
        else:
            box = pygame.Rect(width // 2 - 430, 105, 860, height - 160)
        self._panel(box, True)
        handlers = {
            "roster": self._draw_roster,
            "look": self._draw_look_menu,
            "inventory": self._draw_inventory,
            "stats": self._draw_stats,
            "market": self._draw_market,
            "schedule": self._draw_schedule,
            "wager": self._draw_wager,
            "challenges": self._draw_challenges,
            "log": self._draw_world_log,
            "career": self._draw_career,
            "more": self._draw_more_actions,
            "help": self._draw_help,
            "equipment": self._draw_equipment,
            "archive": self._draw_archive,
            "fighter_stats": self._draw_fighter_stats,
            "history": self._draw_history,
            "challenge_response": self._draw_challenge_response
        }
        handlers.get(self.view, self._draw_roster)(box)
        self._draw_list_scrollbar(box)
        self._button(pygame.Rect(box.right - 140, box.y + 20, 105, 38), "CLOSE", self._close_overlay)

    def _open_fighter_context(self, fighter: Human, anchor=None) -> None:
        """Open the complete nearby-fighter action menu without advancing time."""
        self.selected_fighter = fighter
        self.context_anchor = anchor.copy() if hasattr(anchor, "copy") else anchor
        self.view = "fighter_context"

    def _draw_fighter_context_menu(self) -> None:
        assert self.game is not None and self.selected_fighter is not None
        fighter = self.selected_fighter
        width, height = self.screen.get_size()
        special_actions = self._special_room_actions()
        menu_width = 350
        menu_height = min(height - 130, 300 + len(special_actions) * 43)
        anchor = self.context_anchor
        preferred_x = anchor.right + 8 if anchor is not None else width // 2 - menu_width // 2
        preferred_y = anchor.y if anchor is not None else 135
        x = max(25, min(preferred_x, width - menu_width - 25))
        y = max(105, min(preferred_y, height - menu_height - 25))
        box = pygame.Rect(x, y, menu_width, menu_height)
        self._panel(box, True)

        name = self._render_button_label(fighter.name, self.INK, box.w - 90)
        self.screen.blit(name, (box.x + 22, box.y + 18))
        summary = self.font_small.render(
            f"Level {fighter.progression.level} · Maximum health {fighter.max_health}",
            True,
            self.MUTED_INK
        )
        self.screen.blit(summary, (box.x + 22, box.y + 50))
        self._button(
            pygame.Rect(box.right - 50, box.y + 15, 30, 30),
            "×",
            lambda: self._open_view("room")
        )

        same_room = (
            self.game.locations.location_of(fighter)
            is self.game.locations.location_of(self.game.player)
        )
        player_location = self.game.locations.location_of(self.game.player)
        fighter_available = (
            fighter.conscious_alive
            and not fighter.retired
            and self.game.locations.location_of(fighter) is not self.game.rooms["sands"]
            and self.game.scheduled_position(fighter) is None
        )
        can_challenge = same_room and player_location in (
            self.game.rooms["stable"],
            self.game.rooms["arena_gate"]
        ) and fighter_available and self.game.challenge_cooldowns.get(
            (self.game.player.id, fighter.id), 0
        ) <= self.game._world_turn_number()
        actions = (
            ("LOOK", self._look_selected, same_room),
            ("TALK", self._talk_selected, same_room),
            ("STATS / INSPECT", self._open_selected_stats, True),
            ("HISTORY", self._open_selected_history, True),
            ("CHALLENGE", self._challenge_selected, can_challenge)
        )
        action_y = box.y + 84
        for index, (label, action, enabled) in enumerate(actions):
            column = index % 2
            row = index // 2
            self._button(
                pygame.Rect(box.x + 20 + column * 158, action_y + row * 43, 148, 35),
                label,
                action,
                enabled
            )

        room_y = action_y + 137
        if special_actions:
            heading = self.font_small.render("ROOM ACTIONS", True, self.MUTED_INK)
            self.screen.blit(heading, (box.x + 22, room_y))
            room_y += 28
            for label, action, enabled in special_actions:
                self._button(
                    pygame.Rect(box.x + 22, room_y, box.w - 44, 35),
                    label,
                    lambda chosen=action: self._run_context_action(chosen),
                    enabled
                )
                room_y += 43

    def _run_context_action(self, action: Callable[[], None]) -> None:
        """Close a fighter menu before performing an action supplied by the room."""
        self.view = "room"
        self.context_anchor = None
        action()

    def _draw_challenge_response(self, box) -> None:
        """Keep the challenged gladiator's complete answer in the player's focus."""
        fighter = self.selected_fighter
        name = fighter.name if fighter is not None else "The gladiator"
        y = self._overlay_title(
            box,
            "CHALLENGE ANSWER",
            f"{name} gives you their answer directly."
        )
        text = "\n\n".join(self.challenge_response)
        lines = self._wrap_lines(text, self.font_body, box.w - 100)
        line_height = self.font_body.get_linesize()
        capacity = max(1, (box.bottom - y - 110) // line_height)
        self.list_offset = min(self.list_offset, max(0, len(lines) - capacity))
        line_y = y
        for line in lines[self.list_offset:self.list_offset + capacity]:
            rendered = self.font_body.render(line, True, self.INK)
            self.screen.blit(rendered, (box.x + 50, line_y))
            line_y += line_height
        if len(lines) > capacity:
            hint = self.font_small.render("Mouse wheel to read the full exchange", True, self.MUTED_INK)
            self.screen.blit(hint, (box.x + 50, box.bottom - 95))
        self._button(
            pygame.Rect(box.centerx - 125, box.bottom - 60, 250, 38),
            "I UNDERSTAND",
            self._close_overlay
        )

    def _overlay_title(self, box, title: str, subtitle: str = "") -> int:
        rendered = self.font_heading.render(title, True, self.INK)
        self.screen.blit(rendered, (box.x + 35, box.y + 23))
        if subtitle:
            sub = self.font_small.render(subtitle, True, self.MUTED_INK)
            self.screen.blit(sub, (box.x + 35, box.y + 60))
            return box.y + 95
        return box.y + 75

    def _draw_more_actions(self, box) -> None:
        y = self._overlay_title(
            box,
            "GAME MENU",
            "Record keeping and file management do not advance the world."
        )
        actions = (
            ("SAVE GAME", self._save_current, False),
            ("LOAD GAME", lambda: self._open_page("load"), False),
            ("WORLD LOG", lambda: self._open_view("log"), False),
            ("GLADIATOR ARCHIVE", lambda: self._open_view("archive"), False),
            ("QUIT", self._request_quit, False),
            ("QUIT TO DESKTOP", lambda: self._request_quit(True), True),
        )
        for index, (label, action, danger) in enumerate(actions):
            rect = pygame.Rect(box.centerx - 175, y + index * 54, 350, 46)
            self._button(rect, label, action, danger=danger)
        # Help is intentionally separated from the file/session actions.
        help_y = y + len(actions) * 54 + 3 * 46
        self._button(pygame.Rect(box.centerx - 175, help_y, 350, 46), "HELP", lambda: self._open_view("help"))

    def _draw_quit_confirmation(self) -> None:
        width, height = self.screen.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 170))
        self.screen.blit(shade, (0, 0))
        box = pygame.Rect(width // 2 - 300, height // 2 - 125, 600, 250)
        self._panel(box, True)
        title = self.font_heading.render("UNSAVED PROGRESS", True, self.INK)
        self.screen.blit(title, title.get_rect(center=(box.centerx, box.y + 48)))
        self._draw_wrapped(
            "Any unsaved progress will be lost. Are you sure you want to quit?",
            pygame.Rect(box.x + 45, box.y + 85, box.w - 90, 55),
            self.font_body,
            self.INK,
        )
        self._button(pygame.Rect(box.x + 55, box.bottom - 62, 210, 42), "CANCEL", self._cancel_quit)
        self._button(pygame.Rect(box.right - 265, box.bottom - 62, 210, 42), "QUIT", self._confirm_quit, danger=True)

    def _request_quit(self, to_desktop: bool = False) -> None:
        self.confirm_quit = self.game is not None
        self.confirm_quit_desktop = to_desktop
        if not self.confirm_quit:
            self._quit() if to_desktop else self._return_to_menu()

    def _cancel_quit(self) -> None:
        self.confirm_quit = False
        self.confirm_quit_desktop = False

    def _confirm_quit(self) -> None:
        to_desktop = self.confirm_quit_desktop
        self.confirm_quit = False
        self.confirm_quit_desktop = False
        self._quit() if to_desktop else self._return_to_menu()

    def _draw_help(self, box) -> None:
        y = self._overlay_title(box, "HELP", "Every terminal action has a graphical equivalent.")
        columns = (
            (
                "WORLD",
                "Move — directional room buttons\n"
                "Look — open the Look menu for the room, exits, and nearby names\n"
                "Talk — click a name in prose or Here With You\n"
                "Train / Rest — room-specific buttons\n"
                "Wait — spend one turn in your current room\n"
                "Market / Buy / Sell — Market and Footchest"
            ),
            (
                "GLADIATORS",
                "Roster — active careers and locations\n"
                "Stats — your Stats screen or STATS on a fighter\n"
                "Inspect — Gladiator Archive\n"
                "History — HISTORY on any roster/archive entry\n"
                "Challenge — select a fighter in Roster"
            ),
            (
                "ARENA",
                "Accept / Decline — Answer Challenge\n"
                "Schedule — Arena Gate schedule\n"
                "Watch — Arena Gate or Gallery\n"
                "Fight — Enter Called Bout\n"
                "Attack / Defend / Recover / Yield — combat buttons"
            ),
            (
                "RECORDS & GEAR",
                "Inventory / Equip / Sell — Footchest\n"
                "Equipment / Unequip — Equipment screen\n"
                "Spend — Stats screen\n"
                "Log matches/deaths — World Log filters\n"
                "Save / Retire / Quit — More Actions and Career"
            )
        )
        for index, (heading, body) in enumerate(columns):
            column = index % 2
            row = index // 2
            rect = pygame.Rect(box.x + 55 + column * 400, y + row * 190, 355, 165)
            rendered = self.font_subheading.render(heading, True, self.RED)
            self.screen.blit(rendered, (rect.x, rect.y))
            self._draw_wrapped(body, pygame.Rect(rect.x, rect.y + 35, rect.w, rect.h - 35), self.font_small, self.INK)

    def _look_around(self) -> None:
        assert self.game is not None
        location = self.game.locations.location_of(self.game.player)
        if location is None:
            raise RuntimeError("This career no longer has a place in the active world.")
        self._set_story(WorldNarrator.room(self.game, location))
        self.view = "room"

    def _draw_look_menu(self, box) -> None:
        """List everything presently observable from the player's location."""
        assert self.game is not None
        location = self.game.locations.location_of(self.game.player)
        y = self._overlay_title(box, "LOOK", "Choose something within sight.")
        self._button(
            pygame.Rect(box.x + 45, y, box.w - 90, 40),
            "ROOM / EXITS",
            self._look_around
        )
        y += 58
        visible = list(self._nearby_gladiators())
        live = self.game.live_bout
        can_watch = location in (self.game.rooms["gallery"], self.game.rooms["arena_gate"])
        if live is not None and can_watch:
            heading = self.font_subheading.render("ON THE SACRED SANDS", True, self.RED)
            self.screen.blit(heading, (box.x + 45, y))
            y += 38
            visible.extend(fighter for fighter in (live.first, live.second) if fighter not in visible)
        if not visible:
            self.screen.blit(
                self.font_body.render("Nothing nearby holds your attention.", True, self.MUTED_INK),
                (box.x + 45, y)
            )
            return
        for fighter in visible:
            if y + 42 > box.bottom - 35:
                break
            same_room = self.game.locations.location_of(fighter) is location
            is_sands = live is not None and fighter in (live.first, live.second)
            self._button(
                pygame.Rect(box.x + 45, y, box.w - 90, 40),
                fighter.name,
                lambda value=fighter: self._look_from_menu(value),
                same_room or is_sands
            )
            y += 48

    def _look_from_menu(self, fighter: Human) -> None:
        self.selected_fighter = fighter
        self._look_selected()

    def _draw_roster(self, box) -> None:
        assert self.game is not None
        y = self._overlay_title(
            box,
            "ACTIVE ROSTER",
            f"Stable average level {self.game.average_stable_level:.1f} · "
            "Names, records, and purses posted by the arena clerk."
        )
        fighters = self.game.opponents
        # The detail pane and action row consume the lower part of the card;
        # ten roster rows is the true visible capacity at the standard size.
        visible_count = max(1, min(10, (box.h - 125) // 44))
        self.list_offset = min(self.list_offset, max(0, len(fighters) - visible_count))
        for fighter in fighters[self.list_offset:self.list_offset + visible_count]:
            row = pygame.Rect(box.x + 35, y, 340, 40)
            selected = fighter is self.selected_fighter
            self._button(
                row,
                f"{fighter.name} · Lv {fighter.progression.level} · {fighter.streak_purse}c purse",
                lambda value=fighter: self._select_fighter(value),
                selected=selected
            )
            y += 44
        if len(fighters) > visible_count:
            hint = self.font_small.render("Mouse wheel for more fighters", True, self.MUTED_INK)
            self.screen.blit(hint, (box.x + 35, box.bottom - 35))
        if self.selected_fighter is not None:
            fighter = self.selected_fighter
            location = self.game.locations.location_of(fighter)
            scheduled = self.game.scheduled_position(fighter)
            summary = (
                f"{fighter.name}\n\n"
                f"Level: {fighter.progression.level}\n"
                f"Maximum Health: {fighter.max_health}\n"
                f"Wins: {fighter.wins}\n"
                f"Losses: {fighter.losses}\n"
                f"Kills: {fighter.kills}\n"
                f"Win Streak: {fighter.win_streak}\n"
                f"Posted Purse: {fighter.streak_purse} Coins\n"
                f"Location: {(location.name if location else 'not in the active complex').title()}"
            )
            if scheduled is not None:
                summary += f"\nScheduled Bout: Position {scheduled}"
            text_rect = pygame.Rect(box.x + 405, box.y + 105, box.w - 445, box.h - 245)
            self._draw_wrapped(summary, text_rect, self.font_body, self.INK)
            same_room = self.game.locations.location_of(fighter) is self.game.locations.location_of(self.game.player)
            player_location = self.game.locations.location_of(self.game.player)
            fighter_available = (
                fighter.conscious_alive
                and not fighter.retired
                and self.game.locations.location_of(fighter) is not self.game.rooms["sands"]
                and self.game.scheduled_position(fighter) is None
            )
            can_challenge = (
                player_location is self.game.rooms["arena_gate"]
                or player_location is self.game.rooms["stable"] and same_room
            ) and fighter_available and self.game.challenge_cooldowns.get(
                (self.game.player.id, fighter.id), 0
            ) <= self.game._world_turn_number()
            can_observe_bout = (
                self.game.live_bout is not None
                and fighter in (self.game.live_bout.first, self.game.live_bout.second)
                and player_location in (self.game.rooms["gallery"], self.game.rooms["arena_gate"])
            )
            self._button(
                pygame.Rect(box.x + 405, box.bottom - 120, 105, 40),
                "LOOK",
                self._look_selected,
                same_room or can_observe_bout
            )
            self._button(pygame.Rect(box.x + 520, box.bottom - 120, 105, 40), "TALK", self._talk_selected, same_room)
            self._button(pygame.Rect(box.x + 635, box.bottom - 120, 130, 40), "STATS", self._open_selected_stats)
            self._button(pygame.Rect(box.x + 405, box.bottom - 70, 145, 40), "HISTORY", self._open_selected_history)
            self._button(pygame.Rect(box.x + 560, box.bottom - 70, 205, 40), "CHALLENGE", self._challenge_selected, can_challenge)

    def _scroll_counts(self) -> tuple[int, int]:
        """Return total and visible rows for the active scrollable overlay."""
        if self.game is None:
            return 0, 0
        visible = 8
        if self.view == "roster":
            total = len(self.game.opponents)
            visible = 10
        elif self.view == "archive":
            total = len(self.game.gladiators)
        elif self.view == "inventory":
            total = len(self.game.player.inventory.get_inventory() or [])
        elif self.view == "market":
            total = len(self.game.catalog)
        elif self.view == "wager":
            total = len(self.game.bout_queue)
            # Wager cards are tall: two fit before the stake controls.
            visible = 2
        elif self.view == "schedule":
            total = len(self.game.bout_queue)
        elif self.view == "challenges":
            total = len(self.game.pending_player_challenges)
        elif self.view == "log":
            total = len(self.game.events.events)
        else:
            total = 0
        return total, visible

    def _draw_list_scrollbar(self, box) -> None:
        total, visible = self._scroll_counts()
        if total <= visible:
            return
        # Keep the control inside the panel's parchment margin and clear of
        # the close button, especially in narrow wager overlays.
        x = box.right - 58
        top = box.y + 90
        bottom = box.bottom - 70
        track = pygame.Rect(x, top + 24, 16, max(30, bottom - top - 48))
        self.scrollbar_track = track
        up_rect = pygame.Rect(x - 8, top, 34, 22)
        down_rect = pygame.Rect(x - 8, bottom - 22, 34, 22)
        self._button(up_rect, "", lambda: setattr(self, "list_offset", max(0, self.list_offset - 1)))
        self._button(down_rect, "", lambda: setattr(self, "list_offset", min(total - visible, self.list_offset + 1)))
        arrow_color = self.PALE_GOLD
        pygame.draw.polygon(self.screen, arrow_color, [
            (up_rect.centerx, up_rect.y + 5),
            (up_rect.x + 8, up_rect.bottom - 5),
            (up_rect.right - 8, up_rect.bottom - 5),
        ])
        pygame.draw.polygon(self.screen, arrow_color, [
            (down_rect.x + 8, down_rect.y + 5),
            (down_rect.right - 8, down_rect.y + 5),
            (down_rect.centerx, down_rect.bottom - 5),
        ])
        pygame.draw.rect(self.screen, self.MUTED_INK, track, border_radius=4)
        thumb_h = min(track.h, max(24, int(track.h * visible / total)))
        thumb_y = track.y + int((track.h - thumb_h) * self.list_offset / max(1, total - visible))
        thumb_y = max(track.y, min(track.bottom - thumb_h, thumb_y))
        pygame.draw.rect(self.screen, self.GOLD, pygame.Rect(track.x, thumb_y, track.w, thumb_h), border_radius=4)
    def _select_fighter(self, fighter) -> None:
        self.selected_fighter = fighter

    def _look_selected(self) -> None:
        assert self.game is not None and self.selected_fighter is not None
        player_location = self.game.locations.location_of(self.game.player)
        live = self.game.live_bout
        if live is not None and self.selected_fighter in (live.first, live.second) and player_location in (
            self.game.rooms["gallery"], self.game.rooms["arena_gate"]
        ):
            opponent = live.second if self.selected_fighter is live.first else live.first
            self._append_story(WorldNarrator.bout_fighter(self.selected_fighter, opponent))
            return
        if self.game.locations.location_of(self.selected_fighter) is not player_location:
            raise RuntimeError(f"You do not see {self.selected_fighter.name} here.")
        self._append_story(WorldNarrator.fighter(self.game.player, self.selected_fighter))

    def _open_selected_stats(self) -> None:
        if self.selected_fighter is None:
            return
        fighter = self.selected_fighter
        self._open_view("fighter_stats")
        # Opening a view normally clears transient selection state.  Stats is
        # specifically the inspection of the fighter just selected, so carry
        # that selection across the transition instead of falling back to the
        # player.
        self.selected_fighter = fighter

    def _open_selected_history(self) -> None:
        if self.selected_fighter is None and self.game is None:
            return
        self.history_fighter = self.selected_fighter or self.game.player
        if self.view != "history":
            self.view_history.append(self.view)
        self.view = "history"
        self.selected_index = 0
        self.list_offset = 0

    def _talk_selected(self) -> None:
        assert self.game is not None and self.selected_fighter is not None
        if self.game.locations.location_of(self.selected_fighter) is not self.game.locations.location_of(self.game.player):
            raise RuntimeError(f"{self.selected_fighter.name} is not here.")
        self._append_story(*WorldNarrator.conversation(self.game, self.selected_fighter))

    def _challenge_selected(self) -> None:
        assert self.game is not None and self.selected_fighter is not None
        outcome = issue_player_challenge(self.game, self.selected_fighter)
        self.challenge_response = WorldNarrator.player_challenge(self.game, outcome)
        self._append_story(*self.challenge_response)
        self.list_offset = 0
        self.context_anchor = None
        self.view = "challenge_response"

    def _draw_archive(self, box) -> None:
        assert self.game is not None
        y = self._overlay_title(box, "GLADIATOR ARCHIVE", "Active, retired, and dead careers remain in the ledger.")
        fighters = self.game.gladiators
        visible_count = max(1, min(8, (box.h - 190) // 46))
        self.list_offset = min(self.list_offset, max(0, len(fighters) - visible_count))
        for fighter in fighters[self.list_offset:self.list_offset + visible_count]:
            status = "retired" if fighter.retired else "dead" if not fighter.alive else "active"
            self._button(
                pygame.Rect(box.x + 35, y, 355, 40),
                f"{fighter.name} · {status}",
                lambda value=fighter: self._select_fighter(value),
                selected=fighter is self.selected_fighter
            )
            y += 46
        if len(fighters) > visible_count:
            hint = self.font_small.render("Mouse wheel for more careers", True, self.MUTED_INK)
            self.screen.blit(hint, (box.x + 35, box.bottom - 35))
        if self.selected_fighter is None:
            return
        fighter = self.selected_fighter
        preview = "\n".join(self._fighter_sheet_lines(fighter)[:7])
        self._draw_wrapped(
            preview,
            pygame.Rect(box.x + 420, box.y + 105, box.w - 460, box.h - 230),
            self.font_small,
            self.INK
        )
        self._button(pygame.Rect(box.x + 420, box.bottom - 120, 150, 40), "FULL INSPECT", self._open_selected_stats)
        self._button(pygame.Rect(box.x + 580, box.bottom - 120, 150, 40), "HISTORY", self._open_selected_history)

    def _draw_fighter_stats(self, box) -> None:
        assert self.game is not None
        fighter = self.selected_fighter or self.game.player
        y = self._overlay_title(box, "GLADIATOR INSPECTION", fighter.name)
        location = self.game.locations.location_of(fighter)
        status = "retired" if fighter.retired else "dead" if not fighter.alive else "active"
        armor = [item.name for item in fighter.inventory.armor.equipped]
        equipment_lines = [f"Main hand: {fighter.inventory.main_weapon.name}", f"Off hand: {fighter.inventory.off_hand_weapon.name}"]
        equipment_lines.extend(f"Armor: {item}" for item in armor)
        if not armor:
            equipment_lines.append("Armor: none")
        commitment = self.game.annual_commitment_credit(fighter)
        equipment = [
            f"Main Hand: {fighter.inventory.main_weapon.name}",
            f"Off Hand: {fighter.inventory.off_hand_weapon.name}",
        ]
        equipment.extend(f"Armor: {item}" for item in armor)
        if not armor:
            equipment.append("Armor: None")
        left = [
            ("Status", [
                f"Condition: {status.title()}",
                f"Location: {(location.name if location else 'none').title()}",
                f"Age: {fighter.age} ({fighter.age_condition})",
                f"Maximum Health: {fighter.max_health}",
            ]),
            ("Attributes", [
                f"Level: {fighter.progression.level}",
                f"Strength: {fighter.stats.strength}",
                f"Dexterity: {fighter.stats.dexterity}",
                f"Agility: {fighter.stats.agility}",
                f"Fortitude: {fighter.stats.fortitude}",
                f"Luck: {fighter.stats.luck}",
            ]),
        ]
        right = [
            ("Record", [
                f"Wins: {fighter.wins}",
                f"Losses: {fighter.losses}",
                f"Kills: {fighter.kills}",
                f"Win streak: {fighter.win_streak}",
                f"Streak purse: {fighter.streak_purse} coins",
                f"Committed Bout: {'Yes' if commitment else 'No'}",
            ]),
            ("Equipment", [
                *equipment,
            ]),
        ]
        if fighter is self.game.player:
            right.insert(1, ("Purse", [
                f"Coins: {fighter.inventory.money}",
                f"Career Earnings: {fighter.career_earnings}",
            ]))
        def draw_column(sections, rect):
            cursor = rect.y
            for heading, entries in sections:
                title = self.font_subheading.render(heading, True, self.DARK_RED)
                self.screen.blit(title, (rect.x, cursor))
                cursor += title.get_height() + 5
                for entry in entries:
                    lines = self._wrap_lines(entry, self.font_body, rect.w)
                    for line in lines:
                        self.screen.blit(self.font_body.render(line, True, self.INK), (rect.x, cursor))
                        cursor += self.font_body.get_linesize()
                cursor += 13
        column_gap = 22
        column_width = (box.w - 130 - (column_gap * 2)) // 3
        draw_column(left, pygame.Rect(box.x + 65, y, column_width, box.h - y - 100))
        draw_column(right[:2], pygame.Rect(box.x + 65 + column_width + column_gap, y, column_width, box.h - y - 100))
        draw_column(right[2:], pygame.Rect(box.x + 65 + (column_width + column_gap) * 2, y, column_width, box.h - y - 100))
        self._button(pygame.Rect(box.right - 300, box.bottom - 70, 150, 40), "HISTORY", self._open_selected_history)

    def _close_overlay(self) -> None:
        self.view = self.view_history.pop() if self.view_history else "room"
        self.context_anchor = None

    def _fighter_sheet_lines(self, fighter) -> list[str]:
        assert self.game is not None
        location = self.game.locations.location_of(fighter)
        status = "retired" if fighter.retired else "dead" if not fighter.alive else "active"
        armor = [item.name for item in fighter.inventory.armor.equipped]
        commitment = self.game.annual_commitment_credit(fighter)
        return [
            f"Status: {status}",
            f"Age: {fighter.age} ({fighter.age_condition})",
            f"Maximum health: {fighter.max_health}",
            f"Record: {fighter.wins}-{fighter.losses}; kills: {fighter.kills}",
            f"Win streak: {fighter.win_streak}; streak purse: {fighter.streak_purse} coins",
            f"Level: {fighter.progression.level}",
            *equipment_lines,
            f"Coins: {fighter.inventory.money}",
        ]

    def _draw_history(self, box) -> None:
        assert self.game is not None
        fighter = self.history_fighter or self.selected_fighter or self.game.player
        y = self._overlay_title(box, f"HISTORY · {fighter.name}", "Newest recorded events first.")
        events = list(reversed(self.game.events.history(fighter.name)))
        self._draw_event_rows(box, y, events)

    def _draw_inventory(self, box) -> None:
        assert self.game is not None
        player = self.game.player
        y = self._overlay_title(box, "FOOTCHEST", f"{player.inventory.money} coins · Equipped: {player.inventory.main_weapon.name}")
        items = list(player.inventory.inventory.values())
        visible_count = max(1, min(8, (box.h - 190) // 46))
        self.list_offset = min(self.list_offset, max(0, len(items) - visible_count))
        for index in range(self.list_offset, min(len(items), self.list_offset + visible_count)):
            item = items[index]
            condition = f" · {item.current_durability}/{item.max_durability}" if hasattr(item, "current_durability") else ""
            self._button(
                pygame.Rect(box.x + 35, y, 370, 40),
                f"{item.name}{condition}",
                lambda value=index: self._select_index(value),
                selected=index == self.selected_index
            )
            y += 46
        if not items:
            empty = self.font_subheading.render("Your footchest is empty.", True, self.MUTED_INK)
            self.screen.blit(empty, (box.x + 35, y + 20))
            self._button(
                pygame.Rect(box.right - 310, box.bottom - 70, 250, 40),
                "EQUIPMENT",
                lambda: self._open_view("equipment")
            )
            return
        self.selected_index = min(self.selected_index, len(items) - 1)
        item = items[self.selected_index]
        self._draw_item_detail(item, pygame.Rect(box.x + 440, box.y + 105, 350, 230))
        if isinstance(item, Weapon):
            self._button(pygame.Rect(box.x + 440, box.bottom - 120, 150, 40), "EQUIP MAIN", lambda: self._equip_selected(False))
            self._button(pygame.Rect(box.x + 600, box.bottom - 120, 150, 40), "EQUIP OFF", lambda: self._equip_selected(True), not item.two_handed)
        else:
            self._button(
                pygame.Rect(box.x + 440, box.bottom - 120, 310, 40),
                "EQUIP ARMOR",
                lambda: self._equip_selected(False),
                isinstance(item, (Armor, Shield))
            )
        at_market = self.game.locations.location_of(player) is self.game.rooms["market"]
        self._button(pygame.Rect(box.x + 440, box.bottom - 70, 150, 40), "SELL", self._sell_selected, at_market)
        self._button(pygame.Rect(box.x + 600, box.bottom - 70, 150, 40), "EQUIPMENT", lambda: self._open_view("equipment"))

    def _draw_equipment(self, box) -> None:
        assert self.game is not None
        player = self.game.player
        inventory = player.inventory
        y = self._overlay_title(box, "EQUIPMENT", "Remove any equipped item without advancing time.")
        slots = [
            ("Main hand", inventory.main_weapon, lambda: self._unequip_weapon_slot(WeaponSlot.MAIN_HAND), not isinstance(inventory.main_weapon, Fists)),
            ("Off hand", inventory.off_hand_weapon, lambda: self._unequip_weapon_slot(WeaponSlot.OFF_HAND), not isinstance(inventory.off_hand_weapon, Fists)),
            ("Head", inventory.armor.head_slot, lambda: self._unequip_armor_slot(Armor_Slot.HEAD), inventory.armor.head_slot is not None),
            ("Shoulders", inventory.armor.shoulder_slot, lambda: self._unequip_armor_slot(Armor_Slot.SHOULDERS), inventory.armor.shoulder_slot is not None),
            ("Chest", inventory.armor.chest_slot, lambda: self._unequip_armor_slot(Armor_Slot.CHEST), inventory.armor.chest_slot is not None),
            ("Hands", inventory.armor.hands_slot, lambda: self._unequip_armor_slot(Armor_Slot.HANDS), inventory.armor.hands_slot is not None),
            ("Legs", inventory.armor.legs_slot, lambda: self._unequip_armor_slot(Armor_Slot.LEGS), inventory.armor.legs_slot is not None),
            ("Feet", inventory.armor.boots_slot, lambda: self._unequip_armor_slot(Armor_Slot.FEET), inventory.armor.boots_slot is not None),
            ("Shield", inventory.armor.shield_slot, lambda: self._unequip_armor_slot(Armor_Slot.SHIELD), inventory.armor.shield_slot is not None)
        ]
        for label, item, action, enabled in slots:
            item_name = item.name if item is not None and not isinstance(item, Fists) else "empty"
            if enabled and hasattr(item, "current_durability"):
                item_name += f" ({item.current_durability}/{item.max_durability})"
            rendered = self.font_body.render(f"{label}: {item_name}", True, self.INK)
            self.screen.blit(rendered, (box.x + 65, y + 8))
            self._button(pygame.Rect(box.right - 220, y, 160, 38), "UNEQUIP", action, enabled)
            y += 48
        self._button(
            pygame.Rect(box.x + 65, box.bottom - 62, 220, 40),
            "FOOTCHEST / INVENTORY",
            lambda: self._open_view("inventory")
        )

    def _unequip_weapon_slot(self, slot: WeaponSlot) -> None:
        assert self.game is not None
        success = unequip_weapon(self.game.player, slot)
        self._append_story(WorldNarrator.equipment_removed(self.game.player, success))
        self._flash("Equipment updated. The equipment panel remains open.")

    def _unequip_armor_slot(self, slot: Armor_Slot) -> None:
        assert self.game is not None
        success = unequip_armor(self.game.player, slot)
        self._append_story(WorldNarrator.equipment_removed(self.game.player, success))
        self._flash("Equipment updated. The equipment panel remains open.")

    def _select_index(self, index: int) -> None:
        self.selected_index = index

    def _draw_item_detail(self, item, rect) -> None:
        lines = [item.name, f"Value: {item.value} coins"]
        if isinstance(item, Weapon):
            lines.extend((f"Attack: {item.attack}", f"Damage: {item.damage}", "Two-handed" if item.two_handed else "One-handed"))
        if hasattr(item, "current_durability"):
            lines.append(f"Durability: {item.current_durability}/{item.max_durability}")
        self._draw_wrapped("\n".join(lines), rect, self.font_body, self.INK)

    def _equip_selected(self, off_hand: bool) -> None:
        assert self.game is not None
        items = list(self.game.player.inventory.inventory.values())
        if not items:
            return
        item = items[min(self.selected_index, len(items) - 1)]
        success = equip_item(self.game.player, item, off_hand)
        self._append_story(WorldNarrator.equipment_change(self.game.player, item, success))
        self._flash("Equipment updated. Your footchest remains open.")

    def _sell_selected(self) -> None:
        assert self.game is not None
        items = list(self.game.player.inventory.inventory.values())
        if not items:
            return
        item = items[min(self.selected_index, len(items) - 1)]
        if self.game.sell(item):
            self._append_story(WorldNarrator.sale(self.game.player, item))
            self._flash(f"Sold {item.name}. Your footchest remains open.")
        self.selected_index = min(self.selected_index, max(0, len(items) - 2))

    def _draw_stats(self, box) -> None:
        assert self.game is not None
        player = self.game.player
        y = self._overlay_title(box, "ATTRIBUTES", f"{player.progression.bonus_points} points available")
        stats = (
            ("Strength", player.stats.strength, Stat_Enum.STRENGTH),
            ("Dexterity", player.stats.dexterity, Stat_Enum.DEXTERITY),
            ("Agility", player.stats.agility, Stat_Enum.AGILITY),
            ("Fortitude", player.stats.fortitude, Stat_Enum.FORTITUDE),
            ("Luck", player.stats.luck, Stat_Enum.LUCK)
        )
        for label, value, stat in stats:
            rendered = self.font_subheading.render(f"{label}: {value}", True, self.INK)
            self.screen.blit(rendered, (box.x + 80, y + 8))
            self._button(
                pygame.Rect(box.right - 350, y, 300, 42),
                f"INCREASE {label.upper()}",
                lambda chosen=stat, name=label.lower(): self._spend_stat(chosen, name),
                player.progression.bonus_points > 0
            )
            y += 62
        xp = self.font_body.render(
            f"Experience {player.progression.current_experience}/{player.progression.next_level_requirement}",
            True,
            self.MUTED_INK
        )
        self.screen.blit(xp, (box.x + 80, y + 12))

    def _spend_stat(self, stat: Stat_Enum, name: str) -> None:
        assert self.game is not None
        if self.game.player.spend_stat_point(stat):
            self._append_story(WorldNarrator.stat_increase(self.game.player, name))
            self._flash(f"{name.title()} increased. The attribute panel remains open.")

    def _draw_market(self, box) -> None:
        assert self.game is not None
        y = self._overlay_title(
            box,
            "EQUIPMENT MARKET",
            f"Your purse: {self.game.player.inventory.money} coins · "
            f"Annual restock in {self.game.market_turns_until_refresh()} world turn(s)"
        )
        catalog = self.game.catalog
        if not catalog:
            message = self.font_body.render(
                "The racks have been picked clean until the next delivery.",
                True,
                self.MUTED_INK
            )
            self.screen.blit(message, (box.x + 45, y + 20))
            self._button(
                pygame.Rect(box.right - 190, box.bottom - 80, 150, 42),
                "FOOTCHEST",
                lambda: self._open_view("inventory")
            )
            return
        visible_count = max(1, min(8, (box.h - 190) // 46))
        self.list_offset = min(self.list_offset, max(0, len(catalog) - visible_count))
        for index in range(self.list_offset, min(len(catalog), self.list_offset + visible_count)):
            item = catalog[index]
            self._button(
                pygame.Rect(box.x + 35, y, 385, 40),
                f"{item.name} · {item.value} coins",
                lambda value=index: self._select_index(value),
                selected=index == self.selected_index
            )
            y += 46
        self.selected_index = min(self.selected_index, len(catalog) - 1)
        item = catalog[self.selected_index]
        self._draw_item_detail(item, pygame.Rect(box.x + 455, box.y + 110, 330, 230))
        self._button(
            pygame.Rect(box.x + 455, box.bottom - 80, 180, 42),
            "BUY SELECTED",
            self._buy_selected,
            self.game.player.inventory.money >= item.value
        )
        self._button(pygame.Rect(box.x + 645, box.bottom - 80, 150, 42), "FOOTCHEST", lambda: self._open_view("inventory"))

    def _buy_selected(self) -> None:
        assert self.game is not None
        if not self.game.catalog:
            return
        item = self.game.catalog[self.selected_index]
        if self.game.buy(self.selected_index):
            self._append_story(WorldNarrator.purchase(self.game.player, item))
            self._flash(f"Bought {item.name}. The market remains open.")
        self.selected_index = min(self.selected_index, max(0, len(self.game.catalog) - 1))

    def _draw_schedule(self, box) -> None:
        assert self.game is not None
        y = self._overlay_title(box, "ARENA SCHEDULE")
        text_x = box.x + 45
        text_width = box.w - 90
        if self.game.active_bout:
            bout = self.game.active_bout
            line = f"ON THE SANDS · {bout.first.name} against {bout.second.name} · Round {bout.engine.round_number}"
            y = self._draw_wrapped(
                line,
                pygame.Rect(text_x, y, text_width, self.font_subheading.get_linesize() * 2),
                self.font_subheading,
                self.RED
            ) + 18
        if not self.game.bout_queue:
            self.screen.blit(
                self.font_body.render(
                    "No later bouts are written on the tablet.", True, self.MUTED_INK
                ),
                (text_x, y)
            )
            return

        self.list_offset = min(
            self.list_offset,
            max(0, len(self.game.bout_queue) - 1)
        )
        scheduled = list(enumerate(self.game.bout_queue, 1))
        bottom = box.bottom - 38
        drawn = 0
        for position, bout in scheduled[self.list_offset:]:
            name_lines, status_lines = self._schedule_entry_lines(
                position, bout, text_width
            )
            row_height = (
                len(name_lines) * self.font_subheading.get_linesize()
                + len(status_lines) * self.font_small.get_linesize()
                + 15
            )
            if drawn and y + row_height > bottom:
                break
            for line in name_lines:
                if y + self.font_subheading.get_linesize() > bottom:
                    break
                self.screen.blit(
                    self.font_subheading.render(line, True, self.INK),
                    (text_x, y)
                )
                y += self.font_subheading.get_linesize()
            for line in status_lines:
                if y + self.font_small.get_linesize() > bottom:
                    break
                self.screen.blit(
                    self.font_small.render(line, True, self.MUTED_INK),
                    (text_x + 18, y)
                )
                y += self.font_small.get_linesize()
            y += 15
            drawn += 1

        if self.list_offset > 0 or self.list_offset + drawn < len(self.game.bout_queue):
            hint = self.font_small.render(
                "Mouse wheel for more bouts", True, self.MUTED_INK
            )
            self.screen.blit(hint, (box.right - hint.get_width() - 45, box.bottom - 25))

    def _schedule_entry_lines(self, position, bout, width: int) -> tuple[list[str], list[str]]:
        """Wrap a schedule entry into bounded name and authority lines."""
        name = f"{position}. {bout.first.name} against {bout.second.name}"
        status = "ARENA MASTER" if bout.organizer_bout else "EXHIBITION"
        if bout.called and bout.report_deadline is not None:
            status += f" · CALLED · REPORT BY {self.game.calendar_label(bout.report_deadline)}"
        return (
            self._wrap_lines(name, self.font_subheading, width),
            self._wrap_lines(status, self.font_small, max(1, width - 18))
        )

    def _draw_wager(self, box) -> None:
        assert self.game is not None
        # When the sands are occupied, keep the future card visible as well;
        # spectators should still be able to place money on the next bouts.
        bout = self.game.active_bout if not self.game.bout_queue else None
        y = self._overlay_title(
            box,
            "GALLERY WAGER",
            f"Your purse holds {self.game.player.inventory.money} coins. Wagers pay even money."
        )
        if bout is None and not self.game.bout_queue:
            self.screen.blit(
                self.font_body.render("The sands are empty; the bookmaker has closed the slate.", True, self.MUTED_INK),
                (box.x + 55, y)
            )
            return

        if bout is None:
            self._draw_wrapped(
                "Choose a future bout. The quoted odds are locked when the bout is scheduled; you may back either fighter, except your own scheduled bout.",
                pygame.Rect(box.x + 55, y, box.w - 110, 55),
                self.font_body,
                self.MUTED_INK
            )
            y += 70
            content_bottom = box.bottom - 105
            bouts = self.game.bout_queue
            self.list_offset = min(self.list_offset, max(0, len(bouts) - 2))
            drawn = 0
            for position, scheduled in enumerate(bouts[self.list_offset:], self.list_offset + 1):
                if y + 138 > content_bottom:
                    break
                self.screen.blit(
                    self.font_subheading.render(
                        f"{position}. {scheduled.first.name} against {scheduled.second.name}",
                        True, self.INK
                    ), (box.x + 55, y)
                )
                y += 38
                for fighter in (scheduled.first, scheduled.second):
                    odds = scheduled.odds.get(fighter.id)
                    enabled = self.game.player not in (scheduled.first, scheduled.second)
                    self._button(
                        pygame.Rect(box.x + 75, y, 500, 38),
                        f"BACK {fighter.name.upper()} · {odds.label if odds else 'odds pending'}",
                        lambda value=fighter: setattr(self, "selected_fighter", value),
                        enabled,
                        selected=self.selected_fighter is fighter
                    )
                    y += 44
                y += 12
                drawn += 1
            if self.selected_fighter is not None:
                for index, amount in enumerate((1, 5, 10, 25)):
                    self._button(
                        pygame.Rect(box.x + 55 + index * 170, box.bottom - 75, 150, 44),
                        f"WAGER {amount}",
                        lambda value=amount: self._place_wager(value),
                        self.game.player.inventory.money >= amount
                    )
            return

        if bout.engine.round_number > 0:
            self._draw_wrapped(
                "The first exchange has already begun. The opening odds remain posted, but the bookmaker accepts no late money.",
                pygame.Rect(box.x + 55, y, box.w - 110, 80),
                self.font_body,
                self.MUTED_INK
            )
            return

        fighters = (bout.first, bout.second)
        # A fighter may still open the gallery while their own bout is on the
        # sands (for example from the escape menu), but they are not a bettor
        # in that bout.  Keep the screen usable and make the restriction
        # visible instead of leaving enabled wager buttons that raise an
        # otherwise surprising game error.
        can_bet_on_bout = self.game.player not in fighters
        existing = bout.wagers.get(self.game.player.id)
        if existing is not None:
            self.selected_fighter = next(
                fighter for fighter in fighters if fighter.id == existing.fighter_id
            )
        self.screen.blit(
            self.font_body.render("Back the fighter you expect to win:", True, self.INK),
            (box.x + 55, y)
        )
        y += 50
        if not can_bet_on_bout:
            self._draw_wrapped(
                "You are fighting in this bout. Gladiators cannot wager on their own bouts.",
                pygame.Rect(box.x + 55, y, box.w - 110, 55),
                self.font_body,
                self.MUTED_INK,
            )
            y += 65
        for index, fighter in enumerate(fighters):
            enabled = can_bet_on_bout and (existing is None or existing.fighter_id == fighter.id)
            odds = bout.odds[fighter.id]
            self._button(
                pygame.Rect(box.x + 55 + index * 370, y, 345, 48),
                f"{fighter.name.upper()} · {odds.label}",
                lambda value=fighter: setattr(self, "selected_fighter", value),
                enabled,
                selected=self.selected_fighter is fighter
            )
        y += 80
        if existing is not None:
            backed = self.selected_fighter.name if self.selected_fighter is not None else "the selected fighter"
            line = f"Current wager: {existing.amount} coins on {backed}. You may add to it, but not switch sides."
            self._draw_wrapped(line, pygame.Rect(box.x + 55, y, box.w - 110, 55), self.font_body, self.MUTED_INK)
            y += 65
        else:
            self.screen.blit(
                self.font_body.render("Select a fighter, then choose how many coins to stake.", True, self.MUTED_INK),
                (box.x + 55, y)
            )
            y += 55

        for index, amount in enumerate((1, 5, 10, 25)):
            self._button(
                pygame.Rect(box.x + 55 + index * 170, y, 150, 44),
                f"WAGER {amount}",
                lambda value=amount: self._place_wager(value),
                can_bet_on_bout
                and self.selected_fighter is not None
                and self.game.player.inventory.money >= amount
            )

    def _place_wager(self, amount: int) -> None:
        assert self.game is not None
        if self.selected_fighter is None:
            raise RuntimeError("Choose a fighter before placing the wager.")
        bout = self.game.active_bout
        if bout is not None and self.game.player in (bout.first, bout.second):
            # The UI normally disables these controls; retain the guard for
            # stale clicks delivered during a redraw or from keyboard input.
            self._flash("You cannot wager on your own bout.")
            return
        self.game.place_wager(self.game.player, self.selected_fighter, amount)
        self._flush_activities()

    def _draw_challenges(self, box) -> None:
        assert self.game is not None
        y = self._overlay_title(box, "CHALLENGES AWAITING YOUR ANSWER")
        offers = self.game.pending_player_challenges
        visible_count = max(1, (box.bottom - y - 25) // 58)
        self.list_offset = min(self.list_offset, max(0, len(offers) - visible_count))
        for challenger in offers[self.list_offset:self.list_offset + visible_count]:
            name = self.font_subheading.render(challenger.name, True, self.INK)
            self.screen.blit(name, (box.x + 45, y + 8))
            self._button(pygame.Rect(box.x + 340, y, 125, 42), "ACCEPT", lambda value=challenger: self._answer_challenge(value, True))
            self._button(pygame.Rect(box.x + 480, y, 125, 42), "DECLINE", lambda value=challenger: self._answer_challenge(value, False), danger=True)
            y += 58

    def _draw_world_log(self, box) -> None:
        assert self.game is not None
        y = self._overlay_title(box, "WORLD LEDGER", "The most recent events recorded by the arena clerks.")
        filters = (("ALL", "all"), ("MATCHES", "matches"), ("DEATHS", "deaths"))
        for index, (label, value) in enumerate(filters):
            self._button(
                pygame.Rect(box.x + 45 + index * 155, y, 140, 38),
                label,
                lambda chosen=value: self._set_log_filter(chosen),
                selected=self.log_filter == value
            )
        y += 55
        if self.log_filter == "matches":
            events = self.game.events.recent(10, "match")
        elif self.log_filter == "deaths":
            events = [
                event for event in self.game.events.events
                if event.category == "death" or " by death " in event.message
            ][-10:]
        else:
            events = self.game.events.recent(10)
        if not events:
            self.screen.blit(self.font_body.render("No events have been recorded.", True, self.MUTED_INK), (box.x + 45, y))
            return
        self._draw_event_rows(box, y, events)

    def _set_log_filter(self, value: str) -> None:
        self.log_filter = value
        self.list_offset = 0

    def _draw_event_rows(self, box, y: int, events) -> None:
        visible_count = max(1, (box.bottom - y - 20) // 54)
        self.list_offset = min(self.list_offset, max(0, len(events) - visible_count))
        for event in events[self.list_offset:self.list_offset + visible_count]:
            date = f"{event.year} {event.season}, turn {event.turn}"
            rendered_date = self.font_small.render(date, True, self.RED)
            self.screen.blit(rendered_date, (box.x + 45, y))
            self._draw_wrapped(
                event.message,
                pygame.Rect(box.x + 190, y - 2, box.w - 235, 48),
                self.font_small,
                self.INK
            )
            y += 54
        if len(events) > visible_count:
            hint = self.font_small.render("Mouse wheel for more events", True, self.MUTED_INK)
            self.screen.blit(hint, (box.right - hint.get_width() - 45, box.bottom - 25))

    def _draw_career(self, box) -> None:
        assert self.game is not None
        player = self.game.player
        in_hall = self.game.locations.location_of(player) is self.game.rooms["hall"]
        cost = self.game.freedom_cost(player)
        eligible = in_hall and (player.age >= 50 or player.inventory.money >= cost)
        if not in_hall:
            method = "Move to the Hall of Legends to retire or purchase freedom."
        else:
            method = "Retirement is yours by age." if player.age >= 50 else f"Freedom costs {cost} coins."
        commitment = self.game.annual_commitment_credit(player)
        commitment_note = " (includes one committed bout)" if commitment else ""
        y = self._overlay_title(box, "CAREER", method)
        facts = (
            f"Age: {player.age} ({player.age_condition})",
            f"Record: {player.wins} victories, {player.losses} defeats, {player.kills} kills",
            f"Winning streak: {player.win_streak}; purse for defeating you: {player.streak_purse} coins",
            f"Level: {player.progression.level}",
            f"Career earnings: {player.career_earnings} coins",
            f"Current purse: {player.inventory.money} coins",
            f"Hall status: {'eligible' if player.win_streak >= 7 else 'not yet eligible'}"
        )
        for fact in facts:
            self.screen.blit(self.font_body.render(fact, True, self.INK), (box.x + 70, y))
            y += 36
        warning = (
            "Retirement ends this active career and makes its save eligible for New Game+. "
            f"Hall induction requires a winning streak of 7; your current streak is {player.win_streak}."
        )
        if not in_hall:
            warning = "The Hall of Legends is the only place where a career may be concluded."
        self._draw_wrapped(warning, pygame.Rect(box.x + 70, y + 15, box.w - 140, 90), self.font_body, self.MUTED_INK)
        label = "RETIRE" if player.age >= 50 else "PURCHASE FREEDOM"
        self._button(
            pygame.Rect(box.centerx - 145, box.bottom - 95, 290, 45),
            label,
            self._retire_player,
            eligible,
            danger=True
        )

    def _retire_player(self) -> None:
        assert self.game is not None
        if self.game.locations.location_of(self.game.player) is not self.game.rooms["hall"]:
            raise RuntimeError("Move to the Hall of Legends before retiring or purchasing freedom.")
        if not self.game.retire_player():
            raise RuntimeError(f"Freedom costs {self.game.freedom_cost(self.game.player)} coins.")
        self._append_story(WorldNarrator.retirement(self.game.player))
        self._save_current()
        self.view = "room"

    def _answer_challenge(self, challenger, accepted: bool) -> None:
        assert self.game is not None
        position = self.game.respond_to_challenge(challenger, accepted)
        if position is None:
            self._append_story(WorldNarrator.challenge_refusal(self.game.player, challenger))
        else:
            self._append_story(WorldNarrator.challenge_scheduled(challenger, position))
        self.view = "challenges" if self.game.pending_player_challenges else "room"

    def _move(self, direction: Direction) -> None:
        assert self.game is not None
        location = self.game.move_player(direction)
        self._set_story(WorldNarrator.room(self.game, location))
        self._flush_activities()

    def _train(self) -> None:
        assert self.game is not None
        result = self.game.train()
        self._append_story(WorldNarrator.player_training(
            self.game.player, result.levels, result.experience
        ))
        self._flush_activities()

    def _wait(self) -> None:
        assert self.game is not None
        self.game.wait()
        self._append_story("You wait in place for one turn.")
        self._flush_activities()

    def _rest(self) -> None:
        assert self.game is not None
        infirmary = self.game.locations.location_of(self.game.player) is self.game.rooms["infirmary"]
        recovered = self.game.rest()
        self._append_story(WorldNarrator.player_rest(self.game.player, recovered, infirmary))
        self._flush_activities()

    def _watch(self) -> None:
        assert self.game is not None
        bout = self.game.active_bout_status()
        if bout is None:
            raise RuntimeError("The sacred sands are empty.")
        self._append_story(WorldNarrator.watch_bout(self.game.player, bout))
        self.game.watch_bout()
        self._flush_activities()

    def _flush_activities(self) -> None:
        assert self.game is not None
        activities = self.game.observed_activities()
        if not activities:
            return
        lines: list[str] = []
        for activity in activities:
            activity_lines = WorldNarrator.activity(activity)
            lines.extend(activity_lines)
            if activity.activity_type == ActivityType.BOUT_CALLED and activity.observation.name == "NOTIFIED":
                self.pending_bout_notice = activity_lines
            elif activity.activity_type == ActivityType.ARENA_CARD and activity.observation.name == "NOTIFIED":
                self.pending_arena_notice = activity_lines
            elif (
                activity.activity_type == ActivityType.CHALLENGE
                and activity.target is self.game.player
                and activity.observation.name != "UNSEEN"
            ):
                self.pending_challenge_notice = activity.actor
        self._append_story(*lines)

    def _draw_challenge_notice(self) -> None:
        width, height = self.screen.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 190))
        self.screen.blit(shade, (0, 0))
        box = pygame.Rect(width // 2 - 360, height // 2 - 150, 720, 300)
        self._panel(box, True)
        title = self.font_heading.render("CHALLENGE RECEIVED", True, self.DARK_RED)
        self.screen.blit(title, title.get_rect(center=(box.centerx, box.y + 45)))
        challenger = self.pending_challenge_notice
        message = f"{challenger.name} has challenged you to a bout. Will you accept?"
        self._draw_wrapped(message, pygame.Rect(box.x + 35, box.y + 82, box.w - 70, 70), self.font_body, self.INK)
        self._button(
            pygame.Rect(box.x + 145, box.bottom - 62, 180, 42), "ACCEPT",
            lambda: self._answer_popup_challenge(True)
        )
        self._button(
            pygame.Rect(box.right - 325, box.bottom - 62, 180, 42), "DECLINE",
            lambda: self._answer_popup_challenge(False), danger=True
        )

    def _answer_popup_challenge(self, accepted: bool) -> None:
        challenger = self.pending_challenge_notice
        self.pending_challenge_notice = None
        if challenger is not None:
            self._answer_challenge(challenger, accepted)

    def _draw_arena_notice(self) -> None:
        width, height = self.screen.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 190))
        self.screen.blit(shade, (0, 0))
        box = pygame.Rect(width // 2 - 360, height // 2 - 150, 720, 300)
        self._panel(box, True)
        title = self.font_heading.render("ARENA MASTER'S BOUT", True, self.DARK_RED)
        self.screen.blit(title, title.get_rect(center=(box.centerx, box.y + 45)))
        self._draw_wrapped(
            "\n\n".join(self.pending_arena_notice or ()),
            pygame.Rect(box.x + 35, box.y + 78, box.w - 70, 115),
            self.font_body,
            self.INK
        )
        self._button(
            pygame.Rect(box.centerx - 105, box.bottom - 62, 210, 42),
            "I UNDERSTAND",
            lambda: setattr(self, "pending_arena_notice", None)
        )

    def _draw_bout_notice(self) -> None:
        """Require explicit acknowledgement of a bout reporting notice."""
        width, height = self.screen.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 190))
        self.screen.blit(shade, (0, 0))
        box = pygame.Rect(width // 2 - 360, height // 2 - 150, 720, 300)
        self._panel(box, True)
        title = self.font_heading.render("BOUT CALLED", True, self.DARK_RED)
        self.screen.blit(title, title.get_rect(center=(box.centerx, box.y + 45)))
        self._draw_wrapped(
            "\n\n".join(self.pending_bout_notice or ()),
            pygame.Rect(box.x + 35, box.y + 75, box.w - 70, 120),
            self.font_body,
            self.INK
        )
        self._button(
            pygame.Rect(box.centerx - 105, box.bottom - 62, 210, 42),
            "I UNDERSTAND",
            lambda: setattr(self, "pending_bout_notice", None)
        )

    def _begin_combat(self) -> None:
        assert self.game is not None
        self.session = PlayerBoutSession.from_called_bout(self.game)
        self.page = "combat"
        self.view = "room"
        self.combat_done = False
        self.defense_menu = False
        self._set_story(WorldNarrator.combat_opening(self.game.player, self.session.opponent))

    def _draw_combat(self) -> None:
        if self.session is None:
            self.page = "game"
            return
        width, height = self.screen.get_size()
        player = self.session.player
        opponent = self.session.opponent
        self._draw_header("THE SACRED SANDS", f"{player.name} against {opponent.name}")
        story_box = pygame.Rect(75, 145, width - 430, height - 195)
        self._panel(story_box, True)
        self._draw_story(story_box.inflate(-35, -30))
        action_box = pygame.Rect(width - 330, 145, 265, height - 195)
        self._panel(action_box)
        self._draw_combatant_bar(action_box, player, 25, "YOU")
        self._draw_combatant_bar(action_box, opponent, 125, opponent.name.upper())
        if self.combat_done:
            label = "CAREER RECORD" if self.game and self.game.finished else "RETURN TO GATE"
            action = self._return_after_combat
            self._button(pygame.Rect(action_box.x + 25, action_box.bottom - 75, action_box.w - 50, 46), label, action)
            return
        round_number = self.session.engine.round_number + 1
        status = WorldNarrator.round_status(player, opponent, round_number)
        self._draw_wrapped(status, pygame.Rect(action_box.x + 22, action_box.y + 220, action_box.w - 44, 125), self.font_small, self.INK)
        y = action_box.y + 355
        if self.defense_menu:
            reactions = (
                ("PARRY", DefenseReaction.PARRY),
                ("DODGE", DefenseReaction.DODGE),
                ("RIPOSTE", DefenseReaction.RIPOSTE),
                ("COUNTER", DefenseReaction.COUNTER)
            )
            for label, reaction in reactions:
                armed = not isinstance(player.inventory.main_weapon, Fists)
                enabled = armed or reaction in (DefenseReaction.DODGE, DefenseReaction.COUNTER)
                self._button(
                    pygame.Rect(action_box.x + 25, y, action_box.w - 50, 38),
                    label,
                    lambda value=reaction: self._combat_choice(CombatChoice(CombatAction.DEFEND, value)),
                    enabled
                )
                y += 45
            self._button(pygame.Rect(action_box.x + 25, y, action_box.w - 50, 35), "BACK", self._close_defense_menu)
        else:
            actions = [
                ("ATTACK", lambda: self._combat_choice(CombatChoice(CombatAction.ATTACK)), True),
                ("DEFEND", self._open_defense_menu, True),
                ("RECOVER WEAPON", lambda: self._combat_choice(CombatChoice(CombatAction.RECOVER_WEAPON)), player.disarmed_weapon_id is not None),
                ("YIELD", lambda: self._combat_choice(CombatChoice(CombatAction.YIELD)), True)
            ]
            for label, action, enabled in actions:
                self._button(pygame.Rect(action_box.x + 25, y, action_box.w - 50, 42), label, action, enabled, danger=label == "YIELD")
                y += 51

    def _draw_combatant_bar(self, box, fighter, y_offset: int, label: str) -> None:
        label_surface = self.font_small.render(label, True, self.INK)
        self.screen.blit(label_surface, (box.x + 22, box.y + y_offset))
        ratio = fighter.current_health / max(fighter.max_health, 1)
        bar = pygame.Rect(box.x + 22, box.y + y_offset + 25, box.w - 44, 18)
        pygame.draw.rect(self.screen, (83, 49, 39), bar, border_radius=3)
        fill = bar.copy()
        fill.w = int(bar.w * ratio)
        pygame.draw.rect(self.screen, self.GREEN if ratio > .4 else self.RED, fill, border_radius=3)
        hp = self.font_small.render(f"{fighter.current_health}/{fighter.max_health}", True, self.INK)
        self.screen.blit(hp, (bar.x, bar.bottom + 4))

    def _open_defense_menu(self) -> None:
        self.defense_menu = True

    def _close_defense_menu(self) -> None:
        self.defense_menu = False

    def _combat_choice(self, choice: CombatChoice) -> None:
        assert self.session is not None
        round_number = self.session.engine.round_number + 1
        self._append_story(
            f"Round {round_number}",
            WorldNarrator.round_status(self.session.player, self.session.opponent, round_number)
        )
        chosen = WorldNarrator.chosen_action(choice, round_number)
        if chosen:
            self._append_story(chosen)
        outcome = self.session.advance(choice)
        for action in outcome.actions:
            if action.actor is self.session.player:
                continue
            description = WorldNarrator.combat_action(action)
            if description:
                self._append_story(description)
        for attack in outcome.attacks:
            self._append_story(*WorldNarrator.attack(attack))
        if outcome.result is not None:
            self._append_story(
                WorldNarrator.combat_ending(outcome.result),
                WorldNarrator.combat_aftermath(
                    self.session.player,
                    self.session.game.rooms["arena_gate"],
                    outcome.result
                )
            )
            self.combat_done = True
        self.defense_menu = False

    def _return_after_combat(self) -> None:
        assert self.game is not None
        if self.game.finished:
            self._save_current()
            self.page = "menu"
        else:
            self.page = "game"
            self.session = None
            location = self.game.locations.location_of(self.game.player)
            if location:
                self._set_story(WorldNarrator.room(self.game, location))
                self._flush_activities()

    def _save_current(self) -> None:
        if self.game is None:
            return
        if self.current_save is None:
            self.current_save = self.library.path_for(self.game.player.name)
        save_game(self.game, self.current_save)
        self._flash(f"Saved {self.game.player.name} to {self.current_save.name}.")

    def _continue_game(self) -> None:
        summaries = self.library.summaries()
        if not summaries:
            return
        self._select_save(summaries[0].path)
        self._load_selected()

    def _return_to_menu(self) -> None:
        # Leaving a career destroys the live world. Continue always rebuilds
        # it from the most recently modified save instead.
        self.game = None
        self.session = None
        self.current_save = None
        self.page = "menu"
        self.view = "room"

    def _quit(self) -> None:
        self.running = False

    def _set_story(self, *paragraphs: str) -> None:
        self.story = [self._stamp(paragraph) for paragraph in paragraphs if paragraph]
        self.story_scroll = 0
        self.story_started = pygame.time.get_ticks()
        self.story_reveal_from = 0

    def _append_story(self, *paragraphs: str) -> None:
        for paragraph in paragraphs:
            self.game.record_story(paragraph, "story")
        additions = [self._stamp(paragraph) for paragraph in paragraphs if paragraph]
        self.story.extend(additions)
        self.story = self.story[-120:]
        self.story_scroll = 0
        self.story_started = pygame.time.get_ticks()
        added_text = "\n\n".join(additions)
        self.story_reveal_from = max(0, len("\n\n".join(self.story)) - len(added_text))

    @staticmethod
    def _stamp(paragraph: str) -> str:
        # Narration openings already carry a calendar prefix.  Normalize that
        # prefix into the interface stamp instead of displaying the date twice.
        if paragraph.startswith("Year ") and ". " in paragraph:
            date, remainder = paragraph.split(". ", 1)
            return f"[{date}] {remainder}"
        return f"[Year {TimeKeeping.year()} · {TimeKeeping.season()} · Turn {TimeKeeping.turn()}] {paragraph}"

    def _draw_story(self, rect, interactive_names: bool = False) -> None:
        text = "\n\n".join(self.story)
        if self.settings.typewriter_text and self.story_scroll == 0:
            elapsed = pygame.time.get_ticks() - self.story_started
            visible = min(len(text), self.story_reveal_from + int(elapsed * 0.16) + 1)
            text = text[:visible]
        nearby = self._nearby_gladiators() if interactive_names and self.game is not None else []
        lines = self._wrap_story_lines(text, rect.w, nearby) if nearby else self._wrap_lines(
            text,
            self.font_body,
            rect.w
        )
        line_height = self.font_body.get_linesize()
        capacity = max(1, rect.h // line_height)
        end = max(0, len(lines) - self.story_scroll)
        start = max(0, end - capacity)
        y = rect.y
        for line in lines[start:end]:
            rendered = self.font_body.render(line, True, self.INK)
            self.screen.blit(rendered, (rect.x, y))
            if nearby:
                self._draw_story_name_links(line, rect.x, y, line_height, nearby)
            y += line_height
        if len(lines) > capacity:
            self._draw_text_scrollbar(rect, len(lines), capacity, self.story_scroll)

    def _draw_text_scrollbar(self, rect, total: int, visible: int, offset: int) -> None:
        """Draw the same usable arrow/thumb scrollbar used by list menus."""
        # Keep it inside the parchment edge and wide enough to read against
        # the light story panel.
        track_bottom = min(rect.bottom, self.screen.get_height() - 55)
        track = pygame.Rect(rect.right + 20, rect.y, 9, max(1, track_bottom - rect.y))
        pygame.draw.rect(self.screen, (92, 66, 53), track, border_radius=4)
        thumb_h = max(28, int(track.h * visible / max(total, 1)))
        thumb_h = min(track.h, thumb_h)
        thumb_y = track.y + int((track.h - thumb_h) * offset / max(1, total - visible))
        pygame.draw.rect(self.screen, self.RED, pygame.Rect(track.x, thumb_y, track.w, thumb_h), border_radius=4)

    def _wrap_story_lines(self, text: str, width: int, fighters: list[Human]) -> list[str]:
        """Wrap prose without splitting a nearby gladiator's clickable name."""
        protected = text
        for fighter in sorted(fighters, key=lambda value: len(value.name), reverse=True):
            protected = protected.replace(fighter.name, fighter.name.replace(" ", "\u00a0"))

        lines: list[str] = []
        for paragraph in protected.splitlines() or [""]:
            if not paragraph:
                lines.append("")
                continue
            words = [word for word in paragraph.split(" ") if word]
            current = words[0]
            for word in words[1:]:
                candidate = f"{current} {word}"
                if self.font_body.size(candidate)[0] <= width:
                    current = candidate
                else:
                    lines.append(current.replace("\u00a0", " "))
                    current = word
            lines.append(current.replace("\u00a0", " "))
        return lines

    def _draw_story_name_links(
        self,
        line: str,
        x: int,
        y: int,
        line_height: int,
        fighters: list[Human]
    ) -> None:
        """Highlight nearby names in prose and register each as a click target."""
        matches = []
        for fighter in fighters:
            for match in re.finditer(re.escape(fighter.name), line):
                matches.append((match.start(), match.end(), fighter))
        for start, end, fighter in sorted(matches):
            link_x = x + self.font_body.size(line[:start])[0]
            label = line[start:end]
            rendered = self.font_body.render(label, True, self.DARK_RED)
            link_rect = pygame.Rect(link_x - 2, y, rendered.get_width() + 4, line_height)
            pygame.draw.rect(self.screen, self.PALE_GOLD, link_rect, border_radius=2)
            self.screen.blit(rendered, (link_x, y))
            pygame.draw.line(
                self.screen,
                self.RED,
                (link_x, y + rendered.get_height()),
                (link_x + rendered.get_width(), y + rendered.get_height()),
                1
            )
            self.buttons.append(ClickTarget(
                link_rect,
                lambda value=fighter, anchor=link_rect: self._open_fighter_context(value, anchor),
                True,
                fighter.name
            ))

    def _draw_wrapped(self, text: str, rect, font, color) -> int:
        y = rect.y
        for line in self._wrap_lines(text, font, rect.w):
            if y + font.get_linesize() > rect.bottom:
                break
            rendered = font.render(line, True, color)
            self.screen.blit(rendered, (rect.x, y))
            y += font.get_linesize()
        return y

    @staticmethod
    def _wrap_lines(text: str, font, width: int) -> list[str]:
        lines: list[str] = []
        for paragraph in text.splitlines() or [""]:
            if not paragraph:
                lines.append("")
                continue
            words = paragraph.split()
            current = words[0]
            for word in words[1:]:
                candidate = f"{current} {word}"
                if font.size(candidate)[0] <= width:
                    current = candidate
                else:
                    lines.append(current)
                    current = word
            lines.append(current)
        return lines

    def _flash(self, message: str) -> None:
        self.notice = message
        self.notice_until = pygame.time.get_ticks() + 3500
        app_logger().debug("UI notice: %s", message)

    def _draw_notice(self) -> None:
        if not self.notice or pygame.time.get_ticks() >= self.notice_until:
            return
        rendered = self.font_small.render(self.notice, True, (255, 240, 205))
        box = rendered.get_rect()
        box.inflate_ip(28, 18)
        box.midbottom = (self.screen.get_width() // 2, self.screen.get_height() - 18)
        pygame.draw.rect(self.screen, (39, 29, 25), box, border_radius=5)
        pygame.draw.rect(self.screen, self.GOLD, box, 1, border_radius=5)
        self.screen.blit(rendered, rendered.get_rect(center=box.center))


def run_pygame() -> None:
    PygameGame().run()

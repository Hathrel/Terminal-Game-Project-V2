"""Discover and manage save files without loading or mutating their worlds."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .logging_config import app_logger
from .persistence import recorded_dead_names

SAFE_NAME = re.compile(r"[^A-Za-z0-9 _-]+")


@dataclass(frozen=True)
class SaveSummary:
    """Player-facing metadata read directly from one save document."""

    path: Path
    gladiator_name: str
    wins: int
    losses: int
    kills: int
    age: int
    level: int
    retired: bool
    alive: bool
    year: int
    season: int
    turn: int

    @property
    def record(self) -> str:
        return f"{self.wins}-{self.losses} | {self.kills} kills"

    @property
    def eligible_for_new_game_plus(self) -> bool:
        return self.retired and self.alive


class SaveLibrary:
    """Own save paths and file operations independently of either interface."""

    def __init__(self, directory: str | Path = "saves"):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def summaries(self) -> list[SaveSummary]:
        summaries: list[SaveSummary] = []
        for path in sorted(self.directory.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                summaries.append(self.read_summary(path))
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                app_logger().exception("Could not read save metadata: %s", path)
        return summaries

    def import_legacy(self, path: str | Path = "savegame.json") -> Path | None:
        """Copy an old terminal save once without resurrecting a later deletion."""
        source = Path(path)
        if not source.is_file():
            return None
        destination = self.directory / source.name
        marker = self._legacy_import_marker(source)
        if marker.exists():
            return destination.resolve() if destination.exists() else None
        if destination.exists():
            self._mark_legacy_import(source, marker)
            return destination.resolve()
        shutil.copy2(source, destination)
        self._mark_legacy_import(source, marker)
        app_logger().info("Imported legacy save %s to %s", source, destination)
        return destination.resolve()

    def _legacy_import_marker(self, source: Path) -> Path:
        """Return the private receipt which distinguishes migration from restoration."""
        stem = SAFE_NAME.sub("", source.stem).strip().replace(" ", "_") or "save"
        return self.directory / f".{stem}.legacy-imported"

    @staticmethod
    def _mark_legacy_import(source: Path, marker: Path) -> None:
        """Record that the source was considered even if its managed copy is later removed."""
        marker.write_text(str(source.resolve()), encoding="utf-8")

    def read_summary(self, path: str | Path) -> SaveSummary:
        save_path = self._contained(path)
        data = json.loads(save_path.read_text(encoding="utf-8"))
        player_id = UUID(data["player_id"])
        player = next(
            fighter for fighter in data["gladiators"]
            if UUID(fighter["id"]) == player_id
        )
        calendar = data["calendar"]
        permanently_dead = player["name"].casefold() in recorded_dead_names(data.get("events", []))
        return SaveSummary(
            save_path,
            player["name"],
            player.get("wins", 0),
            player.get("losses", 0),
            player.get("kills", 0),
            player["age"],
            player["progression"]["level"],
            player.get("retired", False),
            player.get("current_health", 0) > 0
            and not player.get("dead", False)
            and not permanently_dead,
            calendar["year"],
            calendar["season"],
            calendar["turn"]
        )

    def path_for(self, gladiator_name: str) -> Path:
        stem = SAFE_NAME.sub("", gladiator_name).strip().replace(" ", "_") or "gladiator"
        candidate = self.directory / f"{stem}.json"
        suffix = 2
        while candidate.exists():
            candidate = self.directory / f"{stem}_{suffix}.json"
            suffix += 1
        return candidate

    def rename(self, path: str | Path, new_name: str) -> Path:
        source = self._contained(path)
        stem = SAFE_NAME.sub("", new_name).strip().replace(" ", "_")
        if not stem:
            raise ValueError("Provide a valid save name.")
        destination = self._contained(self.directory / f"{stem}.json")
        if destination.exists() and destination != source:
            raise FileExistsError("A save with that file name already exists.")
        source.rename(destination)
        app_logger().info("Renamed save %s to %s", source, destination)
        return destination

    def duplicate(self, path: str | Path) -> Path:
        source = self._contained(path)
        destination = self.path_for(f"{source.stem}_copy")
        shutil.copy2(source, destination)
        app_logger().info("Duplicated save %s to %s", source, destination)
        return destination

    def delete(self, path: str | Path) -> None:
        target = self._contained(path)
        target.unlink()
        app_logger().info("Deleted save %s", target)

    def _contained(self, path: str | Path) -> Path:
        candidate = Path(path)
        if not candidate.is_absolute():
            if candidate.parent == Path("."):
                candidate = self.directory / candidate
        resolved_directory = self.directory.resolve()
        resolved = candidate.resolve()
        if resolved != resolved_directory and resolved_directory not in resolved.parents:
            raise ValueError("Save path must remain inside the save directory.")
        return resolved

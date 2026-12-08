"""Persist interface preferences separately from world saves."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class GameSettings:
    fullscreen: bool = False
    text_scale: float = 1.0
    typewriter_text: bool = True
    debug_logging: bool = True

    @classmethod
    def load(cls, path: str | Path = "settings.json") -> GameSettings:
        settings_path = Path(path)
        if not settings_path.exists():
            return cls()
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        scale = float(data.get("text_scale", 1.0))
        return cls(
            bool(data.get("fullscreen", False)),
            min(max(scale, 0.8), 1.35),
            bool(data.get("typewriter_text", True)),
            bool(data.get("debug_logging", True))
        )

    def save(self, path: str | Path = "settings.json") -> None:
        Path(path).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

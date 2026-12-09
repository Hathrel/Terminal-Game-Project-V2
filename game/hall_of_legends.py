"""Persistent, save-independent records of legendary gladiators."""
import json
import logging
import os
from pathlib import Path

HALL_PATH = Path("hall_of_legends.json")
LOG = logging.getLogger("gladiator.hall")


def records() -> list[dict]:
    if not HALL_PATH.exists():
        return []
    try:
        value = json.loads(HALL_PATH.read_text(encoding="utf-8"))
        if not isinstance(value, list):
            raise ValueError("archive root is not a list")
        return value
    except (OSError, json.JSONDecodeError, ValueError) as error:
        LOG.error("Unable to read Hall of Legends archive %s: %s", HALL_PATH, error)
        raise RuntimeError("The Hall of Legends archive is unreadable; no records were changed.") from error


def _write(entries: list[dict]) -> None:
    temporary = HALL_PATH.with_suffix(HALL_PATH.suffix + ".tmp")
    try:
        temporary.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        os.replace(temporary, HALL_PATH)
    except OSError as error:
        LOG.error("Unable to write Hall of Legends archive %s: %s", HALL_PATH, error)
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise RuntimeError("The Hall of Legends archive could not be written.") from error


def induct(fighter, game, outcome: str, date: str, killed_by: str | None = None) -> None:
    entries = records()
    if any(entry.get("id") == str(fighter.id) for entry in entries):
        return
    from .persistence import _serialize_human
    entries.append({
        "id": str(fighter.id), "name": fighter.name, "age": fighter.age,
        "wins": fighter.wins, "losses": fighter.losses,
        "outcome": outcome, "date": date, "killed_by": killed_by,
        "fighter": _serialize_human(fighter, game)
    })
    _write(entries)

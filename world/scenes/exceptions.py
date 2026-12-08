"""Define errors raised by room connections and location management."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .direction import Direction
    from .scene import Scene

class SceneConnectionException(Exception):
    """Base error for invalid room connection operations."""

class SelfConnectionException(SceneConnectionException):
    def __init__(self, message: str | None = None):
        error_m = message if message is not None else "A room cannot connect to itself."
        super().__init__(error_m)

class OccupiedConnectionException(SceneConnectionException):
    def __init__(
        self,
        scene: Scene,
        direction: Direction,
        message: str | None = None
    ):
        error_m = (message if message is not None else
                   f"{scene.name}'s {direction.name.lower()} connection is already occupied.")
        super().__init__(error_m)

class MissingConnectionException(SceneConnectionException):
    def __init__(
        self,
        scene: Scene,
        direction: Direction,
        message: str | None = None
    ):
        error_m = (message if message is not None else
                   f"{scene.name} has no {direction.name.lower()} connection to remove.")
        super().__init__(error_m)

class InvalidDirectionException(SceneConnectionException):
    def __init__(self, message: str | None = None):
        error_m = message if message is not None else "A valid room direction is required."
        super().__init__(error_m)

class LocationException(Exception):
    """Base error for invalid entity location operations."""

class AlreadyLocatedException(LocationException):
    def __init__(self, message: str | None = None):
        error_m = message if message is not None else "The entity already occupies a room."
        super().__init__(error_m)

class NotLocatedException(LocationException):
    def __init__(self, message: str | None = None):
        error_m = message if message is not None else "The entity does not occupy a room."
        super().__init__(error_m)

class SameLocationException(LocationException):
    def __init__(self, message: str | None = None):
        error_m = message if message is not None else "The entity already occupies that room."
        super().__init__(error_m)

class MissingExitException(LocationException):
    def __init__(self, message: str | None = None):
        error_m = message if message is not None else "There is no room connected in that direction."
        super().__init__(error_m)

class EntryDeniedException(LocationException):
    def __init__(self, message: str | None = None):
        error_m = message if message is not None else "The destination room denied entry."
        super().__init__(error_m)

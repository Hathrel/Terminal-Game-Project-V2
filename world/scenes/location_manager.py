"""Coordinate entity placement and movement between rooms."""

from uuid import UUID

from entities import Entity
from .direction import Direction
from .exceptions import (
    AlreadyLocatedException,
    EntryDeniedException,
    MissingExitException,
    NotLocatedException,
    SameLocationException
)
from .scene import Scene

class LocationManager:
    """Maintain the single location occupied by each managed entity."""

    def __init__(self):
        """Initialize an empty entity-location index."""
        self._entity_locations: dict[UUID, Scene] = {}

    def location_of(self, entity: Entity) -> Scene | None:
        """Return the room occupied by an entity, if it is placed."""
        return self._entity_locations.get(entity.id)

    def place(self, entity: Entity, scene: Scene):
        """Place an unlocated entity into a room."""
        if self.location_of(entity) is not None:
            raise AlreadyLocatedException()

        if not scene.can_enter(entity, None):
            raise EntryDeniedException()

        scene._add_occupant(entity)
        self._entity_locations[entity.id] = scene
        scene.on_enter(entity, None)

    def move(self, entity: Entity, direction: Direction):
        """Move an entity through one directional room connection."""
        origin = self.location_of(entity)
        if origin is None:
            raise NotLocatedException()

        destination = origin.get_exit(direction)
        if destination is None:
            raise MissingExitException()

        if destination is origin:
            raise SameLocationException()

        if not destination.can_enter(entity, origin):
            raise EntryDeniedException()

        origin._remove_occupant(entity)
        destination._add_occupant(entity)
        self._entity_locations[entity.id] = destination

        origin.on_exit(entity, destination)
        destination.on_enter(entity, origin)

    def remove(self, entity: Entity):
        """Remove an entity from its current room."""
        origin = self.location_of(entity)
        if origin is None:
            raise NotLocatedException()

        origin._remove_occupant(entity)
        del self._entity_locations[entity.id]
        origin.on_exit(entity, None)

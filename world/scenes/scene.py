"""Define rooms, their occupants, and their directional connections."""

from __future__ import annotations

from uuid import UUID

from entities import Entity
from .direction import Direction, OPPOSITE_DIRECTION
from .exceptions import (
    InvalidDirectionException,
    MissingConnectionException,
    OccupiedConnectionException,
    SceneConnectionException,
    SelfConnectionException
)

class Scene(Entity):
    """A named location with occupants and six directional connections."""

    def __init__(self, name: str, description: str = ""):
        """Initialize an empty, disconnected room with optional atmosphere."""
        super().__init__(name)
        self.description = description.strip()
        self._occupants: dict[UUID, Entity] = {}
        self._connections: dict[Direction, Scene | None] = {
            direction: None for direction in Direction
        }

    # -------- Occupants --------

    @property
    def occupants(self) -> tuple[Entity, ...]:
        """Return the entities currently occupying this room."""
        return tuple(self._occupants.values())

    def contains(self, entity: Entity) -> bool:
        """Return whether the supplied entity occupies this room."""
        return entity.id in self._occupants

    def get_occupant(self, entity_id: UUID) -> Entity | None:
        """Return the occupant with the supplied identifier, if present."""
        return self._occupants.get(entity_id)

    def _add_occupant(self, entity: Entity):
        """Add an occupant after validation by the location manager."""
        self._occupants[entity.id] = entity

    def _remove_occupant(self, entity: Entity):
        """Remove an occupant after validation by the location manager."""
        del self._occupants[entity.id]

    # -------- Connections --------

    def get_exit(self, direction: Direction) -> Scene | None:
        """Return the room connected in the requested direction."""
        if not isinstance(direction, Direction):
            raise InvalidDirectionException()
        return self._connections[direction]

    @property
    def north(self) -> Scene | None:
        return self.get_exit(Direction.NORTH)

    @property
    def south(self) -> Scene | None:
        return self.get_exit(Direction.SOUTH)

    @property
    def east(self) -> Scene | None:
        return self.get_exit(Direction.EAST)

    @property
    def west(self) -> Scene | None:
        return self.get_exit(Direction.WEST)

    @property
    def up(self) -> Scene | None:
        return self.get_exit(Direction.UP)

    @property
    def down(self) -> Scene | None:
        return self.get_exit(Direction.DOWN)

    def connect(self, scene: Scene, direction: Direction):
        """Connect two rooms through opposite directional hooks."""
        if not isinstance(direction, Direction):
            raise InvalidDirectionException()

        if self is scene:
            raise SelfConnectionException()

        opposite = OPPOSITE_DIRECTION[direction]

        if self._connections[direction] is not None:
            raise OccupiedConnectionException(self, direction)

        if scene._connections[opposite] is not None:
            raise OccupiedConnectionException(scene, opposite)

        self._connections[direction] = scene
        scene._connections[opposite] = self

    def disconnect(self, direction: Direction):
        """Remove a directional connection from both rooms."""
        if not isinstance(direction, Direction):
            raise InvalidDirectionException()

        scene = self._connections[direction]
        if scene is None:
            raise MissingConnectionException(self, direction)

        opposite = OPPOSITE_DIRECTION[direction]
        if scene._connections[opposite] is not self:
            raise SceneConnectionException(
                "The reciprocal room connection is missing or invalid."
            )

        self._connections[direction] = None
        scene._connections[opposite] = None

    # -------- Extension Hooks --------

    def can_enter(self, entity: Entity, origin: Scene | None) -> bool:
        """Return whether an entity may enter this room."""
        return True

    def on_enter(self, entity: Entity, origin: Scene | None):
        """Respond after an entity has entered this room."""
        pass

    def on_exit(self, entity: Entity, destination: Scene | None):
        """Respond after an entity has left this room."""
        pass

"""Define the identity and display name shared by game entities."""

from uuid import uuid4, UUID

class Entity:
    """A named game object with a process-unique identifier."""

    def __init__(self, name: str, entity_id: UUID | None = None):
        """Assign a new UUID and the supplied display name."""
        self._id: UUID = entity_id if entity_id is not None else uuid4()
        self._name: str = name

    @property
    def id(self) -> UUID:
        """Return the entity's unique identifier."""
        return self._id

    @property
    def name(self) -> str:
        """Return the entity's display name."""
        return self._name

    def __repr__(self):
        """Return the entity's display name."""
        return self.name

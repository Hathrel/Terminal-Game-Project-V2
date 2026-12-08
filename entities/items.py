"""Define the base type for entities that can be held as items."""

from copy import deepcopy
from uuid import uuid4

from .entity import Entity

class Item(Entity):
    """A named entity with a monetary value."""

    def __init__(self, name: str, value: int):
        """Initialize an item with its display name and value."""
        super().__init__(name)
        self.value = value

    def copy(self):
        """Return an independent copy with a new entity identity."""
        item = deepcopy(self)
        item._id = uuid4()
        return item

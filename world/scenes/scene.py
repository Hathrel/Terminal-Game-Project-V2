from entities import Entity
from uuid import UUID

class Scene(Entity):
    def __init__(self):
        self._occupants: dict[UUID, Entity] = {}

    def occupy_room(self, entity: Entity):
        self._occupants[entity.id] = entity

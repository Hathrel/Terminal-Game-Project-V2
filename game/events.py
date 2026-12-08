"""Store concise, queryable events from the simulated world."""

from dataclasses import asdict, dataclass

@dataclass
class WorldEvent:
    """Record one event suitable for terminal history views and saving."""

    year: int
    season: str
    turn: int
    category: str
    message: str
    participants: list[str]

    def as_dict(self) -> dict:
        return asdict(self)

class EventLog:
    """Maintain world history independently of active gladiators."""

    def __init__(self):
        self.events: list[WorldEvent] = []

    def record(self, event: WorldEvent):
        self.events.append(event)

    def recent(self, count: int = 10, category: str | None = None) -> list[WorldEvent]:
        """Return the newest matching events in chronological order."""
        events = self.events
        if category is not None:
            events = [event for event in events if event.category == category]
        return events[-max(count, 0):]

    def history(self, name: str) -> list[WorldEvent]:
        """Return events involving a named gladiator."""
        target = name.casefold()
        return [
            event for event in self.events
            if any(target == participant.casefold() for participant in event.participants)
        ]

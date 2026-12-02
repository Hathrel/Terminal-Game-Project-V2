"""Carry typed dialogue contexts between game logic and presentation code."""

from typing import Self, TypeVar
from utils import Message_Enum
from dataclasses import dataclass, field
from .dialogue_events import *

T = TypeVar("T", bound=DialogueContext)

@dataclass
class Dialogue_Courier:
    """Collect the latest dialogue context of each concrete context type."""

    context: dict[type[DialogueContext], DialogueContext] = field(
    default_factory=dict
    )

    def add_context(self, *contexts: DialogueContext) -> Self:
        """Store contexts by concrete type and return this courier."""
        for context in contexts:
            self.context[type(context)] = context

        return self

    def get_context(self, context_type: type[T]) -> T | None:
        """Return the stored context of the requested type, if present."""
        context = self.context.get(context_type)

        if isinstance(context, context_type):
            return context

        return None

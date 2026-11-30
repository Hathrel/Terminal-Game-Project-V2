from typing import Self, TypeVar
from utils import Message_Enum
from dataclasses import dataclass, field
from .dialogue_events import *

T = TypeVar("T", bound=DialogueContext)

@dataclass
class Dialogue_Courier:
    context: dict[type[DialogueContext], DialogueContext] = field(
    default_factory=dict
    )

    def add_context(self, *contexts: DialogueContext) -> Self:
        for context in contexts:
            self.context[type(context)] = context

        return self

    def get_context(self, context_type: type[T]) -> T | None:
        context = self.context.get(context_type)

        if isinstance(context, context_type):
            return context

        return None

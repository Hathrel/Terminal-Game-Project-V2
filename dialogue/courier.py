from typing import Self
from utils import Message_Enum
from dataclasses import dataclass, field
from .dialogue_events import *

@dataclass
class Dialogue_Courier:
    message: Message_Enum
    success_status: bool
    context: list[DialogueContext] = field(default_factory=list)

    def add_context(self, context: DialogueContext) -> Self:
        self.context.append(context)
        return self

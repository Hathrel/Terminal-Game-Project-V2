from dataclasses import dataclass
from abc import ABC
from utils import Armor_Slot, Message_Enum
from entities import Item

@dataclass
class DialogueContext:
    message: Message_Enum
    success_status: bool

@dataclass
class ArmorContext(DialogueContext):
    item: Item | None
    slot: Armor_Slot

@dataclass
class InventoryContext(DialogueContext):
    item: Item | None = None

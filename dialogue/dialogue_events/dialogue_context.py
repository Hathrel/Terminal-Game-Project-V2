from dataclasses import dataclass

from utils import Armor_Slot
from entities import Item

@dataclass
class DialogueContext:
    pass

@dataclass
class ArmorContext(DialogueContext):
    item: Item | None
    slot: Armor_Slot

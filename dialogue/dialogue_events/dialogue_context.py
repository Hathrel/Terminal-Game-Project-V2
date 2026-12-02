from dataclasses import dataclass
from utils import Armor_Slot, Message_Enum, WeaponSlot
from entities import Item, Weapon, Shield

@dataclass
class DialogueContext:
    message: Message_Enum
    success_status: bool

@dataclass
class ArmorContext(DialogueContext):
    item: Item | None
    slot: Armor_Slot
    unequipped_weapon: Weapon | None = None

@dataclass
class WeaponContext(DialogueContext):
    item: Item | None
    slot: WeaponSlot
    unequipped_weapon: Weapon | None = None
    unequipped_shield: Shield | None = None

@dataclass
class InventoryContext(DialogueContext):
    item: Item | None = None

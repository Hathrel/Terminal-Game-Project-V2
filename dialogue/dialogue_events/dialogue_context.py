"""Define typed records that carry game-event details to dialogue code."""

from dataclasses import dataclass
from utils import Armor_Slot, Message_Enum, WeaponSlot
from entities import Item, Weapon, Shield

@dataclass
class DialogueContext:
    """Record a dialogue result and whether its originating action succeeded."""

    message: Message_Enum
    success_status: bool

@dataclass
class ArmorContext(DialogueContext):
    """Describe an armor-slot action and any weapon it displaced."""

    item: Item | None
    slot: Armor_Slot
    unequipped_weapon: Weapon | None = None

@dataclass
class WeaponContext(DialogueContext):
    """Describe a weapon-slot action and any equipment it displaced."""

    item: Item | None
    slot: WeaponSlot
    unequipped_weapon: Weapon | None = None
    unequipped_shield: Shield | None = None

@dataclass
class InventoryContext(DialogueContext):
    """Describe an inventory action and its optional item."""

    item: Item | None = None

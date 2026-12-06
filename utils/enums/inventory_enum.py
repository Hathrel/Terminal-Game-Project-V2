"""Define result messages for armor, weapon, and inventory actions."""

from .enum_type import Message_Enum
from enum import auto

class Armor_Result(Message_Enum):
    """Identify the outcome of an armor equip or unequip request."""

    NO_ARMOR_SPECIFIED_EQUIP = auto()
    NO_ARMOR_SPECIFIED_UNEQUIP = auto()
    NOT_ARMOR = auto()
    ALREADY_WEARING = auto()
    WRONG_ARMOR_TYPE = auto()
    BROKEN_ARMOR = auto()
    EQUIP_ARMOR = auto()
    UNEQUIP_ARMOR = auto()

class Weapon_Result(Message_Enum):
    """Identify the outcome of a weapon equip or unequip request."""

    NO_WEAPON_SPECIFIED_EQUIP = auto()
    NO_WEAPON_SPECIFIED_UNEQUIP = auto()
    NOT_WEAPON = auto()
    ALREADY_HOLDING = auto()
    BROKEN_WEAPON = auto()
    EQUIP_WEAPON = auto()
    UNEQUIP_WEAPON = auto()

class Inventory_Result(Message_Enum):
    """Identify the outcome of an inventory request."""

    ITEM_ENTERED_INVENTORY = auto()
    ITEM_LEFT_INVENTORY = auto()
    NO_ITEM_SPECIFIED = auto()
    NOT_IN_INVENTORY = auto()
    NOT_AN_ITEM = auto()
    CHECK_INVENTORY = auto()

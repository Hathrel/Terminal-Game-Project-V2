from enum_type import Message_Enum
from enum import auto

class Armor_Result(Message_Enum):
    NO_ARMOR_SPECIFIED_EQUIP = auto()
    NO_ARMOR_SPECIFIED_UNEQUIP = auto()
    NOT_ARMOR = auto()
    ALREADY_WEARING = auto()
    WRONG_ARMOR_TYPE = auto()
    BROKEN_ARMOR = auto()
    EQUIP_ARMOR = auto()
    UNEQUIP_ARMOR = auto()

class Inventory_Result(Message_Enum):
    ITEM_ENTERED_INVENTORY = auto()
    ITEM_LEFT_INVENTORY = auto()
    NO_ITEM_SPECIFIED = auto()
    NOT_IN_INVENTORY = auto()
    NOT_AN_ITEM = auto()

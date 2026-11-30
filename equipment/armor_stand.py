"""Track equipped armor and handle changes to equipment slots."""
from entities import Item, Armor, Shield
from .armor import (
    Helmet,
    Shoulders,
    Chest,
    Hands,
    Legs,
    Feet,
    ShieldArm
        )
from ..utils import Armor_Slot, Armor_Result
from ..dialogue import Dialogue_Courier, ArmorContext

ARMOR_SLOT_MAP: dict[
    Armor_Slot, tuple[str, type[Armor] | type[Shield]]
] = {
    Armor_Slot.HEAD: ("head_slot", Helmet),
    Armor_Slot.SHOULDERS: ("shoulder_slot", Shoulders),
    Armor_Slot.CHEST: ("chest_slot", Chest),
    Armor_Slot.HANDS: ("hands_slot", Hands),
    Armor_Slot.LEGS: ("legs_slot", Legs),
    Armor_Slot.FEET: ("boots_slot", Feet),
    Armor_Slot.SHIELD: ("shield_slot", ShieldArm)
}

class ArmorStand:
    """The armor and shield slots for a character's worn equipment."""

    @staticmethod
    def __validate_armor(
        armor: Item | None,
        expected_type: type[Armor] | type[Shield],
        current: Armor | Shield | None
    ) -> Dialogue_Courier:

        if armor is None:
            return Dialogue_Courier(Armor_Result.NO_ARMOR_SPECIFIED_EQUIP, False)

        if not isinstance(armor, (Armor, Shield)):
            return Dialogue_Courier(Armor_Result.NOT_ARMOR, False)

        if not isinstance(armor, expected_type):
            return Dialogue_Courier(Armor_Result.WRONG_ARMOR_TYPE, False)

        if current is not None:
            return Dialogue_Courier(Armor_Result.ALREADY_WEARING, False)

        if armor.broken:
            return Dialogue_Courier(Armor_Result.BROKEN_ARMOR, False)

        return Dialogue_Courier(Armor_Result.EQUIP_ARMOR, True)

    def __init__(self):
        """Initialize every equipment slot as empty."""
        self.head_slot: Helmet | None = None
        self.shoulder_slot: Shoulders | None = None
        self.chest_slot: Chest | None = None
        self.hands_slot: Hands | None = None
        self.legs_slot: Legs | None = None
        self.boots_slot: Feet | None = None
        self.shield_slot: ShieldArm | None = None

    # -------- Aggregate Statistics --------

    @property
    def defense(self) -> int:
        """Return total defense from equipped armor and the shield."""
        return sum(
               item.defense
               for slot, _ in ARMOR_SLOT_MAP.values()
               if (item := getattr(self, slot)) is not None
               )

    @property
    def armor(self) -> int:
        """Return total armor protection from the six worn armor slots."""
        return sum(
                item.armor
                for slot, _ in ARMOR_SLOT_MAP.values()
                if isinstance(item := getattr(self, slot), Armor)
                )

    # -------- Equip --------

    def equip(self, 
              item: Item | None, 
              armor_slot: Armor_Slot) -> Dialogue_Courier:
        """Attempt to equip an item in the requested slot and report success."""
        slot, armor_type = ARMOR_SLOT_MAP[armor_slot]
        context = ArmorContext(item, armor_slot)

        result = self.__validate_armor(
                item,
                armor_type,
                getattr(self, slot)
                )
        
        if result.success_status:
            setattr(self, slot, item)

        return result.add_context(context)

    # -------- Unequip --------

    def unequip(self, armor_slot: Armor_Slot) -> Dialogue_Courier:
        """Clear the requested slot and return its item, or return None if empty."""
        slot = ARMOR_SLOT_MAP[armor_slot][0]
        target = getattr(self, slot)
        context = ArmorContext(target, armor_slot)

        if target is None:
            return Dialogue_Courier(
                    Armor_Result.NO_ARMOR_SPECIFIED_UNEQUIP, False
                    ).add_context(context)

        setattr(self, slot, None)

        return Dialogue_Courier(
                Armor_Result.UNEQUIP_ARMOR, True
                ).add_context(context)

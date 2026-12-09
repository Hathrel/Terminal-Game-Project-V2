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
from utils import Armor_Slot, Armor_Result
from dialogue import Dialogue_Courier, ArmorContext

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
        current: Armor | Shield | None,
        slot: Armor_Slot
    ) -> ArmorContext:
        """Validate an item for an empty armor slot and describe the result."""

        if armor is None:
            return ArmorContext(
                Armor_Result.NO_ARMOR_SPECIFIED_EQUIP,
                False, armor, slot
            )

        if not isinstance(armor, (Armor, Shield)):
            return ArmorContext(
                Armor_Result.NOT_ARMOR,
                False, armor, slot
            )

        if not isinstance(armor, expected_type):
            return ArmorContext(
                Armor_Result.WRONG_ARMOR_TYPE,
                False, armor, slot
            )

        if current is not None:
            return ArmorContext(
                Armor_Result.ALREADY_WEARING,
                False, armor, slot
            )

        if armor.broken:
            return ArmorContext(
                Armor_Result.BROKEN_ARMOR,
                False, armor, slot
            )

        return ArmorContext(
            Armor_Result.EQUIP_ARMOR,
            True, armor, slot
        )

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
        return round(sum(
               item.scaled_defense
               for slot, _ in ARMOR_SLOT_MAP.values()
               if (item := getattr(self, slot)) is not None and not item.broken
               ))

    @property
    def armor(self) -> int:
        """Return total armor protection from the six worn armor slots."""
        return round(sum(
                item.scaled_armor
                for slot, _ in ARMOR_SLOT_MAP.values()
                if isinstance(item := getattr(self, slot), Armor) and not item.broken
                ))

    @property
    def equipped(self) -> tuple[Armor | Shield, ...]:
        """Return every currently equipped armor or shield item."""
        return tuple(
            item
            for slot, _ in ARMOR_SLOT_MAP.values()
            if (item := getattr(self, slot)) is not None
        )

    # -------- Equip --------

    def equip(
        self,
        item: Item | None,
        armor_slot: Armor_Slot
    ) -> Dialogue_Courier:
        """Attempt to place an item in the requested armor slot."""

        slot, armor_type = ARMOR_SLOT_MAP[armor_slot]

        context = self.__validate_armor(
            item,
            armor_type,
            getattr(self, slot),
            armor_slot
        )

        if context.success_status:
            setattr(self, slot, item)

        return Dialogue_Courier().add_context(context)

    # -------- Unequip --------

    def unequip(self, armor_slot: Armor_Slot) -> Dialogue_Courier:
        """Clear the requested armor slot and describe the result."""
        slot, _ = ARMOR_SLOT_MAP[armor_slot]
        target = getattr(self, slot)

        if target is None:
            return Dialogue_Courier().add_context(
                ArmorContext(
                    Armor_Result.NO_ARMOR_SPECIFIED_UNEQUIP,
                    False, target, armor_slot
                )
            )

        setattr(self, slot, None)

        return Dialogue_Courier().add_context(
            ArmorContext(
                Armor_Result.UNEQUIP_ARMOR,
                True, target, armor_slot
            )
        )

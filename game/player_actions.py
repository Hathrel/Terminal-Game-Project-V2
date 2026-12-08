"""Apply player equipment choices without depending on either interface."""

from __future__ import annotations

from entities import Armor, Shield, Weapon
from dialogue import ArmorContext, WeaponContext
from equipment.armor import Chest, Feet, Hands, Helmet, Legs, ShieldArm, Shoulders
from utils import Armor_Slot, WeaponSlot


ARMOR_SLOTS = {
    Helmet: Armor_Slot.HEAD,
    Shoulders: Armor_Slot.SHOULDERS,
    Chest: Armor_Slot.CHEST,
    Hands: Armor_Slot.HANDS,
    Legs: Armor_Slot.LEGS,
    Feet: Armor_Slot.FEET,
    ShieldArm: Armor_Slot.SHIELD
}


def equip_item(player, item, off_hand: bool = False) -> bool:
    """Equip one carried item and report the inventory operation's success."""
    if isinstance(item, Weapon):
        slot = WeaponSlot.OFF_HAND if off_hand else WeaponSlot.MAIN_HAND
        result = player.inventory.equip_weapon(item, slot)
        context = result.get_context(WeaponContext)
        if context is not None and context.success_status and not off_hand:
            player.disarmed_weapon_id = None
        return bool(context is not None and context.success_status)
    if isinstance(item, (Armor, Shield)):
        slot = next(
            (armor_slot for item_type, armor_slot in ARMOR_SLOTS.items() if isinstance(item, item_type)),
            None
        )
        if slot is None:
            return False
        result = player.inventory.equip_armor(item, slot)
        context = result.get_context(ArmorContext)
        return bool(context is not None and context.success_status)
    return False


def unequip_weapon(player, slot: WeaponSlot) -> bool:
    """Move one equipped weapon to carried storage."""
    result = player.inventory.unequip_weapon(slot)
    context = result.get_context(WeaponContext)
    return bool(context is not None and context.success_status)


def unequip_armor(player, slot: Armor_Slot) -> bool:
    """Move one equipped armor or shield item to carried storage."""
    result = player.inventory.unequip_armor(slot)
    context = result.get_context(ArmorContext)
    return bool(context is not None and context.success_status)

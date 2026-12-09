"""Track carried items, equipped gear, and a character's coin balance."""

from __future__ import annotations

from dialogue import Dialogue_Courier, ArmorContext, InventoryContext, WeaponContext
from entities import Weapon, Item, Shield, Armor
from .armor_stand import ARMOR_SLOT_MAP, ArmorStand
from .weapon_stand import WEAPON_SLOT_MAP, WeaponStand
from utils import Armor_Slot, Inventory_Result, WeaponSlot
from uuid import UUID

class Inventory:
    """A character's carried items, equipment, and money."""

    def __init__(self):
        """Start with no carried items, coins, or equipped gear."""
        self.inventory: dict[UUID, Item] = {}
        self.money: int = 0
        self._weapon: WeaponStand = WeaponStand()
        self.armor: ArmorStand = ArmorStand()

    @property
    def main_weapon(self) -> Weapon:
        """Return the equipped weapon, defaulting to fists when unarmed."""
        return self._weapon.main_hand_slot

    @property
    def off_hand_weapon(self) -> Weapon:
        """Return the off-hand weapon, defaulting to fists when empty."""
        return self._weapon.off_hand_slot

    def __is_in_inventory(self, item: Item | None) -> bool:
        """Return whether the exact item identifier is in carried storage."""
        if not isinstance(item, Item) or item is None:
            return False
        else:
            return item.id in self.inventory

    def __is_item(self, item) -> bool:
        """Return whether the supplied object is an item."""
        return isinstance(item, Item)

    def __validate_inventory(self, item) -> Inventory_Result | None:
        """Return an inventory validation error, or None for a carried item."""
        if not self.__is_item(item):
            return Inventory_Result.NOT_AN_ITEM 

        if not self.__is_in_inventory(item):
            return Inventory_Result.NOT_IN_INVENTORY 

        return None 

    def __add_inventory(self, item: Item) -> InventoryContext:
        """Private method to add items to the inventory."""
        assert isinstance(item, Item) 
        self.inventory[item.id] = item

        # Generate InventoryContext for the calling method.
        # No Dialogue_Courier is created here.
        return InventoryContext(
                Inventory_Result.ITEM_ENTERED_INVENTORY,
                True,
                item
                )

    def __remove_inventory(self, item: Item) -> InventoryContext:
        """Private method to remove items from the inventory."""
        assert isinstance(item, Item)
        assert self.__is_in_inventory(item)
        del self.inventory[item.id] 

        # Generate InventoryContext for the calling method.
        # No Dialogue_Courier is created here.
        return InventoryContext(
                Inventory_Result.ITEM_LEFT_INVENTORY,
                True,
                item
                )

    def get_inventory(self, item: type | UUID | None = None) -> Item | list[Item] | None:
        """Return an item by UUID or carried items filtered by type."""
        result: list[Item] = [] 

        if isinstance(item, UUID):
            return self.inventory.get(item)

        if isinstance(item, type) and issubclass(item, Item):
            for inv_item in self.inventory.values():
                if isinstance(inv_item, item):
                    result.append(inv_item)

        if item is None:
            result = list(self.inventory.values()) 

        return result

    def add(self, item: Item) -> bool:
        """Add an item instance to carried storage."""
        if not isinstance(item, Item) or item.id in self.inventory:
            return False
        self.__add_inventory(item)
        return True

    def remove(self, item: Item) -> bool:
        """Remove an exact item instance from carried storage."""
        if not self.__is_in_inventory(item):
            return False
        self.__remove_inventory(item)
        return True

    def equip_weapon(self, item: Item, slot: WeaponSlot) -> Dialogue_Courier:
        """Equip a carried weapon and reconcile any displaced equipment."""
        status: Inventory_Result | None = self.__validate_inventory(item)

        if status is not None:
            # Returned Dialogue_Courier contains:
            # InventoryContext (failed inventory validation).
            return Dialogue_Courier().add_context(
                    InventoryContext(
                        status,
                        False,
                        item
                        )
                    )

        result = self._weapon.equip(item, slot)
        # Dialogue_Courier contains:
        # WeaponContext (weapon equip result).

        context = result.get_context(WeaponContext)
        assert context is not None

        if context.success_status:
            assert isinstance(item, Weapon)

            if item.two_handed:
                offhand_result = self.unequip_weapon(WeaponSlot.OFF_HAND)
                # Temporary offhand_result Dialogue_Courier contains:
                # WeaponContext (off-hand weapon unequip result).
                # InventoryContext (if unequip succeeded).
                #
                # Primary result Dialogue_Courier still contains:
                # WeaponContext (weapon equip result).

                offhand_context = offhand_result.get_context(WeaponContext)
                assert offhand_context is not None

                if offhand_context.success_status:
                    assert isinstance(offhand_context.item, Weapon)
                    context.unequipped_weapon = offhand_context.item
                    # Primary result Dialogue_Courier contains:
                    # WeaponContext (weapon equip result,
                    # enriched with the displaced off-hand weapon).
                    # No additional context is added.

            elif context.slot == WeaponSlot.OFF_HAND:
                if self._weapon.two_handed:
                    two_handed_result = self.unequip_weapon(WeaponSlot.MAIN_HAND)
                    # Temporary two_handed_result Dialogue_Courier contains:
                    # WeaponContext (two-handed weapon unequip result).
                    # InventoryContext (if unequip succeeded).
                    #
                    # Primary result Dialogue_Courier still contains:
                    # WeaponContext (weapon equip result).

                    two_handed_context = two_handed_result.get_context(WeaponContext)
                    assert two_handed_context is not None

                    if two_handed_context.success_status:
                        assert isinstance(two_handed_context.item, Weapon)
                        context.unequipped_weapon = two_handed_context.item
                        # Primary result Dialogue_Courier contains:
                        # WeaponContext (weapon equip result,
                        # enriched with the displaced two-handed weapon).
                        # No additional context is added.

            if item.two_handed or context.slot == WeaponSlot.OFF_HAND:
                if self.armor.shield_slot is not None:
                    armor_result = self.unequip_armor(Armor_Slot.SHIELD)
                    # Temporary armor_result Dialogue_Courier contains:
                    # ArmorContext (shield unequip result).
                    # InventoryContext (if unequip succeeded).
                    #
                    # Primary result Dialogue_Courier still contains:
                    # WeaponContext (weapon equip result,
                    # optionally enriched with a displaced weapon).

                    armor_context = armor_result.get_context(ArmorContext)
                    assert armor_context is not None

                    if armor_context.success_status:
                        assert isinstance(armor_context.item, Shield)
                        context.unequipped_shield = armor_context.item
                        # Existing WeaponContext is enriched with
                        # the displaced shield.

                        result.add_context(armor_context)
                        # Primary result Dialogue_Courier now contains:
                        # WeaponContext (weapon equip result,
                        # displaced shield, and optional displaced weapon).
                        # ArmorContext (successful shield unequip).

            result.add_context(
                    self.__remove_inventory(item)
                    )
            # Primary result Dialogue_Courier now contains:
            # WeaponContext (successful weapon equip,
            # optional displaced weapon and optional displaced shield).
            # ArmorContext (only if a shield was unequipped).
            # InventoryContext (equipped weapon left inventory).

        # Returned Dialogue_Courier contains:
        # WeaponContext only, if weapon equip failed.
        #
        # If weapon equip succeeded:
        # WeaponContext.
        # InventoryContext.
        # Optional ArmorContext.
        return result
    def unequip_weapon(self, slot: WeaponSlot) -> Dialogue_Courier:
        """Move the requested equipped weapon back into carried storage."""

        result = self._weapon.unequip(slot)
        # Dialogue_Courier contains:
        # WeaponContext (weapon unequip result).

        context = result.get_context(WeaponContext)
        # Dialogue Courier will now have just WeaponContext

        assert context is not None

        if context.success_status:
            assert isinstance(context.item, Item)

            result.add_context(
                    self.__add_inventory(context.item)
                    )
            # Dialogue Courier will now have WeaponContext AND InventoryContext
            # WeaponContext (successful weapon unequip).
            # InventoryContext (unequipped weapon entered inventory).

        # Returned Dialogue_Courier contains:
        # WeaponContext (always).
        # InventoryContext (only if unequip succeeded).
        return result

    def peek_inventory(self) -> Dialogue_Courier:
        """Request a dialogue description of the footchest and coin balance."""
        # Returned Dialogue_Courier contains:
        # InventoryContext (inventory inspection request).
        return Dialogue_Courier().add_context(
                InventoryContext(
                    Inventory_Result.CHECK_INVENTORY,
                    True
                    )
                )

    def equip_armor(self, item: Item | None, slot: Armor_Slot) -> Dialogue_Courier:
        """Equip carried armor and reconcile equipment that conflicts with a shield."""
        status: Inventory_Result | None = self.__validate_inventory(item) 

        if status is not None:
            assert isinstance(status, Inventory_Result)
            # Returned Dialogue_Courier contains:
            # InventoryContext (failed inventory validation).
            return Dialogue_Courier().add_context(
                    InventoryContext(
                        status,
                        False
                        )
                    )

        result = self.armor.equip(item, slot)
        # Dialogue_Courier contains:
        # ArmorContext (armor equip result).

        context = result.get_context(ArmorContext)
        assert context is not None

        if context.success_status:
            assert isinstance(item, (Armor, Shield))

            if isinstance(item, Shield):

                # Check if there is a two handed weapon or offhand weapon equipped
                if not self._weapon.off_hand_usable:
                    weapon_result: Dialogue_Courier
                    if self._weapon.two_handed:
                        # Unequip the two handed weapon
                        weapon_result = self.unequip_weapon(WeaponSlot.MAIN_HAND)
                        # Temporary weapon_result Dialogue_Courier contains:
                        # WeaponContext (two-handed weapon unequip result).
                        # InventoryContext (if unequip succeeded).
                        #
                        # Primary result Dialogue_Courier still contains:
                        # ArmorContext (successful shield equip).
                    else:
                        # Unequip the offhand weapon
                        weapon_result = self.unequip_weapon(WeaponSlot.OFF_HAND)
                        # Temporary weapon_result Dialogue_Courier contains:
                        # WeaponContext (off-hand weapon unequip result).
                        # InventoryContext (if unequip succeeded).
                        #
                        # Primary result Dialogue_Courier still contains:
                        # ArmorContext (successful shield equip).

                    weapon_context = weapon_result.get_context(WeaponContext)
                    assert weapon_context is not None
                    assert isinstance(weapon_context.item, Weapon)
                    context.unequipped_weapon = weapon_context.item
                    # Existing ArmorContext is enriched with
                    # the weapon referenced by weapon_context.

                    result.add_context(weapon_context)
                    # Primary result Dialogue_Courier now contains:
                    # ArmorContext (successful shield equip,
                    # enriched with the displaced weapon reference).
                    # WeaponContext (conflicting weapon unequip result).

            result.add_context(
                    self.__remove_inventory(item) 
                    )
            # Primary result Dialogue_Courier now contains:
            # ArmorContext (successful armor equip,
            # optionally enriched with a displaced weapon).
            # WeaponContext (only if a conflicting weapon
            # unequip was attempted).
            # InventoryContext (equipped armor left inventory).

        # Returned Dialogue_Courier contains:
        # ArmorContext only, if armor equip failed.
        #
        # If armor equip succeeded:
        # ArmorContext.
        # InventoryContext.
        # Optional WeaponContext.
        return result

    def unequip_armor(self, slot: Armor_Slot) -> Dialogue_Courier:
        """Remove the item in the given slot and store it in the inventory if present."""
        result = self.armor.unequip(slot)
        # Dialogue_Courier contains:
        # ArmorContext (armor unequip result).

        context = result.get_context(ArmorContext)

        assert context is not None

        if context.success_status:
            assert isinstance(context.item, Item)

            result.add_context(
                    self.__add_inventory(context.item)
                    )
            # Dialogue_Courier now contains:
            # ArmorContext (successful armor unequip).
            # InventoryContext (unequipped armor entered inventory).

        # Returned Dialogue_Courier contains:
        # ArmorContext (always).
        # InventoryContext (only if unequip succeeded).
        return result

    def unequip_broken(self, item: Item) -> bool:
        """Remove a newly broken equipped item and retain it as carried scrap."""
        if not getattr(item, "broken", False):
            return False
        for weapon_slot, (attribute, _) in WEAPON_SLOT_MAP.items():
            if getattr(self._weapon, attribute) is item:
                self.unequip_weapon(weapon_slot)
                return True
        for armor_slot, (attribute, _) in ARMOR_SLOT_MAP.items():
            if getattr(self.armor, attribute) is item:
                self.unequip_armor(armor_slot)
                return True
        return False

    def buy(self, item: Item) -> bool:
        """Buy an independent copy of an item if its price is affordable."""
        if not isinstance(item, Item) or item.value < 0 or self.money < item.value:
            return False
        purchased_item = item.copy()
        self.money -= item.value
        self.__add_inventory(purchased_item)
        return True

    def sell(self, item: Item) -> bool:
        """Sell an exact carried item at a durability-adjusted price."""
        if not self.__is_in_inventory(item):
            return False

        condition = item.condition if hasattr(item, "condition") else 1.0
        proceeds = max(1, int((item.value / 2) * condition)) if item.value > 0 else 0
        self.__remove_inventory(item)
        self.money += proceeds
        return True

    def trash(self, item: Item) -> bool:
        """Discard the item if present and report whether it was removed."""
        return self.remove(item)

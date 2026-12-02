"""Track carried items, equipped gear, and coin transactions."""

from __future__ import annotations

from ..dialogue import Dialogue_Courier, ArmorContext, InventoryContext, WeaponContext
from ..entities import Weapon, Item
from .armor_stand import ArmorStand
from .weapon_stand import WeaponStand
from ..utils import Armor_Slot, Inventory_Result, WeaponSlot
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
        return self._weapon.off_hand_slot

    def __is_in_inventory(self, item: Item | None) -> bool:
        if not isinstance(item, Item) or item is None:
            return False
        else:
            return item.id in self.inventory

    def __is_item(self, item) -> bool:
        return isinstance(item, Item)

    def __validate_inventory(self, item) -> Inventory_Result | None:
        if not self.__is_item(item):
            return Inventory_Result.NOT_AN_ITEM 

        if not self.__is_in_inventory(item):
            return Inventory_Result.NOT_IN_INVENTORY 

        return None 

    def equip_weapon(self, item: Item, slot: WeaponSlot) -> Dialogue_Courier:
        status: Inventory_Result | None= self.__validate_inventory(item)

        if status is not None:
            assert isinstance(status, Inventory_Result)
            return Dialogue_Courier().add_context(
                    InventoryContext(
                        status,
                        False,
                        )
                    )
            #Dialoge Courier will only have InventoryContext

        result = self._weapon.equip(item, slot)
        context = result.get_context(WeaponContext)
        # Dialogue Courier will now have WeaponContext
        assert context is not None

        if context.success_status:
            assert isinstance(item, Weapon) 

            if item.two_handed:

                # Check if there is a shield already equipped
                if self.armor.shield_slot is not None:
                    # Go ahead and unequip the shield, include context for text surface reporting
                    armor_result = self.unequip_armor(Armor_Slot.SHIELD)
                    armor_context = armor_result.get_context(ArmorContext)
                    assert armor_context is not None
                    result.add_context(armor_context)
                    # Dialogue Courier will now have Weapon Context AND Armor Context present

            del self.inventory[item.id]
            result.add_context(
                    InventoryContext(
                        Inventory_Result.ITEM_LEFT_INVENTORY,
                        True
                        )
                    )

        return result

    def unequip_weapon(self, slot: WeaponSlot) -> Dialogue_Courier:

        result = self._weapon.unequip(slot)
        context = result.get_context(WeaponContext)
        # Dialogue Courier will now have just WeaponContext

        assert context is not None

        if context.success_status:
            assert isinstance(context.item, Item)

            self.inventory[context.item.id] = context.item

            result.add_context(
                    InventoryContext(
                        Inventory_Result.ITEM_ENTERED_INVENTORY,
                        True))
            # Dialogue Courier will now have WeaponContext AND InventoryContext

        return result

    def peek_inventory(self) -> Dialogue_Courier:
        """Display the contents of the footchest and its coin balance."""
        return Dialogue_Courier().add_context(
                InventoryContext(
                    Inventory_Result.CHECK_INVENTORY,
                    True
                    )
                )

    def equip_armor(self, item: Item | None, slot: Armor_Slot) -> Dialogue_Courier:
        """Attempt to equip armor through the armor stand and return its result."""
        if not self.__is_item(item):
            return Dialogue_Courier().add_context(
                    InventoryContext(
                        Inventory_Result.NOT_AN_ITEM,
                        False,
                        item
                        )
                    )

        assert isinstance(item, Item)

        if not self.__is_in_inventory(item):
            return Dialogue_Courier().add_context(
                    InventoryContext(
                        Inventory_Result.NOT_IN_INVENTORY,
                        False,
                        item))

        result = self.armor.equip(item, slot)
        context = result.get_context(ArmorContext)

        assert context is not None

        if context.success_status:
            del self.inventory[item.id]
            result.add_context(
                    InventoryContext(
                        Inventory_Result.ITEM_LEFT_INVENTORY,
                        True
                        )
                    )

        return result

    def unequip_armor(self, slot: Armor_Slot) -> Dialogue_Courier:
        """Remove the item in the given slot and store it in the inventory if present."""
        result = self.armor.unequip(slot)
        context = result.get_context(ArmorContext)

        assert context is not None

        if context.success_status:
            assert isinstance(context.item, Item)

            self.inventory[context.item.id] = context.item

            result.add_context(
                    InventoryContext(
                        Inventory_Result.ITEM_ENTERED_INVENTORY,
                        True))

        return result

    def buy(self, item: Item) -> bool:
        """Buy a shallow copy of an item if its price is affordable."""
        pass

    def sell(self, item: Item) -> bool:
        """Sell the first carried item with the given name at a durability-adjusted price."""
        pass

    def trash(self, item: Item) -> bool:
        """Discard the item if present and report whether it was removed."""
        pass

"""Track equipped weapons and the fists used for empty hand slots."""

from ..entities import Weapon, Item
from ..dialogue import WeaponContext, Dialogue_Courier
from ..utils import WeaponSlot, Weapon_Result
from .weapons import Fists

WEAPON_SLOT_MAP: dict[
        WeaponSlot, 
        tuple[str, str]
        ] = {
            WeaponSlot.MAIN_HAND: ("main_hand_slot", "_main_fist"),
            WeaponSlot.OFF_HAND: ("off_hand_slot", "_off_fist")
            }

class WeaponStand:
    """The main-hand and off-hand weapon slots for a character."""

    def __validate_weapon(
            self,
            weapon: Item | None,
            slot: WeaponSlot
            ) -> WeaponContext:
        """Validate a weapon for the requested hand and describe the result."""

        if weapon is None:
            return WeaponContext(
                    Weapon_Result.NO_WEAPON_SPECIFIED_EQUIP,
                    False, weapon, slot
            )

        if not isinstance(weapon, Weapon):
            return WeaponContext(
                    Weapon_Result.NOT_WEAPON,
                    False, weapon, slot
            )

        if weapon.two_handed:
            slot = WeaponSlot.MAIN_HAND

        slot_attr, _ = WEAPON_SLOT_MAP[slot]
        current = getattr(self, slot_attr)

        if not isinstance(current, Fists):
            return WeaponContext(
                    Weapon_Result.ALREADY_HOLDING,
                    False, weapon, slot
            )

        if weapon.broken:
            return WeaponContext(
                    Weapon_Result.BROKEN_WEAPON,
                    False, weapon, slot
            )

        return WeaponContext(
                Weapon_Result.EQUIP_WEAPON,
                True, weapon, slot
            )
    def __init__(self):
        """Initialize both weapon slots with their dedicated fists."""
        self._main_fist: Fists = Fists()
        self._off_fist: Fists = Fists()
        self.main_hand_slot: Weapon = self._main_fist
        self.off_hand_slot: Weapon = self._off_fist

    @property
    def unarmed(self) -> bool:
        """Return whether both hands are using fists."""
        return isinstance(self.main_hand_slot, Fists) and isinstance(self.off_hand_slot, Fists)

    @property
    def off_hand_usable(self) -> bool:
        """Return whether the off hand is free and not occupied by a two-handed weapon."""
        return not self.two_handed and isinstance(self.off_hand_slot, Fists) 

    @property
    def two_handed(self) -> bool:
        """Return whether the main-hand weapon requires both hands."""
        return self.main_hand_slot.two_handed

    # -------- Equip --------

    def equip(
            self,
            item: Item | None,
            weapon_slot: WeaponSlot
            ) -> Dialogue_Courier:
        """Attempt to place a weapon in a compatible hand slot."""

        context = self.__validate_weapon(item, weapon_slot)

        if context.success_status:
            slot, _ = WEAPON_SLOT_MAP[context.slot]
            setattr(self, slot, item)

        return Dialogue_Courier().add_context(context)

    # -------- Unequip --------

    def unequip(self, weapon_slot: WeaponSlot) -> Dialogue_Courier:
        """Replace the requested hand's weapon with its dedicated fists."""
        slot, fallback = WEAPON_SLOT_MAP[weapon_slot]
        target = getattr(self, slot)

        if isinstance(target, Fists):
            return Dialogue_Courier().add_context(
                WeaponContext(
                    Weapon_Result.NO_WEAPON_SPECIFIED_UNEQUIP,
                    False, target, weapon_slot
                )
            )

        setattr(self, slot, getattr(self, fallback))

        return Dialogue_Courier().add_context(
                WeaponContext(
                    Weapon_Result.UNEQUIP_WEAPON,
                    True, target, weapon_slot
                    )
                )

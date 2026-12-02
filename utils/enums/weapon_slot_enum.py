"""Define the hand slots used for equipped weapons."""

from enum import Enum, auto

class WeaponSlot(Enum):
    """Identify the main-hand and off-hand weapon slots."""

    MAIN_HAND = auto()
    OFF_HAND = auto()

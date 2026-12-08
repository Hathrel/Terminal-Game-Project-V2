"""Provide durability state and damage handling for breakable items."""

from sys import maxsize


class BreakableItem:
    """An item with finite or effectively unlimited durability."""

    def __init__(self, durability: int):
        """Initialize current and maximum durability to the same value."""
        self.current_durability = durability
        self.max_durability = durability

    @property
    def broken(self) -> bool:
        """Return whether the item has exhausted its durability."""
        return self.current_durability <= 0

    @property
    def condition(self) -> float:
        """Return remaining durability as a value from zero through one."""
        if self.max_durability == maxsize:
            return 1.0
        if self.max_durability <= 0:
            return 0.0
        return max(self.current_durability, 0) / self.max_durability

    def damage_item(self, damage: int) -> bool:
        """Apply finite durability damage and report whether the item is broken."""
        if self.max_durability == maxsize:
            return False
        self.current_durability = max(self.current_durability - max(damage, 0), 0)
        return self.broken

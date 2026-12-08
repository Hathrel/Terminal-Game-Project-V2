class Stat:
    def __init__(self, divisor: int = 3):
        self._base: int = 1
        self.__divisor: int = divisor

    @property
    def base(self) -> int:
        return self._base

    @property
    def modifier(self) -> int:
        return self._base // self.__divisor

    def assign(self, num: int) -> int:
        if num < 0:
            raise ValueError("Stat assignments cannot be negative.")
        self._base += num
        return num

    def set_base(self, num: int):
        """Restore a positive base value from saved state."""
        if num < 1:
            raise ValueError("Stats cannot be lower than one.")
        self._base = num

class Stat:
    def __init__(self, divisor):
        self._base: int = 1
        self.__divisor: int = divisor

    @property
    def base(self) -> int:
        return self._base

    @property
    def modifier(self) -> int:
        return self._base // self.__divisor

    def assign(self, num: int) -> int:
       self._base += num
       return num

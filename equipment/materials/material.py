"""Define immutable material modifiers for equipment."""

from dataclasses import dataclass

@dataclass(frozen=True)
class Material:
    """Material modifiers for statistics, blocking, and monetary value."""

    name: str
    stat_mod: float
    block_chance: int
    value_modifier: float

    @property
    def armor_modifier(self) -> float:
        """Scale protection separately from weapon performance."""
        return {
            "Wooden": 0.85,
            "Leather": 0.85,
            "Iron": 0.95,
            "Bronze": 1.0,
            "Steel": 1.10
        }.get(self.name, 1.0)

    @property
    def durability_modifier(self) -> float:
        """Let superior materials last longer without dominating every hit."""
        return {
            "Wooden": 0.50,
            "Leather": 0.70,
            "Iron": 0.90,
            "Bronze": 1.0,
            "Steel": 1.25
        }.get(self.name, 1.0)

@dataclass(frozen=True)
class NoMaterial(Material):
    """Neutral material settings for equipment without a material."""

    name: str = ""
    stat_mod: float = 1.0
    block_chance: int = 0
    value_modifier: float = 0.0

@dataclass(frozen=True)
class Wood(Material):
    """Wood equipment modifiers."""

    name: str = "Wooden"
    stat_mod: float = 0.85
    block_chance: int = 8
    value_modifier: float = 0.2

@dataclass(frozen=True)
class Leather(Material):
    """Leather equipment modifiers."""

    name: str = "Leather"
    stat_mod: float = 0.85
    block_chance: int = 14
    value_modifier: float = 0.35

@dataclass(frozen=True)
class Iron(Material):
    """Iron equipment modifiers."""

    name: str = "Iron"
    stat_mod: float = 0.95
    block_chance: int = 20
    value_modifier: float = 0.8

@dataclass(frozen=True)
class Bronze(Material):
    """Bronze equipment modifiers."""

    name: str = "Bronze"
    stat_mod: float = 1.0
    block_chance: int = 24
    value_modifier: float = 1.2

@dataclass(frozen=True)
class Steel(Material):
    """Steel equipment modifiers."""

    name: str = "Steel"
    stat_mod: float = 1.1
    block_chance: int = 28
    value_modifier: float = 1.8

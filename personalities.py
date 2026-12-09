"""Central personality profiles shared by combat and world simulation.

The label is simulation state, never player-facing information.  A profile is
not a script: it biases imperfect decisions while individual development plans
give two gladiators of the same temperament different builds.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PersonalityProfile:
    """Collect the consistent biases which make one temperament recognizable."""

    key: str
    stat_priorities: tuple[str, ...]
    attack_chance: int
    finisher_bonus: int
    yield_health: float
    yield_chance: int
    reactions: tuple[str, ...]
    challenge_drive: int
    equipment_tolerance: int
    level_tolerance: int
    challenge_health: float
    challenge_tone: str
    eager_with_advantage: bool
    purse_weight: int
    gear_caution: int
    recovery_threshold: float
    infirmary_threshold: float
    training_drive: int
    destinations: tuple[tuple[str, int], ...]
    lagging_destinations: tuple[tuple[str, int], ...]
    wager_drive: int
    wager_min_advantage: int
    wager_divisor: int
    wager_maximum: int
    weapon_interest: int
    armor_interest: int
    thrift: int
    freedom_age: int | None
    retirement_chance: int


def _profile(key: str, stats: tuple[str, ...], **values) -> PersonalityProfile:
    """Build a profile while keeping the registry below compact enough to scan."""
    defaults = {
        "attack_chance": 75, "finisher_bonus": 5,
        "yield_health": .18, "yield_chance": 25,
        "reactions": ("dodge", "counter", "parry", "riposte"),
        "challenge_drive": 50, "equipment_tolerance": 32,
        "level_tolerance": 3, "challenge_health": .5,
        "challenge_tone": "accepted", "eager_with_advantage": False,
        "purse_weight": 80, "gear_caution": 60,
        "recovery_threshold": .7, "infirmary_threshold": .45,
        "training_drive": 70,
        "destinations": (("training", 35), ("arena_gate", 30), ("market", 17), ("gallery", 18)),
        "lagging_destinations": (("training", 72), ("arena_gate", 20), ("gallery", 8)),
        "wager_drive": 30, "wager_min_advantage": 0,
        "wager_divisor": 5, "wager_maximum": 8,
        "weapon_interest": 100, "armor_interest": 100, "thrift": 50,
        "freedom_age": None, "retirement_chance": 50
    }
    defaults.update(values)
    return PersonalityProfile(key, stats, **defaults)


PROFILES: dict[str, PersonalityProfile] = {
    "berserker": _profile(
        "berserker", ("strength", "fortitude", "dexterity", "agility", "luck"),
        attack_chance=88, finisher_bonus=8, yield_health=.12, yield_chance=8,
        reactions=("counter", "counter", "dodge", "riposte"),
        challenge_drive=85, equipment_tolerance=40, level_tolerance=4,
        challenge_health=0, challenge_tone="eager", purse_weight=100,
        gear_caution=30, recovery_threshold=.4, infirmary_threshold=.25,
        training_drive=85,
        destinations=(("training", 42), ("arena_gate", 40), ("market", 14), ("gallery", 4)),
        lagging_destinations=(("training", 60), ("arena_gate", 36), ("gallery", 4)),
        wager_drive=20, wager_divisor=6, wager_maximum=5,
        weapon_interest=145, armor_interest=65, thrift=15, retirement_chance=25
    ),
    "cowardly": _profile(
        "cowardly", ("fortitude", "agility", "luck", "dexterity", "strength"),
        attack_chance=42, yield_health=.35, yield_chance=55,
        reactions=("dodge", "dodge", "parry", "parry", "counter"),
        challenge_drive=25, equipment_tolerance=18, level_tolerance=2,
        challenge_health=.8, challenge_tone="reluctant", purse_weight=40,
        gear_caution=100, recovery_threshold=.85, infirmary_threshold=.55,
        training_drive=45,
        destinations=(("training", 25), ("market", 15), ("gallery", 45), ("arena_gate", 15)),
        lagging_destinations=(("training", 55), ("gallery", 30), ("arena_gate", 15)),
        wager_drive=70, wager_min_advantage=12, wager_divisor=5, wager_maximum=5,
        weapon_interest=65, armor_interest=150, thrift=80, freedom_age=35,
        retirement_chance=75
    ),
    "opportunistic": _profile(
        "opportunistic", ("dexterity", "luck", "agility", "strength", "fortitude"),
        attack_chance=70, finisher_bonus=25, yield_health=.2, yield_chance=35,
        reactions=("dodge", "counter", "riposte", "riposte"),
        challenge_drive=60, equipment_tolerance=30, level_tolerance=3,
        challenge_health=.5, eager_with_advantage=True, purse_weight=150,
        gear_caution=75, recovery_threshold=.65, infirmary_threshold=.4,
        training_drive=55,
        destinations=(("market", 38), ("arena_gate", 32), ("training", 20), ("gallery", 10)),
        lagging_destinations=(("training", 65), ("arena_gate", 30), ("gallery", 5)),
        wager_drive=55, wager_divisor=4, wager_maximum=10,
        weapon_interest=110, armor_interest=90, thrift=95, freedom_age=35,
        retirement_chance=60
    ),
    "balanced": _profile(
        "balanced", ("agility", "fortitude", "dexterity", "strength", "luck")
    ),
    "duelist": _profile(
        "duelist", ("dexterity", "agility", "strength", "luck", "fortitude"),
        attack_chance=68, finisher_bonus=16, yield_health=.16, yield_chance=18,
        reactions=("parry", "riposte", "riposte", "dodge"),
        challenge_drive=68, equipment_tolerance=34, challenge_health=.55,
        challenge_tone="eager", purse_weight=65, gear_caution=55,
        training_drive=82,
        destinations=(("training", 48), ("arena_gate", 36), ("market", 12), ("gallery", 4)),
        lagging_destinations=(("training", 78), ("arena_gate", 20), ("gallery", 2)),
        wager_drive=15, weapon_interest=135, armor_interest=65, thrift=25,
        retirement_chance=40
    ),
    "tactician": _profile(
        "tactician", ("dexterity", "agility", "fortitude", "luck", "strength"),
        attack_chance=58, finisher_bonus=18, yield_health=.22, yield_chance=28,
        reactions=("parry", "riposte", "dodge", "counter"),
        challenge_drive=52, equipment_tolerance=28, challenge_health=.62,
        eager_with_advantage=True, purse_weight=90, gear_caution=90,
        recovery_threshold=.74, training_drive=78,
        destinations=(("training", 40), ("gallery", 25), ("arena_gate", 25), ("market", 10)),
        lagging_destinations=(("training", 75), ("gallery", 15), ("arena_gate", 10)),
        wager_drive=38, wager_min_advantage=8, weapon_interest=105,
        armor_interest=105, thrift=65, retirement_chance=55
    ),
    "sentinel": _profile(
        "sentinel", ("fortitude", "agility", "strength", "dexterity", "luck"),
        attack_chance=48, yield_health=.16, yield_chance=15,
        reactions=("parry", "parry", "counter", "dodge"),
        challenge_drive=42, equipment_tolerance=35, challenge_health=.58,
        purse_weight=45, gear_caution=80, recovery_threshold=.72,
        infirmary_threshold=.38, training_drive=75,
        destinations=(("training", 40), ("arena_gate", 30), ("market", 24), ("gallery", 6)),
        lagging_destinations=(("training", 74), ("market", 16), ("arena_gate", 10)),
        wager_drive=12, weapon_interest=70, armor_interest=155, thrift=45,
        retirement_chance=45
    ),
    "showman": _profile(
        "showman", ("luck", "strength", "agility", "dexterity", "fortitude"),
        attack_chance=82, finisher_bonus=14, yield_health=.14, yield_chance=12,
        reactions=("counter", "riposte", "dodge", "counter"),
        challenge_drive=78, equipment_tolerance=37, level_tolerance=4,
        challenge_health=.42, challenge_tone="eager", purse_weight=125,
        gear_caution=40, recovery_threshold=.55, infirmary_threshold=.3,
        training_drive=65,
        destinations=(("arena_gate", 48), ("training", 24), ("market", 16), ("gallery", 12)),
        lagging_destinations=(("training", 52), ("arena_gate", 43), ("gallery", 5)),
        wager_drive=45, wager_divisor=4, wager_maximum=12,
        weapon_interest=125, armor_interest=75, thrift=10, retirement_chance=30
    ),
    "survivor": _profile(
        "survivor", ("fortitude", "luck", "agility", "dexterity", "strength"),
        attack_chance=52, yield_health=.3, yield_chance=48,
        reactions=("dodge", "parry", "dodge", "counter"),
        challenge_drive=34, equipment_tolerance=23, challenge_health=.72,
        challenge_tone="reluctant", purse_weight=55, gear_caution=95,
        recovery_threshold=.82, infirmary_threshold=.5, training_drive=60,
        destinations=(("training", 28), ("market", 28), ("gallery", 28), ("arena_gate", 16)),
        lagging_destinations=(("training", 62), ("gallery", 25), ("arena_gate", 13)),
        wager_drive=48, wager_min_advantage=10, wager_divisor=6,
        weapon_interest=75, armor_interest=140, thrift=110, freedom_age=32,
        retirement_chance=82
    ),
    "aspirant": _profile(
        "aspirant", ("strength", "dexterity", "agility", "fortitude", "luck"),
        attack_chance=76, finisher_bonus=10, yield_health=.18, yield_chance=20,
        reactions=("counter", "parry", "dodge", "riposte"),
        challenge_drive=72, equipment_tolerance=33, challenge_health=.55,
        challenge_tone="eager", purse_weight=60, gear_caution=55,
        recovery_threshold=.66, training_drive=92,
        destinations=(("training", 56), ("arena_gate", 32), ("market", 9), ("gallery", 3)),
        lagging_destinations=(("training", 88), ("arena_gate", 11), ("gallery", 1)),
        wager_drive=8, weapon_interest=115, armor_interest=85, thrift=35,
        retirement_chance=35
    ),
    "gambler": _profile(
        "gambler", ("luck", "dexterity", "fortitude", "agility", "strength"),
        attack_chance=64, finisher_bonus=22, yield_health=.22, yield_chance=30,
        reactions=("dodge", "riposte", "counter", "riposte"),
        challenge_drive=48, equipment_tolerance=27, challenge_health=.58,
        eager_with_advantage=True, purse_weight=165, gear_caution=82,
        recovery_threshold=.68, training_drive=48,
        destinations=(("gallery", 42), ("market", 25), ("arena_gate", 23), ("training", 10)),
        lagging_destinations=(("gallery", 40), ("training", 40), ("arena_gate", 20)),
        wager_drive=88, wager_min_advantage=4, wager_divisor=3,
        wager_maximum=15, weapon_interest=95, armor_interest=80, thrift=70,
        freedom_age=38, retirement_chance=58
    ),
    "stoic": _profile(
        "stoic", ("fortitude", "strength", "dexterity", "agility", "luck"),
        attack_chance=66, yield_health=.1, yield_chance=10,
        reactions=("parry", "counter", "counter", "dodge"),
        challenge_drive=46, equipment_tolerance=36, challenge_health=.38,
        purse_weight=35, gear_caution=50, recovery_threshold=.58,
        infirmary_threshold=.3, training_drive=80,
        destinations=(("training", 44), ("arena_gate", 30), ("market", 18), ("gallery", 8)),
        lagging_destinations=(("training", 76), ("arena_gate", 22), ("gallery", 2)),
        wager_drive=10, weapon_interest=95, armor_interest=110, thrift=60,
        retirement_chance=28
    )
}

PERSONALITY_KEYS = tuple(PROFILES)


def personality_profile(key: str) -> PersonalityProfile:
    """Return a profile, safely treating unknown legacy values as balanced."""
    return PROFILES.get(key, PROFILES["balanced"])


def weighted_destination(
    destinations: tuple[tuple[str, int], ...],
    roll: int
) -> str:
    """Resolve a 1-100 roll against readable destination weights."""
    cursor = 0
    for destination, weight in destinations:
        cursor += weight
        if roll <= cursor:
            return destination
    return destinations[-1][0]

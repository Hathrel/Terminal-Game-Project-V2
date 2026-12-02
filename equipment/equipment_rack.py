"""Define the game's predefined armor and weapon items."""

from .armor import *
from .materials import Material
from .weapons import *

# ---Armor---

def create_debug_helmet(material: Material) -> Helmet:
    """Create a debug helmet from the supplied material."""
    return Helmet("Debug Helmet", material)

def create_debug_shoulders(material: Material) -> Shoulders:
    """Create debug shoulder armor from the supplied material."""
    return Shoulders("Debug Pauldrons", material)

def create_debug_chest(material: Material) -> Chest:
    """Create debug chest armor from the supplied material."""
    return Chest("Debug Chest", material)

def create_debug_hands(material: Material) -> Hands:
    """Create debug hand armor from the supplied material."""
    return Hands("Debug Gloves", material)

def create_debug_legs(material: Material) -> Legs:
    """Create debug leg armor from the supplied material."""
    return Legs("Debug Cuisses", material)

def create_debug_feet(material: Material) -> Feet:
    """Create debug foot armor from the supplied material."""
    return Feet("Debug Greaves", material)

def create_debug_shield(material: Material) -> ShieldArm:
    """Create a debug shield from the supplied material."""
    return ShieldArm("Debug Shield", material)

# ---Weapons---

def create_debug_knife(material: Material) -> Knife:
    """Create a debug knife from the supplied material."""
    return Knife("Debug Knife", material)

def create_debug_longsword(material: Material) -> OneHandedSword:
    """Create a debug one-handed sword from the supplied material."""
    return OneHandedSword("Debug Longsword", material)

def create_debug_greatsword(material: Material) -> TwoHandedSword:
    """Create a debug two-handed sword from the supplied material."""
    return TwoHandedSword("Debug Greatsword", material)

def create_debug_mace(material: Material) -> OneHandedMace:
    """Create a debug one-handed mace from the supplied material."""
    return OneHandedMace("Debug Mace", material)

def create_debug_warhammer(material: Material) -> TwoHandedMace:
    """Create a debug two-handed mace from the supplied material."""
    return TwoHandedMace("Debug Warhammer", material)

def create_debug_spear(material: Material) -> Spear:
    """Create a debug spear from the supplied material."""
    return Spear("Debug Spear", material)

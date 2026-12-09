"""Choose combat actions for autonomous gladiators."""

from random import choice, randint

from entities import Human
from equipment.weapons import Fists
from personalities import personality_profile
from .actions import CombatAction, CombatChoice, DefenseReaction, Personality

class NPCController:
    """Choose imperfect actions according to a personality bias."""

    def __init__(self, personality: Personality = Personality.BALANCED):
        self.personality = personality

    def choose_action(self, fighter: Human, opponent: Human) -> CombatAction:
        """Choose an action from health, matchup, and personality."""
        profile = personality_profile(self.personality.name.lower())
        health_percent = fighter.current_health / fighter.max_health
        roll = randint(1, 100)

        opponent_percent = opponent.current_health / opponent.max_health
        # Armor changes the risk calculation without changing the underlying
        # combat values. A lightly protected fighter knows that a finishing
        # blow is more likely to cross the lethal overkill band; a well-armored
        # fighter can afford to hold the line a little longer.
        protection = fighter.armor / max(fighter.max_health, 1)
        risk_adjustment = .08 if fighter.armor <= 0 else -.04 if protection >= .12 else 0
        if isinstance(opponent.inventory.main_weapon, Fists):
            # An unarmed opponent presents a much lower immediate death risk;
            # do not let cautious personalities surrender a fistfight early.
            risk_adjustment -= .08
        yield_health = min(.7, max(.05, profile.yield_health + risk_adjustment))
        yield_chance = max(0, profile.yield_chance - (20 if isinstance(opponent.inventory.main_weapon, Fists) else 0))
        if (
            health_percent <= yield_health
            and opponent_percent > health_percent
            and roll <= yield_chance
        ):
            return CombatAction.YIELD
        if fighter.disarmed_weapon_id is not None:
            return CombatAction.DEFEND
        attack_chance = profile.attack_chance
        # A fighter who recognizes a riposte specialist knows that an ordinary
        # attack can cost two turns: the weapon is disarmed, retrieved, then
        # re-equipped from a defensive posture. Temperaments weigh that risk.
        opponent_profile = personality_profile(opponent.personality)
        riposte_risk = opponent_profile.reactions.count("riposte")
        if (
            not isinstance(fighter.inventory.main_weapon, Fists)
            and riposte_risk
            and profile.key in {"opportunistic", "tactician", "survivor", "balanced"}
        ):
            attack_chance -= 7 * riposte_risk
        if opponent_percent < .35:
            attack_chance = min(98, attack_chance + profile.finisher_bonus)
        return CombatAction.ATTACK if roll <= attack_chance else CombatAction.DEFEND

    def choose_turn(self, fighter: Human, opponent: Human) -> CombatChoice:
        """Choose a primary action and, when defending, a visible reaction."""
        action = self.choose_action(fighter, opponent)
        if action != CombatAction.DEFEND:
            return CombatChoice(action)
        return CombatChoice(action, self.choose_reaction(fighter, opponent))

    def choose_reaction(self, fighter: Human, opponent: Human) -> DefenseReaction:
        """Choose a defensive reaction which fits temperament and equipment."""
        armed = not isinstance(fighter.inventory.main_weapon, Fists)
        profile = personality_profile(self.personality.name.lower())
        reaction_by_name = {
            "parry": DefenseReaction.PARRY,
            "dodge": DefenseReaction.DODGE,
            "riposte": DefenseReaction.RIPOSTE,
            "counter": DefenseReaction.COUNTER
        }
        reactions = [
            reaction_by_name[name] for name in profile.reactions
            if armed or name not in ("parry", "riposte")
        ]
        if not reactions:
            reactions = [DefenseReaction.DODGE, DefenseReaction.COUNTER]
        if fighter.disarmed_weapon_id is not None:
            alternatives = [
                item for item in fighter.inventory.inventory.values()
                if not isinstance(item, Fists)
                and getattr(item, "two_handed", False) is False
                and not getattr(item, "broken", False)
            ]
            # If another usable weapon is available, switching directly avoids
            # spending two defensive turns recovering the disarmed one.
            reactions.insert(
                0,
                DefenseReaction.SWITCH_WEAPON if alternatives
                and randint(1, 100) <= 55 else DefenseReaction.RECOVER_WEAPON
            )
        return choice(reactions)

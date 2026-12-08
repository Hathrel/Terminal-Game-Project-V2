"""Choose combat actions for autonomous gladiators."""

from random import choice, randint

from entities import Human
from equipment.weapons import Fists
from .actions import CombatAction, CombatChoice, DefenseReaction, Personality

class NPCController:
    """Choose imperfect actions according to a personality bias."""

    def __init__(self, personality: Personality = Personality.BALANCED):
        self.personality = personality

    def choose_action(self, fighter: Human, opponent: Human) -> CombatAction:
        """Choose an action from health, matchup, and personality."""
        health_percent = fighter.current_health / fighter.max_health
        roll = randint(1, 100)

        if self.personality == Personality.BERSERKER:
            if health_percent <= 0.12 and roll <= 8:
                return CombatAction.YIELD
            if fighter.disarmed_weapon_id is not None:
                return CombatAction.RECOVER_WEAPON
            return CombatAction.ATTACK if roll <= 88 else CombatAction.DEFEND

        if self.personality == Personality.COWARDLY:
            if health_percent <= 0.35 and roll <= 55:
                return CombatAction.YIELD
            if fighter.disarmed_weapon_id is not None:
                return CombatAction.RECOVER_WEAPON
            return CombatAction.DEFEND if roll <= 58 else CombatAction.ATTACK

        if self.personality == Personality.OPPORTUNISTIC:
            opponent_percent = opponent.current_health / opponent.max_health
            if health_percent <= 0.2 and opponent_percent > health_percent and roll <= 35:
                return CombatAction.YIELD
            if fighter.disarmed_weapon_id is not None:
                return CombatAction.RECOVER_WEAPON
            if opponent_percent < 0.35:
                return CombatAction.ATTACK
            return CombatAction.DEFEND if roll <= 30 else CombatAction.ATTACK

        if health_percent <= 0.18 and roll <= 25:
            return CombatAction.YIELD
        if fighter.disarmed_weapon_id is not None:
            return CombatAction.RECOVER_WEAPON
        return CombatAction.DEFEND if roll <= 25 else CombatAction.ATTACK

    def choose_turn(self, fighter: Human, opponent: Human) -> CombatChoice:
        """Choose a primary action and, when defending, a visible reaction."""
        action = self.choose_action(fighter, opponent)
        if action != CombatAction.DEFEND:
            return CombatChoice(action)
        return CombatChoice(action, self.choose_reaction(fighter, opponent))

    def choose_reaction(self, fighter: Human, opponent: Human) -> DefenseReaction:
        """Choose a defensive reaction which fits temperament and equipment."""
        armed = not isinstance(fighter.inventory.main_weapon, Fists)
        if self.personality == Personality.BERSERKER:
            reactions = [DefenseReaction.COUNTER, DefenseReaction.COUNTER, DefenseReaction.DODGE]
            if armed:
                reactions.append(DefenseReaction.RIPOSTE)
        elif self.personality == Personality.COWARDLY:
            reactions = [DefenseReaction.DODGE, DefenseReaction.DODGE, DefenseReaction.COUNTER]
            if armed:
                reactions.extend((DefenseReaction.PARRY, DefenseReaction.PARRY))
        elif self.personality == Personality.OPPORTUNISTIC:
            reactions = [DefenseReaction.DODGE, DefenseReaction.COUNTER]
            if armed:
                reactions.extend((DefenseReaction.RIPOSTE, DefenseReaction.RIPOSTE))
        else:
            reactions = [DefenseReaction.DODGE, DefenseReaction.COUNTER]
            if armed:
                reactions.extend((DefenseReaction.PARRY, DefenseReaction.RIPOSTE))
        return choice(reactions)

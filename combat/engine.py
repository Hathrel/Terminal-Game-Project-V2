"""Resolve combat rounds with the same mechanics for every gladiator."""

from __future__ import annotations

import random
import logging
from collections.abc import Callable

from dialogue import WeaponContext
from entities import Blunt, Human, Weapon
from equipment.armor import Helmet
from equipment.weapons import Fists
from utils import WeaponSlot
from .actions import CombatAction, CombatChoice, DefenseReaction
from .results import ActionEvent, AttackEvent, CombatResult

ActionChooser = Callable[[Human, Human], CombatAction | CombatChoice]
RoundObserver = Callable[[list[ActionEvent | AttackEvent]], None]

DEFEND_TARGET_BONUS = 3
DODGE_BONUS = 10
BASE_DODGE_CAP = 35
DEFENDING_DODGE_CAP = 45
PARRY_CAP = 45
RIPOSTE_CAP = 35
NORMAL_ATTACK_DIE = 30
COUNTER_ATTACK_DIE = 15
LOG = logging.getLogger("gladiator.combat")


class CombatEngine:
    """Coordinate actions, defensive reactions, and equipment for one bout."""

    def __init__(self, first: Human, second: Human, seed: int | None = None):
        if first is second:
            raise ValueError("A gladiator cannot fight itself.")
        if not first.conscious_alive or not second.conscious_alive:
            raise ValueError("Both gladiators must be conscious and alive.")

        self.first = first
        self.second = second
        self.seed = seed if seed is not None else random.randrange(1, 2 ** 31)
        self.round_number = 0
        self.events: list[AttackEvent] = []
        self.actions: list[ActionEvent] = []
        self.result: CombatResult | None = None
        self._reactions: dict[Human, DefenseReaction] = {}
        self._countered_this_round: set[Human] = set()
        random.seed(self.seed)

        self.first.restore_for_fight()
        self.second.restore_for_fight()
        LOG.info(
            "Bout initialized first=%s second=%s seed=%s",
            first.name, second.name, self.seed
        )

    @property
    def complete(self) -> bool:
        return self.result is not None

    def resolve_round(
        self,
        first_choice: CombatAction | CombatChoice,
        second_choice: CombatAction | CombatChoice
    ) -> list[AttackEvent]:
        """Resolve one round and return the attacks produced by it."""
        if self.complete:
            raise RuntimeError("This bout is already complete.")

        first_choice = self._normalize_choice(first_choice)
        second_choice = self._normalize_choice(second_choice)
        self.round_number += 1
        LOG.debug(
            "Round %s choices %s=%s/%s %s=%s/%s",
            self.round_number,
            self.first.name,
            first_choice.action.name,
            first_choice.reaction.name if first_choice.reaction else "none",
            self.second.name,
            second_choice.action.name,
            second_choice.reaction.name if second_choice.reaction else "none"
        )
        event_start = len(self.events)
        self._countered_this_round.clear()
        self._reactions = {
            fighter: choice.reaction
            for fighter, choice in ((self.first, first_choice), (self.second, second_choice))
            if choice.action == CombatAction.DEFEND and choice.reaction is not None
        }
        self.actions.extend((
            ActionEvent(self.round_number, self.first, first_choice.action, first_choice.reaction),
            ActionEvent(self.round_number, self.second, second_choice.action, second_choice.reaction)
        ))

        self.first.is_defending = first_choice.action == CombatAction.DEFEND
        self.second.is_defending = second_choice.action == CombatAction.DEFEND

        if first_choice.action == CombatAction.YIELD:
            self._finish(self.second, self.first, "yield")
            return []
        if second_choice.action == CombatAction.YIELD:
            self._finish(self.first, self.second, "yield")
            return []

        turns = [
            (self.first, self.second, first_choice.action),
            (self.second, self.first, second_choice.action)
        ]
        turns.sort(
            key=lambda turn: (
                turn[0].stats.agility
                + turn[0].physical_age_modifier
                + random.randint(1, 6)
            ),
            reverse=True
        )

        for attacker, defender, action in turns:
            if self.complete or not attacker.conscious_alive:
                continue
            if action == CombatAction.ATTACK:
                self._attack(attacker, defender)
                if not self.complete and attacker.stats.second_attack_roll:
                    self._attack(attacker, defender)
            elif action == CombatAction.RECOVER_WEAPON:
                weapon_name = self._recover_weapon(attacker)
                if weapon_name:
                    next(
                        event for event in reversed(self.actions)
                        if event.actor is attacker and event.round_number == self.round_number
                    ).weapon_name = weapon_name

        if not self.complete:
            self.first.recover_health(self.first.stats.fortitude_recovery)
            self.second.recover_health(self.second.stats.fortitude_recovery)

        round_events = self.events[event_start:]
        for event in round_events:
            LOG.debug(
                "Attack event round=%s attacker=%s defender=%s weapon=%s roll=%s "
                "total=%s target=%s hit=%s damage=%s defense=%s disarmed=%s "
                "knockout=%s broken=%s",
                event.round_number,
                event.attacker.name,
                event.defender.name,
                event.weapon_name,
                event.attack_roll,
                event.attack_total,
                event.defense_target,
                event.hit,
                event.damage,
                (
                    "parry" if event.parried else
                    "riposte" if event.riposted else
                    "dodge" if event.dodged else
                    "block" if event.blocked else
                    "none"
                ),
                event.disarmed_weapon or "none",
                event.knockout,
                ",".join(event.equipment_broken) or "none"
            )
        return round_events

    def run(
        self,
        first_chooser: ActionChooser,
        second_chooser: ActionChooser,
        max_rounds: int = 200,
        observer: RoundObserver | None = None
    ) -> CombatResult:
        """Run an unattended bout to completion."""
        while not self.complete and self.round_number < max_rounds:
            action_start = len(self.actions)
            events = self.resolve_round(
                first_chooser(self.first, self.second),
                second_chooser(self.second, self.first)
            )
            if observer is not None:
                observer(self.actions[action_start:] + events)

        if not self.complete:
            if self.first.current_health >= self.second.current_health:
                self._finish(self.first, self.second, "decision")
            else:
                self._finish(self.second, self.first, "decision")

        assert self.result is not None
        return self.result

    @staticmethod
    def _normalize_choice(choice: CombatAction | CombatChoice) -> CombatChoice:
        """Accept older action-only callers while giving defense a safe default."""
        if isinstance(choice, CombatChoice):
            if choice.action != CombatAction.DEFEND:
                return CombatChoice(choice.action)
            return CombatChoice(choice.action, choice.reaction or DefenseReaction.DODGE)
        if choice == CombatAction.DEFEND:
            return CombatChoice(choice, DefenseReaction.DODGE)
        return CombatChoice(choice)

    def _attack(self, attacker: Human, defender: Human, counterattack: bool = False):
        """Resolve one weapon attack and update the fight if it ends."""
        weapon = attacker.inventory.main_weapon
        if weapon.broken:
            weapon = Fists()
        attack_die = COUNTER_ATTACK_DIE if counterattack else NORMAL_ATTACK_DIE
        attack_roll = random.randint(1, attack_die)
        attack_total = (
            attack_roll
            + weapon.attack
            + attacker.stats.dexterity_mod
            + attacker.physical_age_modifier
        )
        defense_bonus = DEFEND_TARGET_BONUS if defender.is_defending else 0
        defense_target = defender.defense + defense_bonus
        hit = attack_total >= defense_target
        reaction = self._reactions.get(defender)
        event = AttackEvent(
            self.round_number,
            attacker,
            defender,
            attack_roll,
            attack_total,
            defense_target,
            hit,
            weapon_name=weapon.name,
            attack_style=(
                "unarmed" if isinstance(weapon, Fists)
                else "blunt" if isinstance(weapon, Blunt)
                else "blade"
            ),
            defense_bonus=defense_bonus,
            counterattack=counterattack,
            defense_reaction=reaction
        )
        self.events.append(event)

        if not hit:
            LOG.debug(
                "Attack round=%s attacker=%s defender=%s roll=%s total=%s target=%s miss",
                self.round_number, attacker.name, defender.name,
                attack_roll, attack_total, defense_target
            )
            self._try_counter(defender, attacker, event, counterattack)
            return

        if reaction == DefenseReaction.PARRY and self._can_turn_weapon(defender):
            event.reaction_chance = max(
                min(
                    10
                    + defender.stats.dexterity * 2
                    + defender.stats.luck
                    + defender.physical_age_modifier * 2,
                    PARRY_CAP
                ),
                0
            )
            if random.randint(1, 100) <= event.reaction_chance:
                event.parried = True
                self._try_counter(defender, attacker, event, counterattack)
                return

        if (
            reaction == DefenseReaction.RIPOSTE
            and self._can_turn_weapon(defender)
            and not isinstance(weapon, Fists)
        ):
            event.reaction_chance = max(
                min(
                    5
                    + defender.stats.dexterity
                    + defender.stats.agility
                    + defender.stats.luck
                    + defender.physical_age_modifier * 2,
                    RIPOSTE_CAP
                ),
                0
            )
            if random.randint(1, 100) <= event.reaction_chance:
                event.riposted = True
                event.disarmed_weapon = self._disarm(attacker)
                return

        dodge_bonus = DODGE_BONUS if reaction == DefenseReaction.DODGE else 0
        dodge_cap = DEFENDING_DODGE_CAP if reaction == DefenseReaction.DODGE else BASE_DODGE_CAP
        dodge_chance = min(
            max(
                defender.stats.agility * 2
                + defender.physical_age_modifier * 2
                - defender.armor
                + dodge_bonus,
                0
            ),
            dodge_cap
        )
        event.dodge_chance = dodge_chance
        if random.randint(1, 100) <= dodge_chance:
            event.dodged = True
            self._try_counter(defender, attacker, event, counterattack)
            return

        shield = defender.inventory.armor.shield_slot
        if shield is not None:
            blocking = defender.is_defending or defender.stats.instinct_block_roll
            if shield.block(blocking):
                event.blocked = True
                if shield.damage_item(1):
                    event.equipment_broken.append(shield.name)
                self._try_counter(defender, attacker, event, counterattack)
                return

        event.raw_damage = max(
            random.randint(1, max(weapon.damage, 1))
            + weapon.damage
            + attacker.stats.strength_mod
            + attacker.physical_age_modifier,
            1
        )
        event.armor_absorbed = min(defender.armor, max(event.raw_damage - 1, 0))
        event.damage = max(event.raw_damage - defender.armor, 1)
        finishing_blow = event.damage >= defender.current_health
        lethal_blow = finishing_blow and random.randint(1, 100) <= 15

        if finishing_blow and not lethal_blow:
            event.damage = max(defender.current_health - 1, 0)
            defender.take_damage(event.damage)
            defender.conscious = False
        else:
            defender.take_damage(event.damage)
        if weapon.damage_item(1):
            event.equipment_broken.append(weapon.name)

        if isinstance(weapon, Blunt) and weapon.roll_knockout(True):
            event.knockout = True
            helmet = defender.inventory.armor.head_slot
            if isinstance(helmet, Helmet) and helmet.prevent_knockout():
                event.knockout_prevented = True
                event.knockout = False
                if helmet.damage_item(1):
                    event.equipment_broken.append(helmet.name)
            else:
                defender.conscious = False

        if not defender.alive:
            self._finish(attacker, defender, "death")
        elif not defender.conscious:
            self._finish(attacker, defender, "knockout")
        LOG.debug(
            "Attack round=%s attacker=%s defender=%s roll=%s total=%s target=%s "
            "damage=%s parried=%s dodged=%s blocked=%s riposted=%s counter=%s",
            self.round_number, attacker.name, defender.name,
            attack_roll, attack_total, defense_target, event.damage,
            event.parried, event.dodged, event.blocked, event.riposted, counterattack
        )

    def _try_counter(
        self,
        defender: Human,
        attacker: Human,
        defended_event: AttackEvent,
        was_counterattack: bool
    ):
        """Answer one avoided attack with a weaker, non-chainable strike."""
        if (
            was_counterattack
            or self.complete
            or not defender.conscious_alive
            or defended_event.damage > 0
            or self._reactions.get(defender) != DefenseReaction.COUNTER
            or defender in self._countered_this_round
        ):
            return
        self._countered_this_round.add(defender)
        self._attack(defender, attacker, counterattack=True)

    @staticmethod
    def _can_turn_weapon(fighter: Human) -> bool:
        weapon = fighter.inventory.main_weapon
        return not isinstance(weapon, Fists) and not weapon.broken

    @staticmethod
    def _disarm(fighter: Human) -> str:
        weapon = fighter.inventory.main_weapon
        if isinstance(weapon, Fists):
            return ""
        result = fighter.inventory.unequip_weapon(WeaponSlot.MAIN_HAND)
        context = result.get_context(WeaponContext)
        if context is None or not context.success_status or not isinstance(context.item, Weapon):
            return ""
        fighter.disarmed_weapon_id = context.item.id
        return context.item.name

    @staticmethod
    def _recover_weapon(fighter: Human) -> str:
        if fighter.disarmed_weapon_id is None:
            return ""
        item = fighter.inventory.get_inventory(fighter.disarmed_weapon_id)
        if not isinstance(item, Weapon):
            fighter.disarmed_weapon_id = None
            return ""
        result = fighter.inventory.equip_weapon(item, WeaponSlot.MAIN_HAND)
        context = result.get_context(WeaponContext)
        if context is None or not context.success_status:
            return ""
        fighter.disarmed_weapon_id = None
        return item.name

    def _finish(self, winner: Human, loser: Human, reason: str):
        """Record a final result and clear transient stances."""
        winner.is_defending = False
        loser.is_defending = False
        self._reactions.clear()
        self.result = CombatResult(
            winner,
            loser,
            reason,
            self.round_number,
            self.seed,
            self.events.copy(),
            self.actions.copy()
        )
        LOG.info(
            "Bout completed winner=%s loser=%s reason=%s rounds=%s seed=%s",
            winner.name, loser.name, reason, self.round_number, self.seed
        )

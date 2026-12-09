"""Resolve combat rounds with the same mechanics for every gladiator."""

from __future__ import annotations

import random
import logging
from collections.abc import Callable

from dialogue import WeaponContext
from entities import Armor, Blunt, Human, Weapon
from equipment.armor import Helmet
from equipment.weapons import Dagger, Fists, Knife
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
MAX_ARMOR_ABSORPTION_PERCENT = 70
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

        for fighter, choice in ((self.first, first_choice), (self.second, second_choice)):
            if choice.action == CombatAction.DEFEND:
                if choice.reaction == DefenseReaction.RECOVER_WEAPON:
                    self._recover_weapon(fighter)
                elif choice.reaction == DefenseReaction.SWITCH_WEAPON:
                    self._switch_weapon(fighter)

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
                if not self.complete and self._should_offhand_attack(attacker):
                    self._attack(attacker, defender, offhand=True)
                if not self.complete and attacker.stats.second_attack_roll:
                    self._attack(attacker, defender)
            elif action == CombatAction.RECOVER_WEAPON:
                # Recovering retrieves a disarmed weapon; equipping it requires
                # a defensive reaction on a later turn.
                continue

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

    def _should_offhand_attack(self, fighter: Human) -> bool:
        weapon = fighter.inventory.off_hand_weapon
        if not isinstance(weapon, (Knife, Dagger)) or weapon.broken:
            return False
        chances = {
            "duelist": 75, "opportunistic": 65, "berserker": 50,
            "showman": 45, "tactician": 35, "balanced": 25,
        }
        return random.randint(1, 100) <= chances.get(fighter.personality, 20)

    def _attack(
        self,
        attacker: Human,
        defender: Human,
        counterattack: bool = False,
        offhand: bool = False,
    ):
        """Resolve one weapon attack and update the fight if it ends."""
        weapon = attacker.inventory.off_hand_weapon if offhand else attacker.inventory.main_weapon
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
                    defender.inventory.unequip_broken(shield)
                self._try_counter(defender, attacker, event, counterattack)
                return

        event.raw_damage = max(
            random.randint(1, max(weapon.damage, 1))
            + weapon.damage
            + attacker.stats.strength_mod
            + attacker.physical_age_modifier,
            1
        )
        if offhand:
            event.raw_damage = max(1, round(event.raw_damage * 0.5))
        crushing_blow = not offhand and attack_roll >= NORMAL_ATTACK_DIE - 3
        crushing_overflow = 0
        if crushing_blow:
            # Crushing force is a separate damage channel.  Worn armor's
            # remaining durability acts as a shared pool against it before
            # ordinary armor mitigation is applied to the strike itself.
            worn_for_crush = [
                item for item in defender.inventory.armor.equipped
                if isinstance(item, Armor) and not item.broken
            ]
            crushing_damage = max(1, weapon.damage // 2)
            durability_pool = sum(item.current_durability for item in worn_for_crush)
            absorbed_crushing = min(crushing_damage, durability_pool)
            crushing_overflow = crushing_damage - absorbed_crushing
            remaining = absorbed_crushing
            index = 0
            while remaining and worn_for_crush:
                piece = worn_for_crush[index % len(worn_for_crush)]
                if piece.current_durability > 0:
                    piece.damage_item(1)
                    remaining -= 1
                index += 1
            for piece in worn_for_crush:
                if piece.broken:
                    event.equipment_broken.append(piece.name)
                    defender.inventory.unequip_broken(piece)
        # Armor remains powerful, but even a complete superior suit cannot
        # reduce every lesser weapon to the same one-point scratch.
        maximum_absorption = event.raw_damage * MAX_ARMOR_ABSORPTION_PERCENT // 100
        event.armor_absorbed = min(defender.armor, maximum_absorption)
        event.damage = max(event.raw_damage - event.armor_absorbed, 1) + crushing_overflow
        remaining_health = defender.current_health - event.damage
        # A weapon kill should be possible, but not routine: in the current
        # damage curve this floor yields just under half of finishing blows as
        # deaths. Fists retain their wider survival band.
        knockout_floor = -9 if isinstance(weapon, Fists) else -5
        if remaining_health <= 2:
            if remaining_health >= knockout_floor:
                event.damage = max(defender.current_health - 1, 0)
                defender.take_damage(event.damage)
                defender.conscious = False
            else:
                defender.take_damage(event.damage)
        else:
            defender.take_damage(event.damage)
        # Weapons, like armor, should not become a repair bill simply because
        # a fight contains many exchanges.  Ordinary contact is expected;
        # only a rare crushing impact stresses the weapon's construction.
        if crushing_blow and weapon.damage_item(1):
            event.equipment_broken.append(weapon.name)
            attacker.inventory.unequip_broken(weapon)
        if crushing_blow:
            offhand_weapon = attacker.inventory.off_hand_weapon
            if isinstance(offhand_weapon, (Knife, Dagger)) and offhand_weapon.damage_item(1):
                event.equipment_broken.append(offhand_weapon.name)
                attacker.inventory.unequip_broken(offhand_weapon)


        if isinstance(weapon, Blunt) and weapon.roll_knockout(True):
            event.knockout = True
            helmet = defender.inventory.armor.head_slot
            if isinstance(helmet, Helmet) and helmet.prevent_knockout():
                event.knockout_prevented = True
                event.knockout = False
                if helmet.damage_item(1):
                    event.equipment_broken.append(helmet.name)
                    defender.inventory.unequip_broken(helmet)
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

    @staticmethod
    def _switch_weapon(fighter: Human) -> str:
        """Defensively replace the main weapon with the best carried weapon."""
        options = [
            item for item in fighter.inventory.inventory.values()
            if isinstance(item, Weapon) and not item.broken and not item.two_handed
        ]
        if not options:
            return ""
        target = max(options, key=lambda item: item.damage + item.attack * 2)
        if fighter.inventory.main_weapon is target:
            return target.name
        fighter.inventory.unequip_weapon(WeaponSlot.MAIN_HAND)
        result = fighter.inventory.equip_weapon(target, WeaponSlot.MAIN_HAND)
        context = result.get_context(WeaponContext)
        if context is None or not context.success_status:
            return ""
        fighter.disarmed_weapon_id = None
        return target.name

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

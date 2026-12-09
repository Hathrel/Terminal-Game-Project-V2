"""Turn game state and combat events into terminal-friendly world prose."""

from __future__ import annotations

from combat import ActionEvent, AttackEvent, CombatAction, CombatChoice, CombatResult, DefenseReaction
from entities import Human
from world import TimeKeeping
from world.scenes import Direction, Scene
from .hall_of_legends import records
from .activities import ActivityType, Observation, WorldActivity
from .challenges import ChallengeDecision, ChallengeResponse


class WorldNarrator:
    """Describe the world without making world objects depend on the terminal."""

    @staticmethod
    def _variant(options: tuple[str, ...], *keys) -> str:
        """Choose cosmetic prose without disturbing any simulation random rolls."""
        token = "|".join(str(key) for key in (*keys, TimeKeeping.year(), TimeKeeping.turn()))
        selector = sum((index + 1) * ord(character) for index, character in enumerate(token))
        return options[selector % len(options)]

    @classmethod
    def _reveals_character(cls, fighter: Human, context: str, chance: int = 40) -> bool:
        token = f"{fighter.id}|{context}|{TimeKeeping.year()}|{TimeKeeping.turn()}"
        selector = sum((index + 3) * ord(character) for index, character in enumerate(token))
        return selector % 100 < chance

    DIRECTION_NAMES = {
        Direction.NORTH: "north",
        Direction.SOUTH: "south",
        Direction.EAST: "east",
        Direction.WEST: "west",
        Direction.UP: "up",
        Direction.DOWN: "down"
    }

    SEASON_DETAILS = {
        "Ver": "The mild air of spring moves through every open archway.",
        "Aestas": "Summer heat gathers in the stone and makes every smell sharper.",
        "Autumnus": "A dry autumn wind carries dust through the arena passages.",
        "Hiems": "Winter cold settles in the stone, beyond the reach of the braziers."
    }

    AMBIENT_DETAILS = {
        "stable": (
            "A rat rustles beneath the pallets and goes still when someone shifts a boot.",
            "From behind a hanging blanket comes the soft rattle of dice in a wooden cup.",
            "Someone has scratched a tally of victories into the stone beside the door.",
            "The rasp of a whetstone stops for a moment, then patiently begins again."
        ),
        "arena_gate": (
            "Beyond the gate, the crowd groans at some unseen reversal on the sands.",
            "A guard tests the portcullis chain; iron links knock together above your head.",
            "A runner hurries past with a wax tablet tucked beneath one arm.",
            "Fresh rake marks lead under the gate, broken by a few dark drops in the sand."
        ),
        "sands": (
            "A torn garland lies trampled near the arena wall.",
            "Vendors cry watered wine from the highest rows of seats.",
            "A carrion bird circles once above the open arena before drifting away.",
            "The officials confer beneath a square of shade at the arena wall."
        ),
        "market": (
            "A hammer rings three times from a nearby smithy, each blow sharper than the last.",
            "Two merchants argue over a set of scales while pretending not to watch you.",
            "A slave brushes bronze filings from the counter with a scrap of wool.",
            "Somewhere under the awnings, a caged songbird competes with the market noise."
        ),
        "training": (
            "A wooden sword turns end over end where someone abandoned it in the dust.",
            "An instructor's count carries over the wall from another yard.",
            "Flies gather around a dark stain beneath the practice post.",
            "A frayed target rope creaks whenever the wind reaches the yard."
        ),
        "infirmary": (
            "A bronze bowl rings softly as an attendant lays down a pair of forceps.",
            "Someone sleeping behind a linen curtain mutters a name you do not know.",
            "Water spits into a brazier, briefly sharpening the smell of herbs.",
            "A healer passes with red hands and an expression that discourages questions."
        ),
        "gallery": (
            "A bookmaker whispers changing odds to a knot of anxious gamblers.",
            "Crushed flower petals cling to the steps beneath your sandals.",
            "A child leans too far over the rail until an elder pulls them back.",
            "A chant begins in one section of the stands and fails to catch in the next."
        )
    }

    @classmethod
    def opening(cls, game, returning: bool = False) -> str:
        """Introduce a new career or restore the player's place in an old one."""
        date = f"Year {TimeKeeping.year()}, {TimeKeeping.season()}, turn {TimeKeeping.turn()}"
        if returning:
            return cls._variant((
                f"{date}. The arena has not forgotten you, {game.player.name}. Lamps still burn "
                "beneath the stands, wagers still change hands, and somewhere beyond the stone a crowd calls for blood.",
                f"{date}. You return to the passages beneath the arena. The same oil lamps smoke "
                f"against the same stone, but the wagers whispered around {game.player.name} have changed.",
                f"{date}. The ledger opens again at {game.player.name}. Beyond the clerk's room, "
                "steel scrapes on stone and the day's first crowd gathers overhead."
            ), game.player.id, "returning opening")
        return cls._variant((
            f"{date}. Iron hinges shriek, and a guard ushers you beneath the arena's towering "
            "stands. Behind lies the life you had. Ahead are the stable, the sacred sands, and "
            "one hard promise: survive long enough to earn freedom.",
            f"{date}. A leather token closes around your wrist, marking you as property of the "
            "arena. A guard leads you under the stands toward lamplight, armed strangers, and the distant crowd.",
            f"{date}. The outer gate closes behind you with the weight of a verdict. Beneath the "
            "arena, the air smells of lamp smoke and old blood. Freedom now lies somewhere beyond survival.",
            f"{date}. Your name enters the arena ledger before you do. Then a guard gestures you "
            "through the iron door, into the stone passages where fighters wait for the sacred sands."
        ), game.player.id, "new opening")

    @classmethod
    def room(cls, game, scene: Scene) -> str:
        """Describe one room, its people, atmosphere, and reachable neighbors."""
        paragraphs = [scene.description or "Bare walls enclose this quiet part of the arena."]
        if scene is game.rooms.get("hall"):
            legends = records()
            if legends:
                inscriptions = []
                for entry in legends:
                    base = f"{entry['name']}, age {entry.get('age', '?')}, {entry.get('wins', 0)}-{entry.get('losses', 0)}"
                    if entry.get("outcome") == "died":
                        inscriptions.append(f"{base}, died {entry.get('date', 'date unrecorded')}; killed by {entry.get('killed_by', 'unknown')}")
                    else:
                        inscriptions.append(f"{base}, {entry.get('outcome', 'career concluded')} {entry.get('date', 'date unrecorded')}")
                paragraphs.append("The bronze record lists: " + "; ".join(inscriptions) + ".")
            else:
                paragraphs.append("The bronze plaques are unmarked. No champion has yet earned a place here.")

        season_detail = cls.SEASON_DETAILS.get(str(TimeKeeping.season()))
        if season_detail is not None and scene in (
            game.rooms["training"], game.rooms["sands"], game.rooms["gallery"]
        ):
            paragraphs.append(season_detail)

        ambient_detail = cls._ambient_detail(game, scene)
        if ambient_detail:
            paragraphs.append(ambient_detail)

        others = [occupant for occupant in scene.occupants if occupant is not game.player]
        if others:
            labels = []
            for occupant in others:
                if isinstance(occupant, Human) and occupant in game.opponents:
                    labels.append(f"[{game.opponents.index(occupant) + 1}] {occupant.name}")
                else:
                    labels.append(occupant.name)
            names = cls._join_names(labels)
            paragraphs.append(f"You see {names} here with you.")
            fighters = [occupant for occupant in others if isinstance(occupant, Human)]
            if fighters:
                paragraphs.append(cls._fighter_presence(fighters[0], scene, game))
        else:
            paragraphs.append("No other gladiators are close enough to speak with.")

        exits = []
        for direction in Direction:
            destination = scene.get_exit(direction)
            if destination is not None:
                exits.append(f"{cls.DIRECTION_NAMES[direction]} to {destination.name}")
        if exits:
            paragraphs.append("From here, passages lead " + cls._join_names(exits) + ".")
        else:
            paragraphs.append("There is no visible way onward.")

        hint = cls._room_hint(game, scene)
        if hint:
            paragraphs.append(hint)
        return "\n\n".join(paragraphs)

    @classmethod
    def combat_opening(cls, player: Human, opponent: Human) -> str:
        """Set the physical scene immediately before a bout begins."""
        player_weapon = player.inventory.main_weapon.name.lower()
        opponent_weapon = opponent.inventory.main_weapon.name.lower()
        openings = (
            (
                "The portcullis climbs. Sunlight floods the passage, carrying the smell of hot "
                f"sand and a wall of human noise. {opponent.name} enters opposite you with "
                f"{opponent_weapon} ready. You close your hand around your {player_weapon} and "
                "step onto the marked sand between you."
            ),
            (
                "A horn sounds once, low enough to feel in your ribs. The gate drags upward and "
                f"the crowd finds your name. Across the glare, {opponent.name} rolls a shoulder "
                f"and brings up a {opponent_weapon}. Your {player_weapon} feels suddenly very "
                "real in your hand."
            ),
            (
                "The holding passage smells of iron and old fear. Then the bars rise, and noise "
                f"pours in. {opponent.name} is already waiting beneath the white sun, drawing "
                f"idle lines in the sand with a {opponent_weapon}. You enter with your "
                f"{player_weapon} held low."
            ),
            (
                "Your sandals leave the cool stone and sink into arena sand. A chant moves "
                f"through the stands, too large to belong to any one voice. {opponent.name} "
                f"salutes with a {opponent_weapon}; you answer by raising your {player_weapon}."
            )
        )
        return cls._variant(openings, player.id, opponent.id, "combat opening")

    @staticmethod
    def round_status(fighter: Human, opponent: Human, round_number: int) -> str:
        """Describe both fighters' visible condition before the player acts."""
        moments = (
            f"You circle {opponent.name}, each of you searching for the first mistake.",
            "Sand whispers under your feet as you reset your stance.",
            "The crowd swells and recedes beyond the hard sound of your own breathing.",
            f"{opponent.name} shifts their weight, weapon following your chest.",
            "Somewhere in the upper seats a cup shatters; neither fighter looks away.",
            "Sweat stings your eyes. The trampled sand between you is no longer clean."
        )
        moment = moments[(round_number - 1) % len(moments)]
        return (
            f"{moment} {WorldNarrator._condition(fighter, True)} "
            f"{WorldNarrator._condition(opponent, False)}"
        )

    @staticmethod
    def chosen_action(action: CombatAction | CombatChoice, round_number: int) -> str:
        """Describe a visible player commitment before the round resolves."""
        reaction = action.reaction if isinstance(action, CombatChoice) else None
        action = action.action if isinstance(action, CombatChoice) else action
        if action == CombatAction.DEFEND:
            descriptions = {
                DefenseReaction.PARRY: (
                    "You shorten your stance and angle your weapon to turn the next blow.",
                    "You bring your weapon close, prepared to catch steel and guide it past.",
                    "Your guard narrows. The next committed strike will meet an angled blade."
                ),
                DefenseReaction.DODGE: (
                    "You rise onto the balls of your feet, ready to leave the line of attack.",
                    "You loosen your knees and give yourself room to slip the next blow.",
                    "Rather than meet force with force, you prepare to make the attack miss entirely."
                ),
                DefenseReaction.RIPOSTE: (
                    "You watch the weapon hand and prepare to catch, bind, and wrench it empty.",
                    "Your attention fixes on the weapon hand, wrist, and hilt. If the strike comes, you mean to strip it away.",
                    "You set a trap for the weapon hand, ready to bind the attacking blade and tear it from its owner."
                ),
                DefenseReaction.COUNTER: (
                    "You offer a narrow opening and coil yourself to answer the first miss.",
                    "You invite the attack, keeping your own weapon ready for a quick answer.",
                    "Your guard opens by a finger's width. Behind it, a counterstroke waits."
                )
            }
            options = descriptions.get(reaction, ("You settle behind your guard and wait for the attack.",))
            return WorldNarrator._variant(options, round_number, reaction, "player defense")
        elif action == CombatAction.RECOVER_WEAPON:
            return WorldNarrator._variant((
                "You measure the distance to your fallen weapon and prepare to snatch it from the sand.",
                "Your weapon lies in the churned sand. You wait for the instant needed to reclaim it.",
                "Empty-handed, you shift toward the fallen weapon and prepare to dive for it."
            ), round_number, "player weapon recovery")
        elif action == CombatAction.YIELD:
            descriptions = (
                "You lower your weapon and raise an empty hand.",
                "You step out of measure, cast down your weapon, and call your surrender.",
                "You have had enough. You open your hand and appeal to the official."
            )
        else:
            return ""
        return descriptions[(round_number - 1) % len(descriptions)]

    @staticmethod
    def combat_action(event: ActionEvent) -> str:
        """Describe a combatant's visible non-attack commitment."""
        if event.action == CombatAction.DEFEND:
            descriptions = {
                DefenseReaction.PARRY: (
                    f"{event.actor.name} angles their weapon across the body, ready to turn a blow aside.",
                    f"{event.actor.name} closes their guard and presents a sloping blade to the next attack.",
                    f"{event.actor.name} watches the opposing weapon and prepares to meet it edge to edge."
                ),
                DefenseReaction.DODGE: (
                    f"{event.actor.name} lightens their stance and watches for a path out of danger.",
                    f"{event.actor.name} gives up ground, leaving space for a sudden evasive step.",
                    f"{event.actor.name} stays loose and mobile, prepared to vanish from the line of attack."
                ),
                DefenseReaction.RIPOSTE: (
                    f"{event.actor.name} gives ground with their weapon poised to bind and strip the attacker's hand.",
                    f"{event.actor.name} tracks the weapon wrist, waiting to turn an attack into a disarm.",
                    f"{event.actor.name} shapes a narrow trap with their guard, inviting the opposing blade into it."
                ),
                DefenseReaction.COUNTER: (
                    f"{event.actor.name} leaves a tempting opening and waits to answer the commitment.",
                    f"{event.actor.name} holds a strike in reserve, ready to return whatever comes.",
                    f"{event.actor.name} offers just enough target to draw an attack and waits behind it."
                )
            }
            options = descriptions.get(event.reaction, (f"{event.actor.name} settles behind a careful guard.",))
            return WorldNarrator._variant(options, event.actor.id, event.round_number, event.reaction, "npc defense")
        if event.action == CombatAction.RECOVER_WEAPON:
            if event.weapon_name:
                return WorldNarrator._variant((
                    f"{event.actor.name} darts low and snatches {event.weapon_name} from the sand, spending the opening to rearm.",
                    f"{event.actor.name} dives through the churned sand, closes a hand around {event.weapon_name}, and rises armed again.",
                    f"Giving up the initiative, {event.actor.name} retrieves {event.weapon_name} and brings it back on guard."
                ), event.actor.id, event.round_number, "recovered weapon")
            return WorldNarrator._variant((
                f"{event.actor.name} scrabbles through the sand but fails to recover their weapon.",
                f"{event.actor.name} reaches for the fallen weapon and comes up with only sand.",
                f"A desperate lunge leaves {event.actor.name} empty-handed and out of position."
            ), event.actor.id, event.round_number, "failed weapon recovery")
        return ""

    @staticmethod
    def attack(event: AttackEvent) -> list[str]:
        """Describe one resolved attack while preserving useful mechanical numbers."""
        attacker = event.attacker.name
        defender = event.defender.name
        lines: list[str] = []
        detail = event.round_number + event.attack_roll + event.damage
        weapon = event.weapon_name.lower()

        failed_reactions = {
            DefenseReaction.PARRY: (
                f"{defender} moves to parry, but {attacker}'s weapon slips past the turning blade.",
                f"{defender} catches the attack too late to guide it away.",
                f"The weapons meet, but {defender} cannot force the strike off line."
            ),
            DefenseReaction.DODGE: (
                f"{defender} tries to leave the line, but {attacker} follows the movement.",
                f"{defender}'s first step is quick; the second catches in the churned sand.",
                f"{attacker} reads the dodge and closes the angle before {defender} can escape."
            ),
            DefenseReaction.RIPOSTE: (
                f"{defender} reaches for the weapon bind, but {attacker} tears the strike free.",
                f"The disarming turn never closes; {attacker}'s weapon drives through the attempted bind.",
                f"{defender} tries to catch wrist and weapon together. {attacker} is already past the trap."
            ),
            DefenseReaction.COUNTER: (
                f"{defender}'s promised counter never comes; the offered opening was taken too cleanly.",
                f"{defender} coils to answer, but {attacker}'s blow arrives first.",
                f"The counterstroke dies in {defender}'s guard as {attacker} breaks through."
            )
        }
        reaction_succeeded = event.parried or event.dodged or event.riposted
        if event.damage > 0 and event.defense_reaction is not None and not reaction_succeeded:
            failures = failed_reactions[event.defense_reaction]
            lines.append(failures[detail % len(failures)])

        if event.counterattack:
            lines.append(
                f"{attacker} springs the waiting counter, but the hurried return is less accurate than a committed attack."
            )

        if not event.hit:
            if event.attack_roll == 1:
                descriptions = (
                    f"{attacker}'s footing gives way at the worst moment, turning the attack into an awkward stumble.",
                    f"{attacker} commits too much. The {weapon} drags wide while {defender} watches in disbelief."
                )
            elif event.attack_total + 5 < event.defense_target:
                descriptions = (
                    f"{attacker} lunges too soon; {defender} is already beyond the weapon's reach.",
                    f"{attacker}'s blow carves a useless furrow through the sand beside {defender}.",
                    f"{defender} gives a single step, and {attacker}'s attack spends itself on empty air.",
                    f"{attacker} swings hard enough to kill, but nowhere near {defender}."
                )
            else:
                descriptions = (
                    f"{attacker}'s {weapon} passes close enough to stir {defender}'s hair.",
                    f"{defender} jerks back as {attacker}'s {weapon} whistles past their throat.",
                    f"{attacker} nearly finds flesh, grazing only a strap as {defender} recoils.",
                    f"A breath separates {defender} from {attacker}'s flashing {weapon}."
                )
            lines.append(descriptions[detail % len(descriptions)])
        elif event.riposted:
            lines.append(
                f"{defender} binds the attack, twists hard at {attacker}'s wrist, and sends "
                f"{event.disarmed_weapon or weapon} tumbling into the sand. {attacker} is left empty-handed."
            )
        elif event.parried:
            lines.append(
                f"Steel meets steel as {defender} catches the attack and turns it safely past their body."
            )
        elif event.dodged:
            descriptions = (
                f"{attacker} finds the opening, but {defender} twists aside at the last instant.",
                f"{defender} folds beneath the strike and comes up just outside {attacker}'s reach.",
                f"For an instant {attacker} has the angle; {defender}'s quick feet steal it away.",
                f"{defender} sways aside, and {attacker}'s weapon hisses through the space they left.",
                f"{attacker} drives forward. {defender} pivots away in a spray of pale sand."
            )
            lines.append(descriptions[detail % len(descriptions)])
        elif event.blocked:
            descriptions = (
                f"The strike lands with a hard crack against {defender}'s raised shield.",
                f"{defender} catches the blow squarely; the shield rings like a struck bell.",
                f"{attacker}'s {weapon} bites the shield rim and skids away in a shower of sparks and fragments.",
                f"{defender} turns the shield at the last moment, sending {attacker}'s strike wide.",
                f"A brutal impact drives {defender} back half a step, but the shield holds."
            )
            lines.append(descriptions[detail % len(descriptions)])
        else:
            if event.attack_style == "unarmed":
                descriptions = (
                    f"{attacker} snaps a fist into {defender}",
                    f"{attacker} steps close and drives a short punch into {defender}",
                    f"{defender}'s guard slips, and {attacker}'s knuckles find the opening",
                    f"{attacker} catches {defender} with a bare-handed strike"
                )
            elif event.attack_style == "blunt":
                descriptions = (
                    f"{attacker}'s {weapon} glances hard from {defender}",
                    f"The head of {attacker}'s {weapon} thuds into {defender}",
                    f"{attacker} swings the {weapon} through the guard and into {defender}",
                    f"{defender} cannot turn aside the crushing arc of {attacker}'s {weapon}"
                )
            elif event.damage < 5:
                descriptions = (
                    f"{attacker} opens a thin red line across {defender}'s skin",
                    f"{attacker}'s {weapon} nicks {defender} before slipping free",
                    f"{defender} turns most of the blow, but not all of it",
                    f"{attacker} clips {defender} with a quick, stinging strike"
                )
            elif event.damage < 10:
                descriptions = (
                    f"{attacker} drives a clean strike into {defender}",
                    f"{attacker}'s {weapon} lands with a wet, ugly sound against {defender}",
                    f"{defender} is a fraction too slow; {attacker}'s blow finds flesh",
                    f"{attacker} steps inside the guard and cuts {defender} hard"
                )
            else:
                descriptions = (
                    f"{attacker} crashes through the guard and hammers {defender}",
                    f"The full weight of {attacker}'s attack slams into {defender}",
                    f"{attacker} lands a savage blow that nearly takes {defender} off their feet",
                    f"{defender}'s guard breaks open, and {attacker} strikes with sickening force"
                )
            line = descriptions[detail % len(descriptions)] + f" for {event.damage} damage"
            if event.armor_absorbed:
                line += f" after armor turns aside {event.armor_absorbed}"
                if event.attack_roll >= 27:
                    line += "; the impact caves into the protection with a crushing force"
            if event.attack_roll == 30:
                line = "With perfect timing, " + line
            lines.append(line + ".")
            if event.damage >= 10 and not event.knockout and detail % 3 == 0:
                reactions = (
                    "The nearest spectators surge to their feet.",
                    "A hungry roar rolls down from the stone tiers.",
                    "The crowd answers the impact with one enormous voice."
                )
                lines.append(reactions[detail % len(reactions)])
            if event.knockout_prevented:
                saves = (
                    f"{defender}'s knees buckle, but the helmet takes the blow and keeps them upright.",
                    f"The helmet dents under the impact. {defender} staggers, blinks, and somehow remains standing.",
                    f"{defender}'s head snaps sideways; metal and padding absorb what would have ended the bout."
                )
                lines.append(saves[detail % len(saves)])
            elif event.knockout:
                knockouts = (
                    f"{defender} goes limp and falls heavily into the sand.",
                    f"The strength vanishes from {defender}'s legs. They collapse without breaking the fall.",
                    f"{defender}'s eyes lose focus; one slow turn carries them face-first into the sand."
                )
                lines.append(knockouts[detail % len(knockouts)])

        for item_name in event.equipment_broken:
            breaks = (
                f"With a sharp snap, {item_name} breaks and is cast aside as useless.",
                f"{item_name} gives way at last; what remains is pulled clear of the fight.",
                f"A dry crack cuts through the crowd: {item_name} has broken and leaves its slot."
            )
            lines.append(breaks[(detail + len(item_name)) % len(breaks)])
        return lines

    @staticmethod
    def combat_ending(result: CombatResult) -> str:
        """Describe how the arena receives a completed result."""
        if result.reason == "death":
            outcomes = (
                f"{result.loser.name} is dead—the killing blow belongs to {result.winner.name}. For one breath the arena falls quiet; then the stands erupt.",
                f"Blood darkens the sand beneath {result.loser.name}; {result.winner.name} has killed them. The official lifts the victor's arm.",
                f"The attendants stop at the gate. {result.loser.name} has been killed, and {result.winner.name} alone leaves the sands alive."
            )
        elif result.reason == "knockout":
            outcomes = (
                f"{result.loser.name} lies senseless on the sand. The official raises {result.winner.name}'s arm as attendants hurry through the gate.",
                f"The count reaches its end. {result.loser.name} has not moved, and the arena belongs to {result.winner.name}.",
                f"A healer waves from the arch as {result.loser.name} remains still. Above them, the crowd chants {result.winner.name}'s name."
            )
        elif result.reason == "yield":
            outcomes = (
                f"{result.loser.name} yields. Jeers roll down from the high seats while the official awards the bout to {result.winner.name}.",
                f"{result.loser.name} casts down their weapon and opens an empty hand. The crowd hates mercy, but the signal is clear: {result.winner.name} has won.",
                f"Enough. {result.loser.name} backs away with palm raised, alive and defeated. The official turns to {result.winner.name}."
            )
        else:
            outcomes = (
                f"The official ends the bout and gives the decision to {result.winner.name}. The crowd answers with cheers, curses, and thrown cups.",
                f"The final horn sounds. After a tense conference at the rail, the judges name {result.winner.name} the victor.",
                f"Neither fighter falls, but the judges have seen enough. Their tablets rise for {result.winner.name}."
            )
        outcome = outcomes[result.seed % len(outcomes)]
        ending = outcome + f" The bout lasted {result.rounds} rounds."
        if result.streak_purse_award:
            ending += (
                f" The clerk brings down a locked purse: {result.winner.name} has earned "
                f"the {result.streak_purse_award} coins carried by {result.loser.name}'s streak."
            )
        return ending

    @classmethod
    def fighter(cls, viewer: Human, fighter: Human) -> str:
        """Give the player a close visual and mechanical read of a gladiator."""
        health = fighter.current_health / max(fighter.max_health, 1)
        if health >= 1:
            condition = "uninjured, with no fresh blood visible"
        elif health >= 0.75:
            condition = "lightly wounded, though their movement remains easy"
        elif health >= 0.5:
            condition = "wounded, with guarded movement and fresh stains on their gear"
        elif health >= 0.25:
            condition = "badly wounded and unable to hide the pain of each breath"
        else:
            condition = "on the edge of collapse, held upright mostly by stubbornness"

        temperaments = {
            "berserker": (
                "There is an eager, dangerous looseness in their stance. Their attention "
                "keeps returning to your throat and weapon hand."
            ),
            "cowardly": (
                "Their eyes measure every exit before settling on you. It looks like fear, "
                "but fear has kept many gladiators alive."
            ),
            "opportunistic": (
                "They study your balance, equipment, and old wounds without embarrassment, "
                "already weighing risk against reward."
            ),
            "balanced": (
                "Their breathing is controlled and their guard economical. Nothing in their "
                "posture is wasted or offered freely."
            ),
            "duelist": (
                "They stand at an exact fighting distance even here, eyes tracing the shortest "
                "line between their weapon and yours."
            ),
            "tactician": (
                "Their gaze keeps moving between your feet, the nearby walls, and every loose "
                "object which might alter a fight."
            ),
            "sentinel": (
                "They settle behind a compact guard as naturally as another person might fold "
                "their arms. Drawing them out would be work."
            ),
            "showman": (
                "Even at rest they hold themselves for an audience, every turn and smile a little "
                "larger than the room requires."
            ),
            "survivor": (
                "Old repairs cover their gear, each placed with care. They watch danger without "
                "shame and keep a clear path away from it."
            ),
            "aspirant": (
                "Fresh calluses and a relentlessly corrected stance speak of someone determined "
                "to become better faster than time permits."
            ),
            "gambler": (
                "They look you over with the private concentration of someone calculating a wager "
                "whose odds only they can see."
            ),
            "stoic": (
                "Pain, noise, and scrutiny find no purchase in their expression. Their stillness "
                "feels less like calm than a decision."
            )
        }
        armor = [item.name for item in fighter.inventory.armor.equipped]
        armor_description = cls._join_names(armor) if armor else "no armor"
        comparison = fighter.progression.level - viewer.progression.level
        if comparison >= 2:
            experience = "Their scars and easy posture mark them as considerably more experienced than you."
        elif comparison <= -2:
            experience = "Their stance lacks the certainty your own experience has taught you to recognize."
        else:
            experience = "Nothing in their bearing suggests an obvious difference in experience."

        return (
            f"{fighter.name}\n"
            f"{fighter.name} carries {fighter.inventory.main_weapon.name} and wears {armor_description}. "
            f"They appear {condition} and are {fighter.age_condition}. "
            f"{temperaments.get(fighter.personality, temperaments['balanced'])}\n\n"
            f"{experience}\n\n"
            f"Condition: {condition}; maximum health {fighter.max_health} | "
            f"Level {fighter.progression.level} | "
            f"Record: {fighter.wins}-{fighter.losses}, {fighter.kills} kills | "
            f"Current streak: {fighter.win_streak} | Streak purse: {fighter.streak_purse} coins"
        )

    @classmethod
    def bout_fighter(cls, fighter: Human, opponent: Human) -> str:
        """Describe a fighter from the gallery without exposing combat numbers."""
        own = fighter.current_health / max(fighter.max_health, 1)
        other = opponent.current_health / max(opponent.max_health, 1)
        gap = own - other
        if own >= .85:
            state = "moving cleanly, with little visible distress"
        elif own >= .55:
            state = "showing signs of the bout, but still moving with purpose"
        elif own >= .3:
            state = "visibly hurt, their movement growing guarded and deliberate"
        else:
            state = "badly compromised, favoring an injury and fighting to remain upright"
        if gap >= .25:
            comparison = "They appear substantially fresher than their opponent."
        elif gap >= .1:
            comparison = "They look somewhat fresher than the fighter opposite them."
        elif gap <= -.25:
            comparison = "They appear substantially more spent than their opponent."
        elif gap <= -.1:
            comparison = "They look somewhat more spent than the fighter opposite them."
        else:
            comparison = "Neither fighter has a clear physical advantage from the stands."
        return (
            f"From the stands, {fighter.name} is {state}. {comparison} "
            "The distance and shouting hide the finer details."
        )

    @classmethod
    def challenge(
        cls,
        game,
        opponent: Human,
        decision: ChallengeDecision,
        origin: Scene
    ) -> str:
        """Describe issuing, answering, and preparing for a challenge."""
        player = game.player
        in_stable = origin is game.rooms["stable"]
        if in_stable:
            paragraphs = [
                cls._variant((
                    f"You cross the stable and speak {opponent.name}'s name clearly enough for "
                    "every nearby conversation to falter. The challenge hangs between you.",
                    f"You stop beside {opponent.name}'s pallet and offer the formal words. A "
                    "whetstone goes quiet somewhere behind you as the stable listens.",
                    f"You find {opponent.name} among the pallets and name the sacred sands. "
                    "Nearby fighters make room without pretending they are not listening.",
                    f"You catch {opponent.name}'s eye, touch fist to chest, and issue the "
                    "challenge. The stable's ordinary noise thins around the two of you."
                ), player.id, opponent.id, "stable challenge")
            ]
        else:
            paragraphs = [
                cls._variant((
                    f"You give {opponent.name}'s name to the clerk at the bout board. He marks "
                    "the challenge and sends a runner into the passages. In time, the runner "
                    f"returns carrying {opponent.name}'s answer.",
                    f"The gate clerk scratches your name beside {opponent.name}'s and dispatches "
                    "a barefoot runner. The answer comes back before the wax has cooled.",
                    f"You lodge the challenge with the clerk. A runner disappears under the "
                    f"stands and eventually returns, repeating {opponent.name}'s answer word for word.",
                    f"The clerk hears the name {opponent.name}, raises one eyebrow, and sends a "
                    "messenger through the arena passages. You wait beside the schedule for the reply."
                ), player.id, opponent.id, "gate challenge")
            ]

        if opponent.streak_purse:
            paragraphs.append(cls._variant((
                f"The arena ledger promises {opponent.streak_purse} coins to whoever ends "
                f"{opponent.name}'s current run.",
                f"Beside {opponent.name}'s record, the clerk has posted a streak purse of "
                f"{opponent.streak_purse} coins.",
                f"A tied purse hangs beneath {opponent.name}'s name on the board. Its tag reads "
                f"{opponent.streak_purse} coins for the fighter who breaks the streak."
            ), player.id, opponent.id, opponent.streak_purse, "posted purse"))

        paragraphs.append(cls._challenge_answer(opponent, decision))

        if decision.accepted:
            witness = cls._challenge_witness(game, opponent, origin)
            if witness:
                paragraphs.append(witness)
        return "\n\n".join(paragraphs)

    @classmethod
    def challenge_scheduled(cls, opponent: Human, position: int) -> str:
        bouts_ahead = position - 1
        if bouts_ahead:
            waiting = (
                f"There {'is' if bouts_ahead == 1 else 'are'} {bouts_ahead} "
                f"{'bout' if bouts_ahead == 1 else 'bouts'} ahead of yours."
            )
        else:
            waiting = "Your bout is next when the sacred sands become free."
        record = cls._variant((
            f"The arena clerk presses both names into the schedule: you against {opponent.name}, "
            f"position {position}.",
            f"A bronze stylus cuts your name beside {opponent.name}'s. The clerk marks the bout "
            f"at position {position}.",
            f"The clerk repeats both names, then adds your bout with {opponent.name} to the "
            f"tablet in position {position}."
        ), opponent.id, position, "player scheduled")
        return f"{record} {waiting} You are free to move and act until a runner calls you."

    @classmethod
    def player_challenge(cls, game, outcome) -> list[str]:
        """Render the same complete challenge exchange for every presentation."""
        paragraphs = [cls.challenge(
            game,
            outcome.opponent,
            outcome.decision,
            outcome.origin
        )]
        if outcome.schedule_position is not None:
            paragraphs.append(cls.challenge_scheduled(
                outcome.opponent,
                outcome.schedule_position
            ))
        return paragraphs

    @classmethod
    def combat_aftermath(cls, player: Human, location: Scene, result: CombatResult) -> str:
        """Carry the player physically out of the arena after a completed bout."""
        if not player.alive:
            return cls._variant((
                "Arena attendants wrap the body in coarse linen and carry it through the gate. "
                "The sand is raked smooth before the crowd has finished leaving.",
                "The attendants come without haste; there is nothing left to save. They bear the "
                "shrouded body beneath the stands while rakes erase the last marks of the bout.",
                "A linen sheet hides what the arena has done. Four attendants lift the body and "
                "the gate closes behind them, leaving the crowd to call for what comes next."
            ), player.id, result.seed, "dead aftermath")
        if result.winner is player:
            result_detail = "The chant of your name follows you beneath the stands"
        else:
            result_detail = "The crowd has already turned its attention toward the next spectacle"
        departures = (
            f"{result_detail}. An attendant rinses the worst of the sand and blood from you, "
            "then ushers you south through the arena gate. Your wounds come with you.",
            f"{result_detail}. Beneath the arch, an attendant checks that you can walk and pours "
            "a dipper of water over the blood on your arms. You return through the gate still carrying every wound.",
            f"{result_detail}. A guard steers you off the sands before the next names are called. "
            "Cool shadow replaces the sun, but it does nothing for the ache of the bout."
        )
        return cls._variant(departures, player.id, result.seed, result.rounds, "aftermath")

    @classmethod
    def conversation(cls, game, fighter: Human) -> list[str]:
        """Let a fighter speak from present circumstances, with occasional character tells."""
        location = game.locations.location_of(fighter)
        openings = (
            f"{fighter.name} looks up from their gear and measures you for a moment.",
            f"{fighter.name} lets the silence stretch before answering you.",
            f"At the sound of their name, {fighter.name} turns and gives you their attention.",
            f"{fighter.name} shifts enough to make room beside them, though not enough to relax.",
            f"{fighter.name} wipes both hands on a scrap of cloth before speaking."
        )
        if location is not None and location.name == "Infirmary":
            openings += (
                f"{fighter.name} waits for an attendant to finish a knot in the bandage before looking your way.",
            )
        elif location is not None and location.name == "Training Yard":
            openings += (
                f"{fighter.name} lowers a practice weapon, breathing hard, and hears you out.",
            )
        elif location is not None and location.name == "Equipment Market":
            openings += (
                f"{fighter.name} sets a piece of merchandise back on the counter and turns to you.",
            )

        history = game.events.history(fighter.name)
        recent_match = next((event for event in reversed(history) if event.category == "match"), None)
        if fighter.current_health < fighter.max_health // 3:
            remarks = (
                "The arena has taken plenty from me. I need time enough to stitch myself back together.",
                "Ask me again when breathing does not pull at every cut.",
                "These bandages are doing more work than my armor did.",
                "I can stand. That is not the same thing as being fit for the sands."
            )
        elif recent_match is not None and recent_match.message.startswith(fighter.name):
            remarks = (
                "That last victory taught me more than a month at the practice post.",
                "The crowd remembers the last blow. I remember every mistake before it.",
                "Winning buys coin, not perfection. There was an opening I should never have given.",
                "For one night they chant your name. In the morning, you train again."
            )
        elif recent_match is not None:
            remarks = (
                "I remember that defeat. I will not offer the same opening twice.",
                "Losing clarifies things. Pain points directly at the lesson.",
                "I have replayed that bout each night. Next time, the ending changes.",
                "The record says I lost. It does not say I learned nothing."
            )
        elif fighter.progression.level > 1:
            remarks = (
                "Every bout teaches me where the next opening will be.",
                "Experience is mostly knowing which mistake is trying to kill you.",
                "The old scars complain before the weather changes. The useful ones speak before a blade does.",
                "You survive long enough, and even the crowd starts to sound predictable."
            )
        else:
            remarks = (
                "The first lesson is keeping your feet. The second is noticing when the other fighter cannot.",
                "Everyone watches the weapon. Watch the shoulders and hips.",
                "Sleep when you can. Eat before the veterans notice the good bowl.",
                "The arena looks enormous from the gate and very small once someone is trying to kill you.",
                "A clean weapon and a clear head are worth more than a loud promise."
            )

        remark = cls._variant(remarks, fighter.id, "conversation subject")
        if cls._reveals_character(fighter, "conversation"):
            tells = {
                "berserker": (
                    "Give me an opponent who comes forward. I hate wasting daylight chasing one.",
                    "The moment before a blade lands is the only honest moment in this place.",
                    "Bruises fade. A timid bout stays ugly forever.",
                    "If the crowd wants caution, it can watch the clerks sharpen their reeds."
                ),
                "cowardly": (
                    "Never be ashamed to leave the sands alive. Dead men win no freedom.",
                    "I count the exits in every room. One day that habit will save me again.",
                    "The crowd calls it fear because none of them must stand where we stand.",
                    "A scar is proof that stepping back can be wiser than stepping in."
                ),
                "opportunistic": (
                    "Most fighters tell you how to beat them before the challenge is even accepted.",
                    "I prefer an opponent with tired legs, a heavy purse, and too much confidence.",
                    "Honor does not choose the opening. Attention does.",
                    "Let two proud men exhaust each other; the patient one collects the coin."
                ),
                "balanced": (
                    "Train what is weak, trust what is strong, and do neither carelessly.",
                    "No single trick survives every opponent. That is why I keep learning.",
                    "Courage without judgment is only another way to fall down.",
                    "A measured fighter still strikes hard. They simply know why they are striking."
                ),
                "duelist": (
                    "One clean opening is worth ten wild swings. I can wait for mine.",
                    "A weapon is a question. Footwork decides who gets to answer it.",
                    "The finest victory is the one your opponent understands a heartbeat too late."
                ),
                "tactician": (
                    "A bout begins before the gate rises. By then I want most of my decisions made.",
                    "Watch where a fighter retreats. That is where they believe safety lives.",
                    "Strength matters. Knowing where that strength will land matters more."
                ),
                "sentinel": (
                    "Let them spend their fury against a guard that does not move.",
                    "Patience makes armor of more than bronze.",
                    "I do not need every opening. I need the one they cannot close."
                ),
                "showman": (
                    "A victory no one remembers is only half a victory.",
                    "The crowd pays for a story. I intend to leave them shouting mine.",
                    "If the sands demand blood, at least make the blow worth watching."
                ),
                "survivor": (
                    "The dead are full of principles. I prefer plans that still breathe tomorrow.",
                    "Every scar is a debt I refuse to pay twice.",
                    "Freedom belongs to the fighter who knows which risks are unnecessary."
                ),
                "aspirant": (
                    "I was worse yesterday. That is the only opponent I must defeat every morning.",
                    "Give me another season and they will stop calling my victories surprising.",
                    "There is always another drill between me and the fighter I mean to become."
                ),
                "gambler": (
                    "Every fighter has odds. Most simply dislike hearing the number.",
                    "The trick is not avoiding risk. It is being paid properly for accepting it.",
                    "Coin remembers good judgment long after a crowd forgets your name."
                ),
                "stoic": (
                    "Pain speaks loudly because it has little worth saying.",
                    "Do the work. Endure the answer. Begin again.",
                    "The crowd may have my blood. It does not get my composure."
                )
            }
            tell = cls._variant(tells.get(fighter.personality, tells["balanced"]), fighter.id, "conversation tell")
            remark = f"{remark} {tell}"

        opening = cls._variant(openings, fighter.id, "conversation opening")
        return [opening, f'"{remark}"']

    @classmethod
    def player_training(cls, player: Human, levels: int, experience: int = 10) -> str:
        endings = f"The work earns {experience} experience and {levels} level(s)."
        return cls._variant((
            "You settle into your stance and work the practice post until each impact jars "
            f"your shoulders and sweat cuts paths through the dust on your skin. {endings}",
            "You mark your distance in the dirt and repeat the same sequence until thought gives "
            f"way to muscle memory. By the end, your hands are trembling. {endings}",
            "An instructor offers one correction without being asked. You resent it, try it, and "
            f"feel the next blow land cleaner. The lesson continues until your breath burns. {endings}",
            "You drill footwork first, then guard, then the strike that keeps betraying you. The "
            f"practice post bears fresh scars by the time you stop. {endings}"
        ), player.id, levels, "player training")

    @classmethod
    def player_rest(cls, player: Human, recovered: int, infirmary: bool) -> str:
        if recovered <= 0:
            return cls._variant((
                "You rest until the stiffness leaves your limbs. There are no wounds left to mend.",
                "You lie down out of habit more than need. After a quiet interval, you rise no worse and no better.",
                "Sleep comes easily, untroubled by any injury. You wake with nothing for a healer to do."
            ), player.id, "uninjured rest")
        if infirmary:
            return cls._variant((
                "An attendant washes the grit from your wounds, changes each dressing, and keeps "
                f"you still while bitter medicine does its work. You recover {recovered} health with the infirmary's care.",
                "A healer probes each injury with merciless patience, cleans it, and binds it in "
                f"fresh linen. The skilled attention restores {recovered} health.",
                "Warm water, clean stitching, and a draught that numbs your tongue do what straw "
                f"and sleep could not. You recover {recovered} health.",
                "The attendants work in practiced silence, replacing bloodied cloth and checking "
                f"your breathing before they let you rise. You recover {recovered} health."
            ), player.id, recovered, "infirmary player rest")
        return cls._variant((
            "You settle onto your pallet and bind what wounds you can reach. The rest is "
            f"convenient, if modest. You recover {recovered} health.",
            "You wash the worst cuts from a shared basin, tighten your own bandages, and sleep "
            f"lightly on the straw. You recover {recovered} health.",
            "No attendant comes to help. With linen between your teeth, you tend the injuries "
            f"yourself and then lie still. You recover {recovered} health.",
            "The stable never becomes quiet, but exhaustion eventually wins. A few hours on the "
            f"pallet restore {recovered} health."
        ), player.id, recovered, "stable player rest")

    @classmethod
    def market_browse(cls, player: Human) -> str:
        return cls._variant((
            "The merchant spreads his hands over the wares. Bronze edges gleam beneath a film "
            "of oil, and every piece bears a small wax tablet with its price.",
            "The merchant clears a space on the counter and begins laying out stock. Oiled metal, "
            "new leather, and carefully painted prices appear one after another.",
            "At your interest, the merchant wakes immediately. Covers come off the better wares, "
            "revealing polished edges and price tablets tied on red string.",
            "Weapons hang beneath the awning where the light catches them. The merchant names no "
            "price aloud; the wax tags do that work before bargaining begins."
        ), player.id, "browse market")

    @classmethod
    def purchase(cls, player: Human, item) -> str:
        return cls._variant((
            f"The merchant bites the edge of one coin, then slides {item.name} across the counter and sweeps the payment out of sight.",
            f"After recounting your money twice, the merchant wraps {item.name} in oiled cloth and places it in your hands.",
            f"Coin changes hands. The merchant gives {item.name} one final polish before surrendering it to you.",
            f"The merchant's sorrow at parting with {item.name} ends the instant your payment touches the counter."
        ), player.id, item.id, "purchase")

    @classmethod
    def sale(cls, player: Human, item) -> str:
        return cls._variant((
            f"The merchant turns {item.name} under the light, names his price, and adds it to the crowded rack behind him.",
            f"A thumb tests every worn edge of {item.name}. The merchant sighs theatrically, pays you, and hides a pleased smile.",
            f"The merchant weighs {item.name} in one hand and your patience in the other before counting out the agreed coin.",
            f"After finding three faults and inventing a fourth, the merchant buys {item.name} and sets it among the used wares."
        ), player.id, item.id, "sale")

    @classmethod
    def equipment_change(cls, player: Human, item, success: bool) -> str:
        if not success:
            return cls._variant((
                "You cannot make that piece sit securely with your current equipment.",
                "Strap and buckle refuse to align; that equipment will not fit with what you are wearing.",
                "You try the piece twice before accepting that your current equipment leaves it nowhere secure to sit."
            ), player.id, item.id, "failed equip")
        return cls._variant((
            f"You test the weight of {item.name}, tighten it into place, and check that it moves with you.",
            f"You settle {item.name} into place and work through several movements until no strap catches.",
            f"After two small adjustments, {item.name} sits securely and comes ready to hand.",
            f"You equip {item.name}, then tug each fastening once more before trusting it."
        ), player.id, item.id, "equip")

    @classmethod
    def equipment_removed(cls, player: Human, success: bool) -> str:
        options = (
            (
                "You loosen the worn straps and stow the equipment in your footchest.",
                "You free the last buckle, inspect the removed equipment, and put it away.",
                "The piece comes loose with a pull at the stubborn strap. You return it to your footchest."
            ) if success else (
                "Your hand finds an empty strap. Nothing is equipped there.",
                "You check the slot, but there is nothing there to remove.",
                "No weight comes free; that equipment slot is already empty."
            )
        )
        return cls._variant(options, player.id, success, "unequip")

    @classmethod
    def stat_increase(cls, player: Human, display_name: str) -> str:
        return cls._variant((
            f"Hard-earned lessons settle into instinct. Your {display_name} has increased.",
            f"Practice, pain, and survival finally make their lesson permanent. Your {display_name} has increased.",
            f"Something that once demanded thought now comes naturally. Your {display_name} has increased.",
            f"You feel the accumulated work take hold. Your {display_name} has increased."
        ), player.id, display_name, "stat increase")

    @classmethod
    def watch_bout(cls, player: Human, bout) -> str:
        first = bout.first.name
        second = bout.second.name
        round_number = bout.engine.round_number + 1
        return cls._variant((
            f"You take a place with a clear view of the sands. {first} and {second} are entering round {round_number}.",
            f"You find room at the rail as the fighters reset below. Round {round_number} is about to begin between {first} and {second}.",
            f"A spectator curses when you edge into a better view. On the sands, {first} and {second} prepare for round {round_number}.",
            f"From the gallery rail you can see every mark in the sand. {first} and {second} separate for round {round_number}."
        ), player.id, bout.first.id, bout.second.id, round_number, "watch bout")

    @classmethod
    def retirement(cls, player: Human) -> str:
        return cls._variant((
            "The stable master counts the last coin twice, then cuts the leather token from your "
            "wrist. You pass beneath the arena arch as a free gladiator, with the crowd fading behind you.",
            "Your payment fills a small strongbox. The stable master removes your token, speaks "
            "your name without a number, and opens the outer gate. No guard follows you through.",
            "The clerk marks the ledger paid and free. A knife parts the token at your wrist; a "
            "moment later, sunlight beyond the arena walls belongs to you again.",
            "Coin by coin, you purchase the rest of your life. The arena gate closes behind you "
            "for the final time, and the crowd becomes only a distant sound."
        ), player.id, "retirement")

    @classmethod
    def challenge_refusal(cls, player: Human, challenger: Human) -> str:
        return cls._variant((
            f"You refuse {challenger.name}. They take the answer and turn away to seek another opponent.",
            f"You tell {challenger.name} no. Their expression hardens, but they accept the refusal and leave you alone.",
            f"You decline the bout. {challenger.name} gives a short nod and carries the challenge elsewhere.",
            f"Your answer is no. Whatever {challenger.name} thinks of it, they do not ask again."
        ), player.id, challenger.id, "player refusal")

    @classmethod
    def activity(cls, activity: WorldActivity) -> list[str]:
        """Describe a world action from the player's actual vantage point."""
        actor = activity.actor.name
        target = activity.target.name if activity.target is not None else ""
        kind = activity.activity_type
        target_id = activity.target.id if activity.target is not None else ""

        def pick(options: tuple[str, ...], label: str) -> str:
            return cls._variant(
                options, activity.actor.id, target_id, kind.value, activity.detail, label
            )

        if kind == ActivityType.MOVE:
            if activity.observation == Observation.ARRIVAL:
                return [pick((
                    f"{actor} arrives from the passage, glances around, and settles into {activity.destination.name}.",
                    f"Footsteps approach through the passage before {actor} enters {activity.destination.name}.",
                    f"{actor} comes in from the adjoining room, carrying the dust of the passage on their sandals.",
                    f"{actor} shoulders through the arch and pauses long enough to take in {activity.destination.name}."
                ), "arrival")]
            return [pick((
                f"{actor} gathers their gear and leaves for {activity.destination.name}.",
                f"{actor} slips their weapon into place and heads toward {activity.destination.name}.",
                f"Without announcement, {actor} crosses to the passage leading to {activity.destination.name}.",
                f"{actor} rises, checks the next doorway, and departs for {activity.destination.name}."
            ), "departure")]
        if kind == ActivityType.TRAIN:
            return [pick((
                f"{actor} takes a turn at the practice post. Wood cracks beneath a disciplined "
                "series of blows, each followed by a small correction of stance.",
                f"{actor} works through the same combination until sweat darkens the dust at "
                "their feet and the last strike lands cleaner than the first.",
                f"The practice post shudders as {actor} tests distance, resets, and attacks again.",
                f"{actor} marks a line in the dirt and drills their footwork across it before "
                "finishing with a hard series against the post."
            ), "training")]
        if kind == ActivityType.REST:
            if activity.origin is not None and activity.origin.name == "Infirmary":
                return [pick((
                    f"An attendant cleans {actor}'s wounds, replaces each dressing, and measures "
                    f"out a bitter medicine. ({activity.detail} health recovered.)",
                    f"Two attendants hold {actor} still while a healer irrigates the worst cut "
                    f"and binds it tightly. ({activity.detail} health recovered.)",
                    f"A healer checks {actor}'s breathing, changes the bloodied linen, and orders "
                    f"another cup of willow-bark draught. ({activity.detail} health recovered.)",
                    f"{actor} lies beneath clean linen while practiced hands wash and dress each "
                    f"injury in turn. ({activity.detail} health recovered.)"
                ), "infirmary rest")]
            return [pick((
                f"{actor} lowers themself onto a pallet and carefully rebinds the wounds they "
                f"can reach. ({activity.detail} health recovered.)",
                f"{actor} stretches out on the straw, one hand pressed over the newest bandage. "
                f"({activity.detail} health recovered.)",
                f"With needle, linen, and no small amount of cursing, {actor} tends their own "
                f"injuries beside the pallet. ({activity.detail} health recovered.)",
                f"{actor} drinks, eats what remains in a wooden bowl, and closes their eyes until "
                f"the shaking eases. ({activity.detail} health recovered.)"
            ), "stable rest")]
        if kind == ActivityType.SHOP:
            return [pick((
                f"{actor} haggles in a low voice, tests the balance of {activity.detail}, and "
                "finally lets the merchant sweep a stack of coins from the counter.",
                f"The merchant names three prices before {actor} accepts one and takes possession "
                f"of {activity.detail}.",
                f"{actor} sights along {activity.detail}, checks every join, and counts out the "
                "purchase only after finding no obvious flaw.",
                f"A short argument over coin ends with {actor} carrying {activity.detail} and "
                "the merchant looking quietly pleased."
            ), "shopping")]
        if kind == ActivityType.CHALLENGE:
            if activity.destination is not None and activity.destination is not activity.origin:
                if activity.observation == Observation.ARRIVAL:
                    opening = pick((
                        f"An arena runner finds {target} and announces that {actor} has lodged "
                        "a challenge through the gate clerk. Nearby voices quiet for the answer.",
                        f"A dust-footed runner finds {target} and recites {actor}'s formal challenge. "
                        "Everyone close enough to hear waits on the reply.",
                        f"The gate's runner finds {target}, speaks {actor}'s name, and offers the "
                        "challenge before the room. Work slows while the answer is considered."
                    ), "remote arrival challenge")
                else:
                    opening = pick((
                        f"{actor} gives the gate clerk a name. A runner hurries away to carry the challenge to {target}.",
                        f"The clerk records {actor}'s challenge to {target} and snaps his fingers for a runner.",
                        f"{actor} leans over the bout board, names {target}, and watches a messenger vanish into the passages."
                    ), "remote departure challenge")
            else:
                opening = pick((
                    f"{actor} steps into {target}'s path and names them before the room. "
                    "The surrounding conversation thins as everyone waits for an answer.",
                    f"{actor} touches fist to chest and offers {target} a formal challenge. A few "
                    "nearby fighters turn openly to watch.",
                    f"{actor} calls {target} by name and proposes the sands. Someone nearby stops "
                    "sharpening a blade to hear the reply.",
                    f"The space between {actor} and {target} clears almost by instinct when the "
                    "challenge is spoken aloud."
                ), "local challenge")
            lines = [opening]
            if target is not None and activity.target.streak_purse:
                lines.append(pick((
                    f"The {activity.target.streak_purse}-coin purse beside {target}'s name on the bout board has not gone unnoticed.",
                    f"Someone murmurs about the {activity.target.streak_purse} coins waiting for the fighter who finally ends {target}'s run.",
                    f"The clerk taps the purse figure beside {target}'s name: {activity.target.streak_purse} coins if the streak breaks."
                ), "challenge purse"))
            lines.append(cls._activity_challenge_answer(activity, pick))
            return lines
        if kind == ActivityType.BOUT_SCHEDULED:
            return [pick((
                f"A clerk records {actor} against {target} on the arena tablet. Their bout is "
                f"now number {activity.detail} in the queue for the sands.",
                f"The stylus scratches both names into wax: {actor} against {target}, position "
                f"{activity.detail} on the day's schedule.",
                f"A clerk repeats {actor} and {target} to avoid any mistake, then marks their "
                f"bout number {activity.detail}.",
                f"The schedule gains another pairing. {actor} and {target} will take the sands "
                f"in position {activity.detail}."
            ), "bout scheduled")]
        if kind == ActivityType.ARENA_CARD:
            return [pick((
                f"The arena master's seal strikes the schedule beside {actor} and {target}. "
                "Their compulsory bout takes priority over the exhibitions already waiting.",
                f"A herald reads the arena master's next pairing: {actor} against {target}. "
                "No acceptance is requested; the names are moved to the head of the card.",
                f"The gate clerk clears a place near the top of the tablet and writes {actor} "
                f"against {target}. The arena master has ordered the match.",
                f"An official pins the arena master's pairing over the exhibition list: "
                f"{actor} and {target}, chosen for the crowd rather than their convenience."
            ), "arena master card")]
        if kind == ActivityType.BOUT_CALLED:
            authority = "arena master's bout" if activity.amount else "exhibition bout"
            if activity.observation == Observation.NOTIFIED:
                return [pick((
                    f"A breathless runner finds you. \"{actor} and {target}: your {authority} is "
                    f"called. Report to the Arena Gate by {activity.detail}, or forfeit.\"",
                    f"The gate clerk's messenger calls both names: {actor}, {target}. \"You have "
                    f"two turns to report. The deadline is {activity.detail}. After that, you lose.\"",
                    f"An official presses through the room and points toward the gate. \"{actor} "
                    f"against {target}, called now. Be at the arch no later than {activity.detail}.\"",
                    f"A runner finds you with the arena's final courtesy: a warning. \"{actor} and "
                    f"{target} report by {activity.detail}. A missing fighter forfeits and earns nothing.\""
                ), "player bout called")]
            return [pick((
                f"At the gate, a runner calls {actor} and {target} for their {authority}. "
                f"Both fighters must report by {activity.detail}.",
                f"The gate clerk sends word for {actor} and {target}: two turns to report for their "
                f"{authority}, or the absent fighter forfeits.",
                f"An official reads {actor} against {target} from the tablet and gives them until "
                f"{activity.detail} to reach the gate."
            ), "observed bout called")]
        if kind == ActivityType.BOUT_POSTPONED:
            return [pick((
                f"The arena master's new card pushes {actor} and {target} down the schedule. Their "
                "earlier call is withdrawn; they will receive a fresh reporting window later.",
                f"A clerk strikes the call beside {actor} and {target} without erasing their bout. "
                "An arena-master pairing has taken precedence.",
                f"Word comes from the gate: {actor} and {target} remain scheduled, but their "
                "exhibition has been postponed and is no longer under its old deadline."
            ), "bout postponed")]
        if kind == ActivityType.BOUT_FORFEIT:
            if activity.detail == "double":
                return [pick((
                    f"The deadline passes with neither {actor} nor {target} at the gate. The clerk "
                    "records a loss for each; neither receives coin, experience, or annual credit.",
                    f"The final call for {actor} and {target} goes unanswered. Both names are marked "
                    "forfeit, with nothing earned and no fight credited."
                ), "double forfeit")]
            return [pick((
                f"{actor} fails to report before the final call. The clerk awards {target} the "
                f"forfeit and records {actor}'s loss; the absent fighter earns nothing.",
                f"The reporting window closes without {actor}. {target} receives the decision, "
                f"while {actor} takes an automatic loss with no coin, experience, or fight credit.",
                f"The official calls {actor}'s name one last time, then turns the tablet over to "
                f"{target}. It is a forfeit loss, and absence earns nothing."
            ), "single forfeit")]
        if kind == ActivityType.DEPART_FOR_BOUT:
            if activity.target is not None:
                return [pick((
                    f"At the gate, guards call {actor} and {target} from the schedule. The pair "
                    "cross the threshold onto the sands, an escort between them until they separate.",
                    f"The portcullis rises. Guards put space between {actor} and {target} and lead "
                    "them out beneath the sudden weight of the crowd.",
                    f"An official checks both names before sending {actor} and {target} through "
                    "the gate. Sunlight swallows them beyond the arch.",
                    f"{actor} and {target} answer the call together. They pass onto the sands "
                    "without speaking, a guard's spear between them."
                ), "pair enters sands")]
            return [pick((
                f"An arena guard calls {actor} from the schedule and escorts them onto the sands.",
                f"At the call of their name, {actor} passes under the rising gate and into the arena glare.",
                f"A guard checks {actor}'s token, then waves them through to the waiting sands."
            ), "fighter enters sands")]
        if kind == ActivityType.LEAVE_SANDS:
            if activity.detail == "winner":
                return [pick((
                    f"{actor} comes south through the arena gate with blood drying on their gear "
                    "and the crowd's chant following from the sands.",
                    f"The gate admits {actor} beneath the stands again. They carry new blood, new "
                    "coin, and the fading sound of their name.",
                    f"{actor} emerges from the arena glare squinting and blood-spattered while an "
                    "attendant clears a path.",
                    f"A victorious {actor} returns through the arch, still breathing as though the "
                    "fight has not entirely ended."
                ), "winner leaves")]
            return [pick((
                f"Attendants bring {actor} south through the gate, moving slowly and supporting "
                "their weight whenever their legs fail.",
                f"{actor} returns beneath the stands between two attendants, leaving an uneven "
                "trail of sand and blood.",
                f"The gate opens just far enough for healers to guide {actor} through. No one asks them to walk unaided.",
                f"{actor} comes back from the sands pale and unsteady, one arm hooked over an attendant's shoulders."
            ), "loser leaves")]
        if kind == ActivityType.BOUT_ROUND:
            if activity.observation == Observation.OVERHEARD:
                if any(attack.knockout for attack in activity.attacks):
                    return [pick((
                        "A tremendous roar bursts from the arena and rolls through the stonework. "
                        "Whatever happened on the sands ended with someone falling.",
                        "The crowd explodes all at once. Even beneath the stands, you can tell a fighter has gone down.",
                        "A rising count reaches you through the passages, swallowed at its end by a violent cheer."
                    ), "overheard knockout")]
                if any(attack.equipment_broken for attack in activity.attacks):
                    return [pick((
                        "A sharp collective gasp rises from the arena, followed by excited shouting.",
                        "Something cracks on the sands. The nearest stands answer with delighted alarm.",
                        "A brittle snap carries farther than it should, followed by the crowd scenting sudden advantage."
                    ), "overheard break")]
                if any(attack.disarmed_weapon for attack in activity.attacks):
                    return [pick((
                        "A surprised roar rolls out from the arena. Someone on the sands has just been stripped of a weapon.",
                        "Laughter and astonished shouts spill down through the arches—the crowd has seen a weapon go flying.",
                        "The stands bark one enormous syllable of surprise. Steel must be lying loose in the sand."
                    ), "overheard disarm")]
                if any(attack.counterattack and attack.hit for attack in activity.attacks):
                    return [pick((
                        "A sudden cheer rises from the sands, sharp with the pleasure of seeing an attack answered at once.",
                        "The arena's noise turns on itself—one surge for the attack, a louder one for the answering counter.",
                        "Two impacts land close enough to blur together, and the crowd rewards the reversal with a roar."
                    ), "overheard counter")]
                if any(attack.attack_roll == 30 for attack in activity.attacks):
                    return [pick((
                        "A clean impact cuts through the arena noise, and the stands rise to a perfectly timed strike.",
                        "The crowd catches its breath, then releases it in a single roar at something executed without flaw.",
                        "A chant begins immediately after one unmistakably perfect exchange on the sands."
                    ), "overheard critical")]
                return [pick((
                    "The nearby noise falters beneath a sudden roar from the sacred sands. A brutal blow has changed the bout.",
                    "A sound like a wave striking stone rolls out from the arena; someone has just suffered a terrible hit.",
                    "The market and passages briefly go quiet beneath the crowd's reaction to a punishing strike."
                ), "overheard severe hit")]
            lines = [pick((
                f"On the sands, round {activity.detail} unfolds between {actor} and {target}.",
                f"Below the gallery, {actor} and {target} begin round {activity.detail}.",
                f"The official withdraws and round {activity.detail} opens between {actor} and {target}.",
                f"Freshly raked sand shifts beneath {actor} and {target} as round {activity.detail} begins."
            ), "visible round")]
            visible_actions = [cls.combat_action(action) for action in activity.actions]
            lines.extend(action for action in visible_actions if action)
            for attack in activity.attacks:
                lines.extend(cls.attack(attack))
            if not activity.attacks and not visible_actions:
                lines.append(pick((
                    "Both fighters circle behind tight guards, unwilling to offer an opening.",
                    "Neither fighter commits. Their shadows wheel across the sand while the crowd grows restless.",
                    "A feint draws a flinch, but no strike; the round remains a contest of patience.",
                    "They trade distance rather than blows, each refusing the trap offered by the other."
                ), "quiet round"))
            return lines
        if kind == ActivityType.SPECTATE:
            if activity.amount > 1:
                return [pick((
                    f"A movement on the sands suddenly answers a question {actor} has struggled with for months. The rare insight is worth {activity.amount} experience.",
                    f"By pure chance, {actor} sees the exchange from exactly the right angle. Everything falls into place at once. (+{activity.amount} experience.)",
                    f"The fighters below repeat an obscure mistake from {actor}'s own training. Recognition arrives like lightning. (+{activity.amount} experience.)",
                    f"For one fortunate instant, crowd, distance, and timing align, and {actor} understands the entire exchange. (+{activity.amount} experience.)"
                ), "fortunate spectator lesson")]
            return [pick((
                f"{actor} watches a difficult exchange twice over in their mind, finding a lesson in it. (+{activity.amount} experience.)",
                f"At the rail, {actor} quietly copies the fighters' footwork until the movement makes sense. (+{activity.amount} experience.)",
                f"{actor} studies the mistake below rather than the crowd's reaction and comes away wiser. (+{activity.amount} experience.)",
                f"A feint on the sands catches {actor}'s attention. They test the answer with one small shift of stance. (+{activity.amount} experience.)"
            ), "spectator lesson")]
        if kind == ActivityType.WAGER:
            return [pick((
                f"{actor} slides {activity.amount} coins to the gallery bookmaker and backs {target}. The wager now stands at {activity.detail} coins.",
                f"The bookmaker bites one of {actor}'s {activity.amount} coins, then marks {target}'s name. Total stake: {activity.detail} coins.",
                f"{actor} adds {activity.amount} coins beside {target}'s mark on the betting slate. {activity.detail} coins now ride on the result.",
                f"With one last look at the sands, {actor} puts {activity.amount} coins on {target}, raising the wager to {activity.detail}."
            ), "gallery wager")]
        if kind == ActivityType.WAGER_WITHDRAWN:
            return [pick((
                f"{actor} scratches their mark from the slate and takes back {activity.amount} coins from the wager on {target}.",
                f"The bookmaker returns {activity.amount} coins to {actor} and strikes out the wager on {target}.",
                f"{actor} reconsiders, withdraws the bet on {target}, and gathers up {activity.amount} coins."
            ), "withdrawn wager")]
        if kind == ActivityType.WAGER_ODDS:
            old, new = (activity.detail.split("|", 1) + [activity.detail])[:2]
            if activity.observation == Observation.NOTIFIED:
                return [pick((
                    f"A bookmaker's runner finds {actor}: the odds on {target} have moved from {old} to {new}. The {activity.amount}-coin stake may still be withdrawn in the gallery.",
                    f"A gallery clerk brings word that {target}'s price shifted from {old} to {new}. {actor}'s wager remains open to withdrawal until the bout begins.",
                    f"The betting board sends a runner to {actor}. {target} now stands at {new}, moved from {old}; the existing stake is not yet locked."
                ), "distant odds notice")]
            return [pick((
                f"The bookmaker calls out a change: {target} moves from {old} to {new}. {actor}'s existing wager can still be withdrawn.",
                f"Chalk scrapes across the slate as {target}'s odds shift from {old} to {new}.",
                f"A clerk updates {target} from {old} to {new} and points the change out to {actor}."
            ), "present odds notice")]
        if kind == ActivityType.WAGER_RESULT:
            if activity.observation == Observation.NOTIFIED:
                if activity.detail == "won":
                    return [pick((
                        f"A bookmaker's runner finds {actor} and presses a purse of {activity.amount} coins into their hand. The wager on {target} won.",
                        f"A gallery clerk catches up with {actor}: {target} prevailed, and the betting board owes {activity.amount} coins.",
                        f"Word arrives from the gallery with the bookmaker's runner and {activity.amount} coins. {actor}'s wager on {target} was good.",
                        f"A breathless betting runner delivers {activity.amount} coins to {actor}; {target} won after they left the gallery."
                    ), "distant winning wager notice")]
                return [pick((
                    f"A bookmaker's runner finds {actor} with unwelcome news: {target} lost, and so did the {activity.amount} coins wagered on them.",
                    f"A gallery clerk catches up with {actor} and reports that the {activity.amount}-coin wager on {target} is gone.",
                    f"Word reaches {actor} from the betting board: {target} was defeated, costing them {activity.amount} coins.",
                    f"A runner from the gallery delivers the result without ceremony. {actor}'s {activity.amount} coins on {target} were lost."
                ), "distant losing wager notice")]
            if activity.detail == "won":
                return [pick((
                    f"The bookmaker counts {activity.amount} coins back to {actor}; the wager on {target} was good.",
                    f"{actor} presents the winning mark for {target} and collects {activity.amount} coins from the betting board.",
                    f"A sour-faced bookmaker pays {actor} {activity.amount} coins for correctly backing {target}.",
                    f"{target}'s victory turns {actor}'s wager into a {activity.amount}-coin payout."
                ), "winning wager")]
            return [pick((
                f"The bookmaker sweeps away {actor}'s {activity.amount}-coin wager on {target}.",
                f"{actor}'s mark beside {target} is crossed out. The bookmaker keeps all {activity.amount} coins.",
                f"The result settles the matter: {actor} loses {activity.amount} coins on {target}.",
                f"{actor} watches the bookmaker pocket the {activity.amount} coins that rode on {target}."
            ), "losing wager")]
        if kind == ActivityType.BOUT_RESULT:
            if activity.observation == Observation.OVERHEARD:
                sounds = {
                    "death": (
                        "The arena falls suddenly, terribly quiet. A moment later, a victor's name begins to thunder through the stands.",
                        "Noise drains from the stands in a way no ordinary fall could cause. The chant that follows belongs to the survivor.",
                        "A dreadful hush reaches even beneath the stands before the crowd remembers the victor."
                    ),
                    "knockout": (
                        "A count rolls faintly through the passages, followed by an explosive cheer from the arena.",
                        "The official's count reaches its end somewhere beyond the stone, and the stands erupt.",
                        "Ten measured beats carry from the sands. The last disappears beneath a roar from the stands."
                    ),
                    "yield": (
                        "Jeers and whistles spill from the arena. Someone on the sands has yielded.",
                        "A furious chorus of disapproval rolls out of the stands; a fighter has chosen life over the crowd.",
                        "The stands turn ugly all at once. From the whistles and thrown cups, the meaning is plain: someone yielded."
                    ),
                    "decision": (
                        "The final horn sounds, and argument erupts across the distant stands.",
                        "A long horn ends the bout. Cheers and curses answer the judges from the stands in nearly equal measure.",
                        "The ending horn reaches the passages, followed by a crowd loudly divided over the decision."
                    )
                }
                options = sounds.get(activity.detail, ("The final horn sounds from the arena.",))
                return [pick(options, "overheard result")]
            endings = {
                "death": (
                    f"{target} falls and does not rise. The officials award the sands to {actor}.",
                    f"The healer stops short of {target} and looks to the official. {actor} alone leaves the bout alive.",
                    f"Blood spreads beneath {target} as the official raises {actor}'s arm."
                ),
                "knockout": (
                    f"The count ends over the motionless {target}. {actor} has won by knockout.",
                    f"{target} cannot answer the count. Attendants enter as the official turns the arena over to {actor}.",
                    f"At ten, {target} still has not moved. {actor}'s name climbs the stone tiers."
                ),
                "yield": (
                    f"{target} raises an empty hand and yields the bout to {actor}.",
                    f"Weapon lowered, {target} backs away and asks the official for mercy. The victory belongs to {actor}.",
                    f"{target} chooses survival and gives the sands to {actor} beneath a rain of jeers."
                ),
                "decision": (
                    f"The horn ends the bout, and the judges award their decision to {actor}.",
                    f"Neither fighter falls. After a conference at the rail, the officials name {actor}.",
                    f"The judges' tablets rise one by one, enough of them marked for {actor} to claim the bout."
                )
            }
            options = endings.get(activity.detail, (f"The officials declare {actor} the victor over {target}.",))
            lines = [pick(options, "visible result")]
            if activity.amount:
                lines.append(
                    f"The arena clerk awards {actor} the {activity.amount}-coin purse that had gathered behind {target}'s winning streak."
                )
            return lines
        return []

    @classmethod
    def _fighter_presence(cls, fighter: Human, scene: Scene, game) -> str:
        if fighter.current_health < fighter.max_health // 3:
            return cls._variant((
                f"{fighter.name} moves carefully, fresh bandages visible beneath worn gear.",
                f"Every change of posture costs {fighter.name} a measured breath.",
                f"A dark stain has begun to spread through the linen wrapped around {fighter.name}."
            ), fighter.id, scene.name, "wounded presence")
        if scene is game.rooms["training"]:
            options = (
                f"{fighter.name} works through a sequence of strikes against the practice post.",
                f"{fighter.name} measures the same difficult step again and again in the dust.",
                f"Wooden impacts mark {fighter.name}'s steady rhythm at the far end of the yard."
            )
            return cls._variant(options, fighter.id, scene.name, "training presence")
        if scene is game.rooms["market"]:
            options = (
                f"{fighter.name} compares two weapons while the merchant watches their purse.",
                f"{fighter.name} tests a buckle repeatedly, searching for the flaw the merchant denies.",
                f"A merchant shadows {fighter.name} along the counter, praising every item they touch."
            )
            return cls._variant(options, fighter.id, scene.name, "market presence")
        if scene is game.rooms["infirmary"]:
            options = (
                f"{fighter.name} sits on the edge of a cot while an attendant checks old wounds.",
                f"An attendant winds clean linen around {fighter.name} with quick, practiced turns.",
                f"{fighter.name} drinks a dark medicine and fails to hide their disgust."
            )
            return cls._variant(options, fighter.id, scene.name, "infirmary presence")
        if scene is game.rooms["arena_gate"]:
            options = (
                f"{fighter.name} studies the schedule tablet and listens to the crowd beyond the gate.",
                f"{fighter.name} watches the portcullis chains as though judging how soon they will move.",
                f"Near the bout board, {fighter.name} silently follows the clerk's stylus through the schedule."
            )
            return cls._variant(options, fighter.id, scene.name, "gate presence")
        if scene is game.rooms["gallery"]:
            options = (
                f"{fighter.name} leans against the rail, watching the footwork on the sands below.",
                f"{fighter.name} ignores the crowd and studies only the fighters' feet.",
                f"At the gallery rail, {fighter.name} follows each exchange without joining the cheers."
            )
            return cls._variant(options, fighter.id, scene.name, "gallery presence")
        actions = {
            "berserker": (
                "tests the edge of a weapon with an impatient thumb",
                "paces between the pallets with too much energy for the narrow room",
                "smiles at the sound of weapons striking in the yard"
            ),
            "cowardly": (
                "keeps one eye on every doorway",
                "chooses a pallet with stone at their back and both exits in view",
                "checks an old bandage at every distant shout from the sands"
            ),
            "opportunistic": (
                "quietly studies the other fighters",
                "listens to two veterans discussing injuries without appearing to",
                "watches who leaves coin unattended beside their pallet"
            ),
            "balanced": (
                "checks each strap and buckle with practiced care",
                "oils a weapon in slow, economical strokes",
                "sets their gear in order before sitting down"
            ),
            "duelist": (
                "practices the same precise draw until the scabbard makes no sound",
                "marks fighting distance against the floor with one bare heel",
                "polishes a blade while studying its reflection rather than the metal"
            ),
            "tactician": (
                "quietly maps the room's movement from pallet to pallet",
                "rearranges a few pebbles into opposing formations",
                "watches hands, doorways, and conversations in equal measure"
            ),
            "sentinel": (
                "checks every armor fastening twice before relaxing",
                "sits with a shield close enough to take up in one motion",
                "endures the stable's jostling without surrendering an inch of space"
            ),
            "showman": (
                "retells a finishing blow to an audience that has heard it before",
                "turns a simple stretch into something fit for the arena rail",
                "laughs loudly enough to invite the whole stable into the joke"
            ),
            "survivor": (
                "mends a worn strap instead of paying to replace it",
                "counts bandages and water skins before settling down",
                "keeps boots, coin, and a clear route to the door within reach"
            ),
            "aspirant": (
                "repeats an instructor's correction under their breath",
                "works a grip-strength stone long after their hands begin to shake",
                "studies a veteran's stance whenever the veteran looks away"
            ),
            "gambler": (
                "rolls knucklebones across a footchest and records the result",
                "trades quiet predictions about the next arena card",
                "weighs a coin across their knuckles while listening for useful news"
            ),
            "stoic": (
                "sharpens a weapon through the noise without once looking up",
                "sits motionless while an old bruise darkens beneath the skin",
                "accepts the stable's discomfort as though it were weather"
            )
        }
        options = actions.get(fighter.personality, ("waits in watchful silence",))
        action = cls._variant(options, fighter.id, scene.name, "stable presence")
        return f"{fighter.name} {action}."

    @classmethod
    def _activity_challenge_answer(cls, activity: WorldActivity, pick) -> str:
        target = activity.target
        if target is None:
            return pick((
                "No one answers the challenge; the invitation dies in the noise.",
                "The challenge hangs unanswered while the stable returns to its business.",
                "No gladiator steps forward to answer the call."
            ), "unanswered challenge")
        if activity.detail == "awaiting_player":
            prompts = (
                f"{target.name}, the choice is yours. Type 'accept {activity.actor.name}' or "
                f"'decline {activity.actor.name}'.",
                f"The runner waits on your answer. Type 'accept {activity.actor.name}' or "
                f"'decline {activity.actor.name}'.",
                f"Every nearby eye turns to you. Type 'accept {activity.actor.name}' or "
                f"'decline {activity.actor.name}'."
            )
            return pick(prompts, "player challenge prompt")
        try:
            response = ChallengeResponse(activity.detail)
        except ValueError:
            return pick((
                f"{target.name} gives no answer.",
                f"{target.name} hears the challenge and lets silence answer.",
                f"No response comes from {target.name}; the matter remains unsettled."
            ), "ambiguous challenge")
        return cls._challenge_reply(target, response, "observed challenge")

    @classmethod
    def _ambient_detail(cls, game, scene: Scene) -> str:
        room_key = next((key for key, room in game.rooms.items() if room is scene), None)
        details = cls.AMBIENT_DETAILS.get(room_key, ())
        if not details:
            return ""
        selector = game.player.id.int + TimeKeeping.year() + TimeKeeping.turn()
        return details[selector % len(details)]

    @classmethod
    def _challenge_answer(cls, opponent: Human, decision: ChallengeDecision) -> str:
        return cls._challenge_reply(opponent, decision.response, "player challenge")

    @classmethod
    def _challenge_reply(
        cls,
        opponent: Human,
        response: ChallengeResponse,
        context: str
    ) -> str:
        """Phrase a challenge answer broadly while leaving temperament inferential."""
        name = opponent.name
        replies = {
            ChallengeResponse.RECENTLY_DECLINED: (
                f"{name}'s earlier refusal still stands. No one carries the challenge further or troubles them for another answer.",
                f"{name} does not look up. \"You have my answer. Stop asking.\" The matter ends there.",
                f"A guard cuts off the repeated request before it reaches {name}. Their refusal remains in force.",
                f"{name} raises one finger without turning. \"No meant no the first time.\""
            ),
            ChallengeResponse.UNAVAILABLE: (
                f"{name} cannot answer. They are in no condition to stand, much less fight.",
                f"An attendant steps between the challenge and {name}. \"This one cannot take the sands.\"",
                f"{name} lies insensible to the offer. The challenge dies unanswered.",
                f"There is no contest to arrange; {name} cannot presently hold a weapon."
            ),
            ChallengeResponse.TOO_INJURED: (
                f"{name} covers a fresh wound. \"Not like this. Ask when I can hold a guard.\" They refuse.",
                f"{name} tests one painful step and shakes their head. \"A bout, perhaps. An execution, no.\"",
                f"Blood has already crept through {name}'s dressing. \"When this closes, ask again.\"",
                f"{name} lifts a bandaged arm no higher than the shoulder. \"I cannot give you a worthy fight today.\""
            ),
            ChallengeResponse.OUTMATCHED: (
                f"{name} studies the challenger. \"Those odds belong in an execution, not an exhibition.\" They refuse.",
                f"{name} gives a humorless laugh. \"Find someone near enough to your measure for it to be sport.\"",
                f"After a long appraisal, {name} shakes their head. \"There is courage, and there is volunteering for slaughter.\"",
                f"{name} points toward the schedule. \"I choose bouts I can learn from, not graves with an audience.\""
            ),
            ChallengeResponse.EAGER: (
                f"{name} rises before the last word is spoken. \"I accept. Let us give them something worth watching.\"",
                f"A grin reaches {name}'s face. \"Yes. Put both names on the tablet.\"",
                f"{name} is already reaching for their gear. \"The sands, then—and soon.\"",
                f"{name} closes the distance with an offered forearm. \"Accepted. I was beginning to think no one would ask.\""
            ),
            ChallengeResponse.RELUCTANT: (
                f"{name}'s eyes move toward the infirmary before returning. \"Fine. I accept.\"",
                f"Silence stretches before {name} exhales. \"Put it on the schedule. I intend to walk away afterward.\"",
                f"{name} checks the room, the challenger, and the room again. \"I will fight—but on fair terms.\"",
                f"Every part of {name} says no except the words. \"Accepted. Let us be done with it.\""
            ),
            ChallengeResponse.ACCEPTED: (
                f"{name} studies the challenger, then gives one deliberate nod. \"Accepted.\"",
                f"{name} finishes tightening a strap before standing. \"On the sands, then.\"",
                f"A measured look passes over weapon, stance, and old wounds. {name} offers a forearm. \"I agree.\"",
                f"{name} considers the offer without hurry. \"Have the clerk write our names.\""
            )
        }
        reply = cls._variant(replies[response], opponent.id, response.value, context)
        if not cls._reveals_character(opponent, f"{context}:{response.value}", 50):
            return reply

        tells = {
            "berserker": (
                f"All the while, {name}'s attention keeps returning to the nearest unsheathed blade.",
                f"The prospect of violence puts an unmistakable brightness in {name}'s eyes.",
                f"{name} rolls their shoulders as though the bout has already begun."
            ),
            "cowardly": (
                f"Before answering, {name}'s eyes find the exits and the nearest guard.",
                f"{name} keeps their wounded side turned away and an open path behind them.",
                f"The answer comes only after {name} has carefully counted every risk in the room."
            ),
            "opportunistic": (
                f"{name}'s gaze inventories armor, weapon, and every visible injury before leaving the challenger.",
                f"You can almost see {name} weighing pain, coin, and advantage against one another.",
                f"{name} spends more time studying old wounds than meeting the challenger's eyes."
            ),
            "balanced": (
                f"{name} checks their breathing and footing before giving the answer.",
                f"Neither pride nor fear hurries {name}; the decision arrives measured and complete.",
                f"{name}'s hands remain loose and ready, their posture betraying no wasted motion."
            ),
            "duelist": (
                f"{name} measures the distance between both weapon hands before giving the answer.",
                f"A small shift of {name}'s feet places them at an exact imagined measure.",
                f"{name}'s eyes settle on the challenger's grip and remain there."
            ),
            "tactician": (
                f"Before answering, {name} glances toward the schedule, the exits, and every witness.",
                f"{name} asks two precise questions about timing before committing.",
                f"The silence is calculation; {name} appears to test several outcomes before choosing one."
            ),
            "sentinel": (
                f"{name} tightens a shield strap before allowing the decision to become words.",
                f"The answer comes from behind {name}'s habitual, compact guard.",
                f"{name} gives no ground while considering the offer."
            ),
            "showman": (
                f"{name} pitches the answer so everyone nearby can carry it elsewhere.",
                f"A nearby audience seems to matter almost as much to {name} as the challenger.",
                f"{name} lets the pause grow dramatic before breaking it with a grin."
            ),
            "survivor": (
                f"{name} tests every old injury before deciding what risk remains tolerable.",
                f"The answer follows a careful inventory of guards, wounds, and escape routes.",
                f"{name} checks the fit of their armor as though survival were a practiced ritual."
            ),
            "aspirant": (
                f"{name} looks briefly toward the training yard, as though measuring this against another lesson.",
                f"The challenge puts equal parts hunger and concentration into {name}'s expression.",
                f"{name} straightens into a stance recently practiced a thousand times."
            ),
            "gambler": (
                f"{name}'s thumb rubs a coin while their eyes price every visible advantage.",
                f"The decision arrives with the air of a wager whose value only {name} understands.",
                f"{name} studies the posted purse before looking back at the challenger."
            ),
            "stoic": (
                f"Neither the offer nor the watching room changes {name}'s expression.",
                f"{name} receives the challenge as calmly as an order for morning drill.",
                f"The answer is quiet, final, and stripped of every unnecessary gesture."
            )
        }
        return f"{reply} {cls._variant(tells.get(opponent.personality, tells['balanced']), opponent.id, response.value, context, 'tell')}"

    @classmethod
    def _challenge_witness(cls, game, opponent: Human, origin: Scene) -> str:
        witnesses = [
            occupant for occupant in origin.occupants
            if isinstance(occupant, Human) and occupant not in (game.player, opponent)
        ]
        if not witnesses:
            return ""
        selector = game.player.id.int + opponent.id.int + TimeKeeping.turn()
        witness = witnesses[selector % len(witnesses)]
        difference = opponent.progression.level - game.player.progression.level
        if difference >= 2:
            return cls._variant((
                f"{witness.name} gives a low laugh at the mismatch. \"Try to last long enough for us to learn something, at least.\"",
                f"{witness.name} winces as though the challenge itself hurt. \"Someone tell the healer to keep a cot open.\"",
                f"{witness.name} looks from you to {opponent.name}. \"Bold. Stupid, perhaps, but certainly bold.\""
            ), witness.id, opponent.id, "strong opponent witness")
        if difference <= -2:
            return cls._variant((
                f"{witness.name} glances from you to {opponent.name}. \"Someone has found an expensive way to learn humility.\"",
                f"{witness.name} whistles softly at {opponent.name}. \"At least you will know quickly whether courage was enough.\"",
                f"{witness.name} shakes their head. \"There are gentler ways to spend a day than proving that difference.\""
            ), witness.id, opponent.id, "weak opponent witness")
        return cls._variant((
            f"{witness.name} rolls a coin across their knuckles and calls first wager to anyone listening.",
            f"{witness.name} immediately asks the room who wants odds and who has coin.",
            f"{witness.name} studies both of you, then quietly names an opening wager."
        ), witness.id, opponent.id, "even witness")

    @staticmethod
    def _condition(fighter: Human, player: bool) -> str:
        ratio = fighter.current_health / max(fighter.max_health, 1)
        subject = "You are" if player else f"{fighter.name} is"
        if ratio > 0.75:
            state = "steady and largely unhurt"
        elif ratio > 0.4:
            state = "bloodied but firm on your feet" if player else "bloodied but firm on their feet"
        elif ratio > 0.15:
            state = "hurt and breathing hard"
        else:
            state = "barely standing"
        return f"{subject} {state} ({fighter.current_health}/{fighter.max_health} health)."

    @staticmethod
    def _room_hint(game, scene: Scene) -> str:
        if scene in (game.rooms["arena_gate"], game.rooms["gallery"]) and game.active_bout is not None:
            return (
                f"{game.active_bout.first.name} and {game.active_bout.second.name} are fighting "
                "on the sands now. Type 'watch' to follow the live bout."
            )
        hints = {
            game.rooms["stable"]: "Your footchest waits beside your pallet. Here you can 'rest' immediately for modest recovery or 'talk' to a fighter from the roster.",
            game.rooms["market"]: "The merchant will show his stock if you type 'market'.",
            game.rooms["training"]: "The practice post is free. Type 'train' to use it.",
            game.rooms["infirmary"]: "An empty cot and skilled attendants offer substantially better recovery when you 'rest'.",
            game.rooms["arena_gate"]: "The bout board lists the 'schedule' and 'roster'. Called fighters enter with 'fight'.",
            game.rooms["gallery"]: "The sacred sands lie below, open to every gaze."
        }
        return hints.get(scene, "")

    @staticmethod
    def _join_names(values: list[str]) -> str:
        if len(values) == 1:
            return values[0]
        if len(values) == 2:
            return " and ".join(values)
        return ", ".join(values[:-1]) + f", and {values[-1]}"

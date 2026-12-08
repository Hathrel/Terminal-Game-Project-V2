# Playable MVP Decisions

This document records the concrete defaults used to turn the prospective design notes into a playable simulator. Values remain intentionally centralized and replaceable as playtesting produces better evidence.

## Combat

Combat resolves accuracy, the prepared defensive reaction, ordinary evasion, shield, damage mitigation, and knockout in that order.

- Accuracy is `d30 + weapon attack + Dexterity modifier` against `10 + Agility modifier + equipment defense`.
- Dodge chance is `Agility × 2 - armor mitigation`, bounded from 0% through 35%.
- Defending adds 3 to the attack target and then permits one declared reaction. Dodge adds 10 percentage points to dodge chance and raises its cap to 45%. Parry uses an equipped weapon to turn aside a landed attack, with a chance of `10 + Dexterity × 2 + Luck`, capped at 45%. Riposte has a lower `5 + Dexterity + Agility + Luck` chance, capped at 35%; success prevents the strike and knocks the attacker's main-hand weapon into carried inventory.
- Counter answers the first attack avoided during that round with one immediate strike. It rolls `d15 + weapon attack + Dexterity modifier` instead of the normal d30 and cannot produce a second attack or a chain of counters.
- A disarmed fighter attacks with fists until spending a later primary action to recover and mechanically re-equip the exact dropped weapon. Disarmed state and the weapon's identity persist in saves.
- A defending gladiator may block with a functioning shield. Agility and Luck can independently produce an instinctive shield-block attempt when a shield is actually equipped.
- Damage is the weapon damage roll plus its base damage and the Strength modifier, followed by flat armor mitigation. A landed, unblocked attack deals at least one damage.
- A finishing blow has a 15% chance to be lethal. Otherwise it leaves the defender alive at one HP and unconscious, producing a knockout. Death is permanent: attribute growth cannot restore health to a dead entity, and loading an early affected save reconciles recorded deaths before placing anyone in the world.
- Blunt weapon knockout rolls remain independent finishing opportunities. A functioning helmet can negate them according to material.
- Successful weapon hits consume weapon durability. Successful shield blocks and helmet saves consume the relevant defensive item's durability. Broken equipment provides no protection and cannot be newly equipped.

The current 100-fight Bronze Dagger baseline averages about 5.9 rounds: 65 knockouts, 23 yields, and 12 deaths. This is a starting point, not a claim of final balance.

## Careers and simulation

- Victors receive 70 XP and 35 coins. Losers receive 30 XP and 10 coins; yielding reduces the loser's award to 15 XP and 5 coins.
- Every consecutive victory adds 15 coins to that gladiator's public streak purse. The next fighter to defeat them claims the entire accumulated purse in addition to the normal winner award; that defeat resets the loser's streak and purse to zero. The victorious fighter simultaneously begins or extends a streak of their own. These rules are identical for player and NPC careers.
- Every new fighter begins unarmed. Generated NPCs use berserker, cowardly, opportunistic, or balanced tendencies and must earn or buy their equipment under the same rules as the player.
- A new career begins with eight active gladiators including the player. Eight is the arena owner's preferred population, not a cap. Recruitment begins at 2% there and follows `2 + 3 × shortage²` as the active population falls, capped at 95%. Above eight, an ordinary arrival always retains a 1% chance.
- A successful recruitment round adds one gladiator and may add up to three more. Follow-up arrivals are increasingly likely while the population remains below eight, but a second arrival remains possible even at or above the preferred population.
- Newcomers enter at the stable without a special announcement. Each is recorded in history and becomes apparent through normal room occupancy, movement, and activity.
- Personality is hidden simulation state. Roster, statistics, and inspection never print its label; players infer it from posture, speech, challenge decisions, defensive reactions, training, rest, and risk tolerance.
- NPCs spend attribute points using both personality and evidence from their most recent bout. Repeated misses favor Dexterity; heavy damage favors Fortitude.
- New NPCs enter at level one with the same starting equipment and rules as the player. They gain experience only by completing real training sessions and bouts in the running world.
- Training has a base award of 4 XP. The active stable's mean level is recalculated from the living, unretired roster; each level below that mean adds 1 XP and each level above subtracts 1 XP, rounded away from zero so every below-average fighter receives some bonus and every above-average fighter receives some penalty. A completed session always awards at least 1 XP. Fight awards remain 70 XP for a win, 30 for a loss, and 15 for yielding, keeping arena experience substantially more valuable than repeated dummy work.
- Each world action advances an autonomous NPC bout by three or four combat rounds. The single sacred sands can hold only that bout; later scheduled fights wait their turn.
- Only a called front pair reports to the arena gate. Fighters deeper in the queue continue training, shopping, resting, and moving normally. Once called, reporting outranks recovery: both fighters have exactly two world turns to follow connected rooms to the gate. They may enter on the deadline turn; when the following turn begins, an absent fighter takes a loss and receives no coin, experience, or annual fight credit.
- NPCs use the same connected-room movement, training awards, recovery, combat rewards, equipment economy, and progression rules as the player. A scheduled fighter walks one room connection per turn to the arena gate and leaves a completed bout through that same gate.
- The arena master schedules two compulsory cards per season, at turns 5 and 15. Pairing weighs visible condition, effective stats, equipment, competitive balance, streak interest, recent matchups, and neglected careers. These cards go ahead of exhibitions but never interrupt a live bout; a displaced called exhibition remains queued and receives a fresh two-turn reporting window when it returns to the front.
- Resting on a stable pallet restores `25 + Fortitude` health. Infirmary attendants add 25 more health to the same rest action. The stable remains useful for manageable wounds because reaching and leaving the infirmary consumes world turns; seriously wounded NPCs make that trip for treatment.
- The equipment pool includes knives, daggers, one- and two-handed maces, one- and two-handed swords, and spears in wooden, iron, bronze, and steel versions. Every armor slot is available in leather, iron, bronze, and steel, with wooden shields as an inexpensive defensive option.
- Each market delivery draws sixteen finite offers, split between weapons and armor, from that pool. A player or NPC purchase removes the offer for everyone; a player sale returns that exact item to the racks. Unsold stock is replaced every six world turns, and stock plus its next refresh turn persist in saves.
- Market browsing, buying, selling, equipping, and inventory management are turn-free. Movement into or out of the market still advances the world, while an NPC's autonomous shopping remains that NPC's action within an already advancing world turn.
- Every living gladiator outside the sacred sands passively recovers 1 health whenever the world advances. This recovery is intentionally silent; active combatants instead use combat-round recovery.
- Personality changes decisions, not mechanical rewards. Fighters who fall behind favor real training sessions or seek opponents near their own level. A refusal places that specific challenger-target pair on cooldown; unanswered player offers lapse when the fighters separate.
- NPC opponent selection weighs level distance, visible health, both fighters' equipped combat value, and the target's streak purse. Opportunists place the greatest value on bounty money, cowardly fighters the least, and no purse can bypass the existing two-level candidate boundary, a personality-scaled hopeless equipment mismatch, or the target's right to refuse. Challenge responses apply that same visible-equipment judgment.
- Crowd sounds heard elsewhere in the complex are generated only by resolved strikes, equipment failures, knockouts, yields, deaths, and results from the bout actually occupying the sands.
- Any gladiator physically in the gallery earns one base XP after each four resolved rounds they witness, capped at three base XP for the entire bout. When the bout ends, each spectator who earned base XP makes one ordinary rare Luck roll; serendipity adds `Luck × 10` XP and is the only exception to the base cap.
- Gallery wagers are attached to the live bout, whether or not the player is one of its fighters. A spectator may place or increase one wager, cannot change the backed fighter, pays the stake immediately, and receives twice the stake after a correct prediction. Leaving the gallery does not cancel a wager or require returning to collect it; settlement follows the bettor, and a bookmaker's runner informs the player of either a payout or a loss. The actual combat result settles player and NPC wagers alike. Cowardly fighters visit the gallery most often; opportunists also look for favorable odds, while every personality may watch or wager while idle.
- Physical age follows broad stages instead of a straight annual penalty: youth is slightly disadvantaged, ages 24-34 receive a prime bonus, ages 35-39 return to neutral, and decline then widens across five-year bands. The physical modifier affects maximum health, accuracy, damage, initiative, defense, dodge, parry, and riposte.
- From age 50, NPCs reconsider retirement on each birthday rather than being forced out. Annual retirement chances are 25% for berserkers, 75% for cowardly fighters, 60% for opportunists, and 50% for balanced fighters. Cowardly and opportunistic NPCs may still purchase freedom from age 35 when they can afford it.
- An active fighter who does not retire faces annual natural mortality beginning at age 55: 2% through 59, 6% through 64, 14% through 69, 28% through 74, 45% through 79, and 65% thereafter. The same physical age curve and natural mortality apply to the player; NPCs differ only by making their own retirement decision.
- Retired and dead careers remain queryable, and natural deaths are recorded in the death log and personal history.

## Time, history, and retirement

- A season lasts twenty out-of-combat action equivalents. Four seasons make an eighty-turn year, leaving room for connected-room travel, equipment, recovery, and the finite arena schedule.
- Watching an autonomous bout resolves exactly one combat round. After three or four observed rounds, one world turn passes; ordinary overworld actions still pass one full turn and accelerate the live bout by three or four rounds to keep both clocks synchronized.
- Annual archive quotas are calibrated to the measured throughput of the single sands: 3 fights for a spring entrant, 2 for summer, 2 for autumn, and 1 for winter. An accepted bout still in the queue—or already underway—adds one provisional commitment credit when the year closes. Completing it satisfies that old-year credit without counting again in the new year; forfeiting it revokes the provisional credit. Missing the adjusted quota permanently removes archive eligibility.
- Each unique gladiator who refuses a fighter's challenge during that calendar year reduces the challenger's archive quota by one, to a minimum requirement of one completed fight. Repeated refusals by the same opponent do not stack. The rule applies equally to NPC careers, but autonomous challenge selection never reads or rewards refusal progress, preventing deliberate quota farming.
- Version-one through version-three saves were judged against arena quotas the finite schedule could not reliably supply. On first load under the corrected throughput-based standard, living active careers regain eligibility; dead and retired historical records are not rewritten.
- Freedom costs 20 coins for each year below age 50 and is free from age 50 onward.
- Match, arrival, training, purchase, sale, and retirement events remain in the persistent world log even when a gladiator dies, retires, or loses archive eligibility.
- Player death ends the current career. Player retirement also ends the active career while preserving its save and history for New Game+.

## Persistence boundary

JSON saves preserve the calendar, identities, roster, names, ages, attributes, progression, health and permanent-death state, career records, money, carried and equipped item instances, durability, disarmed-weapon state, market stock and refresh timing, locations, event history, retirement state, archive eligibility, annual unique-refusal and carried-commitment state, arena authority and reporting deadlines, active-bout observation cadence, spectator progress, live wagers, challenge cooldowns, and unanswered player challenges.

## World presentation

- Every room owns an optional static description alongside its name. Occupancy, exits, seasonal details, and command hints remain dynamic and are composed when the player looks or enters.
- The narration layer reads world and combat state but does not mutate either. Humans therefore have no dependency on rooms, and combat resolution has no dependency on terminal prose.
- Combat descriptions vary from structured attack results, including accuracy, evasion, blocking, damage severity, armor absorption, knockouts, equipment breakage, and the final outcome. Variation is derived from recorded bout values so seeded fights remain reproducible.

## Interfaces and diagnostics

- Pygame owns the default event loop and renders styled, scalable text without changing simulation rules. The legacy terminal loop remains available with `--terminal`.
- Starting a new career draws an unused Roman-themed player name from the same expanded pool used by NPCs. Pygame places it in the editable name field; the terminal uses it when the name prompt is left blank.
- Every terminal command and alias has a graphical route. Look, help, remote stat sheets, archived inspection, named history, filtered logs, equipment removal, and all combat reactions are available without a text prompt.
- The graphical room frame reserves a scrollable rail for every NPC gladiator physically present. Their names are also highlighted click targets wherever they occur in visible room prose. Both routes open a contextual menu containing the nearby-only actions, complete inspection and history, valid challenges, and current room actions such as Rest, Train, Market, Watch, Schedule, and entering a called bout.
- Player-issued challenges resolve through one interface-independent action and one shared narration path. The terminal prints that exchange while Pygame holds it in a focused answer panel, including the gladiator's direct words, inferred temperament, bystander response, and resulting schedule position.
- Pygame combat advances one shared-engine round per click. Every three or four combat rounds advance one world turn, exactly as in terminal combat.
- The main menu owns save discovery and file management. Loading cards expose name, record, age, level, and active, retired, or dead status without loading the world into play.
- Legacy `savegame.json` migration records a private receipt in the managed save directory. This preserves the original terminal save while ensuring that a managed copy explicitly deleted by the player is not resurrected on later startups.
- New Game+ requires a living retired player. It preserves career progression and inventory, resets age and transient state, and creates higher-level peers in a fresh world.
- Rotating application and combat logs capture reproducible seeds and structured mechanics separately from player-facing world history. Logging can be disabled without changing the simulation.

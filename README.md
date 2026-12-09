# Gladiator Simulator

A persistent gladiator simulation in which the player and autonomous NPCs use the same combat, equipment, movement, progression, aging, and career rules. Pygame now provides the primary presentation while the complete text interface remains available.

## Running the game

Use Python 3.11 through 3.13. Install the graphical dependency, then launch the game:

```powershell
python -m pip install -r requirements.txt
python main.py
```

The package entry point is equivalent:

```powershell
python -m game
```

The graphical client is mouse-first. Its main menu provides New Game, Load Game, New Game+, save-file management, settings, and access to the current career. Save cards show the gladiator's name, record, age, level, and career status. Saves live in `saves/`; an existing `savegame.json` is migrated into that library once and left untouched. Removing the managed copy does not import it again on a later startup.

Run the preserved terminal client with:

```powershell
python main.py --terminal
```

The terminal explains its commands through `help`. Both interfaces operate on the same simulation and persistence code. A normal career moves between the stable, market, training yard, infirmary, arena gate, sacred sands, and spectator gallery.

## Graphical interface

- Room prose, ambient activity, combat narration, and the world ledger appear in a scrollable parchment-style narrative panel.
- Every terminal action has a clickable counterpart. This includes looking around or at a nearby fighter, talking, full equipment removal, filtered match and death logs, named career histories, and inspection of active, retired, or dead gladiators.
- The room screen keeps a scrollable **Here With You** rail beside the prose. Nearby names are also highlighted inside the narration; either name opens the same context menu for Look, Talk, Stats/Inspect, History, Challenge, and actions supplied by the current room.
- Issuing a challenge opens a focused answer panel. The opponent's spoken acceptance or refusal, behavioral tells, witness reactions, and scheduling text are generated from the same resolved interaction and narration used by the terminal client.
- Long rosters, inventories, market lists, schedules, challenge lists, histories, and world logs scroll with the mouse wheel.
- Settings control fullscreen mode, text size, gradual text reveal, and debug logging.
- Save Files can load, rename, duplicate, or delete career ledgers.
- New Game+ accepts a living retired player, keeps their attributes, level, equipment, wealth, and record, resets their age, and builds a new stable of stronger peers.
- New Game pre-populates the editable name field with a fresh Roman-themed name instead of reusing a fixed default. The terminal prompt supplies the same kind of randomized default when left blank.

## Core commands

- Move with `north`, `south`, `east`, `west`, `up`, and `down`.
- Use `roster`, `challenge <name>`, `accept <name>`, and `decline <name>` to negotiate bouts.
- Use `schedule` to follow the finite arena queue, `watch` at the gate or gallery, and `fight` when your bout is called. In the gallery, `wager <fighter> <coins>` backs a live fighter or increases an existing wager.
- Use `wait` or **Wait One Turn** to advance the world without leaving your room. At the Arena Gate you can wait for your opponent to arrive, then enter your called bout.
- During combat, `defend` grants a second choice: prepare to `parry`, `dodge`, `riposte`, or `counter`. A successful riposte disarms the opponent, who must spend a later action to `recover` the weapon.
- Use `train` in the Training Yard and `rest` in the Stable or Infirmary.
- Use `market`, `buy <number>`, and `sell <number>` in the Equipment Market.
- Everyone enters a new career with a wooden knife, which is modestly better than fighting bare-handed. The market starts each year with 32 randomized offers. Ordinary stock follows the active stable's average level: entry gear below level 3, iron from level 3, bronze from level 5, and steel from level 8. A refresh has a 3% chance to include one item exactly two tiers above its normal pool.
- Market and inventory transactions do not consume world turns; traveling between rooms still does. NPCs buy from the same stock.
- Review `stats`, `inventory`, `equipment`, `log`, `history <name>`, or `inspect <name>`.
- Gladiator personality is never named in these views. It is expressed through decisions, dialogue, posture, and visible habits.
- Generated gladiators use three-part Roman-style names. Twelve hidden temperaments and individualized development plans produce broader differences in builds, combat choices, routines, purchases, wagers, and retirement.
- Roster ledgers show maximum health rather than private current wounds. Arena odds lock when a bout begins, determine the payout, and close to new money at the first exchange.
- Fight awards and the amount added to a winning streak's visible purse scale with the active stable's average level. Closely matched fighters produce a small additional premium. The next opponent to defeat a streaking gladiator claims the accumulated purse and resets it; NPCs consider that money alongside health, experience, and equipment when choosing challenges.
- Training starts at 4 XP. Each level below the active stable's average adds 1 XP, each level above subtracts 1, and a session always earns at least 1 XP. Actual bouts remain the primary route to rapid advancement.
- Gallery spectators earn one base XP for every four live rounds they physically watch, capped at three per bout. At the end, each qualifying spectator gets one rare chance for a `Luck × 10` serendipity bonus. Wagers pay even money, cannot switch sides once placed, and are settled from the actual result even after the bettor leaves; a runner delivers the player's payout or loss notice. NPCs use the same systems during every bout, including the player's; cautious fighters favor the gallery as a safer way to learn and earn.
- A season lasts 20 world turns. Historical eligibility asks for three bouts in a full year, then two, two, or one for later-season entrants. That quota reflects the measured throughput of one finite arena rather than an abstract calendar target. A scheduled or already-running bout counts as committed progress at the year boundary, so the queue cannot erase an active fighter's eligibility.
- Twice per season, the arena master inserts a compulsory, competitively matched bout ahead of exhibitions. Every called bout gives both fighters exactly two turns to walk to the gate; the deadline turn is usable, but the next turn records an automatic loss for an absent fighter with no coin, experience, or annual fight credit.
- Each time the arena master withdraws a called bout to make room for a compulsory card, both fighters' Hall of Legends quotas drop by one for that year, to a minimum of one required fight.
- Every unique gladiator who refuses your challenge reduces that year's historical fight quota by one, down to a minimum of one. NPC careers receive the same allowance, but their challenge AI does not consider refusal progress and therefore cannot deliberately farm it.
- The arena owner prefers eight active gladiators but imposes no cap. Recruitment probability follows a rising curve as the population falls below eight, remains possible above eight, and can bring several quiet arrivals in one world turn.
- Fighters rise into a physical prime and decline by widening age bands. NPC retirement after fifty is a choice; those who remain active can eventually die naturally.
- Allocate progression points with `spend <stat>`.
- End a career with `retire` after reaching age 50 or saving enough coins to purchase freedom.

## Verification and balancing

Run the complete test suite:

```powershell
python -m unittest discover -v
```

Run the repeatable 100-fight baseline simulation:

```powershell
python -m debugging.simulation
```

The simulation records its random seed on every combat result, making individual bouts reproducible.

## Diagnostic logs

Debug logging is enabled by default and can be toggled under Settings. Rotating logs are written to:

- `logs/gladiator.log` for application, save, scheduling, world, and UI activity.
- `logs/combat.log` for combat seeds, round choices, attack rolls, damage, defenses, and final results.

Each log rotates at roughly 1.5 MB and retains three older files. These diagnostics are separate from the in-world ledger shown to the player.

## Project structure

- `entities`, `stats`, `progression`, and `equipment` own individual model behavior.
- `world.scenes` owns room topology and entity occupancy without adding room knowledge to `Human`.
- `combat` resolves the shared player/NPC rules and emits structured attack telemetry.
- `game` coordinates locations, time, autonomous careers, history, persistence, and the independent Pygame and terminal presentations.
- `game.narration` turns room state and combat telemetry into varied prose without changing either system.
- `game.player_bout` exposes round-at-a-time combat for graphical input while using the shared combat engine.
- `game.save_library`, `game.settings`, and `game.logging_config` keep interface support outside the world model.
- `debugging.simulation` exercises combat independently from the game loop.

The speculative systems and open balance questions from `docs/` remain reference material. The implemented defaults are recorded in `docs/PLAYABLE_MVP.md`.

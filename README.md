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
- Long rosters, inventories, market lists, schedules, challenge lists, histories, and world logs scroll with the mouse wheel.
- Settings control fullscreen mode, text size, gradual text reveal, and debug logging.
- Save Files can load, rename, duplicate, or delete career ledgers.
- New Game+ accepts a living retired player, keeps their attributes, level, equipment, wealth, and record, resets their age, and builds a new stable of stronger peers.

## Core commands

- Move with `north`, `south`, `east`, `west`, `up`, and `down`.
- Use `roster`, `challenge <name>`, `accept <name>`, and `decline <name>` to negotiate bouts.
- Use `schedule` to follow the finite arena queue, `watch` at the gate or gallery, and `fight` when your bout is called.
- During combat, `defend` grants a second choice: prepare to `parry`, `dodge`, `riposte`, or `counter`. A successful riposte disarms the opponent, who must spend a later action to `recover` the weapon.
- Use `train` in the Training Yard and `rest` in the Stable or Infirmary.
- Use `market`, `buy <number>`, and `sell <number>` in the Equipment Market.
- Market and inventory transactions do not consume world turns; traveling between rooms still does.
- Review `stats`, `inventory`, `equipment`, `log`, `history <name>`, or `inspect <name>`.
- Gladiator personality is never named in these views. It is expressed through decisions, dialogue, posture, and visible habits.
- Each consecutive win adds 15 coins to that gladiator's visible streak purse. The next opponent to defeat them claims it and resets their streak; NPCs consider that money alongside health and experience when choosing challenges.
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

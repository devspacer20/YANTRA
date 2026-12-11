# Cogs & Coal

An original industrial engine-building game in Python, inspired by
*Brass: Birmingham* — canals and rails, coal/iron/beer supply chains,
merchant sales, loans, and era income — set in the fictional Ashen Valley.
No original game assets, map, or rules text are used; the setting and
simplified rules are new.

Runs on the Python standard library alone (CLI). The Pygame version
needs `pip install pygame` (or use the bundled venv, see below).

## Play

```bash
python3 main.py                     # menu: mode, opponents, difficulty
python3 main.py --mode era2 --ai 1  # straight into a game (2 eras vs 1 AI)
python3 main.py --mode era1 --ai 0  # single era, sandbox
python3 main.py --mode endless      # endless tycoon (score target 60 VP)
python3 main.py --demo --seed 42    # AI-vs-AI simulation, prints scores
python3 main.py --pygame --mode era2 --ai 1   # Doom-style 3D view (needs pygame)
```

### Pygame 3D version (raycast engine)

A first-person, Doom-like view of the valley: textured raycast walls,
chunky upscaled pixels, industry/merchant sprites, and the same rules.

```bash
sudo pacman -S python-pygame        # Arch (already installed on this machine)
# ...or pip:  pip install pygame    (on Python 3.14 use your distro package,
#                 as there is no 3.14 wheel yet)
python3 main.py --pygame --mode era2 --ai 1

# A .venv (Python 3.13 + Pygame) is also bundled and works identically:
.venv/bin/python main.py --pygame --mode era2 --ai 1
```

Controls: `WASD`/arrows move (`A`/`D` strafe) · mouse look (or `Q`/`←`/`→`
to turn) · `Shift` sprint · `E` interact at an industry/merchant/sign ·
`Tab` valley map (build links, save, restart) · number keys or clicks in
menus · `N`/`Enter` end turn · `Esc` closes menus or quits back in walk mode.

In-game: pick an action category, then an action. `Save game` writes
`savegame.json` (continue later with **Load saved game** from the menu).

## Modes

| Mode | Description |
|---|---|
| Single Era | Canal era only, then income + final scoring |
| Two Eras | Canal era → income → rail era with stronger industries → scoring |
| Endless Tycoon | Eras cycle in loops; costs rise each loop; pause each loop to continue, finish, or save. Optional VP target |

## How a turn works

You get **2 actions** per turn, and draw back up to 5 cards at the start
of your turn (hand limit 8). Most actions need a card from your hand — a
**town card** (matching town) or a **wild card** (matching industry).
Each player also has a supply of 8 industry tiles for the whole game.

- **Build industry** — pay £ and place a Mine / Ironworks / Brewery /
  Mill / Factory on a free slot in that town. Raw industries open with 1 stock.
- **Build link** — canals (Era I) or rails (Era II) between towns.
  Your *network* is every town joined by your links; resources only
  move inside it. This is the heart of the game.
- **Produce** — work an industry. Mines/ironworks/breweries are free;
  a Mill consumes 1 coal, a Factory 1 coal + 1 iron (network-wide).
- **Sell goods** — send cloth/manufactured goods along your network to an
  open merchant (Portside, Northfield, St Cuthbert's). Costs 1 beer.
  Earn £ from a falling price track + VP; the industry then flips (done).
- **Loan** — +£20 now (discard a card); −£5 income each era and −2 VP at the end. Max 3.
- **Scout** — discard 1 card, draw 2.

An era ends when the deck runs out. Income is paid per industry built,
minus loan penalties. At final scoring, unsold industries are worth
1 VP each.

## Layout

```
main.py               entry point
src/content.py        towns, links, industry slots, merchants (data only)
src/engine.py         pure rules/state machine - no I/O, fully testable
src/ai.py             heuristic opponent (easy / normal / hard)
src/cli.py            terminal UI, menus, save/load, AI-vs-AI demo
src/pygame_app.py     Doom-style raycast view over the same engine
src/raycast.py        procedural textures, town grid map, DDA raycaster
tests/test_engine.py  engine/AI unit tests (stdlib unittest)
tests/test_raycast.py raycaster/texture/map tests
```

Because the engine has no terminal/GUI code, the same game state drives
the CLI, the AI simulations, the tests, and the Pygame board.

## Tests

```bash
python3 -m unittest discover -s tests -v
python3 main.py --demo --seed 42        # full-game smoke test
```

## Roadmap ideas

- Card-saving / score-and-discard in the sell step (closer to Brass)
- More merchant towns and a shared coal/iron market track
- Raycast polish: textured floor casting, doors, more sprite variety, sound

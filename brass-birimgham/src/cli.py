"""Terminal UI for Cogs & Coal. All rendering/input lives here."""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

from .ai import DIFFICULTIES, choose_action, take_ai_turn
from .content import (
    EDGE_BY_ID, INDUSTRIES, MERCHANT_BY_ID, SLOT_BY_ID, SLOTS_BY_TOWN,
    TOWNS, LOAN_AMOUNT,
)
from .engine import Action, GameState

SAVE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "savegame.json")

CATEGORIES = [
    ("sell", "Sell goods"),
    ("build_industry", "Build an industry"),
    ("build_link", "Build a canal/rail link"),
    ("produce", "Produce (work an industry)"),
    ("loan", f"Take a loan (+£{LOAN_AMOUNT})"),
    ("scout", "Scout (discard 1, draw 2)"),
    ("pass", "Pass"),
]
MODE_LABEL = {"era1": "Single Era (canals)", "era2": "Two Eras (canals, then rails)",
              "endless": "Endless Tycoon"}


# ---------------------------------------------------------------------------
# Labels / rendering
# ---------------------------------------------------------------------------
def action_label(st: GameState, a: Action) -> str:
    p = st.current
    card = next((c for c in p.hand if c.id == a.card_id), None)
    card_s = f" [{card.label}]" if card else ""
    if a.type == "build_industry":
        s = SLOT_BY_ID[a.slot_id]
        return f"Build {INDUSTRIES[s.kind][0]} {'I' * s.level} in {TOWNS[s.town].name} (-£{st.industry_cost(s.id)}){card_s}"
    if a.type == "build_link":
        e = EDGE_BY_ID[a.edge_id]
        return f"Build {a.link_kind} {TOWNS[e.a].name} - {TOWNS[e.b].name} (-£{st.link_cost(e.id, a.link_kind)}){card_s}"
    if a.type == "produce":
        t = st.tile_by_id(a.tile_id)
        needs = ", ".join(f"{n} {r}" for r, n in st.production_needs(t).items())
        return f"Produce {t.resource} at {t.describe()} in {TOWNS[t.town].name}" + (f" (uses {needs})" if needs else "") + card_s
    if a.type == "sell":
        t = st.tile_by_id(a.tile_id)
        m = st.merchant_by_id(a.merchant_id)
        return (f"Sell {t.resource} from {TOWNS[t.town].name} to merchant in {TOWNS[m.town].name} "
                f"(+£{st.price_for(t.resource)}, +{m.vp + t.vp_value()} VP; uses 1 beer){card_s}")
    if a.type == "loan":
        return f"Take a loan (+£{LOAN_AMOUNT}; discard {card.label if card else 'a card'}; -£5 income per era, -2 VP)"
    if a.type == "scout":
        return f"Scout: discard {card.label if card else 'a card'}, draw 2"
    if a.type == "pass":
        return f"Pass" + (f" (discard {card.label})" if card else "")
    return a.type


def _tile_lines(st: GameState) -> list[str]:
    lines = []
    for tid, town in TOWNS.items():
        parts = []
        for t in st.tiles:
            if t.town == tid:
                owner = st.players[t.owner].name.split()[0]
                parts.append(f"{t.describe()} ({owner})")
        merchants = []
        for m in st.merchants:
            if m.town == tid:
                state = "SOLD" if m.filled_by is not None else "open"
                merchants.append(f"merchant[{m.goods}:{state}]")
        slots = f" slots:{len(SLOTS_BY_TOWN.get(tid, []))}"
        lines.append(f"  {town.name:<14}{slots} " + ("; ".join(parts + merchants) if parts or merchants else "-"))
    return lines


def render(st: GameState, brief: bool = False) -> str:
    mode_s = MODE_LABEL[st.mode]
    head = (f"=== Cogs & Coal | {mode_s} | Era {st.era}"
            + (f" | Loop {st.loop_num}" if st.mode == "endless" else "")
            + f" | Deck {len(st.deck)} | Turn {st.turns_taken + 1} ===")
    out = [head]
    for p in st.players:
        mark = ">>" if p.idx == st.current_idx and st.phase == "playing" else "  "
        ai = " [AI]" if p.is_ai else ""
        out.append(f"{mark} {p.name:<14}{ai} money £{p.money:<4} VP {p.vp:<3} loans {p.loans} "
                   f"cards {len(p.hand)}")
    cur = st.current
    out.append(f"Current: {cur.name} - actions left: {st.actions_left}")
    out.append(f"Hand: " + (", ".join(c.label for c in cur.hand) or "(empty)"))
    if not brief:
        out.append("Valley:")
        out.extend(_tile_lines(st))
        links = []
        for l in st.links:
            e = EDGE_BY_ID[l.edge_id]
            who = st.players[l.owner].name.split()[0]
            links.append(f"{l.kind} {TOWNS[e.a].name}-{TOWNS[e.b].name}({who})")
        out.append("Links: " + (", ".join(links) or "none"))
        out.append(f"Prices now: cloth £{st.price_for('cloth')}, manufactured £{st.price_for('manufactured')}")
    out.append("Recent:")
    for line in st.logs[-4:]:
        out.append(f"  {line}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------
def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print("\n(interrupted - your game is not saved unless you saved it)")
        raise SystemExit(0)


def choose(prompt: str, options: list[str]) -> int:
    for i, o in enumerate(options, 1):
        print(f"  {i}. {o}")
    while True:
        raw = ask(f"{prompt} [1-{len(options)}]: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("Please enter a number from the list.")


def save_game(st: GameState) -> None:
    with open(SAVE_PATH, "w", encoding="utf-8") as fh:
        json.dump(st.to_dict(), fh, indent=1)
    print(f"Saved to {SAVE_PATH}")


def load_game() -> GameState | None:
    if not os.path.exists(SAVE_PATH):
        print("No save file found.")
        return None
    with open(SAVE_PATH, encoding="utf-8") as fh:
        return GameState.from_dict(json.load(fh))


# ---------------------------------------------------------------------------
# Turn flow
# ---------------------------------------------------------------------------
def human_turn(st: GameState) -> None:
    while st.actions_left > 0 and st.phase == "playing":
        print(render(st))
        legal = st.legal_actions()
        if not legal:
            print("No legal actions - passing automatically.")
            break
        present = [(k, label) for k, label in CATEGORIES if any(a.type == k for a in legal)]
        options = [label for _, label in present] + ["Save game", "Save & quit"]
        idx = choose(f"{st.current.name}, choose an action type ({st.actions_left} left)", options)
        if options[idx] == "Save game":
            save_game(st)
            continue
        if options[idx] == "Save & quit":
            save_game(st)
            raise SystemExit(0)
        cat = present[idx][0]
        acts = [a for a in legal if a.type == cat]
        j = choose("Choose:", [action_label(st, a) for a in acts])
        st.apply_action(acts[j])
        print(f">> {st.logs[-1]}")
        time.sleep(0.15)


def run_game(st: GameState, difficulty: str = "normal", slow: bool = True) -> None:
    rng = random.Random((st.seed or 0) + 999)
    guard = 0
    while st.phase != "game_over":
        guard += 1
        if guard > 2000:
            print("Turn limit reached - ending game.")
            st._finish_game()
            break
        if st.phase == "endless_choice":
            print(render(st))
            if st.endless_target_vp and max(p.vp for p in st.players) >= st.endless_target_vp:
                print(f"Score target reached ({st.endless_target_vp} VP)!")
            idx = choose("Endless mode: what next?", [
                "Continue to the next loop",
                "Finish here and see final scores",
                "Save & quit",
            ])
            if idx == 0:
                st.continue_endless()
                print(st.logs[-1])
                continue
            if idx == 1:
                st.finish_endless()
                break
            save_game(st)
            return
        if st.current.is_ai:
            def announce(state, action):
                if slow:
                    print(f">> {state.logs[-1]}")
                    time.sleep(0.3)
            print(render(st, brief=True))
            take_ai_turn(st, difficulty, rng, announce=announce)
            if st.phase == "playing" and st.actions_left == 0:
                st.advance_turn()
        else:
            human_turn(st)
            if st.phase == "playing":
                st.advance_turn()
        if st.phase == "endless_choice":
            continue
    print("\n" + render(st, brief=True))
    print("\nFinal scores:")
    for i, r in enumerate(st.scores(), 1):
        s = st.players[r["idx"]].stats
        print(f"  {i}. {r['name']:<16} {r['score']} VP  (built {s['built']}, sold {s['sold']}, "
              f"links {s['links']}, produced {s['produced']}, £{r['money']})")


def run_demo(seed: int | None = None, mode: str = "era2", players: int = 2,
             difficulty: str = "normal") -> GameState:
    """AI-vs-AI simulation (also used as a smoke test)."""
    names = ["Ada Ashworth", "Bruno Grime", "Celia Foundry"][:players]
    st = GameState.new_game(mode=mode, num_ai=players - 1, names=names, seed=seed)
    for p in st.players:
        p.is_ai = True
    rng = random.Random((seed or 0) + 999)
    guard = 0
    while st.phase != "game_over" and guard < 5000:
        guard += 1
        if st.phase == "endless_choice":
            if st.loop_num >= 3:
                st.finish_endless()
            else:
                st.continue_endless()
            continue
        take_ai_turn(st, difficulty, rng)
        if st.phase == "playing" and st.actions_left == 0:
            st.advance_turn()
    return st


HOW_TO_PLAY = """
HOW TO PLAY - Cogs & Coal (Ashen Valley, early steam age)
Goal: build industries, connect your network, sell goods, win VP.

Each turn you have 2 actions, and draw back up to 5 cards at the start
of your turn (hand limit 8; each player has 8 industry tiles per game).
Most actions need a card: a town card (matching town) or a wild card
(matching industry type).

  Build industry  Pay £, place on a free slot in that town. Mines,
                  Ironworks and Breweries open with 1 stock. Stronger
                  slots become available in Era II.
  Build link      Canals in Era I, rails in Era II. Your network = all
                  towns joined by YOUR links. Resources only move
                  inside your network.
  Produce         Work an industry: mine/iron/brewery are free; a mill
                  uses 1 coal; a factory uses 1 coal + 1 iron (from
                  your network).
  Sell goods      Send cloth/manufactured goods along your network to an
                  open merchant (Portside / Northfield / St Cuthbert's).
                  Uses 1 beer. Earn £ (falling price track) + VP, and
                  the industry is finished (flipped).
  Loan            +£20 now (discard a card); -£5 income each era, -2 VP at the end. Max 3.
  Scout           Discard 1 card, draw 2.

Era ends when the deck runs out: everyone collects income per industry,
then Era II (rails + stronger slots) or final scoring. Unsold industries
are worth 1 VP each at the end.
"""


# ---------------------------------------------------------------------------
def new_game_menu() -> tuple[GameState, str]:
    mode = ["era1", "era2", "endless"][
        choose("Choose a mode", [MODE_LABEL[m] for m in ("era1", "era2", "endless")])]
    num_ai = choose("AI opponents", ["None (sandbox)", "1 opponent", "2 opponents"])
    difficulty = "normal"
    if num_ai > 0:
        difficulty = DIFFICULTIES[choose("AI difficulty", ["Easy", "Normal", "Hard"])]
    seed_raw = ask("Seed (blank = random): ")
    seed = int(seed_raw) if seed_raw.lstrip("-").isdigit() else random.randint(0, 10 ** 9)
    target = None
    if mode == "endless":
        t = ask("Endless score target VP (blank = 60): ")
        target = int(t) if t.isdigit() else 60
    st = GameState.new_game(mode=mode, num_ai=num_ai, seed=seed, endless_target_vp=target)
    print(f"\nMode {MODE_LABEL[mode]}, AI difficulty {difficulty}, seed {seed}.")
    return st, difficulty


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cogs & Coal - industrial engine game (CLI)")
    ap.add_argument("--demo", action="store_true", help="run an AI-vs-AI simulation and exit")
    ap.add_argument("--mode", choices=["era1", "era2", "endless"], default=None)
    ap.add_argument("--ai", type=int, choices=[0, 1, 2], default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--players", type=int, choices=[1, 2, 3], default=2, help="players in --demo")
    ap.add_argument("--difficulty", choices=list(DIFFICULTIES), default="normal")
    ap.add_argument("--pygame", action="store_true", help="launch the Pygame view (needs pygame)")
    args = ap.parse_args(argv)

    if args.demo:
        st = run_demo(seed=args.seed if args.seed is not None else 42,
                      mode=args.mode or "era2", players=args.players,
                      difficulty=args.difficulty)
        for i, r in enumerate(st.scores(), 1):
            print(f"{i}. {r['name']}: {r['score']} VP (built {r['built']}, £{r['money']})")
        print("phase:", st.phase, "| turns:", st.turns_taken)
        return 0

    if args.pygame:
        from .pygame_app import main as pygame_main
        return pygame_main(mode=args.mode or "era2", num_ai=1 if args.ai is None else args.ai,
                           seed=args.seed, difficulty=args.difficulty)

    if args.mode:
        st = GameState.new_game(mode=args.mode, num_ai=1 if args.ai is None else args.ai,
                                seed=args.seed)
        run_game(st, difficulty=args.difficulty)
        return 0

    print("Cogs & Coal - build, connect, sell. (Inspired by Brass: Birmingham.)")
    while True:
        options = ["New game"]
        if os.path.exists(SAVE_PATH):
            options.append("Load saved game")
        options += ["AI-vs-AI demo", "How to play", "Play Pygame version", "Quit"]
        idx = choose("Main menu", options)
        choice = options[idx]
        if choice == "Quit":
            return 0
        if choice == "How to play":
            print(HOW_TO_PLAY)
            continue
        if choice == "AI-vs-AI demo":
            seed = random.randint(0, 10 ** 9)
            st = run_demo(seed=seed, mode="era2", players=2)
            for r in st.scores():
                print(f"  {r['name']}: {r['score']} VP")
            continue
        if choice == "Play Pygame version":
            from .pygame_app import main as pygame_main
            pygame_main(mode="era2", num_ai=1, seed=None, difficulty="normal")
            continue
        if choice == "Load saved game":
            st = load_game()
            if st is None:
                continue
            print(f"Loaded {MODE_LABEL[st.mode]} game, era {st.era}, loop {st.loop_num}.")
            run_game(st)
            continue
        st, difficulty = new_game_menu()
        run_game(st, difficulty=difficulty)
    return 0


if __name__ == "__main__":
    sys.exit(main())

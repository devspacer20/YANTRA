"""Heuristic AI: scores every legal action and picks a good one.

Difficulty changes how much noise is added to the scores:
  easy   - noisy, sometimes loan-shy / random-ish
  normal - mostly best move, small noise
  hard   - exact best move, slightly more willing to borrow
"""
from __future__ import annotations

import random

from .content import INDUSTRIES, MERCHANT_BY_ID, SLOT_BY_ID, TOWNS
from .engine import Action, GameState

DIFFICULTIES = ("easy", "normal", "hard")

_TOWN_VALUE = {   # rough desirability of connecting to / building in a town
    "portside": 14, "ironhaven": 12, "millford": 11, "foundry_row": 11,
    "northfield": 10, "coalwick": 9, "brewton": 8, "stcuthberts": 7,
}


def _own_tiles(st: GameState, idx: int):
    return [t for t in st.tiles if t.owner == idx]


def _has_kind(st: GameState, idx: int, kind: str) -> bool:
    return any(t.kind == kind for t in _own_tiles(st, idx))


def _comp_kinds(st: GameState, idx: int, town: str) -> set[str]:
    """Industry kinds I own inside town's current network component."""
    comp = st.component(idx, town)
    return {t.kind for t in _own_tiles(st, idx) if t.town in comp and not t.flipped}


def _comp_has_open_merchant(st: GameState, idx: int, town: str, goods: str | None = None) -> bool:
    comp = st.component(idx, town)
    return any(m.filled_by is None and m.town in comp and (goods is None or m.goods == goods)
               for m in st.merchants)


def _ready_to_sell(st: GameState, idx: int) -> bool:
    """A goods tile with beer + matching open merchant in its component."""
    for t in _own_tiles(st, idx):
        if t.kind in ("mill", "factory") and t.on_tile > 0 and not t.flipped:
            if st.resource_in_network(idx, t.town, "beer") >= 1 and \
                    _comp_has_open_merchant(st, idx, t.town, t.resource):
                return True
    return False


def _link_merge_score(st: GameState, idx: int, edge) -> float:
    """Value of merging the two network components this link would join."""
    comp_a, comp_b = st.component(idx, edge.a), st.component(idx, edge.b)
    if comp_a == comp_b:
        return -80.0                      # redundant: already one network
    tiles = _own_tiles(st, idx)

    def info(comp):
        ts = [t for t in tiles if t.town in comp]
        return {
            "kinds": {t.kind for t in ts if not t.flipped},
            "goods": any(t.kind in ("mill", "factory") and t.on_tile > 0 and not t.flipped for t in ts),
            "has_tiles": bool(ts),
            "merchant": any(m.filled_by is None and m.town in comp for m in st.merchants),
            "beer_stock": sum(t.resources.get("beer", 0) for t in ts),
        }

    ia, ib = info(comp_a), info(comp_b)
    score = 4.0
    # Goods on one side, merchant on the other: a sale becomes possible.
    if (ia["goods"] and ib["merchant"]) or (ib["goods"] and ia["merchant"]):
        score += 42
    # Goods on one side, beer (or a brewery) on the other.
    if (ia["goods"] and (ib["beer_stock"] > 0 or "brewery" in ib["kinds"])) or \
       (ib["goods"] and (ia["beer_stock"] > 0 or "brewery" in ia["kinds"])):
        score += 26
    # Mills/factories on one side, raw suppliers on the other.
    if (ia["kinds"] & {"mill", "factory"} and ib["kinds"] & {"mine", "ironworks", "brewery"}) or \
       (ib["kinds"] & {"mill", "factory"} and ia["kinds"] & {"mine", "ironworks", "brewery"}):
        score += 22
    if ia["has_tiles"] and ib["has_tiles"]:
        score += 8
    if (ia["merchant"] or ib["merchant"]) and (ia["has_tiles"] or ib["has_tiles"]):
        score += 8
    return score


def _score(st: GameState, idx: int, a: Action, difficulty: str) -> float:
    p = st.players[idx]
    tiles = _own_tiles(st, idx)

    if a.type == "sell":
        tile = st.tile_by_id(a.tile_id)
        merchant = st.merchant_by_id(a.merchant_id)
        if tile is None or merchant is None:
            return -999
        return 100 + st.price_for(tile.resource) + (merchant.vp + tile.vp_value()) * 3

    if a.type == "produce":
        tile = st.tile_by_id(a.tile_id)
        if tile is None:
            return -999
        if tile.kind == "brewery":
            # Beer matters most when a goods tile in this component is waiting to sell.
            comp = st.component(idx, tile.town)
            waiting_here = any(t.kind in ("mill", "factory") and t.on_tile > 0 and not t.flipped
                               and t.town in comp for t in tiles)
            waiting_any = any(t.kind in ("mill", "factory") and t.on_tile > 0 and not t.flipped
                              for t in tiles)
            if waiting_here:
                return 62
            return 30 if waiting_any else 18
        if tile.kind in ("mine", "ironworks"):
            comp = st.component(idx, tile.town)
            hungry_here = any(t.kind in ("mill", "factory") and not t.flipped
                              and t.on_tile < t.capacity() and t.town in comp for t in tiles)
            hungry_any = any(t.kind in ("mill", "factory") and not t.flipped
                             and t.on_tile < t.capacity() for t in tiles)
            if hungry_here:
                return 55
            return 25 if hungry_any else 12
        # mill / factory: best when this component has beer + a matching merchant
        beer = st.resource_in_network(idx, tile.town, "beer")
        merchant_here = _comp_has_open_merchant(st, idx, tile.town, tile.resource)
        if beer >= 1 and merchant_here:
            return 72
        if beer >= 1:
            return 48
        if merchant_here:
            return 42
        return 28

    if a.type == "build_industry":
        slot = SLOT_BY_ID[a.slot_id]
        kind = slot.kind
        score = 26 + slot.level * 4 - st.industry_cost(slot.id) // 2
        score += _TOWN_VALUE.get(slot.town, 5) // 3
        comp_kinds = _comp_kinds(st, idx, slot.town)   # what I already have in this network
        goods_producers = [t for t in tiles if t.kind in ("mill", "factory") and not t.flipped]
        # Build supply chains inside one network, not scattered empires.
        # Completing a missing link in the chain matters most of all.
        if kind == "brewery":
            if goods_producers and not _has_kind(st, idx, "brewery"):
                score += 38                      # no beer = no sales, ever
            elif comp_kinds & {"mill", "factory"}:
                beer_here = st.resource_in_network(idx, slot.town, "beer")
                score += 10 if beer_here < 2 else 2
            elif not _has_kind(st, idx, "brewery"):
                score += 6
        elif kind == "mine":
            if goods_producers and not _has_kind(st, idx, "mine"):
                score += 38                      # no coal = mills/factories idle
            elif comp_kinds & {"mill", "factory"}:
                coal_here = st.resource_in_network(idx, slot.town, "coal")
                score += 16 if "mine" not in comp_kinds else (10 if coal_here == 0 else 2)
            elif _has_kind(st, idx, "mill") or _has_kind(st, idx, "factory"):
                score += 8
        elif kind == "ironworks":
            if _has_kind(st, idx, "factory") and not _has_kind(st, idx, "ironworks"):
                score += 34
            elif "factory" in comp_kinds:
                score += 16 if "ironworks" not in comp_kinds else 2
            elif _has_kind(st, idx, "factory"):
                score += 8
        elif kind == "mill":
            if "brewery" in comp_kinds:
                score += 14
            if "mine" in comp_kinds:
                score += 8
            elif goods_producers and not _has_kind(st, idx, "mine"):
                score -= 8
            if _comp_has_open_merchant(st, idx, slot.town, "cloth"):
                score += 12
        elif kind == "factory":
            if "brewery" in comp_kinds:
                score += 14
            if "mine" in comp_kinds:
                score += 6
            if "ironworks" in comp_kinds:
                score += 6
            for needed in ("mine", "ironworks", "brewery"):
                if not _has_kind(st, idx, needed):
                    score -= 6                   # factories need the whole chain
            if _comp_has_open_merchant(st, idx, slot.town, "manufactured"):
                score += 12
        return score

    if a.type == "build_link":
        from .content import EDGE_BY_ID
        edge = EDGE_BY_ID[a.edge_id]
        score = _link_merge_score(st, idx, edge)
        score -= st.link_cost(edge.id, a.link_kind or "canal") // 2
        return score

    if a.type == "loan":
        # Loan discards a card too, so only borrow when genuinely short of cash,
        # and prefer scouting/selling your way out of trouble first.
        if p.money <= 2:
            return 6 if difficulty == "hard" else -1
        if p.money <= 6:
            return -12 if difficulty == "hard" else -20
        return -60

    if a.type == "scout":
        # Goods are ready to sell but the right card is missing: go find it.
        if _ready_to_sell(st, idx):
            return 52
        return 6 if len(p.hand) <= 2 else -2

    if a.type == "pass":
        return -20

    return 0


def choose_action(st: GameState, difficulty: str = "normal",
                  rng: random.Random | None = None) -> Action | None:
    """Return the AI's chosen action for the current player, or None."""
    actions = st.legal_actions()
    if not actions:
        return None
    rng = rng or random.Random()
    scored = [(_score(st, st.current_idx, a, difficulty), a) for a in actions]
    if difficulty == "easy":
        scored = [(s + rng.uniform(-28, 28), a) for s, a in scored]
        scored.sort(key=lambda x: -x[0])
        top = [a for _, a in scored[: max(1, len(scored) // 4)]]
        return rng.choice(top)
    if difficulty == "normal":
        scored = [(s + rng.uniform(-6, 6), a) for s, a in scored]
    scored.sort(key=lambda x: -x[0])
    return scored[0][1]


def take_ai_turn(st: GameState, difficulty: str = "normal",
                 rng: random.Random | None = None, announce=None) -> None:
    """Play all remaining actions for the current (AI) player."""
    rng = rng or random.Random(st.seed)
    guard = 0
    while st.actions_left > 0 and st.phase == "playing" and guard < 10:
        guard += 1
        action = choose_action(st, difficulty, rng)
        if action is None:
            break
        st.apply_action(action)
        if announce:
            announce(st, action)

"""Cogs & Coal engine: pure game rules with no terminal/GUI I/O.

A state is built with GameState.new_game(...) and driven by:
  legal_actions(state) -> list[Action]
  apply_action(state, action)
  advance_turn(state)
The CLI (src/cli.py) and the Pygame view (src/pygame_app.py) are thin
renderers over this module, and src/ai.py picks from legal_actions.
State serialises to/from a plain dict (JSON) for save files.
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import asdict, dataclass, field

from .content import (
    ACTIONS_PER_TURN,
    HAND_LIMIT,
    CLOTH_PRICES,
    EDGES,
    EDGE_BY_ID,
    INDUSTRIES,
    LOAN_AMOUNT,
    LOAN_INCOME_PENALTY,
    LOAN_MAX,
    LOAN_VP_PENALTY,
    MANUFACTURED_PRICES,
    MERCHANTS,
    MERCHANT_BY_ID,
    RESOURCE_FOR_KIND,
    RAW_KINDS,
    SLOTS,
    SLOT_BY_ID,
    START_HAND,
    START_MONEY,
    TILE_LIMIT,
    TOWNS,
)

MODES = ("era1", "era2", "endless")


# ---------------------------------------------------------------------------
# Cards / actions / entities
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Card:
    id: str
    kind: str        # "town" or "wild"
    target: str      # town id, or industry kind for wild cards

    @property
    def label(self) -> str:
        if self.kind == "town":
            return TOWNS[self.target].name
        return f"*{INDUSTRIES[self.target][0]}*"


@dataclass(frozen=True)
class Action:
    type: str                      # build_link, build_industry, produce, sell, loan, scout, pass
    card_id: str | None = None
    town_id: str | None = None
    slot_id: str | None = None
    tile_id: int | None = None
    merchant_id: str | None = None
    edge_id: str | None = None
    link_kind: str | None = None   # "canal" / "rail"


@dataclass
class Player:
    idx: int
    name: str
    is_ai: bool = False
    money: int = START_MONEY
    vp: int = 0
    loans: int = 0
    hand: list[Card] = field(default_factory=list)
    stats: dict = field(default_factory=lambda: {"built": 0, "sold": 0, "links": 0, "produced": 0})


@dataclass
class Tile:
    id: int
    owner: int
    town: str
    kind: str
    level: int
    slot_id: str
    era_built: int
    resources: dict = field(default_factory=dict)   # coal/iron/beer or cloth/manufactured on this tile
    flipped: bool = False                            # sold -> scored, no longer producible

    @property
    def resource(self) -> str:
        return RESOURCE_FOR_KIND[self.kind]

    @property
    def on_tile(self) -> int:
        return self.resources.get(self.resource, 0)

    def capacity(self) -> int:
        if self.kind in RAW_KINDS:
            return 3 if self.level == 1 else 4
        return 2 if self.level == 1 else 3

    def income(self) -> int:
        return INDUSTRIES[self.kind][3] + (self.level - 1)

    def vp_value(self) -> int:
        return INDUSTRIES[self.kind][4] + (self.level - 1)

    def describe(self) -> str:
        roman = {1: "I", 2: "II", 3: "III"}[self.level]
        flip = " (sold)" if self.flipped else ""
        return f"{INDUSTRIES[self.kind][0]} {roman}{flip} [{self.on_tile} {self.resource}]"


@dataclass
class BuiltLink:
    edge_id: str
    kind: str        # canal / rail
    owner: int


@dataclass
class MerchantState:
    id: str
    filled_by: int | None = None

    @property
    def dfn(self):
        return MERCHANT_BY_ID[self.id]

    @property
    def town(self) -> str:
        return self.dfn.town

    @property
    def goods(self) -> str:
        return self.dfn.goods

    @property
    def vp(self) -> int:
        return self.dfn.vp


# ---------------------------------------------------------------------------
# Game state
# ---------------------------------------------------------------------------
@dataclass
class GameState:
    mode: str = "era2"
    era: int = 1
    loop_num: int = 1
    endless_target_vp: int | None = None
    players: list[Player] = field(default_factory=list)
    deck: list[Card] = field(default_factory=list)
    discard: list[Card] = field(default_factory=list)
    current_idx: int = 0
    actions_left: int = ACTIONS_PER_TURN
    tiles: list[Tile] = field(default_factory=list)
    links: list[BuiltLink] = field(default_factory=list)
    merchants: list[MerchantState] = field(default_factory=list)
    sold_cloth: int = 0
    sold_manufactured: int = 0
    next_tile_id: int = 1
    turns_taken: int = 0
    phase: str = "playing"          # playing | endless_choice | game_over
    logs: list[str] = field(default_factory=list)
    seed: int | None = None

    # -- construction -------------------------------------------------------
    @classmethod
    def new_game(cls, mode: str = "era2", num_ai: int = 1, names: list[str] | None = None,
                 seed: int | None = None, endless_target_vp: int | None = 60,
                 human_names: list[str] | None = None) -> "GameState":
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r} (expected one of {MODES})")
        if not (0 <= num_ai <= 2):
            raise ValueError("num_ai must be 0, 1 or 2")
        rng = random.Random(seed)
        all_names = names or ["You", "Mrs. Ashworth", "Mr. Grime"]
        players = []
        for i in range(1 + num_ai):
            players.append(Player(idx=i, name=all_names[i], is_ai=(i > 0)))
        st = cls(mode=mode, era=1, loop_num=1,
                 endless_target_vp=endless_target_vp if mode == "endless" else None,
                 players=players, seed=seed)
        st.deck = build_deck(1, rng, len(players))
        st.merchants = [MerchantState(m.id) for m in MERCHANTS]
        for p in players:
            st._draw(p, START_HAND)
        st.log(f"Welcome to the Ashen Valley. {players[0].name} takes the first turn.")
        return st

    # -- small helpers ------------------------------------------------------
    def log(self, msg: str) -> None:
        self.logs.append(msg)
        if len(self.logs) > 400:
            self.logs = self.logs[-400:]

    @property
    def current(self) -> Player:
        return self.players[self.current_idx]

    @property
    def game_over(self) -> bool:
        return self.phase == "game_over"

    def tile_by_id(self, tile_id: int) -> Tile | None:
        for t in self.tiles:
            if t.id == tile_id:
                return t
        return None

    def occupied_slots(self) -> set[str]:
        return {t.slot_id for t in self.tiles}

    def merchant_by_id(self, mid: str) -> MerchantState | None:
        for m in self.merchants:
            if m.id == mid:
                return m
        return None

    def loop_scale(self) -> int:
        """Extra cost per endless loop beyond the first."""
        return (self.loop_num - 1) if self.mode == "endless" else 0

    def industry_cost(self, slot_id: str) -> int:
        slot = SLOT_BY_ID[slot_id]
        return INDUSTRIES[slot.kind][2] + (slot.level - 1) * 3 + self.loop_scale()

    def link_cost(self, edge_id: str, link_kind: str) -> int:
        edge = EDGE_BY_ID[edge_id]
        base = edge.canal_cost if link_kind == "canal" else edge.rail_cost
        return base + self.loop_scale()

    def price_for(self, goods: str) -> int:
        if goods == "cloth":
            sold, track = self.sold_cloth, CLOTH_PRICES
        else:
            sold, track = self.sold_manufactured, MANUFACTURED_PRICES
        return track[min(sold, len(track) - 1)]

    # -- cards --------------------------------------------------------------
    def _draw(self, player: Player, n: int) -> int:
        drawn = 0
        while n > 0 and self.deck and len(player.hand) < HAND_LIMIT:
            player.hand.append(self.deck.pop())
            n -= 1
            drawn += 1
        return drawn

    def _draw_up_to(self, player: Player, target: int) -> int:
        return self._draw(player, max(0, target - len(player.hand)))

    def _discard_card(self, player: Player, card_id: str) -> Card:
        for i, c in enumerate(player.hand):
            if c.id == card_id:
                self.discard.append(player.hand.pop(i))
                return self.discard[-1]
        raise ValueError(f"{player.name} does not hold card {card_id}")

    def _find_card(self, player: Player, town: str | None = None, kind: str | None = None) -> Card | None:
        if town:
            for c in player.hand:
                if c.kind == "town" and c.target == town:
                    return c
        if kind:
            for c in player.hand:
                if c.kind == "wild" and c.target == kind:
                    return c
        return None

    def _card_for(self, player: Player, town: str | None, kind: str | None) -> Card | None:
        """Town card preferred, then a matching wild industry card."""
        return self._find_card(player, town=town) or self._find_card(player, kind=kind)

    def _card_for_link(self, player: Player, edge) -> Card | None:
        return (self._find_card(player, town=edge.a)
                or self._find_card(player, town=edge.b)
                or next((c for c in player.hand if c.kind == "wild"), None))

    # -- network ------------------------------------------------------------
    def network(self, owner: int) -> dict[str, set[str]]:
        adj: dict[str, set[str]] = {t: set() for t in TOWNS}
        for link in self.links:
            if link.owner == owner:
                e = EDGE_BY_ID[link.edge_id]
                adj[e.a].add(e.b)
                adj[e.b].add(e.a)
        return adj

    def component(self, owner: int, town: str) -> set[str]:
        adj = self.network(owner)
        seen, q = {town}, deque([town])
        while q:
            cur = q.popleft()
            for nb in adj[cur]:
                if nb not in seen:
                    seen.add(nb)
                    q.append(nb)
        return seen

    def tiles_in_network(self, owner: int, town: str) -> list[Tile]:
        comp = self.component(owner, town)
        return [t for t in self.tiles if t.owner == owner and t.town in comp]

    def resource_in_network(self, owner: int, town: str, resource: str) -> int:
        return sum(t.resources.get(resource, 0)
                   for t in self.tiles_in_network(owner, town)
                   if t.resource == resource)

    def consume_from_network(self, owner: int, town: str, resource: str, amount: int) -> None:
        if self.resource_in_network(owner, town, resource) < amount:
            raise ValueError(f"not enough {resource} in {self.players[owner].name}'s network at {TOWNS[town].name}")
        for t in sorted(self.tiles_in_network(owner, town), key=lambda x: x.id):
            if amount == 0:
                break
            if t.resource != resource:
                continue
            take = min(amount, t.resources.get(resource, 0))
            if take:
                t.resources[resource] -= take
                amount -= take

    def linked_edges(self) -> set[str]:
        return {l.edge_id for l in self.links}

    # -- production / sale helpers -----------------------------------------
    def production_needs(self, tile: Tile) -> dict[str, int]:
        """Resources consumed from the network to produce one unit on `tile`."""
        if tile.kind == "mill":
            return {"coal": 1}
        if tile.kind == "factory":
            return {"coal": 1, "iron": 1}
        return {}

    def can_produce(self, tile: Tile) -> bool:
        if tile.flipped or tile.on_tile >= tile.capacity():
            return False
        return all(self.resource_in_network(tile.owner, tile.town, r) >= n
                   for r, n in self.production_needs(tile).items())

    def can_sell(self, tile: Tile, merchant: MerchantState) -> bool:
        if tile.flipped or tile.on_tile < 1:
            return False
        if merchant.filled_by is not None or merchant.goods != tile.resource:
            return False
        if merchant.town not in self.component(tile.owner, tile.town):
            return False
        return self.resource_in_network(tile.owner, tile.town, "beer") >= 1

    # -- legal actions ------------------------------------------------------
    def legal_actions(self, player_idx: int | None = None) -> list[Action]:
        if self.phase != "playing":
            return []
        idx = self.current_idx if player_idx is None else player_idx
        if idx != self.current_idx:
            return []
        p = self.players[idx]
        out: list[Action] = []

        # Build industry (respecting each player's tile supply)
        occupied = self.occupied_slots()
        owned = sum(1 for t in self.tiles if t.owner == idx)
        for slot in SLOTS:
            if slot.id in occupied or slot.era > self.era or owned >= TILE_LIMIT:
                continue
            if p.money < self.industry_cost(slot.id):
                continue
            card = self._card_for(p, slot.town, slot.kind)
            if card:
                out.append(Action("build_industry", card.id, town_id=slot.town,
                                  slot_id=slot.id))

        # Build link
        built = self.linked_edges()
        link_kind = "canal" if self.era == 1 else "rail"
        for edge in EDGES:
            if edge.id in built:
                continue
            if p.money < self.link_cost(edge.id, link_kind):
                continue
            card = self._card_for_link(p, edge)
            if card:
                out.append(Action("build_link", card.id, town_id=edge.a,
                                  edge_id=edge.id, link_kind=link_kind))

        # Produce / sell on own tiles
        for tile in self.tiles:
            if tile.owner != idx or tile.flipped:
                continue
            if self.can_produce(tile):
                card = self._card_for(p, tile.town, tile.kind)
                if card:
                    out.append(Action("produce", card.id, town_id=tile.town, tile_id=tile.id))
            if tile.on_tile >= 1 and tile.kind in ("mill", "factory"):
                for m in self.merchants:
                    if self.can_sell(tile, m):
                        card = (self._find_card(p, town=m.town)
                                or self._find_card(p, town=tile.town)
                                or self._find_card(p, kind=tile.kind))
                        if card:
                            out.append(Action("sell", card.id, town_id=tile.town,
                                              tile_id=tile.id, merchant_id=m.id))

        # Loan (requires discarding a card) / scout / pass
        if p.loans < LOAN_MAX and p.hand:
            out.append(Action("loan", p.hand[0].id))
        if p.hand:
            out.append(Action("scout", p.hand[0].id))
            out.append(Action("pass", p.hand[0].id))
        else:
            out.append(Action("pass"))
        return out

    # -- applying actions ---------------------------------------------------
    def apply_action(self, action: Action) -> None:
        if self.phase != "playing":
            raise ValueError(f"game is not in a playable phase (phase={self.phase})")
        if self.actions_left <= 0:
            raise ValueError("no actions left this turn; call advance_turn()")
        p = self.current
        t = action.type

        if t == "loan":
            if p.loans >= LOAN_MAX:
                raise ValueError("loan limit reached")
            if not action.card_id:
                raise ValueError("taking a loan requires discarding a card")
            self._discard_card(p, action.card_id)
            p.loans += 1
            p.money += LOAN_AMOUNT
            self.log(f"{p.name} takes a loan (+£{LOAN_AMOUNT}, {p.loans} loan(s)).")

        elif t == "scout":
            if not action.card_id:
                raise ValueError("scout requires a card to discard")
            self._discard_card(p, action.card_id)
            self._draw(p, 2)
            self.log(f"{p.name} scouts the markets (discard 1, draw 2).")

        elif t == "pass":
            if action.card_id:
                self._discard_card(p, action.card_id)
            self.log(f"{p.name} passes.")

        elif t == "build_industry":
            slot = SLOT_BY_ID.get(action.slot_id or "")
            if slot is None:
                raise ValueError("choose a valid industry slot")
            if slot.id in self.occupied_slots():
                raise ValueError(f"{TOWNS[slot.town].name} slot is already occupied")
            if slot.era > self.era:
                raise ValueError("that industry is not available yet (later era)")
            cost = self.industry_cost(slot.id)
            if p.money < cost:
                raise ValueError(f"not enough money (need £{cost})")
            if sum(1 for x in self.tiles if x.owner == p.idx) >= TILE_LIMIT:
                raise ValueError(f"industry tile supply exhausted (max {TILE_LIMIT})")
            if not action.card_id:
                raise ValueError("building requires a card")
            self._discard_card(p, action.card_id)
            p.money -= cost
            tile = Tile(id=self.next_tile_id, owner=p.idx, town=slot.town, kind=slot.kind,
                        level=slot.level, slot_id=slot.id, era_built=self.era)
            self.next_tile_id += 1
            if slot.kind in RAW_KINDS:      # mines/ironworks/breweries open with 1 stock
                tile.resources[tile.resource] = 1
            self.tiles.append(tile)
            p.stats["built"] += 1
            article = "an" if tile.describe()[0] in "AEIOU" else "a"
            self.log(f"{p.name} builds {article} {tile.describe()} in {TOWNS[slot.town].name} (-£{cost}).")

        elif t == "build_link":
            edge = EDGE_BY_ID.get(action.edge_id or "")
            if edge is None:
                raise ValueError("choose a valid link")
            if edge.id in self.linked_edges():
                raise ValueError("that link is already built")
            want = "canal" if self.era == 1 else "rail"
            if action.link_kind != want:
                raise ValueError(f"in era {self.era} you build {want}s")
            cost = self.link_cost(edge.id, want)
            if p.money < cost:
                raise ValueError(f"not enough money (need £{cost})")
            if not action.card_id:
                raise ValueError("building a link requires a card")
            self._discard_card(p, action.card_id)
            p.money -= cost
            self.links.append(BuiltLink(edge.id, want, p.idx))
            p.stats["links"] += 1
            self.log(f"{p.name} builds a {want} {TOWNS[edge.a].name} - {TOWNS[edge.b].name} (-£{cost}).")

        elif t == "produce":
            tile = self.tile_by_id(action.tile_id or -1)
            if tile is None or tile.owner != p.idx:
                raise ValueError("choose one of your own industries")
            if not self.can_produce(tile):
                raise ValueError(f"cannot produce here (full, sold, or missing inputs)")
            if not action.card_id:
                raise ValueError("producing requires a card")
            self._discard_card(p, action.card_id)
            for r, n in self.production_needs(tile).items():
                self.consume_from_network(p.idx, tile.town, r, n)
            tile.resources[tile.resource] = tile.on_tile + 1
            p.stats["produced"] += 1
            self.log(f"{p.name} produces 1 {tile.resource} at the {INDUSTRIES[tile.kind][0]} "
                     f"in {TOWNS[tile.town].name} (now {tile.on_tile}).")

        elif t == "sell":
            tile = self.tile_by_id(action.tile_id or -1)
            merchant = self.merchant_by_id(action.merchant_id or "")
            if tile is None or tile.owner != p.idx:
                raise ValueError("choose one of your own mills/factories")
            if merchant is None:
                raise ValueError("choose a merchant")
            if not self.can_sell(tile, merchant):
                raise ValueError("cannot sell there (no goods, no beer, not connected, or merchant full)")
            if not action.card_id:
                raise ValueError("selling requires a card")
            self._discard_card(p, action.card_id)
            self.consume_from_network(p.idx, tile.town, "beer", 1)
            tile.resources[tile.resource] -= 1
            price = self.price_for(tile.resource)
            gained_vp = merchant.vp + tile.vp_value()
            p.money += price
            p.vp += gained_vp
            merchant.filled_by = p.idx
            tile.flipped = True
            if tile.resource == "cloth":
                self.sold_cloth += 1
            else:
                self.sold_manufactured += 1
            p.stats["sold"] += 1
            self.log(f"{p.name} sells {tile.resource} in {TOWNS[merchant.town].name} "
                     f"(+£{price}, +{gained_vp} VP).")

        else:
            raise ValueError(f"unknown action type {t!r}")

        self.actions_left -= 1

    # -- turn / era flow ----------------------------------------------------
    def advance_turn(self) -> None:
        if self.phase != "playing":
            raise ValueError(f"cannot advance turn in phase {self.phase}")
        self.turns_taken += 1
        if not self.deck:
            self._end_era()
            return
        self.current_idx = (self.current_idx + 1) % len(self.players)
        self.actions_left = ACTIONS_PER_TURN
        self._draw_up_to(self.current, START_HAND)

    def _end_era(self) -> None:
        self.log(f"--- End of era {self.era}" + (f", loop {self.loop_num} ---" if self.mode == "endless" else " ---"))
        for p in self.players:
            gross = sum(t.income() for t in self.tiles if t.owner == p.idx)
            net = gross - p.loans * LOAN_INCOME_PENALTY
            p.money = max(0, p.money + net)
            self.log(f"Income: {p.name} earns £{gross}"
                     + (f" (loans -£{p.loans * LOAN_INCOME_PENALTY})" if p.loans else "")
                     + f" -> £{p.money}.")

        if self.mode == "era1" or (self.mode == "era2" and self.era == 2):
            self._finish_game()
            return

        # Move to the next era (era2 game), or next loop for endless.
        nxt = (self.current_idx + 1) % len(self.players)
        if self.mode == "endless":
            self.loop_num += 1
            self.era = 2 if self.era == 1 else 1
        else:
            self.era = 2
        rng = random.Random(f"{self.seed}-{self.mode}-{self.loop_num}-{self.era}")
        self.deck = build_deck(self.era, rng, len(self.players))
        self.discard = []
        self.merchants = [MerchantState(m.id) for m in MERCHANTS]
        self.sold_cloth = 0
        self.sold_manufactured = 0
        self.current_idx = nxt
        self.actions_left = ACTIONS_PER_TURN
        for p in self.players:
            self._draw(p, max(0, START_HAND - len(p.hand)))
        if self.mode == "endless":
            self.phase = "endless_choice"
            self.log(f"Loop {self.loop_num} begins: era {self.era}. Costs rise by £{self.loop_scale()}.")
        else:
            self.log("Era II: canals stand, now build rails and grander works.")

    def continue_endless(self) -> None:
        if self.phase != "endless_choice":
            raise ValueError("not at an endless-mode stopping point")
        self.phase = "playing"
        self.log("The valley invests onward into the next loop.")

    def finish_endless(self) -> None:
        if self.phase != "endless_choice":
            raise ValueError("not at an endless-mode stopping point")
        self._finish_game()

    def _finish_game(self) -> None:
        self.phase = "game_over"
        rows = self.scores()
        self.log("--- Final scoring ---")
        for r in rows:
            self.log(f"{r['name']}: {r['score']} VP "
                     f"({r['vp']} + £{r['money']} + {r['built']} industries "
                     f"- {r['loan_penalty']} loan VP).")
        names = ", ".join(r["name"] for r in rows if r["score"] == rows[0]["score"])
        self.log(f"Winner: {names} with {rows[0]['score']} VP!")

    def scores(self) -> list[dict]:
        rows = []
        for p in self.players:
            unflipped = sum(1 for t in self.tiles if t.owner == p.idx and not t.flipped)
            loan_pen = p.loans * LOAN_VP_PENALTY
            rows.append({
                "idx": p.idx, "name": p.name, "vp": p.vp, "money": p.money,
                "built": sum(1 for t in self.tiles if t.owner == p.idx),
                "unflipped": unflipped, "loan_penalty": loan_pen,
                "score": p.vp + unflipped - loan_pen,
            })
        return sorted(rows, key=lambda r: (-r["score"], -r["money"], r["idx"]))

    # -- serialisation ------------------------------------------------------
    def to_dict(self) -> dict:
        data = asdict(self)
        data["version"] = 1
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "GameState":
        players = []
        for pd in data["players"]:
            hand = [Card(**c) for c in pd.pop("hand")]
            players.append(Player(hand=hand, **pd))
        tiles = [Tile(**t) for t in data["tiles"]]
        links = [BuiltLink(**l) for l in data["links"]]
        merchants = [MerchantState(**m) for m in data["merchants"]]
        deck = [Card(**c) for c in data["deck"]]
        discard = [Card(**c) for c in data["discard"]]
        data = {k: v for k, v in data.items()
                if k not in ("players", "tiles", "links", "merchants", "deck", "discard", "version")}
        st = cls(**data)
        st.players, st.tiles, st.links = players, tiles, links
        st.merchants, st.deck, st.discard = merchants, deck, discard
        return st


def build_deck(era: int, rng: random.Random, num_players: int = 2) -> list[Card]:
    """Deck is the era clock: big enough that a drawn-up hand keeps flowing."""
    cards: list[Card] = []
    town_copies = (8 if era == 1 else 7) + 2 * (num_players - 1)
    wild_copies = 4
    for town_id in TOWNS:
        for i in range(town_copies):
            cards.append(Card(f"e{era}-{town_id}-{i}", "town", town_id))
    for kind in INDUSTRIES:
        for i in range(wild_copies):
            cards.append(Card(f"e{era}-wild-{kind}-{i}", "wild", kind))
    rng.shuffle(cards)
    return cards

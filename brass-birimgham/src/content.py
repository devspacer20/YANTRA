"""Original content data for Cogs & Coal.

Everything here is data only: towns, links, industry slots and merchants.
The engine (src/engine.py) contains the rules that operate on this data.
Setting is fictional: the Ashen Valley in the early industrial age.
"""
from __future__ import annotations

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Industries
# ---------------------------------------------------------------------------
# kind -> (display name, produced resource/good, base build cost, income, VP when sold)
INDUSTRIES = {
    "mine":      ("Coal Mine",  "coal",          4, 2, 1),
    "ironworks": ("Ironworks",  "iron",          6, 3, 2),
    "brewery":   ("Brewery",    "beer",          5, 2, 1),
    "mill":      ("Cotton Mill", "cloth",        7, 3, 2),
    "factory":   ("Factory",    "manufactured",  9, 4, 3),
}

RAW_KINDS = {"mine", "ironworks", "brewery"}          # store coal/iron/beer
GOOD_KINDS = {"mill": "cloth", "factory": "manufactured"}
RESOURCE_FOR_KIND = {k: v[1] for k, v in INDUSTRIES.items()}

# Merchant price tracks (price falls as more of that good is sold this era).
CLOTH_PRICES = [7, 6, 5, 4, 3, 2]
MANUFACTURED_PRICES = [11, 9, 7, 6, 4, 3]

LOAN_AMOUNT = 20
LOAN_MAX = 3
LOAN_INCOME_PENALTY = 5     # per loan, each income phase
LOAN_VP_PENALTY = 2         # per loan, at final scoring
START_MONEY = 30
START_HAND = 5
ACTIONS_PER_TURN = 2
TILE_LIMIT = 8   # each player's industry tile supply for the whole game
HAND_LIMIT = 8   # scouting/drawing can never take a hand past this


@dataclass(frozen=True)
class Town:
    id: str
    name: str
    x: int          # board coords 0..1000 / 0..700 (used by the Pygame view)
    y: int
    blurb: str


TOWNS = {
    "coalwick": Town("coalwick", "Coalwick", 120, 170,
                     "Coal seams under every cottage."),
    "ironhaven": Town("ironhaven", "Ironhaven", 380, 130,
                      "Forges that never fully cool."),
    "northfield": Town("northfield", "Northfield", 690, 120,
                       "Hill farms turned factory town."),
    "millford": Town("millford", "Millford", 210, 390,
                     "Waterwheels on the Ashen river."),
    "foundry_row": Town("foundry_row", "Foundry Row", 520, 330,
                        "Smoke, sparks and shareholders."),
    "brewton": Town("brewton", "Brewton", 830, 290,
                    "More barrels than people."),
    "portside": Town("portside", "Portside", 330, 610,
                     "Barges in, cloth and goods out."),
    "stcuthberts": Town("stcuthberts", "St Cuthbert's", 720, 580,
                        "An old abbey town learning steam."),
}
TOWN_LIST = list(TOWNS.values())
MERCHANT_TOWNS = {"portside", "northfield", "stcuthberts"}


@dataclass(frozen=True)
class Edge:
    id: str
    a: str
    b: str
    canal_cost: int
    rail_cost: int


EDGES = [
    Edge("coalwick_ironhaven", "coalwick", "ironhaven", 3, 5),
    Edge("coalwick_millford", "coalwick", "millford", 3, 5),
    Edge("ironhaven_northfield", "ironhaven", "northfield", 3, 5),
    Edge("ironhaven_millford", "ironhaven", "millford", 2, 4),
    Edge("ironhaven_foundry", "ironhaven", "foundry_row", 3, 5),
    Edge("northfield_brewton", "northfield", "brewton", 3, 5),
    Edge("northfield_foundry", "northfield", "foundry_row", 2, 4),
    Edge("millford_foundry", "millford", "foundry_row", 3, 5),
    Edge("millford_portside", "millford", "portside", 3, 5),
    Edge("foundry_brewton", "foundry_row", "brewton", 3, 5),
    Edge("foundry_stcuthberts", "foundry_row", "stcuthberts", 3, 6),
    Edge("brewton_stcuthberts", "brewton", "stcuthberts", 3, 5),
    Edge("portside_stcuthberts", "portside", "stcuthberts", 3, 5),
    Edge("portside_foundry", "portside", "foundry_row", 4, 6),
]
EDGE_BY_ID = {e.id: e for e in EDGES}


@dataclass(frozen=True)
class Slot:
    id: str
    town: str
    kind: str
    level: int      # I, II or III
    era: int        # earliest era in which it can be built (1 or 2)


SLOTS = [
    # Coalwick — coal country
    Slot("coalwick_mine1", "coalwick", "mine", 1, 1),
    Slot("coalwick_mine2", "coalwick", "mine", 2, 2),
    Slot("coalwick_iron1", "coalwick", "ironworks", 1, 1),
    # Ironhaven — heavy industry hub
    Slot("ironhaven_iron1", "ironhaven", "ironworks", 1, 1),
    Slot("ironhaven_factory1", "ironhaven", "factory", 1, 1),
    Slot("ironhaven_mine2", "ironhaven", "mine", 2, 2),
    Slot("ironhaven_factory2", "ironhaven", "factory", 2, 2),
    # Northfield — merchant town of the hills
    Slot("northfield_mine1", "northfield", "mine", 1, 1),
    Slot("northfield_brewery1", "northfield", "brewery", 1, 1),
    Slot("northfield_mill2", "northfield", "mill", 2, 2),
    # Millford — textile town
    Slot("millford_mill1", "millford", "mill", 1, 1),
    Slot("millford_mill2", "millford", "mill", 2, 2),
    Slot("millford_brewery1", "millford", "brewery", 1, 1),
    # Foundry Row — the industrial heart
    Slot("foundry_iron2", "foundry_row", "ironworks", 2, 2),
    Slot("foundry_factory1", "foundry_row", "factory", 1, 1),
    Slot("foundry_factory3", "foundry_row", "factory", 3, 2),
    # Brewton — beer and cloth
    Slot("brewton_brewery1", "brewton", "brewery", 1, 1),
    Slot("brewton_brewery2", "brewton", "brewery", 2, 2),
    Slot("brewton_mill1", "brewton", "mill", 1, 1),
    # Portside — the great merchant port
    Slot("portside_brewery1", "portside", "brewery", 1, 1),
    Slot("portside_factory1", "portside", "factory", 1, 1),
    Slot("portside_mill2", "portside", "mill", 2, 2),
    # St Cuthbert's — late bloomer
    Slot("stc_mine1", "stcuthberts", "mine", 1, 1),
    Slot("stc_iron2", "stcuthberts", "ironworks", 2, 2),
    Slot("stc_brewery2", "stcuthberts", "brewery", 2, 2),
]
SLOT_BY_ID = {s.id: s for s in SLOTS}
SLOTS_BY_TOWN = {}
for _s in SLOTS:
    SLOTS_BY_TOWN.setdefault(_s.town, []).append(_s)


@dataclass(frozen=True)
class MerchantDef:
    id: str
    town: str
    goods: str      # "cloth" or "manufactured"
    vp: int


MERCHANTS = [
    MerchantDef("port_cloth_a", "portside", "cloth", 3),
    MerchantDef("port_cloth_b", "portside", "cloth", 2),
    MerchantDef("port_manuf_a", "portside", "manufactured", 4),
    MerchantDef("north_manuf_a", "northfield", "manufactured", 3),
    MerchantDef("north_cloth_a", "northfield", "cloth", 2),
    MerchantDef("stc_cloth_a", "stcuthberts", "cloth", 2),
]
MERCHANT_BY_ID = {m.id: m for m in MERCHANTS}

"""Doom-style raycaster world for Cogs & Coal (pure logic, no pygame import).

Textures are generated as plain pixel lists, the town map is a grid built
from src/content.py, and raycasting follows the classic DDA algorithm.
src/pygame_app.py turns these into surfaces and handles input.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .content import (
    INDUSTRIES,
    MERCHANTS,
    SLOTS_BY_TOWN,
    TOWNS,
)

TEX_SIZE = 64
GRID_W, GRID_H = 32, 24

# Wall texture ids (grid cell values > 0 are solid textured walls)
TEX_BRICK = 1
TEX_STONE = 2
TEX_TIMBER = 3
TEX_IRON = 4
TEX_WAREHOUSE = 5
TEX_ROCK = 6

TOWN_TEXTURE = {
    "coalwick": TEX_STONE,
    "ironhaven": TEX_BRICK,
    "northfield": TEX_TIMBER,
    "millford": TEX_BRICK,
    "foundry_row": TEX_IRON,
    "brewton": TEX_TIMBER,
    "portside": TEX_WAREHOUSE,
    "stcuthberts": TEX_STONE,
}

_BASE_COLOURS = {
    "brick": (138, 84, 68),
    "stone": (128, 124, 112),
    "timber": (116, 84, 56),
    "iron": (72, 72, 84),
    "warehouse": (104, 98, 88),
    "rock": (98, 94, 88),
}
TEXTURE_KINDS = ["brick", "stone", "timber", "iron", "warehouse", "rock"]


def _clamp(v: int) -> int:
    return max(0, min(255, v))


def shade_rd(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return (_clamp(int(rgb[0] * factor)), _clamp(int(rgb[1] * factor)), _clamp(int(rgb[2] * factor)))


def make_texture(kind: str, size: int = TEX_SIZE, seed: int = 7) -> list[list[tuple[int, int, int]]]:
    """Generate one gritty pixel texture as rows of RGB tuples (deterministic)."""
    if kind not in _BASE_COLOURS:
        raise ValueError(f"unknown texture kind {kind!r}")
    rng = random.Random(f"{kind}-{seed}")
    base = _BASE_COLOURS[kind]
    rows: list[list[tuple[int, int, int]]] = []
    for y in range(size):
        row = []
        for x in range(size):
            v = rng.randint(-15, 15)
            r, g, b = base[0] + v, base[1] + v, base[2] + v
            if kind == "brick":
                mortar = (y % 16 < 2) or (((x + (y // 16) * 16) % 32) < 2)
                if mortar:
                    r, g, b = 62, 50, 46
            elif kind == "stone":
                mortar = (y % 16 < 2) or (((x + (y // 16) * 8) % 24) < 2)
                if mortar:
                    r, g, b = 74, 70, 62
            elif kind == "timber":
                if x % 16 == 0:
                    r, g, b = 58, 40, 26
                if y in range(6, 11) or y in range(30, 35) or y in range(56, 61):
                    r, g, b = shade_rd((r, g, b), 0.62)
            elif kind == "iron":
                if x % 32 == 0 or y % 32 == 0:
                    r, g, b = 34, 34, 40
                if rng.random() < 0.025:      # rust bloom
                    r, g, b = 128, 72, 44
            elif kind == "warehouse":
                if y % 8 == 0:
                    r, g, b = shade_rd((r, g, b), 0.7)
                if 24 <= x < 42 and y >= 26:  # loading door
                    r, g, b = 52, 44, 38
            elif kind == "rock":
                if rng.random() < 0.08:
                    f = rng.choice([0.72, 1.3])
                    r, g, b = shade_rd((r, g, b), f)
            row.append((_clamp(r), _clamp(g), _clamp(b)))
        rows.append(row)
    return rows


def shade_texture(rows, factor: float):
    return [[shade_rd(px, factor) for px in row] for row in rows]


# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------
@dataclass
class WorldMap:
    grid: list[list[int]]                       # grid[y][x], 0 = open
    width: int = GRID_W
    height: int = GRID_H
    town_pos: dict = None                        # town id -> (cell_x, cell_y)
    spawn: tuple = (0.5, 0.5)                    # world coords (cell + 0.5)

    def cell(self, x: int, y: int) -> int:
        if x < 0 or y < 0 or x >= self.width or y >= self.height:
            return TEX_ROCK
        return self.grid[y][x]


def town_cell(town) -> tuple[int, int]:
    x = int(round(2 + (town.x / 1000) * (GRID_W - 5)))
    y = int(round(2 + (town.y / 700) * (GRID_H - 5)))
    return (max(2, min(GRID_W - 3, x)), max(2, min(GRID_H - 3, y)))


def build_world(seed: int = 1234) -> WorldMap:
    grid = [[0] * GRID_W for _ in range(GRID_H)]
    town_pos = {tid: town_cell(t) for tid, t in TOWNS.items()}
    spawn_cell = town_pos["ironhaven"]

    def rect_free(x0, y0, w, h):
        for yy in range(y0, y0 + h):
            for xx in range(x0, x0 + w):
                if not (0 <= xx < GRID_W and 0 <= yy < GRID_H) or grid[yy][xx]:
                    return False
                for (tx, ty) in town_pos.values():
                    if abs(xx - tx) <= 2 and abs(yy - ty) <= 2:   # keep plazas clear
                        return False
        return True

    offsets = [(-5, -4), (3, -5), (-6, 1), (4, 2), (-3, 5), (2, 5), (-6, -1), (5, -2)]
    for tid, (cx, cy) in town_pos.items():
        rng = random.Random(f"{tid}-buildings-{seed}")
        tex = TOWN_TEXTURE[tid]
        placed = 0
        tries = list(offsets)
        rng.shuffle(tries)
        for dx, dy in tries:
            if placed >= 3:
                break
            w, h = rng.choice([(3, 2), (2, 3), (3, 3), (2, 2)])
            x0, y0 = cx + dx, cy + dy
            if rect_free(x0, y0, w, h):
                for yy in range(y0, y0 + h):
                    for xx in range(x0, x0 + w):
                        grid[yy][xx] = tex
                placed += 1

    rng = random.Random(f"rocks-{seed}")
    placed = 0
    attempts = 0
    while placed < 20 and attempts < 300:
        attempts += 1
        x, y = rng.randrange(GRID_W), rng.randrange(GRID_H)
        if grid[y][x]:
            continue
        if any(abs(x - tx) <= 2 and abs(y - ty) <= 2 for tx, ty in town_pos.values()):
            continue
        if abs(x - spawn_cell[0]) <= 2 and abs(y - spawn_cell[1]) <= 2:
            continue
        grid[y][x] = TEX_ROCK
        placed += 1

    # Spawn at the west edge of Ironhaven plaza, facing across it (see slots/signs)
    spawn = (spawn_cell[0] + 0.5 - 2.5, spawn_cell[1] + 0.5)
    return WorldMap(grid=grid, town_pos=town_pos, spawn=spawn)


# ---------------------------------------------------------------------------
# Entities (industry slots, merchants, town signs)
# ---------------------------------------------------------------------------
SLOT_OFFSETS = [(-1.6, -1.6), (1.6, -1.6), (-1.6, 1.6), (1.6, 1.6)]
MERCHANT_OFFSETS = [(0.0, -1.7), (1.8, 0.0), (-1.8, 0.0)]


@dataclass
class Entity:
    kind: str            # "slot" | "merchant" | "sign"
    town_id: str
    x: float
    y: float
    label: str
    slot_id: str | None = None
    merchant_id: str | None = None
    industry_kind: str | None = None


def build_entities(world: WorldMap) -> list[Entity]:
    ents: list[Entity] = []
    for tid, (cx, cy) in world.town_pos.items():
        tx, ty = cx + 0.5, cy + 0.5
        for i, slot in enumerate(SLOTS_BY_TOWN.get(tid, [])):
            dx, dy = SLOT_OFFSETS[i % len(SLOT_OFFSETS)]
            ents.append(Entity("slot", tid, tx + dx, ty + dy,
                               f"{INDUSTRIES[slot.kind][0]} site",
                               slot_id=slot.id, industry_kind=slot.kind))
        town_merchants = [m for m in MERCHANTS if m.town == tid]
        for i, m in enumerate(town_merchants):
            dx, dy = MERCHANT_OFFSETS[i % len(MERCHANT_OFFSETS)]
            ents.append(Entity("merchant", tid, tx + dx, ty + dy,
                               f"Merchant ({m.goods})", merchant_id=m.id))
        ents.append(Entity("sign", tid, tx, ty + 2.1, TOWNS[tid].name))
    return ents


def nearest_entity(entities: list[Entity], x: float, y: float,
                   max_dist: float = 1.8) -> Entity | None:
    best, best_d = None, max_dist
    for e in entities:
        d = math.hypot(e.x - x, e.y - y)
        if d < best_d:
            best, best_d = e, d
    return best


# ---------------------------------------------------------------------------
# Raycasting (DDA)
# ---------------------------------------------------------------------------
@dataclass
class RayHit:
    dist: float
    tex_id: int
    side: int            # 0 = x-side wall, 1 = y-side wall
    wall_x: float        # 0..1 across the texture
    cell_x: int
    cell_y: int


def cast_ray(world: WorldMap, px: float, py: float, rdx: float, rdy: float) -> RayHit | None:
    map_x, map_y = int(px), int(py)
    ddx = abs(1.0 / rdx) if rdx != 0 else 1e30
    ddy = abs(1.0 / rdy) if rdy != 0 else 1e30
    step_x = -1 if rdx < 0 else 1
    step_y = -1 if rdy < 0 else 1
    sdx = (px - map_x) * ddx if rdx < 0 else (map_x + 1.0 - px) * ddx
    sdy = (py - map_y) * ddy if rdy < 0 else (map_y + 1.0 - py) * ddy
    side = 0
    for _ in range(128):
        if sdx < sdy:
            sdx += ddx
            map_x += step_x
            side = 0
        else:
            sdy += ddy
            map_y += step_y
            side = 1
        tex = world.cell(map_x, map_y)
        if tex > 0:
            if side == 0:
                dist = (map_x - px + (1 - step_x) / 2) / rdx
                wall_x = py + dist * rdy
            else:
                dist = (map_y - py + (1 - step_y) / 2) / rdy
                wall_x = px + dist * rdx
            return RayHit(abs(dist), tex, side, wall_x - math.floor(wall_x), map_x, map_y)
    return None


def cast_columns(world: WorldMap, px, py, dir_x, dir_y, plane_x, plane_y, width):
    """Cast one ray per screen column; returns list of RayHit|None."""
    hits = []
    for x in range(width):
        camera_x = 2 * x / width - 1
        hits.append(cast_ray(world, px, py, dir_x + plane_x * camera_x, dir_y + plane_y * camera_x))
    return hits


def project(ex, ey, px, py, dir_x, dir_y, plane_x, plane_y, width, height):
    """Project a sprite to screen. Returns (screen_x, depth, size_px) or None."""
    rel_x, rel_y = ex - px, ey - py
    inv_det = 1.0 / (plane_x * dir_y - dir_x * plane_y)
    transform_x = inv_det * (dir_y * rel_x - dir_x * rel_y)
    transform_y = inv_det * (-plane_y * rel_x + plane_x * rel_y)   # depth (positive = in front)
    if transform_y <= 0.15:
        return None
    screen_x = int((width / 2) * (1 + transform_x / transform_y))
    size = abs(height / transform_y)
    return screen_x, transform_y, size


# ---------------------------------------------------------------------------
# Movement / collision
# ---------------------------------------------------------------------------
def can_stand(world: WorldMap, x: float, y: float, radius: float = 0.18) -> bool:
    for cx in (x - radius, x + radius):
        for cy in (y - radius, y + radius):
            if world.cell(int(cx), int(cy)) > 0:
                return False
    return True


def try_move(world: WorldMap, px, py, dx, dy):
    """Axis-separated movement with wall sliding."""
    nx = px + dx
    if can_stand(world, nx, py):
        px = nx
    ny = py + dy
    if can_stand(world, px, ny):
        py = ny
    return px, py


def rotate(dir_x, dir_y, plane_x, plane_y, angle: float):
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    return (dir_x * cos_a - dir_y * sin_a, dir_x * sin_a + dir_y * cos_a,
            plane_x * cos_a - plane_y * sin_a, plane_x * sin_a + plane_y * cos_a)

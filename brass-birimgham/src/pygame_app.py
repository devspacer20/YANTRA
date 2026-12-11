"""Cogs & Coal - Doom-style raycast Pygame view.

First-person walkable Ashen Valley rendered with a textured DDA raycaster
(src/raycast.py) at low internal resolution scaled up chunky-pixel style.
All rules come from src/engine.py; this module is rendering/input only.

Controls: WASD/arrows move (A/D strafe), mouse looks (Q/Left/Right turn
too), Shift sprint, E interact, Tab valley map, N/Enter end turn, Esc
closes menus / quits. Requires pygame:  pip install pygame
"""
from __future__ import annotations

import os
import random

from .ai import choose_action
from .cli import MODE_LABEL, action_label, load_game, save_game
from .content import (
    EDGE_BY_ID,
    INDUSTRIES,
    MERCHANT_BY_ID,
    SLOT_BY_ID,
    TOWNS,
)
from .engine import Action, GameState
from .raycast import (
    TEX_SIZE,
    TEXTURE_KINDS,
    Entity,
    build_entities,
    build_world,
    cast_columns,
    make_texture,
    nearest_entity,
    project,
    rotate,
    shade_rd,
    shade_texture,
    try_move,
)

RENDER_W, RENDER_H = 480, 270
SCALE = 2
WIN_W, WIN_H = RENDER_W * SCALE, RENDER_H * SCALE
PLAYER_COLOURS = [(80, 140, 210), (220, 110, 80), (110, 200, 120)]
TEX_IDS = {"brick": 1, "stone": 2, "timber": 3, "iron": 4, "warehouse": 5, "rock": 6}
SHADE_LEVELS = [0.98, 0.82, 0.66, 0.52, 0.38, 0.26]
WALL_COLOURS = {1: (138, 84, 68), 2: (128, 124, 112), 3: (116, 84, 56),
                4: (72, 72, 84), 5: (104, 98, 88), 6: (98, 94, 88)}
GHOST_LABEL = {"mine": "CO", "ironworks": "IR", "brewery": "BR", "mill": "ML", "factory": "FA"}


# Compatibility helpers (used by tests / earlier flat view) -------------------
def board_pos(town_id: str) -> tuple[int, int]:
    t = TOWNS[town_id]
    return (int(t.x / 1000 * 700) + 30, int(t.y / 700 * 500) + 50)


def filter_actions(actions: list[Action], town_id: str | None) -> list[Action]:
    if town_id is None:
        return list(actions)
    mine = [a for a in actions if a.town_id == town_id]
    return mine if mine else list(actions)


def _fit(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


# ---------------------------------------------------------------------------
# Textures & sprites
# ---------------------------------------------------------------------------
class TextureBank:
    def __init__(self, pg):
        self.pg = pg
        self.rows: dict[int, list] = {}
        self.base: dict[int, object] = {}
        self.shaded: dict[tuple, object] = {}
        self.columns: dict[tuple, object] = {}
        for kind, tex_id in TEX_IDS.items():
            rows = make_texture(kind)
            self.rows[tex_id] = rows
            self.base[tex_id] = self._surface(rows)

    def _surface(self, rows):
        surf = self.pg.Surface((TEX_SIZE, TEX_SIZE))
        for y, row in enumerate(rows):
            for x, px in enumerate(row):
                surf.set_at((x, y), px)
        return surf

    def shaded_surface(self, tex_id: int, level: int):
        level = max(0, min(5, level))
        key = (tex_id, level)
        if key not in self.shaded:
            if level == 0:
                self.shaded[key] = self.base[tex_id]
            else:
                self.shaded[key] = self._surface(shade_texture(self.rows[tex_id], SHADE_LEVELS[level]))
        return self.shaded[key]

    def column(self, tex_id: int, tex_x: int, height: int, level: int):
        bucket = max(1, int(round(height / 8)) * 8)
        key = (tex_id, tex_x, bucket, level)
        if key not in self.columns:
            if len(self.columns) > 8000:
                self.columns.clear()
            src = self.shaded_surface(tex_id, level)
            strip = src.subsurface((tex_x, 0, 1, TEX_SIZE)).copy()
            self.columns[key] = self.pg.transform.scale(strip, (1, bucket))
        return self.columns[key], bucket

    @staticmethod
    def level_for(dist: float, side: int) -> int:
        return max(0, min(5, int(dist // 2.2) + side))


def _shaded_copy(pg, surf, factor: float):
    out = surf.copy()
    w, h = out.get_size()
    for y in range(h):
        for x in range(w):
            r, g, b, a = out.get_at((x, y))
            if a:
                out.set_at((x, y), (int(r * factor), int(g * factor), int(b * factor), a))
    return out


class SpriteFactory:
    def __init__(self, pg):
        self.pg = pg
        self.cache: dict[tuple, object] = {}

    def get(self, key: tuple, level: int = 0):
        cache_key = (key, level)
        if cache_key not in self.cache:
            base = self._make(key)
            self.cache[cache_key] = base if level == 0 else _shaded_copy(
                self.pg, base, [1.0, 0.8, 0.62, 0.45][min(3, level)])
        return self.cache[cache_key]

    def _make(self, key):
        pg = self.pg
        kind = key[0]
        surf = pg.Surface((64, 64), pg.SRCALPHA)
        dark = (38, 32, 28, 255)
        wood = (122, 88, 54, 255)
        wood_d = (84, 58, 36, 255)
        stone = (118, 112, 102, 255)
        iron = (66, 64, 78, 255)
        if kind == "mine":
            pg.draw.rect(surf, wood_d, (8, 30, 48, 18))
            pg.draw.rect(surf, wood, (12, 34, 40, 6))
            for cx, cy, r in [(24, 28, 9), (36, 24, 11), (47, 29, 8)]:
                pg.draw.circle(surf, (18, 18, 22, 255), (cx, cy), r)
            for cx in (20, 44):
                pg.draw.circle(surf, dark, (cx, 52), 7)
                pg.draw.circle(surf, iron, (cx, 52), 2)
        elif kind == "ironworks":
            pg.draw.rect(surf, (110, 62, 48, 255), (14, 26, 36, 32))
            pg.draw.rect(surf, iron, (40, 8, 10, 26))
            pg.draw.rect(surf, (255, 150, 50, 255), (24, 42, 14, 8))
            pg.draw.rect(surf, dark, (14, 26, 36, 4))
        elif kind == "brewery":
            for bx in (12, 26, 40):
                pg.draw.rect(surf, wood, (bx, 28, 13, 30))
                pg.draw.rect(surf, wood_d, (bx, 36, 13, 3))
                pg.draw.rect(surf, wood_d, (bx, 50, 13, 3))
                pg.draw.ellipse(surf, (150, 112, 70, 255), (bx, 24, 13, 8))
        elif kind == "mill":
            pg.draw.rect(surf, stone, (10, 30, 34, 28))
            pg.draw.polygon(surf, (90, 64, 44, 255), [(6, 32), (27, 14), (48, 32)])
            pg.draw.circle(surf, wood_d, (50, 40), 13, 3)
            for a in range(0, 360, 60):
                import math
                x2 = 50 + int(13 * math.cos(math.radians(a)))
                y2 = 40 + int(13 * math.sin(math.radians(a)))
                pg.draw.line(surf, wood_d, (50, 40), (x2, y2), 2)
        elif kind == "factory":
            pg.draw.rect(surf, iron, (6, 34, 52, 24))
            for bx in (10, 24, 38):
                pg.draw.polygon(surf, (52, 52, 64, 255), [(bx, 34), (bx + 7, 24), (bx + 14, 34)])
            pg.draw.rect(surf, iron, (48, 10, 8, 20))
            for wx in (12, 24, 36, 46):
                pg.draw.rect(surf, (240, 190, 90, 255), (wx, 42, 6, 7))
        elif kind == "merchant_open":
            for px in (10, 52):
                pg.draw.rect(surf, wood_d, (px, 28, 5, 30))
            for i, c in enumerate([(190, 60, 50, 255), (230, 220, 200, 255)] * 3):
                pg.draw.rect(surf, c, (6 + i * 9, 16, 9, 10))
            pg.draw.rect(surf, wood, (12, 40, 40, 18))
            pg.draw.rect(surf, (150, 112, 70, 255), (18, 34, 12, 10))
            pg.draw.rect(surf, (170, 60, 50, 255), (34, 34, 12, 10))
        elif kind == "merchant_closed":
            for px in (10, 52):
                pg.draw.rect(surf, wood_d, (px, 28, 5, 30))
            pg.draw.rect(surf, (96, 92, 88, 255), (6, 16, 54, 10))
            pg.draw.line(surf, (200, 60, 50, 255), (22, 38), (42, 54), 4)
            pg.draw.line(surf, (200, 60, 50, 255), (42, 38), (22, 54), 4)
        elif kind == "sign":
            town_name = key[1] if len(key) > 1 else "?"
            pg.draw.rect(surf, wood_d, (29, 34, 6, 28))
            pg.draw.rect(surf, wood, (6, 12, 52, 24))
            pg.draw.rect(surf, wood_d, (6, 12, 52, 3))
            font = pg.font.SysFont("dejavusans", 11, bold=True)
            txt = font.render(town_name.split()[0], True, (30, 20, 12))
            surf.blit(txt, (32 - txt.get_width() // 2, 18))
        elif kind == "ghost":
            label = key[1] if len(key) > 1 else "?"
            pg.draw.rect(surf, wood_d, (29, 30, 6, 32))
            pg.draw.rect(surf, (168, 140, 100, 255), (14, 10, 36, 24))
            pg.draw.rect(surf, wood_d, (14, 10, 36, 3))
            font = pg.font.SysFont("dejavusans", 13, bold=True)
            txt = font.render(label, True, (50, 36, 20))
            surf.blit(txt, (32 - txt.get_width() // 2, 14))
        else:  # owner flag overlay handled separately; fallback crate
            pg.draw.rect(surf, wood, (16, 28, 32, 32))
        if key[0] in INDUSTRIES:
            owner = key[1]
            col = PLAYER_COLOURS[owner] + (255,)
            pg.draw.rect(surf, col, (2, 2, 14, 8))
            pg.draw.rect(surf, dark, (2, 10, 3, 20))
        return surf


# ---------------------------------------------------------------------------
# Game app
# ---------------------------------------------------------------------------
class DoomGame:
    def __init__(self, pg, mode: str, num_ai: int, seed, difficulty: str):
        self.pg = pg
        self.mode_cfg = mode
        self.num_ai_cfg = num_ai
        self.seed_cfg = seed
        self.difficulty = difficulty
        self.bank = TextureBank(pg)
        self.sprites = SpriteFactory(pg)
        self.world = build_world()
        self.entities = build_entities(self.world)
        self.fonts = {s: pg.font.SysFont("dejavusans", s) for s in (7, 8, 9, 11, 13)}
        # NOTE: SysFont("dejavusansbold") resolves to a face with broken
        # metrics here (glyphs clipped); the bold=True flag is required.
        self.fonts["bold"] = pg.font.SysFont("dejavusans", 10, bold=True)
        self.internal = pg.Surface((RENDER_W, RENDER_H))
        self.bg = self._make_bg()
        self.state: GameState | None = None
        self.buttons: list[tuple] = []
        self.overlay: str | None = None
        self.overlay_entity: Entity | None = None
        self.overlay_actions: list[Action] = []
        self.overlay_visible: list[Action] = []
        self.map_visible: list[Action] = []
        self.scroll = 0
        self.map_scroll = 0
        self.toast = ""
        self.ai_timer = 0.0
        self.rng = random.Random((seed or 0) + 999)
        self.restarts = 0
        self.smoke_frames = int(os.environ.get("COGS_SMOKE_FRAMES", "0") or 0)
        self._new_state(seed)
        if os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "savegame.json")):
            self.overlay = "title"

    # -- setup --------------------------------------------------------------
    def _make_bg(self):
        pg = self.pg
        surf = pg.Surface((RENDER_W, RENDER_H))
        horizon = RENDER_H // 2
        for y in range(RENDER_H):
            if y < horizon:
                t = y / max(1, horizon)
                col = (int(64 + (118 - 64) * t), int(56 + (86 - 56) * t), int(72 + (64 - 72) * t))
            else:
                t = (y - horizon) / max(1, horizon)
                col = (int(62 - 38 * t), int(48 - 30 * t), int(40 - 24 * t))
            pg.draw.line(surf, col, (0, y), (RENDER_W, y))
        return surf

    def _reset_view(self):
        # Face north-east across Ironhaven plaza: dir rotated -35 degrees from east.
        self.dir_x, self.dir_y, self.plane_x, self.plane_y = rotate(1.0, 0.0, 0.0, 0.66, -0.61)

    def _new_state(self, seed):
        self.state = GameState.new_game(mode=self.mode_cfg, num_ai=self.num_ai_cfg, seed=seed)
        self.px, self.py = self.world.spawn
        self._reset_view()
        self.overlay_actions = []
        self.ai_timer = 0.0

    def _restart(self):
        self.restarts += 1
        self._new_state((self.seed_cfg or 0) + 7919 * self.restarts)
        self.set_walk()
        self.toast = "New game started."

    def set_walk(self):
        self.overlay = None
        self.pg.event.set_grab(True)
        self.pg.mouse.set_visible(False)

    def open_overlay(self, name: str):
        self.overlay = name
        self.pg.event.set_grab(False)
        self.pg.mouse.set_visible(True)

    # -- state helpers --------------------------------------------------------
    @property
    def focused(self) -> Entity | None:
        ents = [e for e in self.entities
                if e.kind != "slot" or SLOT_BY_ID[e.slot_id].era <= self.state.era]
        return nearest_entity(ents, self.px, self.py, 1.8)

    def tile_at_slot(self, slot_id: str):
        return next((t for t in self.state.tiles if t.slot_id == slot_id), None)

    def context_actions(self, ent: Entity) -> list[Action]:
        st = self.state
        legal = st.legal_actions()
        tile = self.tile_at_slot(ent.slot_id) if ent.slot_id else None
        out = []
        for a in legal:
            if ent.kind == "slot":
                if a.slot_id == ent.slot_id or (tile is not None and a.tile_id == tile.id):
                    out.append(a)
            elif ent.kind == "merchant":
                if a.merchant_id == ent.merchant_id:
                    out.append(a)
            elif ent.kind == "sign":
                edge = EDGE_BY_ID.get(a.edge_id or "")
                if a.town_id == ent.town_id or (edge is not None and ent.town_id in (edge.a, edge.b)):
                    out.append(a)
        for a in legal:
            if a.type in ("loan", "scout", "pass") and a not in out:
                out.append(a)
        return out

    def apply_action(self, action: Action):
        try:
            self.state.apply_action(action)
            self.toast = self.state.logs[-1] if self.state.logs else ""
        except ValueError as exc:
            self.toast = f"Cannot: {exc}"
        if self.overlay == "menu" and self.overlay_entity is not None:
            self.overlay_actions = self.context_actions(self.overlay_entity)
            self.scroll = 0

    def after_advance(self):
        if self.state.phase == "endless_choice":
            self.open_overlay("endless")
        elif self.state.phase == "game_over":
            self.open_overlay("gameover")
        else:
            self.set_walk()

    def advance(self):
        if self.state.phase != "playing":
            return
        self.state.advance_turn()
        self.after_advance()

    # -- update ---------------------------------------------------------------
    def update(self, dt: float):
        st = self.state
        if self.overlay is None:
            self._move(dt)
        if st.phase == "playing" and st.current.is_ai:
            self.ai_timer += dt
            if self.ai_timer >= 0.65:
                self.ai_timer = 0.0
                act = choose_action(st, self.difficulty, self.rng)
                if act is not None:
                    self.apply_action(act)
                if st.actions_left == 0 and st.phase == "playing":
                    st.advance_turn()
                    self.after_advance()

    def _move(self, dt: float):
        pg = self.pg
        keys = pg.key.get_pressed()
        turn_speed = 1.9
        if keys[pg.K_q] or keys[pg.K_LEFT]:
            self.dir_x, self.dir_y, self.plane_x, self.plane_y = rotate(
                self.dir_x, self.dir_y, self.plane_x, self.plane_y, -turn_speed * dt)
        if keys[pg.K_RIGHT]:
            self.dir_x, self.dir_y, self.plane_x, self.plane_y = rotate(
                self.dir_x, self.dir_y, self.plane_x, self.plane_y, turn_speed * dt)
        speed = 3.4 if (keys[pg.K_LSHIFT] or keys[pg.K_RSHIFT]) else 2.1
        mx = my = 0.0
        if keys[pg.K_w] or keys[pg.K_UP]:
            mx += self.dir_x; my += self.dir_y
        if keys[pg.K_s] or keys[pg.K_DOWN]:
            mx -= self.dir_x; my -= self.dir_y
        right_x, right_y = -self.dir_y, self.dir_x
        if keys[pg.K_d]:
            mx += right_x; my += right_y
        if keys[pg.K_a]:
            mx -= right_x; my -= right_y
        mag = (mx * mx + my * my) ** 0.5
        if mag > 0:
            self.px, self.py = try_move(self.world, self.px, self.py,
                                        mx / mag * speed * dt, my / mag * speed * dt)

    # -- drawing helpers --------------------------------------------------------
    def text(self, surf, s: str, x: int, y: int, size: int = 8,
             colour=(235, 228, 210), align: str = "left", bold: bool = False):
        font = self.fonts["bold"] if bold else self.fonts.get(size, self.fonts[8])
        img = font.render(s, True, colour)
        if align == "center":
            x -= img.get_width() // 2
        elif align == "right":
            x -= img.get_width()
        surf.blit(img, (x, y))
        return img.get_width()

    def button(self, surf, rect, label: str, payload, size: int = 8,
               fill=(54, 48, 40), fg=(240, 232, 214)):
        pg = self.pg
        pg.draw.rect(surf, fill, rect)
        pg.draw.rect(surf, (186, 158, 104), rect, 1)
        self.text(surf, _fit(label, max(8, rect.width // 5)), rect.x + 4, rect.y + 3, size, fg)
        self.buttons.append((rect, payload))

    def panel(self, surf, rect, title: str, subtitle: str = ""):
        pg = self.pg
        dim = pg.Surface((RENDER_W, RENDER_H), pg.SRCALPHA)
        dim.fill((0, 0, 0, 165))
        surf.blit(dim, (0, 0))
        pg.draw.rect(surf, (30, 26, 22), rect)
        pg.draw.rect(surf, (196, 164, 104), rect, 2)
        self.text(surf, _fit(title, 56), rect.x + 10, rect.y + 7, 11, (255, 214, 130), bold=True)
        if subtitle:
            self.text(surf, _fit(subtitle, 62), rect.x + 10, rect.y + 22, 8, (190, 182, 164))

    # -- world rendering --------------------------------------------------------
    def draw_world(self, surf):
        pg = self.pg
        surf.blit(self.bg, (0, 0))
        st = self.state
        hits = cast_columns(self.world, self.px, self.py, self.dir_x, self.dir_y,
                            self.plane_x, self.plane_y, RENDER_W)
        zbuffer = []
        for x, hit in enumerate(hits):
            if hit is None:
                zbuffer.append(99.0)
                continue
            tex_x = int(hit.wall_x * TEX_SIZE) % TEX_SIZE
            if hit.side == 0 and self.dir_x > 0:
                tex_x = TEX_SIZE - 1 - tex_x
            if hit.side == 1 and self.dir_y < 0:
                tex_x = TEX_SIZE - 1 - tex_x
            level = TextureBank.level_for(hit.dist, hit.side)
            img, bucket = self.bank.column(hit.tex_id, tex_x, RENDER_H / max(0.05, hit.dist), level)
            surf.blit(img, (x, (RENDER_H - bucket) // 2))
            zbuffer.append(hit.dist)
        self._draw_sprites(surf, zbuffer)
        if self.overlay is None:
            # crosshair + held lantern
            cx, cy = RENDER_W // 2, RENDER_H // 2
            pg.draw.line(surf, (255, 240, 200), (cx - 4, cy), (cx + 4, cy))
            pg.draw.line(surf, (255, 240, 200), (cx, cy - 4), (cx, cy + 4))
            pg.draw.rect(surf, (60, 44, 30), (RENDER_W // 2 - 9, RENDER_H - 34, 18, 26))
            pg.draw.rect(surf, (250, 200, 90), (RENDER_W // 2 - 5, RENDER_H - 46, 10, 13))
            pg.draw.rect(surf, (40, 32, 26), (RENDER_W // 2 - 7, RENDER_H - 52, 14, 5))

    def _draw_sprites(self, surf, zbuffer):
        pg = self.pg
        st = self.state
        items = []
        for ent in self.entities:
            if ent.kind == "slot":
                if SLOT_BY_ID[ent.slot_id].era > st.era:
                    continue          # future-era slots stay hidden this era
                tile = self.tile_at_slot(ent.slot_id)
                if tile is not None and not tile.flipped:
                    key = (tile.kind, tile.owner)
                elif tile is not None:
                    key = (tile.kind, tile.owner)  # sold works still stand (dimmed by overlay text)
                else:
                    key = ("ghost", GHOST_LABEL.get(ent.industry_kind, "?"))
            elif ent.kind == "merchant":
                ms = next((m for m in st.merchants if m.id == ent.merchant_id), None)
                key = ("merchant_closed",) if (ms is not None and ms.filled_by is not None) else ("merchant_open",)
            else:
                key = ("sign", TOWNS[ent.town_id].name)
            items.append((ent, key))
        projected = []
        for ent, key in items:
            pr = project(ent.x, ent.y, self.px, self.py, self.dir_x, self.dir_y,
                         self.plane_x, self.plane_y, RENDER_W, RENDER_H)
            if pr is not None:
                projected.append((pr[1], ent, key, pr))
        projected.sort(key=lambda t: -t[0])
        for depth, ent, key, (screen_x, _d, size) in projected:
            if size < 6 or size > RENDER_H * 3:
                continue
            level = 0 if depth < 3 else 1 if depth < 6 else 2 if depth < 10 else 3
            base = self.sprites.get(key, level)
            w = h = max(1, int(size))
            scaled = pg.transform.scale(base, (w, h))
            left = screen_x - w // 2
            top = RENDER_H // 2 - h // 2 + int(h * 0.05)
            step = 6
            for sx in range(left, left + w, step):
                if sx < 0 or sx >= RENDER_W:
                    continue
                if depth >= zbuffer[sx]:
                    continue
                src_x = sx - left
                strip_w = min(step, w - src_x, RENDER_W - sx)
                if strip_w <= 0:
                    continue
                surf.blit(scaled, (sx, top), pg.Rect(src_x, 0, strip_w, h))

    # -- HUD & overlays ---------------------------------------------------------
    def draw_hud(self, surf):
        pg = self.pg
        st = self.state
        pg.draw.rect(surf, (26, 22, 18), (0, 0, RENDER_W, 20))
        era_txt = f"Era {st.era}" + (f" Loop {st.loop_num}" if st.mode == "endless" else "")
        mode_short = {"era1": "1 Era", "era2": "2 Eras", "endless": "Endless"}[st.mode]
        self.text(surf, _fit(f"{mode_short} — {era_txt}", 24), 5, 6, 8, (220, 200, 160))
        cur = st.current
        tag = " [AI]" if cur.is_ai else ""
        self.text(surf, f"{cur.name}{tag}  £{cur.money}  VP {cur.vp}  loans {cur.loans}  actions {st.actions_left}  deck {len(st.deck)}",
                  168, 6, 8, (240, 232, 214))
        if self.overlay is None:
            self.button(surf, pg.Rect(404, 3, 34, 14), "MAP", "map", 8, (64, 54, 40))
            self.button(surf, pg.Rect(440, 3, 34, 14), "SAVE", "save", 8, (64, 54, 40))
        pg.draw.rect(surf, (26, 22, 18), (0, RENDER_H - 26, RENDER_W, 26))
        hand_txt = "Hand: " + (", ".join(c.label for c in cur.hand) or "(empty)")
        self.text(surf, _fit(hand_txt, 74), 5, RENDER_H - 16, 8, (210, 200, 180))
        if self.toast:
            self.text(surf, _fit(self.toast, 92), 5, RENDER_H - 38, 8, (255, 214, 130))

    def draw_focus_prompt(self, surf):
        if self.overlay is not None or self.state.phase != "playing":
            return
        st = self.state
        if not st.current.is_ai and st.actions_left == 0:
            self.button(surf, self.pg.Rect(RENDER_W - 104, RENDER_H - 48, 98, 18),
                        "END TURN [N]", "next_turn", 8, (70, 110, 64))
            return
        ent = self.focused
        if ent is not None:
            label = f"[E] {ent.label} — {TOWNS[ent.town_id].name}"
            if st.current.is_ai:
                label = f"{ent.label} — {TOWNS[ent.town_id].name}"
            w = min(RENDER_W - 30, 8 + len(label) * 5)
            rect = self.pg.Rect((RENDER_W - w) // 2, RENDER_H - 52, w, 17)
            self.pg.draw.rect(surf, (24, 20, 16), rect)
            self.pg.draw.rect(surf, (196, 164, 104), rect, 1)
            self.text(surf, label, RENDER_W // 2, RENDER_H - 48, 8, (255, 224, 150), "center", bold=True)

    def entity_status(self, ent: Entity) -> str:
        st = self.state
        if ent.kind == "slot":
            tile = self.tile_at_slot(ent.slot_id)
            slot = SLOT_BY_ID[ent.slot_id]
            if tile is None:
                return f"Free slot: {INDUSTRIES[slot.kind][0]} {'I' * slot.level}, build cost £{st.industry_cost(slot.id)}"
            who = st.players[tile.owner].name
            return f"{who}'s {tile.describe()} (produce/sell if yours)"
        if ent.kind == "merchant":
            m = MERCHANT_BY_ID[ent.merchant_id]
            return f"Wants {m.goods}, pays by price track, +{m.vp} VP" + (" — FILLED" if any(
                x.id == m.id and x.filled_by is not None for x in st.merchants) else "")
        return f"Town of {TOWNS[ent.town_id].name}: build, links, loans"

    def draw_entity_menu(self, surf):
        pg = self.pg
        ent = self.overlay_entity
        if ent is None:
            return
        rect = pg.Rect(52, 26, 376, 216)
        self.panel(surf, rect, f"{ent.label} — {TOWNS[ent.town_id].name}", self.entity_status(ent))
        acts = self.overlay_actions
        visible_count = 8 if len(acts) <= 8 else 7
        max_scroll = max(0, len(acts) - visible_count)
        self.scroll = max(0, min(self.scroll, max_scroll))
        visible = acts[self.scroll:self.scroll + visible_count]
        self.overlay_visible = visible
        y = rect.y + 38
        if not visible:
            self.text(surf, "No legal actions here right now.", rect.x + 12, y + 4, 9, (220, 210, 190))
            self.text(surf, "Walk to a town sign for loans/scouting, or press N to end turn.", rect.x + 12, y + 18, 8, (180, 170, 150))
        for i, a in enumerate(visible):
            self.button(surf, pg.Rect(rect.x + 10, y, rect.width - 20, 16),
                        f"{i + 1}. {_fit(action_label(self.state, a), 52)}", a, 8)
            y += 19
        if max_scroll:
            self.text(surf, f"Scroll (wheel/{self.scroll + 1}-{self.scroll + len(visible)} of {len(acts)})", rect.x + 12, y + 2, 8, (190, 182, 164))
        self.button(surf, pg.Rect(rect.x + 10, rect.y + rect.height - 24, 110, 17), "Close [Esc]", "close", 8)

    def draw_map_overlay(self, surf):
        pg = self.pg
        st = self.state
        rect = pg.Rect(14, 10, 452, 250)
        self.panel(surf, rect, "Valley Map", "Your links in player colours · white dot = you")
        # mini map
        mx, my, mw, mh = rect.x + 10, rect.y + 34, 224, 150
        pg.draw.rect(surf, (16, 18, 20), (mx, my, mw, mh))
        cw, ch = mw / self.world.width, mh / self.world.height
        for gy in range(self.world.height):
            for gx in range(self.world.width):
                v = self.world.grid[gy][gx]
                if v:
                    pg.draw.rect(surf, WALL_COLOURS.get(v, (120, 120, 120)),
                                 (mx + gx * cw, my + gy * ch, max(1, cw - 0.5), max(1, ch - 0.5)))
        def map_xy(wx, wy):
            return (mx + wx * cw, my + wy * ch)
        for link in st.links:
            e = EDGE_BY_ID[link.edge_id]
            ax, ay = self.world.town_pos[e.a]
            bx, by = self.world.town_pos[e.b]
            pg.draw.line(surf, PLAYER_COLOURS[link.owner],
                         map_xy(ax + 0.5, ay + 0.5), map_xy(bx + 0.5, by + 0.5), 2)
        map_labels = {"stcuthberts": "St Cuthbt"}
        for tid, (cx, cy) in self.world.town_pos.items():
            x, y = map_xy(cx + 0.5, cy + 0.5)
            pg.draw.circle(surf, (255, 220, 120), (int(x), int(y)), 3)
            self.text(surf, map_labels.get(tid, TOWNS[tid].name), int(x), int(y) + 4, 7, (230, 220, 190), "center")
        px_, py_ = map_xy(self.px, self.py)
        pg.draw.circle(surf, (255, 255, 255), (int(px_), int(py_)), 3)
        pg.draw.line(surf, (255, 255, 255), (px_, py_),
                     (px_ + self.dir_x * 10, py_ + self.dir_y * 10), 1)
        # link actions
        lx = rect.x + 246
        self.text(surf, "Build link:", lx, rect.y + 36, 9, (255, 214, 130), bold=True)
        acts = [a for a in st.legal_actions() if a.type == "build_link"] if st.phase == "playing" else []
        visible_count = 8
        max_scroll = max(0, len(acts) - visible_count)
        self.map_scroll = max(0, min(self.map_scroll, max_scroll))
        visible = acts[self.map_scroll:self.map_scroll + visible_count]
        self.map_visible = visible
        y = rect.y + 50
        if not visible:
            self.text(surf, "No links buildable", lx, y, 8, (190, 182, 164))
        for i, a in enumerate(visible):
            self.button(surf, pg.Rect(lx, y, 192, 16), f"{i + 1}. {_fit(action_label(st, a), 34)}", a, 8)
            y += 19
        if max_scroll:
            self.text(surf, f"wheel to scroll {self.map_scroll + 1}-{self.map_scroll + len(visible)}/{len(acts)}", lx, y + 2, 7, (180, 170, 150))
        by = rect.y + rect.height - 26
        self.button(surf, pg.Rect(rect.x + 10, by, 92, 18), "Save", "save", 8)
        self.button(surf, pg.Rect(rect.x + 106, by, 92, 18), "Save & quit", "save_quit", 8)
        self.button(surf, pg.Rect(rect.x + 202, by, 92, 18), "Restart", "restart", 8)
        self.button(surf, pg.Rect(rect.x + 298, by, 92, 18), "Close [Tab]", "close", 8)

    def draw_simple_overlay(self, surf, kind: str):
        pg = self.pg
        st = self.state
        rect = pg.Rect(110, 62, 260, 150)
        if kind == "title":
            self.panel(surf, rect, "COGS & COAL", "Doom-style raycast valley")
            self.button(surf, pg.Rect(rect.x + 60, rect.y + 52, 140, 20), "New game", "new_game", 9)
            if os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "savegame.json")):
                self.button(surf, pg.Rect(rect.x + 60, rect.y + 78, 140, 20), "Load saved game", "load_game", 9)
            self.button(surf, pg.Rect(rect.x + 60, rect.y + 104, 140, 20), "Quit", "quit", 9)
        elif kind == "endless":
            self.panel(surf, rect, "Loop complete", f"Loop {st.loop_num} — continue, finish, or save?")
            self.button(surf, pg.Rect(rect.x + 60, rect.y + 52, 140, 20), "Continue", "continue_endless", 9)
            self.button(surf, pg.Rect(rect.x + 60, rect.y + 78, 140, 20), "Finish & score", "finish_endless", 9)
            self.button(surf, pg.Rect(rect.x + 60, rect.y + 104, 140, 20), "Save & quit", "save_quit", 9)
        elif kind == "gameover":
            self.panel(surf, rect, "Game over", "Final scores")
            y = rect.y + 44
            for r in st.scores():
                self.text(surf, f"{r['name']}: {r['score']} VP", rect.x + 24, y, 9, (255, 214, 130))
                y += 15
            self.button(surf, pg.Rect(rect.x + 60, rect.y + 104, 140, 20), "Play again", "restart", 9)
            self.button(surf, pg.Rect(rect.x + 60, rect.y + 130, 140, 20), "Quit", "quit", 9)

    def draw(self, screen):
        self.buttons = []
        surf = self.internal
        self.draw_world(surf)
        self.draw_hud(surf)
        self.draw_focus_prompt(surf)
        if self.overlay == "menu":
            self.draw_entity_menu(surf)
        elif self.overlay == "map":
            self.draw_map_overlay(surf)
        elif self.overlay in ("title", "endless", "gameover"):
            self.draw_simple_overlay(surf, self.overlay)
        scaled = self.pg.transform.scale(surf, (WIN_W, WIN_H))
        screen.blit(scaled, (0, 0))
        self.pg.display.flip()

    # -- input ------------------------------------------------------------------
    def handle_payload(self, payload):
        st = self.state
        if isinstance(payload, Action):
            self.apply_action(payload)
            return
        if payload == "close":
            self.set_walk()
        elif payload == "map":
            self.open_overlay("map")
        elif payload == "next_turn":
            self.advance()
        elif payload == "save":
            save_game(st)
            self.toast = "Game saved."
        elif payload == "save_quit":
            save_game(st)
            raise SystemExit(0)
        elif payload == "quit":
            raise SystemExit(0)
        elif payload == "restart":
            self._restart()
        elif payload == "new_game":
            self._restart()
        elif payload == "load_game":
            loaded = load_game()
            if loaded is not None:
                self.state = loaded
                self.px, self.py = self.world.spawn
                self._reset_view()
                self.set_walk()
                self.toast = "Saved game loaded."
        elif payload == "continue_endless":
            st.continue_endless()
            self.set_walk()
        elif payload == "finish_endless":
            st.finish_endless()
            self.open_overlay("gameover")

    def handle_event(self, event):
        pg = self.pg
        if event.type == pg.QUIT:
            raise SystemExit(0)
        if event.type == pg.MOUSEMOTION and self.overlay is None:
            if event.rel[0]:
                ang = event.rel[0] * 0.0023
                self.dir_x, self.dir_y, self.plane_x, self.plane_y = rotate(
                    self.dir_x, self.dir_y, self.plane_x, self.plane_y, ang)
            return
        if event.type == pg.MOUSEBUTTONDOWN:
            if event.button in (4, 5):        # wheel scroll in menus
                delta = -1 if event.button == 4 else 1
                if self.overlay == "map":
                    self.map_scroll = max(0, self.map_scroll + delta)
                elif self.overlay == "menu":
                    self.scroll = max(0, self.scroll + delta)
                return
            if event.button == 1:
                mx, my = event.pos[0] / SCALE, event.pos[1] / SCALE
                for rect, payload in self.buttons:
                    if rect.collidepoint(mx, my):
                        self.handle_payload(payload)
                        return
            return
        if event.type != pg.KEYDOWN:
            return
        key = event.key
        if self.overlay is not None:
            if key == pg.K_ESCAPE:
                if self.overlay in ("menu", "map"):
                    self.set_walk()
                else:
                    raise SystemExit(0)
                return
            if key == pg.K_TAB:
                if self.overlay == "map":
                    self.set_walk()
                elif self.overlay == "menu":
                    self.open_overlay("map")
                return
            visible = self.map_visible if self.overlay == "map" else self.overlay_visible
            digit_keys = [pg.K_1, pg.K_2, pg.K_3, pg.K_4, pg.K_5, pg.K_6, pg.K_7, pg.K_8, pg.K_9, pg.K_0]
            if key in digit_keys:
                idx = digit_keys.index(key)
                if idx < len(visible):
                    self.apply_action(visible[idx])
            return
        # walking
        if key == pg.K_ESCAPE:
            raise SystemExit(0)
        if key == pg.K_TAB:
            self.open_overlay("map")
        elif key == pg.K_e or key == pg.K_RETURN:
            if key == pg.K_RETURN and self.state.actions_left == 0 and not self.state.current.is_ai:
                self.advance()
                return
            if key == pg.K_e and self.state.phase == "playing" and not self.state.current.is_ai:
                ent = self.focused
                if ent is not None:
                    if self.state.actions_left == 0:
                        self.toast = "No actions left — press N to end turn."
                    else:
                        self.overlay_entity = ent
                        self.overlay_actions = self.context_actions(ent)
                        self.scroll = 0
                        self.open_overlay("menu")
        elif key == pg.K_n:
            if self.state.phase == "playing" and not self.state.current.is_ai and self.state.actions_left == 0:
                self.advance()

    # -- main loop ---------------------------------------------------------------
    def run(self, screen) -> int:
        pg = self.pg
        clock = pg.time.Clock()
        frames = 0
        while True:
            dt = min(0.05, clock.tick(60) / 1000.0)
            for event in pg.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw(screen)
            frames += 1
            if self.smoke_frames and frames >= self.smoke_frames:
                shot = os.environ.get("COGS_SCREENSHOT")
                if shot:
                    pg.image.save(screen, shot)
                return 0


def main(mode: str = "era2", num_ai: int = 1, seed: int | None = None,
         difficulty: str = "normal") -> int:
    try:
        import pygame
    except ImportError:
        print("Pygame is not installed. Install it with:  pip install pygame")
        print("Or use the bundled venv:  .venv/bin/python main.py --pygame")
        print("The CLI version works without it:  python3 main.py")
        return 1
    pygame.init()
    try:
        screen = pygame.display.set_mode((WIN_W, WIN_H))
        pygame.display.set_caption("Cogs & Coal — Ashen Valley")
        game = DoomGame(pygame, mode=mode, num_ai=num_ai, seed=seed, difficulty=difficulty)
        return game.run(screen)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 0
        return code
    finally:
        pygame.quit()


if __name__ == "__main__":
    raise SystemExit(main())

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.content import MERCHANTS, SLOTS, TOWNS
from src.pygame_app import filter_actions
from src.engine import Action
from src.raycast import (
    TEX_BRICK,
    TEX_SIZE,
    WorldMap,
    build_entities,
    build_world,
    cast_columns,
    cast_ray,
    make_texture,
    nearest_entity,
    project,
    try_move,
)


class TextureTests(unittest.TestCase):
    def test_all_kinds_generate_full_texture(self):
        for kind in ("brick", "stone", "timber", "iron", "warehouse", "rock"):
            tex = make_texture(kind)
            self.assertEqual(len(tex), TEX_SIZE)
            self.assertTrue(all(len(row) == TEX_SIZE for row in tex))
            self.assertTrue(all(len(px) == 3 for row in tex for px in row))

    def test_textures_are_deterministic(self):
        self.assertEqual(make_texture("brick"), make_texture("brick"))
        self.assertNotEqual(make_texture("brick"), make_texture("stone"))

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValueError):
            make_texture("checkerboard")


class WorldTests(unittest.TestCase):
    def setUp(self):
        self.world = build_world()

    def test_towns_have_distinct_open_plazas(self):
        cells = list(self.world.town_pos.values())
        self.assertEqual(len(cells), len(set(cells)))
        for (cx, cy) in cells:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    self.assertEqual(self.world.cell(cx + dx, cy + dy), 0)

    def test_spawn_is_open(self):
        sx, sy = int(self.world.spawn[0]), int(self.world.spawn[1])
        self.assertEqual(self.world.cell(sx, sy), 0)

    def test_entities_cover_all_slots_merchants_and_towns(self):
        ents = build_entities(self.world)
        slot_ids = {e.slot_id for e in ents if e.kind == "slot"}
        self.assertEqual(slot_ids, {s.id for s in SLOTS})
        self.assertEqual({e.merchant_id for e in ents if e.kind == "merchant"},
                         {m.id for m in MERCHANTS})
        self.assertEqual({e.town_id for e in ents if e.kind == "sign"}, set(TOWNS))

    def test_nearest_entity_picks_closest(self):
        ents = build_entities(self.world)
        cx, cy = self.world.town_pos["ironhaven"]
        near = next(e for e in ents if e.kind == "sign" and e.town_id == "ironhaven")
        self.assertIs(nearest_entity(ents, near.x, near.y), near)
        self.assertIsNone(nearest_entity(ents, -10, -10))


class RaycastTests(unittest.TestCase):
    def setUp(self):
        self.world = build_world()
        self.px, self.py = self.world.spawn

    def test_ray_from_spawn_hits_a_wall(self):
        hit = cast_ray(self.world, self.px, self.py, 1.0, 0.0)
        self.assertIsNotNone(hit)
        self.assertGreater(hit.dist, 0.2)
        self.assertGreater(hit.tex_id, 0)
        self.assertTrue(0.0 <= hit.wall_x < 1.0)

    def test_cast_columns_covers_screen(self):
        hits = cast_columns(self.world, self.px, self.py, 1.0, 0.0, 0.0, 0.66, 480)
        self.assertEqual(len(hits), 480)
        self.assertTrue(any(h is not None for h in hits))

    def test_projection_front_and_behind(self):
        front = project(self.px + 3, self.py, self.px, self.py, 1.0, 0.0, 0.0, 0.66, 480, 270)
        self.assertIsNotNone(front)
        self.assertGreater(front[1], 0)
        self.assertTrue(0 <= front[0] < 480)
        behind = project(self.px - 3, self.py, self.px, self.py, 1.0, 0.0, 0.0, 0.66, 480, 270)
        self.assertIsNone(behind)

    def test_movement_blocked_by_wall(self):
        grid = [[0, TEX_BRICK, 0], [0, TEX_BRICK, 0], [0, 0, 0]]
        world = WorldMap(grid=grid, width=3, height=3)
        x, y = try_move(world, 0.5, 0.5, 0.8, 0.0)
        self.assertEqual(x, 0.5)      # east blocked
        x, y = try_move(world, 0.5, 0.5, 0.0, 0.8)
        self.assertAlmostEqual(y, 1.3)  # south free


class SurfaceTests(unittest.TestCase):
    def test_pygame_surfaces_when_available(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        try:
            import pygame
        except ImportError:
            self.skipTest("pygame not installed in this interpreter")
        if not pygame.get_init():
            pygame.init()
            pygame.display.set_mode((480, 270))
        from src.pygame_app import SpriteFactory, TextureBank

        bank = TextureBank(pygame)
        for tex_id in range(1, 7):
            self.assertEqual(bank.base[tex_id].get_size(), (TEX_SIZE, TEX_SIZE))
            img, bucket = bank.column(tex_id, 10, 100, 2)
            self.assertEqual(img.get_height(), bucket)
        factory = SpriteFactory(pygame)
        for kind in ("mine", "ironworks", "brewery", "mill", "factory"):
            surf = factory.get((kind, 0))
            opaque = sum(1 for y in range(64) for x in range(64) if surf.get_at((x, y))[3] > 0)
            self.assertGreater(opaque, 100)


class CompatTests(unittest.TestCase):
    def test_filter_actions_still_works(self):
        acts = [Action("produce", town_id="millford"), Action("pass")]
        self.assertEqual(len(filter_actions(acts, "millford")), 1)
        self.assertEqual(len(filter_actions(acts, None)), 2)


if __name__ == "__main__":
    unittest.main()

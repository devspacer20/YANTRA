import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ai import choose_action, take_ai_turn
from src.cli import run_demo
from src.content import TOWNS
from src.engine import Action, GameState


def fresh(mode="era2", seed=7, num_ai=1):
    return GameState.new_game(mode=mode, num_ai=num_ai, seed=seed)


def give_card(st, player_idx=0, kind="town", target="millford"):
    """Force a desired card into a player's hand (for deterministic tests)."""
    from src.engine import Card
    card = Card(f"test-{kind}-{target}-{len(st.players[player_idx].hand)}", kind, target)
    st.players[player_idx].hand.append(card)
    return card


def find(st, **kw):
    return next((a for a in st.legal_actions() if all(getattr(a, k) == v for k, v in kw.items())), None)


class SetupTests(unittest.TestCase):
    def test_initial_state(self):
        st = fresh()
        self.assertEqual(len(st.players), 2)
        self.assertTrue(all(p.money == 30 for p in st.players))
        self.assertTrue(all(len(p.hand) == 5 for p in st.players))
        self.assertEqual(st.actions_left, 2)
        self.assertEqual(st.era, 1)
        self.assertGreater(len(st.deck), 0)

    def test_legal_actions_include_pass_and_loan(self):
        st = fresh()
        types = {a.type for a in st.legal_actions()}
        self.assertIn("pass", types)
        self.assertIn("loan", types)


class BuildAndNetworkTests(unittest.TestCase):
    def test_build_mine_with_town_card(self):
        st = fresh()
        card = give_card(st, target="coalwick")
        from src.content import SLOTS
        slot = next(s for s in SLOTS if s.town == "coalwick" and s.kind == "mine" and s.level == 1)
        money_before = st.players[0].money
        st.apply_action(Action("build_industry", card.id, slot_id=slot.id, town_id="coalwick"))
        self.assertEqual(len(st.tiles), 1)
        self.assertLess(st.players[0].money, money_before)
        self.assertEqual(st.tiles[0].on_tile, 1)  # opens with 1 coal

    def test_slot_cannot_be_reused(self):
        st = fresh()
        from src.content import SLOTS
        slot = next(s for s in SLOTS if s.town == "coalwick" and s.kind == "mine" and s.level == 1)
        st.apply_action(Action("build_industry", give_card(st, target="coalwick").id, slot_id=slot.id))
        st.actions_left = 2
        with self.assertRaises(Exception):
            st.apply_action(Action("build_industry", st.players[0].hand[0].id, slot_id=slot.id))

    def test_link_extends_network(self):
        st = fresh()
        # Build a canal coalwick-millford with a town card.
        card = give_card(st, target="coalwick")
        st.apply_action(Action("build_link", card.id, edge_id="coalwick_millford", link_kind="canal"))
        comp = st.component(0, "millford")
        self.assertIn("coalwick", comp)
        # Opponent's network is unaffected.
        self.assertNotIn("coalwick", st.component(1, "millford"))

    def test_era2_slot_blocked_in_era1(self):
        st = fresh()
        from src.content import SLOTS
        slot = next(s for s in SLOTS if s.level == 2 and s.era == 2)
        card = give_card(st, target=slot.town)
        with self.assertRaises(ValueError):
            st.apply_action(Action("build_industry", card.id, slot_id=slot.id))
        self.assertIsNone(find(st, slot_id=slot.id))


class ProduceSellTests(unittest.TestCase):
    def _mill_with_coal_and_beer(self, st):
        """Player 0: mine in Coalwick, brewery in Millford, mill in Millford, linked."""
        from src.content import SLOTS

        def build(town, kind, level=1):
            slot = next(s for s in SLOTS if s.town == town and s.kind == kind and s.level == level)
            st.actions_left = 2
            st.apply_action(Action("build_industry", give_card(st, target=town).id, slot_id=slot.id))
            return st.tiles[-1]

        mine = build("coalwick", "mine")
        brewery = build("millford", "brewery")
        mill = build("millford", "mill")
        st.actions_left = 2
        st.apply_action(Action("build_link", give_card(st, target="coalwick").id,
                               edge_id="coalwick_millford", link_kind="canal"))
        return mine, brewery, mill

    def test_mill_production_consumes_network_coal(self):
        st = fresh()
        mine, brewery, mill = self._mill_with_coal_and_beer(st)
        coal_before = st.resource_in_network(0, "millford", "coal")
        st.actions_left = 2
        st.apply_action(Action("produce", give_card(st, target="millford").id, tile_id=mill.id))
        self.assertEqual(mill.on_tile, 1)
        self.assertEqual(st.resource_in_network(0, "millford", "coal"), coal_before - 1)

    def test_production_blocked_without_network_coal(self):
        st = fresh()
        from src.content import SLOTS
        slot = next(s for s in SLOTS if s.town == "millford" and s.kind == "mill")
        st.apply_action(Action("build_industry", give_card(st, target="millford").id, slot_id=slot.id))
        mill = st.tiles[-1]
        st.actions_left = 2
        with self.assertRaises(ValueError):
            st.apply_action(Action("produce", give_card(st, target="millford").id, tile_id=mill.id))

    def test_sell_cloth_consumes_beer_pays_and_flips(self):
        st = fresh()
        mine, brewery, mill = self._mill_with_coal_and_beer(st)
        # Produce cloth, link onward to Portside merchant.
        st.actions_left = 2
        st.apply_action(Action("produce", give_card(st, target="millford").id, tile_id=mill.id))
        st.actions_left = 2
        st.apply_action(Action("build_link", give_card(st, target="millford").id,
                               edge_id="millford_portside", link_kind="canal"))
        beer_before = st.resource_in_network(0, "millford", "beer")
        money_before, vp_before = st.players[0].money, st.players[0].vp
        st.actions_left = 2
        give_card(st, target="portside")   # selling needs a matching card
        action = next(a for a in st.legal_actions()
                      if a.type == "sell" and a.tile_id == mill.id)
        st.apply_action(action)
        self.assertEqual(st.resource_in_network(0, "millford", "beer"), beer_before - 1)
        self.assertGreater(st.players[0].money, money_before)
        self.assertGreater(st.players[0].vp, vp_before)
        self.assertTrue(mill.flipped)
        self.assertEqual(st.sold_cloth, 1)

    def test_loan_limit_and_income_penalty(self):
        st = fresh(mode="era1")
        for _ in range(3):
            st.actions_left = 1
            st.apply_action(Action("loan", give_card(st).id))
        self.assertEqual(st.players[0].loans, 3)
        st.actions_left = 1
        with self.assertRaises(ValueError):
            st.apply_action(Action("loan", give_card(st).id))
        st.actions_left = 1
        with self.assertRaises(ValueError):
            st.apply_action(Action("loan"))  # loan must discard a card
        money = st.players[0].money
        st.deck = []
        st.current_idx = 0
        st.advance_turn()  # era1 -> game over, income applies
        self.assertEqual(st.phase, "game_over")
        self.assertEqual(st.players[0].money, max(0, money - 15))


class EraFlowTests(unittest.TestCase):
    def test_era1_mode_ends_after_one_era(self):
        st = fresh(mode="era1")
        st.deck = []
        st.advance_turn()
        self.assertEqual(st.phase, "game_over")
        self.assertEqual(len(st.scores()), 2)

    def test_era2_transition_resets_merchants_and_deals_fresh_deck(self):
        st = fresh(mode="era2")
        st.merchants[0].filled_by = 1
        st.deck = []
        st.advance_turn()
        self.assertEqual(st.era, 2)
        self.assertEqual(st.phase, "playing")
        self.assertGreater(len(st.deck), 0)
        self.assertTrue(all(m.filled_by is None for m in st.merchants))

    def test_endless_loop_pause_and_continue(self):
        st = fresh(mode="endless")
        st.deck = []
        st.advance_turn()
        self.assertEqual(st.phase, "endless_choice")
        self.assertEqual(st.loop_num, 2)
        st.continue_endless()
        self.assertEqual(st.phase, "playing")
        st.deck = []
        st.advance_turn()
        self.assertEqual(st.phase, "endless_choice")
        st.finish_endless()
        self.assertEqual(st.phase, "game_over")

    def test_rail_only_in_era2(self):
        st = fresh(mode="era2")
        card = give_card(st, target="coalwick")
        with self.assertRaises(ValueError):
            st.apply_action(Action("build_link", card.id, edge_id="coalwick_millford", link_kind="rail"))


class AiAndSimTests(unittest.TestCase):
    def test_ai_takes_a_full_turn_legally(self):
        import random
        st = fresh()
        take_ai_turn(st, "normal", random.Random(1))
        self.assertEqual(st.actions_left, 0)

    def test_ai_prefers_selling_when_possible(self):
        from src.engine import BuiltLink, Tile
        st = fresh()
        st.tiles = [
            Tile(1, 0, "coalwick", "mine", 1, "coalwick_mine1", 1, {"coal": 1}),
            Tile(2, 0, "millford", "brewery", 1, "millford_brewery1", 1, {"beer": 1}),
            Tile(3, 0, "millford", "mill", 1, "millford_mill1", 1, {"cloth": 1}),
        ]
        st.next_tile_id = 4
        st.links = [BuiltLink("coalwick_millford", "canal", 0),
                    BuiltLink("millford_portside", "canal", 0)]
        give_card(st, target="portside")
        self.assertIsNotNone(find(st, type="sell"))
        self.assertEqual(choose_action(st, "hard").type, "sell")

    def test_full_ai_demo_game_completes(self):
        st = run_demo(seed=123, mode="era2", players=2)
        self.assertEqual(st.phase, "game_over")
        self.assertGreater(sum(t is not None for t in st.tiles), 0)
        self.assertTrue(st.scores())

    def test_endless_demo_completes(self):
        st = run_demo(seed=99, mode="endless", players=2)
        self.assertEqual(st.phase, "game_over")
        self.assertGreaterEqual(st.loop_num, 2)


class SerialisationTests(unittest.TestCase):
    def test_roundtrip(self):
        import random
        st = fresh(mode="endless")
        take_ai_turn(st, "normal", random.Random(3))
        data = st.to_dict()
        restored = GameState.from_dict(data)
        self.assertEqual(restored.mode, st.mode)
        self.assertEqual(restored.era, st.era)
        self.assertEqual(len(restored.players), len(st.players))
        self.assertEqual([len(p.hand) for p in restored.players],
                         [len(p.hand) for p in st.players])
        self.assertEqual(len(restored.tiles), len(st.tiles))
        self.assertEqual(len(restored.deck), len(st.deck))
        self.assertEqual([c.id for c in restored.deck], [c.id for c in st.deck])


if __name__ == "__main__":
    unittest.main()

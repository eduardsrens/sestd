import unittest

from life_model import Cell, LifeModel, named_patterns, parse_rules


class LifeModelTests(unittest.TestCase):
    def test_block_is_a_still_life_and_ages(self):
        model = LifeModel(10, 10)
        for coordinate in ((4, 4), (5, 4), (4, 5), (5, 5)):
            model.set_cell(*coordinate, True)

        model.step()

        self.assertEqual(len(model.cells), 4)
        self.assertTrue(all(cell.age == 2 for cell in model.cells.values()))

    def test_blinker_returns_to_original_state_after_two_steps(self):
        model = LifeModel(10, 10)
        original = {(4, 5), (5, 5), (6, 5)}
        for x, y in original:
            model.set_cell(x, y, True)

        model.step()
        self.assertEqual(set(model.cells), {(5, 4), (5, 5), (5, 6)})
        model.step()
        self.assertEqual(set(model.cells), original)

    def test_glider_moves_across_toroidal_edge(self):
        model = LifeModel(20, 20)
        pattern = named_patterns()["Planieris"]
        model.place_pattern(pattern, 18, 18)
        start = set(model.cells)

        for _ in range(4):
            model.step()

        expected = {((x + 1) % model.width, (y + 1) % model.height) for x, y in start}
        self.assertEqual(set(model.cells), expected)

    def test_rules_parse_and_reject_invalid_values(self):
        self.assertEqual(parse_rules("b36/s23"), (frozenset({3, 6}), frozenset({2, 3})))
        with self.assertRaises(ValueError):
            parse_rules("B9/S23")
        with self.assertRaises(ValueError):
            parse_rules("B33/S23")

    def test_birth_inherits_majority_neighbor_owner(self):
        model = LifeModel(10, 10, two_player=True, seed=1)
        for x, y, owner in (
            (4, 4, 1),
            (5, 4, 1),
            (6, 4, 2),
        ):
            model.set_cell(x, y, True, owner)

        model.step()

        self.assertEqual(model.cells[(5, 5)], Cell(age=1, owner=1))

    def test_save_data_round_trip_preserves_state(self):
        model = LifeModel(12, 9, two_player=True, seed=7)
        model.set_rules("B36/S23")
        for x, y in ((2, 3), (3, 3), (2, 4), (3, 4)):
            model.set_cell(x, y, True, owner=2 if (x, y) == (2, 3) else 1)
        model.step()

        restored = LifeModel.from_dict(model.to_dict(), seed=7)

        self.assertEqual(restored.width, model.width)
        self.assertEqual(restored.height, model.height)
        self.assertEqual(restored.generation, model.generation)
        self.assertEqual(restored.rule_text, model.rule_text)
        self.assertEqual(restored.cells, model.cells)
        self.assertTrue(restored.two_player)
        self.assertIn(Cell(age=2, owner=2), restored.cells.values())

    def test_named_pattern_sizes(self):
        patterns = named_patterns()
        self.assertEqual(len(patterns["Planieris"]), 5)
        self.assertEqual(len(patterns["Pulsars"]), 48)
        self.assertEqual(len(patterns["Gosper planieru lielgabals"]), 36)

    def test_100_by_100_board_advances(self):
        model = LifeModel(100, 100, seed=12)
        model.randomize(0.3)

        model.step()

        self.assertEqual(model.generation, 1)
        self.assertLessEqual(len(model.cells), 10000)


if __name__ == "__main__":
    unittest.main()

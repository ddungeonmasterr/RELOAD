"""Regression checks for decision criteria and persisted strategy results."""
import json
import unittest
from reload_app.services import strategy as s


class Strategy22Tests(unittest.TestCase):
    def test_maximin_and_regret_can_choose_different_rows(self):
        matrix = [[(6, 0), (6, 0)], [(100, 0), (0, 0)]]
        self.assertEqual(s.analyze_matrix(matrix)['recommended'], [0])
        self.assertEqual(s.analyze_matrix(matrix, criterion='regret')['recommended'], [1])

    def test_expected_scenario_and_tie(self):
        matrix = [[(10, 0), (0, 0)], [(0, 0), (10, 0)]]
        self.assertEqual(s.analyze_matrix(matrix, .8, 'expected')['recommended'], [0])
        result = s.analyze_matrix(matrix, .5, 'expected')
        self.assertEqual(result['recommended'], [0, 1])
        self.assertEqual(result['switch_probability'], .5)

    def test_mixed_equilibrium(self):
        result = s.analyze_matrix([[(1, -1), (-1, 1)], [(-1, 1), (1, -1)]])
        self.assertEqual(result['pure_nash'], [])
        self.assertEqual(result['mixed_nash']['studio_first'], .5)
        self.assertEqual(result['mixed_nash']['client_first'], .5)

    def test_invalid_and_nonfinite_scenarios_rejected(self):
        matrix = [[(1, 1), (2, 2)], [(3, 3), (4, 4)]]
        for probability in (-1, 1.1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                s.analyze_matrix(matrix, probability)
        with self.assertRaises(ValueError):
            s.analyze_matrix([[(float('nan'), 1)] * 2] * 2)

    def test_cooperation_survives_database_json(self):
        saved = json.loads(json.dumps(s.run_repeated_game(10, 0, 2, s.DEFAULT_PD)))
        result = s.compare_strategies([saved])[0]
        self.assertEqual(result['mutual'], 10)
        self.assertEqual(result['totals'], (30, 30))

    def test_sensitivity_respects_parameter_bounds(self):
        result = s.project_recommendation({'budget': s.MAX_BUDGET, 'bonus': s.MAX_BONUS})
        self.assertEqual(len(result['sensitivity']), 5)
        for row in result['sensitivity']:
            s.validate_game_data(row['parameters'])
        self.assertGreaterEqual(result['stable_scenarios'], 1)


if __name__ == '__main__':
    unittest.main()

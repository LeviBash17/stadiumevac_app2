import unittest
import tempfile
import json
import os

from evacuation import EvacuationSimulation, Exit, Layout
from scenarios import ScenarioError, build_scenario, validate_scenario
from comparison import absolute_difference, longer_label, run_saved_scenario


class EvacuationValidationTests(unittest.TestCase):
    def test_24_person_fixed_seed_completes_above_lower_bound(self):
        layout = Layout(
            120,
            80,
            [],
            [],
            [Exit(57, 80, 63, 80)],
            (0, 0, 120, 80),
        )
        simulation = EvacuationSimulation(layout, 24, 6, 4, 42)

        for _ in range(6000):
            result = simulation.step()
            if result.total_time is not None:
                break

        self.assertIsNotNone(result.total_time)
        self.assertGreaterEqual(result.total_time, 10.0)
        self.assertEqual(result.unreachable_count, 0)
        self.assertLessEqual(result.time_50, result.time_90)
        self.assertLessEqual(result.time_90, result.total_time)

    def test_500_person_fixed_seed_6ft_exit(self):
        layout = Layout(
            120,
            80,
            [],
            [],
            [Exit(57, 80, 63, 80)],
            (0, 0, 120, 80),
        )
        simulation = EvacuationSimulation(layout, 500, 6, 4, 42)

        for _ in range(12000):
            result = simulation.step()
            if result.total_time is not None:
                break

        self.assertIsNotNone(result.total_time)
        self.assertGreaterEqual(result.total_time, 208.33)
        self.assertEqual(result.evacuated_count, 500)
        self.assertEqual(result.unreachable_count, 0)
        self.assertLessEqual(result.time_50, result.time_90)
        self.assertLessEqual(result.time_90, result.total_time)
        self.assertEqual(simulation.remaining_at_one_second[-1], (208.4, 0))

    def test_500_person_fixed_seed_12ft_exit(self):
        layout = Layout(
            120,
            80,
            [],
            [],
            [Exit(54, 80, 66, 80)],
            (0, 0, 120, 80),
        )
        simulation = EvacuationSimulation(layout, 500, 12, 4, 42)

        for _ in range(12000):
            result = simulation.step()
            if result.total_time is not None:
                break

        self.assertIsNotNone(result.total_time)
        self.assertGreaterEqual(result.total_time, 104.17)
        self.assertEqual(result.evacuated_count, 500)
        self.assertEqual(result.unreachable_count, 0)
        self.assertLessEqual(result.time_50, result.time_90)
        self.assertLessEqual(result.time_90, result.total_time)
        self.assertEqual(simulation.remaining_at_one_second[-1], (104.2, 0))

    def test_layout_without_exit_is_blocked(self):
        layout = Layout(
            120,
            80,
            [],
            [],
            [],
            (0, 0, 120, 80),
        )
        simulation = EvacuationSimulation(layout, 24, 6, 4, 42)
        result = simulation.step()

        self.assertTrue(result.blocked)
        self.assertEqual(result.unreachable_count, 24)
        self.assertIsNone(result.total_time)
        self.assertIsNone(result.time_50)
        self.assertIsNone(result.time_90)


class ScenarioValidationTests(unittest.TestCase):
    def test_save_open_round_trip_values(self):
        scenario = build_scenario(
            120,
            80,
            500,
            (0, 0, 120, 80),
            6,
            4,
            "1x",
            42,
            [(10, 10, 30, 10)],
            [(20, 20, 40, 24)],
            [Exit(57, 80, 63, 80)],
        )

        validated = validate_scenario(scenario)

        self.assertEqual(validated["room"]["width_ft"], 120)
        self.assertEqual(validated["room"]["height_ft"], 80)
        self.assertEqual(validated["crowd"]["size_people"], 500)
        self.assertEqual(validated["crowd"]["starting_area"]["x2_ft"], 120)
        self.assertEqual(validated["exit_width_ft"], 6)
        self.assertEqual(validated["walking_speed_ft_s"], 4)
        self.assertEqual(validated["animation_speed"], "1x")
        self.assertEqual(validated["random_seed"], 42)
        self.assertEqual(len(validated["walls"]), 1)
        self.assertEqual(len(validated["obstacles"]), 1)
        self.assertEqual(len(validated["exits"]), 1)

    def test_json_round_trip_and_invalid_file_rejection(self):
        scenario = build_scenario(
            120,
            80,
            500,
            (0, 0, 120, 80),
            6,
            4,
            "1x",
            42,
            [],
            [],
            [Exit(57, 80, 63, 80)],
        )
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "scenario.json")
            with open(path, "w", encoding="utf-8") as file:
                json.dump(scenario, file)
            with open(path, "r", encoding="utf-8") as file:
                loaded = json.load(file)
        self.assertEqual(validate_scenario(loaded)["random_seed"], 42)

        unsupported = dict(scenario)
        unsupported["format_version"] = 999
        with self.assertRaises(ScenarioError):
            validate_scenario(unsupported)

        missing_exit_width = dict(scenario)
        del missing_exit_width["exit_width_ft"]
        with self.assertRaises(ScenarioError):
            validate_scenario(missing_exit_width)


class ComparisonValidationTests(unittest.TestCase):
    def test_compare_6ft_and_12ft_scenarios(self):
        scenario_6ft = build_scenario(
            120,
            80,
            500,
            (0, 0, 120, 80),
            6,
            4,
            "1x",
            42,
            [],
            [],
            [Exit(57, 80, 63, 80)],
        )
        scenario_12ft = build_scenario(
            120,
            80,
            500,
            (0, 0, 120, 80),
            12,
            4,
            "1x",
            42,
            [],
            [],
            [Exit(54, 80, 66, 80)],
        )

        first = run_saved_scenario(scenario_6ft, "6-ft exit", shared_seed=42)
        second = run_saved_scenario(scenario_12ft, "12-ft exit", shared_seed=42)

        self.assertGreaterEqual(first.total_time, 208.33)
        self.assertGreaterEqual(second.total_time, 104.17)
        self.assertEqual(first.unreachable_count, 0)
        self.assertEqual(second.unreachable_count, 0)
        self.assertAlmostEqual(absolute_difference(first.total_time, second.total_time), 104.2, places=1)
        self.assertEqual(longer_label(first, second), "6-ft exit")

    def test_blocked_scenario_is_reported_as_not_available(self):
        scenario = build_scenario(
            120,
            80,
            100,
            (0, 0, 120, 80),
            6,
            4,
            "1x",
            42,
            [(10, 10, 110, 10)],
            [],
            [Exit(57, 80, 63, 80)],
        )
        scenario["obstacles"] = [{
            "x1_ft": 0,
            "y1_ft": 39,
            "x2_ft": 120,
            "y2_ft": 41,
        }]

        run = run_saved_scenario(scenario, "blocked layout", shared_seed=42)

        self.assertTrue(run.blocked)
        self.assertGreater(run.unreachable_count, 0)
        self.assertIsNone(run.total_time)
        self.assertIsNone(run.time_50)
        self.assertIsNone(run.time_90)


if __name__ == "__main__":
    unittest.main()

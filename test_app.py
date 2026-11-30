import unittest

from evacuation import EvacuationSimulation, Exit, Layout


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


if __name__ == "__main__":
    unittest.main()

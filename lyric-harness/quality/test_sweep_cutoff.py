"""Check the native B2 clock arithmetic without sleeping or using real time."""
from random import Random, SystemRandom
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lyric_harness import _sweep_work_cutoff


class SweepWorkCutoffTests(unittest.TestCase):
    def test_drawn_clock_coordinates_and_bounds(self):
        seed = SystemRandom().getrandbits(64)
        print(f"B2 sweep cutoff draw seed: {seed}", flush=True)
        rng = Random(seed)
        for mode in ("reserve", "whole-unit", "no-whole-unit", "spent", "past"):
            # Fractional milliseconds and unrelated time origins make plain
            # seconds-vs-milliseconds or wall-vs-monotonic mistakes observable.
            wall_ms = rng.randrange(10**8, 10**9) + 0.5
            mono_ms = rng.randrange(10**4, 10**6) + 0.25
            whole_unit_ms = rng.randrange(20, 2000)
            reserve_ms = rng.randrange(20, 2000)
            slack_ms = rng.randrange(1, reserve_ms)
            available = {
                "reserve": whole_unit_ms + reserve_ms + slack_ms,
                "whole-unit": whole_unit_ms + slack_ms,
                "no-whole-unit": rng.randrange(1, whole_unit_ms),
                "spent": 0,
                "past": -slack_ms,
            }[mode]
            expected = {"reserve": reserve_ms, "whole-unit": slack_ms}.get(mode, 0)
            with self.subTest(seed=seed, mode=mode, available_ms=available):
                cutoff, allowance = _sweep_work_cutoff(
                    wall_ms + available, wall_ms, mono_ms, reserve_ms, whole_unit_ms)
                remaining = max(0, available)
                self.assertEqual(allowance, expected)
                self.assertLessEqual(allowance, reserve_ms)
                self.assertLessEqual(allowance, max(0, remaining - whole_unit_ms))
                self.assertEqual(cutoff, mono_ms + remaining - allowance)
                self.assertGreaterEqual(cutoff, mono_ms)
                if available <= 0:
                    self.assertEqual(cutoff, mono_ms)


if __name__ == "__main__":
    unittest.main()

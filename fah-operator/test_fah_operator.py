"""Unit tests for the F@H operator decision logic. Run: python3 -m unittest -v"""

import unittest

from fah_operator import Job, plan


def fleet(running=0, pending=0, failed=0):
    jobs, n = [], 0
    for phase, count in (("Running", running), ("Pending", pending),
                         ("Failed", failed)):
        for _ in range(count):
            n += 1
            jobs.append(Job(name=f"fah-{n}", phase=phase))
    return jobs


class PlanTests(unittest.TestCase):
    def test_healthy_fleet_is_noop(self):
        p = plan(fleet(running=8))
        self.assertTrue(p.noop)
        self.assertEqual(p.running, 8)

    def test_at_floor_is_noop(self):
        # Hysteresis: exactly at the floor, do nothing.
        self.assertTrue(plan(fleet(running=4)).noop)

    def test_below_floor_tops_up_to_target(self):
        p = plan(fleet(running=3))
        self.assertEqual(len(p.to_start), 5)  # 3 + 5 = target 8

    def test_pending_counts_toward_target(self):
        p = plan(fleet(running=2, pending=3))
        self.assertEqual(len(p.to_start), 3)  # 2 + 3 + 3 = 8

    def test_failed_slots_are_reused_first(self):
        jobs = [Job("fah-1", "Running"), Job("fah-2", "Failed"),
                Job("fah-3", "Running")]
        p = plan(jobs, target=4, floor=4)
        self.assertEqual(p.to_start, ["fah-2", "fah-4"])

    def test_empty_fleet_starts_full_target(self):
        p = plan([])
        self.assertEqual(p.to_start, [f"fah-{i}" for i in range(1, 9)])

    def test_custom_target_and_floor(self):
        p = plan(fleet(running=1), target=3, floor=2)
        self.assertEqual(len(p.to_start), 2)


if __name__ == "__main__":
    unittest.main()

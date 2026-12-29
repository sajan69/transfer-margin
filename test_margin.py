import unittest

from margin import compare, seconds


class Connections(unittest.TestCase):
    def test_overnight_skips_another_tight_departure(self):
        self.assertEqual(
            compare("23:58:00", ["24:07:00", "24:01:00", "23:59:00", "00:05:00"], 240),
            [
                "23:59:00: margin -180 s",
                "Alternative 24:07:00: wait 540 s from arrival",
            ],
        )

    def test_exact_minimum_and_duplicate_times(self):
        self.assertEqual(
            compare("7:00:00", ["7:05:00", "07:05:00", "07:10:00"], 120, 300),
            ["07:05:00: margin +0 s", "Alternative 07:10:00: wait 600 s from arrival"],
        )

    def test_one_second_short(self):
        self.assertEqual(
            compare("12:00:01", ["12:02:00"], 120, 60),
            ["12:02:00: margin -1 s", "No later feasible departure listed"],
        )

    def test_no_rollover_inferred(self):
        for times in ([], ["00:05:00"]):
            self.assertEqual(
                compare("23:50:00", times, 0),
                ["No departure listed at or after arrival"],
            )

    def test_invalid_inputs(self):
        for value in ("25:60:00", "12:00:60", "7:00", "-1:00:00", "１:00:00"):
            with self.assertRaises(ValueError):
                seconds(value)
        for walk, minimum in ((-1, 0), (0, -1)):
            with self.assertRaises(ValueError):
                compare("07:00:00", [], walk, minimum)

import unittest

from tools.compare import compare


def data():
    for seed in (40, 41):
        for a in ("原版", "改版"):
            for seat in (0, 1):
                left, right = (a, "伏击") if seat == 0 else ("伏击", a)
                yield {
                    "seed": seed,
                    "case": "默认",
                    "left": left,
                    "right": right,
                    "won": a if seed == 40 and a == "改版" else "",
                    "mines0": 1,
                    "mines1": 2,
                    "surfaces0": 0,
                    "surfaces1": 1,
                }


class ComparisonTests(unittest.TestCase):
    def test_groups_by_chart_and_selects_metrics_for_each_side(self):
        (group,) = compare(data(), "原版", "改版")
        self.assertEqual(group["opponent"], "伏击")
        self.assertEqual(group["maps"], 2)
        self.assertEqual(group["wins"], (0, 2))
        self.assertEqual(group["mines"], (6, 6))
        self.assertEqual(group["surfaces"], (2, 2))
        self.assertAlmostEqual(group["effect"], 50)
        self.assertAlmostEqual(group["margin"], 98)

    def test_no_implicit_pairing_when_one_seat_is_missing_or_duplicated(self):
        rows = list(data())
        for bad in [rows[:-1], rows + rows[:1], []]:
            with self.assertRaises(ValueError):
                compare(bad, "原版", "改版")

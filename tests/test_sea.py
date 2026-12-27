import unittest

from submarine import sea


class ChartTests(unittest.TestCase):
    def test_horizontal_and_diagonal_fans(self):
        self.assertTrue(sea.in_fan((4, 4), "e", 9))
        self.assertFalse(sea.in_fan((4, 5), "e", 9))
        self.assertTrue(sea.in_fan((9, 0), "ne", 9))
        self.assertFalse(sea.in_fan((9, -1), "ne", 9))
        self.assertFalse(sea.in_fan((-1, -2), "ne", 9))
        self.assertFalse(sea.in_fan((0, 0), "ne", 9))

    def test_rock_reflects_and_casts_shadow_both_ways(self):
        rocks = {(4, 2)}
        self.assertTrue(sea.clear((1, 2), (4, 2), rocks))
        self.assertFalse(sea.clear((1, 2), (6, 2), rocks))
        self.assertTrue(sea.clear((1, 2), (6, 5), rocks))
        for y in range(-3, 9):
            for x in range(-1, 10):
                self.assertEqual(sea.clear((1, 2), (x, y), rocks), sea.clear((x, y), (1, 2), rocks))

    def test_navigation_cannot_cut_through_touching_reefs(self):
        self.assertFalse(sea.clear((1, 1), (2, 2), {(1, 2), (2, 1)}))
        self.assertTrue(sea.clear((1, 1), (2, 2), {(1, 2)}))

    def test_chart_reproducible_and_connected(self):
        for size in [17, 24, 100]:
            chart = sea.make_chart(size, 8)
            self.assertEqual(chart, sea.make_chart(size, 8))
            self.assertGreater(len(chart.rocks), 0)
            mid = size // 2
            reached = {(mid, mid)}
            todo = list(reached)
            while todo:
                p = todo.pop()
                for d in sea.DIRS:
                    q = sea.add(p, sea.DIRS[d])
                    if chart.can_move(p, q) and q not in reached:
                        reached.add(q)
                        todo.append(q)
            self.assertEqual(len(reached) + len(chart.rocks), size**2)

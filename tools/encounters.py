"""在无障碍方格地图上，精确计算初始覆盖至少一名对手的概率。"""

from collections import Counter
from fractions import Fraction
from math import comb

HEADINGS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


def coverage(side, radius, headings=(None,)):
    """统计每种有效覆盖格数出现的次数，默认全向，指定方向时取 90° 扇形。

    >>> sorted(coverage(3, 1).items())
    [(2, 4), (3, 4), (4, 1)]
    >>> sorted(coverage(3, 1, [(1, 1)]).items())
    [(0, 1), (1, 4), (2, 4)]
    """
    counts = Counter()
    axis = range(-radius, radius + 1)
    disc = [(x, y) for x in axis for y in axis if 0 < x * x + y * y <= radius * radius]
    for heading in headings:
        offsets = disc
        if heading is not None:
            # 点积 ≥ 叉积绝对值等价于夹角 ≤ 45°，边界也计入。
            u, v = heading
            offsets = [(x, y) for x, y in disc if u * x + v * y >= abs(u * y - v * x)]
        for x in range(side):
            for y in range(side):
                k = sum(0 <= x + dx < side and 0 <= y + dy < side for dx, dy in offsets)
                counts[k] += 1
    return counts


def chance(side, players, counts):
    """给定覆盖格数的频次表，求至少覆盖一名对手的概率。

    >>> chance(3, 2, coverage(3, 1))
    Fraction(1, 3)
    >>> chance(3, 2, coverage(3, 1, HEADINGS))
    Fraction(1, 8)
    >>> chance(3, 9, coverage(3, 1))
    Fraction(1, 1)
    """
    cells = side * side - 1
    misses = sum(freq * comb(cells - k, players - 1) for k, freq in counts.items())
    outcomes = sum(counts.values()) * comb(cells, players - 1)
    return 1 - Fraction(misses, outcomes)


if __name__ == "__main__":
    size = 100
    scans = [coverage(size, 5), coverage(size, 9), coverage(size, 9, HEADINGS)]
    print("总人数\t半径 5\t半径 9\t半径 9 单扇区")
    for n in (100, 10, 5, 2):
        print(n, *(f"{float(chance(size, n, scan)):.2%}" for scan in scans), sep="\t")

"""Render a repeatable reef continuity fixture with the production canvas painter."""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PATTERN = (
    ".....................",
    ".....#....#####..##..",
    ".###.#....#...#..#...",
    ".....###..#...####.#.",
    "..........#...#..###.",
    ".##...#...##..#...#..",
    "..##.###...####..##..",
    "......#..............",
    ".....................",
)


def main():
    points = [[x, y] for y, row in enumerate(PATTERN) for x, ch in enumerate(row) if ch == "#"]
    with sync_playwright() as browser:
        engine = browser.chromium.launch()
        page = engine.new_page(viewport={"width": 1470, "height": 630})
        page.set_content('<style>body{margin:0}</style><canvas width="1470" height="630"></canvas>')
        for asset in ("reefs.js", "map.js"):
            page.add_script_tag(path=str(ROOT / "submarine" / "gui" / asset))
        page.evaluate(
            """rocks => {
              const c=document.querySelector("canvas").getContext("2d");
              c.drawImage(SeaMap.paint.backdrop({rocks,seed:40},1470),0,0);
            }""",
            points,
        )
        page.screenshot(path=str(ROOT / "docs" / "reefs-v4.png"))
        engine.close()


if __name__ == "__main__":
    main()

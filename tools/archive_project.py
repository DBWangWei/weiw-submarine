"""Collect the design, programs and reference data without personal sessions."""

import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def build(output):
    paths = [
        ROOT / name
        for name in (
            "README.md",
            "Submarine.command",
            "Submarine GUI.command",
            "pyproject.toml",
            ".gitignore",
        )
    ]
    for name in ("submarine", "tests", "tools", "strategies", "experiments", "docs"):
        for path in sorted((ROOT / name).rglob("*")):
            if (
                path.is_file()
                and not path.is_symlink()
                and path.suffix != ".pyc"
                and not any(
                    part.startswith(".") or part == "__pycache__"
                    for part in path.relative_to(ROOT).parts
                )
            ):
                paths.append(path)
    with ZipFile(output, "x", ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, Path("submarine") / path.relative_to(ROOT))
    return hashlib.sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="封存整个项目，排除个人对局和自行运行的 runs 目录")
    parser.add_argument("output", type=Path, help="另存的新 ZIP 文件")
    args = parser.parse_args()
    try:
        print(build(args.output), args.output)
    except OSError as exc:
        parser.error(str(exc))

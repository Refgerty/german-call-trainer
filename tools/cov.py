"""Line coverage for src/anruf_trainer with Python 3.12 sys.monitoring (no third-party tools).

Usage: python tools/cov.py [extra pytest args]
Exit code: pytest's code if tests fail, 2 if total coverage is below FAIL_UNDER, else 0.
"""
from __future__ import annotations

import sys
import unicodedata
from pathlib import Path
from types import CodeType

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "anruf_trainer"
FAIL_UNDER = 80.0


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def executable_lines(path: Path) -> set[int]:
    code = compile(path.read_text(encoding="utf-8"), str(path), "exec")
    lines: set[int] = set()
    stack: list[CodeType] = [code]
    while stack:
        current = stack.pop()
        lines.update(line for _, _, line in current.co_lines() if line)
        stack.extend(c for c in current.co_consts if isinstance(c, CodeType))
    return lines


def collapse(numbers: list[int]) -> str:
    ranges: list[str] = []
    for n in numbers:
        if ranges and int(ranges[-1].split("-")[-1]) == n - 1:
            ranges[-1] = f"{ranges[-1].split('-')[0]}-{n}"
        else:
            ranges.append(str(n))
    return ",".join(ranges)


def run_tests(args: list[str]) -> tuple[int, dict[str, set[int]]]:
    import pytest

    hits: dict[str, set[int]] = {}
    prefix = nfc(str(SRC))
    mon = sys.monitoring
    tool = mon.COVERAGE_ID

    def on_line(code: CodeType, line: int) -> object:
        name = nfc(code.co_filename)
        if name.startswith(prefix):
            hits.setdefault(name, set()).add(line)
        return mon.DISABLE

    mon.use_tool_id(tool, "anruf-trainer-cov")
    mon.register_callback(tool, mon.events.LINE, on_line)
    mon.set_events(tool, mon.events.LINE)
    try:
        exit_code = int(pytest.main(["-q", str(ROOT / "tests"), *args]))
    finally:
        mon.set_events(tool, 0)
        mon.register_callback(tool, mon.events.LINE, None)
        mon.free_tool_id(tool)
    return exit_code, hits


def main() -> int:
    exit_code, hits = run_tests(sys.argv[1:])
    total_lines = total_hit = 0
    print(f"\n{'module':<22}{'lines':>7}{'hit':>7}{'cover':>9}  missing")
    for path in sorted(SRC.rglob("*.py")):
        lines = executable_lines(path)
        hit = lines & hits.get(nfc(str(path)), set())
        pct = 100.0 * len(hit) / len(lines) if lines else 100.0
        total_lines += len(lines)
        total_hit += len(hit)
        print(f"{path.relative_to(SRC).as_posix():<22}{len(lines):>7}{len(hit):>7}{pct:>8.1f}%  {collapse(sorted(lines - hit))}")
    total = 100.0 * total_hit / total_lines if total_lines else 100.0
    print(f"{'TOTAL':<22}{total_lines:>7}{total_hit:>7}{total:>8.1f}%")
    if exit_code != 0:
        return exit_code
    return 0 if total >= FAIL_UNDER else 2


if __name__ == "__main__":
    sys.exit(main())

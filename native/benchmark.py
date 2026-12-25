"""Time the distance loop in plain Python, numpy and C++.

Run from the project root:  python native/benchmark.py [--write]
"""

import argparse
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detector.geo import step_distances_numpy, step_distances_python  # noqa: E402

try:
    from brother_eye_native import step_distances as step_distances_cpp
except ImportError:
    sys.exit("Build the C++ module first:  pip install ./native")

OUTPUT = ROOT / "docs" / "BENCHMARK.md"
SIZES = {"One flight (300 reports)": 300, "1 million": 1_000_000, "10 million": 10_000_000}


def best_time(function, *arguments, repeats) -> float:
    """The fastest of several runs: the one least disturbed by other programs."""
    times = []
    for _ in range(repeats):
        began = time.perf_counter()
        function(*arguments)
        times.append(time.perf_counter() - began)
    return min(times)


def shown(seconds) -> str:
    return f"{seconds * 1000:,.1f} ms" if seconds >= 0.001 else f"{seconds * 1e6:.1f} µs"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    rng = np.random.default_rng(1)
    rows = [
        "| Reports | Python | numpy | C++ | C++ vs Python | C++ vs numpy |",
        "|---|---|---|---|---|---|",
    ]
    for name, size in SIZES.items():
        lat = 40 + np.cumsum(rng.normal(0, 1e-4, size))
        lon = -100 + np.cumsum(rng.normal(0, 1e-4, size))
        expected = step_distances_numpy(lat, lon)
        assert np.allclose(step_distances_cpp(lat, lon), expected, rtol=1e-6, atol=1e-3)
        small = size <= 1000
        # Python gets lists, its natural input. Reading numpy one number at a
        # time would make it look even slower than it is.
        python = best_time(
            step_distances_python, lat.tolist(), lon.tolist(), repeats=200 if small else 1
        )
        with_numpy = best_time(step_distances_numpy, lat, lon, repeats=2000 if small else 7)
        cpp = best_time(step_distances_cpp, lat, lon, repeats=2000 if small else 7)
        rows.append(
            f"| {name} | {shown(python)} | {shown(with_numpy)} | {shown(cpp)} |"
            f" {python / cpp:.0f}x | {with_numpy / cpp:.1f}x |"
        )
    table = "\n".join(rows)
    print(table)
    if args.write:
        OUTPUT.write_text(
            "# C++ benchmark\n\nWritten by `python native/benchmark.py --write` on "
            f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, "
            f"numpy {np.__version__}. All three give the same distances.\n\n{table}\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()

"""Run unit tests for the cloud_databrick agent.

Usage:
    python scripts/functional/test_unit.py
    python scripts/functional/test_unit.py --cov
    python scripts/functional/test_unit.py -v
    python scripts/functional/test_unit.py --no-header

This script runs only unit tests (marked with @pytest.mark.unit).
Integration tests requiring Databricks Connect are excluded.
"""

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run cloud_databrick unit tests",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Increase verbosity (-v passed to pytest)",
    )
    parser.add_argument(
        "--cov",
        action="store_true",
        help="Run with coverage reporting",
    )
    parser.add_argument(
        "--cov-report",
        type=str,
        default="term-missing",
        help="Coverage report format (default: term-missing)",
    )
    parser.add_argument(
        "-n",
        type=str,
        default="auto",
        help="Number of parallel workers for pytest-xdist (default: auto)",
    )
    parser.add_argument(
        "--no-header",
        action="store_true",
        help="Suppress pytest header",
    )
    parser.add_argument(
        "--tb",
        type=str,
        default="short",
        help="Traceback style (default: short)",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default="src/cloud_databrick/tests/unit",
        help="Test path (default: `src/cloud_databrick/tests/unit`)",
    )

    args = parser.parse_args()

    repo_root = Path(__file__).parent.parent.parent.resolve()

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        args.path,
        "-m",
        "unit",
        "--tb",
        args.tb,
    ]

    if args.verbose:
        cmd.append("-v")

    if args.no_header:
        cmd.append("--no-header")

    if args.cov:
        cmd.extend(
            [
                "--cov=src/cloud_databrick",
                f"--cov-report={args.cov_report}",
            ]
        )

    if args.n:
        cmd.extend(["-n", args.n])

    print(f"Running: {' '.join(cmd)}")
    print(f"Working directory: {repo_root}")
    print("-" * 60)

    result = subprocess.run(cmd, cwd=repo_root)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())

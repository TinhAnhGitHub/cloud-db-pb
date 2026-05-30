"""Databricks job test runner - executes integration tests on a Databricks cluster.

Usage as Databricks job entry point:
    python -m cloud_databrick.tests.test_databrick --marker=integration

Or via console script:
    data_analyst_agent_test_integration --marker=integration --catalog=ae_eco_datacatalog_dev --schema=kfv

This script uses pytest --pyargs mode for cross-platform test discovery:
- Local: tests found via src/cloud_databrick/tests (pythonpath = src)
- Databricks: tests found via installed cloud_databrick.tests package
"""

import argparse
import subprocess
import sys
import os
from pathlib import Path


def main() -> int:
    print(f"Current working directory: {Path.cwd()}")
    print(f"Current file location: {Path(__file__)}")

    parser = argparse.ArgumentParser(
        description="Run cloud_databrick tests on Databricks cluster",
    )
    parser.add_argument(
        "--marker",
        type=str,
        default="integration",
        help="pytest marker to filter tests (default: integration)",
    )
    parser.add_argument(
        "--catalog",
        type=str,
        default="ae_eco_datacatalog_dev",
        help="Unity Catalog catalog name for test data",
    )
    parser.add_argument(
        "--schema",
        type=str,
        default="cloud_databrick",
        help="Unity Catalog schema name for test data",
    )
    parser.add_argument(
        "--test_module",
        type=str,
        default="cloud_databrick.tests",
        help="Python module path for tests (default: cloud_databrick.tests)",
    )
    parser.add_argument(
        "--tb",
        type=str,
        default="short",
        help="Traceback style (default: short)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Increase verbosity",
    )
    parser.add_argument(
        "--no_header",
        action="store_true",
        help="Suppress pytest header",
    )
    parser.add_argument(
        "--cov",
        action="store_true",
        help="Run with coverage reporting",
    )
    args = parser.parse_args()

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "--pyargs",
        args.test_module,
        "-m",
        args.marker,
        "--tb",
        args.tb,
        "-v",  # Always verbose to show skip reasons
        "-s",  # Disable capture to see fixture debug prints
        "-rs",  # Show skip reasons
    ]

    if args.verbose:
        cmd.append("-vv")

    if args.no_header:
        cmd.append("--no-header")

    if args.cov:
        # Coverage module path works in both contexts
        cmd.extend(
            [
                "--cov=cloud_databrick",
                "--cov-report=term-missing",
            ]
        )

    env = {
        **dict(os.environ),
        "TEST_CATALOG": args.catalog,
        "TEST_SCHEMA": args.schema,
    }

    print("Running Databricks tests")
    print(f"  Marker: {args.marker}")
    print(f"  Test module: {args.test_module}")
    print(f"  Catalog: {args.catalog}")
    print(f"  Schema: {args.schema}")
    print(f"  Command: {' '.join(cmd)}")
    print(f"  Working directory: {Path.cwd()}")
    print("-" * 60)

    result = subprocess.run(cmd, env=env)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())

"""Run end-to-end tests against the live Data Analyst Agent serving endpoint.

Usage:
    python scripts/functional/test_e2e.py
    python scripts/functional/test_e2e.py -v
    python scripts/functional/test_e2e.py --endpoint data_analyst_agent-dev

Requires a deployed serving endpoint and Databricks network access.
"""

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run cloud_databrick e2e tests against live endpoint",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Increase verbosity (-v passed to pytest)",
    )
    parser.add_argument(
        "--endpoint",
        type=str,
        default="data_analyst_agent-dev",
        help="Serving endpoint name (default: data_analyst_agent-dev)",
    )
    parser.add_argument(
        "--tb",
        type=str,
        default="short",
        help="Traceback style (default: short)",
    )
    parser.add_argument(
        "--no-header",
        action="store_true",
        help="Suppress pytest header",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default="src/cloud_databrick/tests/e2e",
        help="Test path (default: `src/cloud_databrick/tests/e2e`)",
    )

    args = parser.parse_args()

    repo_root = Path(__file__).parent.parent.parent.resolve()

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        args.path,
        "-m",
        "e2e",
        "--tb",
        args.tb,
        "-s",
    ]

    if args.verbose:
        cmd.append("-v")

    if args.no_header:
        cmd.append("--no-header")

    env = {
        **dict(__import__("os").environ),
        "E2E_ENDPOINT": args.endpoint,
    }

    print(f"Running: {' '.join(cmd)}")
    print(f"Working directory: {repo_root}")
    print(f"Endpoint: {args.endpoint}")
    print("-" * 60)

    result = subprocess.run(cmd, cwd=repo_root, env=env)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())

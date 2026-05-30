#!/usr/bin/env bash
# Clean build artifacts (dist, requirements, wheels in app dir)
# Usage: ./scripts/clean.sh

set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/functional/deploy.py clean

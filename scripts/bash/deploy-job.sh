#!/usr/bin/env bash
# Deploy batch job to Databricks
# Usage: ./scripts/deploy-job.sh [--run] [--profile PROFILE] [cluster_id]

set -euo pipefail
cd "$(dirname "$0")/.."

RUN_FLAG=""
PROFILE=""
CLUSTER_ID=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --run)
            RUN_FLAG="--run"
            shift
            ;;
        --profile)
            PROFILE="$2"
            shift 2
            ;;
        --profile=*)
            PROFILE="${1#*=}"
            shift
            ;;
        *)
            CLUSTER_ID="$1"
            shift
            ;;
    esac
done

python scripts/functional/deploy.py deploy-job $RUN_FLAG --profile "${PROFILE:-}" --cluster-id "${CLUSTER_ID:-}"

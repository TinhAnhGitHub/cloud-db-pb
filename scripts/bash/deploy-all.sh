#!/usr/bin/env bash
# Deploy all resources to Databricks (app, job, agent)
# Usage: ./scripts/deploy-all.sh [--profile PROFILE] [cluster_id]

set -euo pipefail
cd "$(dirname "$0")/.."

PROFILE=""
CLUSTER_ID=""

while [[ $# -gt 0 ]]; do
    case "$1" in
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

python scripts/functional/deploy.py deploy-all --profile "${PROFILE:-}" --cluster-id "${CLUSTER_ID:-}"

#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ENVIRONMENT="${1:-dev}"

case "$ENVIRONMENT" in
  dev)
    WORKFLOW="cd-dev.yml"
    BRANCH="dev"
    ARTIFACT="dbt-state-dev"
    ;;
  prod)
    WORKFLOW="cd-prod.yml"
    BRANCH="main"
    ARTIFACT="dbt-state-prod"
    ;;
  *)
    echo "Usage: fetch_state.sh [dev|prod]"
    exit 1
    ;;
esac

REPO="preethyrodriguez/dbt-enterprise-sandbox"

CACHE_DIR="$ROOT/.cache/state/$ENVIRONMENT"

echo "Finding latest successful $ENVIRONMENT deployment..."

RUN_ID=$(gh run list   --repo "$REPO"   --workflow "$WORKFLOW"   --branch "$BRANCH"   --status success   --limit 1   --json databaseId   --jq '.[0].databaseId // empty')

if [ -z "$RUN_ID" ]; then
  echo "ERROR: No successful deployment found."
  exit 1
fi

ATTEMPT=$(gh api   "repos/$REPO/actions/runs/$RUN_ID"   --jq '.run_attempt')

CACHE_KEY="${RUN_ID}:${ATTEMPT}"

echo "Deployment run: $RUN_ID"
echo "Run attempt: $ATTEMPT"

if [ -f "$CACHE_DIR/manifest.json" ] &&    [ -f "$CACHE_DIR/run_results.json" ] &&    [ -f "$CACHE_DIR/run_id.txt" ] &&    [ "$(cat "$CACHE_DIR/run_id.txt")" = "$CACHE_KEY" ]; then

  if python scripts/validate_deployment.py "$CACHE_DIR"; then
    echo "CACHE HIT: Using existing deployment state"
    exit 0
  fi

fi

echo "CACHE MISS: Downloading deployment state"

mkdir -p "$ROOT/.cache/state"

TEMP_DIR=$(mktemp -d "$ROOT/.cache/state/.download.XXXXXX")

trap 'rm -rf "$TEMP_DIR"' EXIT

gh run download "$RUN_ID"   --repo "$REPO"   --name "$ARTIFACT"   --dir "$TEMP_DIR"

python scripts/validate_deployment.py "$TEMP_DIR"

echo "$CACHE_KEY" > "$TEMP_DIR/run_id.txt"

mkdir -p "$CACHE_DIR"

cp "$TEMP_DIR/manifest.json" "$CACHE_DIR/"
cp "$TEMP_DIR/run_results.json" "$CACHE_DIR/"
cp "$TEMP_DIR/run_id.txt" "$CACHE_DIR/"

echo "SUCCESS: Latest deployment state cached"
echo "Manifest: $CACHE_DIR/manifest.json"

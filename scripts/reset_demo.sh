#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODEL="models/intermediate/int_order_details.sql"
BASELINE_COMMIT="bf8ff6e"
POC_TAG="v1.0.0-poc"
MODE="${1:---dry-run}"

export PATH="$ROOT/.venv/bin:$PATH"

echo "=========================================="
echo "ENTERPRISE DBT SANDBOX - DEMO RESET"
echo "=========================================="

if [[ "$MODE" != "--apply" && "$MODE" != "--dry-run" ]]; then
    echo "Usage: reset_demo.sh [--dry-run|--apply]"
    exit 1
fi

if [[ -n "$(git status --porcelain)" ]]; then
    echo "ERROR: Working tree is not clean."
    exit 1
fi

git fetch origin

git rev-parse --verify "$POC_TAG" >/dev/null
git rev-parse --verify "$BASELINE_COMMIT" >/dev/null

PROD_BEFORE=$(git rev-parse origin/main)

if [[ "$PROD_BEFORE" != "$(git rev-parse "$BASELINE_COMMIT")" ]]; then
    echo "ERROR: PROD branch has changed."
    echo "Review the demo baseline before proceeding."
    exit 1
fi

echo "Stable POC tag: $POC_TAG"
echo "Original baseline: $BASELINE_COMMIT"
echo "PROD commit: $PROD_BEFORE"

echo
echo "Planned business logic reset:"
git diff origin/dev "$BASELINE_COMMIT" -- "$MODEL"

if [[ "$MODE" == "--dry-run" ]]; then
    echo
    echo "DRY RUN COMPLETE"
    echo "No deployment or tracked file changes made."
    exit 0
fi

git switch dev
git pull --ff-only origin dev

if [[ "$(git rev-parse HEAD)" != "$(git rev-parse origin/dev)" ]]; then
    echo "ERROR: Local DEV differs from remote DEV."
    exit 1
fi

git restore --source="$BASELINE_COMMIT" -- "$MODEL"

if git diff --quiet -- "$MODEL"; then
    echo "DEV business logic is already reset."
else
    git add "$MODEL"

    git commit -m "Reset revenue logic for live sandbox demonstration"

    git push origin dev
fi

RESET_SHA=$(git rev-parse HEAD)

echo
echo "Waiting for DEV deployment: $RESET_SHA"

RUN_ID=""

for attempt in $(seq 1 60); do

    RUN_ID=$(gh run list \
        --workflow cd-dev.yml \
        --branch dev \
        --commit "$RESET_SHA" \
        --limit 1 \
        --json databaseId \
        --jq '.[0].databaseId // empty')

    if [[ -n "$RUN_ID" ]]; then
        break
    fi

    sleep 5
done

if [[ -z "$RUN_ID" ]]; then
    echo "ERROR: DEV deployment was not found."
    exit 1
fi

gh run watch "$RUN_ID" --exit-status

echo
echo "Refreshing DEV deployment state..."

bash scripts/fetch_state.sh dev

CACHED_RUN=$(cut -d: -f1 .cache/state/dev/run_id.txt)

if [[ "$CACHED_RUN" != "$RUN_ID" ]]; then
    echo "ERROR: Cached DEV deployment does not match reset."
    exit 1
fi

echo
echo "Verifying PROD deployment state..."

bash scripts/fetch_state.sh prod

git fetch origin main

PROD_AFTER=$(git rev-parse origin/main)

if [[ "$PROD_BEFORE" != "$PROD_AFTER" ]]; then
    echo "ERROR: PROD branch changed unexpectedly."
    exit 1
fi

DEMO_BRANCH="feature/demo-partial-refund-$(date +%Y%m%d-%H%M%S)"

git switch -c "$DEMO_BRANCH"

echo
echo "=========================================="
echo "DEMO RESET COMPLETE"
echo "=========================================="
echo "Feature branch: $DEMO_BRANCH"
echo "DEV deployment: $RUN_ID"
echo "PROD commit preserved: $PROD_AFTER"
echo "DEV state: $(cat .cache/state/dev/run_id.txt)"
echo "PROD state: $(cat .cache/state/prod/run_id.txt)"
echo "=========================================="

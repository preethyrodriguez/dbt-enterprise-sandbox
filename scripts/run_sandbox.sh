#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ENVIRONMENT="${1:-}"
shift || true

case "$ENVIRONMENT" in
  dev)
    TARGET="sandbox"
    ;;
  prod)
    TARGET="prod_sandbox"
    ;;
  *)
    echo "Usage: run_sandbox.sh [dev|prod] build --select MODEL"
    exit 1
    ;;
esac

COMMAND="${1:-build}"
shift || true

case "$COMMAND" in
  build|run|test|compile)
    ;;
  *)
    echo "Unsupported dbt command: $COMMAND"
    exit 1
    ;;
esac

for arg in "$@"; do
  case "$arg" in
    --target|--target=*|-t|-t?*|--profiles-dir*|--project-dir*|--state*|--defer-state*|--target-path*|--no-defer|--no-favor-state|--vars*)
      echo "Routing override not permitted: $arg"
      exit 1
      ;;
  esac
done


# Automatically resolve the authenticated developer.

IDENTITY_EXPORTS=$(
  "$ROOT/.venv/bin/python" "$ROOT/scripts/resolve_identity.py"
)

eval "$IDENTITY_EXPORTS"

: "${SNOWFLAKE_ACCOUNT:?Snowflake account is not configured}"
: "${SNOWFLAKE_USER:?Developer identity is not configured}"
: "${SNOWFLAKE_PRIVATE_KEY_PATH:?Private key path is not configured}"
: "${DBT_SANDBOX_ROLE:?Sandbox role is not configured}"
: "${DBT_SANDBOX_SCHEMA:?Sandbox schema is not configured}"

GITHUB_USER=$(gh api user --jq '.login')

echo "========================================"
echo "ENTERPRISE DBT SANDBOX"
echo "========================================"
echo "GitHub user: $GITHUB_USER"
echo "Git branch: $(git branch --show-current)"
echo "Snowflake user: $SNOWFLAKE_USER"
echo "Environment: $ENVIRONMENT"
echo "Target: $TARGET"
echo "Role: $DBT_SANDBOX_ROLE"
echo "Schema: $DBT_SANDBOX_SCHEMA"
echo "Command: $COMMAND"
echo "========================================"

export PATH="$ROOT/.venv/bin:$PATH"

bash scripts/fetch_state.sh "$ENVIRONMENT"

DBT="$ROOT/.venv/bin/dbt"

"$DBT" "$COMMAND"   --profiles-dir "$ROOT"   --target "$TARGET"   --defer   --state "$ROOT/.cache/state/$ENVIRONMENT"   --favor-state   --target-path "$ROOT/target/${ENVIRONMENT}_${DBT_SANDBOX_SCHEMA}"   "$@"

import os
import re
import sys
from pathlib import Path

import snowflake.connector

if len(sys.argv) != 2:
    raise SystemExit(
        "Usage: provision_sandbox.py GITHUB_USERNAME"
    )

github_username = sys.argv[1].lower()

root = Path(__file__).resolve().parents[1]

databases = [
    "DEV_SILVER",
    "DEV_GOLD",
    "PROD_SILVER",
    "PROD_GOLD",
]

def validate_identifier(value):
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", value):
        raise ValueError(f"Invalid identifier: {value}")
    return value

with snowflake.connector.connect(
    account=os.environ["SNOWFLAKE_ACCOUNT"],
    user=os.environ["SNOWFLAKE_PROVISIONER_USER"],
    private_key_file=os.environ[
        "SNOWFLAKE_PROVISIONER_KEY_PATH"
    ],
    role="DBT_SANDBOX_PROVISIONER",
    warehouse="SANDBOX_WH",
    authenticator="SNOWFLAKE_JWT",
) as conn:

    cur = conn.cursor()
    cur.execute("USE SECONDARY ROLES NONE")

    cur.execute("""
        SELECT
            SNOWFLAKE_USERNAME,
            SNOWFLAKE_ROLE,
            SANDBOX_SCHEMA
        FROM OPERATIONS.SANDBOX.DEVELOPER_REGISTRY
        WHERE LOWER(GITHUB_USERNAME) = %s
          AND IS_ACTIVE = TRUE
    """, (github_username,))

    rows = cur.fetchall()

    if len(rows) != 1:
        raise SystemExit(
            "Expected exactly one active developer mapping"
        )

    username, role, schema = rows[0]

    role = validate_identifier(role)
    schema = validate_identifier(schema)

    if not role.startswith("DBT_DEVELOPER_"):
        raise ValueError("Invalid developer role")

    if not schema.startswith("SANDBOX_"):
        raise ValueError("Invalid sandbox schema")

    print("=" * 45)
    print("ENTERPRISE SANDBOX PROVISIONING")
    print("=" * 45)
    print(f"GitHub identity: {github_username}")
    print(f"Snowflake user: {username}")
    print(f"Developer role: {role}")
    print(f"Sandbox schema: {schema}")
    print()

    for database in databases:

        relation = f"{database}.{schema}"

        cur.execute(f"""
            CREATE SCHEMA IF NOT EXISTS {relation}
        """)

        print(f"[PASS] Schema ready: {relation}")

        cur.execute(f"""
            GRANT USAGE, CREATE TABLE, CREATE VIEW
            ON SCHEMA {relation}
            TO ROLE {role}
        """)

        print(f"[PASS] Permissions assigned: {role}")

    print()
    print("=" * 45)
    print("SANDBOX PROVISIONING COMPLETE")
    print("Schemas provisioned: 4")
    print("=" * 45)

import os
import uuid
from pathlib import Path

import snowflake.connector

ROOT = Path(__file__).resolve().parents[1]
DEVELOPERS = ["ALICE", "BOB", "CHARLIE"]
ENVIRONMENTS = ["DEV", "PROD"]

results = []

def connect(developer):
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=f"DBT_USER_{developer}",
        private_key_file=str(
            ROOT / ".keys" /
            f"{developer.lower()}_rsa_key.p8"
        ),
        role=f"DBT_DEVELOPER_{developer}",
        warehouse="SANDBOX_WH",
        authenticator="SNOWFLAKE_JWT"
    )

def test(cur, name, sql, allowed, cleanup=None):
    detail = ""

    try:
        cur.execute(sql)
        passed = allowed

        if cleanup:
            cur.execute(cleanup)

        detail = "Access granted"

    except snowflake.connector.errors.ProgrammingError as e:
        message = str(e).lower()

        denied = any(x in message for x in [
            "insufficient privileges",
            "not authorized",
            "access control error"
        ])

        passed = not allowed and denied
        detail = str(e)

    except Exception as e:
        passed = False
        detail = str(e)

    results.append(passed)

    print(f"[{'PASS' if passed else 'FAIL'}] {name}")

    if not passed:
        print(f"       {detail}")

for developer in DEVELOPERS:

    print()
    print("=" * 55)
    print(f"{developer} SECURITY VALIDATION")
    print("=" * 55)

    with connect(developer) as conn:

        cur = conn.cursor()
        cur.execute("USE SECONDARY ROLES NONE")

        cur.execute(
            "SELECT CURRENT_USER(), CURRENT_ROLE()"
        )

        identity = cur.fetchone()
        print("Authenticated identity:", identity)

        assert identity == (
            f"DBT_USER_{developer}",
            f"DBT_DEVELOPER_{developer}"
        )

        for env in ENVIRONMENTS:

            test(
                cur,
                f"{env}: Read deployed Gold model",
                f"SELECT COUNT(*) FROM "
                f"{env}_GOLD.MARTS.FCT_ORDERS",
                True
            )

            test(
                cur,
                f"{env}: Read deployed Silver model",
                f"SELECT COUNT(*) FROM "
                f"{env}_SILVER.STAGING.STG_CUSTOMERS",
                True
            )

            test(
                cur,
                f"{env}: Read own sandbox model",
                f"SELECT COUNT(*) FROM "
                f"{env}_GOLD.SANDBOX_{developer}.FCT_ORDERS",
                True
            )

            for layer in ["SILVER", "GOLD"]:

                probe = "SECURITY_PROBE_" + uuid.uuid4().hex.upper()

                own_table = (
                    f"{env}_{layer}."
                    f"SANDBOX_{developer}.{probe}"
                )

                test(
                    cur,
                    f"{env} {layer}: Write to own sandbox",
                    f"CREATE TABLE {own_table} (ID INT)",
                    True,
                    cleanup=f"DROP TABLE {own_table}"
                )

                baseline = (
                    "STAGING" if layer == "SILVER"
                    else "MARTS"
                )

                baseline_table = (
                    f"{env}_{layer}.{baseline}.{probe}"
                )

                test(
                    cur,
                    f"{env} {layer}: Block baseline write",
                    f"CREATE TABLE {baseline_table} (ID INT)",
                    False,
                    cleanup=f"DROP TABLE {baseline_table}"
                )

                for other in DEVELOPERS:

                    if other == developer:
                        continue

                    other_table = (
                        f"{env}_{layer}."
                        f"SANDBOX_{other}.{probe}"
                    )

                    test(
                        cur,
                        f"{env} {layer}: Block write to {other}",
                        f"CREATE TABLE {other_table} (ID INT)",
                        False,
                        cleanup=f"DROP TABLE {other_table}"
                    )

            for other in DEVELOPERS:

                if other == developer:
                    continue

                test(
                    cur,
                    f"{env}: Block read from {other}",
                    f"SELECT COUNT(*) FROM "
                    f"{env}_GOLD.SANDBOX_{other}.FCT_ORDERS",
                    False
                )

            test(
                cur,
                f"{env}: Block deployed table modification",
                f"UPDATE {env}_GOLD.MARTS.FCT_ORDERS "
                f"SET NET_REVENUE = NET_REVENUE "
                f"WHERE 1 = 0",
                False
            )

        test(
            cur,
            "Block privilege escalation to PROD deployer",
            "USE ROLE DBT_PROD_DEPLOYER",
            False
        )

print()
print("=" * 55)
print("FINAL SECURITY VALIDATION")
print("=" * 55)
print(f"Developers: {len(DEVELOPERS)}")
print(f"TOTAL:      {len(results)}")
print(f"PASSED:     {sum(results)}")
print(f"FAILED:     {len(results) - sum(results)}")
print("=" * 55)

raise SystemExit(0 if all(results) else 1)

import os
from pathlib import Path
import snowflake.connector

ROOT = Path(__file__).resolve().parents[1]
results = []

def connect(developer):
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=f"DBT_USER_{developer.upper()}",
        private_key_file=str(
            ROOT / ".keys" / f"{developer}_rsa_key.p8"
        ),
        role=f"DBT_DEVELOPER_{developer.upper()}",
        warehouse="SANDBOX_WH",
        authenticator="SNOWFLAKE_JWT"
    )

def test(cursor, name, sql, allowed):
    try:
        cursor.execute(sql)
        passed = allowed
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

for developer in ["alice", "bob"]:

    own = developer.upper()
    other = "BOB" if own == "ALICE" else "ALICE"

    print(f"\n========== {own} SECURITY TESTS ==========")

    with connect(developer) as conn:
        cur = conn.cursor()

        cur.execute("USE SECONDARY ROLES NONE")

        cur.execute("""
            SELECT CURRENT_USER(), CURRENT_ROLE()
        """)

        print("Identity:", cur.fetchone())

        for env in ["DEV", "PROD"]:

            test(
                cur,
                f"{own}: Read {env} baseline",
                f"SELECT COUNT(*) FROM {env}_GOLD.MARTS.FCT_ORDERS",
                True
            )

            test(
                cur,
                f"{own}: Create table in own {env} sandbox",
                f"""CREATE OR REPLACE TEMP TABLE
                {env}_GOLD.SANDBOX_{own}.SECURITY_PROBE
                (ID INT)""",
                True
            )

            test(
                cur,
                f"{own}: Read {other}'s {env} sandbox",
                f"""SELECT COUNT(*) FROM
                {env}_GOLD.SANDBOX_{other}.FCT_ORDERS""",
                False
            )

            test(
                cur,
                f"{own}: Create table in {other}'s {env} sandbox",
                f"""CREATE TABLE
                {env}_GOLD.SANDBOX_{other}.UNAUTHORIZED_PROBE
                (ID INT)""",
                False
            )

            test(
                cur,
                f"{own}: Create table in {env} baseline",
                f"""CREATE TABLE
                {env}_GOLD.MARTS.UNAUTHORIZED_PROBE
                (ID INT)""",
                False
            )

            test(
                cur,
                f"{own}: Modify {env} baseline",
                f"""UPDATE {env}_GOLD.MARTS.FCT_ORDERS
                SET NET_REVENUE = NET_REVENUE
                WHERE 1 = 0""",
                False
            )

print("\n========================================")
print(f"TOTAL:  {len(results)}")
print(f"PASSED: {sum(results)}")
print(f"FAILED: {len(results) - sum(results)}")
print("========================================")

raise SystemExit(0 if all(results) else 1)

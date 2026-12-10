import re
import shlex
import subprocess
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[1]

github_user = subprocess.check_output(
    ["gh", "api", "user", "--jq", ".login"],
    text=True
).strip().lower()

config = yaml.safe_load(
    (root / "config/developers.yml").read_text()
)

developer = config["developers"].get(github_user)

if not developer:
    raise SystemExit(
        f"No registered developer identity for {github_user}"
    )

for field in [
    "snowflake_user",
    "snowflake_role",
    "sandbox_schema"
]:
    if not re.fullmatch(
        r"[A-Z][A-Z0-9_]*",
        developer[field]
    ):
        raise SystemExit(f"Invalid identifier: {field}")

key_path = (
    root / developer["private_key_path"]
).resolve()

if not key_path.is_file():
    raise SystemExit(
        f"Developer private key not found: {key_path}"
    )

values = {
    "SNOWFLAKE_USER": developer["snowflake_user"],
    "SNOWFLAKE_PRIVATE_KEY_PATH": str(key_path),
    "DBT_SANDBOX_ROLE": developer["snowflake_role"],
    "DBT_SANDBOX_SCHEMA": developer["sandbox_schema"],
}

for name, value in values.items():
    print(f"export {name}={shlex.quote(value)}")

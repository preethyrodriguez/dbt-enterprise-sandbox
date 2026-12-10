# Financial Services Lending Platform — dbt Project

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         MEDALLION ARCHITECTURE                               │
├─────────────┬─────────────────────────────┬─────────────────────────────────┤
│  BRONZE_DB  │         SILVER_DB            │           GOLD_DB               │
│  (Sources)  │  (Staging + Intermediate)    │     (Business Marts)            │
├─────────────┼─────────────────────────────┼─────────────────────────────────┤
│ .BRAZE      │ .BRAZE (stg_braze__*)       │ .APPLICATIONS                   │
│ .SEGMENT    │ .SEGMENT (stg_segment__*)   │ .DISBURSEMENTS                  │
│ .FNI        │ .FNI (stg_fni__*)           │ .SERVICING                      │
│ .FAST       │ .FAST (stg_fast__*)         │ .MARKETING                      │
│ .SCHOOL_HUB │ .SCHOOL_HUB (stg_sh__*)    │ .RISK                           │
│ .MMAX       │ .MMAX (stg_mmax__*)        │                                 │
│ .ORACLE     │ .ORACLE (stg_oracle__*)     │                                 │
│ .MOHELA     │ .MOHELA (stg_mohela__*)     │                                 │
│             │ .INTERMEDIATE (int_*)        │                                 │
└─────────────┴─────────────────────────────┴─────────────────────────────────┘
```

### Data Flow

1. **Bronze** — Raw data lands via Openflow/Snowpipe. dbt treats these as `sources` (read-only).
2. **Silver/Staging** — One schema per source. Each staging model cleans exactly one source table. **No cross-source joins in staging.**
3. **Silver/Intermediate** — Cross-source joins live here. Default materialization is `ephemeral` (CTE). Only persist when expensive or reused.
4. **Gold/Marts** — Business-domain fact/dimension tables. Only consumable layer for dashboards and MetricFlow.

---

## Authentication: WIF/OIDC (Keyless)

This project uses **Workload Identity Federation with OIDC** for CI/CD authentication. **No RSA keys, no passwords, no long-lived secrets are stored anywhere.**

### How It Works

```
GitHub Actions                    GitHub OIDC Provider                Snowflake
─────────────                    ────────────────────                ─────────
1. Job starts with               2. Mints short-lived               3. Validates OIDC token
   id-token: write                  OIDC JWT (~5 min TTL)              against trusted issuer
        │                                  │                                  │
        ▼                                  ▼                                  ▼
4. refresh_oidc_token.sh    ──→  Re-mints every 3 min   ──→  Written to /tmp/snowflake_oidc_token
        │                                                                     │
        ▼                                                                     ▼
5. dbt-snowflake connector reads token_file_path on each new connection ──→ Authenticated!
```

### The Token Refresh Problem & Solution

| Problem | Solution |
|---------|----------|
| GitHub OIDC tokens expire in ~5 min | `scripts/refresh_oidc_token.sh` runs as a background sidecar |
| dbt opens new connections mid-run | `token_file_path` in profiles.yml → connector re-reads token per connection |
| Atomic write prevents partial reads | Script writes to `.tmp` then `mv` (atomic on Linux) |

### Alternative: External OAuth (Recommended for Production at Scale)

For a regulated financial platform with long-running prod builds, **External OAuth via an IdP (Entra ID, Okta)** is more robust:
- Access tokens have configurable TTL (e.g., 60 min)
- Refresh tokens eliminate the need for a sidecar loop
- Centralized token lifecycle management via the IdP

However, External OAuth requires additional infrastructure (IdP integration, security integration in Snowflake). The WIF/OIDC approach implemented here is simpler to set up and sufficient for builds under 60 minutes.

---

## Branch-to-Environment Mapping

| Git Branch | Snowflake Account | Target | Workflow |
|------------|------------------|--------|----------|
| `dev` | DEV account (`SNOWFLAKE_DEV_ACCOUNT`) | `ci` | `cd-dev.yml` |
| `main` | PROD account (`SNOWFLAKE_PROD_ACCOUNT`) | `prod` | `cd-prod.yml` |
| PR branches | DEV account | `ci` (per-PR schema) | `ci-pull-request.yml` |

---

## Snowflake-Side Prerequisites

These are provisioned externally (by your Snowflake partner / OpenTofu):

### 1. Service Users with WIF Trust

```sql
-- DEV account: CI/Dev service user
CREATE USER DBT_CI_USER
  TYPE = SERVICE
  WORKLOAD_IDENTITY = (
    TYPE = OIDC
    ISSUER = 'https://token.actions.githubusercontent.com'
    AUDIENCE = '<DEV_ACCOUNT>.snowflakecomputing.com'
    SUBJECT = 'repo:<org>/<repo>:ref:refs/heads/dev'
  )
  DEFAULT_ROLE = TRANSFORMER_CI;

-- For PRs (note: subject uses pull_request trigger)
ALTER USER DBT_CI_USER SET
  WORKLOAD_IDENTITY = (
    TYPE = OIDC
    ISSUER = 'https://token.actions.githubusercontent.com'
    AUDIENCE = '<DEV_ACCOUNT>.snowflakecomputing.com'
    -- Use a custom sub claim covering both dev and PR triggers:
    SUBJECT = 'repo:<org>/<repo>'
    SUBJECT_MATCH_TYPE = STARTS_WITH
  );

-- PROD account: Production service user
CREATE USER DBT_PROD_USER
  TYPE = SERVICE
  WORKLOAD_IDENTITY = (
    TYPE = OIDC
    ISSUER = 'https://token.actions.githubusercontent.com'
    AUDIENCE = '<PROD_ACCOUNT>.snowflakecomputing.com'
    SUBJECT = 'repo:<org>/<repo>:environment:production'
  )
  DEFAULT_ROLE = TRANSFORMER_PROD;
```

### 2. RBAC — Least-Privilege Roles

```sql
-- Pattern (applied in both DEV and PROD accounts):

-- Read on Bronze (sources are ingested by other tools)
GRANT USAGE ON DATABASE BRONZE_DB TO ROLE TRANSFORMER_PROD;
GRANT USAGE ON ALL SCHEMAS IN DATABASE BRONZE_DB TO ROLE TRANSFORMER_PROD;
GRANT SELECT ON ALL TABLES IN DATABASE BRONZE_DB TO ROLE TRANSFORMER_PROD;
GRANT SELECT ON FUTURE TABLES IN DATABASE BRONZE_DB TO ROLE TRANSFORMER_PROD;

-- Read/Write on Silver (dbt creates staging + intermediate)
GRANT USAGE ON DATABASE SILVER_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON ALL SCHEMAS IN DATABASE SILVER_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON FUTURE SCHEMAS IN DATABASE SILVER_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON ALL TABLES IN DATABASE SILVER_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON FUTURE TABLES IN DATABASE SILVER_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON ALL VIEWS IN DATABASE SILVER_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON FUTURE VIEWS IN DATABASE SILVER_DB TO ROLE TRANSFORMER_PROD;

-- Read/Write on Gold (dbt creates marts)
GRANT USAGE ON DATABASE GOLD_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON ALL SCHEMAS IN DATABASE GOLD_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON FUTURE SCHEMAS IN DATABASE GOLD_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON ALL TABLES IN DATABASE GOLD_DB TO ROLE TRANSFORMER_PROD;
GRANT ALL ON FUTURE TABLES IN DATABASE GOLD_DB TO ROLE TRANSFORMER_PROD;

-- Grant role to service user
GRANT ROLE TRANSFORMER_PROD TO USER DBT_PROD_USER;
```

### 3. Authentication Policy (Hardening)

```sql
-- Lock service users to WIF-only (prevent password or key-pair bypass)
CREATE AUTHENTICATION POLICY wif_only_policy
  WORKLOAD_IDENTITY_POLICY = (
    ALLOWED_PROVIDERS = (OIDC)
    ALLOWED_OIDC_ISSUERS = ('https://token.actions.githubusercontent.com')
  );

ALTER USER DBT_PROD_USER SET AUTHENTICATION POLICY = wif_only_policy;
ALTER USER DBT_CI_USER SET AUTHENTICATION POLICY = wif_only_policy;
```

---

## GitHub Repository Configuration

### Variables (not secrets — these are non-sensitive)

| Variable | Description |
|----------|-------------|
| `SNOWFLAKE_DEV_ACCOUNT` | DEV Snowflake account identifier |
| `SNOWFLAKE_PROD_ACCOUNT` | PROD Snowflake account identifier |
| `SNOWFLAKE_CI_USER` | Service user name in DEV (e.g., `DBT_CI_USER`) |
| `SNOWFLAKE_DEV_USER` | Service user name in DEV for deploy (e.g., `DBT_CI_USER`) |
| `SNOWFLAKE_PROD_USER` | Service user name in PROD (e.g., `DBT_PROD_USER`) |

### Secrets

| Secret | Description |
|--------|-------------|
| `SLACK_WEBHOOK_URL` | Slack notification webhook |

**No RSA keys, no passwords, no tokens stored.** WIF/OIDC means the only "credential" is the GitHub OIDC token minted at runtime.

### Branch Protection Rules

- `main`: Require PR reviews (2+), require CI to pass, no force pushes
- `dev`: Require PR reviews (1+), require CI to pass

---

## Local Development

Local developers use **SSO/browser-based auth** (no tokens, no keys on laptops):

```bash
# Set your environment
export SNOWFLAKE_ACCOUNT="<your-dev-account>"
export SNOWFLAKE_USER="<your.email@company.com>"
export DBT_TARGET="dev"

# dbt will open your browser for SSO authentication
dbt debug --target dev
dbt build --target dev
```

The `dev` target in `profiles.yml` uses `authenticator: externalbrowser`.

---

## Project Structure

```
.
├── .github/workflows/
│   ├── ci-pull-request.yml    # PR → DEV (per-PR schema, WIF/OIDC)
│   ├── cd-dev.yml             # dev branch → DEV account
│   └── cd-prod.yml            # main branch → PROD account (gated)
├── scripts/
│   └── refresh_oidc_token.sh  # Token refresh sidecar (solves 5-min TTL)
├── macros/
│   └── generate_schema_name.sql
├── models/
│   ├── staging/               # SILVER_DB — one schema per source
│   │   ├── braze/
│   │   ├── segment/
│   │   ├── fni/
│   │   ├── fast/
│   │   ├── school_hub/
│   │   ├── mmax/
│   │   ├── oracle/
│   │   └── mohela/
│   ├── intermediate/          # SILVER_DB.INTERMEDIATE (ephemeral default)
│   └── marts/                 # GOLD_DB — one schema per domain
│       ├── applications/
│       ├── disbursements/
│       ├── servicing/
│       ├── marketing/
│       └── risk/
├── dbt_project.yml
├── profiles.yml
├── packages.yml
└── README.md
```

---

## Security & Audit Notes

| Requirement | How It's Met |
|-------------|-------------|
| No stored secrets | WIF/OIDC — tokens are ephemeral, minted at runtime by GitHub |
| No RSA key pairs | Eliminated entirely; WIF replaces key-pair auth |
| Least-privilege | Separate roles per environment; read-only on Bronze |
| Audit trail | `LOGIN_HISTORY` + `CREDENTIALS` views show WIF logins with issuer/subject |
| Branch protection | Required reviewers + CI pass before merge |
| Environment gates | PROD deploy requires manual approval via GitHub Environments |
| Token lifecycle | No long-lived tokens; OIDC tokens expire in ~5 min, refreshed by sidecar |
| PII protection | Row-level and column-level security handled at Snowflake RBAC layer |

---

## Verify with Your Snowflake Partner

- [ ] Exact `SUBJECT` claim format for your GitHub org/repo (varies by trigger type)
- [ ] Whether `SUBJECT_MATCH_TYPE = STARTS_WITH` is available on your Snowflake version
- [ ] `AUDIENCE` parameter format (some accounts use `https://<account>.snowflakecomputing.com`)
- [ ] Confirm `snowflake-connector-python >= 3.17.0` for WIF support
- [ ] Confirm `dbt-snowflake` version passes `token_file_path` through to the connector
- [ ] Whether your account supports `CREATE USER ... TYPE = SERVICE` (requires a recent Snowflake version)

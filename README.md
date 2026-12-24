# SpendGraph AI

SpendGraph AI is a deterministic personal-finance ledger built around one rule:

> **AI may interpret; deterministic software controls money.**

## Project status

**Phases 1–9 have local-first implementations; Phase 10 deployment preparation is
implemented, with live production acceptance pending.** The repository now
contains:

- exact-decimal transactions with merchants and categories;
- per-currency monthly, category, and merchant summaries;
- people, receivables, payables, partial settlements, and outstanding balances;
- manually managed recurring payments and recorded occurrences;
- immutable raw events, normalized events, evidence, and replay-safe ingestion;
- manual-note, mock-receipt, bounded CSV, Gmail receipt, Google Keep Takeout,
  and bank-statement upload connector adapters;
- schema-constrained natural-language extraction through a provider-neutral AI
  boundary;
- persisted proposals with model/prompt metadata and explicit approve/reject
  transitions;
- deterministic owner-scoped duplicate scoring with merge/review/new decisions,
  preserved evidence, append-only audit, and safe unmerge;
- personalized deterministic categorization using owner rules, verified merchant
  mappings, correction memory, and non-vector text retrieval;
- month-over-month contribution analysis and grounded deterministic signals for
  trends, large transactions, concentration, recurring patterns, and overdue debt;
- a dashboard AI inbox with informal-note input, Keep JSON import, tags, category
  suggestions, review reasons, camera-assisted OCR bill capture, and
  canonical-ledger refresh;
- reviewer comments with proposal re-review refresh before final approval/rejection;
- a dashboard duplicate-review inbox with scores, reason codes, merge,
  keep-separate, and undo actions;
- an owner-scoped Strawberry GraphQL API;
- a live React/Apollo dashboard with mutation-and-refresh flows; and
- reversible PostgreSQL migrations plus an idempotent development seed;
- a bounded, read-only finance assistant with typed tools and deterministic answers;
- configurable OIDC login and session-bound CSRF protection;
- Gmail read-only OAuth connection, encrypted grants, refresh and disconnect; and
- a PostgreSQL durable extraction queue with crash recovery and status polling.

AI output never posts itself. It remains an untrusted proposal until an authenticated
user approves it and deterministic services revalidate the canonical transaction,
obligation, or recurring payment. Transaction approvals pass through reconciliation;
ambiguous matches require a second explicit merge or keep-separate decision.
Real provider consent, managed-key custody, and hosted production verification
remain operator-dependent acceptance gates.

## Run it with Docker

### macOS prerequisites

1. Install [Docker Desktop for Mac](https://www.docker.com/products/docker-desktop/).
2. Start Docker Desktop and wait until it reports that the engine is running.
3. Verify the installation:

   ```bash
   docker --version
   docker compose version
   ```

4. Install Make if it is not already available. Apple's command-line tools include
   it:

   ```bash
   xcode-select --install
   ```

Node.js and Python are not required for the standard Docker runtime.

### Fresh clone

```bash
git clone https://github.com/DIECINIUM/Expensea.git
cd Expensea
make env
make dev
```

The first startup builds the images, waits for PostgreSQL, applies all Alembic
migrations, creates the development demo ledger once, starts the API, and then
starts the web app.

Open:

- web dashboard: <http://localhost:5173>
- API health: <http://localhost:8000/health>
- GraphQL endpoint: <http://localhost:8000/graphql>

Stop the stack without deleting its database:

```bash
make stop
```

The default demo ledger is controlled by `DEMO_SEED_ENABLED=true` in `.env`. Set it
to `false` before the first startup for an empty ledger. The seed is idempotent: if
the configured development profile already exists, it leaves every row unchanged.
It refuses to run outside the development environment.

### Complete local first-run walkthrough (Gmail → review queue → ledger)

1. Copy `.env` and set your Gmail/OAuth values:

   ```bash
   make env
   ```

   Update `.env` with:

   - `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET` from your Google OAuth app;
   - `GMAIL_REDIRECT_URI` that exactly matches the Google Console callback;
   - `TOKEN_ENCRYPTION_ACTIVE_KEY_ID` and `TOKEN_ENCRYPTION_KEYS` for encrypted
     local grant storage.

   Generate one local Fernet key with Docker (no host Python required):

   ```bash
   docker compose run --rm migrate python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Example `.env` values:

   ```dotenv
   GMAIL_REDIRECT_URI=http://localhost:8000/connections/gmail/callback
   TOKEN_ENCRYPTION_ACTIVE_KEY_ID=local-key
   TOKEN_ENCRYPTION_KEYS='{"local-key":"paste-generated-key-here"}'
   ```

2. Configure AI provider (`AI_PROVIDER=gemini` or `AI_PROVIDER=ollama`) in `.env`.
   AI extraction must be enabled for Gmail/Keep/OCR/bank-statement proposal parsing.
3. Start the stack:

   ```bash
   make dev
   ```

4. Open <http://localhost:5173>, then go to **AI inbox → Gmail connection** and click
   **Connect Gmail**.
5. After connect succeeds, click **Sync one page**. Matching payment/receipt emails are
   queued as review proposals.
6. Review a proposal and click **Approve** to post it to the ledger. If the model
   misses occurrence time, approval now falls back to the source event timestamp.
7. Optional: use **Take a bill photo (OCR)** or **Bank statement upload** in the AI
   inbox, then approve/reject proposals the same way.

## Configure AI extraction

The repository-safe default is `AI_PROVIDER=disabled`, so every clone can run the
deterministic ledger without an AI server. To enable the financial-note and Google
Keep extraction workflow, edit the ignored local `.env`:

```dotenv
AI_PROVIDER=ollama
AI_BASE_URL=http://your-ollama-compatible-host:11434
AI_MODEL=gemma4:e4b
AI_REQUEST_TIMEOUT_SECONDS=120
AI_MAX_ATTEMPTS=2
AI_RETRY_BACKOFF_SECONDS=0.25
```

Use only the origin in `AI_BASE_URL`; the API appends `/api/chat`. If Ollama runs
directly on the same Mac while SpendGraph runs in Docker, use
`http://host.docker.internal:11434` rather than container-local `127.0.0.1`.

To run extraction with Gemini instead, set:

```dotenv
AI_PROVIDER=gemini
AI_BASE_URL=https://generativelanguage.googleapis.com
AI_MODEL=gemini-flash-lite-latest
AI_API_KEY=your_private_gemini_key
AI_REQUEST_TIMEOUT_SECONDS=120
AI_MAX_ATTEMPTS=2
AI_RETRY_BACKOFF_SECONDS=0.25
```

Never commit a private host, access token, or `.env`. AI configuration is
server-only and is never exposed through a `VITE_*` browser variable.

Only transient provider failures are retried. Attempts are capped at four by
configuration; invalid output and client-side provider rejection fail immediately.

After restarting `make dev`, use **AI inbox → Extract a quick note**. The dashboard
will display the proposed kind, exact amount/currency, merchant or counterparty,
category suggestion, tags, confidence, and deterministic review reasons.
The same structured model analysis powers Gmail receipts, Keep notes, OCR notes,
and bank-statement uploads before they enter the review queue.

For Google Keep:

1. export notes with Google Takeout;
2. choose an individual note `.json` file in the AI inbox; and
3. approve or reject the extracted proposal.

For bank statements:

1. open AI inbox → Bank statement upload;
2. choose one PDF or XLSX statement (up to 2 MiB);
3. provide a password when the statement is encrypted; and
4. review the generated proposal before any ledger approval.

The import ignores attachments and trashed/empty notes and accepts at most 64 KiB per
note. The Gmail adapter uses the official read-only API path, keeps only likely
receipt/payment/debit-credit alert messages, drops broadcast-style newsletters
without transaction signals, and adds parsed tag/payment-reference hints before
AI extraction into the review queue. Account connection requires privately configured Google client
credentials, exact callback URLs, and an encryption keyring. The
local-first Phase 8 flow implements state/PKCE,
encrypted grants, refresh, and revocation; live Google consent is not verified
by synthetic tests.

### Gmail + Gemini troubleshooting (local)

- `redirect_uri_mismatch`: ensure `GMAIL_REDIRECT_URI` exactly matches the OAuth
  callback registered in Google Cloud, including host and port.
- `OAUTH_STATE_INVALID`: complete connect and callback in the same browser session.
  Avoid mixing `localhost` and `127.0.0.1`, and avoid replaying stale callback URLs.
- `AI_PROVIDER_REJECTED` or `AI_OUTPUT_SCHEMA_INVALID`: verify `AI_API_KEY`,
  choose an available model (for example `gemini-flash-lite-latest`), and restart
  after `.env` changes with:

  ```bash
  make stop
  make dev
  ```

- `GMAIL_OPERATION_TIMEOUT`: reduce `GMAIL_SYNC_MAX_RESULTS` (for example `10`),
  keep `GMAIL_OPERATION_TIMEOUT_SECONDS` at or below `150`, and retry sync.

## Configure reconciliation

Repository-safe defaults use a 24-hour candidate window, a 20-candidate cap, a
`0.70` review threshold, and a `0.92` automatic-merge threshold. Optional `.env`
overrides are:

```dotenv
RECONCILIATION_CANDIDATE_WINDOW_MINUTES=1440
RECONCILIATION_MAX_CANDIDATES=20
RECONCILIATION_POSSIBLE_DUPLICATE_THRESHOLD=0.70
RECONCILIATION_AUTO_MERGE_THRESHOLD=0.92
RECONCILIATION_AMOUNT_WEIGHT=0.35
RECONCILIATION_TIME_WEIGHT=0.25
RECONCILIATION_MERCHANT_WEIGHT=0.20
RECONCILIATION_DESCRIPTION_WEIGHT=0.20
```

Weights must total exactly `1.0`, and the review threshold must remain below the
automatic-merge threshold. Exact typed references such as `upi:...`,
`bank_ref:...`, or `card_auth:...` can identify the same payment outside the time
window, but they never override owner, amount, currency, type, or posted-status
checks. Reconciliation never uses an LLM.

## What migrations do

A migration is a versioned database-schema change. In this project Alembic
migrations create the ledger tables, foreign keys, checks, indexes, triggers, and
system categories. They let every clone construct the same database in a reviewed,
repeatable order.

`make dev` applies pending migrations automatically. They can also be run explicitly:

```bash
make migrate
```

To apply migrations and run the development seed without starting the complete
stack:

```bash
make bootstrap
```

To run only the idempotent seed:

```bash
make seed
```

Routine commands preserve the `spendgraph_postgres_data` named volume. PostgreSQL
initialization variables only affect an empty volume; editing the database
user/password/name later does not rewrite an existing database.

## Implemented behavior

### Money

- API amounts are decimal strings, never JSON floats.
- Python uses `Decimal`; PostgreSQL uses `NUMERIC(19, 4)`.
- Amounts must be positive, finite, and no more precise than four fractional digits.
- Every monetary record has an explicit supported currency.
- Totals are separated by currency; there is no implicit exchange-rate conversion.

### Transactions and summaries

- Spending is posted `expense` plus posted `shared_expense`, less posted `refund`.
- Income is posted `income`.
- Transfers, pending transactions, and voided transactions do not affect those
  totals.
- User-local calendar months are converted to half-open UTC ranges.
- Transaction timelines use stable keyset cursors.

### Obligations

- A receivable is money owed to the ledger owner.
- A payable is money the owner owes.
- Settlements are immutable append-only rows.
- Partial and full settlements update status atomically.
- Overpayment is rejected and rolled back.
- Overdue state is derived from the owner's date and the due date.

### Recurring payments

- Recurring payments support weekly, monthly, quarterly, and yearly schedules.
- Active schedules contribute to upcoming totals.
- Recording the expected occurrence creates one posted expense and advances the
  schedule atomically.
- Stale or duplicate occurrence recording is rejected.

### Ownership and errors

- The browser never chooses a `user_id`; the server injects the authenticated
  principal.
- Every user-owned repository query includes that principal.
- Foreign and absent IDs have the same public not-found behavior.
- GraphQL applies depth/complexity limits and returns typed, client-safe domain
  problems.
- The default identity provider is development-only. Disable `DEV_AUTH_ENABLED`
  and configure the OIDC provider for session-based login outside development.

### Ingestion and AI review

- Source identity or a canonical content hash makes delivery replay-safe.
- Minimized raw source data and mutable processing state are stored separately.
- Canonical transactions and their evidence links commit atomically.
- Manual and Keep notes become schema-validated proposals, never direct writes.
- Approval uses existing deterministic ledger/obligation/recurring repositories.
- Rejection creates no canonical financial record.
- Provider failures preserve the raw event for a later retry.
- Model reasoning traces, raw OAuth tokens, full Gmail addresses, and attachments are
  not persisted.

### Duplicate reconciliation

- Candidate lookup is owner-scoped, bounded, indexed, and restricted to compatible
  posted transactions with exact decimal amount and currency.
- Deterministic amount, time, merchant, and description signals return
  `merge`, `possible_duplicate`, or `new_transaction` with versioned reason codes.
- Uncertain matches create neither a transaction nor an evidence link until the
  owner chooses Merge or Keep separate.
- Automatic and user merges preserve one evidence row per source representation.
- Undo merge creates a separate transaction, repoints only that source's evidence,
  and retains the original candidate and append-only action history.
- Per-user PostgreSQL advisory locks prevent concurrent source deliveries from
  independently creating the same canonical transaction.

See [Phase 1 ledger](docs/phase1-ledger.md),
[Phase 2 ingestion](docs/phase2-ingestion.md), [AI design](docs/ai-design.md),
[Phase 4 reconciliation](docs/phase4-reconciliation.md),
[Phase 5 categorization](docs/phase5-categorization.md),
[Phase 6 analytics](docs/phase6-analytics.md), and
[Data model](docs/data-model.md) for the complete contract.

## Architecture

```text
React dashboard
  → Apollo POST /graphql through the Vite same-origin proxy
    → FastAPI / Strawberry GraphQL delivery adapters
      → owner-scoped ledger / ingestion / proposal / reconciliation services
        → connector and schema-constrained AI ports
          → repositories and deterministic calculations
            → PostgreSQL
```

Resolvers map typed input and output. They do not contain SQL, financial arithmetic,
or transaction boundaries. Services validate commands and own state transitions;
repositories own persistence queries; database constraints provide the final
integrity layer.

The project remains a modular monolith. Connector implementations satisfy one
fetch/normalize/health contract and register by stable key, so future authorized
applications can be added without provider conditionals in ledger code. The finance agent uses bounded read-only service tools and deterministic rendering;
model output may choose a supported intent but never supplies financial facts.

## GraphQL capabilities

The current API includes:

- profile, categories, merchants, transactions, and stable pagination;
- financial, category, merchant, and monthly summaries;
- people, receivables, payables, settlements, and obligation summaries;
- recurring-payment schedules and upcoming summaries; and
- typed mutations for manual transactions, categories, people, obligations,
  settlements, recurring status transitions, and recording occurrences;
- pending financial-event proposals;
- manual financial-note, Google Keep note, and bank-statement extraction; and
- locked proposal approval/rejection plus comment-driven re-review refresh with
  typed client-safe errors;
- reconciliation cases with score, reasons, source/candidate comparison, and action
  history; and
- deterministic month comparison, category contributions, and grounded insight
  records; and
- typed merge, keep-separate, and unmerge mutations.

Authenticated REST endpoints complement GraphQL: `/api/agent/questions` exposes
bounded read-only questions; `/api/jobs` enqueues/list extraction jobs and exposes
owner-scoped status, retry/cancel, and `/api/jobs/snapshot`; `/auth` owns OIDC
login/session/logout; `/connections/gmail` owns connection/sync/refresh/disconnect.
Session writes require a server-issued CSRF token and the configured exact origin.

The dashboard includes the finance assistant, Gmail connection controls, and
background-note processing. Successful jobs produce proposals for review, never
automatic ledger writes. With AI disabled, the agent uses deterministic routing,
and extraction jobs end with an explicit provider-disabled status. Queue workers
share the database and configuration with the API; run `make worker` for a local
non-container worker. Gmail sync is bounded and request-driven, not scheduled.
`GMAIL_OPERATION_TIMEOUT_SECONDS` defaults to 120 seconds (maximum 150), below
the proxy's 180-second deadline. A timeout is surfaced explicitly; replay-safe
ingestion retains previously committed events for a retry.

GraphiQL is available in validated debug environments at the GraphQL endpoint.

## Development commands

| Action | Command |
| --- | --- |
| Create `.env` without overwriting an existing file | `make env` |
| Start the complete Docker development stack | `make dev` |
| Stop containers and preserve PostgreSQL data | `make stop` |
| Start only PostgreSQL | `make db-up` |
| Apply migrations in Docker | `make migrate` |
| Apply migrations and seed the development ledger | `make bootstrap` |
| Re-run the idempotent development seed | `make seed` |
| Verify the web-to-GraphQL foundation path | `make smoke` |
| Install local Python and Node dependencies | `make setup` |
| Run backend and frontend tests | `make test` |
| Run linters and formatting checks | `make lint` |
| Run strict Python and TypeScript checks | `make typecheck` |
| Build the web production bundle | `make build` |
| Run dependency audits | `make audit` |
| Evaluate AI extraction on labelled synthetic notes | `make eval-extraction` |
| Evaluate duplicate scoring on labelled synthetic pairs | `make eval-reconciliation` |
| Evaluate deterministic category retrieval | `make eval-categorization` |
| Evaluate read-only agent behavior on synthetic fixtures | `make eval-agent` |
| Run the aggregate local gate | `make check` |

Local, non-container processes require Python 3.12+, Node.js 24+, and `make setup`.
Start them in separate terminals with:

```bash
make db-up
make migrate
make dev-api
make dev-web
```

## Verification

### Local-first production preparation

`docker-compose.production.yml` is a separate deployment topology: a migration
job, non-root API and worker, unprivileged static web server, and a Caddy HTTPS
edge. It does not publish API, worker, or database ports and does not seed demo
data. Configure the ignored `.env.production` with a real database, OIDC provider,
public origin, and privately provisioned encryption keys before starting it:

```bash
make prod-config
make prod
make prod-smoke DEPLOYMENT_URL=https://your-hostname
```

Set `PUBLIC_HOSTNAME` to the public DNS hostname. DNS and inbound ports 80/443
must reach Caddy for certificate issuance. The database is external to this
topology; provision a managed PostgreSQL service and its backup policy separately.
Never reuse the development database credentials in production. Compose syntax
validation is not a successful production deployment.

`/health` is process liveness; `/ready` also checks PostgreSQL with a bounded
deadline. `/metrics` is disabled unless `METRICS_TOKEN` is set, then requires
that bearer token. It is deliberately not exposed by the public web proxy;
scrape it from a trusted internal monitoring network. Metrics label only route
templates, methods, and status codes, not record IDs or financial input.
Set `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` to a trusted collector's HTTP trace
endpoint to enable batched OpenTelemetry export. Traces omit request bodies,
raw URLs, query strings, cookies, and exception messages.
Import `monitoring/grafana-dashboard.json` into your Grafana instance and select
the Prometheus datasource scraping the internal API. It covers API traffic,
latency/errors, and API-process provider latency/outcomes/reported token usage.
Unreported token usage, model quality, and monetary cost are not fabricated.

#### Backup and restore drill

Export `PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`, and `PGPASSWORD` privately.
The default `PGSSLMODE=verify-full` also requires `PGSSLROOTCERT_FILE` pointing
to the database's trusted CA file. `PGSSLMODE=disable` is only appropriate for
the isolated local validation database. Scripts use PostgreSQL 17 client
containers and never put credentials in command arguments.

```bash
make backup BACKUP_PATH=/private/backups/ledger.dump
# Point PGDATABASE at a NEW spendgraph_restore_* database before restoring.
make restore BACKUP_PATH=/private/backups/ledger.dump
```

Backup refuses to overwrite an existing file. Restore creates a new database
and refuses an existing target; it never drops the live ledger. Backups contain
private financial data and encrypted credentials: keep them in encrypted storage
with access controls, retention, and the separately protected keyring needed for
recovery. After a restore, apply pending migrations, check readiness, and verify
record counts and per-currency totals before changing application traffic.

#### Release and incident procedure

1. Back up and perform an isolated restore drill before a schema-changing release.
2. Build and retain the current and previous reviewed image versions; run migrations
   once before API/worker startup.
3. Run HTTPS smoke checks and authenticated ledger, agent, and connector checks.
   Watch sanitized request/job errors, queue age, provider latency, and database
   readiness.
4. For an application rollback, redeploy the previous compatible image. Do not
   automatically downgrade a financial schema; review migration compatibility
   and rehearse any required database recovery first.
5. During an incident, stop affected connector/job processing without deleting
   volumes, preserve sanitized correlation IDs, revoke compromised sessions and
   provider grants, rotate affected keys, then replay only idempotent work.

Live OIDC/Gmail consent, managed-key custody, hosted TLS, production backup
scheduling, alert dashboards, and post-deployment verification require operator
configuration and remain separate acceptance gates.

Local runtime verification exercised the real dashboard-to-agent route, queued
extraction with the disabled-provider error visible in polling, unchanged ledger
records after failure, and non-root/read-only production image startup behind
the static-web proxy. A separate migrated PostgreSQL database bootstrapped the
demo ledger successfully and repeated seeding left it unchanged.

The latest local verification includes:

- 299 PostgreSQL-enabled backend tests, with the opt-in live AI contract excluded
  from the deterministic suite;
- strict mypy, Ruff lint, and Ruff formatting checks;
- 65 frontend tests, ESLint, Prettier, strict TypeScript, and a Vite production
  build;
- Alembic upgrade/downgrade/re-upgrade coverage;
- a 24-pair reconciliation benchmark reporting automatic-merge precision `1.0000`,
  recall `0.5882`, F1 `0.7407`, review rate `0.4167`, zero false merges, and zero
  false-new decisions on synthetic fixtures;
- a 12-case categorization retrieval baseline reporting accuracy `1.0000`, macro F1
  `1.0000`, and no per-category errors on synthetic fixtures;
- Compose configuration validation; and
- migration and idempotent seeding from a separate empty Docker volume.

GitHub Actions repeats backend, frontend, migration, smoke, container, dependency,
and full-history secret-scanning gates. A point-in-time local result does not replace
the remote checks for a pushed commit.

## Repository layout

```text
.
├── .github/                  # CI and dependency update policy
├── apps/
│   ├── api/                  # FastAPI, GraphQL, services, models, migrations, tests
│   └── web/                  # React dashboard, Apollo operations, tests
├── docs/
│   ├── adr/                  # Architecture decisions
│   ├── architecture.md
│   ├── data-model.md
│   ├── ai-design.md
│   ├── phase1-ledger.md
│   ├── phase2-ingestion.md
│   ├── phase5-categorization.md
│   ├── phase6-analytics.md
│   ├── security.md
│   └── implementation-checklist.md
├── evals/                    # Versioned extraction/reconciliation evaluation fixtures
├── packages/shared/          # Future shared/generated contracts
├── scripts/
├── docker-compose.yml
└── Makefile
```

`docs/interview-notes.md` is intentionally local-only and ignored by Git.

## Roadmap

| Phase | Capability | Status |
| --- | --- | --- |
| 0 | Monorepo, health contracts, tooling, CI, PostgreSQL foundation | Complete |
| 1 | Deterministic ledger, obligations, recurring payments, live dashboard | **Complete** |
| 2 | Raw events, evidence, connector contract, replay-safe ingestion | **Complete** |
| 3 | Structured natural-language extraction and review | **Complete review-first slice with synthetic evaluation harness** |
| 4 | Duplicate reconciliation | **Complete with owner review and synthetic evaluation** |
| 5 | Personalized categorization and correction memory | **Complete with non-vector baseline** |
| 6 | Extended deterministic analytics and grounded explanations | **Complete** |
| 7 | Read-only finance agent over typed service tools | Implemented with synthetic evaluation |
| 8 | OIDC login and Gmail OAuth connector | Implemented locally; live consent and managed keys pending |
| 9 | Durable extraction jobs and processing-state polling | Implemented locally; Gmail sync scheduling deferred |
| 10 | Production configuration, telemetry, backup/restore and release procedures | Prepared; hosted production acceptance pending |

The detailed source of truth is the
[implementation checklist](docs/implementation-checklist.md).

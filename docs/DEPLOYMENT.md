# Deployment and reproducible qualification

## 1. Deployment topology

Run the Python service behind an authenticated API gateway. The public integration layer does not expose HTTP endpoints by itself. Use separate identities for:

1. **Migration operator** — owns the schema, installs pgvector and applies schema migrations.
2. **Runtime application** — a non-owner, non-superuser database login with `NOBYPASSRLS`; it performs only application CRUD.
3. **Identity provider** — issues signed RS256 access tokens with tenant and scope claims.
4. **Model providers** — approved provider accounts whose API keys are injected from a secret manager.
5. **Private runtime distribution** — installed only in a confidential deployment image, never from this public source tree.

PostgreSQL and NATS must be reachable only on private service networks. Require TLS for remote connections, private DNS, encrypted persistent volumes and network policy. The included Compose file binds services to loopback and is only for local development and CI.

## 2. Database provisioning

Create the application database and pgvector extension using the migration identity. Example role provisioning (replace the role names and inject the password from the secret manager; do not commit it):

```sql
CREATE ROLE musitu_app LOGIN
  PASSWORD '<secret-manager-injected-password>'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;

GRANT CONNECT ON DATABASE musitu_core TO musitu_app;
GRANT USAGE ON SCHEMA public TO musitu_app;

-- Run as the migration role that owns application tables:
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO musitu_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO musitu_app;
```

The role used for migrations must be the role named in `ALTER DEFAULT PRIVILEGES FOR ROLE ...` when executed by a superuser. Ensure `musitu_app` is not the owner of `musitu_kv` or `musitu_memory`, and has neither the `SUPERUSER` nor `BYPASSRLS` attribute. Do not grant it schema creation, role administration or extension installation.

Set:

- `MUSITU_MIGRATION_DATABASE_URL`: migration identity, available only to the release/migration job.
- `MUSITU_DATABASE_URL`: runtime identity, only in the application runtime.
- `MUSITU_NATS_URL`: private NATS endpoint with JetStream enabled.

Run schema setup once with the migration identity:

```python
from musitu_infra.persistence import initialize
from musitu_infra.orchestration import initialize_checkpoints

initialize(MUSITU_MIGRATION_DATABASE_URL)
initialize_checkpoints(MUSITU_MIGRATION_DATABASE_URL)
```

The migrations install forced row-level security policies on the KV and semantic-memory tables, plus LangGraph checkpoint, checkpoint-blob and checkpoint-write tables. Checkpoint thread IDs carry a tenant-derived prefix, and the checkpointer connection sets a tenant-specific startup parameter consumed by those RLS policies. Each storage connection sets the transaction-local `app.tenant_id` from a `Principal` produced by successful JWT validation. Do not connect the application as the table owner or a superuser: those roles bypass row security.

The database runtime role must not be exposed to untrusted SQL execution. RLS is a defense-in-depth control, not a substitute for parameterized queries, safe query construction, application authorization or protection against arbitrary SQL execution.

## 3. Identity and authorization

The identity provider must issue short-lived RS256 tokens with `iss`, `aud`, `exp`, `iat`, `sub`, `jti`, `tenant_id` and scopes. The service loads its trusted public key from a secret/configuration manager and constructs one `JWTAuthenticator` for the configured issuer and audience.

Typical scopes:

| Scope | Capability |
|---|---|
| `store:read`, `store:write`, `store:delete` | Tenant KV operations |
| `memory:read`, `memory:write` | Semantic/lexical memory |
| `orchestration:invoke` | Reasoning graph and tenant-bound checkpoint |
| `models:invoke`, `models:qualify` | Model completion and provider canary qualification |
| `events:read`, `events:write` | Tenant JetStream stream |
| `observability:read` | Prometheus metrics exposition |
| `research:invoke`, `tools:execute`, `specialists:invoke`, `learning:write`, `voice:invoke`, `multimodal:invoke` | Private runtime bridge operations |

Deny access when a claim, key, signature, issuer, audience, expiry or required scope is missing or invalid. Key rotation is supported through a configured key ring keyed by JWT `kid`: deploy an overlap set containing old and new public keys, then remove the retired key after token expiry. Automatic JWKS retrieval and token revocation-list lookup are not implemented; provide them at the API identity layer before high-assurance production use.

## 4. Tenant isolation boundaries

- Storage accepts a verified `Principal`, not a raw tenant identifier.
- Postgres RLS policies cover the current KV and semantic-memory tables. New tenant-bearing tables must be added to the migration policy set before application use.
- The reasoning checkpoint thread ID carries a tenant-derived pseudonymous prefix plus a hash of the session ID; RLS policies on checkpoints, checkpoint blobs and checkpoint writes enforce that prefix. Never pass client-selected raw checkpoint IDs to LangGraph.
- `TenantEvents` derives the NATS namespace from the authenticated tenant and requires event scopes. Do not use the low-level `Events` class in request handlers.
- The private adapter bridge rejects caller-provided `tenant_id`, applies operation scopes and supplies tenant context from the verified principal.
- Every new cache, object store, search index, trace, background queue and file path must receive an equivalent tenant partition and authorization check. This release does not yet claim coverage of arbitrary future resources.

## 5. Private proprietary package integration

Build the proprietary implementation as a private Python distribution and register one entry point under `musitu.private_runtime`. Its private package metadata should include an entry point such as:

```toml
[project.entry-points."musitu.private_runtime"]
musitu = "private_distribution.adapter:create_runtime"
```

Install that distribution in the private deployment image from the private artifact/package registry. The public bridge calls only the interface in `musitu_infra.private_runtime`; it does not vendor, mirror or disclose implementation source.

Before activation, validate the private adapter privately against the approved interface, capabilities and scopes. Run tenant-bound tests for each private subsystem (memory, research, tools, specialist routing, adaptive learning, voice and multimodal inputs). Review all persistence and external side effects. Do not allow a private adapter to change tenant identity, widen scopes, run arbitrary shell commands or bypass the model gateway. The bridge is a boundary, not proof that an unreviewed adapter is safe.

## 6. Provider policy, canaries and fallback

Inject API keys at runtime only. Configure a finite provider allowlist with an explicit `data_classes` array per provider, e.g. `public`, `internal`, `confidential`, `restricted`. A configured fallback chain may contain only explicitly approved provider aliases. The router:

- requires provider qualification for each data classification;
- never discovers or accepts arbitrary provider URLs from model output or request payloads;
- retries only bounded transient categories (timeout, connection failure, rate limit and selected server errors);
- skips a provider when its circuit is open;
- does not fall back on authentication/authorization or invalid-request errors;
- will not send a classification to a provider not approved for it.

Run canary qualification with at least two exact/substring assertions for each provider/classification combination. Production routing also requires `Gateway.qualify_quality` with a successful Inspect report for the exact configured model: each of reasoning, research, mathematics and tool-use must meet at least 80% with the required sample count (3/3/3/2). A low or missing domain score leaves the provider unroutable. Qualify every fallback provider independently for the same data classification. The CI test-only local model disables the quality gate solely to exercise end-to-end plumbing; it is not a production-qualified model. Qualification state is held in process memory and is cleared on restart; production startup must reapply canaries and the approved same-model report before accepting traffic (the router fails closed until then). Use external task suites and operational measurements to qualify model safety and latency. Do not downgrade a request's classification to make a fallback available.

## 7. Observability and incident response

Send structured JSON audit events to a protected log collector. Events contain correlation IDs and a pseudonymous tenant fingerprint; never log prompts, retrieved text, documents, access tokens, API keys or raw tenant identifiers. Restrict the metrics route to operators with `observability:read`. Alert on provider circuit opens, rising fallback rates, 5xx/timeouts, authorization denials, cross-tenant test failures, queue age and DB pool saturation.

Keep trace retention and access consistent with the most restrictive tenant's data classification. Define incident procedures for suspected cross-tenant access, compromised provider credentials, private package compromise, and model-provider data-policy changes.

## 8. Tests and qualification

The GitHub Actions workflow for `musitu/security-qualification-v1`:

1. Fetches and verifies the exact SHA-256 Git commit.
2. Creates an isolated Python 3.12 environment and records the resolved package manifest.
3. Starts PostgreSQL/pgvector and NATS JetStream.
4. Creates a random-password, non-owner, non-superuser runtime database role.
5. Runs JWT, scope, RLS, tenant, model-routing, concurrency, failure and recovery tests.
6. Builds and tests the bounded, network-disabled tool worker.
7. Downloads a specific public model revision and verifies its byte count and SHA-256.
8. Runs model canaries and the end-to-end document-to-retrieval-to-reasoning-to-checkpoint-to-event test.
9. Runs the four Inspect tasks and writes per-domain score and threshold data.
10. Uploads a workflow artifact keyed by the exact commit SHA.

Local test commands:

```bash
python -m pip install -e '.[test,ml]'
docker compose up -d --wait
docker build -t musitu-tool-worker:dev -f tools/Dockerfile tools
python -m pytest -q tests
```

For live-provider qualification, set `MUSITU_DATABASE_URL`, `MUSITU_MIGRATION_DATABASE_URL`, `MUSITU_NATS_URL`, and the model-provider settings; then run `python -m pytest -q -s qualification/test_live_inference.py`. Run the benchmark suite with `MUSITU_BENCHMARK_MODEL=<exact-model-id> inspect eval evaluation/benchmarks.py --model <provider/model> --log-dir evidence/benchmarks` and summarize it with `python evaluation/benchmark_report.py evidence/benchmarks`. The environment model ID must match the `Gateway` model configuration exactly.

The included tests inject refused DB/NATS connections and contend on optimistic writes. They do not replace production multi-node chaos tests, failover-region exercises, backup restore drills or target-scale load tests.

## 9. Release and deployment checklist

A candidate release is the exact commit SHA on `musitu/security-qualification-v1` plus the workflow artifact for that SHA. Preserve:

- repository commit SHA and workflow run link;
- Python version and resolved dependency manifest;
- immutable model revision, file SHA-256 and byte count;
- inference-container digest;
- Inspect logs and benchmark report;
- test job results and warnings.

Deploy only after code review and private-side adapter approval. In the deployment pipeline, build an immutable application image from the reviewed commit, install the private runtime from the private registry, inject production secrets, apply migrations with the migration identity, then start application replicas with the restricted runtime identity. Promote only after readiness checks and a rollback image is available.

Do not use this branch as an automatic path to the repository default branch. Do not merge it into Hospitality or any Hospitality resource branch. No trading execution, provider credentials, database backup policy, key management service, production API server or high-availability topology is implemented here; those require separate private deployment configuration and validation.

# MUSITU security and qualification layer

This branch adds a production-oriented security and evaluation boundary around the public-safe MUSITU infrastructure adapters. It intentionally contains **no proprietary MUSITU source, prompts, weights, data, or secrets**.

## What is included

- RS256 JWT verification with issuer, audience, time and claim validation; service operations require explicit scopes.
- PostgreSQL row-level security on the key-value and semantic-memory tables. Storage objects accept a verified `Principal`, not a caller-supplied tenant string.
- Tenant-derived JetStream namespaces and tenant-bound LangGraph checkpoint identifiers.
- Classification-aware model routing, explicit per-classification provider canaries, configured fallback chains, bounded circuit breakers and Prometheus provider counters.
- Structured request/audit events with pseudonymous tenant identifiers and no request-body or credential logging. Metrics exposition requires an operator scope.
- A private runtime plugin contract. Proprietary implementations are installed from a private artifact and are never copied into this public repository.
- Inspect AI tasks for reasoning, source-grounded research, mathematical reasoning and bounded tool use.
- Concurrency, authorization, storage, transport-failure and recovery tests.

## Quick start (development only)

Python 3.12 and Docker are required.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test,ml]'
docker compose up -d --wait
docker build -t musitu-tool-worker:dev -f tools/Dockerfile tools
```

The Compose database account and credentials are local development fixtures, not production identities. For tests with real RLS enforcement, provision a separate non-owner, non-superuser runtime role and set both `MUSITU_MIGRATION_DATABASE_URL` and `MUSITU_DATABASE_URL`. See [deployment instructions](docs/DEPLOYMENT.md).

## Authentication and tenant use

The identity provider must issue a short-lived RS256 access token containing `iss`, `aud`, `exp`, `iat`, `sub`, `jti`, `tenant_id` and a `scopes` list (or space-delimited `scope`). The API edge validates it before constructing storage, event or orchestration clients:

```python
from musitu_infra.security import JWTAuthenticator
from musitu_infra.persistence import Store, SemanticMemory
from musitu_infra.orchestration import thread_config

auth = JWTAuthenticator(
    public_key=JWT_PUBLIC_KEY_FROM_SECRET_MANAGER,
    issuer="https://identity.example",
    audience="musitu-api",
)
principal = auth.authenticate(bearer_token)
store = Store(MUSITU_DATABASE_URL, principal)
session = thread_config(principal, "conversation-123")
```

Storage operations enforce `store:read`, `store:write`, `store:delete`, `memory:read` or `memory:write` as appropriate. Production database credentials must be a non-owner role without `SUPERUSER` or `BYPASSRLS`; migrations run separately with a schema-owner identity.

## Provider qualification and routing

A provider must be configured by the service, pass canary checks and the same-model Inspect score gates for the request's data classification, and be included in an approved fallback chain. Production routing requires both qualification layers by default.

```python
import json
from musitu_infra.gateway import Gateway

operator_principal = auth.authenticate(operator_token)  # models:qualify
request_principal = auth.authenticate(request_token)    # models:invoke
gateway = Gateway(
    models={
        "primary": {
            "model": "openai/approved-model",
            "api_key": PRIMARY_KEY_FROM_SECRET_MANAGER,
            "data_classes": ["public", "internal"],
        },
        "backup": {
            "model": "anthropic/approved-backup",
            "api_key": BACKUP_KEY_FROM_SECRET_MANAGER,
            "data_classes": ["public"],
        },
    },
    fallbacks={"primary": ["backup"]},
    require_qualification=True,
)
gateway.qualify("primary", [
    {"messages": [{"role": "user", "content": "Reply exactly READY"}],
     "expected": "READY", "mode": "exact"},
    {"messages": [{"role": "user", "content": "Reply exactly 2"}],
     "expected": "2", "mode": "exact"},
], principal=operator_principal, classification="public")
# The report must have been produced for exactly openai/approved-model.
with open("evidence/benchmarks/benchmark-report.json", encoding="utf-8") as stream:
    primary_report = json.load(stream)
gateway.qualify_quality("primary", "public", primary_report, operator_principal)
answer = gateway.complete("primary", messages, principal=request_principal, classification="public")
```

Provider fallback is limited to explicit transient-failure classes, qualified candidates, and providers approved for the selected classification. Do not derive a less restrictive classification from user input. Classification must be set by trusted application policy based on the underlying data.

## Inspect AI benchmark pack

The four tasks are registered in `evaluation/benchmarks.py`:

| Domain | Task |
|---|---|
| Reasoning | Deduction and transitive ordering |
| Research | Evidence attribution and conflict handling |
| Mathematics | Arithmetic, algebra and weighted calculations |
| Tool use | Model-directed calls to a bounded, side-effect-free addition tool |

Run against an approved provider (or an OpenAI-compatible endpoint):

```bash
OPENAI_API_KEY="$MODEL_API_KEY" \
OPENAI_BASE_URL="https://approved-provider.example/v1" \
inspect eval evaluation/benchmarks.py --model openai/approved-model --log-dir evidence/benchmarks
python evaluation/benchmark_report.py evidence/benchmarks
```

The report applies an 80% per-domain threshold to this synthetic suite. It is not a third-party benchmark and does not establish parity with any frontier model. Inspect's provider and custom-tool interfaces are documented at [Inspect AI model providers](https://inspect.aisi.org.uk/providers) and [custom tools](https://inspect.aisi.org.uk/tools-custom.html).

## Private proprietary runtime

The public code defines only the `musitu.private_runtime` entry-point contract in `musitu_infra/private_runtime.py`. Install the private implementation in the private deployment image and register exactly one entry point in the private package's packaging metadata. The bridge verifies the principal, operation scope, registered capability, payload size and tenant context before delegation. Do not publish the private wheel, its source, model artifacts, proprietary prompts, or datasets.

The adapter is a secure integration seam; the proprietary implementation itself is not present in this public branch. Its internal capabilities and migration mappings still require private-side verification before production activation.

## Qualification and evidence

The branch workflow runs the integration suite with a dedicated non-bypass database role, exercises transient database/NATS failures and concurrent optimistic writes, qualifies a pinned local model using live canaries, and runs the four Inspect task domains. It uploads an artifact containing the exact resolved Python dependency manifest, benchmark logs and score report. The model file is revision- and SHA-256-pinned; the inference-server image is digest-pinned.

The workflow is an engineering qualification run, not a production deployment. Production readiness additionally requires a reviewed private adapter, a managed identity provider and key rotation, secrets/KMS, encrypted backups and restore drills, NATS account/subject isolation, service-level monitoring, load tests at target scale, and approved model-provider keys with real benchmark results.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the deployment and release procedure.

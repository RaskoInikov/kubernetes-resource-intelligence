# Kubernetes Resource Intelligence

Kubernetes Resource Intelligence (KRI) is an evidence-first toolkit for
investigating workload resource pressure and evaluating resource recommendations.
It preserves raw Kubernetes and Prometheus observations, performs deterministic
analysis, retrieves relevant operational knowledge, and uses a local LLM only to
explain already-derived findings.

The project is designed around a strict trust boundary: generated prose cannot
invent measurements, change a recommendation, or mutate a cluster. Kubernetes
changes remain explicit operator actions, and controlled experiments require a
reviewed plan and separate approval.

## Architecture

```mermaid
flowchart LR
    K8s[Kubernetes API] --> Collect[Read-only collectors]
    Prom[Prometheus] --> Collect
    Collect --> Obs[Immutable observations]
    Obs --> Analyze[Deterministic analyzer]
    Analyze --> Findings[Findings and recommendations]

    Docs[Canonical Markdown knowledge] --> Index[Derived Qdrant index]
    Index --> RAG[Evidence retrieval]
    Findings --> RAG
    RAG --> Input[Validated LLM input]
    Input --> LLM[Local Qwen3 via Ollama]
    LLM --> Validate[Independent output validator]

    Findings --> Eval[Controlled recommendation evaluation]
    Eval --> Report[Digest-bound effectiveness report]

    API[FastAPI] --> Collect
    API --> Analyze
    API --> RAG
    API --> Input
    UI[React client] --> API
```

The implemented pipeline keeps five concerns separate:

- deterministic Python computes statistics, conditions, and bounded resource
  recommendations from replay-validated observations;
- RAG retrieves traceable Kubernetes references, runbooks, and incident evidence
  from a rebuildable Qdrant index;
- local Qwen3 inference explains a validated, digest-bound input package;
- an independent validator rejects unsupported numbers, citations,
  recommendations, or missing uncertainty instead of repairing output; and
- a read-only evaluator compares approved baseline/candidate experiments without
  applying recommendations itself.

## Capabilities and safety decisions

- Collects workload identity, configuration, readiness, restarts, events, CPU,
  throttling, memory, throughput, errors, and latency without replacing missing
  observations with zero.
- Stores immutable, versioned JSON artifacts with source timestamps, provenance,
  and canonical digests.
- Produces increase-only CPU or memory recommendations that are rounded, capped,
  evidence-linked, and marked as requiring approval.
- Keeps canonical knowledge in reviewed Markdown; embeddings and Qdrant state are
  derived and reproducible.
- Supports explicit RAG-on/RAG-off local inference and deterministic evaluation of
  output quality.
- Evaluates recommendation effectiveness using repeated trials, declared
  objectives, regression guardrails, confounders, and separate rollback/cleanup
  status.
- Restricts normal Kubernetes collection to read-only operations. No LLM output
  is applied to a cluster.

## Technology

- Python 3.12, Pydantic, FastAPI, pytest, Ruff, and mypy
- Kubernetes and `kubectl`
- Prometheus and cAdvisor metrics
- Qdrant with FastEmbed and `sentence-transformers/all-MiniLM-L6-v2`
- Ollama with a digest-pinned local Qwen3 model
- React, TypeScript, Vite, and Vitest
- Versioned JSON and Markdown artifacts

## Local setup

Offline development does not require Kubernetes, Prometheus, Qdrant, Ollama, or
model downloads. External boundaries are replaced with fakes in the test suite.

Requirements: Python 3.12+, Node.js 20+, npm, and `make`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
npm --prefix web ci
make verify
```

`make verify` runs formatting checks, linting, strict type checking, Python tests
with 100% statement and branch coverage, frontend type checking, Vitest, and a
production frontend build.

For local service-backed development, copy `.env.example` to the ignored `.env`
file and adjust it for your environment. Commands that build images, synchronize
Qdrant, start load, or alter Kubernetes resources are intentionally outside the
offline verification path and require operator review. See the architecture and
milestone procedures linked below before using them.

To launch the interactive demo with the existing kind cluster, retained Qdrant
container, local Ollama model, and admitted FastEmbed cache:

```bash
cp .env.example .env  # once; keep local values uncommitted
make dev-up
# open http://127.0.0.1:5173
```

`make dev-up` starts one loopback port-forward from
`kic-monitoring/service/prometheus` to port 9090, starts the retained
`kic-m6-qdrant` container only when it is stopped, validates its existing
26-point/384-dimensional `kubernetes_knowledge` collection, verifies Ollama and
the offline FastEmbed cache, and launches the existing `make dev-api` and
`make dev-web` commands. Logs and owned process identities live under
`.kri-state/dev`. It never synchronizes Qdrant or changes Kubernetes resources.
The development configuration pins the accepted
`kri-workload:m18-summary-20261130` image because older `kri-workload:local`
caches do not provide the load execution summary required for strict Job
reconciliation.
The single-page Kubernetes LLM Experiment Playground uses an aligned two-column
Experiments and Analysis dashboard. It provides independent Low, Medium, High,
and validated Custom resource and load controls. The compact parameter panels
show the exact selected values; entering Custom copies the immediately preceding
preset and preserves edits while Custom remains selected.
Pressing Start Experiment & Analysis is the explicit operator action
authorizing the selected Deployment resource
change and one bounded disposable load Job. The workflow then verifies rollout readiness and restart stability,
records actual load outcomes, collects the experiment interval, runs
deterministic analysis and Qdrant retrieval, and creates unique input,
operation, and inference identities. Generation stops if verified evidence is
absent; retained text and ungrounded fallbacks are never substituted. The
LLM Answer action can apply the current deterministic Python recommendations
only after showing exact changes for operator confirmation, rechecking workload
identity and configuration, and verifying the resulting rollout. LLM prose is
never used as a source of resource quantities. The
validated schema 1.1 workload explanation is the main answer, while actual
metrics, monitoring limitations, and retrieved sources remain separate.

```bash
make dev-down
```

`make dev-down` stops only processes owned by the matching development session.
It stops Qdrant only if that session started the container and never removes its
volume or collection. Playground mutations remain confined to the existing
`kri-workload` Deployment and one uniquely named disposable load Job, require
explicit review and confirmation, and never apply an LLM recommendation.
`make sync-knowledge` remains a separate write operation. The accepted M17/M18
records are evidence, not reusable bootstrap scripts.

The M18 production build is emitted by `npm --prefix web run build` into
`web/dist`. Serve those files behind the same-origin reverse proxy as FastAPI.
`web/dist/config.js` may set `window.__KRI_CONFIG__.apiBaseUrl` at deployment
time; leave it empty for the recommended same-origin layout. The supplied
`web/public/_headers` defines the required CSP, clickjacking, MIME, referrer,
permissions, hashed-asset caching, and no-cache runtime-configuration policy.
TLS and user authentication/authorization belong at the reverse proxy; never
expose Kubernetes, Prometheus, Qdrant, or Ollama to the browser.

## Evaluation and status

M17 backend acceptance passed on 2026-11-29 with all mandatory real-service,
durable-recovery, compatibility, and cleanup checks satisfied. M18 provides
the accepted backend and browser baseline. The current React playground reuses
its frozen workload, experiment, observation, analysis, retrieval, LLM-input,
durable inference, and validation APIs and displays immutable run identities
directly.
Final real-browser acceptance passed on 2026-12-01 with the corrected immutable
workload image. It verified the complete bounded load, metrics, observation,
analysis, RAG, LLM-input, durable-operation, artifact, and lineage workflow;
preserved the application Deployment and Service; observed no Pod restart
increase; and completed ownership-bound cleanup. The earlier fail-closed run
and its missing-summary evidence remain retained unchanged.

The accepted M17 report is
`m17-real-service-acceptance-20261129-v7` (canonical SHA-256
`0679776c5252ce906c9897c46e3ba4d112f9e99534bf566bf32b5c561a3f51a7`;
local envelope file SHA-256
`c1041c3400b2bec8d4c8e7346b4618230a442caac4c4f51f56e1df32a0b403c5`).
Its contained real-service state is intentionally gitignored; the immutable
identity and verified outcome are recorded in [project progress](docs/PROGRESS.md).
The repository-retained [M18 PASS record](evaluation/m18-browser-acceptance-20261201-v2.json)
has SHA-256
`a827181a9a0d6aee941bc8336bc83634b3183220a6df00d0da00ece7b8ef12d4`;
its [full-page screenshot](evaluation/m18-browser-acceptance-20261201-v2.png)
has SHA-256
`976bda6ad61d0e89412bcbdae67518b52f58e150736aee2edb91c5c32fb5d50d`.

The latest valid controlled M14 experiment is still not evidence of a verified
optimization. V6 completed all four approved trials and observed a descriptive
**+31.91% mean-throughput** change. Its preserved policy-1.0 report is
`inconclusive`; the corrected policy-1.1 replay validly accepts collected empty
event sets but classifies the candidate `ineffective` because the throttling
objective was missed and CPU efficiency regressed. See the
[M14 V6 report](docs/M14_LOCAL_EXPERIMENT_REPORT_V6.md).

Current limitations include a small M13 evaluation dataset, slow CPU-only local
inference, single-host filesystem-backed operation state, and no valid
real-cluster M14 effectiveness result. The demo assumes prepared local
Kubernetes, Prometheus, Qdrant, model-cache, and Ollama dependencies; this
repository does not ship a one-command production stack, identity provider,
TLS terminator, or multi-user scheduler. Generated experiment data remains
local by default; the repository retains only compact, reviewable evaluation
plans, manifests, reports, and final browser evidence.

## Documentation

- [Product scope](docs/PRODUCT.md)
- [Architecture and component boundaries](docs/ARCHITECTURE.md)
- [Versioned contracts](docs/CONTRACTS.md)
- [Architectural decisions](docs/DECISIONS.md)
- [Evaluation methodology](docs/EVALUATION.md)
- [Roadmap and acceptance criteria](docs/ROADMAP.md)
- [Verified progress and limitations](docs/PROGRESS.md)
- [M14 V6 experiment plan](docs/M14_LOCAL_EXPERIMENT_PLAN_V6.md)
- [M14 V6 experiment report](docs/M14_LOCAL_EXPERIMENT_REPORT_V6.md)

Contributor and agent workflow constraints are kept in [AGENTS.md](AGENTS.md)
rather than duplicated here.

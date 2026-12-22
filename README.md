# Kubernetes Resource Intelligence

Kubernetes Resource Intelligence (KRI) helps operators investigate CPU throttling
and memory pressure in Kubernetes workloads. Run a bounded load test or reopen a
saved incident, then trace each finding to the Prometheus measurements and
runbook excerpts behind it.

**Python calculates resource changes. Local Qwen3 explains the findings.
The operator decides what to apply.**

[Review an incident](#review-an-incident) · [Run locally](#run-locally) · [How it works](#how-it-works) · [Evaluation](#evaluation) · [Documentation](#documentation)

## Review an incident

Open **History** to inspect a saved result without starting another load test.
In this example, one Pod experienced throttling in **51.7% of CPU scheduling periods**.
The analyzer recommends raising the CPU limit from **100m to 130m**. Missing
HTTP metrics leave the effect on request latency unresolved.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/kri-desktop-dark.png">
  <img src="docs/screenshots/kri-desktop-light.png" alt="KRI desktop showing a completed experiment, CPU throttling evidence, a proposed CPU limit of 130m, and per-Pod charts" width="100%">
</picture>

*Desktop workspace captured during offline browser replay. Open the full-size
[light screenshot](docs/screenshots/kri-desktop-light.png) or
[dark screenshot](docs/screenshots/kri-desktop-dark.png).*

| Question | Where to look |
| --- | --- |
| Which Pods were affected? | **Observed Evidence** shows the Pod and measured value. **Observation details** includes the time window and workload configuration. |
| What supports the explanation? | Follow a **Prometheus chart** or **Qdrant citation** link under **Root Cause** to inspect the series or read the cited passage. |
| What changed during the run? | **Graphs** compares per-Pod CPU usage, throttling and memory against reference levels. Expand **HTTP telemetry** for request rate and mean latency when available. |
| Can a teammate review this incident? | Open the result in **History** and share its URL with someone who has access to the same artifact catalog. |

## Run locally

### Check the frontend without a cluster

Use Node.js 22, npm and GNU Make. From the repository root, install the locked
dependencies and run TypeScript, Vitest and the production build.

```bash
npm --prefix web ci
make frontend
```

To explore the layout and edit presets, run `make dev-web` and open
[localhost:5173](http://127.0.0.1:5173). History and experiments require the
API. The screenshots use recorded responses that the development server
does not load automatically.

### Set up the Python backend

Use Python 3.12 or later. The offline checks use test doubles for external
services and require no Kubernetes cluster or model downloads.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
make verify
```

`make verify` runs Ruff, mypy, pytest with coverage, and the frontend checks.
See [verification status](docs/PROGRESS.md) for known failures in the latest run.

### Start the integrated workspace

The local launcher expects a prepared environment. Stop any standalone Vite
server first so the launcher can use port 5173.

| Dependency | Expected local setup |
| --- | --- |
| Kubernetes | Docker, kind, `kubectl`, context `kind-kube-optimizer`, namespace `payments`, and disposable workload image `kri-workload:m18-summary-20261130` |
| Prometheus | Service `prometheus` in namespace `kic-monitoring`, with cAdvisor metrics |
| Qdrant | Existing container `kic-m6-qdrant` with 26 points and 384-dimensional vectors in `kubernetes_knowledge` |
| Local models | Ollama with the configured Qwen3 model and a prepared FastEmbed cache for `sentence-transformers/all-MiniLM-L6-v2` |

Create the local configuration once. Review the Kubernetes target, workload
image and model settings in `.env` before starting the services.

```bash
cp -n .env.example .env
make dev-up
```

Open [localhost:5173](http://127.0.0.1:5173). The launcher forwards Prometheus
to port 9090, starts the existing Qdrant container if needed, checks dependencies
and launches FastAPI and Vite. Logs live in `.kri-state/dev`. Knowledge indexing
is a separate write operation through `make sync-knowledge`.

Use `make dev-down` to stop the processes owned by the session. It stops
Qdrant only if the session started it and preserves the collection.

### Run a bounded experiment

Select **Low**, **Medium**, **High** or **Custom** independently for resources
and load. Custom starts from the previous preset. Check the target, CPU and
memory requests and limits, replicas, traffic mode, rate, concurrency and duration.

| Action | Effect |
| --- | --- |
| **Execute Experiment** | Immediately authorizes the displayed Deployment settings and one bounded load Job. Follow the countdown, live charts and ten pipeline stages. |
| **Apply Recommendations** | Loads the analyzer's values into editable Custom settings for the next trial. |
| **Apply Configuration** | Asks for confirmation, checks the current workload identity and configuration, applies the deterministic changes and verifies the rollout. |

Use a disposable workload for experiments. Opening a saved result is read-only.

## How it works

The React and TypeScript workspace calls FastAPI. The backend preserves
timestamped observations, findings, retrieved evidence and inference results
as separate, versioned JSON artifacts linked by identifiers and digests.

```mermaid
flowchart TD
    K[Kubernetes workload state] --> O[Immutable observation]
    P[Prometheus samples] --> O
    O --> A[Python analysis and resource recommendations]
    A --> R[Retrieve relevant evidence]
    D[Reviewed Markdown runbooks] --> Q[Qdrant index]
    Q --> R
    R --> I[Validated input package]
    I --> L[Local Qwen3 via Ollama]
    L --> V[Independent output validation]
    V --> U[Answer and linked evidence]
    A --> U
```

- **Measurements** retain missing data and counter resets as gaps. The
  analyzer calculates statistics and proposes bounded increases to CPU or memory.
- **Retrieval** links findings to reviewed [knowledge sources](knowledge/).
  Qdrant scores describe relevance. Generation stops if verified evidence is missing.
- **Validation** checks numerical claims, citations, recommendations and
  uncertainty against the input package. Deterministic findings remain available
  when inference fails or the validator rejects the explanation.

<details>
<summary>Deployment and access controls</summary>

Build with `npm --prefix web run build` and serve `web/dist` alongside FastAPI
behind a same-origin reverse proxy. Configure TLS, authentication and
authorization at the proxy. Keep Kubernetes, Prometheus, Qdrant and Ollama
accessible only to the backend.

The [runtime configuration](web/public/config.js) defaults to same-origin API
requests. The [header policy](web/public/_headers) covers content security,
framing, MIME handling, referrers, permissions and asset caching.

</details>

## Evaluation

**Did a higher CPU limit help?** A separate four-trial experiment compared
**140m** with **220m**. Mean throughput rose from 12.57 to 16.58 requests per
second **(+31.91%)**. Throttling improved by only 6.64% against a 20% target,
and throughput per CPU core fell 6.87%. The original policy classified
the result as `inconclusive`. The corrected policy classified it as `ineffective`.
[Trial plan](docs/M14_LOCAL_EXPERIMENT_PLAN_V6.md) · [Original report](docs/M14_LOCAL_EXPERIMENT_REPORT_V6.md) · [Replay findings](docs/PROGRESS.md)

| Scope | Verification |
| --- | --- |
| Current desktop redesign | TypeScript, 33 frontend tests, production build and Chromium replay passed with offline fixtures. [Latest checks and limitations](docs/PROGRESS.md) |
| Earlier end-to-end baseline | Real-service backend acceptance passed on 2026-11-29. Browser acceptance passed on 2026-12-01. [Run record](evaluation/m18-browser-acceptance-20261201-v2.json) · [Browser capture](evaluation/m18-browser-acceptance-20261201-v2.png) |
| Model quality | The [quality evaluation](docs/M13_EVALUATION_REPORT.md) covers a small dataset. CPU-only inference can be slow. |

Operation state is stored on a single host. Generated results stay local by
default. The controlled trials have yet to establish a successful optimization
on a real cluster.

## Documentation

| Topic | References |
| --- | --- |
| Product and scope | [Product](docs/PRODUCT.md) · [Roadmap](docs/ROADMAP.md) · [Progress](docs/PROGRESS.md) |
| Implementation | [Architecture](docs/ARCHITECTURE.md) · [Data contracts](docs/CONTRACTS.md) · [Decisions](docs/DECISIONS.md) |
| Evaluation and contribution | [Evaluation methodology](docs/EVALUATION.md) · [Development workflow](AGENTS.md) |

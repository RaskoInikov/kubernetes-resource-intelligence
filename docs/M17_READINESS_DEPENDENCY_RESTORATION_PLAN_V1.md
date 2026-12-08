# M17 readiness dependency restoration plan V1

Prepared: 2026-11-24  
Plan ID: `m17-readiness-dependency-restoration-20261124-v1`  
Status: **PREPARED — BLOCKED BEFORE MUTATION APPROVAL OR EXECUTION**

This plan was prepared from repository files, GET-only Kubernetes state,
read-only Docker metadata, and a temporary read-only copy of the stopped
Qdrant volume. No service or container was started, no port-forward was
created, no API or acceptance gate ran, and no Kubernetes, Qdrant, Docker, or
project resource was modified.

## Objective and boundary

Restore only the two dependencies that made M17 diagnostic
`m17-readiness-diagnostic-20261124-v2` return HTTP 503:

- Prometheus at `http://localhost:9090/`; and
- Qdrant plus the configured `kubernetes_knowledge` collection at
  `http://localhost:6333/`.

The plan does not authorize execution. Each process or data mutation requires
its own explicit gate. It prohibits Kubernetes object changes, workload
traffic, experiments, inference, acceptance G1/G2/G3, and modification of
historical M17 approvals or evidence.

## Verified current state

### Prometheus

The checked-in manifest
`deploy/monitoring/prometheus.yaml` has SHA-256
`4e789d0b0d9ff4b5eea92a6f2ebaf5313744e2df560f45bf04b9cc93a5530de3`.
The live context is `kind-kube-optimizer`; GET-only inspection found:

- Deployment `kri-monitoring/kri-prometheus` UID
  `df8ac41f-3113-4010-98e3-276d31aa8a9a`, resourceVersion `1154524`,
  generation 1, and 1/1 Ready and Available;
- pinned image
  `prom/prometheus@sha256:8672a850efe2f9874702406c8318704edb363587f8c2ca88586b4c8fdb5cea24`;
- Pod `kri-prometheus-7576fb4984-htfcs` UID
  `035a06a4-a9f4-4288-ad50-c6c6f723faf8`, Running and Ready with restart
  count 7;
- ClusterIP Service UID `0175f190-74cb-48b9-8209-5ea8fcd2e240`,
  resourceVersion `1154489`, endpoint `10.244.0.9:9090`; and
- API-server Service proxy response `Prometheus Server is Ready.`

No process listens on host port 9090. The Deployment uses a 2-GiB-limited
`emptyDir` for `/prometheus` with six-hour retention. M17 readiness does not
require restoration of historical Prometheus samples; it requires only the
existing ready Service to be reachable at the configured loopback URL. Do not
apply the manifest.

### Qdrant

The only project Qdrant container is stopped:

- name `kic-m6-qdrant`, container ID
  `dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b`;
- state `exited`, exit code 143, restart count 0;
- image ID
  `sha256:dd57172b0bbebb29b0a96a37c1f378a317449730c36cdfe68feabe36e740a92b`;
- immutable image identity
  `qdrant/qdrant@sha256:12364fe851b9f17356fc88189fc06d1b521262e04659ec7345975b00c9246a10`,
  Qdrant 1.19.1;
- host binding `127.0.0.1:6334 -> 6333/tcp`, which does not satisfy current
  `KRI_QDRANT_URL=http://localhost:6333`; and
- named volume `kic_m6_qdrant_data` mounted at `/qdrant/storage`.

No process listens on host port 6333 or 6334. Read-only volume inspection found
369 MiB of retained data, but only collection
`kubernetes_incident_knowledge_m6`. Its config SHA-256 is
`31c09f38eb25a5ab4ceb346bbe23804f8e72df906c9306e509a398f0ba1071f4`
and declares 128-dimensional cosine vectors. Alias data is the empty object
(SHA-256 `44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a`).
There is no `kubernetes_knowledge` directory, alias, Qdrant snapshot, or
repository snapshot. The other Docker volumes are not Qdrant volumes.

M17 requires collection `kubernetes_knowledge`, vector size 384, distance
`Cosine`, and at least one point. The retained 128-dimensional collection
cannot satisfy that contract and cannot safely be renamed or aliased into
compliance.

## Reuse determination

There is no existing compatible `kubernetes_knowledge` collection to reuse.
Starting `kic-m6-qdrant` would expose the wrong host port and would still leave
both the `qdrant` and `knowledge_index` requirements unsatisfied at the current
configuration. Running `make sync-knowledge` or
`.venv/bin/python scripts/sync_knowledge.py` would create and populate a new
384-dimensional collection; that is an explicit Qdrant mutation and a rebuild,
not reuse. It is excluded from the current authorization.

If a previously unobserved compatible volume or collection snapshot is later
provided, bind its immutable identity in a new plan before mounting or
restoring it. Do not infer its existence and do not substitute the incompatible
M6 collection.

## Approval gates

### R0 — read-only identity revalidation

No approval is needed for GET-only revalidation immediately before a future
restoration attempt:

1. Require context `kind-kube-optimizer` and the exact Prometheus Deployment,
   Service, endpoint, image, and Ready state above.
2. Require ports 9090 and 6333 to be free and no matching restoration process
   to exist.
3. Require the Qdrant image, stopped-container identity, and named-volume
   identity above to remain unchanged.
4. Require all consumed M17 approval/evidence identities to remain unchanged.
5. Stop on drift; do not apply manifests, start containers, or synchronize
   knowledge.

### R1 — Prometheus loopback access

R1 requires explicit approval. Start exactly one foreground, owned process:

```text
kubectl --context kind-kube-optimizer --namespace kri-monitoring port-forward --address 127.0.0.1 service/kri-prometheus 9090:9090
```

Record its PID and process start time, verify it exclusively owns
`127.0.0.1:9090`, then issue one GET of `http://127.0.0.1:9090/-/ready`.
Require HTTP 200. This creates no Kubernetes object. On STOP or final cleanup,
signal only the owned PID and verify port 9090 is free.

R1 alone cannot restore aggregate M17 readiness and therefore should not be
executed until the Qdrant data gate has an approved resolution.

### R2 — Qdrant endpoint and compatible data

R2 is intentionally not approval-ready. Two independent changes would be
required:

1. create/start an ownership-bound Qdrant 1.19.1 container at
   `127.0.0.1:6333` using the exact image digest and a declared persistent
   volume; and
2. supply an already-compatible `kubernetes_knowledge` collection or explicitly
   authorize creation and synchronization of a new one.

The current volume can be preserved and attached to a new, separately named
container, leaving `kic-m6-qdrant` stopped, but it does not remove the need to
create the missing collection. Container creation/start and Qdrant writes must
be separately enumerated and approved. Never mount the same volume into two
running Qdrant processes.

Do not approve a collection synchronization under language that authorizes
only service startup or reuse. If a rebuild is accepted later, freeze the
canonical knowledge manifest/content digests, embedding model identity,
container/image/volume identities, exact collection name, and expected
document/chunk counts in a revised checkpoint before running the existing
explicit sync component.

### R3 — bounded verification

Only after R1 and a separately valid R2 resolution:

1. GET Prometheus `/-/ready` once;
2. GET Qdrant `/readyz` once;
3. GET `/collections/kubernetes_knowledge` once and require 384-dimensional
   cosine vectors with at least one point; and
4. optionally run one newly approved M17 readiness diagnostic under a fresh
   diagnostic ID.

R3 is not acceptance G1 and grants no acceptance or workload authority.

### R4 — cleanup

Stop only processes/containers created by the approved restoration run. Verify
ports 9090, 6333, and 8000 are free. Preserve named-volume data and all
diagnostic/acceptance evidence. Container deletion, volume deletion, knowledge
synchronization rollback, Kubernetes deletion, and manifest apply are outside
R4 and require separate approval.

## Current decision

No live restoration gate is ready for approval because the required Qdrant
collection is absent and the requested no-rebuild reuse path does not exist.
The minimal next decision is one of:

1. provide and identify an existing compatible `kubernetes_knowledge` volume
   or snapshot for a new reuse-only checkpoint; or
2. explicitly authorize preparation of a tightly bounded create/synchronize
   checkpoint for the missing derived collection.

Until then, stop before R1/R2, service startup, data writes, diagnostics, or
acceptance gates.

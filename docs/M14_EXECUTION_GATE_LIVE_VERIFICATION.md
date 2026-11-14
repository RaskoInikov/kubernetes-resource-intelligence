# M14 execution-gate live read-only verification

Date: 2026-11-13

Status note: this verification exercised execution-gate schema 1.0. Schema 1.1
supersedes its absolute-zero baseline restart rule with an exact, separately
approved per-Pod restart snapshot. The retained live result remains evidence of
the old fail-closed behavior; missing `/work` families would still stop schema
1.1, while historical baseline counts matching an approved snapshot would not.

## Result

The deterministic M14 execution gate was verified against live Kubernetes and
Prometheus state without starting an experiment or modifying a resource. The
authoritative unchanged-live decision was **`stop`**, with exactly these issues:

- `container_restart`: both Ready application Pods reported restart count `2`;
- `metric_evidence_incomplete`: all five `/work` application families returned
  zero series and samples. The five container CPU/throttling/memory families
  each returned two series and fourteen finite samples.

This is the required fail-closed result. It is not M14 acceptance evidence and
does not authorize a trial.

## Live checks

Read-only `kubectl get` and Kubernetes API proxy requests established:

- context/cluster `kind-kube-optimizer`, namespace `payments`;
- Deployment UID `3360fb27-d522-4b1d-9774-aa9e359e301a`, generation `3`,
  resourceVersion `1402782`, exact baseline `90m/140m/109Mi/192Mi`, and 2/2
  Ready replicas;
- target runtime image
  `docker.io/library/import-2026-10-31@sha256:ad6d70e96f19ec8472b41f2e135139da33c36fb1f22a83d23ce019f682807d91`;
- Ready node with no memory, disk, or PID pressure;
- Ready Prometheus, two healthy application targets, one healthy cAdvisor
  target, and no scrape errors;
- the approved cached load runtime/local identities and offline Job render
  matched the V4 controls;
- no related Kubernetes event and no V4 load Job existed; and
- Pod/co-tenant identity and resourceVersion projections were unchanged across
  the collection interval.

The exact 22 raw responses and their SHA-256 digests are indexed in the local
verification report at
`results/verification/m14-execution-gates-live-20261113/report.json` (SHA-256
`f22eb0105a6cb0092f7dc53bfe8951e643c719437a34241913cda29723f368a8`).

## Deterministic replays

Two local-only replays used immutable copies of the captured live evidence; no
replay contacted or changed Kubernetes or Prometheus:

1. Normalizing only the two observed mandatory stops—restart counts to zero and
   the five absent `/work` families to two series/fourteen finite samples—gave
   `pass` with no issues. This is a controlled gate-path check, not a claim that
   the live cluster was valid.
2. A candidate-B2 replay used the retained V4 terminal prior-trial sequence and
   inserted one warning in the declared rollout interval and one warning in the
   prior measurement interval. The decision was `stop`; the issues were
   separately labeled `rollout` and `measurement_window`.

## No-mutation verification

Final read-only checks returned the same Deployment UID, resourceVersion,
generation, resources, and 2/2 readiness; the same two Pod UIDs, Ready state,
and restart counts; no controller-owned load Job; and no namespace event. No
Job, Pod, Deployment, Service, monitoring object, image, or experiment artifact
was created, changed, or deleted in the cluster.

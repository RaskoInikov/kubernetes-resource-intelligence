# M14 local controlled experiment plan V6

Status: **prepared and validated offline; G1 and G2 complete; G3 unapproved**.
Only the two G2-approved invalid metric-initialization requests have been sent.
No rollout, Job, experiment, rollback, cleanup, or Kubernetes mutation has been
performed under V6. The G1 and G2 results are recorded separately in
`docs/M14_G1_READ_ONLY_PREFLIGHT_V6.md` and
`docs/M14_G2_INITIALIZATION_AND_LIVE_GATE_V6.md`.

## Immutable plan identity

- Plan ID: `m14-kri-workload-cpu-limit-20261114-v6`
- Canonical plan SHA-256:
  `88fa622939bf5f0cebdc8bdcb670bf6a1d9bc38078ad3a0b81ba1197b7c3ea96`
- Plan envelope: `evaluation/m14-local-cpu-limit-plan-v6.json`
- Plan-envelope file SHA-256:
  `a7f95f451c03b0f42748164923d785eecf216fa12e9cca12119795040b7f78b2`
- Execution scope: `evaluation/m14-v6-execution-scope.json`
- Execution-scope file SHA-256:
  `043c0ab6b37f410c6dd58344df1a590333df0c5121a613e8546d5a5721481eb8`

Any change to either JSON file invalidates these identities and requires a new
review. V5 evidence remains historical and is not an approval or input for a V6
trial beyond the offline policy regression already recorded.

## Fixed design and fresh trials

V6 retains the V5 baseline and candidate configurations, pinned application
and load images, mixed load at concurrency 4 and 20 requests/second for 120
seconds, two repetitions per role, and 120-second observation windows. Trials
are sequential and must never overlap.

| Order | Role | Trial / experiment ID | Job | Observation | CPU limit | Job-spec SHA-256 |
| ---: | --- | --- | --- | --- | ---: | --- |
| 1 | A1 | `m14v6-base-1-20261114` | `kri-load-m14v6-base-1-20261114` | `obs-m14v6-base-1-20261114` | `140m` | `6ef341ae55d6ef2773326f1b01189c4b197cce2927f4a2f4652458066d87114a` |
| 2 | A2 | `m14v6-base-2-20261114` | `kri-load-m14v6-base-2-20261114` | `obs-m14v6-base-2-20261114` | `140m` | `107ccaa4b950cfe6da365b9987157ab3d66585cd5a0be0bb8c1266da522f681f` |
| 3 | B1 | `m14v6-cand-1-20261114` | `kri-load-m14v6-cand-1-20261114` | `obs-m14v6-cand-1-20261114` | `220m` | `02fbd8c862d27a8e60d9b0eff74f74e4717b92797ee1b616893f4b2c44950839` |
| 4 | B2 | `m14v6-cand-2-20261114` | `kri-load-m14v6-cand-2-20261114` | `obs-m14v6-cand-2-20261114` | `220m` | `c7779876ff933c6af96d641a5fd2d92aa3f582b8e82167134529aeef98c35a36` |

The digests are offline canonical renders from the reviewed workload renderer.
They do not assert that any Job or image currently exists in Kubernetes.

## Schema-1.2 rollout stabilization

The digest-bound plan contains the exact `m14-gate-schema-1.2` marker. Only a
current candidate Pod's rollout-phase `Warning/Unhealthy` readiness-probe
failure can recover. Recovery requires two immutable checkpoints at least 60
seconds apart after rollout and outside measurement intervals. Both must prove
the exact candidate Pod name/UID set remained Ready at zero restarts, both
application targets plus Prometheus and cAdvisor were healthy, and the node was
Ready without pressure.

Missing, short, unhealthy, identity-drifted, restart-drifted, or overlapping
stabilization fails closed. Liveness, unknown-Pod, measurement-window, and
inter-trial warnings always stop. Every trial still requires its own fresh gate
PASS immediately before Job creation.

## Approval gates and exact mutation authority

No gate is approved by this document.

1. **G1 — read-only preflight.** A positive approval binding the exact plan
   identity may authorize GET-only Kubernetes and Prometheus evidence and the
   baseline Pod restart snapshot. It authorizes no traffic or mutation.
2. **G2 — conditional metric initialization.** If required `/work` series are
   absent, a separate approval may authorize exactly one invalid request to
   each G1-captured Pod followed by GET-only verification. It authorizes no
   Kubernetes mutation, retry, or load experiment. If metrics are already
   present, G2 initialization is skipped rather than repeated.
3. **G3 — experiment execution.** A separate approval must bind the exact plan
   ID/digest, execution-scope file digest, approved restart snapshot, fresh live
   gate evidence, and the complete operation list. Only then may execution:
   create the four named Jobs one at a time after fresh gate passes; change only
   the application CPU limit from `140m` to `220m` after both valid baseline
   trials; initialize each new candidate Pod once if required; roll back only
   that limit to `140m` after B2 or immediately after a post-rollout stop; and
   delete only the named Jobs after retaining terminal evidence.

G3 does not waive a gate. No fifth Job, retry, overlapping trial, image
operation, or request/memory/replica/image/Service/monitoring/namespace/
co-tenant change is authorized. The application Deployment and Service may
never be deleted.

## Unchanged effectiveness policy

Objectives are byte-for-byte JSON-equivalent to V5:

- reduce throttling ratio by at least 20% and to at most `0.60`;
- improve target attainment by at least 10% and to at least `0.75`; and
- preserve throughput per average CPU core.

The five V5 guardrails are also unchanged: p95 latency, HTTP errors, readiness,
container restarts, and memory working set. Missing or incomparable evidence,
fewer than two valid trials per role, lifecycle/digest failure, drift, or a
declared confounder remains `inconclusive`.

## Required next checkpoint

The next permitted action is preparation of an exact G1 approval checkpoint.
It must quote both JSON file hashes above and stop before live access unless the
operator explicitly approves GET-only collection. No experiment or Kubernetes
mutation is authorized by the prepared V6 artifacts.

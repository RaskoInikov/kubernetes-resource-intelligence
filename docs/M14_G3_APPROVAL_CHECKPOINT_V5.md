# M14 V5 G3 approval checkpoint

Date: 2026-11-13

Status: **prepared and unapproved**. No G3 approval artifact, load Job,
experiment, rollout, rollback, cleanup, or new `/work` request was created or
performed.

## Exact identity and evidence

G3 must bind plan `m14-kri-workload-cpu-limit-20261113-v5`, canonical plan
SHA-256
`e7a49222afa3e2fa2c43d91aade273cf20e914818f4239ba9b2a7c31c9df13d1`.
The exact machine checkpoint is
`evaluation/m14-v5-g3-approval-checkpoint.json`.

The checkpoint validates the plan envelope, G1 approval, approved restart
snapshot, G2 evidence, G2 pass decision, initialization record, and negative
replays by their recorded SHA-256 digests. The G2 live decision is `pass` with
canonical evidence SHA-256
`7397135f9acd2e01f0d116efc48279ae51a2a68f6455ef9e8afc4b32b33a74bc`.
Its response-body limitation remains explicit: Prometheus proves exactly one
HTTP 400 initialization request per approved baseline Pod, but the Kubernetes
Pod proxy did not expose response bodies for hashing.

Fresh GET-only readiness from `2026-11-13T10:55:36Z` through `10:55:46Z`
found the exact 2/2 Ready baseline at `90m/140m/109Mi/192Mi`, unchanged
Deployment UID/resourceVersion/generation, the exact approved Pod UIDs at
restart counts `2, 2`, all ten metric families, healthy application/cAdvisor/
Prometheus targets, a Ready pressure-free node, no retained event, no KRI load
Job, and no future V5 experiment or observation artifact.

The load image remains cached locally and on the kind node at the exact approved
IDs. All four offline Job renders use `imagePullPolicy: Never`, schema-1.1
termination evidence, `backoffLimit: 0`, and a 180-second active deadline.

This readiness snapshot is not a substitute for the fresh execution gate that
must run immediately before every trial.

## Exact sequence and four trials

Trials are sequential and never overlap:

| Order | Role | Experiment / Job | Observation | CPU limit | Job-spec SHA-256 |
| ---: | --- | --- | --- | ---: | --- |
| 1 | A1 | `m14v5-base-1-20261113` / `kri-load-m14v5-base-1-20261113` | `obs-m14v5-base-1-20261113` | `140m` | `102f259527e545db2cd31fa4e650ea0e8e7a309e234ee0c0cc63570d6286561c` |
| 2 | A2 | `m14v5-base-2-20261113` / `kri-load-m14v5-base-2-20261113` | `obs-m14v5-base-2-20261113` | `140m` | `125e62c866e28509658d3f01c55a80edb35e21507895131bdc5c0811d357ec17` |
| 3 | B1 | `m14v5-cand-1-20261113` / `kri-load-m14v5-cand-1-20261113` | `obs-m14v5-cand-1-20261113` | `220m` | `50298bf280e1f0677a60a1b7f643082a40606475101d711787ff4d70bcd57db5` |
| 4 | B2 | `m14v5-cand-2-20261113` / `kri-load-m14v5-cand-2-20261113` | `obs-m14v5-cand-2-20261113` | `220m` | `d5c2542146dc7bab1b4fe54add70d0ddef9d5d068d1b76c2cdc8535078113e35` |

Every Job uses mixed load, concurrency 4, 20 requests/second, duration 120
seconds, the exact cached schema-1.2 image, and exactly one owned Pod. Each
trial requires a fresh gate pass, a terminal reconciled schema-1.2 record,
complete observation, exact lifecycle/termination evidence, and a 60-second
quiet period before the next gate.

## Exact mutation scope if approved

Approval would authorize only:

1. Create the four named Jobs, one at a time and in table order, only after the
   immediately preceding fresh gate passes. Delete each Job only after its
   terminal record and observation are immutable; Kubernetes may create and
   garbage-collect only that Job's single owned Pod.
2. Only after A1 and A2 are valid, apply one candidate change through the scoped
   controller: application CPU limit `140m` to `220m`. Requests, memory,
   replicas, image, Service, and every other field remain unchanged. The
   Deployment controller may manage its ReplicaSets and replace the two
   application Pods.
3. After candidate rollout stability, capture both new candidate Pod identities
   and require each restart count to be zero. Send exactly one invalid `/work`
   initialization request directly to each candidate Pod outside measurement
   windows. No retry or baseline initialization request is authorized.
4. After B2, or immediately after any post-rollout mandatory stop, apply the
   rollback changing only CPU limit `220m` to `140m`. The Deployment controller
   may manage its ReplicaSets and replace the two candidate Pods.
5. Persist only the expected local evidence: four records, four observations,
   every immutable gate decision, the trial manifest, rollback/cleanup checks,
   and the final read-only effectiveness report.

No fifth Job, overlapping trial, retry, image operation, namespace/monitoring/
co-tenant mutation, extra application request, or other Deployment/Service
change is authorized. The application Deployment and Service may never be
deleted.

## Mandatory execution stops

Run the schema-1.1 gate immediately before A1, A2, B1, and B2. Stop without
starting the prospective Job on any issue, including:

- missing/mismatched approval, identity, image, configuration, event, target,
  metric, load render, or prior-trial evidence;
- baseline Pod name/UID mismatch or restart-count increase/regression;
- candidate Pod restart count above zero at any gate;
- unready Pod, node pressure, co-tenant drift, unhealthy target, Warning event,
  or stale collection;
- failed Job, stuck worker, missing/contradictory termination evidence, missing
  observation, or incomplete metric/error evidence; or
- any event classified as rollout, measurement-window, or inter-trial Warning.

After candidate rollout, any stop triggers the exact rollback before cleanup.
A stopped sequence remains incomplete/inconclusive and cannot be repaired by
rerunning an unapproved operation or editing evidence.

## Approval requested

No approval file has been created. A valid G3 approval must state `approved:
true`, a fresh UTC decision time and approving identity, and bind the exact plan
ID/digest plus all operations and prohibitions above. Any narrower approval is
honored as narrower; any changed identity, control, Job, mutation, or retry
requires a new checkpoint and approval.

A G3 approval authorizes the bounded sequence; it does not waive any execution
gate or guarantee that any trial will start.

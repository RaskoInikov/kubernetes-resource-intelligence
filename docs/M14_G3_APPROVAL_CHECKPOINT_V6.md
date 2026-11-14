# M14 V6 G3 approval checkpoint

Date: 2026-11-14

Status: **prepared and awaiting explicit G3 approval**. No G3 approval artifact,
load Job, experiment traffic, candidate rollout, rollback, cleanup, or
Kubernetes mutation was created or performed.

## Exact checkpoint identity

- Plan ID: `m14-kri-workload-cpu-limit-20261114-v6`
- Canonical plan SHA-256:
  `88fa622939bf5f0cebdc8bdcb670bf6a1d9bc38078ad3a0b81ba1197b7c3ea96`
- Execution-scope file SHA-256:
  `043c0ab6b37f410c6dd58344df1a590333df0c5121a613e8546d5a5721481eb8`
- G3 checkpoint: `evaluation/m14-v6-g3-approval-checkpoint.json`
- G3 checkpoint file SHA-256:
  `db1d22e21c8cf4eec95c59d9364d2870047097eddf5f3df21e03f64b876f9bcf`

Any changed plan, scope, checkpoint, trial identity, mutation, or prohibition
requires a new checkpoint and approval.

## Plan-bound evidence verification

All source files retain their recorded hashes and validate offline:

| Evidence | SHA-256 |
| --- | --- |
| G1 approval | `cd247e3997eb1b35ed37fdf251c892ef7e8501ba5be7f8b693d8f1c2ef3b51ed` |
| G1 baseline evidence | `28cd5ea3d2cd7226d0526008ab75f547383e072573fc9dd53d447bdf082a68f4` |
| Restart capture | `338e88525a1154dc4a31b59e1302c7c1ddd14e9d99c832e096a1567b88711aa8` |
| Approved restart snapshot | `b110702bfd33cf2262b18168c4db299a3e9dcb2d598e75509763054cc33db174` |
| G2 initialization record | `600d18d5e15bcac31ccf1eb1c162bcbf2894cfa15e7d59cbdce05d5f38947d4a` |
| G2 live evidence | `8fa942aa1b86f9f984d1f97a61075f2df92dbfe3b85308dcc23f505456dbce82` |
| G2 PASS decision | `35c163a722e3508b1e589426dfb9c811fcb4474568413eed08b02b5ae9c1ee29` |

The G2 decision replays identically to `PASS`, with canonical evidence SHA-256
`bbea634ed5509af830667368f5ea7dd6b75d8f4e1d072cc86302100520e0aa51`.
All four Job renders reproduce the digests below. Objectives, guardrails, load
configuration, baseline, and candidate remain unchanged from the approved V6
plan.

Fresh GET-only readiness observed from `2026-11-14T12:38:41.484Z` through
`12:38:48.526Z` found the exact approved baseline Pods Ready at restart counts
`0, 0`, exact `90m/140m/109Mi/192Mi` resources and pinned image, all ten metric
families, one retained initialized HTTP 400 request/error per Pod, two healthy
application targets, healthy cAdvisor and Prometheus, a Ready pressure-free
node, stable co-tenants, no namespace Event, and no V6 Job. Local and node load
image identities remain exact.

This snapshot is not a substitute for the fresh schema-1.2 execution gate that
must PASS immediately before every trial.

## Exact four-trial sequence

Trials are sequential and never overlap:

| Order | Role | Trial / experiment | Job | Observation | CPU limit | Job-spec SHA-256 |
| ---: | --- | --- | --- | --- | ---: | --- |
| 1 | A1 | `m14v6-base-1-20261114` | `kri-load-m14v6-base-1-20261114` | `obs-m14v6-base-1-20261114` | `140m` | `6ef341ae55d6ef2773326f1b01189c4b197cce2927f4a2f4652458066d87114a` |
| 2 | A2 | `m14v6-base-2-20261114` | `kri-load-m14v6-base-2-20261114` | `obs-m14v6-base-2-20261114` | `140m` | `107ccaa4b950cfe6da365b9987157ab3d66585cd5a0be0bb8c1266da522f681f` |
| 3 | B1 | `m14v6-cand-1-20261114` | `kri-load-m14v6-cand-1-20261114` | `obs-m14v6-cand-1-20261114` | `220m` | `02fbd8c862d27a8e60d9b0eff74f74e4717b92797ee1b616893f4b2c44950839` |
| 4 | B2 | `m14v6-cand-2-20261114` | `kri-load-m14v6-cand-2-20261114` | `obs-m14v6-cand-2-20261114` | `220m` | `c7779876ff933c6af96d641a5fd2d92aa3f582b8e82167134529aeef98c35a36` |

Every Job uses mixed load, concurrency 4, 20 requests/second, duration and
observation window 120 seconds, `backoffLimit: 0`, a 180-second active
deadline, `imagePullPolicy: Never`, and exactly one owned Pod. Retries are not
authorized.

## Exact mutation scope if G3 is approved

Approval would authorize only this bounded sequence:

1. Immediately before A1, run a fresh schema-1.2 gate. On `PASS`, create only
   Job `kri-load-m14v6-base-1-20261114`. Retain its terminal schema-1.2 record
   and complete observation, then delete only that Job.
2. After the inter-trial quiet period, repeat the same gate/evidence lifecycle
   for A2 using only Job `kri-load-m14v6-base-2-20261114`.
3. Only after two valid baseline trials, apply one candidate change through the
   scoped controller: application CPU limit `140m` to `220m`. Requests, memory,
   replicas, image, Service, and every other field remain unchanged. The
   Deployment controller may manage its ReplicaSets and replace the two Pods.
4. Record rollout start/completion and collect two immutable post-rollout
   stabilization checkpoints at least 60 seconds apart, outside measurement
   windows. Both must prove the exact new candidate Pod names/UIDs remained
   Ready at zero restarts, all targets healthy, and the node Ready without
   pressure. Only a current candidate Pod rollout-phase `Warning/Unhealthy`
   readiness-probe failure may recover. Liveness, unknown-Pod,
   measurement-window, and inter-trial warnings always stop.
5. Only if a required `/work` family is absent for a new candidate Pod, send
   exactly one invalid initialization request to that Pod outside measurement
   windows. No retry or baseline request is authorized. Then require a fresh B1
   gate `PASS` before creating only Job `kri-load-m14v6-cand-1-20261114`.
6. Retain B1 terminal evidence and delete only its Job; after the quiet period,
   require another fresh gate `PASS` before creating only
   `kri-load-m14v6-cand-2-20261114`. Retain B2 evidence and delete only its Job.
7. After B2, or immediately after any post-rollout mandatory stop, apply the
   rollback changing only CPU limit `220m` to `140m`. Verify exact baseline
   resources, pinned image, readiness, targets, node health, and rollback event
   classification before declaring rollback complete.
8. Persist only the expected records, observations, gate and stabilization
   evidence, trial manifest, rollback/cleanup checks, and final read-only
   effectiveness report.

No fifth Job, overlapping trial, retry, reused V5 identity, unapproved
initialization request, image operation, or request/memory/replica/image/
Service/monitoring/namespace/co-tenant change is authorized. The application
Deployment and Service may never be deleted.

## Mandatory stops

Every prospective trial fails closed on missing or mismatched approval,
identity, restart snapshot/count, image, configuration, Job render, prior-trial
evidence, event, target, metric, freshness, or co-tenant evidence. It also stops
on an unready Pod, candidate restart above zero, node pressure, failed Job,
stuck worker, contradictory termination evidence, incomplete observation, or
any non-recoverable warning.

A stop before completing four valid trials leaves V6 inconclusive. It cannot be
repaired by retrying an operation, editing evidence, or continuing past the
stop. Any stop after candidate rollout triggers the exact rollback before
cleanup.

## Approval requested

No G3 approval artifact has been created. A valid approval must state
`approved: true`, a fresh UTC decision time and approving identity, and bind the
exact plan ID/digest, execution-scope digest, checkpoint digest, all four trial
identities, authorized mutations, mandatory rollback, and prohibitions above.
Approval does not waive any execution gate or guarantee that a trial will
start.

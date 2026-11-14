# M14 V6 execution report

M14 V6 executed the approved four-trial sequence on 2026-11-14 and stopped after
the mandatory rollback. No retry or fifth trial was created.

## Bound authorization

- Plan: `m14-kri-workload-cpu-limit-20261114-v6`
- Canonical plan SHA-256: `88fa622939bf5f0cebdc8bdcb670bf6a1d9bc38078ad3a0b81ba1197b7c3ea96`
- G3 checkpoint SHA-256: `db1d22e21c8cf4eec95c59d9364d2870047097eddf5f3df21e03f64b876f9bcf`
- G3 approval file SHA-256: `cf2aa466f51adaae7828062eeb455d88c751a230c0395eb663a1f5a44ecb2a78`

## Gate and trial outcome

| Trial | Gate | Completed requests | Timeouts | Failures | Restarts |
| --- | --- | ---: | ---: | ---: | ---: |
| A1 `m14v6-base-1-20261114` | PASS | 1542 | 3 | 0 | 0 |
| A2 `m14v6-base-2-20261114` | PASS | 1528 | 3 | 0 | 0 |
| B1 `m14v6-cand-1-20261114` | PASS | 2023 | 3 | 0 | 0 |
| B2 `m14v6-cand-2-20261114` | PASS | 2040 | 1 | 0 | 0 |

Each terminal schema-1.2 record and exact 120-second Prometheus observation was
retained before its Job was deleted. B1 and B2 observations are complete. A1
and A2 truthfully retain that the Kubernetes collector reported no related
events; those observations are degraded rather than treating missing evidence
as zero.

The candidate rollout changed only the application CPU limit from `140m` to
`220m`. Two startup `Warning/Unhealthy` readiness events were classified as
recoverable rollout warnings after the exact candidate Pods remained Ready at
zero restarts through checkpoints 105.62 seconds apart. No warning occurred in
a measurement window. Each candidate Pod received exactly one approved invalid
`/work` request because its error metric family was initially absent.

## Deterministic effectiveness result

The immutable report is `evaluation/m14-local-cpu-limit-report-v6.json`, file
SHA-256 `2273c63e937c81b28abb532dedd6e130f404581799911baff505ef870058a778`,
with canonical report SHA-256
`ca819a68bd6c9e3e57295e0d3b8bdeef92f882b8072a1fb80d7823b9aa94202b`.

Classification is `inconclusive`. The strict evaluator emitted blocking
`measurement_incomplete` issues for A1 and A2 because their observations retain
missing related-event evidence. Numerical measurements remain useful but do not
override that requirement:

- Mean throughput increased from `12.5692` to `16.5799` requests/s (`+31.91%`).
- Mean target attainment increased from `62.85%` to `82.90%` and passed.
- Mean p95 latency improved from `495.35` to `429.12` ms.
- Mean throttle ratio improved only `6.64%`, below the required `20%`.
- Throughput per CPU core regressed `6.87%`, failing the efficiency objective.
- Error, readiness, restart, latency, and memory guardrails passed.

## Rollback and cleanup

Rollback changed only the CPU limit from `220m` to `140m`. Final live evidence
confirmed generation 7 at `90m/140m/109Mi/192Mi`, the unchanged workload image
digest, 2/2 Ready replacement Pods with zero restarts, two healthy application
targets, healthy Prometheus and cAdvisor targets, a Ready pressure-free node,
and no V6 Job.

Rollback emitted two transient readiness and two transient liveness probe
warnings during startup. They are retained as a limitation: rollback is
resource-and-health verified, not event-free.

The complete ledger is `evaluation/m14-v6-g3-execution-record.json`.
Historical V5 evidence was not modified.

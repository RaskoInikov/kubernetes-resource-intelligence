# M14 V5 execution report

Plan `m14-kri-workload-cpu-limit-20261113-v5` was executed under checkpoint
SHA-256 `8e4043b56cb71739f56c8c90af79aac9847541d522cc98812b574a7b0a406435`.
Execution stopped before B1 traffic because the mandatory B1 gate found two
`Warning/Unhealthy` readiness-probe events in the candidate rollout interval.
No candidate load Job was created, B2 was not reached, and no effectiveness
comparison is valid.

## Completed evidence

- A1 passed its pretrial gate, succeeded with 1,443 completed requests, four
  timeouts, no other failure, and zero stuck workers. Its immutable observation
  contains all ten metric families; the sole quality warning is the explicit
  absence of a related Kubernetes event.
- A2 passed its pretrial gate, succeeded with 1,493 completed requests, four
  timeouts, no other failure, and zero stuck workers. Its immutable observation
  also contains all ten metric families with only the event-absence warning.
- Both baseline Jobs were deleted only after terminal records and replay-valid
  observations were retained. Their owned Pods were garbage-collected.
- The candidate rollout created exactly two Ready zero-restart Pods. Exactly one
  invalid initialization request reached each captured Pod outside any
  measurement window; Prometheus proved one HTTP 400 and one error-counter
  increment per Pod. No request was retried.
- The B1 gate classified both retained warnings as `rollout`, rather than
  `measurement_window` or `inter_trial`, and returned `STOP`. B1 and B2
  experiment/observation artifacts are absent by design.

## Rollback

The mandatory rollback restored the exact baseline resources
`90m/140m/109Mi/192Mi`, retained the Deployment and Service UIDs, converged to
two Ready zero-restart Pods, left no plan-owned Job, and showed healthy
application, cAdvisor, and Prometheus targets on a Ready pressure-free node.
Co-tenant identities and restart counts remained stable.

Rollback emitted three additional transient probe `Warning/Unhealthy` events.
Therefore resource and health restoration is verified, but event-free rollback
verification is not claimed. The authoritative execution record is
`evaluation/m14-v5-g3-execution-record.json`.

## Result

M14 acceptance remains incomplete. The gates behaved as approved: rollout
events were phase-classified, mandatory warnings stopped execution before
candidate traffic, evidence was retained without rerunning a trial, and the
rollback ran immediately. A future plan must address startup probe behavior
before another four-trial attempt; this V5 evidence must not be converted into
a successful A/B result.

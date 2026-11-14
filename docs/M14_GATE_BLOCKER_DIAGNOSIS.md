# M14 execution-gate blocker diagnosis

Date: 2026-11-13

## Conclusion

The two application restart counts were caused by lifecycle interruptions of
the single-node kind control-plane container, not by an application crash,
OOM, CPU limit, readiness failure, or M14 experiment. The missing `/work`
metrics are the expected consequence of those restarts: the application keeps
metrics only in process memory and creates route/status label series lazily.
After restart, health probes recreated `/healthz` series, but no `/work`
request recreated the five required application families.

## Restart evidence

- Both `kri-workload` containers are currently Ready and have restart count 2.
- Their latest previous states have the identical finish timestamp
  `2026-11-11T14:01:57Z`, exit code `255`, and reason `Unknown`; neither reports
  `OOMKilled`.
- At that timestamp, all long-lived workloads and Kubernetes system Pods on the
  node recorded the same `255/Unknown` termination. This includes Prometheus,
  checkout, CoreDNS, etcd, the API server, scheduler, controller manager,
  kube-proxy, and kindnet. Application-local failure cannot explain that scope.
- Docker reports kind node `kube-optimizer-control-plane` started at
  `2026-11-11T14:01:56.504002032Z`. Its preceding state finished at
  `2026-11-10T18:18:39.941115651Z`.
- The previous Prometheus container started at `2026-11-10T18:17:46Z`, then
  received SIGTERM and shut down cleanly at `18:18:29Z`. This corroborates an
  earlier node start/stop cycle contributing to cumulative restart counts.
- Both application previous-log streams are empty because the handler suppresses
  request logging. There is no application exception or OOM evidence.
- Current node status is Ready with no memory, disk, or PID pressure, and both
  application Pods have remained Ready since `2026-11-11T14:02:06Z`.

The retained Kubernetes event list is empty; event retention has expired, so it
cannot independently describe the historical node interruption. The correlated
container states and Docker lifecycle timestamps are sufficient to identify
the failure domain, but not the external reason the Docker node was stopped.

## Missing metric evidence

`HttpMetrics` stores counters and histograms in process-local dictionaries.
`observe()` creates series only after a completed request for that route/status.
The `/metrics` endpoint does not initialize absent route labels.

Live Prometheus queries over the two current application Pods found:

- all five container CPU/throttling/memory families: 2 series and 14 finite
  samples each;
- `/work` requests, errors, histogram buckets, sum, and count: zero series and
  zero samples; and
- healthy `/healthz` request and histogram series, proving scrape and
  application health rather than a Prometheus outage.

The project Prometheus retains six hours. The latest application restarts were
more than two days before diagnosis, so pre-restart `/work` series are outside
retention. No experiment or diagnostic `/work` traffic has occurred since the
restart.

## Minimal safe remediation

Do not replace or restart the healthy application Pods merely to reset their
cumulative restart counts. That would be a Kubernetes mutation, introduce a
new rollout and warning-event interval, and erase rather than explain the
historical evidence.

For a fresh M14 plan:

1. Bind the baseline preflight to the current Pod UIDs and restart counts and
   gate on **no increase** from that approved baseline. Candidate Pods created
   by the approved rollout must still begin at zero and remain at zero. This
   is enforced by the plan-bound approved restart snapshot and role-specific
   execution-gate rules.
2. After separate explicit approval, send exactly one bounded invalid `/work`
   request directly to each current baseline Pod, outside every measurement
   window. A 400 response passes through `observe()` and initializes all five
   `/work` families, including the error counter; no valid initialization
   request is additionally necessary.
3. Wait for at least two Prometheus scrape intervals, require finite series for
   every family on both exact Pod UIDs, and establish the post-initialization
   event cursor. Repeat the same approved initialization only for newly rolled
   candidate Pods.
4. Run a fresh pre-trial gate. Any restart-count increase, warning event,
   identity change, missing family, or other stop condition still stops the
   sequence.

The initialization requests alter application counter state, so they require
explicit approval even though they do not mutate Kubernetes resources. No such
request, gate change, rollout, Pod replacement, or experiment was performed
during this diagnosis.

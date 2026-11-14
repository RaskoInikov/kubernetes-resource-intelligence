# M14 gate initialization and live-verification plan

Status: **prepared and unapproved**. This plan authorizes nothing by itself.
It has not been executed. No load experiment, candidate rollout, rollback,
Kubernetes mutation, or application request is part of plan preparation.

## Purpose and boundary

This procedure initializes the five missing `/work` metric families on the two
existing baseline Pods, approves an exact per-Pod restart-count snapshot, and
verifies execution-gate schema 1.1 with fresh Kubernetes and Prometheus data.
It does not start A1 or any other load trial and cannot be reused as trial
approval.

The only state-changing operations contemplated here are exactly one bounded
invalid HTTP request to each approved baseline Pod. Those requests change only
the Pods' in-process metric counters. All Kubernetes and Prometheus operations
are read-only. Local evidence files may be created without overwriting an
existing artifact.

## Approval gates

Proceed through the gates in order. A denial, mismatch, expired identity, or
failed stop condition ends the procedure without repair or retry.

### G1: exact M14 plan approval

Prepare and validate a fresh `RecommendationEffectivenessPlan` envelope. Obtain
a positive approval containing its exact plan ID and canonical SHA-256 digest.
The plan must name the current cluster, namespace, workload, image, baseline
configuration, trial controls, stop conditions, and artifact roots.

G1 is required because the restart snapshot must be captured after plan
approval. For this procedure, G1 authorizes evidence collection only. It does
not authorize a load Job, candidate rollout, rollback, cleanup, or experiment.

### G2: exact restart snapshot and metric initialization approval

After G1, collect the current Deployment and Pod state using GET-only
Kubernetes calls. Construct an `ApprovedPodRestartSnapshot` draft with:

- schema version `1.0`, exact plan ID and digest, and a UTC capture time;
- the unique name, UID, and cumulative application-container restart count of
  each current baseline Pod; and
- no missing, inferred, or zero-filled value.

The approver must review the draft and issue a positive decision naming the
approver, UTC decision time, and this exact scope:

1. approve the listed Pod identities and counts as the baseline restart
   reference; and
2. authorize exactly one `GET /work?cpu_ms=invalid` request to each listed Pod,
   addressed directly to that Pod rather than through the Service.

The request is expected to return HTTP 400 without performing CPU or memory
work. It creates request, error, histogram bucket, histogram sum, and histogram
count series. G2 authorizes no retry: a transport error, unexpected response,
Pod identity change, or partial completion stops the procedure and requires a
new capture and approval before any further request.

The approved snapshot is invalid unless its capture follows G1 approval, its
approval follows capture, and both timestamps precede the execution-gate event
cursor. Immediately after G2 approval, record a preliminary safety cursor so
events during initialization can be audited even though the final gate cursor
is established later.

### G3: optional future experiment approval

G3 is deliberately out of scope. A passing live gate decision is evidence, not
authority to create a Job or run a trial. Any future M14 experiment requires a
separate explicit approval after this procedure is complete.

## Execution sequence after G1 and G2

### 1. Reconfirm the approved targets

Immediately before either request, repeat GET-only checks and require:

- the configured context, cluster, namespace, Deployment UID, image, baseline
  resources, replica count, Service selector, and co-tenants match G1;
- the exact G2 Pod name/UID set is present and every Pod is Ready;
- every restart count exactly equals its G2 value;
- the node is Ready without memory, disk, or PID pressure;
- Prometheus, both application targets, and cAdvisor are healthy; and
- there is no new Warning event after the G2 safety cursor.

Any mismatch is a mandatory stop. Do not replace a Pod, restart a container,
repair monitoring, or edit the approved snapshot.

### 2. Record the expected pre-initialization stop

Collect fresh schema-1.1 baseline gate evidence and evaluate it locally with
`scripts/check_m14_execution_gate.py`. The immutable decision must:

- accept the historical restart counts because they exactly match G2; and
- stop with `metric_evidence_incomplete` while any required `/work` family is
  absent.

Unexpected additional issues stop the procedure. This decision verifies the
pre-remediation fail-closed path and does not authorize initialization by
itself; G2 is the authority.

### 3. Initialize the metric families

Open a separate local port-forward to each exact approved Pod and send its one
approved invalid request. Do not use the Service, a load generator, a Job, a
loop, or a valid work request. For each request retain:

- plan ID/digest, Pod name/UID, approved restart count, UTC start/end times;
- the exact path, HTTP status, response-body digest, and transport result; and
- confirmation that no second request was attempted.

Require HTTP 400 from both Pods. If one request succeeds and the other fails,
preserve that partial result and stop; do not compensate or retry without a new
approval.

### 4. Wait for Prometheus without producing traffic

Read the active Prometheus scrape interval and wait for at least two complete
scrape intervals after the later request. The repository configuration is five
seconds, so ten seconds is the current minimum, but the live configuration is
authoritative. Waiting and querying must not invoke `/work` again.

Query all ten required families with selectors restricted to the exact Pod
names and application container where applicable:

- container CPU usage, CFS periods, CFS throttled periods, CFS throttled
  seconds, and memory working set; and
- `/work` requests, errors, duration buckets, duration sum, and duration count.

Require finite, freshly timestamped samples for both approved Pods in every
family. For the five application families, require the expected `/work` and
HTTP 400 labels where those labels exist. Stale series belonging to replaced or
unapproved Pods do not satisfy the check. Preserve raw Prometheus responses,
query parameters, UTC collection bounds, and SHA-256 digests.

### 5. Establish the event cursor and collect the live gate

After initialization is fully observed, first collect all events since the G2
safety cursor and stop on any Warning or incomplete event evidence. If that
check passes, record a fresh post-initialization gate cursor. Then collect one
baseline gate interval no older than 30 seconds. Use GET-only Kubernetes and
Prometheus calls and preserve raw responses for:

- workload identity, configuration, image, Pod readiness and restart counts;
- complete events since the cursor, node condition and co-tenant state;
- Prometheus/target health and exact per-family usable sample counts;
- resolved load-image identity and an offline-rendered load Job digest; and
- any prior-trial evidence required by the selected prospective trial.

The approved G2 restart snapshot must be embedded unchanged. The current Pod
set and counts must equal it exactly. A count increase, decrease, missing value,
or name/UID change is a mandatory stop.

Evaluate the evidence locally and persist the decision with exclusive-create
semantics. A `pass` confirms only that the observed prospective baseline gate
conditions are valid at that timestamp. A `stop` is authoritative and must not
be normalized away or followed by an experiment.

### 6. Verify mandatory-stop discrimination without changing live state

Use immutable copies of the post-initialization live evidence for local-only
negative replays. Label every replay as derived, retain the source-evidence
digest, and change exactly one field per replay:

| Replay | Single change | Required issue |
| --- | --- | --- |
| Baseline restart increase | One observed count plus one | `container_restart_increase` |
| Restart regression | One observed count minus one | `restart_count_regressed` |
| Pod replacement | One observed Pod UID changed | `baseline_pod_identity_drift` |
| Missing metric | Remove usable samples from one family | `metric_evidence_incomplete` |

These replays test deterministic classification; they are not live facts and
must never be reported as observed Kubernetes or Prometheus state. Candidate
zero-restart behavior remains covered by focused offline tests because creating
candidate Pods solely for verification would be a prohibited mutation.

### 7. Prove no Kubernetes mutation and close

Repeat the original GET-only identity projection and require unchanged
Deployment UID, generation, resourceVersion, configuration, image, Service,
Pod name/UID set, readiness, and restart counts. Require no plan-owned load Job
or Pod and no new Warning event. Stop and report any difference.

Record separately:

- raw live observations and their digests;
- the G1 approval and G2 approved restart snapshot;
- the two HTTP initialization results;
- pre- and post-initialization gate decisions;
- clearly marked derived negative replays; and
- the final no-Kubernetes-mutation comparison.

## Mandatory stop conditions

Stop without repair, retry, trial, or resource mutation on any of the
following:

- missing, denied, mismatched, or incorrectly ordered G1/G2 approval;
- target, Deployment, image, configuration, Service, co-tenant, load-image, or
  offline Job-render drift;
- Pod unready, identity change, unknown restart count, restart increase, or
  restart-count regression;
- node pressure, unhealthy monitoring target, incomplete event evidence, or a
  post-cursor Warning event;
- an initialization request with unexpected status, transport ambiguity,
  changed target identity, or need for a retry;
- absent, stale, non-finite, mislabeled, or wrong-Pod metric evidence; or
- stale gate collection, invalid prior-trial evidence, or any gate decision
  other than the expected result for that stage.

## Success criteria

This procedure is complete only when all of the following are retained:

1. exact positive G1 and G2 approvals with valid timestamp ordering;
2. unchanged approved baseline Pod identities and restart counts;
3. exactly two approved HTTP 400 initialization requests, one per Pod;
4. fresh finite evidence for all ten required families on both exact Pods;
5. an expected pre-initialization stop and a post-initialization live `pass`;
6. all four local-only negative replays producing their required stop issue;
7. a final read-only comparison proving no Kubernetes resource mutation; and
8. no load Job, load request, candidate rollout, rollback, or experiment.

A failure remains evidence. It must not be converted to success by editing a
captured artifact, substituting a stale series, replacing a missing value with
zero, or rerunning an unapproved operation.

# M14 V5 G2 initialization and live-gate verification

Date: 2026-11-13

Status: **G2 completed with one retained response-body evidence limitation;
G3 is not authorized**. No load experiment or Kubernetes resource mutation was
performed.

## Approval and initialization

The approval binds plan `m14-kri-workload-cpu-limit-20261113-v5`, canonical
plan SHA-256
`e7a49222afa3e2fa2c43d91aade273cf20e914818f4239ba9b2a7c31c9df13d1`,
and restart-capture SHA-256
`9c5db97cf4b037988eaa07e903dbaafb0d05e6460b35aae6a7abdb5de5e7ada1`.
The approved restart snapshot file SHA-256 is
`0d1afab768f30d9feabda8ca99a859b21c79b3aa725219af51a064278f6c67d5`.

Immediately before initialization, both exact Pods remained Ready on their
approved UIDs and restart count 2. The pre-initialization schema-1.1 gate
stopped solely on `metric_evidence_incomplete`; historical restart counts
matched and produced no restart issue.

Exactly one `GET /work?cpu_ms=invalid` request was sent through the Kubernetes
Pod proxy to each approved Pod. Prometheus retained exactly one `/work`
`status_code="400"` request on each Pod and all five application families. No
retry or valid work request was sent.

The Pod proxy returned Kubernetes's generic `BadRequest` text rather than the
application response body. Consequently, the HTTP 400 classification and exact
per-Pod counter evidence are retained, but a response-body digest is
unavailable. This is reported rather than repaired because G2 prohibited
retries.

The initialization record SHA-256 is
`a2ccbc712b991cafc169d94f69052b075bb9d617c928bd99f7ebe635b136a263`.

## Live gate result

The first post-initialization collection took 35 seconds because of the access
approval broker and was discarded as too old for the 30-second gate limit. A
GET-only replacement collection completed from `2026-11-13T10:46:09Z` through
`10:46:18Z` with event cursor `10:44:51Z`.

The authoritative live schema-1.1 result is **`pass`**, with no issues:

- exact Deployment UID, generation, resourceVersion, image, baseline resources,
  and 2/2 readiness;
- exact approved Pod name/UID pairs and unchanged restart counts `2, 2`;
- Ready node without memory, disk, or PID pressure;
- two healthy application targets, healthy cAdvisor and Prometheus targets;
- all five container families with two finite current series each;
- `/work` requests, errors, sum, and count with two finite current series each,
  and 22 duration-bucket series across the two Pods; and
- complete empty event evidence after the cursor and no plan-owned load Job.

The post-initialization evidence canonical SHA-256 is
`7397135f9acd2e01f0d116efc48279ae51a2a68f6455ef9e8afc4b32b33a74bc`.
The evidence file SHA-256 is
`e48174ceb5965a80e5b927bd1b167dd891a14608c58a61f481cb56a7fb5e0935`;
the immutable decision file SHA-256 is
`fe372b11d4911f6b8e1ecc61777968b82c6d9c416c2c001168b89c4142108b17`.

A pass verifies only the observed prospective baseline gate at that timestamp.
It does not authorize A1, a load Job, G3, or any experiment.

## Mandatory-stop replays

Four local-only replays copied the live evidence and changed one field each:

| Derived change | Required and observed issue |
| --- | --- |
| Restart count `2` to `3` | `container_restart_increase` |
| Restart count `2` to `1` | `restart_count_regressed` |
| Approved Pod UID replaced | `baseline_pod_identity_drift` |
| One required metric family made unusable | `metric_evidence_incomplete` |

Every replay returned `stop` with only its intended issue. These are derived
gate-path checks, not observed live conditions. The replay artifact SHA-256 is
`f2856bdfd8d7a5ab23f86d1c68c5a6b7fe415c1495f2b7c789905876e1ff2107`.

## Final no-mutation comparison

At `2026-11-13T10:47:44Z`, final GET-only checks found the unchanged Deployment
UID, resourceVersion `1402782`, generation 3, baseline resources, Service UID
and resourceVersion, Pod name/UID/resourceVersion pairs, readiness, and restart
counts. No plan-owned Job or retained event existed. Prometheus still reported
exactly one HTTP 400 initialization request per exact Pod.

No Deployment, Pod, Service, Job, monitoring object, or other Kubernetes
resource was created, patched, restarted, scaled, deleted, or otherwise
mutated. The only intentional state change was the two G2-approved in-process
metric observations.

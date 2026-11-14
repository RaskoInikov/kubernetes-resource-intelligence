# M14 V6 G1 read-only preflight

Date: 2026-11-14

Status: **G1 complete; stopped before G2 and G3**. The approved scope permitted
GET-only Kubernetes and Prometheus collection plus restart-count capture. No
application request, metric initialization, load Job, experiment, Kubernetes
mutation, rollout, rollback, cleanup, G2 action, or G3 action occurred.

## Approval and artifact identity

| Artifact | SHA-256 |
| --- | --- |
| Canonical plan | `88fa622939bf5f0cebdc8bdcb670bf6a1d9bc38078ad3a0b81ba1197b7c3ea96` |
| Execution-scope file | `043c0ab6b37f410c6dd58344df1a590333df0c5121a613e8546d5a5721481eb8` |
| G1 approval file | `cd247e3997eb1b35ed37fdf251c892ef7e8501ba5be7f8b693d8f1c2ef3b51ed` |
| Restart capture file | `338e88525a1154dc4a31b59e1302c7c1ddd14e9d99c832e096a1567b88711aa8` |
| Baseline evidence file | `28cd5ea3d2cd7226d0526008ab75f547383e072573fc9dd53d447bdf082a68f4` |

The plan envelope and G1 approval validate against their contracts. The
approval is retained at `evaluation/m14-local-cpu-limit-approval-v6.json`.
Normalized observations are retained at
`evaluation/m14-v6-g1-baseline-evidence.json`; the exact restart capture is
`evaluation/m14-local-cpu-limit-restart-capture-v6.json`.

## Baseline result

The collection window was `2026-11-14T11:22:02Z` through
`2026-11-14T11:23:26Z` on context `kind-kube-optimizer`.

Deployment `payments/kri-workload` retained UID
`3360fb27-d522-4b1d-9774-aa9e359e301a`, generation/observed generation `5/5`,
resourceVersion `1533611`, 2/2 Ready replicas, and exact baseline resources
`90m/140m/109Mi/192Mi`. Both Pods resolved to the pinned application image
digest.

| Pod | UID | ResourceVersion | Ready | Restarts |
| --- | --- | --- | --- | ---: |
| `kri-workload-698f67d7f6-9wrhk` | `0dcd7f27-75d8-4dd0-a9dd-689e4c22a739` | `1533498` | true | 0 |
| `kri-workload-698f67d7f6-ktwpv` | `e404ad36-24fc-4d84-b792-e8cbaa30bb52` | `1533546` | true | 0 |

The restart artifact is deliberately `awaiting_g2_approval`. It is not an
`ApprovedPodRestartSnapshot`, contains no approval fields, and cannot satisfy a
baseline execution gate until a separate approval binds its exact file digest.

## Health and monitoring result

- The node was Ready without memory, disk, or PID pressure.
- The complete namespace Event GET returned no retained Event.
- No V6 Job existed; eight unrelated historical `checkout-*` Jobs remained.
- The application Service selector and port remained exact.
- Prometheus was 1/1 Ready in `kri-monitoring`; both application targets,
  cAdvisor, and Prometheus were `up` without scrape errors.
- All five container families returned two exact application-container series.
- Request count, duration bucket, duration sum, and duration count were present
  for both Pods.
- `kri_http_request_errors_total` returned no current series.

Missing error evidence is not interpreted as zero. It remains a mandatory gate
blocker and means conditional G2 metric initialization is required before a
live gate can pass.

## Stop and next approval boundary

Execution stopped before G2 and G3 as requested. A future G2 approval must bind
restart-capture SHA-256
`338e88525a1154dc4a31b59e1302c7c1ddd14e9d99c832e096a1567b88711aa8` and
explicitly authorize both formal restart-snapshot approval and exactly one
invalid `/work` initialization request per captured Pod. Without that approval,
no request or further action is authorized.

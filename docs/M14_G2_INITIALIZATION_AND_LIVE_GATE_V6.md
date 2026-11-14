# M14 V6 G2 initialization and live gate

Date: 2026-11-14

Status: **G2 complete; schema-1.2 gate PASS; stopped before G3**. No load
experiment, load Job, candidate rollout, rollback, cleanup, or Kubernetes
resource mutation occurred.

## Bound identity and artifacts

G2 was explicitly approved for plan
`m14-kri-workload-cpu-limit-20261114-v6`, canonical SHA-256
`88fa622939bf5f0cebdc8bdcb670bf6a1d9bc38078ad3a0b81ba1197b7c3ea96`,
using restart capture SHA-256
`338e88525a1154dc4a31b59e1302c7c1ddd14e9d99c832e096a1567b88711aa8`.

| Artifact | SHA-256 |
| --- | --- |
| Approved restart snapshot | `b110702bfd33cf2262b18168c4db299a3e9dcb2d598e75509763054cc33db174` |
| Initialization record | `600d18d5e15bcac31ccf1eb1c162bcbf2894cfa15e7d59cbdce05d5f38947d4a` |
| Live gate evidence file | `8fa942aa1b86f9f984d1f97a61075f2df92dbfe3b85308dcc23f505456dbce82` |
| Live gate canonical evidence | `bbea634ed5509af830667368f5ea7dd6b75d8f4e1d072cc86302100520e0aa51` |
| Live gate decision | `35c163a722e3508b1e589426dfb9c811fcb4474568413eed08b02b5ae9c1ee29` |

The restart snapshot validates as `ApprovedPodRestartSnapshot` and contains the
exact two G1 Pod names, UIDs, and zero restart counts.

## Initialization result

Immediately before initialization, a GET-only precheck found the exact captured
Pods Ready at restart count zero, exact baseline resources and pinned image,
no Event, no V6 Job, and no `kri_http_request_errors_total` series.

At `2026-11-14T11:58:08Z`, exactly one invalid
`GET /work?cpu_ms=invalid` was sent through the Kubernetes Pod proxy to each
captured Pod. Both proxy calls exited 1 with the API server's upstream
`BadRequest` classification. No retry was made.

Prometheus subsequently proved exactly one `status_code="400"`, `route="/work"`
request and error for each exact Pod. The proxy suppressed both application
response bodies, so response-body hashes are unavailable; this limitation is
recorded rather than inferred away.

## Live schema-1.2 gate

The final evidence interval was `2026-11-14T12:00:21.103Z` through
`12:00:49.072Z`, below the 30-second freshness limit. The gate verified:

- exact approved baseline Pod identities and unchanged restart counts `0, 0`;
- 2/2 Ready replicas and exact `90m/140m/109Mi/192Mi` resources;
- pinned application and load-image identities and exact A1 Job-render digest;
- Ready pressure-free node, stable co-tenants, no Event, and no V6 Job;
- two healthy application targets plus healthy cAdvisor and Prometheus; and
- finite current samples for all ten required metric families, including two
  `kri_http_request_errors_total` series.

The deterministic result was `PASS`, with no issue, scoped event, or recovered
warning. This decision proves readiness at the recorded instant only. It is not
G3 approval and cannot authorize A1.

## Stop boundary

Execution stopped before G3 as requested. Any experiment requires a separate
G3 checkpoint and explicit approval binding the V6 plan, execution scope,
restart snapshot, initialization record, fresh readiness evidence, and the
exact four-trial mutation scope. A fresh gate remains mandatory immediately
before every approved trial.

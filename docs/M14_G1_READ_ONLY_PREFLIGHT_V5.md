# M14 V5 G1 read-only preflight

Date: 2026-11-13

Status: **G1 approved for GET-only evidence collection at
`2026-11-13T09:47:28Z`**. The post-approval restart capture is awaiting separate
G2 approval. No approved restart snapshot, application request, load
experiment, or Kubernetes mutation was created or performed.

## Exact plan identity

| Field | Value |
| --- | --- |
| Plan ID | `m14-kri-workload-cpu-limit-20261113-v5` |
| Canonical plan SHA-256 | `e7a49222afa3e2fa2c43d91aade273cf20e914818f4239ba9b2a7c31c9df13d1` |
| Envelope | `evaluation/m14-local-cpu-limit-plan-v5.json` |
| Envelope file SHA-256 | `4bc76c42b7614cc33a8f455358c0e8e5975594b2cea221ac117525bbb0b09086` |
| Created at | `2026-11-13T09:34:01Z` |
| Policy / plan schema | `1.0` / `1.0` |

The envelope validates as `EffectivenessPlanEnvelope`; recomputing the
canonical digest from the validated plan produced the exact embedded digest.
No V5 approval, trial manifest, experiment record, or observation artifact
existed at validation time.

G1 approval scope is deliberately narrower than the plan's possible future
experiment. It authorizes only GET-only evidence collection needed to recapture
and prepare G2. It does not authorize an invalid `/work` request, any other
application traffic, a load Job, a candidate rollout, rollback, cleanup, or any
Kubernetes mutation. Those operations require later, separate approval.

## Read-only live result

The current context is `kind-kube-optimizer`; the target is Deployment
`payments/kri-workload`.

| Check | Observed result |
| --- | --- |
| Deployment | UID `3360fb27-d522-4b1d-9774-aa9e359e301a`, generation/observed generation `3/3`, resourceVersion `1402782` |
| Baseline | 2 desired and 2 Ready; CPU `90m/140m`; memory `109Mi/192Mi` |
| Image | `docker.io/library/import-2026-10-31@sha256:ad6d70e96f19ec8472b41f2e135139da33c36fb1f22a83d23ce019f682807d91` |
| Service | UID `eeb2f7fd-f6a2-4aea-93c4-4c2fc9cbe6b7`; selector `app.kubernetes.io/name=kri-workload` |
| Node | Ready; MemoryPressure, DiskPressure, and PIDPressure all false |
| Events | Complete namespace GET returned no retained event |
| M14 load Jobs | None; only unrelated retained `checkout-*` Jobs exist |
| Prometheus | Deployment 1/1; Pod Ready; two application, one cAdvisor, and one Prometheus target all `up` with no scrape error |
| Container metrics | All five required families returned two current series |
| `/work` metrics | All five required families returned no series |
| Load image | Local ID `sha256:7a608b497c785452d65fbf9ebd06183d4da29cf6237120fd56de57b489a4733b`; node runtime digest `docker.io/library/import-2026-11-09@sha256:3980b56b915b631157ca6bf8df8ae6c77f503fc77eb7881c25ef402e3325eba8` |

The absent `/work` families are the known G2 initialization prerequisite. They
do not invalidate preparation of G1, but they remain a mandatory execution-gate
stop until separately approved initialization is completed and scraped.

Prometheus was queried only through GET-only Kubernetes service-proxy calls.
No request was sent to `/work`; the target page confirms Prometheus's normal
five-second `/metrics` scrapes only.

## Provisional baseline restart observation

The exact GET-only observation window was
`2026-11-13T09:35:15Z`–`2026-11-13T09:35:19Z`.

| Pod | UID | ResourceVersion | Ready | Application restart count |
| --- | --- | --- | --- | ---: |
| `kri-workload-698f67d7f6-pnf4q` | `152cb7ca-c6f2-4e4f-aa8c-deaf7a191489` | `1467640` | true | 2 |
| `kri-workload-698f67d7f6-q5w9c` | `45d0705c-a4d8-4b1d-8280-1ff49c145d93` | `1467641` | true | 2 |

Both containers resolved to the exact planned target image. This observation is
presented for G1 review, but it is intentionally **not** an
`ApprovedPodRestartSnapshot`: schema 1.1 requires the formal snapshot capture
to follow plan approval. If G1 is approved, G2 must begin with a new GET-only
capture. The current names, UIDs, and counts may not be copied forward without
that recapture, and any difference is a stop.

## Approval requested

The requested G1 approval must bind exactly:

- plan ID `m14-kri-workload-cpu-limit-20261113-v5`;
- canonical plan SHA-256
  `e7a49222afa3e2fa2c43d91aade273cf20e914818f4239ba9b2a7c31c9df13d1`;
- `approved: true`, a fresh UTC decision timestamp, and the approving identity;
  and
- scope: “G1 only: authorize GET-only evidence collection to recapture and
  prepare the G2 baseline restart snapshot. No application traffic, experiment,
  Kubernetes mutation, rollout, rollback, cleanup, or load Job is authorized.”

The exact G1 approval is retained in
`evaluation/m14-local-cpu-limit-approval-v5.json`. Its file SHA-256 is
`c190ba4853e39a79de519d3646991684a8a2ce9058b0b0e140b3fad512875984`.

## Post-approval G2 capture

A new GET-only capture was taken from `2026-11-13T09:47:53Z` through
`2026-11-13T09:48:01Z` and retained in
`evaluation/m14-local-cpu-limit-restart-capture-v5.json` (SHA-256
`9c5db97cf4b037988eaa07e903dbaafb0d05e6460b35aae6a7abdb5de5e7ada1`).
It found the same exact Pod names, UIDs, readiness, image identity, and restart
count 2 shown above. The Deployment remained generation 3, resourceVersion
`1402782`, 2/2 Ready, and at the exact baseline resources.

The capture is marked `awaiting_g2_approval`. It is not an
`ApprovedPodRestartSnapshot` and contains no fabricated approval fields. G2
must explicitly approve this exact capture before a contract-valid restart
snapshot or either initialization request may be created.

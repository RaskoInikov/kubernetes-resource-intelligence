# M17 G1 read-only result V1

Executed: 2026-11-19  
Status: **STOP — FastAPI health endpoint unavailable; G2 not authorized**  
Plan ID: `m17-real-service-acceptance-20261119-v1`  
Plan SHA-256:
`8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d`

## Approval and evidence identity

The user explicitly approved G1 only. The contained schema-1.0 approval has
file SHA-256
`6a28b6354bc9ebaf4278f40b4cde842601492a4add10c2988f61948d333f53f4`.

The runner executed exactly once and persisted the create-only evidence at:

```text
.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/evidence/g1.json
```

| Evidence identity | SHA-256 |
| --- | --- |
| Canonical `RealAcceptanceGateEvidence` | `955a798261e23b16e9481586f32550ea61eecc00b88aeeed48fcecfb8265b137` |
| Evidence-envelope file bytes | `9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b` |

The digest envelope reloads successfully through the strict evidence store.
Its UTC interval is `2026-11-19T12:07:39.178589Z` through
`2026-11-19T12:07:39.247536Z`.

## Result

Local frozen-evidence validation completed, after which the first live action,
`GET http://127.0.0.1:8000/healthz`, failed closed with:

```text
URLError: <urlopen error [Errno 111] Connection refused>
```

The evidence status is `stopped`. `frozen_evidence_valid` is true; every live
readiness/baseline check is false. The backend exception occurred before a
complete action result was returned, so the bundle correctly contains no
completed action sequence or live observations.

No Kubernetes baseline exists: no Kubernetes, Prometheus, Qdrant, or Ollama
call was reached. No Pod identity or restart value was observed. Missing
baseline data is not interpreted as healthy or as zero.

## Boundary confirmation

- No repair, retry, API start, application request, inference, or experiment
  was attempted.
- No Kubernetes command or mutation occurred.
- No G2/G3 evidence or isolated operation-state directory exists.
- The contained root has only `approvals/g1.json` and `evidence/g1.json`.
- The stopped evidence is immutable and cannot authorize G2.

The existing plan cannot continue. Starting or repairing FastAPI was not in G1
scope, and the create-only G1 identity cannot be rerun in place. Any future
attempt requires a new versioned plan/checkpoint and fresh approval; it must not
overwrite or relabel this STOP evidence.

# M17 V2 P1/G1 result

Executed: 2026-11-24  
Status: **P1 PASS; G1 STOP — HTTP 503; G2/G3 not authorized**  
Plan ID: `m17-real-service-acceptance-20261119-v2`  
Plan SHA-256:
`58134428bac8a17b11cf189ab61d9944377ca178902b12372cb2c7fb38557a57`

## Approval identity

The user explicitly approved only P1 and G1 with the frozen literal scope:

```text
P1: start exactly one repository-root .venv/bin/kri-api process on 127.0.0.1:8000; execute G1 once; stop only the owned process; stop before G2 or G3.
```

The create-only schema-1.0 approval is retained at:

```text
.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v2/approvals/g1.json
```

Its file SHA-256 is
`deae81b8789c9e761df5aa23fda9128271a3a91f9a4852c29d108037dcb51019`.
Both resulting records bind that exact approval identity and the exact plan
identity above.

## P1 result

P1 started exactly one process with argument vector `.venv/bin/kri-api` from
the repository root. The process had PID `167490` and process-start ticks
`7701874`. P1 verified that the loopback port-8000 listener belonged to that
process.

After the single G1 invocation returned, P1 revalidated the owned process,
stopped it, verified its exit, and verified that port 8000 had no remaining
listener. The create-only startup record reports `status: passed`,
`listener_verified: true`, `cleanup_verified: true`, and no stop reasons.

| P1 identity | SHA-256 |
| --- | --- |
| Canonical `P1StartupRecord` | `da56e8fb533ead383a2289ae964c095866264012673665bfe8947a6f25c6f8f3` |
| Startup-record file bytes | `f0376f708162f2c47809df03acb51a26eed1fbbfade1f406219ddf1cc07a20b6` |

The recorded UTC interval is `2026-11-24T10:33:52.484233Z` through
`2026-11-24T10:33:54.550290Z`.

## G1 result

The runner invoked G1 exactly once. Frozen evidence validated, after which an
HTTP request in the fixed API health/readiness portion returned:

```text
HTTPError: HTTP Error 503: Service Unavailable
```

The retained evidence does not preserve a partial completed-action sequence
when the backend raises, so it does not identify which exact endpoint or
dependency produced the 503. No inference may be made from the empty action
and observation collections that later checks ran or passed.

The evidence status is `stopped`. `frozen_evidence_valid` is true. The other
false check values are fail-closed defaults after the exception; they are not
measurements proving workload failure, identity drift, active load Jobs, or
secret exposure.

| G1 identity | SHA-256 |
| --- | --- |
| Canonical `RealAcceptanceGateEvidence` | `c0f24e991e85556627ee1653085d1f55c174e211662cc2b86d3dedc52093ffb1` |
| Evidence-envelope file bytes | `90c959f5de880307b8f9c3b7ab6bcc6a89b0a53ca64d8b53ab90b9b8994e10ea` |

The recorded UTC interval is `2026-11-24T10:33:52.481202Z` through
`2026-11-24T10:33:54.556910Z`.

## Boundary confirmation

- There was no retry, repair, alternate startup, or second G1 invocation.
- No G2 or G3 action or evidence exists, and no final report was created.
- No acceptance workload, inference, experiment, or Kubernetes mutation was
  authorized or run.
- The P1-owned process is stopped and port 8000 has no listener.
- The V1 plan, approval, G1 STOP evidence, and result document remain
  byte-identical to their frozen V2 input identities.
- The V2 contained root has only the approval, P1 startup record, and G1 STOP
  evidence required by this execution.

The G1 STOP cannot authorize G2. Plan V2 cannot be retried or repaired in
place; any future live attempt requires a new versioned plan and fresh
approval while preserving this result.

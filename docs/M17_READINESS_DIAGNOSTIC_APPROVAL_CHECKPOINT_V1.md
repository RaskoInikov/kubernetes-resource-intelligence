# M17 readiness diagnostic D1 approval checkpoint V1

Prepared: 2026-11-24  
Status: **READY FOR EXPLICIT D1 APPROVAL — not approved or executed**

This checkpoint binds one prospective diagnostic to the frozen
`M17_READINESS_DIAGNOSTIC_PROCEDURE_V1.md` and its implemented runner. Its
preparation used local filesystem, process-table, and port-table reads only.
No FastAPI process was started, no HTTP request or external dependency access
occurred, no acceptance gate ran, and no approval or diagnostic evidence file
was created.

## Bound identities

| Identity | Exact value |
| --- | --- |
| Diagnostic ID | `m17-readiness-diagnostic-20261124-v1` |
| Prospective approval ID | `m17-readiness-diagnostic-20261124-v1-approval` |
| Approval schema | `ReadinessDiagnosticApproval` `1.0` |
| Evidence/envelope schema | `ReadinessDiagnosticEvidence` / `ReadinessDiagnosticEnvelope` `1.0` |
| Frozen procedure SHA-256 | `c8371e7a2f6dc2cb00065e9d2e3eed2a817f83c9fdb85561ae9b38b8894c3a74` |
| Contract implementation SHA-256 | `61a0805000f096cf8f6f1c3b96c901742b4c1ad9b6034ddec1dba9246d8fd818` |
| Live runner SHA-256 | `e696a4a1a0c181eb8d6d8dccc0acb38d9df7d9b4a30007b4f2c4df3805998fbf` |
| Approval path | `.kri-state/diagnostics/m17-readiness-diagnostic-20261124-v1/approval.json` |
| Evidence path | `.kri-state/diagnostics/m17-readiness-diagnostic-20261124-v1/evidence.json` |

The prospective approval contract was validated in memory with the exact
diagnostic ID, procedure digest, and literal scope below. The contained root is
absent. After an exact approval, the approval record must be created once at
the declared path with the actual approver and approval-receipt timestamp. Its
file SHA-256 becomes the evidence field `approval_sha256`. The runner then
creates at most one evidence envelope at the declared evidence path. The
envelope contains the canonical `evidence_sha256`; no evidence digest can be
truthfully predeclared before the bounded live capture.

## Validated local preconditions

The runner's local D0 preflight and frozen-input validation passed on
2026-11-24:

- `results/`, `evaluation/`, and `.kri-state/` are nonsymlink directories;
- repository-root `.venv/bin/kri-api` is executable and its shebang resolves
  inside the repository `.venv`;
- no port-8000 listener or matching `.venv/bin/kri-api` process exists;
- the operation store contains no nonterminal operation;
- the diagnostic root and its prospective approval/evidence files do not
  exist; and
- the procedure and every pinned V1/V2 retained input match their required
  SHA-256 identities.

These checks are point-in-time only. The runner revalidates all local
preconditions immediately before startup and revalidates every frozen input
again after capture and cleanup. Drift stops fail-closed.

## Exact D1 live scope

The approval contract accepts only this literal scope:

> D1: start exactly one repository-root .venv/bin/kri-api process on 127.0.0.1:8000; issue exactly one GET /healthz and one GET /readyz; persist bounded redacted six-check evidence; stop only the owned process; stop without acceptance, retry, repair, or dependency mutation.

If approved, the only live execution command is:

```text
.venv/bin/python scripts/run_m17_readiness_diagnostic.py --approval .kri-state/diagnostics/m17-readiness-diagnostic-20261124-v1/approval.json
```

The runner may start exactly `(.venv/bin/kri-api)` in the repository root and
bind only loopback `127.0.0.1:8000`. It then permits, in order:

1. exactly one `GET http://127.0.0.1:8000/healthz`, requiring HTTP 200 and the
   schema-1.0 health contract; and
2. exactly one `GET http://127.0.0.1:8000/readyz`, accepting only HTTP 200 or
   503 and requiring the schema-1.0 readiness contract with exactly one each
   of `kubernetes`, `prometheus`, `qdrant`, `ollama_model`, `artifact_stores`,
   and `knowledge_index`.

Redirects are disabled, each response is capped at 64 KiB, messages are
redacted and capped at 500 characters, and the complete evidence file is
capped at 256 KiB. A valid 503 capture is a completed diagnostic that
identifies current `not_ready` checks; it is not acceptance success.

## Cleanup and fail-closed guarantees

- Existing port-8000 ownership or a matching process blocks startup.
- After startup, PID, process start ticks, and the exclusive port-8000 listener
  bind cleanup authority to the process created by this run.
- Cleanup is attempted in `finally` after PASS or STOP, including partial
  startup and malformed/failed HTTP capture.
- The runner signals only the process whose PID/start identity it owns and
  verifies that the owned process and listener are gone.
- Completed evidence requires verified listener ownership, both exact requests,
  the exact six-check response, and verified cleanup. Any partial request,
  malformed response, identity drift, protected-file drift, or cleanup
  uncertainty stops fail-closed.
- Evidence storage is digest-validating, create-only, symlink-contained, and
  separate from V1/V2 acceptance state. No overwrite or retry in this
  diagnostic ID is permitted.

The scope excludes all acceptance G1/G2/G3 execution, workload or experiment
traffic, inference, Kubernetes mutation, mutation headers, port forwarding,
container startup, dependency repair, retry, and modification of historical
evidence. Any remediation, D2 clarification, or new acceptance attempt needs a
separate approval.

## Preserved historical identities

The following frozen inputs were rehashed successfully:

- V1 G1 evidence: `9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b`;
- V2 G1 approval: `deae81b8789c9e761df5aa23fda9128271a3a91f9a4852c29d108037dcb51019`;
- V2 P1 startup: `f0376f708162f2c47809df03acb51a26eed1fbbfade1f406219ddf1cc07a20b6`;
- V2 G1 evidence: `90c959f5de880307b8f9c3b7ab6bcc6a89b0a53ca64d8b53ab90b9b8994e10ea`;
- V1 result document: `41d07f2fa1b1ab7ef953dee21b069fbf0303c556b31806a2d8f491e6369553ee`;
  and
- V2 result document: `99297936213964b9c54d85e3ee7f2543ce89464d6926bb0bbf744e1172801fb5`.

## Exact approval sentence

> I approve D1 for diagnostic m17-readiness-diagnostic-20261124-v1 under procedure SHA-256 c8371e7a2f6dc2cb00065e9d2e3eed2a817f83c9fdb85561ae9b38b8894c3a74 with scope: D1: start exactly one repository-root .venv/bin/kri-api process on 127.0.0.1:8000; issue exactly one GET /healthz and one GET /readyz; persist bounded redacted six-check evidence; stop only the owned process; stop without acceptance, retry, repair, or dependency mutation.

Without that exact approval, D1 remains unauthorized and unexecuted.

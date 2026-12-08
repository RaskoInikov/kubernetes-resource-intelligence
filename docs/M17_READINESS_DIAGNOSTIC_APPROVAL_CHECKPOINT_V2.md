# M17 readiness diagnostic D1 approval checkpoint V2

Prepared: 2026-11-24  
Status: **READY FOR EXPLICIT D1 APPROVAL — not approved or executed**

This checkpoint binds one fresh diagnostic ID to the unchanged frozen
`M17_READINESS_DIAGNOSTIC_PROCEDURE_V1.md` and the corrected direct-script
runner. Preparation used local filesystem, process-table, and port-table reads
plus offline CLI parsing only. No approval file was created, no FastAPI process
was started, no HTTP request or external dependency access occurred, and no
diagnostic or acceptance gate ran.

## Bound identities

| Identity | Exact value |
| --- | --- |
| Diagnostic ID | `m17-readiness-diagnostic-20261124-v2` |
| Prospective approval ID | `m17-readiness-diagnostic-20261124-v2-approval` |
| Approval schema | `ReadinessDiagnosticApproval` `1.0` |
| Evidence/envelope schema | `ReadinessDiagnosticEvidence` / `ReadinessDiagnosticEnvelope` `1.0` |
| Frozen procedure SHA-256 | `c8371e7a2f6dc2cb00065e9d2e3eed2a817f83c9fdb85561ae9b38b8894c3a74` |
| Contract implementation SHA-256 | `61a0805000f096cf8f6f1c3b96c901742b4c1ad9b6034ddec1dba9246d8fd818` |
| Corrected live runner SHA-256 | `d27af589b165567d38187bf9f60954609fc174c411a7561d44feed5b245e9613` |
| Direct-script regression SHA-256 | `503e4ecfd6198b411c28119841f75484b5a6197de96fcb860c88c6c341f2333b` |
| Approval path | `.kri-state/diagnostics/m17-readiness-diagnostic-20261124-v2/approval.json` |
| Evidence path | `.kri-state/diagnostics/m17-readiness-diagnostic-20261124-v2/evidence.json` |

The prospective approval contract validates in memory with the exact ID,
procedure digest, and literal scope below. The contained root is absent. After
exact approval, the approval record must be created once at the declared path
with the actual receipt timestamp. Its file SHA-256 becomes the evidence field
`approval_sha256`. The runner may then create at most one evidence envelope at
the declared evidence path; its canonical `evidence_sha256` cannot be declared
before capture.

## Offline validation

The corrected repository-root invocation successfully parsed its CLI without
`PYTHONPATH` configuration:

```text
.venv/bin/python scripts/run_m17_readiness_diagnostic.py --help
```

It reported the required `--approval APPROVAL` argument and exited without
constructing a backend. The subprocess regression also removes `PYTHONPATH`,
uses the documented script and approval argument with an absent approval file,
and proves fail-closed approval loading replaces the original
`ModuleNotFoundError`; this cannot start the service or diagnostic.

The runner's D0 preflight and frozen-input validation passed:

- `results/`, `evaluation/`, and `.kri-state/` are nonsymlink directories;
- `.venv/bin/kri-api` is executable with an interpreter inside the repository
  `.venv`;
- port 8000 has no listener and no matching FastAPI process exists;
- the operation store has no nonterminal operation;
- the fresh diagnostic root, approval path, and evidence path do not exist;
  and
- the frozen procedure and every pinned historical input have their required
  SHA-256 identities.

These are point-in-time checks. The runner repeats D0 immediately before
startup and audits the frozen inputs both before execution and after capture
and cleanup. Any drift stops fail-closed.

## Exact D1 live scope

The approval contract accepts only this literal scope:

> D1: start exactly one repository-root .venv/bin/kri-api process on 127.0.0.1:8000; issue exactly one GET /healthz and one GET /readyz; persist bounded redacted six-check evidence; stop only the owned process; stop without acceptance, retry, repair, or dependency mutation.

If separately approved, the only live command is:

```text
.venv/bin/python scripts/run_m17_readiness_diagnostic.py --approval .kri-state/diagnostics/m17-readiness-diagnostic-20261124-v2/approval.json
```

The runner may start exactly one repository-root `.venv/bin/kri-api` process
on loopback port 8000. It may then issue, in order, exactly one GET of
`/healthz` and exactly one GET of `/readyz`. `/healthz` must be HTTP 200 and
schema 1.0. `/readyz` may be only HTTP 200 or 503 and must contain exactly one
each of `kubernetes`, `prometheus`, `qdrant`, `ollama_model`,
`artifact_stores`, and `knowledge_index` under schema 1.0.

Redirects are disabled. Each response is capped at 64 KiB; persisted messages
are redacted and capped at 500 characters; the evidence file is capped at
256 KiB. A contract-valid 503 is diagnostic completion identifying current
`not_ready` checks, not acceptance success.

## Process ownership and cleanup

- A pre-existing port-8000 listener or matching process blocks startup.
- The created PID, process start ticks, and exclusive port-8000 listener bind
  cleanup authority to exactly the process started by this run.
- Cleanup runs in `finally` after completed or stopped capture, including
  partial startup and failed or malformed HTTP responses.
- Only the process with the matching PID/start identity may be signaled, and
  the runner verifies that the process and listener are gone.
- Completed evidence requires verified listener ownership, both exact
  requests, the exact six-check contract, and verified cleanup. Partial calls,
  malformed data, identity drift, protected-file drift, or cleanup uncertainty
  stop fail-closed.
- Storage is create-only, digest-validating, symlink-contained, and separate
  from acceptance and historical state. This ID permits no overwrite or retry.

The scope prohibits acceptance G1/G2/G3, workload or experiment traffic,
inference, Kubernetes or dependency mutation, mutation headers, port
forwarding, container startup, repair, retry, and historical evidence changes.
Any remediation, D2 clarification, or new acceptance attempt requires separate
approval.

## Historical integrity

The consumed V1 diagnostic remains unchanged and cannot be reused:

- consumed D1 approval SHA-256:
  `707abf81997ea72f2d7be1a5de10032ce3f9c722eae789fbec162487d4367782`;
- consumed D1 evidence path: absent, as retained after its pre-start STOP.

The frozen acceptance inputs also match:

- V1 G1 evidence: `9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b`;
- V2 G1 approval: `deae81b8789c9e761df5aa23fda9128271a3a91f9a4852c29d108037dcb51019`;
- V2 P1 startup: `f0376f708162f2c47809df03acb51a26eed1fbbfade1f406219ddf1cc07a20b6`;
- V2 G1 evidence: `90c959f5de880307b8f9c3b7ab6bcc6a89b0a53ca64d8b53ab90b9b8994e10ea`;
- V1 result document: `41d07f2fa1b1ab7ef953dee21b069fbf0303c556b31806a2d8f491e6369553ee`;
  and
- V2 result document: `99297936213964b9c54d85e3ee7f2543ce89464d6926bb0bbf744e1172801fb5`.

## Exact approval sentence

> I approve D1 for diagnostic m17-readiness-diagnostic-20261124-v2 under procedure SHA-256 c8371e7a2f6dc2cb00065e9d2e3eed2a817f83c9fdb85561ae9b38b8894c3a74 with scope: D1: start exactly one repository-root .venv/bin/kri-api process on 127.0.0.1:8000; issue exactly one GET /healthz and one GET /readyz; persist bounded redacted six-check evidence; stop only the owned process; stop without acceptance, retry, repair, or dependency mutation.

Without that exact approval, D1 remains unauthorized and unexecuted.

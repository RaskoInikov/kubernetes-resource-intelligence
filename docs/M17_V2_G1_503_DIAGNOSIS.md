# M17 V2 G1 HTTP 503 diagnosis

Diagnosed: 2026-11-24  
Scope: retained V1/V2 artifacts and source code only  
Result: **the 503 could only have come from the G1 `api_readiness` request to
`GET /readyz`; the failing dependency cannot be recovered from V2 evidence**

## Evidence chain

The immutable P1 record proves that the one owned `.venv/bin/kri-api` process
bound port 8000 before G1 and was cleaned up afterward. The immutable G1 record
then reports `HTTPError: HTTP Error 503: Service Unavailable`, not connection
refusal or an application exception.

The fixed G1 prefix is:

1. local `frozen_evidence` validation;
2. `api_health`, which calls `GET /healthz`;
3. `api_readiness`, which calls `GET /readyz`.

`/healthz` constructs the static schema-1.0 `ApiHealthResponse` (`status: ok`,
`api_version: v1`) and has no dependency probe or 503 branch. `/readyz` invokes
all six dependency readiness probes and explicitly changes the response to HTTP
503 when the aggregate status is `not_ready`. The loopback HTTP helper raises
`HTTPError` for that status before returning JSON to the action adapter.

Consequently, under the retained process identity and fixed source/action
order, `api_readiness`/`GET /readyz` is the only endpoint in the reached prefix
that can account for the recorded 503.

## Limit of the diagnosis

The policy-1.0 runner replaced every partial execution with empty `actions` and
`observations` when an action raised. P1 also intentionally redirected process
output to `/dev/null`. The `/readyz` response body, which would have named the
failed Kubernetes, Prometheus, Qdrant, Ollama-model, artifact-store, or
knowledge-index check, is therefore not retained. No specific dependency can
be identified without a new authorized read; missing evidence is not treated
as a healthy or failed dependency.

This is an evidence-collection limitation after a genuine readiness STOP, not
an API contract ambiguity: HTTP 503 is the documented fail-closed `/readyz`
behavior.

## Forward-only correction

STOP diagnostic policy 1.1 is implemented for future evidence without changing
the schema-1.0 V1/V2 files. At the individual fixed-action boundary it now:

- retains only the successfully completed action prefix;
- retains already collected observations and checks;
- records ordered `completed` outcomes and one `failed` outcome under the
  reserved `_action_diagnostics` observation key;
- records a bounded redacted error type/message and optional HTTP status, but
  never an HTTP response body; and
- leaves the failed action incomplete and every absent mandatory check false.

Thus a future equivalent STOP would identify `api_readiness` and status 503
without exposing response content or weakening any gate. Failures before action
dispatch still retain no action diagnostics. Retained V1/V2 evidence remains
the source of truth for those executions and is not retroactively enriched.

## Preserved artifact identities

| Artifact | Unchanged file SHA-256 |
| --- | --- |
| V1 G1 evidence | `9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b` |
| V2 G1 approval | `deae81b8789c9e761df5aa23fda9128271a3a91f9a4852c29d108037dcb51019` |
| V2 P1 startup record | `f0376f708162f2c47809df03acb51a26eed1fbbfade1f406219ddf1cc07a20b6` |
| V2 G1 evidence | `90c959f5de880307b8f9c3b7ab6bcc6a89b0a53ca64d8b53ab90b9b8994e10ea` |
| V1 result document | `41d07f2fa1b1ab7ef953dee21b069fbf0303c556b31806a2d8f491e6369553ee` |
| V2 result document | `99297936213964b9c54d85e3ee7f2543ce89464d6926bb0bbf744e1172801fb5` |

No service, acceptance gate, Kubernetes operation, or external dependency was
accessed during this diagnosis and implementation.

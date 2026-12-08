# M17 Qdrant Q1 STOP result V1

Executed: 2026-11-26  
Q1 ID: `m17-qdrant-reconstruction-20261126-v1`  
Status: **STOP — no synchronization; cleanup verified**

Q1 was invoked exactly once under the approved frozen scope. The approval file
SHA-256 is
`8a9fe8167b9810b77435fded74a5da03bb43448ce986904d7db238ba2a8eed34`.

The runner started only the retained `kic-m6-qdrant` container and stopped on
`Qdrant readiness request failed`. It did not retry. The immutable evidence is:

- canonical SHA-256:
  `0c22280737212ded0504fc2f25c3bd0a3092b456d011eb2b491c29f4c64c18ce`;
- file SHA-256:
  `45ab92e416d8fb786a616f44d4692ae9659eec4cba792274b71ec5bb74529030`;
- interval: `2026-11-26T15:26:22.670563Z` through
  `2026-11-26T15:26:23.620998Z`;
- `container_started: true`, `sync_count: 0`, and
  `cleanup_verified: true`; and
- no M6 pre/post digest, target digest, or sync summary, because execution
  stopped before collection reads and synchronization.

The envelope validates against schema 1.0 and its canonical digest. A2 and A1
evidence file identities remain unchanged. The STOP cannot authorize D1 or M17
G1–G3 and cannot be retried under the consumed Q1 identity.

Source review bounds but does not resolve the cause: the backend waits for the
TCP port to accept connections, then makes one immediate HTTP `/readyz`
request. The evidence deliberately collapses HTTP, URL, and operating-system
failures to the retained reason, so it cannot prove whether this was a startup
race or another transport/HTTP failure. Diagnosis must preserve that
uncertainty and requires separate approval.

# M17 Qdrant knowledge reconstruction plan V2

Prepared: 2026-11-26  
Plan ID: `m17-qdrant-knowledge-reconstruction-20261126-v2`  
Status: **PREPARED — not approved or executed**

## Purpose and retained lineage

V2 makes one correction to the consumed V1 Q1 operation: it waits for Qdrant's
HTTP readiness instead of treating Docker's earlier host-port availability as
service readiness. Every source, model, cache, collection, point, M6
preservation, single-sync, and cleanup contract from V1 remains unchanged.

V2 must preserve and revalidate:

- V1 plan SHA-256
  `28c794f3aa4d8fbaaef9f08f05e51bf24ee6e91b2980911b6f1019ba428de1a9`;
- consumed V1 approval-file SHA-256
  `8a9fe8167b9810b77435fded74a5da03bb43448ce986904d7db238ba2a8eed34`;
- V1 STOP canonical/file SHA-256 values
  `0c22280737212ded0504fc2f25c3bd0a3092b456d011eb2b491c29f4c64c18ce`
  and `45ab92e416d8fb786a616f44d4692ae9659eec4cba792274b71ec5bb74529030`;
- diagnostic canonical/file SHA-256 values
  `80d0dbc398a38c4ee21442af01d7866bf2683b4e81184084d1c6d79bbfcd0ea8`
  and `7b47933bcfdbe488009df4129fee13ba77030c68ff0f3c12c3ad0e62a3f67b97`;
- passing A2 canonical/file SHA-256 values
  `e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da`
  and `08d1a37c7bdcae0cc8d524afc9f655a945241913f6a86efa620b3dcd1c6d6cfc`;
- the V1 frozen M7/M8 sources and implementation identities, 384/Cosine index,
  26-point manifest SHA-256
  `d3eac6e3132690b8eb349b2d6333d9c02d954c35e6b6d4be1d0b4c7ee40ff6b1`;
  and
- the same retained container, pinned image, `kic_m6_qdrant_data` volume, and
  reconstruction-only `127.0.0.1:6334` binding.

Any drift is a mandatory pre-start STOP. V1 evidence remains immutable and
cannot authorize V2.

## Readiness policy 2.0

After starting only the retained container, V2 waits at most 30 seconds and
performs at most 60 HTTP readiness attempts at intervals of at least 0.5
seconds. An attempt occurs only while the owned container is running and port
6334 accepts a connection.

- HTTP 200 with a bounded response is PASS.
- Connection refusal/reset, URL transport failure, and HTTP 503 are transient
  during the bounded startup window and may be retried.
- Any other HTTP status, malformed ownership, container exit, deadline, or
  attempt-limit exhaustion is an immediate mandatory STOP.
- Evidence records the attempt count and a bounded redacted last transient
  failure. It never stores response bodies or credentials.

This policy does not retry Q1 or synchronization. It only makes readiness a
bounded stabilization phase before the still-single mutation sequence.

## Exact V2 operation

After explicit approval bound to a fresh runner identity, V2 may execute once:

1. Revalidate every identity above, require absent V2 evidence, free ports
   6333/6334, and the exact retained container exited.
2. Start only that container and apply readiness policy 2.0.
3. Require `kubernetes_knowledge` absent and inventory the complete historical
   `kubernetes_incident_knowledge_m6` collection.
4. Invoke `scripts/sync_knowledge.py` exactly once with `HF_HUB_OFFLINE=1`, the
   admitted cache, Qdrant URL `http://127.0.0.1:6334`, and target collection
   `kubernetes_knowledge`.
5. Require the exact six-document, 26-chunk, 26-upsert, zero-delete summary;
   verify the 384/Cosine collection, exact points/vectors/payloads, and all M8
   references; then require the complete M6 inventory unchanged.
6. Stop only the owned container, verify it exited and both ports are free, and
   persist one bounded create-only V2 PASS/STOP envelope.

No retry, repair, target deletion, second sync, collection alias, service
restoration, model download/initialization outside the approved sync, M6
mutation, volume/container replacement, Kubernetes access, D1, inference,
experiment, or acceptance gate is authorized.

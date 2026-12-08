# M17 Qdrant reconstruction V2 approval checkpoint

Prepared: 2026-11-26  
Checkpoint ID: `m17-qdrant-reconstruction-v2-checkpoint-20261126-v1`  
Status: **CONSUMED — Q1 V2 STOP; no retry authority**

The approved runner executed once on 2026-11-27. Readiness passed after two
attempts, then the single synchronization subprocess failed. Canonical STOP
evidence SHA-256 is
`28292e5c5149fcffed85d5f6d6a65acbeb0b1d26ee27eaf1586dcc55718633e9`;
the evidence-file SHA-256 is
`ca08f98bb6459e0ddba5bde3388b13b882fc33f8230f9c42d67f68e6d5d95e46`.
Cleanup is verified. This checkpoint cannot be executed again.

## Immutable identities

| Identity | SHA-256 / value |
| --- | --- |
| Plan | `m17-qdrant-knowledge-reconstruction-20261126-v2`; `e080ba6602b2a6dc69b4080f3abcb0612eb6aae676599322161d29c8c4fee835` |
| Core | `scripts/qdrant_reconstruction_v2_core.py`; `96333a34d86f61ccc91382d4b24c49901efc7bb1aeed4a6d662054f00a28cb9b` |
| CLI | `scripts/run_m17_qdrant_reconstruction_v2.py`; `02a998688b74b28c4f5205d6f7cd0ef577def193455677cfe67dd125acb004e7` |
| A2 canonical / file | `e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da` / `08d1a37c7bdcae0cc8d524afc9f655a945241913f6a86efa620b3dcd1c6d6cfc` |
| V1 STOP canonical / file | `0c22280737212ded0504fc2f25c3bd0a3092b456d011eb2b491c29f4c64c18ce` / `45ab92e416d8fb786a616f44d4692ae9659eec4cba792274b71ec5bb74529030` |
| Diagnostic canonical / file | `80d0dbc398a38c4ee21442af01d7866bf2683b4e81184084d1c6d79bbfcd0ea8` / `7b47933bcfdbe488009df4129fee13ba77030c68ff0f3c12c3ad0e62a3f67b97` |
| Point manifest | `d3eac6e3132690b8eb349b2d6333d9c02d954c35e6b6d4be1d0b4c7ee40ff6b1`; 26 points, 384/Cosine |
| Container | `dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b` |
| Image | `qdrant/qdrant@sha256:12364fe851b9f17356fc88189fc06d1b521262e04659ec7345975b00c9246a10` |
| Volume / binding | `kic_m6_qdrant_data`; `127.0.0.1:6334 -> 6333/tcp` |
| Approval path | `.kri-state/qdrant-reconstruction/approvals/m17-qdrant-reconstruction-20261126-v2.json` |
| Evidence path | `.kri-state/qdrant-reconstruction/evidence/m17-qdrant-reconstruction-20261126-v2.json` |

The real-repository offline preflight passes and both V2 paths are absent.
Readiness policy 2.0 permits at most 60 attempts over at most 30 seconds,
retries only transport failures and HTTP 503, rejects other HTTP statuses
immediately, bounds response bodies, and records attempts/last transient error.
The synchronization count remains at most one.

Exact command after approval:

```text
.venv/bin/python scripts/run_m17_qdrant_reconstruction_v2.py --approval .kri-state/qdrant-reconstruction/approvals/m17-qdrant-reconstruction-20261126-v2.json
```

Literal scope:

```text
Q1 V2: revalidate the passing A2 cache, consumed V1 STOP, diagnostic, and frozen 26-point source identity; start only the retained kic-m6-qdrant container on 127.0.0.1:6334; apply readiness policy 2.0; require kubernetes_knowledge absent; inventory kubernetes_incident_knowledge_m6; run scripts/sync_knowledge.py exactly once offline for kubernetes_knowledge; verify the exact target schema, points, vectors, payloads, and M8 references; prove the M6 inventory unchanged; stop only the owned container; persist one bounded create-only V2 record; stop without retry, repair, deletion, service restoration, acceptance, Kubernetes access, or cleanup of retained data.
```

Exact approval sentence:

```text
I approve Q1 V2 for plan m17-qdrant-knowledge-reconstruction-20261126-v2, SHA-256 e080ba6602b2a6dc69b4080f3abcb0612eb6aae676599322161d29c8c4fee835, using passing A2 evidence SHA-256 e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da, consumed V1 STOP evidence SHA-256 0c22280737212ded0504fc2f25c3bd0a3092b456d011eb2b491c29f4c64c18ce, and readiness diagnostic SHA-256 80d0dbc398a38c4ee21442af01d7866bf2683b4e81184084d1c6d79bbfcd0ea8, under core SHA-256 96333a34d86f61ccc91382d4b24c49901efc7bb1aeed4a6d662054f00a28cb9b and CLI SHA-256 02a998688b74b28c4f5205d6f7cd0ef577def193455677cfe67dd125acb004e7, with scope: Q1 V2: revalidate the passing A2 cache, consumed V1 STOP, diagnostic, and frozen 26-point source identity; start only the retained kic-m6-qdrant container on 127.0.0.1:6334; apply readiness policy 2.0; require kubernetes_knowledge absent; inventory kubernetes_incident_knowledge_m6; run scripts/sync_knowledge.py exactly once offline for kubernetes_knowledge; verify the exact target schema, points, vectors, payloads, and M8 references; prove the M6 inventory unchanged; stop only the owned container; persist one bounded create-only V2 record; stop without retry, repair, deletion, service restoration, acceptance, Kubernetes access, or cleanup of retained data.
```

This approval would not authorize D1, service restoration, inference, or M17
G1–G3.

# M17 Qdrant reconstruction approval checkpoint V1

Prepared: 2026-11-26  
Checkpoint ID: `m17-qdrant-reconstruction-checkpoint-20261126-v1`  
Status: **CONSUMED — Q1 STOP; no retry authority**

This is the subsequent runner-bound Q1 checkpoint for plan
`m17-qdrant-knowledge-reconstruction-20261125-v1`, SHA-256
`28c794f3aa4d8fbaaef9f08f05e51bf24ee6e91b2980911b6f1019ba428de1a9`.
The exact approval was consumed once on 2026-11-26. Q1 stopped before sync when
the single readiness request failed. Canonical STOP evidence SHA-256 is
`0c22280737212ded0504fc2f25c3bd0a3092b456d011eb2b491c29f4c64c18ce`;
the evidence-file SHA-256 is
`45ab92e416d8fb786a616f44d4692ae9659eec4cba792274b71ec5bb74529030`.
The record reports zero syncs and verified owned-container cleanup. This
checkpoint cannot be approved or executed again.

## Frozen identities

| Identity | Exact value |
| --- | --- |
| Q1 execution / approval ID | `m17-qdrant-reconstruction-20261126-v1` / `m17-qdrant-reconstruction-approval-20261126-v1` |
| Q1 core SHA-256 | `fb2d6022872f6991713f4cb72b1a0aff16839752b3c84c995d8d0e79c003266f` |
| Q1 CLI SHA-256 | `a665a504d35cf6abbd618e7d1793062897be2c481e3a648a7d588cd360011945` |
| A2 evidence path | `.kri-state/model-acquisition/evidence/m17-fastembed-a2-20261126-v1.json` |
| A2 canonical/file SHA-256 | `e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da` / `08d1a37c7bdcae0cc8d524afc9f655a945241913f6a86efa620b3dcd1c6d6cfc` |
| Source manifest SHA-256 | `d7326db8e9208ae432439d33dbdf273ed105e6651b1a5c10f13e382b6fe40759` |
| M8 file / canonical SHA-256 | `84a8203f2ff06f62259e38eb7bde3d6dbc752ce853b8ea6744f60b7f8c94ccfc` / `1e8d153027cd6447dde11e5b6fde62d173c0867f5a8a8db284346a942da4fc17` |
| 26-point manifest SHA-256 | `d3eac6e3132690b8eb349b2d6333d9c02d954c35e6b6d4be1d0b4c7ee40ff6b1` |
| Target collection | `kubernetes_knowledge`, 384 dimensions, `Cosine`, exactly 26 points |
| Historical collection | `kubernetes_incident_knowledge_m6`, immutable logical inventory |
| Container ID | `dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b` |
| Image | `qdrant/qdrant@sha256:12364fe851b9f17356fc88189fc06d1b521262e04659ec7345975b00c9246a10` |
| Volume / binding | `kic_m6_qdrant_data` / `127.0.0.1:6334 -> 6333/tcp` |
| Approval path | `.kri-state/qdrant-reconstruction/approvals/m17-qdrant-reconstruction-20261126-v1.json` |
| Evidence path | `.kri-state/qdrant-reconstruction/evidence/m17-qdrant-reconstruction-20261126-v1.json` |

The runner revalidates every source and implementation digest enumerated in the
frozen reconstruction plan. It recomputes the 26 deterministic UUIDv5 point
identities and embedding-input manifest before any Docker operation.

## Approved mutation sequence after explicit approval

Explicit Q1 approval may authorize exactly one sequence:

1. Rehash the admitted cache and require passing A2 evidence, exact source and
   runner identities, the retained stopped container/image/volume, and free
   loopback ports 6333 and 6334.
2. Start only `kic-m6-qdrant`, wait boundedly for its owned port, and issue one
   successful `GET /readyz`.
3. Require `kubernetes_knowledge` absent and capture the complete M6 schema and
   canonical point/vector/payload inventory.
4. Invoke exactly once, with `HF_HUB_OFFLINE=1` and the admitted cache:

   ```text
   KRI_QDRANT_URL=http://127.0.0.1:6334 KRI_QDRANT_COLLECTION=kubernetes_knowledge FASTEMBED_CACHE_PATH=.kri-state/model-cache/fastembed-0.9.1 HF_HUB_OFFLINE=1 .venv/bin/python scripts/sync_knowledge.py
   ```

5. Require the exact six-document, 26-chunk, 26-upsert, zero-delete summary;
   read back all target vectors/payloads and enforce the frozen schema, point
   identities, finite unit vectors, owner/schema/model fields, and all 18 M8
   judgment references.
6. Require the complete M6 inventory unchanged, stop only the container started
   by the runner, verify it exited and ports 6333/6334 are free, then persist one
   bounded create-only evidence envelope.

The executable wrapper command, after a regenerated exact approval, is:

```text
.venv/bin/python scripts/run_m17_qdrant_reconstruction.py --approval .kri-state/qdrant-reconstruction/approvals/m17-qdrant-reconstruction-20261126-v1.json
```

Q1 has no retry, overwrite, repair, rollback, target deletion, M6 mutation,
collection alias, snapshot/volume deletion, container replacement, port-6333
service restoration, FastAPI/Prometheus/Kubernetes, diagnostic, or acceptance
authority. On failure it still stops only its owned container and retains all
data for separately approved diagnosis.

## Exact approval material

Literal future scope is already frozen:

```text
Q1: revalidate the passing A2 cache and frozen 26-point source identity; start only the retained kic-m6-qdrant container on 127.0.0.1:6334; require kubernetes_knowledge absent; inventory kubernetes_incident_knowledge_m6; run scripts/sync_knowledge.py exactly once offline for kubernetes_knowledge; verify the exact target schema, points, vectors, payloads, and M8 references; prove the M6 inventory unchanged; stop only the owned container; persist one bounded create-only record; stop without retry, repair, deletion, service restoration, acceptance, Kubernetes access, or cleanup of retained data.
```

The exact approval sentence is:

```text
I approve Q1 for plan m17-qdrant-knowledge-reconstruction-20261125-v1, SHA-256 28c794f3aa4d8fbaaef9f08f05e51bf24ee6e91b2980911b6f1019ba428de1a9, using passing A2 evidence SHA-256 e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da and evidence-file SHA-256 08d1a37c7bdcae0cc8d524afc9f655a945241913f6a86efa620b3dcd1c6d6cfc, under Q1 core SHA-256 fb2d6022872f6991713f4cb72b1a0aff16839752b3c84c995d8d0e79c003266f and CLI SHA-256 a665a504d35cf6abbd618e7d1793062897be2c481e3a648a7d588cd360011945, with scope: Q1: revalidate the passing A2 cache and frozen 26-point source identity; start only the retained kic-m6-qdrant container on 127.0.0.1:6334; require kubernetes_knowledge absent; inventory kubernetes_incident_knowledge_m6; run scripts/sync_knowledge.py exactly once offline for kubernetes_knowledge; verify the exact target schema, points, vectors, payloads, and M8 references; prove the M6 inventory unchanged; stop only the owned container; persist one bounded create-only record; stop without retry, repair, deletion, service restoration, acceptance, Kubernetes access, or cleanup of retained data.
```

Any changed plan, A2, runner, container, source, point-manifest, or scope
identity requires a regenerated checkpoint and fresh approval. Q1 approval
does not approve dependency restoration or M17 G1/G2/G3.

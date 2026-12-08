# M17 Qdrant knowledge reconstruction plan V1

Prepared: 2026-11-25  
Plan ID: `m17-qdrant-knowledge-reconstruction-20261125-v1`  
Status: **PREPARED — not approved or executed; model artifact precondition open**

This plan reconstructs only the missing derived Qdrant collection
`kubernetes_knowledge` from the existing immutable M7/M8 source set. It does
not authorize service startup, model acquisition, embedding, Qdrant writes,
Prometheus access, FastAPI startup, diagnostics, or acceptance gates.

Preparation used repository reads and deterministic offline code paths only.
No embedding model was loaded, no vector was generated, and no external
service was contacted.

## Scope and invariants

The future operation may create exactly one collection named
`kubernetes_knowledge`, with 384-dimensional cosine vectors and exactly the 26
project-owned points derived below. It must preserve the historical
`kubernetes_incident_knowledge_m6` collection and all other Qdrant data.

The operation must use the existing `KnowledgeRepository`,
`DeterministicKnowledgeChunker`, `SemanticTextEmbedder`, `KnowledgeIndexer`,
and `QdrantHttpGateway`; it must not duplicate their logic or write through an
ad hoc indexer. The only approved mutation entry point, after all gates pass,
is `scripts/sync_knowledge.py` with explicit process-local configuration.

## Frozen source set

The canonical knowledge repository is version `1.0.0`. Its manifest validated
all path-containment, registration, title, provenance, verification, type
coverage, and content-digest rules. It contains six documents: two Kubernetes
documentation records, two diagnostic runbooks, and two historical incidents.

| Source | SHA-256 |
| --- | --- |
| `knowledge/manifest.json` | `d7326db8e9208ae432439d33dbdf273ed105e6651b1a5c10f13e382b6fe40759` |
| `knowledge/documents/incident-m3-collector-boundaries.md` | `70010338b226fc6bc90caa2bd0d0ab470c472e49866a528f2fbb01744a3146b3` |
| `knowledge/documents/incident-m5-counter-cadence.md` | `51c6799f1fbc7cea5325ddd979a6fb5eeb06200c7bc8bf0f0d5aba3da4f349bf` |
| `knowledge/documents/kubernetes-resource-metrics.md` | `c42251193884613d3f8bb930ccdb790fd38ebb37682bd932dd13d0aa67cb3a32` |
| `knowledge/documents/kubernetes-resource-requests-and-limits.md` | `f14c611f2426a6bb83b9da7b99e3ace2c0d122671fdc0b40f39f3ad7c0ce04f1` |
| `knowledge/documents/runbook-cpu-throttling.md` | `52faca293ab0cc3052786491d17e8f0cb462e2e9e81afb16e0a8159f74531c00` |
| `knowledge/documents/runbook-memory-sizing.md` | `191a7954a8859b98978b89f025ff191991f8c390d4cd35a990c64163bf8e3c39` |
| `evaluation/m8-retrieval-v1.json` | `84a8203f2ff06f62259e38eb7bde3d6dbc752ce853b8ea6744f60b7f8c94ccfc` |

The M8 dataset canonical SHA-256 is
`1e8d153027cd6447dde11e5b6fde62d173c0867f5a8a8db284346a942da4fc17`.
It binds repository `1.0.0`, index schema `2.0`, and model
`sentence-transformers/all-MiniLM-L6-v2`. All 18 judged chunk IDs across its
six cases resolve into the current 26-chunk source set.

The implementation identities used to author an execution checkpoint are:

| Component | SHA-256 |
| --- | --- |
| `src/kri/knowledge.py` | `70b268d8826347902683fa66ddfcab07c9016a65a1a3636c302d73ae622f7b15` |
| `src/kri/knowledge_index.py` | `b57886980efd002227e6440b24abb27dc969edc26b6245005719633132cd99a8` |
| `scripts/sync_knowledge.py` | `b9c78dd2b1ea4bce417534f86381c79962e9df41a49478074472e5f41df57279` |

Any digest drift stops the reconstruction and requires a new plan.

## Embedding and index identity

The existing M7/M8 contract fixes:

- index owner `kubernetes-resource-intelligence`;
- index schema `2.0`;
- chunker version `1.0`;
- embedder version `2.0`;
- model `sentence-transformers/all-MiniLM-L6-v2`;
- vector dimension 384;
- distance `Cosine`; and
- maximum chunk length 1,200 characters.

The installed runtime is FastEmbed `0.9.1`, ONNX Runtime `1.31.1`, and
Tokenizers `0.23.3`. FastEmbed's local registry maps the exact model name to
`Qdrant/all-MiniLM-L6-v2-onnx`, file `model.onnx`, dimension 384. That ONNX
artifact is not currently cached. A different cached
`sentence-transformers/all-MiniLM-L6-v2` safetensors snapshot is not the
FastEmbed ONNX source and must not be silently substituted.

M7/M8 record the logical model identity, not the ONNX binary digest. Therefore
the model must not be downloaded implicitly inside the write gate. Gate M1
below must first bind an exact model repository revision, ONNX SHA-256, all
tokenizer/config file digests, and the runtime versions. Reconstruction must
then run with network-disabled/offline model resolution. A missing or mismatched
cache is a mandatory STOP.

## Deterministic derived identity

Two independent in-memory chunking passes produced equal tuples:

- 26 non-empty chunks, all at most 1,200 characters;
- 26 unique chunk IDs and 26 unique point UUIDs;
- continuous zero-based ordinals within every document; and
- complete repository version, tags, source provenance, verification status,
  exact chunk text, and chunk content digest.

Point IDs are UUIDv5 values in namespace
`b97ef2d6-2bca-54a5-8293-5afbf2787ccb`, derived from repository version,
document ID, document version, chunker version, ordinal, and chunk-content
SHA-256. They do not depend on Qdrant state or embedding output.

The ordered canonical manifest of each chunk ID, point UUID, chunk-content
SHA-256, and exact embedding-input SHA-256 has digest:

`d3eac6e3132690b8eb349b2d6333d9c02d954c35e6b6d4be1d0b4c7ee40ff6b1`

The first point is
`incident-m3-collector-boundaries-chunk-000` /
`6af06210-e666-583f-8d28-b128725e581c`; the last is
`runbook-memory-sizing-chunk-004` /
`16e0b0ff-dcbc-5a0a-ac01-df499b8461c8`.

The embedding input for each chunk is exactly its document title, section,
space-joined tags, and text joined by newlines. `SemanticTextEmbedder` requires
one finite 384-value vector and normalizes it to unit length before upsert.

## Idempotency and collection isolation

Focused offline replay with the existing fake gateway proves:

1. the first sync creates only `kubernetes_knowledge` as 384/Cosine and upserts
   all 26 deterministic points;
2. a second sync retains the same point-ID set, creates no second collection,
   and deletes no point;
3. only stale points carrying the project ownership marker in the configured
   target collection are eligible for deletion; and
4. foreign points are not deleted.

Idempotency is state idempotency: a repeat sync still upserts the same 26
points. The live plan therefore permits exactly one sync. It must not rerun the
write merely to demonstrate idempotency.

Every gateway mutation receives the configured collection name explicitly.
With `KRI_QDRANT_COLLECTION=kubernetes_knowledge`, the indexer cannot create,
upsert, or delete in `kubernetes_incident_knowledge_m6`. Pre/post logical
snapshots below provide an additional preservation check.

## Approval gates

### S0 — offline source preflight

S0 is complete and read-only. Before any future action, repeat all source,
implementation, M8 dataset, chunk-count, point-ID, and aggregate-digest checks.
Require the exact values above. Stop on drift.

### M1 — exact model cache acquisition

M1 requires separate explicit approval because the required FastEmbed ONNX
artifact is absent and acquisition writes a local cache and may access the
network. M1 may acquire only the registry-selected
`Qdrant/all-MiniLM-L6-v2-onnx` files for the exact logical model. It must:

1. resolve and record an immutable repository revision before download;
2. record SHA-256 and size for `model.onnx` and every tokenizer/config file;
3. verify registry dimension 384 and reject additional model identities;
4. perform no embedding, Qdrant access, or collection write; and
5. produce a new create-only model-cache evidence record and execution
   checkpoint.

M1 is not approval-ready until its exact revision, expected file list, target
cache root, and cleanup boundary are frozen. Generic permission to let
FastEmbed download dependencies is insufficient.

### Q1 — bounded collection reconstruction

Q1 requires a new explicit approval after M1 passes. It may use only the
existing stopped container and volume identified by the dependency restoration
plan:

- container `kic-m6-qdrant`, ID
  `dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b`;
- Qdrant 1.19.1 image
  `qdrant/qdrant@sha256:12364fe851b9f17356fc88189fc06d1b521262e04659ec7345975b00c9246a10`;
- named volume `kic_m6_qdrant_data`; and
- its existing loopback binding `127.0.0.1:6334 -> 6333/tcp`.

No new container, image, volume, port mapping, or Kubernetes resource is
needed. The configured application endpoint at port 6333 is not changed; port
6334 is a reconstruction-only process-local override.

Q1 must perform this sequence exactly once:

1. Revalidate S0/M1, the stopped container/image/volume identities, free host
   port 6334, and absence of any running Qdrant process.
2. Start only `kic-m6-qdrant`; verify the same container PID owns
   `127.0.0.1:6334` and one GET `/readyz` succeeds.
3. Require `kubernetes_knowledge` to be absent. If it exists, STOP without
   sync; do not treat this plan as overwrite authority.
4. Capture a complete read-only logical inventory of
   `kubernetes_incident_knowledge_m6`: collection schema/count plus a canonical
   digest over all point IDs, vectors, and payloads obtained through bounded
   paginated scroll reads.
5. With network disabled and the M1 cache verified, invoke exactly once:

   ```text
   KRI_QDRANT_URL=http://127.0.0.1:6334 KRI_QDRANT_COLLECTION=kubernetes_knowledge .venv/bin/python scripts/sync_knowledge.py
   ```

6. Require the summary to report repository `1.0.0`, six documents, 26
   chunks, 26 upserted points, and zero stale-point deletions.
7. Read back the target collection and require 384/Cosine, exactly 26 unique
   points, the expected point-identity manifest digest, schema/owner/model
   payloads, finite normalized vectors, and all 18 M8 judgment references.
8. Repeat the complete logical inventory of
   `kubernetes_incident_knowledge_m6` and require exact equality with step 4.
9. Stop only the started container and verify PID exit and ports 6333/6334 are
   free. Preserve the named volume and both collections.
10. Persist bounded create-only evidence containing all frozen identities,
    command count, summary, pre/post M6 digests, target digest, and cleanup
    result.

Any failure, partial write, model/cache drift, unexpected target collection,
nonzero deletion count, M6 digest change, or cleanup uncertainty is a mandatory
STOP. Do not retry, repair, delete, or resynchronize under the same approval.

### Q2 — later service restoration

Q1 leaves Qdrant stopped and changes no project configuration. Making the
reconstructed collection reachable at configured port 6333 belongs to the
separate M17 dependency restoration plan and needs its own approval. Q1 grants
no Prometheus, FastAPI, diagnostic, or acceptance authority.

## Prohibited operations

- No mutation of `kubernetes_incident_knowledge_m6` or any foreign collection.
- No collection alias, rename, snapshot deletion, volume deletion, or container
  replacement.
- No implicit model download during Q1 and no substitute model/runtime.
- No second live sync, retrieval evaluation, inference, workload traffic,
  experiment, Kubernetes mutation, readiness diagnostic, or acceptance gate.
- No modification of M7/M8 sources or historical M17 approvals/evidence.

## Approval readiness

The source/chunk/index portion is offline-validated. Execution remains blocked
until M1 freezes the exact ONNX model artifact identity. After M1, prepare a
create-only Q1 checkpoint with exact model/evidence digests and an exact
approval sentence; stop before starting Qdrant or writing the collection.

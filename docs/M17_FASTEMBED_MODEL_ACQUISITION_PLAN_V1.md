# M17 FastEmbed model acquisition plan V1

Prepared: 2026-11-25  
Plan ID: `m17-fastembed-model-acquisition-20261125-v1`  
Status: **PREPARED — fail-closed before external metadata or acquisition**

This plan is the separate model precondition for M17 plan
`m17-qdrant-knowledge-reconstruction-20261125-v1`, SHA-256
`28c794f3aa4d8fbaaef9f08f05e51bf24ee6e91b2980911b6f1019ba428de1a9`.
It covers only the resolution, acquisition, admission, and offline verification
of the FastEmbed ONNX files needed to reconstruct `kubernetes_knowledge`. It
grants no Qdrant, FastAPI, Prometheus, Kubernetes, diagnostic, acceptance,
embedding-corpus, or reconstruction authority.

Preparation and validation were offline. No model or metadata was downloaded,
no model was loaded, no service was started, and no historical artifact was
changed.

## Frozen local requirement

The M7/M8 contract requires logical model
`sentence-transformers/all-MiniLM-L6-v2`, embedder version `2.0`, 384 values,
and cosine distance. The installed FastEmbed registry maps that exact logical
name as follows:

| Field | Frozen value |
| --- | --- |
| FastEmbed distribution | `0.9.1` |
| Hugging Face source | `Qdrant/all-MiniLM-L6-v2-onnx` |
| ONNX model path | `model.onnx` |
| Additional model files | none |
| Vector dimension | `384` |
| License declared by registry | `apache-2.0` |
| ONNX Runtime | `1.31.1` |
| Tokenizers | `0.23.3` |
| Hugging Face Hub client | `1.33.0` |

The installed distribution records and bytes agree for the registry,
resolver, and distribution metadata. Their local SHA-256 identities are:

| Local runtime input | SHA-256 |
| --- | --- |
| `fastembed/text/pooled_normalized_embedding.py` | `09f7a49f1d037e2b7e9a5d73e4a8423b89527e6e48bdd2315593538d4cd5a834` |
| `fastembed/common/model_management.py` | `97d41fcecba2e68d74fd20dbda1a10308f0d4a6218b71b9cedd39445d1a7be09` |
| `fastembed/common/utils.py` | `55a9f14e2c4c82b119823d863e02c848c00741ba000c62aad0cb31c9078198eb` |
| `fastembed/text/text_embedding.py` | `1d1919111271933c168c7476189cace78a324b14ef64d3300cabcdac95126fb4` |
| `fastembed-0.9.1.dist-info/METADATA` | `90d4c8dc5eb54c1faef2e543edf2e4ee862a58113890ac45b4d64325e1f98e31` |
| `huggingface_hub/_snapshot_download.py` | `951b59344ac705da2083959de19d02a644a379a1fc119147062881a181f0978f` |

Any drift requires a revised plan. The unrelated cached repository
`sentence-transformers/all-MiniLM-L6-v2` at revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41` contains Safetensors rather than
the registry-selected Qdrant ONNX artifact and is explicitly ineligible.

## Upstream identity is intentionally unresolved

The exact upstream commit and model-file SHA-256 values are not present in the
repository, the installed FastEmbed registry, its wheel metadata, or any local
FastEmbed/Hugging Face cache. FastEmbed 0.9.1 resolves the repository's moving
default revision unless a caller supplies a revision. It does not embed a
commit or content digests in this model description.

Consequently, this document does **not** substitute guessed values for the
following required identity record:

| Required field | Current value |
| --- | --- |
| Upstream commit | `UNRESOLVED` — must become one lowercase 40-hex commit |
| `model.onnx` SHA-256 and size | `UNRESOLVED` |
| `tokenizer.json` SHA-256 and size | `UNRESOLVED` |
| `tokenizer_config.json` SHA-256 and size | `UNRESOLVED` |
| `config.json`, if present | `UNRESOLVED` |
| `special_tokens_map.json`, if present | `UNRESOLVED` |
| `preprocessor_config.json`, if present | `UNRESOLVED` |

Hub Git blob IDs are not generally SHA-256 values for small files. Therefore a
metadata tree alone cannot establish all required SHA-256 values. The content
must first be acquired into an isolated staging cache, hashed there, and kept
out of the runtime cache until a second approval binds the resulting manifest.
Until then, acquisition admission and reconstruction are mandatory STOPs.

## Frozen locations and file policy

All future paths are repository-local and dedicated to this operation:

- staging cache root:
  `/home/kheilikdzmitry/VSCodeFolder/kubernetes-resource-intelligence/.kri-state/model-acquisition/staging/m17-fastembed-model-acquisition-20261125-v1`;
- admitted FastEmbed cache root:
  `/home/kheilikdzmitry/VSCodeFolder/kubernetes-resource-intelligence/.kri-state/model-cache/fastembed-0.9.1`;
- admitted repository directory:
  `models--Qdrant--all-MiniLM-L6-v2-onnx` below that cache root; and
- create-only evidence root:
  `/home/kheilikdzmitry/VSCodeFolder/kubernetes-resource-intelligence/.kri-state/model-acquisition/evidence`.

The only permitted upstream paths are FastEmbed's exact allowlist:

1. `model.onnx`;
2. `tokenizer.json`;
3. `tokenizer_config.json`;
4. `config.json`;
5. `special_tokens_map.json`; and
6. `preprocessor_config.json`.

The first three paths are mandatory. The final three must be recorded as
present with a digest or explicitly absent at the pinned commit. No wildcard,
subdirectory, README, training artifact, alternate ONNX file, Safetensors
file, external ONNX data file, or executable is permitted. If `model.onnx`
references external data, STOP because the installed registry declares no
additional model files.

The final cache root must not exist before admission. Existing general-purpose
Hugging Face caches and `/tmp/fastembed_cache` are outside the write and
cleanup boundaries. A failure may remove only the plan-owned staging root; it
must never delete an admitted cache, shared cache, historical evidence, or
Qdrant data.

## Approval gates

### L0 — offline inventory and policy validation

L0 is complete. Revalidation must require the local versions and file digests
above, the absence of the target FastEmbed cache, and no pre-existing staging
root. It may read the filesystem and installed Python metadata only. It must
not import or instantiate `TextEmbedding`, because construction can resolve or
download a model unless explicitly constrained.

### R1 — upstream revision resolution

R1 requires its own explicit approval. Its bounded network scope is read-only
metadata for repository `Qdrant/all-MiniLM-L6-v2-onnx` only. It may resolve
the default branch once and list the tree once at the resulting immutable
commit. It may persist one create-only, redacted identity record. It may not
fetch file content, initialize FastEmbed, create either cache root, or follow a
different repository/revision.

R1 passes only if it records:

- one lowercase 40-hex commit and proves the tree query used that commit;
- the presence and upstream sizes/identifiers of the three mandatory paths;
- presence or absence of each optional allowlisted path;
- absence of required external ONNX data; and
- a canonical SHA-256 over the metadata record.

Unexpected paths do not broaden the later download allowlist. Missing or
ambiguous metadata, a redirect to another repository, a changing commit during
the two bounded reads, or any content transfer is a mandatory STOP. R1 does
not make model acquisition approval-ready by itself because ordinary Git blob
identities do not prove SHA-256 content digests.

### A1 — isolated content acquisition and digest capture

A1 requires a new checkpoint bound to this plan, the exact R1 record digest,
the exact upstream commit, exact path list, declared sizes, staging root, and a
finite byte ceiling derived from those sizes. It may perform exactly one
revision-pinned snapshot acquisition into the absent staging root. It may not
write the admitted cache root.

The acquisition must pass the exact 40-hex revision to the Hub client; using
`main`, an omitted revision, or FastEmbed's implicit downloader is prohibited.
Only the allowlisted paths recorded by R1 may transfer. Network access ends as
soon as the bounded acquisition returns, whether it passes or fails.

Without loading the model, A1 must resolve every staged symlink and require its
target to remain within the staging root, reject non-regular files and extra
snapshot paths, compare all sizes with R1, compute SHA-256 over every admitted
file's bytes, and produce a create-only canonical manifest. The manifest must
contain repository, exact commit, relative path, size, SHA-256, local runtime
identities, command/request counts, timestamps, and cleanup status.

A1 stops after presenting that immutable manifest. It does not move files into
the runtime cache, write `refs/main`, load ONNX, generate an embedding, or
execute reconstruction. Partial or mismatched staging is a mandatory STOP and
may be removed only after its failure evidence is safely retained.

### A2 — cache admission and offline runtime verification

A2 requires a third explicit checkpoint containing every exact file SHA-256
and size from the A1 manifest. This is the first approval that may admit model
bytes to the frozen FastEmbed cache root. Before admission, it must rehash the
staging files and require byte-for-byte equality with the A1 manifest.

Admission consists only of atomically renaming the complete plan-owned staging
cache to the absent final cache root and writing the repository-local
`refs/main` value to the exact pinned commit if the Hub client did not create
that reference. No existing path may be overwritten. The reference is local
resolution metadata, not authority to follow a future upstream `main`.

Verification then runs with:

```text
FASTEMBED_CACHE_PATH=/home/kheilikdzmitry/VSCodeFolder/kubernetes-resource-intelligence/.kri-state/model-cache/fastembed-0.9.1
HF_HUB_OFFLINE=1
```

The verifier must disable network access, resolve the default model name to the
exact admitted snapshot, rehash every file, and instantiate FastEmbed with
`local_files_only=True`. One fixed probe string may be embedded solely to
prove one finite, nonzero, 384-value output normalized to unit length. The
probe text and vector SHA-256 must be recorded; the vector is verification
evidence, not M7/M8 source data and must never be indexed.

A2 passes only if no network attempt occurs, no second snapshot exists, all
digests match, ONNX loads from the pinned snapshot, the probe meets the vector
contract, and create-only evidence is durable. Any mismatch, fallback,
alternate revision, cache collision, or cleanup uncertainty is a mandatory
STOP. An admitted but failed cache must be quarantined by a later separately
approved action; A2 grants no deletion authority.

### Q1 — reconstruction handoff

Only a passing A2 evidence identity can be bound into a new Q1 checkpoint for
the existing reconstruction plan. Q1 must repeat the offline digest checks and
set both environment variables above. It receives no model download or cache
repair authority. R1, A1, and A2 grant no Qdrant access or write authority.

## Verification procedure

Before each gate, a purpose-built runner must fail closed on unknown fields,
duplicate paths, path traversal, symlinks escaping the owned root, noncanonical
JSON, digest/size mismatch, pre-existing output, or evidence collision. The
runner must be offline-tested with recorded metadata and synthetic files for:

- valid exact-revision metadata and manifest generation;
- absent mandatory files and unexpected paths;
- malformed, moving, or mismatched revisions;
- truncated and altered files;
- escaping symlinks and external ONNX references;
- existing staging/final/evidence destinations;
- offline cache resolution at the pinned snapshot; and
- attempted fallback or network access during A2.

The live runner and its tests are not implemented by this planning task.
Therefore no R1 approval sentence is presented yet. A future checkpoint must
bind the runner digest and this plan digest before requesting R1 approval.

## Prohibited operations

- No model/content/metadata download under this preparation task.
- No FastEmbed model construction, ONNX session, or embedding generation.
- No service/container/process startup and no port or Kubernetes access.
- No Qdrant collection read/write, reconstruction, inference, diagnostic, or
  acceptance execution.
- No modification of M6–M8 sources, V1/V2 approvals, D1 evidence, the Qdrant
  reconstruction plan, or any other historical artifact.
- No implicit `main` acquisition, unpinned retry, alternate model/repository,
  shared-cache cleanup, or automatic repair.

## Approval readiness

The local requirement, paths, safety boundaries, and staged verification
procedure are offline-validated. The operation is deliberately not yet
approval-ready: the exact upstream commit and content SHA-256 values cannot be
derived from retained local evidence. R1 must first be implemented and
separately approved; A1 must then freeze the content digests; A2 and Q1 remain
blocked until their exact manifest-bound checkpoints are prepared.

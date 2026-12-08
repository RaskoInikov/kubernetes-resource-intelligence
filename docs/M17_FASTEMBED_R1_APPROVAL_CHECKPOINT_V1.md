# M17 FastEmbed R1 approval checkpoint V1

Prepared: 2026-11-25  
Checkpoint ID: `m17-fastembed-r1-checkpoint-20261125-v1`  
Status: **STOP — exact scope frozen, but no validated R1 runner exists**

This checkpoint is bound to acquisition plan
`m17-fastembed-model-acquisition-20261125-v1`, SHA-256
`6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569`.
It was prepared with local filesystem and installed-package reads only. No
external service was contacted, no upstream metadata or model content was
downloaded, no approval/evidence/cache state was created, and A1/A2 were not
executed.

## Bound prospective identities

| Identity | Exact value |
| --- | --- |
| Gate | `R1` |
| R1 execution ID | `m17-fastembed-r1-20261125-v1` |
| Prospective approval ID | `m17-fastembed-r1-approval-20261125-v1` |
| Plan ID | `m17-fastembed-model-acquisition-20261125-v1` |
| Plan SHA-256 | `6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569` |
| Repository | `Qdrant/all-MiniLM-L6-v2-onnx` |
| Approval path | `.kri-state/model-acquisition/approvals/m17-fastembed-r1-20261125-v1.json` |
| Evidence path | `.kri-state/model-acquisition/evidence/m17-fastembed-r1-20261125-v1.json` |

Both prospective paths and their parent root are absent. They are identities
only; this checkpoint does not create or authorize either file. A future
runner must use strict create-only storage and include the approval file's
SHA-256 in its evidence.

## Exact prospective R1 scope

The approval contract must accept this literal scope and no alternative:

```text
R1: resolve the default revision of Qdrant/all-MiniLM-L6-v2-onnx once using read-only Hugging Face metadata; list repository-tree metadata once at the returned immutable commit; retain records only for model.onnx, tokenizer.json, tokenizer_config.json, config.json, special_tokens_map.json, and preprocessor_config.json; persist one bounded create-only R1 identity record; stop without file-content download, cache creation, FastEmbed initialization, A1, A2, or reconstruction.
```

The future runner may perform exactly two logical upstream metadata
operations, in order:

1. Resolve the public repository's default revision once and require one
   lowercase 40-hex commit.
2. List the repository tree once with that exact commit as the revision.

Only `https://huggingface.co` metadata API requests for the exact repository
are permitted. No authentication token, alternate endpoint, mirror, redirect
to a content/CDN host, Git clone, raw/resolve URL, LFS batch/download request,
HEAD/GET of file content, retry, or fallback is allowed. Transport failure,
rate limiting, authentication demand, redirect, pagination beyond the
runner's explicit bound, malformed data, or repository/revision mismatch is a
mandatory STOP.

The tree operation may inspect path names to reject external ONNX data
candidates and establish whether each permitted path is present. The persisted
record may contain metadata only for the six permitted paths; other repository
entries must not be retained. `model.onnx`, `tokenizer.json`, and
`tokenizer_config.json` are mandatory. The other three paths must each be
recorded as present or absent. Present records require a nonnegative integer
size and a nonblank upstream identifier. Repository metadata does not replace
the content SHA-256 values that A1 must later calculate.

R1 evidence must also record the exact commit, logical request counts, the six
path results, local plan/runtime identities, UTC timestamps, status and stop
reasons, and a canonical evidence SHA-256. It must be bounded and redact
headers, tokens, URLs with credentials/query secrets, exception internals, and
unapproved repository metadata.

## Explicit exclusions

R1 grants no authority to:

- fetch any model, tokenizer, configuration, README, Git object, or LFS file
  content;
- create the staging root, admitted FastEmbed cache, `/tmp/fastembed_cache`,
  a shared Hugging Face cache, snapshot, blob, reference, or temporary model
  file;
- import or construct `TextEmbedding`, initialize ONNX Runtime, generate an
  embedding, or inspect `model.onnx` bytes;
- run A1, A2, Qdrant reconstruction, dependency restoration, diagnostics,
  acceptance, inference, evaluation, workload traffic, or experiments;
- start a process or service other than the bounded foreground R1 metadata
  runner itself; or
- access Kubernetes, Prometheus, Qdrant, Ollama, FastAPI, Docker, or modify
  historical artifacts.

R1 completion, including PASS, must stop before A1. It freezes only upstream
revision/tree identity and cannot authorize content acquisition.

## Offline validation

The exact plan SHA-256 was revalidated. FastEmbed remains `0.9.1`, and all six
plan-bound local implementation digests still match:

| Local input | SHA-256 |
| --- | --- |
| `fastembed/text/pooled_normalized_embedding.py` | `09f7a49f1d037e2b7e9a5d73e4a8423b89527e6e48bdd2315593538d4cd5a834` |
| `fastembed/common/model_management.py` | `97d41fcecba2e68d74fd20dbda1a10308f0d4a6218b71b9cedd39445d1a7be09` |
| `fastembed/common/utils.py` | `55a9f14e2c4c82b119823d863e02c848c00741ba000c62aad0cb31c9078198eb` |
| `fastembed/text/text_embedding.py` | `1d1919111271933c168c7476189cace78a324b14ef64d3300cabcdac95126fb4` |
| `fastembed-0.9.1.dist-info/METADATA` | `90d4c8dc5eb54c1faef2e543edf2e4ee862a58113890ac45b4d64325e1f98e31` |
| `huggingface_hub/_snapshot_download.py` | `951b59344ac705da2083959de19d02a644a379a1fc119147062881a181f0978f` |

The plan-owned model-acquisition root, final FastEmbed cache, and
`/tmp/fastembed_cache` are absent. Repository inspection found no R1
acquisition runner or focused runner tests. This is a mandatory checkpoint
blocker because the frozen plan requires a purpose-built runner that is
offline-tested for strict approval binding, request/path limits, create-only
evidence, redaction, malformed metadata, redirects/fallbacks, and STOP paths.

An ad hoc Python expression, direct Hub client call, `curl`, browser request,
or manual evidence record would bypass those requirements. This checkpoint
therefore does not make R1 executable and must not be converted into an
approval artifact.

## Prospective exact approval sentence — not yet actionable

After a purpose-built R1 runner and focused offline tests are implemented, a
fresh checkpoint must bind their SHA-256 identities and revalidate this scope.
Only that fresh checkpoint may present the following sentence as actionable:

```text
I approve R1 for plan m17-fastembed-model-acquisition-20261125-v1, SHA-256 6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569, with scope: R1: resolve the default revision of Qdrant/all-MiniLM-L6-v2-onnx once using read-only Hugging Face metadata; list repository-tree metadata once at the returned immutable commit; retain records only for model.onnx, tokenizer.json, tokenizer_config.json, config.json, special_tokens_map.json, and preprocessor_config.json; persist one bounded create-only R1 identity record; stop without file-content download, cache creation, FastEmbed initialization, A1, A2, or reconstruction.
```

Issuing that sentence against this STOP checkpoint grants no executable
authority. The next safe step is implementation and offline testing of the R1
runner, followed by a fresh approval-ready checkpoint; it is not upstream
access.

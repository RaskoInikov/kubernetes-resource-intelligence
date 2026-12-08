# M17 FastEmbed A1 approval checkpoint V1

Prepared: 2026-11-26  
Checkpoint ID: `m17-fastembed-a1-checkpoint-20261126-v1`  
Status: **READY FOR EXPLICIT A1 APPROVAL — not approved or executed**

This checkpoint binds the minimal isolated-content runner to acquisition plan
`m17-fastembed-model-acquisition-20261125-v1`, SHA-256
`6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569`,
and immutable passing R1 evidence. Preparation used local files, retained
evidence, installed-package source, and offline synthetic responses only. It
did not contact Hugging Face, download content, create approval/evidence/cache
state, initialize FastEmbed or ONNX, or execute A1/A2/reconstruction.

## Bound identities

| Identity | Exact value |
| --- | --- |
| Gate / execution ID | `A1` / `m17-fastembed-a1-20261126-v1` |
| Approval ID | `m17-fastembed-a1-approval-20261126-v1` |
| Plan ID | `m17-fastembed-model-acquisition-20261125-v1` |
| Plan SHA-256 | `6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569` |
| Repository | `Qdrant/all-MiniLM-L6-v2-onnx` |
| Commit | `d13954661f83248295ba75c1ed411eef3b7b936e` |
| R1 canonical evidence SHA-256 | `adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b` |
| R1 evidence-file SHA-256 | `ff4dfe546097cf196ad1e2ab2db41cf09e455c09d46928aafdd2657345cd8c5f` |
| R1 approval-file SHA-256 | `dab44a4891872f2e0a9ad7697e7cc4be5249f4726f273bd8f28a36a738ec814b` |
| Typed core SHA-256 | `3f336531733023b28102d2ec6ef6ab394d8e0921c019337057cc2d96d463bf9e` |
| CLI runner SHA-256 | `a65dc65ed882a24b9c21ba6b3022b4e5fcfd0f99fe1006c0a298cd24a510f896` |
| Core tests SHA-256 | `310d94e9e07365a246ad7c3588403f8ed911f28f5732899079234d6ce95d9d88` |
| Direct-script tests SHA-256 | `ec5a0a44f89a4645d501e3bf61ce0f6bd2d5b290e074f501928da0e1a1fd5887` |
| Approval / evidence schema | `FastEmbedA1Approval` / `FastEmbedA1Evidence` `1.0` |
| Approval path | `.kri-state/model-acquisition/approvals/m17-fastembed-a1-20261126-v1.json` |
| Evidence path | `.kri-state/model-acquisition/evidence/m17-fastembed-a1-20261126-v1.json` |

The approval contract itself requires the exact CLI runner digest. The plan,
R1 approval/evidence, FastEmbed tokenizer/runtime sources, core, runner, and
tests match the identities above. The prospective A1 approval/evidence paths,
owned staging root, admitted cache, and `/tmp/fastembed_cache` are absent.

## Exact five-file acquisition

One foreground execution may issue one GET for each exact file, in this order,
using only the pinned `/resolve/d13954661f83248295ba75c1ed411eef3b7b936e/`
URLs:

| Path | R1 bytes | Required upstream identity |
| --- | ---: | --- |
| `model.onnx` | 90,387,630 | LFS SHA-256 `bbd7b466f6d58e646fdc2bd5fd67b2f5e93c0b687011bd4548c420f7bd46f0c5` |
| `tokenizer.json` | 711,649 | Git blob SHA-1 `4eade387f6f3ade6a663a25642ed27843081a772` |
| `tokenizer_config.json` | 1,412 | Git blob SHA-1 `954add25cc0792a2226b11d8ed5c9c39578084f0` |
| `config.json` | 650 | Git blob SHA-1 `56c8c186de9040d4fea8daac2ca110f9d412bf04` |
| `special_tokens_map.json` | 695 | Git blob SHA-1 `9bbecc17cabbcbd3112c14d6982b51403b264bfa` |

The exact ceiling is five requests and 91,102,036 bytes. Every response is
streamed in 1-MiB chunks with a 120-second request timeout into only:

```text
.kri-state/model-acquisition/staging/m17-fastembed-model-acquisition-20261125-v1/models--Qdrant--all-MiniLM-L6-v2-onnx/snapshots/d13954661f83248295ba75c1ed411eef3b7b936e
```

There is no retry, alternate revision/repository, implicit Hub cache, shared
cache, or FastEmbed downloader. HTTPS redirects are limited to three per file
and the fixed Hugging Face content-host allowlist. Non-200 status, unexpected
host, malformed or mismatched content length, short/long content, transport
failure, or destination collision is a mandatory STOP.

The runner calculates SHA-256 while streaming every file. It requires the ONNX
SHA-256 to equal its R1 LFS identity. For each smaller ordinary Git object it
first recomputes the canonical Git blob SHA-1 from the exact bytes and requires
the R1 identity, then retains the newly calculated content SHA-256. It does not
pretend that a Git blob SHA-1 is a pre-existing content SHA-256. Before PASS it
independently rescans the snapshot, rejects missing/extra paths, symlinks,
non-regular or escaping files, rechecks sizes, and recalculates all five
SHA-256 values.

## Optional preprocessor configuration

R1 explicitly records `preprocessor_config.json` as absent. FastEmbed 0.9.1's
selected `OnnxTextModel` tokenizer path calls `load_tokenizer`, which requires
`tokenizer.json` and `tokenizer_config.json` and does not read
`preprocessor_config.json`; the separate `load_preprocessor` function is not
used by that path. The verified installed sources are:

| Source | SHA-256 |
| --- | --- |
| `fastembed/common/preprocessor_utils.py` | `9961a4ca6ef2b0f29425df3b9cbf7f4d82a1d6534c2b363eac8af589a07b4f8f` |
| `fastembed/text/onnx_text_model.py` | `1d2cf326a32127177cc50290a03ca19727f6551f44b9ec691ed4e926e7dbc5a0` |

The missing file is therefore optional for this exact text-embedding runtime,
excluded from all requests, and never synthesized. Drift in either source is a
mandatory pre-download STOP.

## Evidence, stopping, and exclusions

The runner revalidates the frozen plan, R1 artifacts, commit, path metadata,
and runtime sources before and after acquisition. It requires approval at the
exact path and rejects symlinked roots, pre-existing staging/final/default
cache, or evidence. One bounded canonical-digest envelope is written
create-only. It records exact bytes, upstream checks, all five content
SHA-256 values, request counts, UTC interval, runner/runtime identities,
redacted STOP reasons, and `staging_retained_no_cleanup_authority`. Partial or
failed staging is retained after evidence and cannot be removed under A1.

A1 grants no authority for cache admission, `refs/main`, file deletion or
repair, FastEmbed/ONNX initialization, embedding, A2, Qdrant reconstruction,
service startup, acceptance, Kubernetes/Prometheus/Qdrant access, or mutation
of historical evidence. PASS and STOP both terminate before A2.

The only executable command after exact approval is:

```text
.venv/bin/python scripts/run_m17_fastembed_a1.py --approval .kri-state/model-acquisition/approvals/m17-fastembed-a1-20261126-v1.json
```

## Offline validation

The approval contract validated in memory with the exact identities and scope;
no approval file was written. The direct-script invocation parses from the
repository root without `PYTHONPATH`. Forty-seven focused tests pass with 100%
statement and branch coverage for the A1 core. They cover approval/R1 binding,
the exact five requests and byte ceiling, streaming and post-stream SHA-256,
Git/LFS identities, short/long/altered content, redirects/hosts/status,
transport and storage failure, extra/missing/symlink/escaping snapshot paths,
create-only evidence, cache/staging collisions, redaction, and direct-script
bootstrap. Ruff and strict mypy pass. No external response is used in tests.
The complete offline suite passes with 714 tests and 100% repository statement
and branch coverage.

## Exact approval scope and sentence

The approval contract accepts only this literal scope:

```text
A1: acquire exactly model.onnx, tokenizer.json, tokenizer_config.json, config.json, and special_tokens_map.json once from pinned commit d13954661f83248295ba75c1ed411eef3b7b936e into the exact isolated staging root; enforce the R1 sizes and upstream identities, compute SHA-256 for all five files, persist one bounded create-only A1 manifest, and stop without preprocessor_config.json, cache admission, refs/main, FastEmbed or ONNX initialization, A2, or reconstruction.
```

Exact approval sentence:

```text
I approve A1 for plan m17-fastembed-model-acquisition-20261125-v1, SHA-256 6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569, using R1 evidence SHA-256 adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b and pinned commit d13954661f83248295ba75c1ed411eef3b7b936e, under runner SHA-256 a65dc65ed882a24b9c21ba6b3022b4e5fcfd0f99fe1006c0a298cd24a510f896, with scope: A1: acquire exactly model.onnx, tokenizer.json, tokenizer_config.json, config.json, and special_tokens_map.json once from pinned commit d13954661f83248295ba75c1ed411eef3b7b936e into the exact isolated staging root; enforce the R1 sizes and upstream identities, compute SHA-256 for all five files, persist one bounded create-only A1 manifest, and stop without preprocessor_config.json, cache admission, refs/main, FastEmbed or ONNX initialization, A2, or reconstruction.
```

Without that exact approval, A1 remains unauthorized. Changed identities,
paths, files, byte bounds, requests, cache behavior, or later gates require a
new checkpoint and approval.

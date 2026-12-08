# M17 FastEmbed R1 approval checkpoint V2

Prepared: 2026-11-25  
Checkpoint ID: `m17-fastembed-r1-checkpoint-20261125-v2`  
Status: **READY FOR EXPLICIT R1 APPROVAL — not approved or executed**

This checkpoint binds the implemented metadata-only runner to acquisition plan
`m17-fastembed-model-acquisition-20261125-v1`. Preparation used local file,
contract, and offline test reads only. It did not contact Hugging Face or any
other external service, create an approval/evidence/cache path, download model
content, import or initialize FastEmbed, or execute R1, A1, or A2.

The earlier pre-implementation STOP checkpoint remains byte-identical at
`docs/M17_FASTEMBED_R1_APPROVAL_CHECKPOINT_V1.md`, SHA-256
`71d6baa27247f167d3f0c1ef5ab97c2ac99922277bdc1442b64b31a56cdc066f`.
This V2 checkpoint supersedes only its approval-readiness conclusion.

## Bound identities

| Identity | Exact value |
| --- | --- |
| Gate | `R1` |
| R1 execution ID | `m17-fastembed-r1-20261125-v1` |
| Approval ID | `m17-fastembed-r1-approval-20261125-v1` |
| Plan ID | `m17-fastembed-model-acquisition-20261125-v1` |
| Plan SHA-256 | `6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569` |
| Repository | `Qdrant/all-MiniLM-L6-v2-onnx` |
| Typed core SHA-256 | `c1fc58bff1c619f1610789b72117cd6828bb43b446ae72025bbe5e3d95564809` |
| CLI runner SHA-256 | `9ba12c4d154dc1f9454a929ac255cc12848ef27e41ae697c25c2d05fe4c5630a` |
| Core tests SHA-256 | `994e8c55af7eb639b433ee6b732bd94af70db944e4bbd220afb70d32b3ffa121` |
| Direct-script tests SHA-256 | `eaa654f3fac997c7af97dfb60ffc2b0b99d234fa004092612af619cc64e8a8a9` |
| Approval schema | `FastEmbedR1Approval` `1.0` |
| Evidence/envelope schema | `FastEmbedR1Evidence` / `FastEmbedR1Envelope` `1.0` |
| Approval path | `.kri-state/model-acquisition/approvals/m17-fastembed-r1-20261125-v1.json` |
| Evidence path | `.kri-state/model-acquisition/evidence/m17-fastembed-r1-20261125-v1.json` |

The plan, core, runner, and focused-test bytes match these identities. The
model-acquisition root, approval path, evidence path, staging root, final
FastEmbed cache, and `/tmp/fastembed_cache` are absent.

## Exact bounded R1 scope

The approval contract accepts only this literal scope:

```text
R1: resolve the default revision of Qdrant/all-MiniLM-L6-v2-onnx once using read-only Hugging Face metadata; list repository-tree metadata once at the returned immutable commit; retain records only for model.onnx, tokenizer.json, tokenizer_config.json, config.json, special_tokens_map.json, and preprocessor_config.json; persist one bounded create-only R1 identity record; stop without file-content download, cache creation, FastEmbed initialization, A1, A2, or reconstruction.
```

After exact approval is received, one approval artifact may be created at the
bound approval path. It must contain only schema `1.0`, the exact approval/R1/
plan/repository/gate/scope identities above, the approving actor, and a
timezone-aware receipt timestamp. It must be create-only. Its file SHA-256 is
then bound into the R1 evidence; no prospective approval digest is fabricated.

The only executable command is:

```text
.venv/bin/python scripts/run_m17_fastembed_r1.py --approval .kri-state/model-acquisition/approvals/m17-fastembed-r1-20261125-v1.json
```

## Exact upstream operations

The foreground runner may issue exactly two logical public metadata requests,
once each and in this order:

1. `GET https://huggingface.co/api/models/Qdrant/all-MiniLM-L6-v2-onnx?expand[]=sha`
2. `GET https://huggingface.co/api/models/Qdrant/all-MiniLM-L6-v2-onnx/tree/<returned-40-hex-commit>?recursive=true&expand=true`

The second URL must contain the immutable lowercase 40-hex commit returned by
the first response. Both requests use only `Accept: application/json` and the
fixed non-secret runner user agent. The adapter uses a 15-second timeout, a
1-MiB response limit, no redirect handling, no retry, no authentication, and no
alternate endpoint or mirror. Any redirect, non-200 response, pagination link,
invalid content type/length/JSON, transport failure, rate limit, or tree above
10,000 entries produces STOP evidence. It cannot construct a raw/resolve URL,
Git clone, or LFS/content request.

The tree response is inspected only to select the six permitted records and
reject external-data candidate path names. Persisted evidence contains no
other upstream path. The mandatory paths are `model.onnx`, `tokenizer.json`,
and `tokenizer_config.json`; `config.json`, `special_tokens_map.json`, and
`preprocessor_config.json` must be recorded as present or absent. Present files
require nonnegative sizes and bounded upstream identifiers. R1 metadata cannot
substitute for the content SHA-256 values that only a separately approved A1
may calculate.

## Evidence and fail-closed behavior

The runner revalidates the plan and installed FastEmbed/Hub resolver source
digests before and after the backend call. It refuses to run if any staging,
final, or default FastEmbed cache exists, if its roots are symlinked, if the
approval is not at the exact path, or if evidence already exists.

The one evidence envelope is limited to 128 KiB, canonical-digest bound,
redacted, fsynced, symlink-contained, and created without overwrite. Passing
evidence requires exactly one revision request, one commit-pinned tree request,
exactly six ordered path records, all mandatory paths, no external-data
candidate, and no stop reason. All other authorized executions are `stopped`.
An evidence collision or frozen-input drift stops without overwrite.

R1 PASS or STOP ends the approval. There is no retry, repair, alternate
revision/repository, implicit FastEmbed resolution, or continuation to A1.

## Explicit exclusions

This approval authorizes no:

- model, tokenizer, configuration, Git-object, README, or LFS content fetch;
- staging, final, shared, Hugging Face, or default FastEmbed cache creation;
- FastEmbed import/construction, ONNX session, embedding generation, or model
  byte inspection;
- A1 acquisition, A2 admission, Qdrant reconstruction, service/dependency
  startup, port forwarding, diagnostics, acceptance, inference, evaluation,
  experiment, or Kubernetes/Prometheus/Qdrant/Ollama/FastAPI access; or
- historical artifact mutation, evidence overwrite, retry, cleanup, deletion,
  or remediation.

Only the approved R1 process and the create-only approval/evidence files are
within scope. A1 and A2 require new manifest-bound checkpoints and approvals.

## Offline validation

The exact approval model validated in memory with the identities and literal
scope above; no approval file was written. The documented direct-script
invocation parsed `--help` from the repository root without `PYTHONPATH` or
backend construction.

All 48 focused tests passed with 100% statement and branch coverage for the R1
core. They cover exact request order/URLs/headers, response bounds, redirects,
pagination, transport failures, immutable commits, the six-path filter,
missing/duplicate/malformed paths, external-data candidates, strict approval
binding, cache and symlink preconditions, redaction, create-only evidence,
digest validation, frozen-input drift, direct-script bootstrap, and proof that
importing the R1 module does not import FastEmbed. Ruff and strict mypy passed.

The most recent complete offline suite remains 667 passing tests with 100%
repository statement and branch coverage. No real-service claim is derived
from these recorded/fake metadata tests.

## Exact approval sentence

```text
I approve R1 for plan m17-fastembed-model-acquisition-20261125-v1, SHA-256 6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569, under runner SHA-256 9ba12c4d154dc1f9454a929ac255cc12848ef27e41ae697c25c2d05fe4c5630a, with scope: R1: resolve the default revision of Qdrant/all-MiniLM-L6-v2-onnx once using read-only Hugging Face metadata; list repository-tree metadata once at the returned immutable commit; retain records only for model.onnx, tokenizer.json, tokenizer_config.json, config.json, special_tokens_map.json, and preprocessor_config.json; persist one bounded create-only R1 identity record; stop without file-content download, cache creation, FastEmbed initialization, A1, A2, or reconstruction.
```

Without that exact approval, R1 remains unauthorized and unexecuted. Any
changed plan/runner identity, repository, request, path, write location, retry,
content access, cache behavior, or later gate requires a fresh checkpoint and
approval.

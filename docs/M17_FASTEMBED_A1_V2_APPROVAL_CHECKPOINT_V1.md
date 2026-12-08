# M17 FastEmbed A1 V2 approval checkpoint V1

Prepared: 2026-11-26  
Checkpoint ID: `m17-fastembed-a1-v2-checkpoint-20261126-v1`  
Status: **READY FOR EXPLICIT A1 V2 APPROVAL — not approved or executed**

This checkpoint binds redirect policy 1.1 and a newly versioned runner to plan
`m17-fastembed-model-acquisition-20261126-v2`. Preparation used only local
immutable artifacts, installed source, synthetic responses, and temporary test
directories. It made no network request, downloaded no file, created no
approval/evidence/staging/cache state, and executed no acquisition or A2 gate.

## Bound identities

| Identity | Exact value |
| --- | --- |
| Gate / execution ID | `A1_V2` / `m17-fastembed-a1-20261126-v2` |
| Approval ID | `m17-fastembed-a1-approval-20261126-v2` |
| Plan ID | `m17-fastembed-model-acquisition-20261126-v2` |
| Plan SHA-256 | `20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c` |
| Repository | `Qdrant/all-MiniLM-L6-v2-onnx` |
| Commit | `d13954661f83248295ba75c1ed411eef3b7b936e` |
| R1 canonical/file SHA-256 | `adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b` / `ff4dfe546097cf196ad1e2ab2db41cf09e455c09d46928aafdd2657345cd8c5f` |
| A1 V1 STOP canonical/file SHA-256 | `73cc9d43266ac554ae27382cacc939bfecaa8c5a0f8c5a617255738f0374ffb3` / `8fa5eef22224c4eaf06caaa02e1a1e53f9843b5a1fe346dc847ce0be4e7243be` |
| Redirect policy version / SHA-256 | `1.1` / `1b7f2ffe20db150951f5f12a3abf0b14113a809786d3131d8230b0e5e8d759de` |
| V2 core SHA-256 | `a882f97e115ee73e2d25cc90abf73ecec795213a850d04fd172f26488f4f5823` |
| V2 CLI SHA-256 | `f6bc9403943ee628b748ee87130d8efed00c2e472d8ae0f8f4d6e60c7f2bde39` |
| V2 core tests SHA-256 | `92637a91b5b2715f077ffe008f757eabeb37c7c15498fbed4ae84e7a22fc2e0a` |
| V2 CLI tests SHA-256 | `41639691dc0208c96166976d804856d68be9bfcf949025fc94b6ada778981551` |
| Approval path | `.kri-state/model-acquisition/approvals/m17-fastembed-a1-20261126-v2.json` |
| Evidence path | `.kri-state/model-acquisition/evidence/m17-fastembed-a1-20261126-v2.json` |
| V2 staging root | `.kri-state/model-acquisition/staging/m17-fastembed-model-acquisition-20261126-v2` |

The runner rehashes the plan, R1 approval/evidence, A1 V1 approval/evidence,
consumed V1 core/CLI, V2 CLI, policy 1.1, and selected FastEmbed runtime sources
before and after its backend call. It also requires the retained V1 snapshot to
remain the same empty, non-symlink directory. The V2 approval/evidence/staging
paths and both cache roots are absent.

## Preserved acquisition contract

V2 retains the exact ordered files and byte ceiling:

| Path | Exact bytes | Required upstream identity |
| --- | ---: | --- |
| `model.onnx` | 90,387,630 | LFS SHA-256 `bbd7b466f6d58e646fdc2bd5fd67b2f5e93c0b687011bd4548c420f7bd46f0c5` |
| `tokenizer.json` | 711,649 | Git blob SHA-1 `4eade387f6f3ade6a663a25642ed27843081a772` |
| `tokenizer_config.json` | 1,412 | Git blob SHA-1 `954add25cc0792a2226b11d8ed5c9c39578084f0` |
| `config.json` | 650 | Git blob SHA-1 `56c8c186de9040d4fea8daac2ca110f9d412bf04` |
| `special_tokens_map.json` | 695 | Git blob SHA-1 `9bbecc17cabbcbd3112c14d6982b51403b264bfa` |

The ceiling remains five requests and 91,102,036 bytes. Every request is pinned
to the exact commit, has a 120-second timeout, streams in 1-MiB chunks, and has
no retry or alternate source. ONNX must match its LFS SHA-256. Each small file
must match its Git blob identity before its new content SHA-256 is accepted.
The final snapshot is independently rescanned for exact paths, containment,
regular-file status, size, and all five SHA-256 values.

`preprocessor_config.json` remains optional, absent, unrequested, and
unfabricated. V2 cannot write the admitted cache or `refs/main`, initialize
FastEmbed/ONNX, embed content, execute A2, or reconstruct Qdrant.

## Redirect policy 1.1 integration

Each request starts at the exact commit-pinned Hub URL with no authorization.
The runner allows at most three redirects and one external signed-content DNS
hostname selected by the first off-Hub transition. It rejects HTTP, credentials,
fragments, IP literals, invalid DNS, nonstandard ports, authorization leakage,
an unauthorized source, a second external host, and an unselected final host.
The per-request policy object validates the response's final URL before the
body is opened. Failures retain only categorical redacted reason codes.

The selected redirect host never becomes an integrity authority; every original
size and digest gate remains mandatory.

## Evidence, stopping, and exclusions

The approval contract accepts only the exact plan, runner, policy, R1/V1
lineage, manifest, total, and literal scope below. A future exact approval file
must be create-only. V2 evidence is bounded, fsynced, canonical-digest bound,
create-only, and isolated from V1. PASS or STOP consumes the approval and ends
authority. Partial V2 staging is retained without implicit cleanup authority.

No approval permits retry, V1 cleanup, cache admission, A2, model loading,
service startup, Qdrant reconstruction, Kubernetes access, or historical
artifact mutation. Each requires a separate plan/checkpoint where applicable.

The only executable command after exact approval is:

```text
.venv/bin/python scripts/run_m17_fastembed_a1_v2.py --approval .kri-state/model-acquisition/approvals/m17-fastembed-a1-20261126-v2.json
```

## Offline validation

The exact approval contract validates in memory, and the documented direct CLI
parses from the repository root without `PYTHONPATH`. Sixty-one focused V2,
redirect, and CLI tests pass with 100% statement and branch coverage. They cover
all policy 1.1 transitions, exact approval and lineage, separate V1/V2 paths,
five-file PASS, LFS/Git/digest failures, byte/response/transport failures,
snapshot validation, cache/postcondition boundaries, create-only evidence, and
direct-script behavior using synthetic inputs only.

The complete offline repository suite passes with 775 tests and 100% statement
and branch coverage. Ruff, formatting, strict mypy for 89 source files, and
`git diff --check` pass. The exact approval validates in memory, all frozen
inputs and preconditions pass against the real repository, and every prospective
V2 output/cache path remains absent. No passing mock is represented as live
integration evidence.

## Exact approval scope and sentence

Literal scope:

```text
A1 V2: acquire exactly model.onnx, tokenizer.json, tokenizer_config.json, config.json, and special_tokens_map.json once from pinned commit d13954661f83248295ba75c1ed411eef3b7b936e into the exact V2 isolated staging root under redirect policy 1.1; enforce the R1 sizes and upstream identities, compute SHA-256 for all five files, persist one bounded create-only V2 manifest, preserve all V1 artifacts, and stop without preprocessor_config.json, cache admission, refs/main, FastEmbed or ONNX initialization, A2, or reconstruction.
```

Exact approval sentence:

```text
I approve A1 V2 for plan m17-fastembed-model-acquisition-20261126-v2, SHA-256 20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c, using R1 evidence SHA-256 adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b and retained A1 V1 STOP evidence SHA-256 73cc9d43266ac554ae27382cacc939bfecaa8c5a0f8c5a617255738f0374ffb3, under redirect policy 1.1 SHA-256 1b7f2ffe20db150951f5f12a3abf0b14113a809786d3131d8230b0e5e8d759de and runner SHA-256 f6bc9403943ee628b748ee87130d8efed00c2e472d8ae0f8f4d6e60c7f2bde39, with scope: A1 V2: acquire exactly model.onnx, tokenizer.json, tokenizer_config.json, config.json, and special_tokens_map.json once from pinned commit d13954661f83248295ba75c1ed411eef3b7b936e into the exact V2 isolated staging root under redirect policy 1.1; enforce the R1 sizes and upstream identities, compute SHA-256 for all five files, persist one bounded create-only V2 manifest, preserve all V1 artifacts, and stop without preprocessor_config.json, cache admission, refs/main, FastEmbed or ONNX initialization, A2, or reconstruction.
```

Without that exact approval, V2 remains unauthorized and unexecuted. Any changed
identity, path, request, policy, byte gate, cleanup, or later operation requires
a new checkpoint and approval.

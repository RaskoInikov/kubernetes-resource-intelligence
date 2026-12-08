# M17 FastEmbed A2 approval checkpoint V1

Prepared: 2026-11-26  
Checkpoint ID: `m17-fastembed-a2-checkpoint-20261126-v1`  
Status: **READY FOR EXPLICIT A2 APPROVAL — not approved or executed**

This checkpoint authorizes only admission of the successful immutable A1 V2
snapshot into the previously absent repository-local FastEmbed cache. It was
prepared offline. No cache was admitted, no model was imported or initialized,
no embedding was generated, and no service or Qdrant operation ran.

## Exact lineage and implementation identities

| Identity | Exact value |
| --- | --- |
| Plan ID / SHA-256 | `m17-fastembed-model-acquisition-20261126-v2` / `20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c` |
| A2 execution / approval ID | `m17-fastembed-a2-20261126-v1` / `m17-fastembed-a2-approval-20261126-v1` |
| A1 V2 canonical evidence SHA-256 | `c6f71b0db906adedb39c7581635fc62ddd61b797e1d4501b38bc08f415586f3f` |
| A1 V2 evidence file SHA-256 | `62351cc46097bf7ec4fa376a8e7a0a883d1ec3bbf5cf56aa7b897066371a2ca5` |
| Repository / commit | `Qdrant/all-MiniLM-L6-v2-onnx` / `d13954661f83248295ba75c1ed411eef3b7b936e` |
| A2 core SHA-256 | `10b3779991ded3f5ba4b0fcb7d52a224e8548c1ede732163bc520ccd8b003e77` |
| A2 CLI SHA-256 | `570eb30283c51a9223da67a8caad841ad13f8abe6bdae5920f0d6c57e0906410` |
| Approval path | `.kri-state/model-acquisition/approvals/m17-fastembed-a2-20261126-v1.json` |
| Evidence path | `.kri-state/model-acquisition/evidence/m17-fastembed-a2-20261126-v1.json` |
| Source staging root | `.kri-state/model-acquisition/staging/m17-fastembed-model-acquisition-20261126-v2` |
| Final cache root | `.kri-state/model-cache/fastembed-0.9.1` |

The approved five-file tuple is:

| Path | Bytes | SHA-256 |
| --- | ---: | --- |
| `model.onnx` | 90,387,630 | `bbd7b466f6d58e646fdc2bd5fd67b2f5e93c0b687011bd4548c420f7bd46f0c5` |
| `tokenizer.json` | 711,649 | `851ca67100d372ca3ae031a6abd168f53489eebfd7d89523f35c5c9b4d372c3c` |
| `tokenizer_config.json` | 1,412 | `abda01c8c14c5151ae498aceb30db406d6b91242c394fd88d3b6fd5a63a101e6` |
| `config.json` | 650 | `1b4d8e2a3988377ed8b519a31d8d31025a25f1c5f8606998e8014111438efcd7` |
| `special_tokens_map.json` | 695 | `5d5b662e421ea9fac075174bb0688ee0d9431699900b90662acd44b2a350503a` |

## Allowed mutation and compatibility verification

After exact approval, the runner may perform this sequence once:

1. Revalidate the plan, A1 V2 envelope/file digests, core/CLI identities,
   FastEmbed 0.9.1 resolver/registry source identities, the exact regular-file
   path set, sizes, and SHA-256 values.
2. Require the final cache and A2 evidence paths absent and reject symlinked or
   escaping paths.
3. Create only
   `models--Qdrant--all-MiniLM-L6-v2-onnx/refs/main` in the owned staging root,
   containing the exact pinned commit with no newline.
4. Atomically rename the complete staging root to the absent final cache root.
   No existing path may be overwritten.
5. Statically validate the resulting layout against the exact FastEmbed 0.9.1
   registry and local-only Hugging Face snapshot convention, then rehash every
   admitted file and persist one bounded create-only A2 evidence envelope.

Static compatibility validation does not import FastEmbed, create an ONNX
session, resolve upstream metadata, or execute a probe embedding. Runtime model
construction remains inside a later separately approved Q1 synchronization.
Offline checkpoint validation additionally built the prospective layout from
hard links to all five retained files and resolved it through the installed
Hugging Face Hub client with `local_files_only=True`. Resolution returned the
exact pinned snapshot and file set while `fastembed` remained unimported; no
network request or persistent cache write occurred.

If admission has occurred and a later check fails, the admitted cache is
retained and marked STOP. A2 has no deletion, rollback, quarantine, repair, or
retry authority. It cannot modify R1/A1 evidence, the V1 snapshot, shared
caches, `/tmp/fastembed_cache`, Qdrant data, services, or Kubernetes resources.

## Exact command and approval scope

The only executable command after exact approval is:

```text
.venv/bin/python scripts/run_m17_fastembed_a2.py --approval .kri-state/model-acquisition/approvals/m17-fastembed-a2-20261126-v1.json
```

Literal scope:

```text
A2: revalidate the immutable passing A1 V2 evidence and five staged files; write only refs/main in the owned staging root; atomically rename that complete root to .kri-state/model-cache/fastembed-0.9.1; statically verify the exact FastEmbed 0.9.1 offline cache layout; persist one bounded create-only A2 evidence record; stop without model initialization, embedding, Qdrant access, A1 retry, reconstruction, service startup, or cleanup.
```

Exact approval sentence:

```text
I approve A2 for plan m17-fastembed-model-acquisition-20261126-v2, SHA-256 20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c, using passing A1 V2 evidence SHA-256 c6f71b0db906adedb39c7581635fc62ddd61b797e1d4501b38bc08f415586f3f and evidence-file SHA-256 62351cc46097bf7ec4fa376a8e7a0a883d1ec3bbf5cf56aa7b897066371a2ca5, under core SHA-256 10b3779991ded3f5ba4b0fcb7d52a224e8548c1ede732163bc520ccd8b003e77 and CLI SHA-256 570eb30283c51a9223da67a8caad841ad13f8abe6bdae5920f0d6c57e0906410, with scope: A2: revalidate the immutable passing A1 V2 evidence and five staged files; write only refs/main in the owned staging root; atomically rename that complete root to .kri-state/model-cache/fastembed-0.9.1; statically verify the exact FastEmbed 0.9.1 offline cache layout; persist one bounded create-only A2 evidence record; stop without model initialization, embedding, Qdrant access, A1 retry, reconstruction, service startup, or cleanup.
```

Q1 remains unauthorized until A2 executes successfully and its new canonical
and file SHA-256 identities are bound into the subsequent checkpoint.

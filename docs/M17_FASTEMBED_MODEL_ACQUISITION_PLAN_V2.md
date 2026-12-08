# M17 FastEmbed model acquisition plan V2

Prepared: 2026-11-26  
Plan ID: `m17-fastembed-model-acquisition-20261126-v2`  
Status: **PLANNED — no approval or execution**

## Purpose and immutable lineage

V2 minimally revises only the A1 redirect boundary from policy 1.0 to verified
policy 1.1. It preserves repository `Qdrant/all-MiniLM-L6-v2-onnx`, immutable
commit `d13954661f83248295ba75c1ed411eef3b7b936e`, passing R1 canonical evidence
SHA-256 `adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b`,
the five-file manifest, byte limits, integrity requirements, and later A2/Q1
separation from plan V1.

Consumed A1 V1 evidence remains immutable and `stopped`, with canonical digest
`73cc9d43266ac554ae27382cacc939bfecaa8c5a0f8c5a617255738f0374ffb3` and
file SHA-256 `8fa5eef22224c4eaf06caaa02e1a1e53f9843b5a1fe346dc847ce0be4e7243be`.
Its empty staging snapshot is retained without cleanup authority and is not
reused, moved, or removed by V2.

## Exact A1 V2 manifest

| Path | Exact bytes | Required upstream identity |
| --- | ---: | --- |
| `model.onnx` | 90,387,630 | LFS SHA-256 `bbd7b466f6d58e646fdc2bd5fd67b2f5e93c0b687011bd4548c420f7bd46f0c5` |
| `tokenizer.json` | 711,649 | Git blob SHA-1 `4eade387f6f3ade6a663a25642ed27843081a772` |
| `tokenizer_config.json` | 1,412 | Git blob SHA-1 `954add25cc0792a2226b11d8ed5c9c39578084f0` |
| `config.json` | 650 | Git blob SHA-1 `56c8c186de9040d4fea8daac2ca110f9d412bf04` |
| `special_tokens_map.json` | 695 | Git blob SHA-1 `9bbecc17cabbcbd3112c14d6982b51403b264bfa` |

The total byte ceiling is exactly 91,102,036. `preprocessor_config.json` remains
R1-absent and optional for the frozen FastEmbed 0.9.1 text tokenizer path; V2
does not request or fabricate it.

## Versioned paths and identities

- A1 execution ID: `m17-fastembed-a1-20261126-v2`
- approval ID: `m17-fastembed-a1-approval-20261126-v2`
- approval path:
  `.kri-state/model-acquisition/approvals/m17-fastembed-a1-20261126-v2.json`
- evidence path:
  `.kri-state/model-acquisition/evidence/m17-fastembed-a1-20261126-v2.json`
- staging root:
  `.kri-state/model-acquisition/staging/m17-fastembed-model-acquisition-20261126-v2`
- snapshot root:
  `models--Qdrant--all-MiniLM-L6-v2-onnx/snapshots/d13954661f83248295ba75c1ed411eef3b7b936e`
- unchanged future admitted cache:
  `.kri-state/model-cache/fastembed-0.9.1`

All V2 output paths must be absent before execution. V1 approval, evidence, and
staging paths must exist with their frozen identities and must remain unchanged
before and after any future V2 run.

## Redirect policy 1.1

The initial GET for each file is the exact commit-pinned Hugging Face URL. At
most three redirects are permitted. After zero or more exact trusted-host
redirects, the first off-Hub transition may select one external signed-content
DNS hostname. HTTPS, no credentials, no fragment, no IP literal, standard port,
no authorization leakage, and a single external-host identity are mandatory.
Later redirects may remain on that host or return to an exact trusted host; a
different external host is a mandatory STOP. Final response validation accepts
only an exact trusted host or the selected external host.

Redirect failures retain bounded categorical reason codes without signed URLs,
queries, credentials, or hostnames. Redirect authorization never establishes
content trust.

## Acquisition and integrity gates

A separately approved A1 V2 runner may perform one acquisition with at most
five file GETs, one per manifest path in order, no retry, no alternate mirror,
and no implicit FastEmbed/Hub cache. Each request has a 120-second timeout and
streams at most its exact R1 size in 1-MiB chunks to a create-only partial file
under the V2 snapshot.

The ONNX content SHA-256 must equal its R1 LFS identity. Each smaller file must
recompute and match its R1 Git blob SHA-1 before its content SHA-256 is accepted.
Before PASS, the runner independently rescans the snapshot, rejects missing or
extra paths, symlinks, escaping/non-regular files, and size drift, and recomputes
all five SHA-256 values. All completed file digests are retained in a bounded,
canonical, create-only evidence envelope.

Any approval, plan, R1, V1 STOP, runner, redirect-policy, source-runtime,
precondition, transport, response, byte, identity, snapshot, evidence, or cache
mismatch is a mandatory STOP. Partial V2 staging is retained with no cleanup
authority after evidence persistence.

## Approval gates and exclusions

A1 V2 requires a new runner-bound checkpoint and exact approval. Approval
authorizes only the new V2 approval artifact, one V2 acquisition, its isolated
staging writes, and one create-only V2 evidence artifact. PASS and STOP both
terminate the authority.

A1 V2 grants no authority to modify or delete V1/R1 artifacts, admit the cache,
write `refs/main`, initialize FastEmbed or ONNX, embed text, run A2, reconstruct
Qdrant, start services, access Kubernetes/Prometheus/Qdrant, or run acceptance.
A2 remains a separate future checkpoint bound to every passing V2 digest and is
not approval-ready in this plan.

## Offline validation required before checkpoint

The new core and direct CLI must be bound by SHA-256 and tested without network
access. Tests must cover exact approval/plan/R1/V1 binding, separate paths,
create-only evidence, all policy-1.1 redirect PASS/STOP branches, five-file
ordering and byte ceilings, LFS/Git/SHA-256 verification, malformed/short/long
responses, snapshot containment, cache exclusions, direct-script bootstrap,
and proof that no import or test initializes FastEmbed or performs I/O outside
temporary directories. Only after all repository offline checks pass may a
checkpoint present an approval sentence.

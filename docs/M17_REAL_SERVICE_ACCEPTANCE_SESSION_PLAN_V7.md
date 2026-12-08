# M17 bounded real-service acceptance session V7

Prepared: 2026-11-29  
Plan ID: `m17-real-service-acceptance-20261129-v7`  
Status: **FROZEN — one explicit session authorization required**

## Scope

One create-only session authorization covers ordered D1, G1, G2, and G3. The
existing runners execute each stage once, derive internal stage records from the
session authorization, bind each later gate to actual prior PASS evidence, and
stop without retry on any failure.

The bounded session permits only owned Prometheus and Qdrant dependency startup,
G1 readiness, G2 read-only workload/metrics/RAG/artifact/lineage integration and
isolated durable-operation recovery, G3 readback and ownership-bound cleanup,
and one immutable final `AcceptanceReport`. Kubernetes mutation, experiments,
model acquisition, knowledge synchronization, LLM generation, unrelated
infrastructure changes, and retained-data deletion remain prohibited.

## V6 correction

V6 produced valid G1 PASS and mandatory G2 STOP evidence. Every G2 action and
recovery check passed except `artifacts_match`: the real-service adapter required
the complete lineage graph to have no issues, despite all 15 issues matching the
compatibility manifest's exact nonblocking historical exceptions. V7 reuses the
existing compatibility validator's artifact/lineage checks. It passes only when
required artifacts and edges match and the live issue set exactly equals the
frozen historical exception fingerprints; missing, changed, or undeclared issues
remain mandatory failures. All V5/V6 records stay immutable and are revalidated.

## Fail-closed behavior

The session validates the exact plan, scope, Q1 and D1 identities, runners,
admitted cache, compatibility manifest, passing offline acceptance report, and
retained historical evidence. Approval and evidence paths are create-only. It
cleans up only its owned API, Prometheus port-forward, and retained Qdrant
processes and requires loopback ports 8000, 18017, 9090, and 6334 to be free.

## Frozen implementation

- D1 procedure SHA-256:
  `3a6d42bcdcd0b9e0de95f42596a16c5394f3099c6006e2e7d8b5efc72d5ab056`
- D1 runner SHA-256:
  `3a7c19ff8eac835282e81a1d640e194d502fe630cf219219728e9fb6678b3b4b`
- acceptance runner SHA-256:
  `619288dfd8882bd4c996b2dcfc87563a94dca5f02b1249b4ea85f662ce955058`
- Q1 V3 canonical/file SHA-256:
  `13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55` /
  `e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867`
- V6 G1 PASS canonical/file SHA-256:
  `9ab0359d26f938edc2db596fff050fe0d575af74b95ab14643b45ae7c813e875` /
  `631896d71aa1a8faa3af59d128fd336fb452be4aa287d401801f316b09a7b406`
- V6 G2 STOP canonical/file SHA-256:
  `9303172c5a77ba1c5f8c82c9b30f8911f5b585b560f0981cc8898e3b197c1359` /
  `f582db4d6b4488a18425e3575a9388e8f2d62059c877d34617e1e7e31705054e`

The session uses `.kri-state/acceptance-real/` with session ID and report ID
`m17-real-service-acceptance-20261129-v7`, fresh D1 `20261129-v2-r4` paths,
and the existing loopback dependency bindings.

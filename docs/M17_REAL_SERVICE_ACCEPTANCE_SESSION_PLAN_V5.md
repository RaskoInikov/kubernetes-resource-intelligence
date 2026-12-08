# M17 bounded real-service acceptance session V5

Prepared: 2026-11-29  
Plan ID: `m17-real-service-acceptance-20261129-v5`  
Status: **FROZEN — one explicit session authorization required**

## Scope

One create-only session authorization covers the ordered D1, G1, G2, and G3
stages. The existing D1 and real-acceptance runners execute each stage once.
Later stages run only after the immediately preceding stage produces valid PASS
evidence. The coordinator derives separate internal stage records from the
session authorization and binds G2/G3 to the actual canonical hashes produced
by G1/G2. Derived records are not represented as additional user approvals.

The session performs only:

1. D1 startup of one owned Prometheus port-forward and the retained Qdrant
   container, with the existing readiness, identity, Q1, collection, and M6
   checks.
2. G1 bounded readiness using one owned local FastAPI process.
3. G2 bounded workload/metrics reads, retained-evidence RAG retrieval using the
   admitted offline FastEmbed cache, artifact/lineage reads, and isolated
   durable-operation recovery.
4. G3 cleanup/readback, ownership-bound D1 shutdown, and one immutable final
   `AcceptanceReport`.

Kubernetes mutation, experiment execution, model acquisition, knowledge
synchronization, LLM generation, retry, repair, unrelated infrastructure
change, and deletion of retained data or historical evidence remain prohibited.

## Fail-closed behavior

The session validates the exact plan, session scope, Q1 evidence, D1 procedure,
D1 runner, acceptance runner, admitted cache, compatibility manifest, offline
acceptance report, and all retained historical identities before or during the
applicable stage. Approval and evidence paths are create-only.

Any STOP or exception prevents every later stage. The coordinator stops only
its owned API process, exact D1 port-forward, and retained Qdrant container,
requires loopback ports 8000, 18017, 9090, and 6334 free, preserves both Qdrant
collections and every immutable artifact, and never retries.

## Frozen implementation

- D1 procedure SHA-256:
  `3a6d42bcdcd0b9e0de95f42596a16c5394f3099c6006e2e7d8b5efc72d5ab056`
- D1 runner SHA-256:
  `02c8de22ad6cd346a3b6859a4adfbdcbf3dd475bf2c0dff6f3c8693cd7493f7e`
- acceptance runner SHA-256:
  `c13080e7228db9b89bc68ff40033e9a8ea73e32d87827136e6ecd93baff54ce3`
- Q1 V3 canonical/file SHA-256:
  `13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55` /
  `e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867`
- V4 G2 STOP canonical/file SHA-256:
  `d97fca3270e42166167d45fd4b2506e4f62d59aecdec994ff2c2917a795ef400` /
  `07e2546f7e867370de0ca3c58ad14a60c5af66f89ed8434c91af6cbfa0604c2e`

The session uses the create-only root
`.kri-state/acceptance-real/m17-real-service-acceptance-20261129-v5/`, the
fresh D1 `20261129-v2-r2` paths, loopback dependency URLs, and final report ID
`m17-real-service-acceptance-20261129-v5`.

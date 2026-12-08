# M17 Qdrant Q1 V3 verification plan

Prepared: 2026-11-27  
Plan ID: `m17-qdrant-knowledge-verification-20261127-v3`  
Status: **FROZEN — separate Q1 V3 approval required**

## Purpose

Seal passing Q1 evidence for the exact 26-point `kubernetes_knowledge`
collection already created by the consumed Q1 V2 synchronization. Q1 V3 is
verification-only: it performs no embedding, synchronization, upsert, delete,
repair, download, Kubernetes operation, dependency restoration, or acceptance
gate.

## Frozen prerequisites

- passing A2 canonical SHA-256
  `e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da`;
- consumed Q1 V2 STOP canonical SHA-256
  `28292e5c5149fcffed85d5f6d6a65acbeb0b1d26ee27eaf1586dcc55718633e9`;
- passing synchronization diagnostic canonical SHA-256
  `333c77093da87014a411c8bb8305e54c2d54069ddc664fb5dbe904c6accdf3f7`;
- expected target snapshot SHA-256
  `38fe34be3f93094753696c7efa640ac61c0941c930abab5b357018266d43ebf2`;
- protected M6 snapshot SHA-256
  `efe659a2a141705004aee4a956e9e39fe8ff9344472761c6aee405fc60fa2a1d`;
- retained container `kic-m6-qdrant`, ID
  `dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b`,
  pinned image
  `qdrant/qdrant@sha256:12364fe851b9f17356fc88189fc06d1b521262e04659ec7345975b00c9246a10`,
  volume `kic_m6_qdrant_data`, and loopback binding `127.0.0.1:6334`.

Every immutable file identity, the admitted five-file model cache, the frozen
M7/M8 source identity, and the deterministic 26-point manifest must be
revalidated before container startup.

## Approved execution boundary

After a separate approval bound to the exact plan, core, and CLI identities:

1. Require ports 6333 and 6334 free and the exact retained container exited.
2. Start only that container and apply readiness policy 2.0.
3. Read and validate the complete `kubernetes_knowledge` snapshot: 384
   dimensions, Cosine distance, exactly 26 deterministic point IDs, normalized
   finite vectors, exact payloads, all M8 references, and the frozen snapshot
   digest.
4. Read and require the complete `kubernetes_incident_knowledge_m6` snapshot
   digest unchanged.
5. Stop only the owned container, verify ports free, and persist one bounded
   create-only Q1 V3 evidence record.

Any mismatch is a mandatory STOP. Q1 V3 cannot synchronize, repair, retry,
delete, initialize FastEmbed, start other services, access Kubernetes or
Prometheus, or execute D1 or M17 G1–G3.


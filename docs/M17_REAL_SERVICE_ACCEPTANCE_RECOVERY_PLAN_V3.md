# M17 real-service acceptance recovery plan V3

Prepared: 2026-11-26  
Plan ID: `m17-real-service-acceptance-20261126-v3`  
Status: **FROZEN — Q1 V3 and D1 passed; separate G1 approval required**

## Objective

Complete the two still-unverified real-service acceptance criteria without
rerunning offline acceptance, inference, or Kubernetes experiments. V3 keeps
the V2 G1–G3 contracts and fail-closed action ordering, adds passing Q1/D1 as
explicit dependency preconditions, and uses the retained Qdrant binding through
`KRI_QDRANT_URL=http://127.0.0.1:6334`.

This is a fresh plan. V1 and V2 are terminated historical attempts and cannot
be retried or rewritten. In particular V2 P1 passed but G1 stopped; its approval
SHA-256 is
`deae81b8789c9e761df5aa23fda9128271a3a91f9a4852c29d108037dcb51019`
and its G1 evidence file SHA-256 is
`90c959f5de880307b8f9c3b7ab6bcc6a89b0a53ca64d8b53ab90b9b8994e10ea`.

## Reused immutable evidence

V3 must revalidate, not regenerate:

- offline report `m17-offline-20261119-02`, canonical SHA-256
  `8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091`,
  with all ten offline checks passing;
- compatibility manifest `m17-backend-compatibility-v1-1`, canonical SHA-256
  `c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62`;
- the M12, M13, M14 policy-1.1, and recovery artifacts frozen by V2;
- V1 plan/approval/STOP/result identities frozen by V2;
- V2 plan SHA-256
  `58134428bac8a17b11cf189ab61d9944377ca178902b12372cb2c7fb38557a57`,
  approval, P1 record, G1 STOP evidence, and result record; and
- eventual passing Q1 and D1 evidence with exact canonical/file identities.

The bound passing identities are:

- Q1 V3 canonical/file SHA-256
  `13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55` /
  `e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867`;
- D1 canonical/file SHA-256
  `d158416533b4fe7d4e8848d8df19b6e9630aedba3c07f3a02ae048b41cf3f51f` /
  `1bcd91ff4059f3499f33afaf46f67022f5007df6caff4c52ab99db8ab537745e`.

Any mismatch is a mandatory STOP. The new contained root is
`.kri-state/acceptance-real/m17-real-service-acceptance-20261126-v3/` and is
create-only.

## Implementation gate G0

The current runner is intentionally bound to V2 and its consumed contained
root. Before live V3 execution, an offline-only versioned binding must freeze
this plan's final file SHA-256, the Q1/D1 evidence identities, the V3 contained
root, and process-local dependency URLs. It must preserve the existing action
allowlists, bounded diagnostics, safety checks, approval chaining, durable
operation recovery, and report contracts. Focused fake/recorded tests must
cover missing or stopped Q1/D1 evidence, endpoint drift, owned-process cleanup,
and all prior V2 regressions. G0 authorizes no service or external access.

## G1 — bounded readiness

After separate G1 approval and a live, passing D1 session:

1. Start exactly one repository-root `.venv/bin/kri-api` process on
   `127.0.0.1:8000`, inheriting only the frozen normal settings plus
   `KRI_PROMETHEUS_URL=http://127.0.0.1:9090` and
   `KRI_QDRANT_URL=http://127.0.0.1:6334`.
2. Execute the unchanged ordered G1 read-only sequence once: frozen evidence,
   one `/healthz`, one `/readyz`, Kubernetes baseline with exact per-Pod restart
   counts, independent Prometheus readiness, Qdrant readiness and collection
   metadata, and retained Ollama model identity.
3. Require every existing G1 mandatory check, exact 384/Cosine/26-point Qdrant
   metadata, no active load Job, and no restart ambiguity or increase during
   the gate.
4. Persist create-only G1 evidence, stop only the owned API process, and stop
   for G2 approval. A STOP cannot authorize G2.

G1 performs no inference, Qdrant/Prometheus write, Kubernetes mutation,
port-forward creation, dependency repair, or retry.

## G2 — integration and durable recovery

After approval bound to passing V3 G1 evidence, execute the unchanged bounded
V2 G2 action sequence exactly once: readiness identity replay, workload GET,
one at-most-60-second idle metrics range query, one RAG evidence read using the
retained analysis, artifact/catalog/lineage reads, and one synthetic isolated
operation recovery/reconciliation. No LLM generation, synchronization,
experiment, mutation header, or Kubernetes write is allowed. Persist G2
evidence and stop for G3 approval; a STOP cannot be repaired in place.

## G3 — cleanup and final report

After approval bound to both passing G1 and G2 evidence, execute the unchanged
G3 cleanup/readback sequence. Stop only acceptance-owned API processes and
remove only V3 transient operation state allowed by the contract. Recheck the
Kubernetes baseline, dependency identities, Qdrant collection metadata, and
artifact integrity. Then perform the D1 ownership-bound shutdown and require
ports 8000, 9090, and 6334 free. Preserve both Qdrant collections and all
immutable evidence.

Only a complete passing G1/G2/G3 chain may create a fresh immutable
`AcceptanceReport` that reuses the passing offline checks and changes
`real_service_suite` and `real_cleanup` to passing fresh-real evidence.

## Current approval boundary

Q1 V3 and D1 passed. The V3 runner binding must validate their exact identities,
the process-local dependency URLs, and this plan digest before G1. G1 remains a
separately approved live gate; its approval does not imply G2 or G3 approval.

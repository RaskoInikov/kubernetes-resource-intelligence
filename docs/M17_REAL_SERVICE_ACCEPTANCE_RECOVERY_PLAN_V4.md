# M17 real-service acceptance recovery plan V4

Prepared: 2026-11-29  
Plan ID: `m17-real-service-acceptance-20261129-v4`  
Status: **FROZEN — fresh D1 passed; separate G1 approval required**

## Objective

Complete the two remaining real-service acceptance criteria without rerunning
offline acceptance, inference, synchronization, or Kubernetes experiments. V4
reuses the V3 G1–G3 contracts and action ordering after the original D1-owned
processes exited between G1 and G2. V3 remains immutable and terminated; its G2
approval and evidence were never created.

## Reused immutable evidence

V4 revalidates rather than regenerates:

- offline report `m17-offline-20261119-02`, canonical SHA-256
  `8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091`;
- compatibility manifest `m17-backend-compatibility-v1-1`, canonical SHA-256
  `c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62`;
- all M12–M14 and V1/V2 artifacts already frozen by V3;
- V3 plan SHA-256
  `62be2feaa29a1c828e08d3cf55de49676a18487e830e584f7240cb6449fdb079`;
- V3 G1 approval/evidence file SHA-256
  `89b9dca48ce87495b632316ea2728075e64f47d652974db156e5ec8175f1c7e9` /
  `e7537ebb40183965fe281a4637579f3d51b65f20b09602acb47f6e383cbda7c2`;
- Q1 V3 canonical/file SHA-256
  `13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55` /
  `e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867`;
- expired D1 canonical/file SHA-256
  `d158416533b4fe7d4e8848d8df19b6e9630aedba3c07f3a02ae048b41cf3f51f` /
  `1bcd91ff4059f3499f33afaf46f67022f5007df6caff4c52ab99db8ab537745e`;
  and
- fresh D1 canonical/file SHA-256
  `419835066b53cb494dbb9f3d245af1f3911b8892c3e39a06da754eaccebf7a8e` /
  `76c8a94f4ff1a6039f0ae0ef1c8966871c0247db1a12ef7b61b6700072a9be5c`.

Any mismatch is a mandatory STOP. V4 uses the create-only contained root
`.kri-state/acceptance-real/m17-real-service-acceptance-20261129-v4/` and the
existing real-acceptance runner with process-local dependency URLs
`http://127.0.0.1:9090` and `http://127.0.0.1:6334`.

## G1 — bounded readiness

After separate G1 approval, start exactly one repository-root
`.venv/bin/kri-api` process on `127.0.0.1:8000`. Execute the unchanged ordered
read-only sequence once: frozen evidence, `/healthz`, `/readyz`, Kubernetes
baseline and restart counts, Prometheus readiness, Qdrant readiness and exact
384/Cosine/26-point collection metadata, and retained Ollama identity. Require
no active load Job or restart ambiguity/increase. Persist create-only evidence,
stop only the owned API process, and stop for G2 approval.

G1 performs no inference, Qdrant or Prometheus write, Kubernetes mutation,
port-forward creation, dependency repair, or retry.

## G2 — integration and durable recovery

After separate approval bound to passing V4 G1 evidence, execute the unchanged
bounded sequence once: readiness identity replay, workload GET, one at-most
60-second idle metrics range query, one retained-analysis RAG evidence read,
artifact/catalog/lineage reads, and one isolated synthetic durable-operation
recovery and reconciliation. No LLM generation, synchronization, experiment,
mutation header, or Kubernetes write is allowed. Persist create-only evidence
and stop for G3 approval.

## G3 — cleanup and final report

After separate approval bound to passing V4 G1 and G2 evidence, execute the
unchanged cleanup/readback sequence. Stop only acceptance-owned API processes
and remove only V4 transient operation state allowed by the contract. Recheck
the Kubernetes baseline, dependency identities, Qdrant collection metadata,
and artifact integrity. Perform ownership-bound shutdown of the fresh D1
port-forward and retained Qdrant container, requiring ports 8000, 9090, and
6334 free while preserving both collections and every immutable artifact.

Only a complete passing G1/G2/G3 chain may create a fresh immutable
`AcceptanceReport` that reuses passing offline checks and records fresh-real
passing evidence for `real_service_suite` and `real_cleanup`.

## Approval boundary

Fresh D1 passed. G1, G2, and G3 remain separately approved live gates; approval
of one gate never implies approval of a later gate.

# M17 D1 dependency restoration approval checkpoint V2

Prepared: 2026-11-27  
Status: **READY FOR EXPLICIT D1 APPROVAL — not executed**

## Immutable identity

- procedure SHA-256:
  `3a6d42bcdcd0b9e0de95f42596a16c5394f3099c6006e2e7d8b5efc72d5ab056`;
- passing Q1 V3 canonical/file SHA-256:
  `13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55` /
  `e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867`;
- D1 runner SHA-256:
  `e9af634d9f97882ad7813fe674bfdafaf22d27c6c5f48da3d69eb93e2e7bcc83`;
- Prometheus manifest SHA-256:
  `4e789d0b0d9ff4b5eea92a6f2ebaf5313744e2df560f45bf04b9cc93a5530de3`.

## Exact command after approval

```text
.venv/bin/python scripts/run_m17_dependency_restoration_v2.py --approval .kri-state/dependency-restoration/approvals/m17-dependency-restoration-20261127-v2.json
```

D1 performs GET-only Kubernetes identity capture, starts one owned Prometheus
port-forward and only the retained Qdrant container, validates readiness and
both Qdrant snapshots, and persists their exact ownership. On PASS those two
dependencies remain available solely for separately approved M17 acceptance;
on STOP the runner cleans up both. It cannot mutate Kubernetes or Qdrant, start
the API, run inference, or execute acceptance.

## Exact approval sentence

```text
I approve D1 for procedure m17-dependency-restoration-20261126-v2, SHA-256 3a6d42bcdcd0b9e0de95f42596a16c5394f3099c6006e2e7d8b5efc72d5ab056, using passing Q1 V3 evidence SHA-256 13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55 and evidence-file SHA-256 e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867, under runner SHA-256 e9af634d9f97882ad7813fe674bfdafaf22d27c6c5f48da3d69eb93e2e7bcc83, with scope: D1: revalidate passing Q1 V3 and exact Prometheus/Qdrant identities; start one owned kubectl port-forward on 127.0.0.1:9090 and only retained kic-m6-qdrant on 127.0.0.1:6334; require one Prometheus and one Qdrant readiness GET plus exact target metadata and protected M6 inventory; persist one create-only ownership record; leave only those dependencies running after PASS for separately approved M17 acceptance; clean up both on STOP; no Kubernetes mutation, Qdrant write, inference, experiment, API startup, or M17 G1-G3.
```


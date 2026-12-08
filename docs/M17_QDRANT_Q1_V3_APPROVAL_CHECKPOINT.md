# M17 Qdrant Q1 V3 approval checkpoint

Prepared: 2026-11-27  
Status: **READY FOR EXPLICIT Q1 V3 APPROVAL — not executed**

## Immutable identity

- plan ID: `m17-qdrant-knowledge-verification-20261127-v3`;
- plan SHA-256:
  `32d945643d4ac30989f50ce9d9e812e8890888c986bc3e00a01223abd3d8cd43`;
- Q1 V3 ID: `m17-qdrant-verification-20261127-v3`;
- core SHA-256:
  `3e70c7428cf5fc0b800739bb380530e9af4517b6e5075ac9b7b0be706b330522`;
- CLI SHA-256:
  `a7e44a32f5002296d1bf0cb4a5bd99e1c5379c7fe0545cd4a5e17447da60df9b`;
- passing A2 canonical/file SHA-256:
  `e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da` /
  `08d1a37c7bdcae0cc8d524afc9f655a945241913f6a86efa620b3dcd1c6d6cfc`;
- consumed Q1 V2 STOP canonical/file SHA-256:
  `28292e5c5149fcffed85d5f6d6a65acbeb0b1d26ee27eaf1586dcc55718633e9` /
  `ca08f98bb6459e0ddba5bde3388b13b882fc33f8230f9c42d67f68e6d5d95e46`;
- passing diagnostic canonical/file SHA-256:
  `333c77093da87014a411c8bb8305e54c2d54069ddc664fb5dbe904c6accdf3f7` /
  `66ff59c699331c6154ff6deef0470ad1e3abc8cf2ea7bbae4e62a465ce591e5d`.

## Exact command after approval

```text
.venv/bin/python scripts/run_m17_qdrant_verification_v3.py --approval .kri-state/qdrant-reconstruction/approvals/m17-qdrant-verification-20261127-v3.json
```

The runner starts only the retained Qdrant container, performs complete
read-only validation of the exact 26-point target and protected M6 collection,
stops the owned container, and writes one create-only Q1 V3 record. It cannot
embed, synchronize, upsert, delete, repair, retry, access Kubernetes or
Prometheus, restore dependencies, or execute D1 or M17 G1–G3.

## Exact approval sentence

```text
I approve Q1 V3 for plan m17-qdrant-knowledge-verification-20261127-v3, SHA-256 32d945643d4ac30989f50ce9d9e812e8890888c986bc3e00a01223abd3d8cd43, using passing A2 evidence SHA-256 e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da, consumed Q1 V2 STOP evidence SHA-256 28292e5c5149fcffed85d5f6d6a65acbeb0b1d26ee27eaf1586dcc55718633e9, and passing diagnostic SHA-256 333c77093da87014a411c8bb8305e54c2d54069ddc664fb5dbe904c6accdf3f7, under core SHA-256 3e70c7428cf5fc0b800739bb380530e9af4517b6e5075ac9b7b0be706b330522 and CLI SHA-256 a7e44a32f5002296d1bf0cb4a5bd99e1c5379c7fe0545cd4a5e17447da60df9b, with scope: Q1 V3: revalidate A2, the consumed Q1 V2 STOP, the passing diagnostic, and frozen 26-point sources; start only retained kic-m6-qdrant; apply readiness policy 2.0; verify the existing kubernetes_knowledge collection and protected kubernetes_incident_knowledge_m6 snapshots exactly; stop only the owned container; persist one create-only record; stop without embedding, synchronization, repair, retry, deletion, service restoration, Kubernetes or Prometheus access, D1, or M17 G1-G3.
```


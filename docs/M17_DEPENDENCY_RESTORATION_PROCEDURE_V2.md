# M17 dependency restoration procedure V2

Prepared: 2026-11-26  
Procedure ID: `m17-dependency-restoration-20261126-v2`  
Status: **Q1 V3 PREREQUISITE PASSED — D1 approval required**

## Purpose and prerequisites

This procedure restores only the two loopback dependencies needed by a fresh
M17 acceptance attempt. It supersedes the unresolved Qdrant portion of
`M17_READINESS_DEPENDENCY_RESTORATION_PLAN_V1.md`; it does not alter that
historical plan or any V1/V2 diagnostic or acceptance evidence.

Execution requires separate D1 approval. Q1 V3 has passed and its immutable evidence proves
that `kubernetes_knowledge` contains the frozen 26-point, 384-dimensional
Cosine index while `kubernetes_incident_knowledge_m6` is unchanged. Before any
startup, revalidate:

The passing verification-only Q1 V3 canonical/file SHA-256 values are
`13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55` /
`e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867`.

- Prometheus manifest SHA-256
  `4e789d0b0d9ff4b5eea92a6f2ebaf5313744e2df560f45bf04b9cc93a5530de3`;
- context `kind-kube-optimizer`, namespace `kri-monitoring`, Deployment and
  Service `kri-prometheus`, pinned image
  `prom/prometheus@sha256:8672a850efe2f9874702406c8318704edb363587f8c2ca88586b4c8fdb5cea24`;
- retained Qdrant container ID
  `dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b`,
  image
  `qdrant/qdrant@sha256:12364fe851b9f17356fc88189fc06d1b521262e04659ec7345975b00c9246a10`,
  volume `kic_m6_qdrant_data`, and existing binding
  `127.0.0.1:6334 -> 6333/tcp`;
- the passing Q1 evidence canonical and file SHA-256 values; and
- free loopback ports 9090 and 6334, with the retained Qdrant container exited.

Live Pod UID, resourceVersion, endpoint, Ready state, and restart count are
captured afresh because they are mutable observations. Any identity drift,
occupied port, active ambiguous owner, missing Q1 PASS, or required repair is a
mandatory STOP.

## D1 — bounded dependency startup

D1 requires a separate explicit approval bound to the eventual passing Q1
evidence. It may perform only this ordered sequence:

1. Start exactly one owned foreground process:

   ```text
   kubectl --context kind-kube-optimizer --namespace kri-monitoring port-forward --address 127.0.0.1 service/kri-prometheus 9090:9090
   ```

   Record PID and process-start identity, require that PID to own
   `127.0.0.1:9090`, and issue exactly one `GET
   http://127.0.0.1:9090/-/ready` requiring HTTP 200.
2. Start only the retained `kic-m6-qdrant` container. Record its new PID and
   require the same container ID, image, volume, and exclusive ownership of
   `127.0.0.1:6334`. Issue exactly one `GET
   http://127.0.0.1:6334/readyz` requiring HTTP 200.
3. Issue exactly one read-only collection metadata request for
   `kubernetes_knowledge`; require 384 dimensions, `Cosine`, and exactly 26
   points. Issue one bounded complete read-only inventory of
   `kubernetes_incident_knowledge_m6` and require the Q1 post-inventory digest.
4. Persist one bounded, redacted, create-only D1 record containing the approval,
   Q1 lineage, process ownership, mutable Kubernetes identities, endpoint
   results, and cleanup obligations.

No second container, port relay, new volume, manifest apply, Kubernetes object
mutation, Qdrant write, embedding, synchronization, inference, experiment, or
acceptance action is permitted. The acceptance runtime must use the explicit
process-local setting `KRI_QDRANT_URL=http://127.0.0.1:6334`; changing the
retained container binding merely to restore the old default is unnecessary.

## Ownership and cleanup

The two D1-owned processes may remain available only for the subsequently
approved fresh G1–G3 sequence. A D1 STOP, an acceptance STOP, cancellation, or
G3 completion must:

1. stop only the exact retained Qdrant container that D1 changed from exited to
   running;
2. signal only the recorded `kubectl port-forward` PID after revalidating its
   process-start identity;
3. require the container to be exited and ports 9090 and 6334 to be free; and
4. preserve `kic_m6_qdrant_data`, both collections, Q1/D1/acceptance evidence,
   and every historical artifact.

Container removal, volume removal, collection deletion, Kubernetes deletion,
and deletion of immutable evidence are outside cleanup authority. If ownership
cannot be proved, do not signal an unrelated process; record mandatory STOP and
escalate the cleanup blocker.

## Approval readiness

D1 is approval-ready only through a runner-bound checkpoint containing the Q1
V3 canonical/file identities above and the exact implementation identity. This
document does not itself authorize D1 or any acceptance gate.

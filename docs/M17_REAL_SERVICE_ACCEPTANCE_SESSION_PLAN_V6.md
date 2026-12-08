# M17 bounded real-service acceptance session V6

Prepared: 2026-11-29  
Plan ID: `m17-real-service-acceptance-20261129-v6`  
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

## V5 correction

V5 produced valid G1 PASS evidence and mandatory G2 STOP evidence. Its artifact
catalog check incorrectly compared the compatibility manifest's byte-level file
identity with its internal canonical manifest identity. V6 uses the immutable
file SHA-256 for catalog inspection while retaining the canonical identity for
contract validation. Owned API and port-forward children are explicitly waited
and reaped so completed cleanup cannot be mistaken for a running process. Every
V5 record remains immutable and is validated before execution.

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
  `9b3e565d0709ca7231687b1064f9b3c016b37190488980b8989f64af46bc145d`
- acceptance runner SHA-256:
  `5c794feaf1fd8ebecc298850d049d5224c7c917cb78b13fb2371fce0efbd6cdf`
- Q1 V3 canonical/file SHA-256:
  `13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55` /
  `e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867`
- V5 G1 PASS canonical/file SHA-256:
  `4a431858a9f71b94f6fde66fbd4d709ffb8f9ec7c8c69e63a4175fc4c89b55ae` /
  `e53627d372b2fc011db2bfe2f94400601c77d8e6fc1962df8085813853408fc5`
- V5 G2 STOP canonical/file SHA-256:
  `47801cce73fe10b3148083bd02d3f522110e69a19462f7c73cac52fedd2a23ed` /
  `eec40a3b4e22da364c36ccb7df7a0b51149c24718f15b3a8c24051a402b11f41`

The session uses the create-only root
`.kri-state/acceptance-real/m17-real-service-acceptance-20261129-v6/`, the
fresh D1 `20261129-v2-r3` paths, loopback dependency URLs, and final report ID
`m17-real-service-acceptance-20261129-v6`.

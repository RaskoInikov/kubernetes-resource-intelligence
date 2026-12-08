# M17 G1 approval checkpoint V1

Prepared: 2026-11-19T10:19:16Z  
Status: **SUPERSEDED — blockers fixed offline; fresh checkpoint required**  
Plan ID: `m17-real-service-acceptance-20261119-v1`  
Plan file SHA-256:
`8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d`

This checkpoint is a local-only review. It grants no authority and does not
contain an approval. The runner was not invoked. Kubernetes, FastAPI,
Prometheus, Qdrant, and Ollama were not contacted, and the plan-specific state
root remains absent.

## Local prerequisite result

The runner's frozen-evidence validator passes using retained files only. The
immutable plan still has the approved candidate digest above. The implemented
runner's focused offline suite previously passed with complete statement and
branch coverage, and the complete repository suite passed offline.

| Required identity | Expected value |
| --- | --- |
| Offline report | `m17-offline-20261119-02`; canonical report SHA-256 `8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091`; all ten offline checks passed |
| Compatibility manifest | `m17-backend-compatibility-v1-1` 1.1.0; canonical SHA-256 `c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62` |
| M12 retained run | `m12-qwen3-4b-rag-off-20261103h`; file SHA-256 `d6da769e360dc4bde18a6c60fb8fee0d6e006d056a465810ab76315816d235ef` |
| M13 retained evaluation | `m13-final-20261105`; file SHA-256 `640235f42e11da4ed781d1fe00054370d8a1a5037e91e5e086164f708a665c7f` |
| M14 policy-1.1 report | `m14-v6-cpu-limit-effectiveness-policy-1-1`; file SHA-256 `fe256b953da80905530f44e702309356cb8e0dc65114824d58ed1f632de7136c` |
| Recovery target | `m14-kri-workload-cpu-limit-20261109-v4-audited`; file SHA-256 `6645be759284aecfcaa1ffd4fbff27d473c11be435a4fb46440a277af6065dd3` |
| Retained Ollama model digest | `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |

The offline report remains correctly `not_accepted` because
`real_service_suite` and `real_cleanup` are still unverified. Retained evidence
must remain labeled `retained-real`; G1 readiness observations are the only
prospective `fresh-real` evidence at this gate.

## Expected dependency identities

These values come from validated local configuration; they are not claims of
live readiness.

| Dependency | Exact configured identity or G1 requirement |
| --- | --- |
| Existing FastAPI | `http://127.0.0.1:8000`; API version `v1` |
| Kubernetes | context `kind-kube-optimizer`; namespace `payments`; Deployment and Service `kri-workload` |
| Workload image | configured image `kri-workload:local`; the live `application` container must match it |
| Workload selector | `app.kubernetes.io/name=kri-workload,app.kubernetes.io/component=application` for Pods; Service selector must identify `app.kubernetes.io/name=kri-workload` |
| Prometheus | `http://localhost:9090/` |
| Qdrant | `http://localhost:6333/`; collection `kubernetes_knowledge`; required vector size `384`, distance `Cosine`, and point count at least one |
| Ollama | `http://localhost:11434/`; model `qwen3:4b`; exact retained digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |
| Artifact roots | repository `results/` and `evaluation/`; immutable identities listed above |
| Evidence root | `.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/` |

Git commit/worktree state, Python version, UTC time, Deployment UID and resource
version, Service UID and cluster IP, Pod names/UIDs/readiness/restart counts,
and the exact Qdrant point count are intentionally not prefilled. G1 must
capture their actual values; missing values cannot be replaced with guesses or
zeroes.

## Exact prospective G1 operation set

If and only if the blockers below are fixed and a later approval quotes the
exact plan identity, the runner is intended to execute this fixed ordered gate:

1. `frozen_evidence`: revalidate the plan, compatibility manifest, immutable
   offline report, all referenced offline evidence, and every pinned M12–M14
   file; record sanitized configuration, Python, Git, UTC, and file-digest
   inventory locally.
2. `api_health`: one `GET http://127.0.0.1:8000/healthz`.
3. `api_readiness`: one `GET http://127.0.0.1:8000/readyz`, requiring exactly
   `kubernetes`, `prometheus`, `qdrant`, `ollama_model`, `artifact_stores`, and
   `knowledge_index` to be ready. Its production readiness fan-out performs
   only these reads:
   - namespaced `kubectl get deployment kri-workload`, selected Pods, and
     Events;
   - `GET http://localhost:9090/-/ready`;
   - `GET http://localhost:6333/readyz`;
   - `GET http://localhost:6333/collections/kubernetes_knowledge`;
   - `GET http://localhost:11434/api/tags`;
   - local artifact-root and operation-envelope validation.
4. `kubernetes_baseline`: repeat the namespaced Deployment, selected Pod, and
   Event GETs, then issue only fixed JSON GETs for
   `deployment/kri-workload`, `service/kri-workload`, and all namespaced Jobs.
   Record Deployment resources/image, Service identity, exact Pod names/UIDs,
   Ready values, restart counts, and active `kri-load-*` Jobs.
5. `prometheus_readiness`: one independent
   `GET http://localhost:9090/-/ready`.
6. `qdrant_readiness`: one independent
   `GET http://localhost:6333/readyz`.
7. `qdrant_collection`: one independent
   `GET http://localhost:6333/collections/kubernetes_knowledge`.
8. `ollama_model`: one independent `GET http://localhost:11434/api/tags`; no
   `/api/chat` request and no generation.

No request may carry `X-KRI-Mutation-Approval`. No Kubernetes apply, patch,
create, delete, rollout, port-forward, load Job, workload traffic, repair,
Prometheus write, Qdrant write, knowledge synchronization, Ollama generation,
or new observation/inference/evaluation artifact is in scope.

## Evidence required for G1 PASS

The create-only bundle must be
`.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/evidence/g1.json`,
must be at most two MiB, must not be a symlink, and must validate as a
schema-1.0 digest envelope. It must contain:

- the exact plan ID/SHA-256 and the exact approval-file SHA-256;
- gate `g1`, no prior-gate digest, timezone-aware start/end timestamps, and the
  eight actions above in exact order with no duplicate or extra action;
- exactly six true checks: `frozen_evidence_valid`, `dependencies_ready`,
  `workload_ready`, `no_active_load_jobs`, `identities_match`, and
  `secret_free`;
- complete, bounded, redacted observations for every action, including the
  exact baseline and dependency metadata; and
- no stop reason.

Any frozen digest/schema drift, missing readiness check, timeout, HTTP or
contract error, secret-bearing evidence, absent/unready workload, ambiguous Pod
identity, missing restart count, active `kri-load-*` Job, model-digest mismatch,
incompatible/empty Qdrant collection, or required mutation/repair is a
mandatory STOP. A stopped or partial bundle cannot authorize G2.

## Blocking runner findings at checkpoint preparation

G1 was not safe to approve when this checkpoint was prepared:

1. `LiveTransport` assigned `identities_match = True` after a
   Kubernetes snapshot without comparing the returned Deployment image,
   Deployment/Service identity, or Service selector with the configured
   identities above.
2. `PodObservation.restart_count` is optional. The former `workload_ready`
   calculation checked only Pod presence and Ready state, so G1 could pass even
   when a restart count is absent. The plan explicitly requires a mandatory
   stop when Pod restart counts cannot be captured unambiguously.

These are contract/enforcement gaps, not live-state failures. They must be
fixed and covered by offline regression tests before G1 approval is presented.
No fallback, manual interpretation, or post-collection repair is allowed.

## Post-checkpoint resolution

Both implementation gaps were fixed offline after this checkpoint:

- `identities_match` now requires the configured context/namespace and exact
  Deployment name/UID/ownership labels, exactly one `application` container
  with configured image `kri-workload:local`, and the Service's exact
  name/namespace, nonempty UID and cluster IP, ownership labels, selector, and
  HTTP port identity.
- Pod names and UIDs must be nonempty and unique. Every restart count must be
  an actual nonnegative integer; missing values, booleans, strings, negatives,
  duplicate identities, and an empty Pod set fail closed. `workload_ready`
  additionally requires every Pod Ready.

Recorded-object regressions cover the valid baseline and each drift/missing
case without invoking Kubernetes or another service. This document remains the
historical STOP checkpoint and does not become an approval; a fresh local-only
checkpoint must revalidate the corrected runner before G1 can be considered.

## Withheld approval text

The exact future approval sentence would be the following, but **must not be
issued or acted upon while this checkpoint is STOP**:

```text
I approve G1 for plan m17-real-service-acceptance-20261119-v1,
SHA-256 8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d.
```

G1 approval must not include a prior evidence digest or final report ID. It
would authorize only the operations enumerated above and one immutable G1
bundle, followed by a mandatory stop before G2.

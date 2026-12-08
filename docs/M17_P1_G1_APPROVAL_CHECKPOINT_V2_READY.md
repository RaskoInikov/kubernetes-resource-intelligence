# M17 V2 P1/G1 approval checkpoint — ready

Prepared: 2026-11-24T10:23:23Z  
Status: **READY FOR EXPLICIT P1/G1 APPROVAL; not approved or executed**  
Plan ID: `m17-real-service-acceptance-20261119-v2`  
Plan file SHA-256:
`58134428bac8a17b11cf189ab61d9944377ca178902b12372cb2c7fb38557a57`

This checkpoint grants no authority. It was generated with local file,
contract, process-table, and socket-table reads plus offline tests. No FastAPI
process or other service was started, no acceptance gate was invoked, no HTTP
or Kubernetes request was made, and no V2 approval or state was created.

The earlier pre-implementation checkpoint remains byte-identical at
`docs/M17_G1_APPROVAL_CHECKPOINT_PLAN_V2.md`, file SHA-256
`2d8c06eaeab96b0a4aea3db59a7175eeb53eb261e0c923bcb9b73abe1a895aa9`.
This ready checkpoint supersedes only its execution-readiness conclusion; it
does not alter that historical file or the frozen V2 plan.

## Offline validation result

- `src/kri/real_acceptance.py` is bound to the exact plan ID and SHA-256 above,
  the V2 plan path, and the V2 contained root. File SHA-256:
  `a47634a0979a7d13cd879a5501739d7a87002148d049592d3aff5926b4e2ee2b`.
- `scripts/run_m17_real_acceptance.py` uses exactly one P1 command,
  `.venv/bin/kri-api`, and recovery ID `m17-real-recovery-20261119-v2`. File
  SHA-256:
  `41f04d1aa9dd28f5f1552ff35ae91e8be1fc2c7b06ed26b0ee9029a60a9fccda`.
- The prospective schema-1.0 G1 approval validated in memory with the literal
  P1 scope below and no prior-evidence, G1-evidence, or report binding.
- The runner's frozen-evidence validator passed against the repository without
  dispatching its backend.
- All 71 focused real-acceptance contract/adapter tests passed with 100%
  statement and branch coverage for `kri.real_acceptance`. Ruff and strict mypy
  passed for the runner, adapter, and focused tests.
- Current local inspection found no listener on TCP port 8000, no matching
  `.venv/bin/kri-api` process, no V2 contained root, and no V2 approval. These
  are checkpoint observations, not substitutes for P1's mandatory fresh
  preflight after approval.
- Local source identity was Git commit
  `309e94a67e2d144e90eb69bf48658cc756e97d27` with a dirty worktree and Python
  3.13.5. P1/G1 must record then-current runtime identity again.

Focused test identities:

| File | SHA-256 |
| --- | --- |
| `tests/test_real_acceptance.py` | `d89165bbba976c77828744e179e0dbc3d9849099855a2b38f7514fad7cb26cbe` |
| `tests/test_real_acceptance_script.py` | `24b0bb8ce03a116ae21a1aaa82fb47d16b8c3f4f2e3399d3b16177065db8d462` |

## Exact approval scope

The approval contract accepts this literal scope and no alternative:

```text
P1: start exactly one repository-root .venv/bin/kri-api process on 127.0.0.1:8000; execute G1 once; stop only the owned process; stop before G2 or G3.
```

The approval artifact must be create-only at:

```text
.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v2/approvals/g1.json
```

It must use approval ID `m17-g1-approval-20261119-v2`, gate `g1`, the exact
plan identity above, the literal scope above, the approving actor and a
timezone-aware receipt time. It must contain no prior-evidence SHA-256,
G1-evidence SHA-256, or report ID.

## P1 process and port guarantees

After approval, frozen validation runs before P1 and must preserve every V1 and
retained identity below. P1 then performs local-only checks and must reject:

- an existing P1 runtime, startup record, or G1 evidence file;
- a missing, symlinked, or non-executable `.venv/bin/kri-api`;
- a shebang outside the repository `.venv` or unavailable interpreter;
- a missing/symlinked `results/`, `evaluation/`, or `.kri-state/` root;
- an existing port-8000 listener or matching same-user API process;
- a symlinked, malformed, or nonterminal default operation store; or
- any protected artifact/V1 evidence change.

P1 invokes `subprocess.Popen` without a shell, from the repository root, with
the exact argument vector:

```text
.venv/bin/kri-api
```

Standard input/output/error are bounded by redirection to `DEVNULL`; the P1
record explicitly stores empty stdout/stderr values. P1 requires the loopback
listener inode to be owned only by the spawned PID and binds that PID to its
Linux process-start ticks. Any early exit, timeout, PID reuse, command drift,
missing listener, or ambiguous ownership is a mandatory STOP. There is no
retry, alternate command, alternate port, reload mode, or worker expansion.

P1 itself performs no HTTP request. The first HTTP request remains G1 action
`api_health`.

## Mandatory owned-process cleanup

The P1 lifecycle wraps the complete G1 backend invocation. Cleanup therefore
runs after the G1 backend returns or raises:

1. If the process still exists, revalidate its PID/start ticks and exact
   `.venv/bin/kri-api` command before signaling it.
2. Send `SIGTERM` only to that process and wait boundedly.
3. If still running with the same identity, send `SIGKILL` only to that process
   and wait boundedly.
4. Require the process to exit, port 8000 to have no listener, and the protected
   inventory to remain byte-identical.
5. Persist one create-only, digest-validating `startup/p1.json` record.

Cleanup refusal, failure, remaining listener, protected-file drift, invalid P1
record, or inability to persist that record forces G1 STOP. A normal G1 STOP
still receives P1 cleanup. No process with changed or ambiguous ownership may
be signaled.

## Preserved V1 failure evidence

The V2 runner revalidated these exact immutable inputs before any possible P1
dispatch:

| V1 item | Required and verified identity |
| --- | --- |
| Plan | file SHA-256 `8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d` |
| G1 approval | file SHA-256 `6a28b6354bc9ebaf4278f40b4cde842601492a4add10c2988f61948d333f53f4` |
| G1 STOP evidence | canonical SHA-256 `955a798261e23b16e9481586f32550ea61eecc00b88aeeed48fcecfb8265b137`; file SHA-256 `9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b`; status `stopped` |
| Result record | file SHA-256 `41d07f2fa1b1ab7ef953dee21b069fbf0303c556b31806a2d8f491e6369553ee` |

Any byte, canonical-digest, plan-binding, gate, or STOP-status mismatch stops
before P1. V1 cannot be retried, repaired, overwritten, or used as passing
evidence.

## Other frozen evidence

| Purpose | Required identity |
| --- | --- |
| Offline acceptance | `m17-offline-20261119-02`; canonical report SHA-256 `8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091`; all ten offline checks passed |
| Compatibility | `m17-backend-compatibility-v1-1` 1.1.0; canonical SHA-256 `c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62` |
| M12 | file SHA-256 `d6da769e360dc4bde18a6c60fb8fee0d6e006d056a465810ab76315816d235ef` |
| M13 | file SHA-256 `640235f42e11da4ed781d1fe00054370d8a1a5037e91e5e086164f708a665c7f` |
| M14 policy 1.1 | file SHA-256 `fe256b953da80905530f44e702309356cb8e0dc65114824d58ed1f632de7136c` |
| Recovery target | file SHA-256 `6645be759284aecfcaa1ffd4fbff27d473c11be435a4fb46440a277af6065dd3` |
| Ollama identity | `qwen3:4b`; digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |

Retained evidence cannot be regenerated or relabeled as fresh-real evidence.

## Exact G1 action sequence

After P1 establishes the owned listener, the runner executes these eight
actions exactly once and in order:

1. `frozen_evidence`
2. `api_health`
3. `api_readiness`
4. `kubernetes_baseline`
5. `prometheus_readiness`
6. `qdrant_readiness`
7. `qdrant_collection`
8. `ollama_model`

Every plan V2 G1 stop condition remains mandatory, including dependency
failure, malformed or incomplete evidence, workload/image/Service/Pod identity
drift, missing or invalid restart counts, active load Jobs, Qdrant/model drift,
secret exposure, or any need for mutation or repair.

Approval authorizes no G2/G3 action, workload traffic, experiment, inference,
Kubernetes mutation, mutation header, Qdrant/Prometheus/Ollama write, knowledge
synchronization, recovery seed, final report, or cleanup beyond the exact
P1-owned process.

## Exact approval sentence

```text
I approve P1 and G1 for plan m17-real-service-acceptance-20261119-v2, SHA-256 58134428bac8a17b11cf189ab61d9944377ca178902b12372cb2c7fb38557a57; start exactly one local FastAPI process with .venv/bin/kri-api under the P1 scope, execute G1 once, stop the owned process, and stop before G2 or G3.
```

Any changed plan digest, scope, command, process/port, endpoint, action, write
path, mutation, traffic, or later gate requires a new versioned plan and fresh
approval.

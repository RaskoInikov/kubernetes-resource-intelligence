# Project Progress

## Current milestone
M18 — Final production-oriented React UI (complete and accepted)

## Completed
- Implemented the approved post-M18 desktop workspace in both glass themes.
  The existing mutation guards and pipeline remain in place. The redesigned
  workspace shows the bounded Job countdown, scoped Prometheus preview,
  immutable results, direct chart and Qdrant citation links, and read-only
  saved-result history. Apply Recommendations fills the Custom trial draft.
  Apply Configuration preserves the separately confirmed Kubernetes update.
  TypeScript, 33 frontend tests, the production build, and desktop Chromium
  replay passed. The browser check used recorded responses and performed
  no live experiment. The direct Python suite reported 852 passes and four
  failures in frozen compatibility and local configuration checks. Ruff's
  format check and mypy also reported issues in unchanged Python files.
- The M18 dashboard now renders the fresh immutable observation as compact
  per-Pod CPU, throttling, memory, request-rate, and mean-latency traces. CPU
  and memory charts distinguish the requested configuration from the resources
  actually observed in Kubernetes; counter resets and unavailable metric
  families remain missing rather than being interpolated or replaced with
  zero. Evidence & Sources separates exact deterministic statistics and
  recommendation references from deduplicated Qdrant chunks, exact retrieval
  scores, and source identities. The visible inference identity expander and
  repeated approval notice were removed without changing stored provenance,
  validation, or mutation approval enforcement.
- The LLM Answer panel now exposes one fail-closed Apply Configuration action.
  It confirms exact deterministic current-to-recommended values, revalidates the
  analyzed workload identity and configuration, merges all compatible Python
  recommendations, uses the existing mutation approval header, verifies the
  rollout, and then synchronizes Application Resources from the observed state.
  Cancellation, stale inputs, invalid merges, and rollout errors never update
  the displayed configuration or report success.
- Application Resources and Load Experiment now use compact, keyboard-accessible
  four-option selectors and one parameter panel each. Custom starts from the
  immediately preceding preset, retains edits while selected, validates against
  the workload/load contracts, and passes unchanged through the existing
  approved experiment workflow; estimated and measured request counts remain
  explicitly distinguished.
- The M18 playground now uses a responsive 50/50 Experiments and Analysis CSS
  grid. Shared subgrid rows align Application Resources with Pipeline Board,
  Load Experiment with LLM Answer, and the reserved Graphs area with Evidence &
  Sources; below the desktop breakpoint the complete columns stack without
  horizontal overflow. Existing experiment, inference, validation, provenance,
  and RAG behavior is unchanged.
- The experiment playground now keeps deterministic scenario tags and
  workload-adaptive resource recommendations visible when Qwen generation fails
  or times out; it never substitutes deterministic text for an unavailable LLM
  Root Cause. Recommendation quantities and rationale remain sourced from the
  fresh analysis, and mismatched generated quantities remain hidden. The local
  Ollama transport timeout is now 540 seconds within the existing 600-second
  durable-operation deadline, preventing complex multi-finding explanations from
  being cut off at the former 300-second boundary.
- The standalone Recorded workload window / Analysis Results panel was removed;
  the clean LLM Answer and Evidence & Sources views remain. The latest rejected
  run `experiment-inference-mxh6fpzr-27cfe232` was traced to the sole validator
  issue `missing_coverage_disclosure`: Qwen omitted missing request telemetry
  from the general explanation despite preserving every uncertainty. Prompt 1.7
  now explicitly requests a semantic request-telemetry disclosure. Validator 1.0
  accepts only explanations that name request/HTTP telemetry or metrics and also
  state that the coverage is missing, unavailable, limited, or returned no
  series; unrelated statements about a limited time window still fail closed.
  All historical artifacts remain unchanged.
  One inference replay over the rejected run's retained input package produced
  accepted run `verify-missing-coverage-20261210` with zero validation issues
  and artifact SHA-256 `f0827748b8a75d840b0963de6d8fb2912de683f1e7216210ca3bca6f28040656`;
  it did not collect metrics, access Kubernetes, or run a load experiment.
- The Fresh, validated generation panel now includes matched recommendations.
  It renders validated Qwen3 explanation text only when recommendation identity,
  resource, current value, and recommended value exactly match the deterministic
  analysis; displayed quantities are read from that analysis, and mismatches are
  omitted rather than repaired or synthesized.
- Prompt 1.7 and compact adapter 1.1 resolve the live undeclared-number failure
  without weakening validator 1.0. The exact Qwen response remains immutable;
  standalone number words are generalized before candidate validation, while
  digits and unsupported numerical claims still fail closed. Numerical source
  values remain in M9 and deterministic claims but are excluded from the prose
  prompt to prevent constrained-decoding fragments. A fresh inference over the
  rejected run's exact package passed with no validation issues as
  `verify-grounded-prose-20261209` (artifact SHA-256 `e6f40669...`).
- The React client is now a single-page Kubernetes LLM Experiment Playground.
  Low, Medium, High, and Custom resource controls are independent of the
  corresponding load controls; exact resource quantities, load rate,
  concurrency, duration, and request estimate are visible before execution.
  Traffic mode remains bound to the selected load configuration without being
  presented as an editable numeric parameter. The workflow reuses the existing
  Deployment/Job controllers, verifies the exact
  ready rollout, snapshots Pod restarts, rejects identity or restart increases,
  records schema-1.2 load outcomes, and then executes the accepted fresh
  observation→analysis→RAG→input→durable-Qwen3→validation chain. The result
  view separates actual metrics and deterministic findings from monitoring
  limitations and every retrieved chunk; exact scores are labeled as ranking
  signals rather than confidence. Focused frontend/API tests and the production
  build pass without Kubernetes access.
- The clean Analysis Results, LLM Answer, and Evidence & Sources layout is
  retained. The answer adds only deterministic condition-code badges and real
  validated Qwen3 problem text matched by condition identity; it does not
  synthesize causal prose or numerical adjustments. Rendering is regression-
  tested against the accepted `verify-grounded-prose-20261209` inference and
  its retained analysis and retrieval artifacts.
- Prompt 1.5 now emits candidate schema 1.1 with a validated general workload
  explanation independent of finding and recommendation arrays. The prompt
  receives exact CPU, throttling, memory, workload-configuration, monitoring-
  coverage, and retrieved-knowledge context. The validator requires complete
  analysis-evidence closure, permits only supplied optional knowledge chunks,
  rejects invented incidents or changes in finding-free results, and requires
  missing telemetry to be disclosed. The React playground renders this prose
  as the main answer while keeping deduplicated limitations and sources
  separate. Historical schema-1.0 inference identities remain loadable.
  The local Ollama timeout is now 300 seconds so the larger grounded prompt can
  complete on the documented CPU-only development path while remaining below
  the durable operation deadline. A fresh real browser run produced accepted
  artifact `fresh-inference-mxfs4mf4-9ba7dd6f` through operation
  `fresh-operation-mxfs4mf4-ca1aa1df`; schema 1.1 explained observed CPU,
  memory, configured limits, and unavailable request telemetry, cited the full
  analysis closure plus two verified Qdrant chunks, and passed independent
  validation with no issues.
- The current prompt 1.5 rendering corrects the finding-free playground defect found on
  2026-12-08. It explicitly supplies the deterministic finding state, requires
  a qualified no-threshold-finding summary, and raises bounded prose limits so
  Qwen does not emit clipped sentences. The UI now presents the validated
  generated conclusion once and consolidates repeated CPU-sampling and
  missing-HTTP-family limitations as concise data-coverage notes. Exact source
  strings remain available in the immutable artifact inspector. M5 findings,
  recommendations, uncertainty coverage, and independent validation remain
  unchanged. A final live browser run produced
  accepted artifact `fresh-inference-mxel7mp1-475e1238` through operation
  `fresh-operation-mxel7mp1-bfa3873f`; the source-bound summary now states the
  finding-free result, all limitation sentences are complete, three verified
  Qdrant excerpts remain visible, and independent validation passed with zero
  issues.
- The post-M18 React client is now a minimal LLM Generation Playground. One
  action creates unique observation, analysis, LLM-input, durable-operation,
  and inference identities; renders pipeline state, validated Qwen3 prose,
  evidence sources, validation state, and digest-bound model/input/output
  identities; and exposes no workload or experiment mutation controls. Focused
  frontend tests and the optimized build pass. The initial live browser attempt
  on 2026-12-08 exposed a finding-free retrieval gap: a valid five-minute
  observation had 22 statistics but no conditions or recommendations. M8/M9 now
  support one strict context query bound to selected real statistics and their
  exact analysis evidence without changing deterministic findings. The fresh
  rerun retrieved three verified excerpts and produced accepted Qwen3 artifact
  `fresh-inference-mxei0p4x-ac4b8a35` through durable operation
  `fresh-operation-mxei0p4x-0ab07974`; independent validation passed with zero
  issues and artifact SHA-256 `3d9b18ee...`. No retained response, RAG-off
  fallback, load experiment, or Kubernetes mutation was used.
- The explicitly authorized M18 V2 real-browser acceptance passed on
  2026-12-01. Firefox 158 exercised the optimized build with exact JS/CSS
  identities `8eb32bd0...` / `0aa82673...` through the same-origin FastAPI
  routes. The single approved mixed-mode Job ran at 10 requests/second,
  concurrency 4, for 60 seconds using the corrected cached image and retained a
  schema-1.1 terminal summary: 597 completed requests, 596 successes, zero
  request failures, one timeout, zero stuck workers, and exit code 0. Both
  application Pods remained 2/2 Ready at their captured restart count of 5;
  Deployment and Service UIDs/resource versions did not change.
- The browser then verified all six readiness checks, 66 Prometheus source
  series, a 2,744-sample/66-series observation, deterministic analysis with 25
  statistics, three conditions, and one unapplied recommendation, one RAG
  query, a validated LLM input, a successful durable effectiveness operation,
  exact artifact inspection, and four-node ancestry. The corrected persistence
  path produced valid observation→analysis→operational-evidence→LLM-input
  edges with matching digests and no V2 lineage issue. Cleanup removed only the
  owned Job, stopped every owned process and dependency, and left ports 4173,
  6334, 8000, 9090, and 9222 free. The immutable PASS record is
  `evaluation/m18-browser-acceptance-20261201-v2.json` (SHA-256
  `a827181a...`) and the full-page screenshot is
  `evaluation/m18-browser-acceptance-20261201-v2.png` (SHA-256
  `976bda6a...`). M18 is accepted; the V1 STOP remains unchanged.
- The explicitly authorized M18 browser acceptance ran exactly one bounded
  mixed-mode Job on 2026-11-30 at 10 requests/second, concurrency 4, for 60
  seconds. Firefox 158 exercised the exact optimized build through same-origin
  FastAPI routes. Readiness (6/6), workload read (2/2), 66 Prometheus source
  series, a 2,814-sample/66-series observation, deterministic analysis (25
  statistics, two conditions, one recommendation), RAG, validated LLM input,
  a successful durable effectiveness operation, valid artifact inspection,
  and three-node lineage ancestry all passed. The create-only STOP evidence is
  `evaluation/m18-browser-acceptance-20261130-v1.json` (SHA-256 `cb9f19a8...`)
  and its full-page screenshot is `evaluation/m18-browser-acceptance-20261130-v1.png`
  (SHA-256 `6989f35a...`).
- That run correctly stopped rather than accepting incomplete lifecycle
  evidence. Kubernetes reported the owned Job succeeded and its container
  exited 0, but the retained cached image produced neither stdout nor the
  required termination-log `LoadExecutionSummary`; the API therefore returned
  `succeeded Job has no load execution summary`. The current source emits the
  same JSON to both destinations, so this is stale runtime-image behavior, not
  a browser or reconciliation-policy defect. No retry ran. Cleanup deleted
  only `kri-load-m18-browser-load-20261130-v1`, stopped all acceptance-owned
  processes and dependencies, and left ports 4173, 8000, 9090, 6334, and 9222
  free. Deployment/Service identities remain intact; both original Pod UIDs
  are ready with restart counts unchanged at 4 and 4.
- A corrected local image was initially built without loading it into Kubernetes
  or running traffic: `kri-workload:m18-summary-20261130`, image ID
  `sha256:7a608b49...`, binds current `load.py` SHA-256 `33b1e5a4...`.
  A network-disabled container check produced identical schema-1.1 JSON on
  stdout and `/tmp/summary` with exit code 0. The failed Job used the older
  kind-cached image ID `sha256:ad6d70e9...`. The corrected image was later
  loaded and exercised only by the explicitly authorized V2 acceptance recorded
  above; this pre-acceptance verification did not itself authorize a rerun.
- The explicitly authorized M17 V7 bounded session passed D1, G1, G2, and G3
  on 2026-11-29. Its immutable report decision is `accepted`; all 12 mandatory
  checks passed and cleanup is verified. Canonical evidence SHA-256 identities
  are G1 `9965ed56...`, G2 `930d350b...`, G3 `7ab04831...`, and report
  `0679776c...`; the report file SHA-256 is `c1041c34...`. Independent storage
  validation confirmed exact gate chaining and session authorization binding.
  Ports 8000, 18017, 9090, and 6334 are free, no owned processes remain, and
  the retained Qdrant container is stopped. V5/V6 STOP evidence remains
  immutable. M17 is accepted and its backend contracts are frozen for M18.
- M18 now extends the two-column React workspace with dependency-specific
  readiness, durable inference/paired-quality/effectiveness operations,
  refresh recovery through bounded stored operation IDs, progress and safe
  cancellation, immutable artifact inspection, validation state, and bounded
  lineage traversal. Kubernetes and load mutations require an exact-scope
  confirmation and the backend mutation-approval header. The browser performs
  no analysis, retrieval, validation, or service access itself. Runtime API
  configuration, same-origin routing, CSP/security headers, cache behavior,
  version display, and external TLS/auth boundaries are included in the static
  build. Seventeen component/API tests, TypeScript checking, and the optimized
  Vite build pass. Headless Firefox rendered that bundle at desktop and mobile
  viewports from a temporary loopback-only static server, which was then
  stopped. The emitted JS/CSS SHA-256 identities are `8eb32bd0...` and
  `0aa82673...`. This was the pre-acceptance implementation result; the later
  service-backed V2 PASS is recorded at the top of this section.
- M17 V5 consolidates D1→G1→G2→G3 into the existing real-acceptance runner
  under one strict `AcceptanceSessionApproval`. The coordinator derives
  create-only per-stage records only after actual PASS evidence exists, binds
  G2/G3 to the exact preceding canonical hashes, prevents later stages after
  any STOP, and performs ownership-bound cleanup without retry. The session
  plan and both runner identities are frozen; output slots are unused. Eighty-
  five focused integration/failure tests, Ruff, strict mypy, CLI validation,
  and `git diff --check` pass. No live session action ran.
- V4 G2 stopped fail-closed at `rag_read` with bounded canonical/file evidence
  `d97fca32...` / `07e2546f...`; no later G2 action or G3 ran. The recovery API
  had omitted the admitted FastEmbed cache environment, attempted upstream
  resolution, timed out, and exposed a missing exception-path cleanup. The
  acceptance runner now pins the admitted cache, forces Hugging Face and
  Transformers offline mode, and always stops the non-G1 API in `finally`.
  Ownership-bound D1/API cleanup completed and all four ports are free. The A2
  five-file cache still validates unchanged. Focused tests, Ruff, strict mypy,
  offline D1 preflight, and `git diff --check` pass; a fresh create-only D1
  session is prepared under the unchanged procedure and awaits approval.
- V4 G1 passed all eight bounded readiness actions with canonical/file SHA-256
  `2f5f2a1b...` / `9bc54513...`. The acceptance-owned API process was removed,
  fresh D1 ownership remains valid, and the create-only G2 slots are unused.
- Fresh D1 restoration passed with canonical/file SHA-256 `41983506...` /
  `76c8a94f...`; its owned Prometheus port-forward and retained Qdrant container
  are live on loopback ports 9090 and 6334. Recovery plan V4 preserves the
  complete V1–V3 and expired-D1 history, binds the fresh D1 identities, reuses
  the unchanged acceptance runner and gate actions, and has an unused
  create-only root. Frozen-evidence and live-ownership validation pass; V4 G1
  remains a separate mandatory approval.
- The approved V3 G2 preflight failed closed before creating G2 approval or
  evidence because the D1-owned Prometheus PID had exited; the retained Qdrant
  container had also exited and both loopback ports were free. No G2 action
  ran. The existing D1 runner now targets fresh create-only 2026-11-29 session
  identities under the unchanged restoration procedure and scope. Its focused
  tests, Ruff, strict mypy, offline preflight, historical D1 digest checks, and
  `git diff --check` pass. A new D1 execution requires separate approval; after
  it passes, acceptance must use a fresh plan binding and G1 chain rather than
  weakening or rewriting the immutable V3 evidence.
- V3 G1 passed its one-shot bounded readiness gate with canonical/file SHA-256
  `cc0ab728...` / `e7537ebb...`. All eight ordered checks passed, the owned API
  process was stopped, and the D1-owned Prometheus and Qdrant dependencies still
  satisfy their recorded ownership and readiness constraints. G2 remains a
  separate mandatory approval gate.
- D1 dependency restoration passed with canonical/file SHA-256
  `d1584165...` / `1bcd91ff...`. One owned Prometheus port-forward and the
  retained Qdrant container are running with exact PID/start, Kubernetes,
  collection, and cleanup obligations recorded. The existing real-acceptance
  runner is now rebound to the frozen V3 plan, Q1/D1 evidence, loopback URLs,
  fresh contained root, and ownership-bound G3 dependency cleanup while
  preserving V1/V2 evidence. All 833 offline tests pass with 100% statement and
  branch coverage; Ruff and strict mypy pass.
- Verification-only Q1 V3 passed with canonical/file SHA-256
  `130339969...` / `e02b55bc...`: it revalidated the exact 26-point target and
  unchanged M6 collection without synchronization, then verified owned Qdrant
  cleanup. The D1 dependency-restoration runner and checkpoint are now bound to
  that evidence; focused offline pass/STOP, cleanup, lineage, and direct-CLI
  tests pass. D1 remains unexecuted pending its separate approval.
- The approved Q1 synchronization STOP diagnostic initialized the admitted
  FastEmbed cache once offline without embeddings and read back the retained
  Qdrant data. It proved `kubernetes_knowledge` is the exact 384-dimensional,
  Cosine, 26-point snapshot (`38fe34be...`) and the protected M6 snapshot is
  unchanged (`efe659a2...`), with owned-container cleanup verified. Root cause
  was an incomplete strict `SyncSummary` adapter rejecting valid extra fields
  from `KnowledgeIndexSummary`; the adapter now matches the versioned M7
  contract. Verification-only Q1 V3 is runner-bound and approval-ready; it
  cannot synchronize or mutate Qdrant. All 826 tests pass at 100% statement and
  branch coverage, and repository Ruff checks pass; focused strict mypy passes
  for the changed implementation.
- M17 now defines schema-1.0 acceptance checks, evidence references, dependency
  identities, limitations, reports, and canonical-digest envelopes. Mandatory
  failures, skipped/inconclusive results, and unverified checks remain explicit;
  known historical limitations and unresolved risks are separate records and
  cannot repair a failed check. The contract permits `accepted` only when every
  mandatory check passed, cleanup is verified, and no limitation is blocking.
- Acceptance reports use bounded create-only filesystem persistence with safe
  IDs, canonical digest validation, atomic hard-link creation, file and
  directory fsync, duplicate rejection, symlink rejection, and a two-MiB size
  limit. This storage boundary does not run acceptance checks or contact any
  external service.
- Fifteen focused acceptance contract/store tests reach 100% statement and
  branch coverage for the new persistence module. All 462 offline tests,
  repository Ruff formatting/lint, strict mypy for 60 source files, and
  `git diff --check` pass. No acceptance suite, inference, external service,
  Kubernetes access, traffic, or experiment ran, and no acceptance report was
  created.
- M17 compatibility manifest 1.0.0 freezes the complete canonical OpenAPI 3.1
  document and its 37 path/method/operation IDs, 14 supported immutable artifact
  families, 23 exact required artifacts, and 21 digest-bound M13/M14 lineage
  edges. Its envelope SHA-256 is
  `8bd7a05c971b5add2c26a9e36dd6863d1c9bfd7387405697a662849e43fd4ab2`.
  The M15 catalog recognizes the manifest as its own valid artifact type.
- Fifteen retained graph issues are explicit nonblocking historical exceptions
  bound by exact code, artifact key, and message digest. Pure offline validation
  rejects OpenAPI/version/operation drift, unsupported valid artifact schemas,
  missing or changed required artifacts/edges, new lineage issues, and changed
  or disappearing exceptions. Ten focused compatibility tests provide 100%
  statement and branch coverage for the validator. All 472 offline tests,
  repository Ruff formatting/lint, strict mypy for 62 source files, and
  `git diff --check` pass. No acceptance suite, external service, inference,
  Kubernetes access, traffic, or experiment ran.
- The M17 offline harness now executes a fixed no-shell allowlist for repository
  formatting, linting, strict typing, branch-covered tests, retained-artifact
  replay, deterministic evaluation, offline reliability, and diff integrity,
  followed by in-process compatibility validation. Every attempted check gets
  bounded create-only evidence, failures do not short-circuit later checks, and
  the canonical-digest `AcceptanceReport` is stored only after all criteria have
  a result. The CLI also lists every non-passing mandatory criterion.
- Offline reports fail closed: complete backend-safety, real-service, and real
  cleanup criteria remain mandatory `unverified` entries, cleanup remains
  `not_verified`, and the decision remains `not_accepted`. Eleven focused
  harness tests cover the launcher and harness behavior; all 483 offline tests,
  repository Ruff formatting/lint, strict mypy for 65 source files, and
  `git diff --check` pass.
- Offline report `m17-offline-20261118-01` was stored immutably with canonical
  report SHA-256
  `e61607c2f59aac3e169fc66660c05f9686490b18ea49c46289d41c69d54c3847`.
  Its decision is `not_accepted`: all 482 tests passed during its full-suite
  check, but aggregate coverage was 96.41% against the mandatory 100% threshold;
  backend safety, real services, and cleanup remain unverified. No external
  service, Kubernetes access, inference, traffic, mutation, or experiment ran.
- The documented M17 Make target now launches through the project
  `.venv/bin/python` by default, with an explicit `M17_PYTHON` override for an
  equivalently configured environment. A dry-run regression test verifies the
  exact command without starting acceptance or creating evidence; acceptance
  criteria and the fail-closed report policy are unchanged.
- Twenty-nine focused offline cases now cover the previously missed M16-M17
  operation lifecycle, API reconciliation/readiness/error, artifact scan and
  lineage, contract rejection, M14 stabilization, and immutable-store failure
  paths. The unchanged repository threshold passes with all 6,897 statements
  and 2,024 branches covered by 512 tests. No production behavior or coverage
  setting changed, and no external service or Kubernetes resource was accessed.
- M17 backend safety is now an explicit recorded offline acceptance command.
  The ASGI boundary rejects malformed lengths and bodies over 1 MiB before
  component logic, preserves a same-origin CORS default, redacts recognized
  credentials from public error text and captured acceptance evidence, and
  requires `X-KRI-Mutation-Approval: approved` on all four Kubernetes mutation
  routes. Focused tests also prove the kubectl cleanup client rejects foreign
  namespaces, Jobs, and other resources before subprocess execution. The
  immutable compatibility manifest 1.0.0 remains unchanged; manifest 1.1.0
  freezes the approval-header OpenAPI contract with envelope SHA-256
  `c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62`.
  Real-service execution and cleanup remain separate mandatory unverified
  checks, so offline safety success cannot produce an accepted decision. All
  526 offline tests pass with 100% statement and branch coverage; Ruff format
  and lint, strict mypy for 67 source files, and `git diff --check` pass. No
  external service, Kubernetes access, traffic, mutation, or experiment ran,
  and no acceptance report was created.
- Fresh immutable offline report `m17-offline-20261119-01` was created against
  compatibility manifest 1.1.0 and validated with report SHA-256
  `80b6b6d4451a85a7fd3f4cbbf99b2a8a52f335c5a4c610dbff8a222b19e6db60`;
  all ten referenced evidence artifacts pass their schema and SHA-256 checks.
  Formatting, linting, strict typing, artifact replay, deterministic evaluation,
  offline reliability, backend safety, repository integrity, and compatibility
  passed. The decision remains correctly `not_accepted`: the branch-covered
  suite recorded 100% statement/branch coverage but failed one Makefile dry-run
  assertion because nested GNU Make added directory-enter/leave lines, while
  the real-service and real-cleanup checks remain `unverified` and cleanup is
  `not_verified`. No external service, Kubernetes access, traffic, mutation, or
  experiment ran.
- The nested-Make dry-run regression from that immutable report is fixed without
  changing the Make target, interpreter selection, or any acceptance criterion.
  The offline subprocess boundary now removes only inherited GNU Make recursion
  variables before starting allowlisted checks, preventing directory-enter and
  directory-leave chatter while preserving the exact configured Python command.
  A simulated nested-Make invocation passes the focused target assertion; all
  36 focused safety/harness/compatibility tests and all 526 offline tests pass
  with 100% statement and branch coverage. Ruff, strict mypy, and diff checks
  pass, with no external-service access or new acceptance report.
- Fresh immutable offline report `m17-offline-20261119-02` validates the fix and
  supersedes the prior offline failure without rewriting it. Its canonical
  report SHA-256 is
  `8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091`;
  all ten referenced evidence artifacts pass schema and digest validation, and
  every offline criterion passed: formatting, linting, strict typing, 100%
  statement/branch coverage, retained-artifact replay, deterministic evaluation,
  offline reliability, backend safety, repository integrity, and compatibility
  manifest 1.1.0. The decision remains correctly `not_accepted` only because
  `real_service_suite` and `real_cleanup` are unverified and cleanup remains
  `not_verified`. No external service, Kubernetes access, traffic, mutation,
  inference, or experiment ran.
- The minimal M17 real-service plan is prepared but unapproved and unexecuted in
  `docs/M17_REAL_SERVICE_ACCEPTANCE_PLAN_V1.md`. Plan
  `m17-real-service-acceptance-20261119-v1` has file SHA-256
  `8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d`.
  It pins the passing offline report, compatibility manifest 1.1.0, retained
  M12/M13/M14 evidence, and one retained effectiveness result for a contained
  recovery check. Separate G1/G2/G3 approvals cover read-only readiness,
  loopback API plus filesystem-only recovery, and cleanup/report validation.
  It authorizes no Kubernetes/Qdrant mutation, load traffic, new observation,
  evaluation, or inference, and requires a reviewed offline-tested runner before
  live execution. Plan validation rechecked every pinned digest; no service was
  contacted and no acceptance action ran.
- The minimal plan-bound M17 real-service runner is now implemented without
  changing the immutable plan (SHA-256 `8bf6ffed...`). Strict schema-1.0
  approvals independently gate G1/G2/G3, with G2 bound to G1 and G3 bound to
  both earlier evidence digests. The runner revalidates every frozen artifact
  and the passing offline report before a fixed ordered action allowlist,
  permits only loopback API calls, explicit read-only dependency probes, and
  fixed Kubernetes GETs, and cannot send the mutation-approval header. Bounded
  redacted evidence and the final report are create-only below
  `.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/`.
  Cleanup may run after a stopped G2, but the failed real-service criterion
  remains mandatory and the report remains `not_accepted`. Thirty-four focused
  offline cases cover approval/evidence chaining, pass/stop/report behavior,
  frozen-digest failures, loopback and kubectl allowlists, response bounds,
  contained state, and process ownership; the orchestration module retains 100%
  statement and branch coverage. All 560 offline tests pass with 100% coverage;
  Ruff format/lint and strict mypy for 71 source files also pass. No external
  service, Kubernetes access, traffic, mutation, inference, experiment,
  approval, or real evidence run occurred.
- A local-only G1 approval checkpoint audit was prepared at
  `docs/M17_G1_APPROVAL_CHECKPOINT_V1.md` without invoking the runner or any
  dependency. Frozen plan/evidence validation passes and the exact prospective
  read-only call set, dependency identities, evidence schema, and stop
  conditions are recorded. The checkpoint is `STOP`, not approvable: the live
  adapter currently marks workload identities as matching without validating
  the returned image/Service identity, and it does not make a missing Pod
  restart count fail G1. Both contradict explicit plan stop conditions and
  require focused offline fixes before any approval or external access.
- The two G1 enforcement gaps found by that checkpoint are fixed offline.
  `identities_match` now validates the configured context/namespace, exact
  Deployment UID/name/ownership labels, the single `application` container's
  pinned configured image, and the Service name/namespace/nonempty UID and
  cluster IP/ownership labels/selector/HTTP port. Pod names and UIDs must be
  unique and nonempty; restart counts must be present nonnegative integers, with
  booleans and strings rejected rather than coerced. Workload readiness also
  requires every Pod Ready. Recorded-object regression cases cover valid state,
  every identity/image/Service drift, missing/negative/wrong-type restarts, and
  duplicate Pod identities without external access. The old STOP checkpoint is
  marked superseded; it grants no approval and a fresh checkpoint is still
  required. All 57 focused runner cases and all 583 offline repository tests
  pass; aggregate statement/branch coverage remains 100%, and Ruff plus strict
  mypy for 71 source files pass.
- A superseding local-only G1 approval checkpoint is prepared at
  `docs/M17_G1_APPROVAL_CHECKPOINT_V2.md`. The unchanged plan SHA-256, frozen
  evidence/contracts, corrected identity/restart enforcement, all 57 focused
  tests, configured dependency identities, and absence of plan-specific state
  revalidated without invoking the runner or any dependency. V2 records the
  exact ordered read-only call set, contained write paths, PASS evidence
  requirements, mandatory stops, prohibitions, and approval sentence. Its
  status is `READY FOR EXPLICIT G1 APPROVAL`; no approval artifact exists and no
  external access or G1 action occurred.
- M17 plan V1 G1 was explicitly approved and executed exactly once on
  2026-11-19. Frozen evidence passed, but the first live read,
  `GET http://127.0.0.1:8000/healthz`, returned connection refused. The runner
  failed closed and persisted immutable STOP evidence with canonical SHA-256
  `955a7982...` (file SHA-256 `9965a141...`); no completed live action or
  Kubernetes baseline was fabricated. No Kubernetes, Prometheus, Qdrant, or
  Ollama call, traffic, mutation, repair, retry, G2/G3 action, or operation-state
  write occurred. The approval SHA-256 is `6a28b635...`; G2 evidence is absent.
  Details are retained in `docs/M17_G1_READ_ONLY_RESULT_V1.md`. Plan V1 cannot
  continue or rerun in place; the STOP evidence remains immutable.
- M17 real-service plan V2 is prepared at
  `docs/M17_REAL_SERVICE_ACCEPTANCE_PLAN_V2.md` with file SHA-256
  `58134428bac8a17b11cf189ab61d9944377ca178902b12372cb2c7fb38557a57`.
  Its only execution-policy change is a separately recorded P1 precondition,
  included in future G1 approval, that starts exactly one repository-root
  `.venv/bin/kri-api` process after fail-closed local operation-store and port
  checks, then stops only that owned process after G1 PASS or STOP. The V1
  plan, approval, STOP evidence, and result hashes are mandatory immutable V2
  inputs; every G1–G3 mutation prohibition, evidence rule, approval boundary,
  and cleanup condition remains in force. The exact future approval scope is
  recorded in `docs/M17_G1_APPROVAL_CHECKPOINT_PLAN_V2.md` (file SHA-256
  `2d8c06eaeab96b0a4aea3db59a7175eeb53eb261e0c923bcb9b73abe1a895aa9`).
  The V2/P1 runner binding is now implemented offline. It requires the exact
  plan digest, literal G1 P1 scope, and byte-identical V1 plan/approval/STOP
  evidence/result; writes a separate create-only digest-bound P1 record; and
  preserves the eight-action G1 sequence. Before process creation it rejects
  an invalid `.venv/bin/kri-api` executable/shebang, missing repository roots,
  an existing port-8000 listener or matching process, invalid/nonterminal
  default operation state, or an existing P1 record. The listener must belong
  only to the spawned PID/start identity. Cleanup runs after G1 returns or
  raises, refuses PID reuse or command drift, and a cleanup/inventory failure
  forces STOP. Seventy-one focused offline tests pass at 100% statement and
  branch coverage for the core contract, including PASS/STOP cleanup and all
  new fail-closed paths. The frozen pre-implementation checkpoint remains
  byte-identical at the digest above. A fresh local-only ready checkpoint is
  validated at `docs/M17_P1_G1_APPROVAL_CHECKPOINT_V2_READY.md`, file SHA-256
  `a5f1e8f34a3e191f311003a170f23e123a26290352c9a1d5d6c0aa1390a0e875`.
  It revalidated the exact V2 plan, literal approval scope, runner/source test
  identities, P1 PID/listener ownership, cleanup-after-return-or-error paths,
  all V1 immutable failure evidence, and the unchanged eight-action G1 order.
  No V2 approval or state exists; no service, acceptance check, HTTP request,
  Kubernetes access, or external dependency access occurred during either
  implementation or checkpoint validation.
- M17 plan V2 P1/G1 was explicitly approved and executed exactly once on
  2026-11-24. P1 started one repository-root `.venv/bin/kri-api` process,
  verified exclusive ownership of its loopback port-8000 listener, and passed.
  G1 validated frozen evidence but stopped fail-closed on `HTTP Error 503:
  Service Unavailable` during the fixed API health/readiness portion. The
  exception left no completed action or observation sequence, so the exact
  failing endpoint/dependency is not established and the remaining false
  checks are fail-closed defaults rather than workload observations. G1 STOP
  evidence has canonical SHA-256 `c0f24e99...` (file SHA-256 `90c959f5...`).
  Mandatory owned-process cleanup then passed: PID `167490` exited and port
  8000 had no listener. The P1 record has canonical SHA-256 `da56e8fb...`
  (file SHA-256 `f0376f70...`), and the approval file SHA-256 is `deae81b8...`.
  There was no retry, repair, G2/G3 action, acceptance workload, inference,
  experiment, or Kubernetes mutation. V1 evidence stayed byte-identical.
  Details are retained in `docs/M17_P1_G1_RESULT_V2.md`, file SHA-256
  `99297936213964b9c54d85e3ee7f2543ce89464d6926bb0bbf744e1172801fb5`.
  Plan V2 cannot continue or rerun in place.
- The M17 V2 G1 503 was diagnosed offline from retained evidence and source.
  The fixed prefix and route implementation prove that only
  `api_readiness`/`GET /readyz` could have produced the retained HTTP 503:
  `/healthz` is static process liveness, while `/readyz` explicitly returns 503
  for aggregate dependency failure. Policy-1.0 discarded the partial action
  sequence and response, so the specific failed dependency cannot be recovered
  without a new authorized read. Forward-only STOP diagnostic policy 1.1 now
  carries the completed action prefix and bounded ordered per-action outcomes
  into fail-closed evidence, including a redacted exception and optional HTTP
  status for the failed action; it never stores an HTTP response body or treats
  the failed action as complete. Credential-named observation fields are also
  redacted. All 599 offline tests pass with 100% statement and branch coverage;
  repository Ruff and strict mypy for 71 source files pass. V1/V2 evidence and
  result hashes remain unchanged, no gate or service was invoked, and no
  Kubernetes access occurred. The diagnosis is recorded in
  `docs/M17_V2_G1_503_DIAGNOSIS.md`, file SHA-256
  `768bc1d5ffaae58662b49fcf779022d264fa884589e145feb228ed1c15022fd5`.
- The complete FastAPI readiness failure surface and a minimal pre-acceptance
  diagnostic are documented in
  `docs/M17_READINESS_DIAGNOSTIC_PROCEDURE_V1.md`, file SHA-256
  `c8371e7a2f6dc2cb00065e9d2e3eed2a817f83c9fdb85561ae9b38b8894c3a74`.
  Any exception from Kubernetes collection, Prometheus readiness, Qdrant
  readiness, Ollama model discovery, artifact/operation-store validation, or
  knowledge-index metadata makes its independent check `not_ready`; any such
  check makes `/readyz` return 503. Current sanitized configuration targets
  `kind-kube-optimizer/payments`, local Prometheus/Qdrant/Ollama endpoints,
  collection `kubernetes_knowledge`, and model `qwen3:4b`. Local-only inspection
  found all three artifact roots accessible and the operation store valid and
  empty; the configured model digest is absent, so `/readyz` does not enforce
  the retained M12 digest even though the acceptance runner does. The prepared
  D1 procedure requires fresh approval, one owned API process, one `/healthz`
  and one bounded/redacted `/readyz` capture, mandatory process cleanup, and no
  retry or repair. The procedure is now implemented but remains unapproved and
  unexecuted. Schema-1.0 approval/evidence contracts bind the exact procedure
  digest and literal D1 scope; evidence is 256-KiB bounded, digest-validating,
  create-only, symlink-contained, and separate from acceptance state. The live
  adapter reuses the proven PID/start-tick/listener ownership controls, disables
  redirects, permits only one GET per exact endpoint with 64-KiB response caps,
  validates the exact six-check contract, and always performs ownership-bound
  cleanup. A valid 503 capture is diagnostic completion, never acceptance
  success; partial calls, drift, malformed evidence, or cleanup uncertainty
  stop fail-closed. Nineteen focused offline cases and all 618 repository tests
  pass with 100% statement and branch coverage; Ruff and strict mypy for 75
  files pass. No service, socket, external dependency, Kubernetes command, or
  acceptance gate was accessed, no diagnostic approval/evidence was created,
  and every V1/V2 evidence hash remains unchanged.
- The M17 readiness diagnostic D1 checkpoint was prepared offline on
  2026-11-24 for fresh diagnostic ID
  `m17-readiness-diagnostic-20261124-v1`. In-memory approval-contract
  validation, the runner's local D0 preflight, and its complete frozen-input
  audit pass against procedure SHA-256 `c8371e7a...`; the prospective contained
  root remains absent. The checkpoint fixes the one-process, two-request,
  bounded/redacted six-check scope, create-only evidence identity, mandatory
  PID/start-tick/listener cleanup, prohibitions, and exact approval sentence.
  Focused offline tests, Ruff, strict mypy, and `git diff --check` pass. No
  approval/evidence file was created, no service was started, no socket or
  dependency was contacted, and D1 remains unapproved and unexecuted.
- D1 for `m17-readiness-diagnostic-20261124-v1` was explicitly approved on
  2026-11-24. Its create-only approval file validates at SHA-256
  `707abf81997ea72f2d7be1a5de10032ce3f9c722eae789fbec162487d4367782`.
  The exact documented runner command was invoked once and stopped before
  runner initialization with `ModuleNotFoundError: No module named 'scripts'`:
  direct script execution did not put the repository root on Python's import
  path for its `scripts.run_m17_real_acceptance` import. No API process was
  started, no `/healthz` or `/readyz` request occurred, and no diagnostic
  evidence file was created. Post-STOP inspection found no matching API
  process and no port-8000 listener; all frozen procedure, checkpoint, and
  V1/V2 identities remain unchanged. The no-retry boundary was honored, so
  this diagnostic ID must not be rerun or repaired in place.
- The M17 readiness diagnostic direct-script bootstrap was corrected offline
  on 2026-11-24. Package imports continue to use
  `scripts.run_m17_real_acceptance`, while direct execution uses the sibling
  module already available on the script directory's standard import path;
  no `PYTHONPATH` override is required. A repository-root subprocess
  regression removes `PYTHONPATH`, invokes the documented script and approval
  argument with a deliberately absent approval, and proves it reaches the
  expected fail-closed approval loader instead of the original
  `ModuleNotFoundError`; it cannot start a service or diagnostic. All 619
  offline tests pass with 100% statement and branch coverage, repository Ruff
  and formatting pass, and strict mypy passes for 75 source files. The consumed
  D1 approval remains byte-identical, its evidence path remains absent, and all
  frozen procedure, checkpoint, and historical V1/V2 evidence identities are
  unchanged. No service, diagnostic, HTTP request, external dependency, or
  Kubernetes operation ran.
- A fresh M17 D1 readiness checkpoint was prepared offline on 2026-11-24 for
  diagnostic `m17-readiness-diagnostic-20261124-v2`, retaining unchanged
  procedure SHA-256 `c8371e7a...` and binding corrected runner SHA-256
  `d27af589...`. Checkpoint SHA-256 is
  `60deeae3e7f650a0106a0ba4ea7b3ffcfd85bed36bd0c6e66e6723aea1582418`.
  The exact repository-root direct CLI parses without `PYTHONPATH`; the
  prospective approval contract, literal scope and sentence, local D0
  preflight, cleanup controls, and complete frozen-input audit pass. Twenty
  focused offline tests, Ruff, strict mypy, and `git diff --check` pass. The
  fresh contained root remains absent, the consumed D1 approval and all V1/V2
  identities remain byte-identical, and the consumed evidence path remains
  absent. No approval was created, service started, diagnostic executed, HTTP
  request sent, or external dependency accessed.
- D1 diagnostic `m17-readiness-diagnostic-20261124-v2` was explicitly approved
  and executed exactly once on 2026-11-24. The approval file SHA-256 is
  `43b891bc40d6b171bdb661fbba83d3e2df2588e6d97bdac252ec83a143c165e4`.
  The bounded capture completed: `/healthz` returned 200, `/readyz` returned
  the permitted diagnostic 503, and all six schema-1.0 checks were retained.
  Kubernetes, the configured Ollama model, and artifact stores were `ready`;
  Prometheus and Qdrant reported connection refused, and `knowledge_index`
  reported the corresponding Qdrant connection failure. Canonical evidence
  SHA-256 is `7c4cb655ad6c9f289754132792df40ec7050a5d92838aba9f93f51b0744d0f93`
  (file SHA-256
  `ef44cf8a7cb29de1585fe380ee6ecb69f5fc4a906b617e8e1c23f448161f7482`).
  Exact request counts were one health and one readiness request; messages are
  bounded/redacted and there are no stop reasons. Owned PID `227801` and its
  listener were removed, cleanup validation passed, and post-run inspection
  found no matching process or port-8000 listener. No retry, repair,
  acceptance gate, workload traffic, experiment, inference, or mutation ran;
  all historical identities remain unchanged.
- The M17 dependency restoration path was inspected read-only and documented
  on 2026-11-24 in plan
  `m17-readiness-dependency-restoration-20261124-v1`, SHA-256
  `ad06da6892a4328e68b4abd86b39f29518f96ffe4a9ad5811275326913bb329e`.
  Prometheus is healthy in-cluster at its existing Deployment, Service, and
  endpoint; only the absent owned loopback port-forward blocks host access, and
  its TSDB uses ephemeral `emptyDir` storage that M17 readiness need not
  restore. The only retained Qdrant container is stopped, maps host port 6334
  instead of configured port 6333, and mounts named volume
  `kic_m6_qdrant_data`. A temporary read-only copy of that 369-MiB volume found
  only `kubernetes_incident_knowledge_m6`, with incompatible 128-dimensional
  cosine vectors, no aliases, no snapshots, and no `kubernetes_knowledge`
  collection. Therefore a no-rebuild reuse path does not exist: the required
  384-dimensional collection would need either a separately identified
  compatible volume/snapshot or an explicitly approved create/synchronize
  mutation. The plan separates GET-only revalidation, owned Prometheus access,
  Qdrant endpoint/data resolution, bounded verification, and cleanup, but
  stops before presenting any live gate as approval-ready. The temporary copy
  was removed; no service/container was started, no port-forward or data write
  occurred, and all historical evidence hashes remain unchanged.
- A minimal missing-collection reconstruction plan was prepared offline on
  2026-11-25 as `m17-qdrant-knowledge-reconstruction-20261125-v1`, SHA-256
  `28c794f3aa4d8fbaaef9f08f05e51bf24ee6e91b2980911b6f1019ba428de1a9`.
  The digest-bound M7 repository validates six immutable documents with two of
  each required type; deterministic replay produces 26 unique chunks and UUIDv5
  point IDs with aggregate identity digest `d3eac6e3...`. The M8 dataset
  canonical digest remains `1e8d1530...`; all 18 judged chunk IDs resolve.
  The index identity is schema 2.0, embedder 2.0,
  `sentence-transformers/all-MiniLM-L6-v2`, 384/Cosine. Offline replay proves
  state-idempotent sync and collection-scoped mutation, so the historical
  128-dimensional `kubernetes_incident_knowledge_m6` collection remains outside
  the target. The live plan permits one sync only, using the existing stopped
  Qdrant container on its reconstruction-only port 6334, with pre/post complete
  logical M6 digests and mandatory owned-container cleanup. Execution remains
  blocked before approval because FastEmbed 0.9.1 resolves the model to
  `Qdrant/all-MiniLM-L6-v2-onnx`, but that ONNX artifact is not cached and M7/M8
  do not retain its binary digest. A separate gate must first freeze and acquire
  the exact model revision/files; implicit download during the write gate is
  prohibited. All 82 focused M6–M8 tests, Ruff, strict mypy, and
  `git diff --check` pass. No model was loaded, service started, vector created,
  Qdrant data written, or acceptance gate executed.
- A separate FastEmbed model acquisition plan was prepared offline on
  2026-11-25 as `m17-fastembed-model-acquisition-20261125-v1`, SHA-256
  `6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569`. It freezes the
  FastEmbed 0.9.1 registry/runtime identities, the only eligible Hugging Face
  repository and six-path allowlist, a dedicated repository-local staging and
  final cache, strict cleanup boundaries, and separate R1 metadata, A1 staged
  acquisition/digest capture, and A2 cache-admission/offline-load gates. The
  required Qdrant ONNX snapshot is absent locally, and neither FastEmbed nor
  retained M7/M8 evidence records its upstream commit or content SHA-256
  values. Because ordinary Hub Git blob IDs are not universally SHA-256, the
  plan remains fail-closed: R1 must resolve an exact revision, A1 must acquire
  only that revision into isolation and freeze every file digest, and a new
  manifest-bound approval is required before admission. No model or metadata
  was downloaded, no model was loaded, no service or port was used, no
  reconstruction ran, and historical evidence remains unchanged.
- The exact prospective R1 scope for that plan was frozen offline on
  2026-11-25 as checkpoint `m17-fastembed-r1-checkpoint-20261125-v1`, SHA-256
  `71d6baa27247f167d3f0c1ef5ab97c2ac99922277bdc1442b64b31a56cdc066f`. It binds
  one default-revision metadata resolution and one tree-metadata listing at
  the returned commit for repository `Qdrant/all-MiniLM-L6-v2-onnx`, retains
  only the six FastEmbed-permitted path records, permits one bounded
  create-only identity record, and explicitly excludes content downloads,
  caches, FastEmbed initialization, A1/A2, services, and reconstruction. The
  checkpoint remains STOP rather than approval-ready: the frozen acquisition
  plan requires a purpose-built, offline-tested R1 runner, but no such runner
  or tests exist. An exact prospective approval sentence is retained only for
  the fresh runner-bound checkpoint; it is not actionable from the STOP
  checkpoint. Preparation contacted no external service and created no
  model-acquisition state.
- The minimal FastEmbed R1 metadata-resolution runner was implemented and
  verified offline on 2026-11-25. The typed core
  (`src/kri/model_acquisition.py`, SHA-256
  `c1fc58bff1c619f1610789b72117cd6828bb43b446ae72025bbe5e3d95564809`)
  accepts only the exact R1 approval/plan/repository/scope, rejects any
  pre-existing staging/final/default cache, and stores one bounded canonical
  digest envelope create-only at the exact evidence path. The direct runner
  (`scripts/run_m17_fastembed_r1.py`, SHA-256
  `9ba12c4d154dc1f9454a929ac255cc12848ef27e41ae697c25c2d05fe4c5630a`)
  uses two no-redirect, no-retry standard-library JSON requests only: one
  default-revision resolution and one tree listing pinned to the returned
  40-hex commit. It retains exactly the six permitted path records, rejects
  redirects, pagination, malformed or oversized responses, missing mandatory
  paths, duplicate paths, and external-data candidates, and imports neither
  FastEmbed nor its download client. All 48 focused tests pass with 100%
  statement/branch coverage; the full offline suite passes with 667 tests and
  repository-wide 100% statement/branch coverage. Ruff and strict mypy pass.
  The frozen acquisition/reconstruction plans, prior STOP checkpoint, and D1
  evidence retain their exact hashes; no external request, model download,
  cache/evidence creation, FastEmbed initialization, A1, or A2 occurred. The
  prior R1 checkpoint remains immutable and STOP; a fresh checkpoint must bind
  these runner/test identities before approval.
- A fresh runner-bound R1 approval checkpoint was prepared offline on
  2026-11-25 as `m17-fastembed-r1-checkpoint-20261125-v2`, SHA-256
  `6f9cc7a3b7f15027ba2d8f5bb58501aaff5e72a898944c404950219009aa80bc`.
  It binds acquisition plan SHA-256 `6c674428...`, typed-core SHA-256
  `c1fc58bf...`, runner SHA-256 `9ba12c4d...`, the exact two logical Hugging
  Face metadata GETs, six retained path records, immutable commit requirement,
  response/tree/evidence bounds, create-only paths, and explicit exclusion of
  all content, cache, FastEmbed, A1/A2, service, and reconstruction operations.
  The exact approval contract and sentence validated in memory; all 48 focused
  tests again passed with 100% statement/branch coverage, Ruff, and strict
  mypy. The V1 STOP checkpoint remains byte-identical. No external service was
  contacted, no approval/evidence/cache state was created, and R1/A1/A2 remain
  unexecuted pending exact approval.
- Exact R1 approval was received and executed once on 2026-11-25 for plan
  `m17-fastembed-model-acquisition-20261125-v1`. Approval file SHA-256 is
  `dab44a4891872f2e0a9ad7697e7cc4be5249f4726f273bd8f28a36a738ec814b`.
  The two bounded metadata operations passed and resolved immutable upstream
  commit `d13954661f83248295ba75c1ed411eef3b7b936e`. Canonical evidence SHA-256 is
  `adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b`;
  evidence-file SHA-256 is
  `ff4dfe546097cf196ad1e2ab2db41cf09e455c09d46928aafdd2657345cd8c5f`.
  The tree contained eight entries and no external-data candidate. All three
  mandatory paths and optional `config.json`/`special_tokens_map.json` are
  present; `preprocessor_config.json` is explicitly absent. The five present
  permitted files total 91,102,036 declared bytes. `model.onnx` is LFS object
  SHA-256 `bbd7b466f6d58e646fdc2bd5fd67b2f5e93c0b687011bd4548c420f7bd46f0c5`;
  ordinary Git blob identifiers for the smaller files are retained but are not
  misrepresented as content SHA-256 values. R1 stopped before content access:
  no model/config bytes, cache, FastEmbed initialization, A1, A2, service, or
  reconstruction operation occurred.
- The minimal A1 isolated-acquisition runner and approval checkpoint were
  prepared offline on 2026-11-26 for that immutable R1 result. The typed core
  (`src/kri/model_acquisition_a1.py`, SHA-256
  `3f336531733023b28102d2ec6ef6ab394d8e0921c019337057cc2d96d463bf9e`)
  and direct CLI (`scripts/run_m17_fastembed_a1.py`, SHA-256
  `a65dc65ed882a24b9c21ba6b3022b4e5fcfd0f99fe1006c0a298cd24a510f896`)
  bind the exact plan, passing R1 evidence, commit
  `d13954661f83248295ba75c1ed411eef3b7b936e`, runner identity, five paths,
  declared 91,102,036-byte ceiling, and isolated staging snapshot. Acquisition
  is limited to five pinned HTTPS GETs without retry; it verifies the ONNX LFS
  SHA-256, recomputes each small-file Git blob identity, calculates SHA-256 for
  every file, then independently rejects extra/missing, symlinked, escaping,
  non-regular, size-changed, or digest-changed snapshot content. FastEmbed
  0.9.1 source proves the R1-absent `preprocessor_config.json` is optional for
  this exact text tokenizer path and it is neither requested nor fabricated.
  Evidence is bounded and create-only, records staging retention without
  cleanup authority, and cannot admit cache content or execute A2. Forty-seven
  focused tests and all 714 offline tests pass with 100% statement/branch
  coverage; repository Ruff, formatting, strict mypy for 83 files, and
  `git diff --check` pass. Approval checkpoint
  `m17-fastembed-a1-checkpoint-20261126-v1` has SHA-256
  `23e5ce5508dc3fdf95219e00821ade5d2bb14654dcfe88d410df1f0322cbf111`
  and is approval-ready, but no approval, staging, evidence, download, cache
  admission, FastEmbed/ONNX initialization, A2, or external-service operation
  occurred.
- A1 was explicitly approved and executed exactly once on 2026-11-26. The
  create-only approval file SHA-256 is
  `d2c9678b6d24646411b5ed31ead94a94334191210266fc7e4da20cfe7b20fd04`.
  The runner stopped fail-closed on the first `model.onnx` request because its
  redirect target was outside the frozen host allowlist. It issued one file
  request, accepted zero bytes, marked the remaining four files pending, and
  retained an empty owned snapshot directory with cleanup status
  `staging_retained_no_cleanup_authority`. Canonical evidence SHA-256 is
  `73cc9d43266ac554ae27382cacc939bfecaa8c5a0f8c5a617255738f0374ffb3`;
  evidence-file SHA-256 is
  `8fa5eef22224c4eaf06caaa02e1a1e53f9843b5a1fe346dc847ce0be4e7243be`.
  No retry or repair ran, no file content was retained, the admitted/default
  caches remain absent, and FastEmbed/ONNX, A2, and reconstruction were not
  executed. The consumed A1 identity cannot be rerun; any redirect-policy
  diagnosis, cleanup, revised acquisition, or later gate requires a separate
  plan/checkpoint and approval.
- The A1 redirect STOP was diagnosed and policy 1.1 was implemented entirely
  offline on 2026-11-26 without changing the consumed runner or evidence. The
  historical reason combines redirect count above three, non-HTTPS scheme, and
  target-host rejection; because policy 1.0 retained neither redirect count nor
  target category, the exact URL, hostname, and individual predicate cannot be
  recovered and are not fabricated. Installed Hugging Face Hub 1.33.0 source
  confirms that its resolver treats the first off-Hub `Location` as a signed
  content target rather than using a fixed CDN list. The separate policy 1.1
  component (`src/kri/model_acquisition_redirect.py`, SHA-256
  `1b7f2ffe20db150951f5f12a3abf0b14113a809786d3131d8230b0e5e8d759de`)
  permits one structurally safe external hostname selected only by the first
  off-Hub transition in an exact pinned-source chain. It preserves HTTPS,
  credentials, fragment, DNS/IP, port, authorization, later-host, final-host,
  and three-redirect gates with categorical redacted failures; file bytes still
  require all original size and digest checks. Nineteen focused tests and all
  733 offline tests pass with 100% statement/branch coverage; Ruff, formatting,
  strict mypy for 85 files, and `git diff --check` pass. The retained snapshot
  remains empty, caches absent, and no request, download, cleanup, retry, or A2
  operation occurred. Policy 1.1 is not wired to an executable acquisition; a
  new plan/checkpoint and approval remain mandatory.
- FastEmbed acquisition plan V2 was prepared offline on 2026-11-26 as
  `m17-fastembed-model-acquisition-20261126-v2`, SHA-256
  `20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c`.
  It changes only the redirect boundary to policy 1.1, retains commit
  `d1395466...`, the exact five-file 91,102,036-byte manifest, all LFS/Git/content
  SHA-256 and snapshot-rescan gates, and separates new V2 approval/evidence/
  staging paths from the immutable R1 and A1 V1 artifacts. The retained empty
  V1 snapshot is an input identity and receives no cleanup authority.
- A newly versioned A1 V2 core and CLI integrate redirect policy 1.1 without
  changing the consumed V1 implementation. Core SHA-256 is
  `a882f97e115ee73e2d25cc90abf73ecec795213a850d04fd172f26488f4f5823`;
  CLI SHA-256 is
  `f6bc9403943ee628b748ee87130d8efed00c2e472d8ae0f8f4d6e60c7f2bde39`.
  The backend carries per-request redirect state through final-response
  validation before opening a body, while preserving no-retry, five-request,
  exact-byte, LFS/Git/SHA-256, and contained snapshot checks. Approval and
  evidence contracts bind the V2 plan/runner/policy plus R1 and V1 canonical/
  file digests; evidence remains bounded and create-only. Sixty-one focused
  redirect/V2/CLI tests and all 775 offline tests pass with 100% statement and
  branch coverage; Ruff, formatting, strict mypy for 89 files, in-memory exact
  approval validation, real-repository frozen preflight, and `git diff --check`
  pass. Approval checkpoint `m17-fastembed-a1-v2-checkpoint-20261126-v1` has
  SHA-256
  `5a90b5e94942e71b13d0fe8980e3cdb8a34d4448d28abec2bb1fe4ad745b316b`
  and is approval-ready, but no approval, request, download, staging, evidence,
  cache change, acquisition, or A2 operation occurred.
- A1 V2 was explicitly approved and executed exactly once on 2026-11-26. The
  create-only approval record has SHA-256 `2c70e5175b6e649c2036401ed6ebcc22673c72fe664a394fb0689a054032a69f`.
  All five pinned files were acquired in five requests into only the frozen V2
  snapshot, totaling exactly 91,102,036 bytes. The LFS object and four Git
  blobs match their R1 upstream identities, and independent staged-file
  SHA-256 verification passed. The bounded immutable evidence file has SHA-256
  `62351cc46097bf7ec4fa376a8e7a0a883d1ec3bbf5cf56aa7b897066371a2ca5`
  and canonical evidence SHA-256
  `c6f71b0db906adedb39c7581635fc62ddd61b797e1d4501b38bc08f415586f3f`.
  Both cache locations remain absent; no refs/main, FastEmbed/ONNX
  initialization, A2, reconstruction, service, or experiment operation ran.
  The retained V1 approval and STOP evidence remain byte-identical, and its
  snapshot remains outside the V2 write boundary.
- M17 A2 and Q1 restoration runners were completed offline on 2026-11-26.
  A2 core/CLI SHA-256 values are `10b37799...` / `570eb302...`; the runner
  rehashes the passing A1 V2 evidence and exact five-file tuple, writes only the
  pinned local ref, atomically renames the complete staging root into the absent
  frozen cache, and persists bounded create-only PASS/STOP evidence. Static
  validation against the pinned FastEmbed 0.9.1 source and a same-filesystem
  hard-link replay of all 91,102,036 retained bytes passed. The installed Hub
  client also resolved that temporary layout with `local_files_only=True` to
  the exact commit/file set without importing or constructing FastEmbed. A2
  checkpoint SHA-256 is `15accc98...` and is ready
  for separate approval; A2 was not executed and its cache/evidence paths remain
  absent.
- Q1 core/CLI SHA-256 values are `fb2d6022...` / `a665a504...`. The runner
  reuses the existing knowledge/index components, binds all frozen M7/M8 source
  and 26-point identities, verifies the retained container/image/volume,
  inventories M6 vectors and payloads before and after one offline sync,
  validates the exact target collection, and guarantees owned-container cleanup
  without deletion or repair authority. Its prepared checkpoint SHA-256 is
  `ff142d1e...`, but it correctly remains blocked rather than approval-ready:
  the mandatory A2 canonical/file digest pair cannot exist until A2 passes.
  Forty-two focused tests and all 817 repository tests pass with 100% statement
  and branch coverage; Ruff, formatting, strict mypy for 97 source files,
  frozen-artifact checks, exact in-memory A2 approval validation, and
  `git diff --check` pass. No A2/Q1 command, service, model initialization,
  embedding, Qdrant access, network access, or historical-artifact mutation
  occurred.
- A2 was explicitly authorized and executed exactly once on 2026-11-26. The
  immutable approval file SHA-256 is `4be20fd5...`; the admitted FastEmbed
  cache contains only the pinned ref and five verified files at commit
  `d1395466...`. Canonical A2 evidence SHA-256 is `e1f73b45...` and its
  create-only envelope file SHA-256 is `08d1a37c...`. The atomic rename removed
  the consumed staging root, all A1 V1/V2 historical hashes remain unchanged,
  and no model was initialized.
- The Q1 offline preflight passes against the actual A2 cache and evidence. It
  revalidated all five file digests, the pinned 384-dimensional/Cosine
  configuration, six immutable M7 documents, canonical M8 data, 26 unique
  deterministic point IDs, and point-manifest SHA-256 `d3eac6e3...` without
  Docker or Qdrant access. The regenerated checkpoint was subsequently
  consumed exactly once.
- Q1 started only the retained Qdrant container and stopped before collection
  reads or synchronization when its single readiness request failed. Immutable
  schema-valid STOP evidence has canonical SHA-256 `0c222807...` and file
  SHA-256 `45ab92e4...`; it records `sync_count: 0` and verified
  owned-container cleanup. The approval cannot be retried. Source review shows
  the runner waits for TCP but retains no per-request detail for the immediate
  HTTP `/readyz` failure, so a bounded read-only stopped-container/log
  diagnostic checkpoint was prepared rather than guessing or restarting.
- The approved read-only Q1 diagnostic executed exactly one container inspect,
  one matching image inspect, and one 200-line log read with no container or
  network mutation. Canonical/file evidence SHA-256 values are `80d0dbc3...` /
  `7b47933b...`. The exact container/image/volume identities remain intact. The
  container ran only 293 ms during Q1 V1, and the newest log segment ended at
  the startup banner before collection recovery or the REST-listening marker;
  historical starts show those markers occur later. This establishes a
  high-confidence Docker-port-versus-HTTP-readiness race, not observed storage
  or identity failure.
- Q1 V2 plan `m17-qdrant-knowledge-reconstruction-20261126-v2`, SHA-256
  `e080ba66...`, changes only readiness stabilization. Its isolated core/CLI
  SHA-256 values are `96333a34...` / `02a99868...`. Policy 2.0 retries only
  transient transport failures and HTTP 503 for at most 30 seconds/60 attempts,
  immediately stops on permanent HTTP failures, bounds response bodies, and
  preserves the one-sync and owned-cleanup contracts. Five V2 regressions and
  all 822 repository tests pass with 100% statement/branch coverage; Ruff and
  strict mypy for 105 files pass. The V2 checkpoint is approval-ready, but Q1
  V2, D1, service restoration, and acceptance were not executed.
- Q1 V2 was approved and executed once on 2026-11-27. The approval file
  SHA-256 is `93815eee...`. Readiness policy 2.0 succeeded after two HTTP
  attempts and the complete pre-sync M6 inventory SHA-256 was
  `efe659a2...`; the single synchronization subprocess then failed before
  returning an accepted summary. Schema-valid STOP evidence has canonical/file
  SHA-256 values `28292e5c...` / `ca08f98b...`, records no successful sync,
  and verifies owned-container cleanup. No retry occurred. Because the indexer
  creates the target before model embedding and the runner did not retain
  subprocess stderr, partial target state and the exact model-load failure are
  unresolved. A single combined read-only Qdrant inventory/offline model-load
  diagnostic checkpoint is prepared; D1 and M17 G1–G3 remain blocked.
- Dependency restoration procedure V2 preserves the existing Prometheus
  Service and retained Qdrant container/volume, uses their existing loopback
  bindings 9090 and 6334, requires Q1 PASS before startup, and makes cleanup
  ownership-bound. Real-service recovery plan V3 reuses the passing offline
  report and all retained V1/V2 evidence, but remains blocked on Q1, a passing
  dependency session, and a fresh runner binding; consumed V2 is not retried.
  A post-admission test was corrected to select the admitted cache after the
  staging root is atomically consumed. All 128 focused tests and all 817
  repository tests pass; 9,547 statements and 2,752 branches retain 100%
  coverage. Ruff formatting/lint, strict mypy for 102 files, immutable-evidence
  validation, and `git diff --check` pass. No Q1, service startup,
  port-forward, Kubernetes mutation, embedding, inference, experiment, or
  acceptance gate ran.
- M16 now includes schema-1.0 filesystem-backed operations for inference,
  paired quality evaluation, and recommendation-effectiveness evaluation. The
  existing synchronous APIs remain unchanged; additive HTTP 202 submission,
  status/list, and cancellation routes expose queued, running, succeeded,
  failed, cancelled, and timed-out states with UTC timestamps, bounded
  progress, request digests, structured failures, and exact immutable result
  references.
- Operation records use atomic, fsynced replacement in a separate bounded state
  root with safe IDs, file-count/size limits, symlink rejection, digest-checked
  request payloads, stable pagination, and idempotency-key binding. A bounded
  thread pool and pending limit enforce capacity. Queued and cooperative-stage
  cancellation/timeouts retain explicit terminal states; results already
  produced by an owning component are persisted rather than discarded.
- Startup recovery resubmits only work that was durably queued. Interrupted
  running work is never blindly rerun: exact owning stores are checked first,
  a valid existing result is reconciled to success, and absent/invalid results
  become explicit interruption or validation failures. Recovery and revision
  counts remain inspectable.
- `/readyz` independently probes Kubernetes, Prometheus, Qdrant, the configured
  Qwen3 model/digest, local artifact/state roots, and the knowledge index using
  read-only calls. It returns every check and HTTP 503 when any dependency is
  unavailable; `/healthz` remains process-only liveness. Offline tests cover
  readiness failure without contacting real services.
- The FastAPI service now composes the existing M12 inference/independent
  validation runner, M13 paired quality evaluator, M14 read-only effectiveness
  evaluator, and M15 catalog/lineage component without reimplementing their
  rules. New versioned routes create and retrieve immutable inference, quality,
  and effectiveness artifacts; expose validation reports and bounded run
  summaries; and provide filtered catalog pages, digest-checked inspection,
  complete lineage graphs, and bounded ancestor/descendant traversal.
- M16 production construction wires the existing owning stores and configured
  Qwen3 client. Exact M9 packages and M12 paired runs are loaded from their
  stores, M14 plan/approval/manifest identities are contract-checked, and all
  outputs are persisted atomically with duplicate IDs rejected. Structured
  errors distinguish missing, conflicting, invalid, and drifted artifacts.
  The new routes add no Kubernetes client or mutation path; offline API tests
  prove inference, quality, and effectiveness creation leave the injected
  workload, Kubernetes collector, and Prometheus collector untouched. All 447
  offline tests, repository Ruff formatting/lint, strict mypy for 20 source
  files, and `git diff --check` pass; no Kubernetes access or experiment ran.
- M15 adds schema-1.0 read-only catalog, entry, parent-reference, page, lineage
  edge, and graph contracts plus an in-memory filesystem implementation. It
  recognizes experiments, observations, analyses, operational RAG evidence,
  retrieval datasets/evaluations, LLM inputs, inference/validation artifacts,
  M13 datasets/evaluations, and M14 plans, trial manifests, and effectiveness
  reports. File-byte, canonical-payload, and raw-source digests remain distinct;
  links are extracted only from owning identity/digest fields.
- Catalog discovery is deterministically ordered and bounded by configured
  roots, JSON file count, file size, page size, inspection size, and graph
  traversal depth/node count. Exact lookup, stable filtered pagination, bounded
  inspection with post-scan drift detection, and ancestor/descendant traversal
  are read-only. Symlink escapes are reported without reading their targets.
  Invalid, unsupported, duplicate, orphaned, digest-drifted, and cyclic history
  remains visible through structured entries, edges, and issues; no filename or
  timestamp inference repairs it and no database/index is authoritative.
- The retained `evaluation`/`results` scan found 201 JSON files: 120 validate as
  supported artifacts across all required M15 families, while 72 unsupported
  auxiliary JSON files and nine invalid historical artifacts remain explicit.
  The graph contains 126 explicit edges: 112 validate and 14 correctly report
  missing retained parents, with the duplicate V4 manifest identity also
  visible. The V6 manifest resolves its plan and all eight experiment/
  observation references; both policy-1.0 and policy-1.1 reports resolve the
  exact V6 plan. The M9 analysis/RAG/LLM-input closure and all 17 M13 dataset,
  inference, and input references validate. Mixed experiment schemas 1.0, 1.1,
  and 1.2 are supported. Rebuild, corruption, unsafe-path, digest-mismatch,
  pagination, inspection drift, duplicate, missing-link, and cycle tests are
  offline fixtures. All 411 tests, repository Ruff and formatting, strict mypy
  for 56 source files, and `git diff --check` passed. No Kubernetes access,
  database, artifact rewrite, application traffic, or experiment occurred.
- M14 adds schema-1.0 digest envelopes for a preflight plan and outcome report,
  a separate approval record, digest-bound repeated trial manifests, explicit
  performance/efficiency objectives and regression guardrails, per-trial
  optional measurements, uncertainty and confounder retention, variation,
  evidence references, and separate rollback/cleanup verification.
- The existing A/B evaluator now has a read-only M14 mode. It verifies artifact
  containment and digests, terminal lifecycle, workload/load/configuration
  identity, observation windows, repetitions, and measurement sufficiency. It
  classifies sufficient evidence as effective, ineffective, or harmful and
  forces missing, incomparable, corrupted, or confounded evidence to
  inconclusive. It contains no Kubernetes mutation path and refuses report
  overwrite.
- Effectiveness policy 1.1 treats a successful empty Kubernetes Events result
  as complete negative evidence. New collections store `events: []` without a
  missing-data marker. Offline evaluation suppresses only the exact legacy
  `kubernetes/events/no related events were reported` warning when the retained
  event set is empty; collection
  failures, malformed/timestampless related events, and every other missing or
  invalid required input remain blocking. Policy-1.0 reports remain parseable
  and immutable.
- Deterministic M14 execution gates now evaluate a fresh, digest-bound evidence
  record immediately before every trial. They require exact positive plan
  approval, the complete prior-trial sequence with terminal schema-1.2
  lifecycle evidence, exact role configuration, Ready Pods, healthy monitoring
  targets, finite samples for all ten metric families, a stable node/co-tenants,
  and complete timestamped event evidence. Schema 1.1 baseline gates require a
  separately approved, plan-bound Pod name/UID/count snapshot and reject count
  increases, decreases, or identity replacement; candidate gates require zero
  restarts on every check. Post-cursor events retain rollout,
  prior-measurement-window, or inter-trial scope; a warning in any class returns
  `stop`. The read-only command persists the decision without overwriting
  evidence and exits nonzero on a stop.
- M13 adds a versioned, digest-bound quality dataset with distinct author and
  reviewer roles, leakage notes, two retained finding-bearing incident cases,
  fixed Qwen3 identity/options, two repetitions, reviewed facts,
  uncertainties, recommendations, citation judgments, exclusions, and
  provenance.
- Prompt 1.5 uses a minimal semantic projection, compact positional prose,
  dynamically exact arrays, and printable digit-free regex length bounds. The
  adapter preserves the raw response, rejects count/chunk-ID mismatches, and
  attaches only immutable M9 identities, numerical claims, analysis citations,
  recommendation values, and uncertainty source text before independent M12
  validation. Prompt 1.4 remains replayable for dataset 1.0.0.
- The deterministic paired evaluator records all trial/input/output digests,
  statuses, failures, validation issues, latency, metric numerators and
  denominators, missing candidate scores, paired differences, variability, and
  improved/regressed/inconclusive outcomes. Immutable replay uses the same
  retained M12 artifacts without contacting Ollama.
- Git repository initialized.
- Initial architecture and project requirements defined.
- Installable Python 3.12+ package and `src` repository layout created.
- Runtime and development dependencies declared with bounded major versions.
- Environment-based configuration added with required-value and URL validation.
- Offline configuration tests cover successful and failure behavior.
- Ruff, mypy, pytest, branch coverage, and aggregate verification commands added.
- M0 acceptance criteria and developer setup documented.
- Versioned workload, load, and experiment lifecycle contracts implemented.
- Hardened disposable HTTP application and rate-controlled load image added.
- Configurable Deployment and Service rendering implemented.
- Independent per-experiment load Jobs and atomic JSON records implemented.
- Scoped `kubectl` controller and explicit workload CLI implemented.
- M1 safety boundary, acceptance criteria, and operator workflow documented.
- Thread-safe Prometheus HTTP counters, error counters, and latency histogram
  added to the disposable application at `/metrics`.
- Workload Pods annotated for direct per-Pod scraping.
- Project-owned disposable Prometheus, read-only discovery RBAC, cAdvisor metric
  filtering, bounded resources, and six-hour ephemeral retention added.
- Canonical PromQL added for CPU, throttling, memory, throughput, errors, and
  latency without missing-value substitution.
- M2 acceptance criteria, source-series units, architecture, and operator
  procedure documented.
- Versioned raw Kubernetes and Prometheus snapshot contracts added with a
  shared Deployment UID identity and UTC observation timestamps.
- Read-only Kubernetes collection added for Deployment resourceVersion,
  container requests/limits, Pod identity/readiness/restarts, and related
  events using explicit context and namespace on every command.
- Read-only Prometheus range collection added for all M2 source series, scoped
  to the observed namespace, workload, application container, and Pod names.
- Structured missing-data reporting added for absent Kubernetes observations,
  absent Pod status, missing events, and empty expected Prometheus families;
  no missing observation is converted to zero.
- External command/transport, response-schema, timestamp ordering/range, and
  identity mismatches now fail explicitly.
- Versioned observation, normalized-series, quality-report, provenance, and
  inspection-summary contracts added.
- Deterministic structural normalization maps all ten M2 source metrics to
  canonical signals, kinds, units, aggregation scopes, and stable labels while
  retaining unchanged samples and embedded raw inputs.
- Quality classification now distinguishes complete, degraded, and insufficient
  observations with explicit source-missing, family coverage, counter sample,
  counter reset, histogram bound, unit, label, unknown-series, and collision
  findings.
- SHA-256 raw-source provenance, atomic immutable JSON storage, bounded
  inspection, digest validation, and exact deterministic replay added.
- Versioned analysis contracts added for sufficiency, statistics, detected
  conditions, source evidence, provenance, risks, and bounded recommendations.
- Replay-validated deterministic analysis now calculates per-Pod/container CPU,
  throttling, and memory statistics and workload-level HTTP throughput, error,
  mean-latency, and histogram-p95 statistics without fabricating missing values.
- Policy version 1.1 detects CPU throttling, CPU and memory limit pressure, and
  request mismatch at documented inclusive thresholds with exact evidence links.
- Recommendations are increase-only, Kubernetes-unit rounded, capped at twice
  current resources and applicable configured limits, and explicitly require
  approval. Insufficient evidence suppresses conditions and recommendations.
- Canonical M6 knowledge now contains two Kubernetes references, two diagnostic
  runbooks, and two historical project incidents as readable Markdown.
- A semantic-versioned JSON manifest records stable IDs, document versions,
  verification state, verifier and UTC time, sorted tags, explicit source
  provenance, repository-relative paths, and SHA-256 content digests.
- The read-only knowledge repository validates manifest contracts, type
  coverage, deterministic ordering, path containment, checksums, Markdown
  titles, and registration completeness before loading, retrieval, or bounded
  inspection.
- A versioned deterministic Markdown chunker produces stable, bounded chunks
  with UUID point IDs, exact text digests, document metadata, verification
  state, and source provenance.
- Production indexing and retrieval share the local pretrained
  `sentence-transformers/all-MiniLM-L6-v2` model through FastEmbed and validate
  its normalized 384-dimensional cosine vectors. Offline tests inject a
  deterministic model double and never download weights.
- Explicit Qdrant synchronization creates or validates only the configured
  collection, upserts current derived points, and deletes only stale points
  bearing the project ownership marker.
- A read-only Python inspection API lists canonical documents, reports index
  metadata, inspects bounded document-scoped chunks, resolves exact chunks, and
  returns bounded verified-only retrieval results with validated payloads.
- Analysis-grounded retrieval creates one query per recommendation and groups
  remaining condition types, retaining every originating M5 condition,
  statistic, and measurement-evidence reference with the retrieved chunks.
- Operational queries use deterministic reference/runbook/incident intent
  scoping and an 85% semantic/15% exact-term rerank over 20 candidates while
  preserving the semantic, lexical, and final scores.
- A fixed six-case, independently reviewed graded dataset covers CPU, memory,
  missing-data, and historical-incident retrieval with a canonical digest and
  explicit Recall@5, MRR@5, and nDCG@5 thresholds.
- A versioned M9 builder validates paired M5/M8 identity, source digest,
  sufficiency, finding coverage, and every referenced condition, statistic, and
  measurement-evidence ID before constructing an LLM handoff.
- M9 preserves exact M5 conditions, recommendations, numerical values, units,
  risks, and uncertainties while selecting only their complete transitive
  statistic/evidence closure; it performs no analysis or numerical formatting.
- Retrieval input is bounded to three ranked hits per query, twelve
  deduplicated 600-character excerpts, and fifty queries. Counts, component
  scores, chunk/point IDs, content digests, and canonical source provenance
  retain explicit traceability and expose omissions.
- Canonical digests bind the complete M5 and M8 inputs. Immutable atomic JSON
  storage adds a package digest, rejects overwrite and corruption, and exposes
  a bounded inspection summary.
- A versioned FastAPI application now exposes explicit workload and load
  controls, current Kubernetes state, raw live Prometheus metrics, immutable
  observation creation/loading/inspection, deterministic analysis, RAG
  evidence, and persisted LLM-input creation/loading/inspection.
- M10 composes the existing service boundaries through injected protocols and
  offloads blocking Kubernetes, Prometheus, filesystem, embedding, and Qdrant
  work from the event loop. Production construction validates settings first;
  offline tests replace every external boundary.
- Structured API failures distinguish request validation, missing artifacts,
  lifecycle or immutable conflicts, invalid analysis/input, and external
  dependency failures. Qdrant synchronization and LLM inference remain outside
  all API read and analysis routes.
- The documentation roadmap now extends through M18. M12–M17 are a mandatory
  backend gate covering local Qwen3 inference and independent validation,
  paired RAG evaluation, recommendation-effectiveness experiments, artifact
  lineage, complete FastAPI orchestration, and real-service backend acceptance;
  M18 is the final production-oriented React UI. Planned contracts and safety
  boundaries preserve all completed M0–M11 responsibilities and artifacts.
- M12 adds versioned contracts for explicit RAG mode, bounded inference
  options, numerical claims, citations, problem/recommendation explanations,
  preserved uncertainties, validation issues, accepted-output bindings,
  failures, immutable run envelopes, and bounded inspection summaries.
- The local inference runner consumes only a digest-valid M9 artifact, pins the
  configured Qwen3 model to Ollama's exact `/api/tags` digest, renders and
  digests deterministic messages, uses non-streaming JSON generation, and
  records options, UTC timing, raw response, Ollama counters, candidate,
  validation, and terminal status without contacting Kubernetes, Prometheus,
  or Qdrant.
- RAG-on and RAG-off rendering are explicit. Both retain identical M9
  deterministic findings; off mode excludes knowledge excerpts, while on mode
  requires at least one excerpt. Exact mode, source digest, prompt digest,
  model digest, seed, temperature, context, and output bound support future M13
  paired evaluation without implementing its dataset or scoring.
- The independent validator never repairs output. It requires complete ordered
  condition/recommendation/uncertainty coverage, exact numerical values and
  units, exact M5 evidence citations, valid RAG-on knowledge citations, exact
  recommendation quantities, unique claims/citations, and no undeclared
  numbers or unfilled prose sentinels. Only a passing report can create an
  accepted-output digest binding.
- Accepted, rejected, malformed, incomplete, timed-out, and dependency-failed
  runs persist immutably and refuse overwrite or digest drift. Offline tests
  cover successful on/off runs plus model mismatch, missing model/evidence,
  transport/schema/timeout equivalents, malformed output, altered claims,
  unknown and duplicate citations, missing uncertainty, invalid lifecycle
  states, artifact corruption, and store failures.

## Verification

- `make verify`: passed for M0 on 2026-10-31.
- M1 `make verify`: passed on 2026-10-31 with Ruff formatting/linting,
  strict mypy, and 49 offline pytest cases at 100% branch coverage.
- `kri-workload --help` passed from the editable installation.
- `docker build --tag kri-workload:local deploy/workload` passed, followed by
  a network-disabled, read-only container smoke test.
- Real-service M1 verification passed on 2026-10-31 against context
  `kind-kube-optimizer`, namespace `payments`, using image ID
  `sha256:37a4aa85a58f...` and experiment `exp-m1-verify-20261031`.
- The application reached 2/2 ready replicas with zero restarts. During the
  mixed 10 requests/second load, per-pod CPU ticks and received bytes increased,
  while the Job and its persisted lifecycle record remained `running`.
- Job-only stop transitioned the record to `stopped` after 31 seconds and left
  the Deployment and Service UIDs/resourceVersions unchanged at 2/2 ready.
- Cleanup removed every M1-owned Deployment, Service, Job, and Pod. The existing
  `checkout` Deployment remained 3/3 ready.
- M2 offline verification passed on 2026-10-31 with 56 pytest cases and 100%
  branch coverage for the `kri` package; runtime and monitoring asset tests also
  passed.
- Rebuilt `kri-workload:local` image ID `sha256:4a3b066ee57a...` passed a
  read-only, network-disabled metrics smoke test.
- The pinned Prometheus `promtool` accepted the embedded configuration, and all
  nine Kubernetes resources passed a client dry-run against the kind cluster.
- Real-service M2 verification passed on 2026-10-31 against context
  `kind-kube-optimizer` with experiment `exp-m2-verify-20261031` and rebuilt
  workload image ID `sha256:4a3b066ee57a...`.
- Prometheus discovered two application targets and one cAdvisor target, all
  healthy. The 91.5-second experiment produced fresh, timestamped per-container
  CPU usage, CFS periods/throttling, memory working set, HTTP request/error, and
  latency histogram series at five-second evaluation steps.
- Verified aggregate values included 0.107 CPU cores, 80.1% throttled CFS
  periods, 27,656,192 working-set bytes, 4.2 requests/second, five controlled
  HTTP errors, and 0.887-second latency p95 at collection time.
- All range timestamps were strictly increasing and inside the recorded UTC
  experiment interval. Source samples were 0.84–3.99 seconds old when captured.
- Job-only stop preserved the 2/2-ready application. Cleanup removed all
  M1/M2-owned Kubernetes resources while the unrelated `checkout` and
  `kic-monitoring` workloads remained intact.
- M3 offline verification passed on 2026-10-31 with fake Kubernetes and
  Prometheus responses. Tests verified exact read-only command/query scope,
  raw identity/timestamp/unit preservation, successful and missing-data paths,
  and malformed or failed external responses without contacting live services.
- M3 `make verify` passed in the project virtual environment with Ruff, strict
  mypy, and 110 offline pytest cases at 100% statement and branch coverage.
- Real-service M3 verification passed on 2026-10-31 against context
  `kind-kube-optimizer`, namespace `payments`, with Deployment UID
  `7d67cc31-fd04-47b0-8014-e3a13346b6af` and resourceVersion `1104738`.
- Kubernetes collection returned the two expected ready, zero-restart Pods,
  exact approved application resources, and 13 related events with no missing
  Kubernetes observations.
- A pre-error range collected 66 series and 528 raw samples across nine source
  families while reporting only `kri_http_request_errors_total` as missing.
  No zero-valued replacement was created.
- After exactly five controlled HTTP 400 responses, a second range collected
  all ten source families in 68 series and 1,360 samples. The raw error counter
  total was five; sample timestamps ran from `17:07:29Z` through `17:09:04Z`
  inside the recorded UTC interval.
- Real verification exposed and fixed two M3 defects: Prometheus millisecond
  boundary precision and application selection using the real M2
  `job="kri-workload"` label instead of a nonexistent `workload` label.
- Cleanup removed all disposable M1/M2/M3 resources. The unrelated `checkout`
  Deployment remained 3/3 and the existing `kic-monitoring` Prometheus remained
  1/1.
- The M1 load generator shutdown defect found during M3 verification is fixed.
  Scheduling now admits at most the configured concurrency, discards arrivals
  while saturated, caps request timeouts by the remaining duration, and never
  drains an accumulated executor queue after the deadline.
- An offline overload regression test uses a 10,000 requests/second target with
  two deliberately slow workers and verifies that only two requests are
  admitted and shutdown remains duration-bounded.
- M4 offline verification passed on 2026-10-31 with complete, degraded,
  insufficient, identity-mismatch, corruption, filesystem-failure, inspection,
  and replay cases. The full suite passed with 123 tests at 100% statement and
  branch coverage, plus Ruff and strict mypy.
- The retained real M3 post-error evidence replayed locally into
  `obs-m3-verify-20261031`: quality `complete`, 68 normalized series, 1,360
  unchanged samples, zero issues, and an exact successful store replay. No live
  service was contacted for M4 verification.
- M5 `make verify` passed in the project virtual environment on 2026-10-31 with
  Ruff, strict mypy, and 140 offline pytest cases at 100% statement and branch
  coverage.
- M5 tests cover threshold boundaries, per-container scoping, reset and missing
  counters, malformed histograms and contracts, sufficient/partial/insufficient
  outcomes, deterministic saved input, evidence references, and recommendation
  rounding, caps, invariant preservation, and rejection paths.
- The retained real M4 observation was replayed locally into analysis
  `analysis-m3-verify-20261031`: sufficient, 26 statistics, seven conditions,
  72 evidence records, and three approval-required recommendations. Analyzer
  policy 1.1 recommends CPU limit `100m` to `160m`, CPU request `50m` to `100m`,
  and memory request `64Mi` to `97Mi`. It records six finite-window,
  scrape-resolution, constrained-headroom, and near-threshold uncertainties. No
  live service or cluster mutation was used.
- Real-artifact replay exposed and fixed false duplicate-scope warnings caused
  by indexing HTTP series as resource series; a regression test now restricts
  duplicate suppression to CPU, throttling, and memory signals.
- M5 review on 2026-11-01 found that five-second query evaluations repeated
  slower scrape values and inflated adjacent CPU peaks about threefold. Policy
  1.1 coalesces repeated evaluations and excludes the first partial update,
  correcting Pod peaks from 334m/286m to 126m/95m and the CPU-limit adjustment
  from 200m to 160m.
- The same review replaced the raw-ratio severity shortcut with explicit
  condition-specific critical thresholds, corrected request-versus-limit
  recommendation rationale, and reports limits that prevent the intended 25%
  headroom. Full verification passed with 142 tests and 100% statement and
  branch coverage, plus Ruff and strict mypy.
- M6 `make verify` passed in the project virtual environment on 2026-11-01 with
  Ruff, strict mypy, and 170 offline pytest cases at 100% statement and branch
  coverage.
- M6 tests verify the canonical six-document corpus plus missing/malformed
  manifests, unsafe or escaping paths, duplicate IDs and paths, checksum and
  heading drift, invalid UTF-8, unregistered Markdown, incomplete type coverage,
  invalid provenance, and inconsistent verification metadata. No external
  service was contacted.
- M7 `make verify` passed in the project virtual environment on 2026-11-01 with
  Ruff, strict mypy, and 212 offline pytest cases at 100% statement and branch
  coverage.
- M7 tests cover deterministic chunking and embeddings, collection creation and
  schema rejection, idempotent synchronization, stale-owned deletion without
  foreign deletion, pagination, inspection and retrieval filters, exact payload
  validation, malformed Qdrant responses, and transport failures. No external
  service is contacted by the offline suite.
- Real M7 verification passed on 2026-11-01 against an isolated Qdrant 1.19.1
  container using image digest `sha256:12364fe851b...`, a tmpfs data directory,
  localhost port 16333, and collection `kri_m7_verify_20261101`.
- The real MiniLM model indexed all six canonical documents as 26
  384-dimensional cosine points. Direct Qdrant inspection confirmed the 2.0
  ownership/schema payload, exact model name, provenance, text digest, and
  green collection state.
- A second synchronization retained the same 26 point UUIDs, created no extra
  points, and deleted no stale points. Document and chunk inspection returned
  six documents and 26 validated chunks.
- The CPU-limit query ranked the canonical Kubernetes requests-and-limits
  behavior first with score 0.7911. The memory-working-set query ranked the
  memory-sizing procedure first with score 0.5240. All returned hits retained
  verified status and source provenance.
- The isolated container and its tmpfs storage were removed after verification;
  only the downloaded MiniLM model cache remains locally.
- M8 `make verify` passed in the project virtual environment on 2026-11-01 with
  Ruff, strict mypy, and 224 offline pytest cases at 100% statement and branch
  coverage. Offline retrieval tests use deterministic doubles and contact no
  model service or Qdrant instance.
- Real M8 verification used the retained M5 analysis and an isolated Qdrant
  1.19.1 tmpfs-backed container with collection `kri_m8_verify_20261101`. It
  produced three recommendation evidence bundles with exact M5 reference IDs.
- The fixed dataset initially exposed insufficient ranking quality; judgments
  and thresholds were left unchanged. After deterministic intent scoping and
  traceable reranking, the final run passed with mean Recall@5 0.8917, MRR@5
  0.9167, and nDCG@5 0.8704 against thresholds 0.50, 0.80, and 0.70.
- The evaluation used dataset digest
  `1e8d153027cd6447dde11e5b6fde62d173c0867f5a8a8db284346a942da4fc17`.
  The isolated container and tmpfs state were removed after verification.
- M9 `make verify` passed in the project virtual environment on 2026-11-01 with
  Ruff, strict mypy, and 242 offline pytest cases at 100% statement and branch
  coverage. The 18 M9 tests cover exact value/uncertainty preservation,
  transitive closure, retrieval bounds and deduplication, empty/no-hit states,
  source mismatch and dangling-reference rejection, immutable persistence,
  corruption, filesystem failures, and inspection without external services or
  model inference.
- Real M5→M8→M9 verification passed on 2026-11-01 by replaying retained
  observation `obs-m3-verify-20261031` against isolated collection
  `kri_m9_pipeline_20261101` in a Qdrant 1.19.1 tmpfs-backed container. The
  observation remained complete with 68 normalized series, 1,360 samples, zero
  quality issues, and source digest
  `426cb9c29df1c669bc9bdc6bb88d7b264264512a423b847af835576729a9445e`.
- Fresh M5 analysis `analysis-m9-pipeline-20261101` reproduced 26 statistics,
  seven conditions, three recommendations, and six explicit uncertainties.
  Real M8 indexed 26 MiniLM chunks, returned five hits for each of three
  recommendation queries, and passed the fixed evaluation with Recall@5
  0.8917, MRR@5 0.9167, and nDCG@5 0.8704.
- M9 package `llm-input-m9-pipeline-20261101` persisted and reloaded exactly.
  Inspection reported seven selected statistics, seven conditions, three
  recommendations, six uncertainties, three queries, nine ranked hit
  references, and five deduplicated excerpts. Package digest
  `9a2af625745edc2779de8a30fce3f4ea5080ba680c2553a6a1d5df575e3c89ef`
  validated on load. Generated artifacts remain under
  `results/m9-verification/`; the isolated container and tmpfs state were
  removed after verification.
- M10 `make verify` passed in the project virtual environment on 2026-11-01
  with Ruff, strict mypy, and 271 offline pytest cases at 100% statement and
  branch coverage. Twenty-nine M10 tests exercise every success route through
  in-process ASGI requests, OpenAPI, exact component arguments, observation and
  package persistence, safe-ID and interval validation, all documented error
  mappings, production service construction, and the loopback runner without
  Kubernetes, Prometheus, Qdrant, model downloads, or network services.
- Real M10 verification passed on 2026-11-01 through a Uvicorn server on
  loopback using retained observation `obs-m3-verify-20261031` and isolated
  collection `kri_m10_api_20261101` in a Qdrant 1.19.1 tmpfs-backed container.
  Explicit M7 synchronization indexed all six canonical documents into 26
  MiniLM points; a second synchronization retained stable point IDs and
  deleted no stale points.
- HTTP health and every required M5→M8→M9 OpenAPI route were present. The API
  loaded the complete 68-series, 1,360-sample real observation with source
  digest `426cb9c29df1c669bc9bdc6bb88d7b264264512a423b847af835576729a9445e`,
  reproduced 26 statistics, seven conditions, three recommendations, and six
  uncertainties, then returned five verified knowledge hits for each of three
  evidence queries.
- Package `llm-input-m10-api-20261101` was created with HTTP 201, loaded and
  inspected with HTTP 200, and matched its creation response exactly. Its
  three queries, nine bounded hit references, five excerpts, explicit
  timestamps, identity, uncertainties, and input digests persisted under
  package digest
  `a65c88b48f1d3b88f585b43aafa0a66f06298e44c566346ced14eba500e50288`.
  Exact API responses remain under `results/m10-verification/`; the isolated
  Qdrant container, tmpfs state, and loopback API process were removed.
- M11 adds a local Vite, React, and strict TypeScript application under `web/`.
  Its responsive two-column interface exposes every explicit M10 workload/load
  control, timestamped raw metric traces and missing-data records on the left,
  and visible M4→M5→M8→M9 stage handoffs on the right.
- The frontend passes complete M5 and M8 responses forward unchanged, clears
  stale downstream state when an upstream stage changes, explains disabled
  prerequisites, prevents duplicate operations, and displays structured HTTP
  or network failures with expandable raw contracts. Findings,
  approval-required recommendations, uncertainties, retrieval component
  scores/provenance, and M9 counts/digests remain inspectable.
- M11 remains a same-origin local development client through the Vite proxy,
  with optional `VITE_API_BASE_URL`. It has no persistent browser store and no
  routes for Qdrant synchronization, LLM inference, recommendation application,
  authentication, or production deployment.
- M11 offline verification passed on 2026-11-01 with strict TypeScript, eight
  Vitest/API-client component tests, and a Vite production build. Tests cover
  exact M4→M9 chaining, load-stop/application-delete independence, timestamped
  metric and missing-data rendering, RAG-off behavior, structured operation
  errors, and immediate FastAPI connection failure. The 163.35 kB JavaScript
  bundle is 51.67 kB gzip. `npm audit` reported zero
  vulnerabilities after upgrading the development test runner to Vitest
  4.1.12.
- M11 local startup now resolves `.env` from the repository root even when
  `kri-api` or another settings consumer starts elsewhere. A regression test
  changes to an unrelated directory before loading the root file, while normal
  process environment variables retain precedence.
- `make dev-check` performs read-only Prometheus readiness, Qdrant readiness,
  and configured-collection probes and aggregates service-specific URLs and
  recovery instructions. `make sync-knowledge` remains the separate explicit
  Qdrant mutation; `make dev-api` requires the preflight, and the React header
  independently reports FastAPI liveness. The documented four-terminal local
  procedure pins the verified Qdrant image and distinguishes its HTTP port 6333
  from the obsolete example's gRPC port 6334.
- Post-fix `make verify` passed on 2026-11-01 with Ruff, strict mypy, 279 Python
  tests at 100% statement and branch coverage, eight Vitest tests, strict
  TypeScript, and a Vite production build. No Kubernetes, Prometheus, or Qdrant
  mutation was performed during verification.
- The retained A/B resource experiments were evaluated offline on 2026-11-02
  by integrity-checking and replaying observations `obs-ui-20261102154751` and
  `obs-ui-20261102161957` through the M5 analyzer. A reproducible script and
  digest-pinned report compare throughput, histogram p95, CPU use, throttling,
  response-code errors, and Kubernetes stability without querying live
  services or changing the saved artifacts.
- Candidate B raised `/work` throughput from 9.030 to 12.525 requests/second
  (+38.70%) and reduced p95 from 888.179 to 592.416 milliseconds (-33.30%),
  while aggregate average CPU rose from 143.300 to 223.855 mCPU (+56.21%). Mean
  throttled-period ratio changed only from 84.97% to 84.50%; B therefore
  remains throttled and reached only 62.62% of the configured 20 requests/second
  target.
- Both snapshots show 2/2 ready Pods, zero restarts, no interval warning events,
  and only HTTP 200 `/work` counters. Both remain degraded because the dedicated
  error counter is absent, and both experiment records remain `running` without
  end timestamps. The report consequently treats the status-derived 0% error
  rate as observed but not independently verified and does not claim lifecycle
  completion or client-side stability.
- Post-report `make verify` passed on 2026-11-02 from the project virtual
  environment with Ruff, strict mypy, 281 Python tests at 100% statement and
  branch coverage, eight Vitest tests, strict TypeScript, and a Vite production
  build. No Kubernetes, Prometheus, Qdrant, or saved-artifact mutation was
  performed.
- Experiment records now default to lifecycle schema 1.1 while retaining
  read compatibility with schema 1.0. New fields preserve Kubernetes Job UID
  and actual start time plus terminal reason, message, and controller/Kubernetes
  provenance; terminal validation rejects incomplete or contradictory records.
- Job reconciliation now uses `Complete`/`Failed` conditions, prefers
  `completionTime` for success, uses the failed-condition transition time for
  failure, rejects invalid timestamps and Job UID reuse, and waits rather than
  inventing an end time when authoritative terminal time is absent. Submission
  failure and explicit stop retain stable controller-owned reasons.
- Explicit stop reconciles before deletion, preserves Jobs that already
  succeeded or failed, and is idempotent for persisted terminal records.
  Automatic Job TTL deletion was removed so unattended Jobs retain their
  terminal evidence until explicit cleanup.
- M11 now polls running experiments every two seconds, stops at terminal state,
  and displays submission/start/end timestamps, Job UID, final state, reason,
  provenance, and condition message. Poll failures remain visible without
  fabricating a state. The reproducible A/B evaluator prefers the actual Job
  start timestamp when schema 1.1 provides it.
- Post-reconciliation `make verify` passed on 2026-11-02 with Ruff, strict
  mypy, 303 Python tests at 100% statement and branch coverage, ten Vitest
  tests, strict TypeScript, and a Vite production build. Verification was fully
  offline and performed no Kubernetes or external-service mutation.
- Real lifecycle verification passed on 2026-11-03 against context
  `kind-kube-optimizer`, namespace `payments`, with the single approved
  experiment `exp-lifecycle-real-20261103`. The bounded mixed load used
  concurrency 2, target 5 requests/second, duration 20 seconds, and an
  80-second Job deadline. Only its Job was created and subsequently deleted.
- Reconciliation persisted Job UID
  `c4d5e35b-509a-4578-8348-dde960e5c9af`, Kubernetes start
  `2026-11-03T06:21:16Z`, completion `2026-11-03T06:21:40Z`, state
  `succeeded`, reason `CompletionsReached`, exact condition message, and
  `kubernetes` provenance. The load Pod exited 0 with reason `Completed`, zero
  restarts, and phase `Succeeded`.
- Repeated terminal GET through the M11-facing FastAPI endpoint left the record
  byte-for-byte stable at SHA-256
  `93dfd4dea7b4200e5267cfa2128d0c691bce26614a9042e27dc36af352195754`.
  Terminal stop deleted the Job while returning the unchanged `succeeded`
  record, demonstrating that cleanup cannot relabel completion as stopped.
  The application Deployment UID/resourceVersion remained
  `3360fb27-d522-4b1d-9774-aa9e359e301a`/`1195095`; both Pods remained ready
  with zero restarts.
- The real run verified the API contract consumed by M11, while automatic
  polling and rendered lifecycle fields remain covered by Vitest because no
  browser executable was available in the verification environment. A single
  successful run does not constitute real-cluster verification of induced
  failure or active-stop outcomes; those paths remain offline-tested.
- Post-run `make verify` passed on 2026-11-03 with Ruff, strict mypy, 303 Python
  tests at 100% statement and branch coverage, ten Vitest tests, strict
  TypeScript, and a Vite production build.
- A read-only M14 local-cluster preflight on 2026-11-06 confirmed that
  `payments/kri-workload` still has Deployment UID
  `3360fb27-d522-4b1d-9774-aa9e359e301a`, resourceVersion `1195095`, two Ready
  replicas, the exact `90m/140m` CPU and `109Mi/192Mi` memory baseline, and one
  shared runtime image digest. The node was Ready with no reported pressure;
  no Kubernetes resources or workload traffic were created or changed.
- The digest-bound, unapproved M14 plan proposes only the retained deterministic
  recommendation `cpu_limit: 140m -> 220m`, with two baseline and two candidate
  trials, fixed objectives/guardrails, explicit stop/rollback/cleanup rules,
  and immutable artifact destinations. Its plan digest is
  `612af134d27a524e300c6f80e36c4367b5060a3ed10d7ab34f6a90d75130062e`.
- Follow-up read-only inspection corrected the monitoring diagnosis: the prior
  check used namespace `monitoring` instead of `kri-monitoring`. All nine live
  monitoring objects match the checked-in manifest, Prometheus is 1/1 Ready,
  its Service endpoint is populated, and Prometheus, cAdvisor, and both
  application targets report `up`. Local access failed only because no process
  forwards the ClusterIP Service to `localhost:9090`; no manifest apply is
  needed.
- At that point M14 execution remained blocked pending explicit experiment
  approval and local access restoration. Missing required metrics must stop a
  future run or yield `inconclusive`.
- Local Prometheus access was restored at `2026-11-06T14:36:41Z` with only a
  foreground `127.0.0.1:9090` port-forward to the existing Service. No manifest
  was applied: monitoring/workload resourceVersions remained `1154524` and
  `1195095`, and no M14 load Job was created.
- Exactly one zero-work success and one bounded invalid diagnostic request were
  sent to each application Pod outside any experiment window. Subsequent
  20-second range checks found five samples per series for both Pods across all
  required M14 CPU, throttling, memory, request, error, and latency families;
  all four scrape targets remained `up` without errors.
- The exact M14 plan was approved and attempted on 2026-11-08. Baseline A1
  started at `09:37:34Z` with the planned 120-second mixed load but Kubernetes
  terminated it as `Failed/DeadlineExceeded` at `09:40:55Z`. The mandatory stop
  rule prevented A2, the candidate rollout, B1, and B2 from starting.
- A1's immutable 120-second observation retained 70 normalized series and
  1,750 samples. It was degraded only because no related Kubernetes events were
  reported. Descriptive values include 11.5583 requests/second, 57.79% target
  attainment, 0.611648-second p95, 86.32% mean throttled-period ratio, and zero
  measured error ratio; no candidate effect can be inferred.
- Offline M14 evaluation classified report
  `m14-kri-workload-cpu-limit-20261108` as `inconclusive` because A1 failed and
  the required two baseline/two candidate comparisons are absent. Report digest
  is `9ee9834a4065060d39fdfcf8cb3a62110326a7b3473219d1c00637dd1bc87f1d`.
  Cleanup and restoration are verified: only A1's Job was deleted, no candidate
  rollout occurred, and the original Deployment remains UID/resourceVersion
  `3360fb27-d522-4b1d-9774-aa9e359e301a`/`1195095` at `90m/140m` CPU and
  `109Mi/192Mi` memory.
- Offline diagnosis on 2026-11-09 reproduced A1's lifecycle failure: a 50 ms
  load run with one non-returning request was still alive after 500 ms because
  `ThreadPoolExecutor` performs an unconditional `shutdown(wait=True)`. A socket
  timeout was not a hard process deadline, so Kubernetes eventually supplied
  A1's `DeadlineExceeded` terminal state.
- The load generator now uses concurrency-bounded daemon request workers,
  retains the no-queue admission policy, drains completed requests for at most
  one second, and exits nonzero if any request remains active. A new stuck-I/O
  regression verifies bounded return. No Kubernetes resource, recommendation,
  M14 plan value, or retained experiment artifact was changed, and M14 was not
  rerun.
- Post-fix offline verification passed on 2026-11-09: the isolated stuck-I/O
  reproduction exited status 1 after approximately 1.1 seconds; 43 workload
  tests passed; and full verification passed with Ruff, formatting, strict
  mypy, 340 Python tests at 100% statement/branch coverage, 10 Vitest tests,
  strict TypeScript, and the Vite production build.
- Real local-kind verification passed on 2026-11-09 with the separate
  `lifecycle-smoke-20261109` experiment. The uniquely tagged corrected image
  ran one 10-second mixed-load Job, whose container exited 0 after 11 seconds
  with no restart and whose Job reached `Complete`/`CompletionsReached` after
  14 seconds, safely inside its 70-second active deadline. The runtime image
  digest was
  `import-2026-11-09@sha256:c0cd3e143d5bb04237340cdea0bc14b0709cce17911152a34faa375bc7e5889e`.
  The disposable Job was deleted, while the original application Deployment
  retained its UID, resourceVersion, generation, image, `90m/140m` CPU, and
  2/2 readiness. No M14 A/B trial or candidate rollout was started.
- Revised M14 plan v2 was prepared without cluster mutation on 2026-11-09. It
  pins the verified load-generator runtime digest separately from the unchanged
  target application image, assigns four fresh `m14v2-*` trial IDs, preserves
  policy 1.0 objectives and guardrails, and enumerates the exact Job creation,
  counter initialization, candidate rollout, rollback, unchanged-Service
  re-application, and Job cleanup operations that require later approval. The
  validated plan digest is
  `e41ce61c3e5a64a7a01b2f35a0c707c6df606e02c294950563fb9f720d39027a`;
  no v2 approval or trial manifest was created at planning time.
- M14 v2 execution was approved on 2026-11-09 but stopped at A1's mandatory
  warning-event gate. The digest-form kind import was present in containerd,
  yet kubelet attempted to pull its synthetic repository and the load Pod
  entered `ErrImagePull`/`ImagePullBackOff` without starting. Substituting the
  cached source tag was outside the approved digest-pinned plan, so A2, the
  candidate rollout, B1, and B2 were not started.
- The v2 evaluator classified report
  `m14-kri-workload-cpu-limit-20261109-v2` as `inconclusive`: A1 was stopped,
  its 94.5-second failure window was short and degraded, three repetitions were
  absent, and required comparisons were incomplete. No objective or guardrail
  was decided. Report content digest is
  `7e24c6a96bded1515196e00960b93e8693fc1a617d04a04e09366f17a161c4dc`.
- M14 v2 rollback and cleanup are verified. Only the approved A1 Job and owned
  Pod were created and deleted. No candidate apply occurred; the original
  Deployment UID/resourceVersion/generation, sole ReplicaSet, two Pod UIDs,
  image, resources, readiness, and restart counts remain unchanged. All four
  v2 Job names are absent and no mutation outside the approved scope occurred.
- The local load-image resolution was corrected and verified on 2026-11-09
  without an M14 trial. Load Jobs now render the node-cached tag with
  `imagePullPolicy: Never`; application Deployments retain `IfNotPresent`.
  Disposable Pod `kri-load-image-resolution-20261109` used tag
  `kri-workload:lifecycle-smoke-20261109`, resolved to runtime digest
  `import-2026-11-09@sha256:c0cd3e143d5bb04237340cdea0bc14b0709cce17911152a34faa375bc7e5889e`,
  imported `kri_workload.load`, printed `load-image-ok`, and exited 0 with no
  restart. Its events explicitly reported the image already present on the
  machine, with no registry-pull attempt or warning. The Pod was deleted, and
  the application Deployment retained its original UID/resourceVersion,
  generation, image, `IfNotPresent` policy, resources, and 2/2 readiness.
- M14 v3 was prepared without Kubernetes access or trial execution on
  2026-11-09. Plan `m14-kri-workload-cpu-limit-20261109-v3` uses cached tag
  `kri-workload:lifecycle-smoke-20261109` with `imagePullPolicy: Never`, requires
  the verified runtime digest after scheduling, and assigns four fresh
  `m14v3-*` experiment/observation identities. Resource values, load controls,
  policy 1.0 objectives, guardrails, uncertainty handling, rollout, rollback,
  and cleanup boundaries remain unchanged. The exact mutation ledger includes
  application counter initialization, four fixed Job/Pod lifecycles, one
  candidate apply, one rollback apply, controller-owned rollout consequences,
  unchanged-Service re-application, and only v3 Job cleanup. Plan digest is
  `0a384b519d69d0242ba739b797e0235f0d943f77f9cc74bb416985d476c4a3d4`;
  no v3 approval or trial manifest existed at planning time.
- M14 v3 execution was approved on 2026-11-09. The full preflight passed and
  A1 resolved the cached tag with `imagePullPolicy: Never` to the verified
  runtime digest without a pull attempt. It ran the complete 120-second window
  but exited 1; Kubernetes recorded `BackoffLimitExceeded`. Because the load
  generator returns nonzero for any request exception or a worker still active
  after its shutdown grace and emits no per-request failure log, retained
  evidence cannot distinguish those causes. The mandatory failed-Job gate
  stopped A2, the candidate rollout, B1, and B2.
- The v3 evaluator classified report
  `m14-kri-workload-cpu-limit-20261109-v3` as `inconclusive`. A1's exact window
  retained 70 normalized series and 1,750 samples, but its failed lifecycle,
  degraded event evidence, and missing repetitions block every objective and
  guardrail decision. Report content digest is
  `017110aa7803111a4fc937d365b5d0f291247b5f030b524b2a1ce67e23725ca2`.
- M14 v3 rollback and cleanup are verified. Only the approved A1 Job and owned
  Pod were created and deleted. No candidate apply occurred; the original
  Deployment UID/resourceVersion/generation, sole ReplicaSet, both application
  Pod UIDs, image, resources, readiness, and restart counts remain unchanged.
  All v3 Job names are absent and no mutation outside approval occurred.
- Load-generator diagnostics were improved offline on 2026-11-09 without an
  M14 rerun or Kubernetes mutation. Each configured run now emits one final
  schema-1.0 JSON summary with separate succeeded, failed, timed-out, and stuck
  worker counts. Stable exits 2/3/4/5 identify request failure, timeout, stuck
  worker, or multiple modes; exit 0 remains the sole success. Load Pods use
  `FallbackToLogsOnError` so Kubernetes can retain the summary as the container
  termination message. The evaluator still rejects every nonzero lifecycle.
- One bounded real-cluster diagnostic Pod verified that behavior on 2026-11-09
  without starting an M14 Job or changing the application Deployment. Image
  `kri-workload:diagnostics-20261109` was built from the updated source, loaded
  into kind, and selected from the node cache with `imagePullPolicy: Never`.
  A one-second request to the Pod's closed loopback port produced exactly one
  request failure, process/Kubernetes exit code 2, reason `Error`, and a
  schema-1.0 summary with zero timeouts and zero stuck workers. Kubernetes'
  termination message matched stdout exactly under `FallbackToLogsOnError`.
  The Pod ran from `2026-11-09T09:14:53Z` through `09:14:54Z` and was deleted.
  No load-generator Job remained, and the application Deployment retained UID
  `3360fb27-d522-4b1d-9774-aa9e359e301a`, resourceVersion `1195095`, generation
  1, image `kri-workload:local`, resources `90m/140m` CPU and `109Mi/192Mi`
  memory, and 2/2 readiness before and after the test. Offline tests continue
  to cover the complete 0/2/3/4/5 exit-code mapping; this single real-cluster
  test intentionally exercised only the deterministic request-failure path.
- A separate 120-second V3 baseline failure-diagnostic plan was prepared on
  2026-11-09 without Kubernetes mutation. Plan
  `m14-v3-baseline-diagnostic-20261109` pins the unchanged V3 baseline and load
  settings, verified diagnostic tag/runtime digest, one fresh non-trial Job,
  one owned Pod, evidence capture, and Job/Pod cleanup. It explicitly prohibits
  candidate trials and every application, monitoring, or image-cache mutation.
  Execution requires approval quoting the plan ID and exact plan-file SHA-256
  `6964669ecb43e27047b95f26c4128cad488732ce0aec3b8621b5bc3500cac8f1`.
  Offline rendering verified the fixed Job name, image, pull and termination
  policies, load settings, resource bounds, restart policy, and 180-second
  deadline. A read-only readiness snapshot then confirmed the exact context,
  unchanged Deployment UID/resourceVersion/generation and baseline resources,
  2/2 ready application Pods at the pinned runtime image with historical
  restart count 3 each, the unused Job and record IDs, Ready/pressure-free
  node, cached diagnostic tag at the pinned runtime digest, Ready Prometheus,
  and healthy application and cAdvisor targets. The sole retained warning is
  V3 A1's historical `BackoffLimitExceeded` event at `08:13:32Z`. This
  snapshot authorizes nothing and must be repeated after approval immediately
  before execution. No diagnostic Job or other Kubernetes mutation occurred.
- The digest-bound V3 baseline diagnostic was approved and executed once on
  2026-11-09. Mandatory preflight repeated successfully, then the sole Job
  `kri-load-m14v3-diag-base-20261109` ran the original mixed/concurrency-4/
  20-rps/120-second baseline load with the pinned diagnostic image. Its one
  Pod ran from `09:37:50Z` through `09:39:51Z`, selected the cached image at
  runtime digest `7199ce4354f3c13ba9f82f114f8a9695ec309c8a88d2b0459301c6f49af6c052`,
  and had zero restarts. The failure reproduced as exit 3
  (`request_timeout`): 1,498 requests started and completed, 1,494 succeeded,
  four timed out, none had a non-timeout failure, and no worker was stuck.
  The schema-1.0 stdout summary exactly matched Kubernetes' termination
  message and exit code; the Job consequently ended
  `BackoffLimitExceeded`, preserving the unchanged nonzero-lifecycle guardrail.
  This identifies timeout as V3's immediate generator failure class but does
  not identify the individual slow requests or evaluate the CPU recommendation.
  Evidence is retained in
  `results/m14-v3-baseline-diagnostic-20261109.json` and the terminal experiment
  record. Cleanup deleted only the approved Job and owned Pod. All
  load-generator Jobs are absent, while the original Deployment and Pod
  identities, image, resourceVersion/generation, resources, readiness, and
  restart counts remain unchanged. No candidate trial or application mutation
  occurred.
- Load execution and measured request outcomes were separated offline after the
  V3 diagnostic. Load-summary schema 1.1 now exits zero with
  `execution_status: completed` when all workers return, even if request
  failures or timeouts were measured; only a stuck worker is a generator
  execution failure and exits 4. The same summary is written to stdout and the
  explicit Kubernetes termination log. New experiment-record schema 1.2 accepts
  a succeeded Job only after reconciling exactly one owned Pod and validating
  that summary against the container exit code; failed/stopped records remain
  lifecycle-invalid for M14 and may preserve a summary when available.
- M14 report/evaluator schema 1.1 retains the application HTTP error ratio,
  client failure ratio and counts, and uses their maximum as the unchanged
  policy-facing error ratio. Missing either source remains a blocking
  measurement limitation rather than becoming zero. The web contract and
  status panel expose the retained client outcomes. `make verify` passed with
  Ruff, formatting, strict mypy, 359 Python tests at 100% statement/branch
  coverage, ten frontend tests, TypeScript checking, and a production build.
  Verification was offline: no image was rebuilt or loaded, no Kubernetes
  resource was changed, and no M14 trial was rerun. A separately approved image
  build/load and bounded real-cluster lifecycle check remain required before
  relying on this behavior in a new experiment.
- A minimal real-cluster lifecycle verification was prepared for separate
  approval as
  plan `load-generator-schema12-timeout-verification-20261109` in
  `docs/LOAD_GENERATOR_SCHEMA12_REAL_CLUSTER_VERIFICATION_PLAN.md`, SHA-256
  `a74df3bd902daa238db59f94d6e0b4864e6b03685abc08e7fac8532bb7c15a7a`.
  It pins all image build inputs and authorizes, only after separate approval,
  one fresh cached image, one 15-second concurrency-4 Job, schema-1.2 evidence
  reconciliation, and deletion of that Job/owned Pod. Passing requires at least
  one separately recorded request timeout with process exit 0, a completed Job,
  and exact equality between stdout, termination-message, and persisted
  `load_summary`; zero observed timeouts is inconclusive and does not authorize
  a retry. Read-only preflight found the baseline Deployment and two application
  Pods unchanged and Ready, a healthy node, no load-generator resources, and no
  pre-existing fresh tag or record. The fixed Job render was validated offline
  and `git diff --check` passed. No image, cluster resource, application,
  request stream, or experiment record was changed or created during plan
  preparation.
- The digest-bound schema-1.2 lifecycle plan was approved and executed once on
  2026-11-09. The fresh image had local ID
  `sha256:7a608b497c785452d65fbf9ebd06183d4da29cf6237120fd56de57b489a4733b`
  and resolved from the kind node cache to runtime digest
  `sha256:3980b56b915b631157ca6bf8df8ae6c77f503fc77eb7881c25ef402e3325eba8`.
  The sole 15-second Job used exactly one owned Pod with zero restarts and
  terminated normally: all 180 started requests completed, 176 succeeded,
  four timed out, none had a non-timeout request failure, and no worker was
  stuck. The schema-1.1 summary therefore retained the measured timeouts with
  `execution_status: completed` and exit 0; Kubernetes recorded container
  reason `Completed` and Job `Complete=True`, not a failed Job. Stdout and the
  termination message matched exactly. Controller reconciliation persisted a
  succeeded schema-1.2 record with the same `load_summary`, Job UID
  `96b8e432-bab9-4156-8531-d322d39d50fb`, and Kubernetes timestamps at
  `results/experiments/schema12-timeout-20261109.json`; its SHA-256 is
  `57e3a9cadaf9b6a376d6f2651850e7867a640f4d7a000a561c6614296ab07908`.
  Approved cleanup removed only the fixed Job and owned Pod. Final assertions
  found no load-generator resources and confirmed the application Deployment
  UID, resourceVersion, generation, image, resources, replicas, both Pod UIDs,
  readiness, and restart counts were unchanged. The retained experiment record
  and fresh local/node image tag are the plan's intentional residual evidence;
  no M14 trial or application/monitoring mutation occurred.
- M14 V4 was prepared for separate approval in
  `docs/M14_LOCAL_EXPERIMENT_PLAN_V4.md` and the validated machine envelope
  `evaluation/m14-local-cpu-limit-plan-v4.json`. Its plan ID is
  `m14-kri-workload-cpu-limit-20261109-v4`, canonical plan SHA-256 is
  `30b702973e197b197d55919b18c4be690f8af8e8bdba98b8a6db859197aaad7c`,
  envelope file SHA-256 is
  `6d2f6b54ee896e1743355bd46c5aa06007e22b8249bcee7b3e42790c176c4e5b`,
  and plan-document SHA-256 is
  `28f49ba72be1bc5d851be3bd68c4914e76e24875b28867e7b503c3c3ece64da9`.
  Fresh A1/A2/B1/B2 IDs use the verified cached schema-1.2 load image and retain
  the exact V3 baseline, candidate, load, objectives, guardrails, repetition
  count, uncertainty treatment, rollout, and rollback. Eligibility now requires
  exact schema-1.1 termination evidence in each succeeded schema-1.2 experiment
  record; application and client failure evidence feed the unchanged strict
  error guardrail. Contract validation, byte-equivalent policy comparisons,
  all four offline Job renders, candidate/rollback scope, and artifact absence
  passed; 53 targeted effectiveness/workload tests and `git diff --check`
  passed. Read-only cluster inspection found the baseline application Ready,
  the node healthy, no load Jobs, all V4 IDs absent, the verified load runtime
  digest cached, and in-cluster Prometheus 1/1 Ready. At
  `2026-11-09T11:23:36Z`, the existing loopback Prometheus port-forward was
  alive and needed no replacement. Prometheus, cAdvisor, and both application
  targets were healthy without scrape errors; all ten required M14 families
  returned 42 series and 294 finite samples over a 30-second no-load window.
  Monitoring and workload identities/resourceVersions remained unchanged, and
  no load Job existed. No approval/trial manifest was created and no image,
  diagnostic traffic, experiment, or Kubernetes mutation occurred during plan
  preparation. Target and metric readiness remained mandatory immediately
  before execution.
- M14 V4 was approved and all four fixed trials executed on 2026-11-09 with
  the pinned cached schema-1.2 image. Every Job completed with one Pod, zero
  restarts, exit 0, no stuck worker, exact stdout/termination/schema-1.2
  evidence, and all ten metric families. A1/A2 completed 1,465/1,544 requests
  with three timeouts each; B1/B2 completed 2,057/2,072 with three/two
  timeouts; no non-timeout client failure occurred. Baseline observations had
  70 series/1,750 samples each but remained degraded solely because no related
  Kubernetes event was reported; B1/B2 had complete quality with 70 series and
  1,747/1,750 samples.
- The authoritative V4 result is `inconclusive`. Candidate throughput and
  target attainment improved 40.59%, latency improved 23.50%, client-aware
  error ratio improved 39.27%, and all five guardrails passed. The throttling
  objective failed (2.41% improvement, candidate ratio 0.79646 versus required
  20% and <=0.60) and throughput-per-CPU-core failed (8.70% regression).
  Baseline quality limitations block a causal decision. In addition, transient
  candidate-rollout readiness warnings at `11:37:03Z`/`11:37:08Z` were found
  during the final audit; B1/B2 had been run despite the plan's warning-event
  stop condition, so both are explicitly confounded and the procedural
  violation is retained. Similar rollback-startup warnings mean formal
  rollback verification is `failed`, although the exact baseline configuration
  is restored and healthy. Cleanup is `verified`: all load Jobs/Pods are absent,
  baseline ReplicaSet is 2/2, candidate ReplicaSet is 0/0, both current Pods are
  Ready with zero restarts, the Service is unchanged, the node has no pressure,
  and all four monitoring targets are healthy.
- The V4 report is in `docs/M14_LOCAL_EXPERIMENT_REPORT_V4.md` (SHA-256
  `6bfb8bc9043b50a7f8351e662856a31ffc41087cb9d36b09f718fc25d244a24f`).
  The authoritative audited manifest SHA-256 is
  `e14bb17d74956995704f2d107d10f289252970b21dc07c3cb22b5f8ce756e9f6`;
  audited report content/envelope SHA-256 values are
  `9b5da27b6f9eb254e72a4623ae2fdffbb82f59f9858644f7fff90d1826090f10`
  and
  `6645be759284aecfcaa1ffd4fbff27d473c11be435a4fb46440a277af6065dd3`.
  The preliminary report that marked rollback verified is preserved and
  superseded, not overwritten. No mutation outside the plan's enumerated
  resource names/fields occurred, but the missed stop sequence is not treated
  as compliant execution.
- M12–M18 planning was documented on 2026-11-03 without implementing new
  functionality. A consistency check confirmed exactly one roadmap acceptance
  section for every M0–M18 milestone and one decision entry for every D001–D025,
  while distinguishing the completed M0–M11 first phase from final M18 scope.
  `git diff --check` passed.
- Post-planning `make verify` passed from the project virtual environment with
  Ruff, strict mypy, 303 Python tests at 100% statement and branch coverage, ten
  Vitest tests, strict TypeScript, and a Vite production build. No Kubernetes,
  Prometheus, Qdrant, Ollama, or saved-artifact mutation was performed.
- Real M12 verification accepted run `m12-qwen3-4b-rag-off-20261103h` against
  retained real package `llm-input-ui-20261102151015`. It pinned local
  `qwen3:4b` to digest
  `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`,
  used temperature zero, seed 42, an 8,192-token context, a 1,024-token output
  bound, disabled thinking, and explicit RAG-off mode.
- The accepted request ran from `2026-11-03T08:55:12.908435Z` through
  `2026-11-03T08:57:57.464769Z`. Ollama reported 1,165 prompt tokens, 563 output
  tokens, and 164.513 seconds. The candidate preserved all five real
  uncertainties, returned no invented conditions or recommendations, and
  passed independent validation with zero issues. Prompt, raw response,
  candidate, validation, and complete artifact digests are preserved under
  artifact digest
  `148e2a36f449aab149819dd4e27065091669b8f42abcb6884f6a3f5dc3dd6bec`.
- Real rejected/failed artifacts also demonstrate two bounded dependency
  timeouts, token-limit interruption, evidence-object echo, unfilled prose, and
  undeclared timestamp claims. Those results drove JSON-mode generation,
  explicit evidence/template separation, sentinel validation, and conservative
  finding-free output; none was repaired or promoted. The timed-out local
  runner was explicitly stopped after it continued consuming CPU.
- Post-M12 `make verify` passed on 2026-11-03 with Ruff, strict mypy, 317 Python
  tests at 100% statement and branch coverage, ten Vitest tests, strict
  TypeScript, and a Vite production build. The suite remained offline; the
  separate real verification contacted only local Ollama and wrote immutable
  result artifacts.
- Fresh real M13 evaluation `m13-final-20261105` ran eight planned trials over
  two retained real incident packages. It pinned `qwen3:4b` digest
  `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`,
  prompt 1.4, temperature zero, seed 42, an 8,192-token context, a 768-token
  output bound, disabled thinking, and dataset digest
  `c89ac9ea18c62ab6fcb3ec30164290daf560202cddd21976c4e7598e1abb97f1`.
- Five real candidates were parseable but rejected for undeclared numbers in
  generated prose. Three RAG-on trials failed before scoring: one 600-second
  timeout and two output-bound incomplete generations. Validation success was
  zero in both modes. Only one pair had both candidates for other quality
  metrics; its equal perfect structural scores were inconclusive and do not
  override validation failure or the three missing pairs.
- Across all four pairs, RAG-off mean latency was 335.332 seconds and RAG-on
  mean latency was 513.635 seconds. The mean paired RAG-on difference was
  +178.303 seconds with 48.914-second standard deviation, so latency regressed.
  Quality benefit was inconclusive. Immutable report digest is
  `12e797408c9134f2d4a181cab1f97bee9aeffa59e126045f23b9982bb39fa192`.
- CPU bottleneck trials distinguished a 900-second full-schema timeout, a
  509.365-second compact-object placeholder copy, a 600-second Qwen3.5 9B
  timeout, and a 409.619-second positional-array pre-bound result. Prompt 1.4
  reduced final RAG-off runs to 296.337–425.400 seconds and prevented structural
  count/chunk-ID drift, but did not make local generation reliable or
  interactive.
- A real prompt 1.5 follow-up on retained CPU-throttling package
  `llm-input-ui-20261102161957` produced validator-accepted explanations with
  zero issues in both modes. The identical-options pair used a 4,096-token
  context and 768-token output ceiling. RAG-off used 930 prompt tokens, 367
  output tokens, and 89.324 seconds; RAG-on used 1,244 prompt tokens, 682 output
  tokens, and 181.216 seconds. RAG-on emitted 16 valid citations resolving to
  the two supplied CPU runbook chunks; RAG-off emitted none. Relative to prompt
  1.4 mode means, latency improved 73.4% and 64.7%, respectively, without
  changing independent validation or deterministic fact attachment. A separate
  accepted RAG-off run established a 640-token minimum tested ceiling at 88.485
  seconds.
- The follow-up retained failed 512/640/768/1,024-token boundary attempts and a
  control-character grammar failure. Incomplete or malformed output remained
  failed; no response was repaired. The accepted artifact digests are
  `dac9d262759fcd39aa50ca6c66c8598bf1eb80d2cea278619366b8fcabccf632`
  (RAG-off) and
  `d17290918893312b570818265f278a72f4739cacedca1d0201335bef175bafe1`
  (RAG-on).
- Post-M13 `make verify` passed on 2026-11-05 from the project virtual
  environment with Ruff, strict mypy over 48 source files, 325 Python tests at
  100% statement and branch coverage, ten Vitest tests, strict TypeScript, and
  a Vite production build. Offline replay reproduced the retained real report's
  trial/failure counts and every paired comparison.
- Post-optimization `make verify` passed on 2026-11-06 with Ruff, formatting,
  strict mypy over 48 source files, 325 Python tests at 100% statement and
  branch coverage, ten Vitest tests, strict TypeScript, and a Vite production
  build. The suite remained offline; real Ollama runs are retained separately.
- M14 offline `make verify` passed on 2026-11-06 with Ruff, formatting, strict
  mypy over 50 source files, 339 Python tests at 100% statement and branch
  coverage, ten Vitest tests, strict TypeScript, and a Vite production build.
  Verification used synthetic and retained artifacts only and performed no
  Kubernetes or external-service operation.
- GitHub-presentation verification passed on 2026-11-10 with Ruff lint and
  formatting, strict mypy over 50 source files, 359 offline Python tests at 100%
  statement and branch coverage, ten Vitest tests, strict TypeScript, and a Vite
  production build. README local links, `git diff --check`, tracked-file secret
  patterns, and retained M14 plan/approval/manifest schemas were checked without
  contacting or mutating Kubernetes or external services.
- M14 execution-gate verification passed on 2026-11-13 with Ruff, formatting,
  strict mypy over 53 source files, 371 offline Python tests at 100% statement
  and branch coverage, ten Vitest tests, strict TypeScript, and a Vite
  production build. No Kubernetes command, external-service call, trial rerun,
  or retained V1-V4 artifact change occurred.
- Live read-only execution-gate verification on 2026-11-13 queried the existing
  kind cluster and Prometheus through GET-only API calls. The unchanged live
  state correctly returned `stop`: both Ready application Pods had restart
  count 2 and all five `/work` application metric families were absent, while
  the five container families, workload/image/configuration, node, targets,
  load image, and offline Job render passed. A local-only normalized replay
  returned `pass`; a candidate replay separately classified injected rollout
  and prior-measurement warnings and stopped on both. Final GETs confirmed
  unchanged Deployment/Pod identity and state and no load Job or event. The
  procedure and evidence digest are recorded in
  `docs/M14_EXECUTION_GATE_LIVE_VERIFICATION.md`; no experiment or Kubernetes
  mutation occurred and M14 acceptance remains pending. This retained run used
  schema 1.0's now-superseded absolute-zero baseline restart rule; schema 1.1
  still stops the observed state for its missing `/work` families.
- Read-only blocker diagnosis on 2026-11-13 traced both application restart
  counts to kind-node lifecycle interruptions. All long-lived system and
  workload containers recorded the same `255/Unknown` termination at
  `2026-11-11T14:01:57Z`, aligned with the Docker node start at
  `14:01:56.504Z`; no OOM or application exception was present. Process-local,
  lazily created metrics reset with the application, health probes recreated
  only `/healthz`, and the six-hour Prometheus retention no longer contains the
  old `/work` series. The minimal future remediation is to gate baseline Pods
  on no restart-count increase from an approved preflight and, after separate
  approval, initialize all five `/work` families with one bounded invalid
  request per exact Pod outside measurement windows. Details are in
  `docs/M14_GATE_BLOCKER_DIAGNOSIS.md`. No request, experiment, or resource
  mutation was performed.
- Execution-gate schema 1.1 implemented the diagnosed restart remediation
  offline on 2026-11-13. Baseline evidence now requires a separately approved
  exact-plan snapshot of unique Pod names, UIDs, and cumulative counts captured
  after plan approval and approved before the event cursor. Equal historical
  nonzero counts pass; increases, decreases, replacement identities, missing
  counts, or invalid/missing restart approval stop. Candidate Pods must report
  zero at every gate. Twenty focused offline tests passed at 100% statement and
  branch coverage; the full 379-test offline Python suite also passed at 100%
  coverage with Ruff and strict mypy, without Kubernetes access or mutation.
- An approval-gated remediation and live-verification procedure was prepared in
  `docs/M14_GATE_INITIALIZATION_AND_LIVE_VERIFICATION_PLAN.md`. It separates
  exact M14 plan approval, post-approval capture and approval of the per-Pod
  restart snapshot, the two Pod-specific invalid `/work` requests, live
  schema-1.1 gate verification, and clearly labeled local-only mandatory-stop
  replays. Preparation performed no Kubernetes or Prometheus operation, sent no
  application request, ran no experiment, and created no approval artifact.
- The V5 G1 read-only preflight was completed on 2026-11-13 and recorded in
  `docs/M14_G1_READ_ONLY_PREFLIGHT_V5.md`. The validated unapproved envelope is
  `evaluation/m14-local-cpu-limit-plan-v5.json`, with plan ID
  `m14-kri-workload-cpu-limit-20261113-v5` and canonical plan SHA-256
  `e7a49222afa3e2fa2c43d91aade273cf20e914818f4239ba9b2a7c31c9df13d1`.
  GET-only live checks found the exact 2/2 Ready baseline, both Pods still at
  restart count 2, a healthy node and monitoring targets, all five container
  families, and the known absence of all five `/work` families. The Pod capture
  is provisional because the formal G2 restart snapshot must follow positive
  G1 approval. No approval artifact, G2 request, application traffic,
  experiment, or Kubernetes mutation occurred.
- The user approved V5 G1 GET-only evidence collection at
  `2026-11-13T09:47:28Z`; the exact scoped record is retained in
  `evaluation/m14-local-cpu-limit-approval-v5.json`. A fresh post-approval
  Kubernetes GET captured the same two Ready Pod UIDs at restart count 2 and
  exact baseline image/resources in
  `evaluation/m14-local-cpu-limit-restart-capture-v5.json`. The capture remains
  explicitly `awaiting_g2_approval`; no approved restart snapshot was
  fabricated, and no Prometheus or application traffic, experiment, or
  Kubernetes mutation occurred.
- G2 initialization and live schema-1.1 verification completed on 2026-11-13
  under the exact V5 plan and restart-capture approval. One invalid `/work`
  request reached each approved Pod, and Prometheus retained exactly one HTTP
  400 request per Pod plus all five application families. The pre-initialization
  gate stopped only on missing metrics; the fresh post-initialization live gate
  passed with exact restart counts `2, 2`, all ten required families, healthy
  targets/node, and no events or drift. Four local-only single-field replays
  stopped on restart increase, restart regression, Pod replacement, and missing
  metrics respectively. Final GETs proved Kubernetes resource identity and
  state unchanged and no load Job present. The Pod proxy suppressed response
  bodies, so their digests are explicitly unavailable and no prohibited retry
  was attempted. Details are in
  `docs/M14_G2_INITIALIZATION_AND_LIVE_GATE_V5.md`; G3 and all experiments remain
  unauthorized.
- The final V5 G3 approval checkpoint was prepared without experiment execution
  or mutation in `docs/M14_G3_APPROVAL_CHECKPOINT_V5.md` and
  `evaluation/m14-v5-g3-approval-checkpoint.json`. Fresh GET-only checks found
  the exact approved baseline Pods still Ready at restart counts `2, 2`, all
  ten metrics present, healthy targets/node, no event, no KRI load Job, and no
  future V5 artifacts. The checkpoint fixes four sequential Job/observation
  identities and render digests, the sole CPU-limit candidate/rollback changes,
  conditional one-request-per-new-candidate-Pod initialization, evidence-first
  cleanup, and mandatory per-trial schema-1.1 gates. No G3 approval artifact,
  application request, Job, rollout, rollback, or experiment was created.
- V5 G3 execution ran on 2026-11-14 under the exact approved checkpoint. A1 and
  A2 passed fresh gates, completed successfully, retained replay-valid
  observations with all ten metric families, and were cleaned up evidence-first.
  Candidate rollout and exactly-once per-Pod metric initialization completed on
  two zero-restart Pods, but the B1 gate found two `Warning/Unhealthy` readiness
  events and classified both as `rollout`. It returned `STOP` before any
  candidate load Job; B2 was not reached. Mandatory rollback restored exact
  baseline resources, two Ready zero-restart Pods, healthy targets and node,
  stable co-tenants, and zero load Jobs. Three transient probe warnings occurred
  during rollback, so event-free rollback is not claimed. Evidence and outcome
  are recorded in `evaluation/m14-v5-g3-execution-record.json` and
  `docs/M14_LOCAL_EXPERIMENT_REPORT_V5.md`; no A/B result is computable.
- M14 execution-gate policy schema 1.2 was implemented offline on 2026-11-14.
  Only a current candidate Pod's rollout-phase `Warning/Unhealthy` readiness
  failure can recover, and only after two explicit post-rollout checkpoints at
  least 60 seconds apart prove exact Pod identities, Ready state, unchanged zero
  restarts, healthy application/Prometheus/cAdvisor targets, and a Ready
  pressure-free node before the prospective trial. Stabilization must not
  overlap a recorded measurement interval, but a completed baseline window may
  validly precede candidate rollout and stabilization. Liveness, unknown-Pod,
  measurement-window, and inter-trial warnings remain mandatory stops; missing,
  short, unhealthy, identity-drifted, or restart-drifted stabilization fails
  closed. The exact `m14-gate-schema-1.2` marker must also be present in the
  digest-approved plan or the gate stops with `execution_policy_not_approved`;
  evidence cannot retroactively weaken an older approval. Schema 1.1 retains
  the original all-warnings-stop behavior. The exact V5 B1 evidence hash remains
  `4daf091d...` and replays to its original two rollout warning stops. All 391
  offline tests, repository Ruff, strict mypy for 18 source files, and
  `git diff --check` passed. No experiment or external service operation ran.
- M14 V6 was prepared offline on 2026-11-14 as plan
  `m14-kri-workload-cpu-limit-20261114-v6`, canonical plan SHA-256
  `88fa6229...`. It preserves the V5 objectives, guardrails, load configuration,
  baseline, and candidate while binding the exact schema-1.2 stabilization
  marker and four fresh V6 trial/Job/observation identities. The separate
  execution scope records G1 GET-only, conditional G2 metric initialization,
  and G3 Kubernetes mutation authority; all require explicit approval and no
  approval artifact was created. Offline contract, digest, policy-equality,
  fresh-identity, and Job-render checks passed. All 393 offline tests,
  repository Ruff, strict mypy for 18 source files, and `git diff --check`
  passed. No Kubernetes or Prometheus access, application traffic, or
  experiment occurred.
- V6 G1 GET-only collection was explicitly approved and completed on
  2026-11-14. The exact baseline remained 2/2 Ready at
  `90m/140m/109Mi/192Mi`; Pods
  `kri-workload-698f67d7f6-9wrhk` and
  `kri-workload-698f67d7f6-ktwpv` were captured at restart count zero with the
  pinned image. The node and all required targets were healthy, no namespace
  Event or V6 Job was present, and nine metric families were usable.
  `kri_http_request_errors_total` had no series, so G2 remains required. The
  restart capture (`338e8852...`) is awaiting separate approval and is not an
  approved restart snapshot. Collection stopped before any request, experiment,
  Kubernetes mutation, G2, or G3 action. All 394 offline tests, repository
  Ruff, strict mypy for 19 checked files, and `git diff --check` passed.
- V6 G2 was explicitly approved and completed on 2026-11-14. The exact G1
  restart capture was converted to an approved plan-bound snapshot at counts
  `0, 0`. Exactly one invalid `/work` request was sent to each captured Pod with
  no retry; Prometheus proved one HTTP 400 request and error per exact Pod. A
  fresh schema-1.2 gate found unchanged Pod identities/restarts, all ten metric
  families, healthy targets/node, exact resources/images/Job render, no Event,
  and no V6 Job. It returned `PASS` with canonical evidence SHA-256
  `bbea634e...`. G2 stopped before any experiment, Kubernetes mutation, or G3
  action. All 395 offline tests, repository Ruff, strict mypy for 19 checked
  files, and `git diff --check` passed.
- The final V6 G3 checkpoint was prepared without approval or mutation on
  2026-11-14. All plan-bound file hashes/contracts, the retained G2 `PASS`
  replay, and four offline Job renders remain valid. Fresh GET-only readiness
  found the exact approved zero-restart baseline Pods, all ten metric families,
  exactly one initialized HTTP 400 per Pod, healthy targets/node/co-tenants, no
  Event, and no V6 Job. Checkpoint SHA-256 is `db1d22e2...`; it binds the exact
  A1/A2/candidate-rollout/stabilization/B1/B2/rollback sequence and remains
  `awaiting_g3_approval`. All 396 offline tests, repository Ruff, strict mypy
  for 19 checked files, and `git diff --check` passed. No experiment traffic or
  Kubernetes mutation ran.
- V6 G3 was explicitly approved and executed on 2026-11-14. All four fresh
  schema-1.2 gates passed; A1, A2, B1, and B2 completed without request failures,
  stuck workers, or application Pod restarts, and every terminal record and
  observation was retained before Job cleanup. Two candidate rollout readiness
  warnings recovered through healthy zero-restart checkpoints 105.62 seconds
  apart and were not measurement-window instability. The strict effectiveness
  policy-1.0 classification is `inconclusive`: A1 and A2 retain the then-used
  legacy empty-event marker, producing two blocking `measurement_incomplete`
  issues. Candidate throughput improved 31.91% and target
  attainment passed, but throttle improvement missed its 20% objective and
  throughput-per-CPU regressed 6.87%. Rollback restored
  `90m/140m/109Mi/192Mi`, 2/2 Ready zero-restart Pods, healthy targets/node, and
  zero V6 Jobs; four transient rollback probe warnings remain explicit. See
  `docs/M14_LOCAL_EXPERIMENT_REPORT_V6.md` and
  `evaluation/m14-v6-g3-execution-record.json`.
- M14 effectiveness policy 1.1 corrected the empty-event semantics offline on
  2026-11-14 without changing any V6 artifact. A successful Kubernetes Events
  GET with no related events now remains an explicit empty tuple and no longer
  creates `MissingData`. The evaluator recognizes only the exact legacy marker
  when the retained event set is empty in retained observations; negative cases
  prove that collection failure and a related event without a timestamp still
  block. An in-memory replay of the
  four digest-bound V6 trials has policy `1.1`, no measurement limitations or
  issues, and classification `ineffective`: the empty-event defect is resolved,
  while the unchanged effectiveness objectives still do not pass. Digest tests
  freeze all 29 V6 documentation/evaluation artifacts plus eight
  experiment/observation files;
  the retained policy-1.0 report remains byte-identical and `inconclusive`. All
  403 offline tests, repository Ruff and formatting, strict mypy for 54 source
  files, and `git diff --check` passed. No Kubernetes access, mutation, traffic,
  artifact rewrite, or experiment occurred.
- A separate immutable policy-1.1 effectiveness report was persisted on
  2026-11-14 at
  `evaluation/m14-local-cpu-limit-report-v6-policy-1-1.json` without rerunning
  any trial. Its file SHA-256 is `fe256b95...`, its canonical report SHA-256 is
  `a67229d6...`, and it binds the unchanged V6 plan and four digest-verified
  experiment/observation pairs. The report contains four complete measurements,
  no issues or limitations, verified rollback/cleanup, and the deterministic
  classification `ineffective`: target attainment passed, but throttling and
  throughput-per-CPU objectives failed. The original policy-1.0 report remains
  byte-identical at SHA-256 `2273c63e...` and `inconclusive`; the historical V6
  digest audit still passes. All 404 offline tests, repository Ruff and
  formatting, strict mypy for 54 source files, and `git diff --check` passed.
  No Kubernetes access, application traffic, mutation, or experiment occurred.
- The explicitly authorized M17 V5 bounded session ran once on 2026-11-29.
  Fresh D1 passed and G1 passed with canonical evidence SHA-256 `4a431858...`.
  G2 then stopped fail-closed with canonical evidence SHA-256 `47801cce...`:
  the artifact read compared the compatibility manifest's canonical payload
  digest with its catalog byte digest (`0054595a...`). G3 and final report
  creation did not run. The secondary cleanup path misclassified exited child
  processes that had not yet been reaped; ownership-bound manual cleanup left
  ports 8000, 18017, 9090, and 6334 free and the retained Qdrant container
  stopped. All V5 plan, approval, D1, G1, and G2 files remain byte-identical.
- M17 V6 corrects only those two genuine defects: artifact catalog validation
  now uses the manifest file SHA-256 while contract validation retains the
  canonical manifest digest, and owned API/port-forward processes are waited
  and reaped. The fresh create-only D1/session roots and every V5 identity are
  frozen in `docs/M17_REAL_SERVICE_ACCEPTANCE_SESSION_PLAN_V6.md` (SHA-256
  `d7c94863...`). The authorized V6 session then passed G1 (`9ab0359d...`) and
  completed every G2 action, including RAG, artifact reads, and durable recovery,
  but correctly stopped on `artifacts_match` (`9303172c...`). The adapter had
  required a globally issue-free graph even though all 15 live issues exactly
  matched the manifest's nonblocking historical exceptions. Cleanup completed:
  all bounded ports are free and Qdrant is stopped.
- M17 V7 reuses the existing compatibility validator's artifact/lineage policy
  in the live gate. Required artifacts and edges remain strict; undeclared,
  missing, or changed exception fingerprints fail closed, while the exact 15
  historical exceptions are accepted as designed. V5/V6 artifacts are frozen
  in the V7 integrity inventory. The plan SHA-256 is `268dac93...`; 99 focused
  tests, Ruff, strict mypy, and `git diff --check` passed before execution. The
  accepted V7 result and identities are recorded above.

## Next
M18 is complete. Future work requires a separately defined milestone; do not
infer additional Kubernetes mutations, experiments, or product scope.

## Known limitations
- The immutable M17 report `m17-offline-20261118-01` remains `not_accepted`
  because it correctly records the earlier coverage failure and cannot be
  rewritten. The passing offline report `m17-offline-20261119-02` supersedes
  that offline result. V2 verifies controlled API-process cleanup, but G1
  stopped on readiness and the later real-service/operation-cleanup criteria
  remained unverified in those historical reports. V5 and V6 subsequently
  passed G1 but stopped correctly in G2 on the two adapter-policy defects
  described above. V7 supersedes those attempts with an accepted immutable
  report; the older reports and STOP evidence remain historical and unchanged.
- The cluster Metrics API was unavailable during M1 verification; load evidence
  used application process CPU and network receive counters instead.
- The verified workload image remains cached on the disposable kind node.
- M17 exercised the M16 dependency-readiness and integration routes against
  real local services. FastAPI remains a loopback-oriented service and does not
  provide production authentication, authorization, or TLS; M18 assigns those
  boundaries to the deployment reverse proxy. Operation
  cancellation is cooperative at safe component boundaries; it does not kill a
  thread while an owning component is persisting evidence.
- M14 real-cluster acceptance remains incomplete. V6 validly executed all four
  trials and observed 31.91% higher mean throughput. Its immutable policy-1.0
  report remains `inconclusive`; a policy-1.1 offline replay correctly accepts
  the empty baseline event sets but is `ineffective` because throttle
  improvement missed the required objective and CPU efficiency regressed.
  Neither result is a verified optimization success. Earlier attempts remain
  retained as superseded or incomplete evidence.
- M18 is accepted by the V2 real-browser evidence. The first live run remains a
  retained STOP because its stale cached image omitted the mandatory load
  summary; it was not reinterpreted or rewritten. The accepted V2 load observed
  one client timeout among 597 completed requests, with zero request failures,
  zero stuck workers, exit code 0, unchanged application restart counts, and
  complete lifecycle evidence.
- M13 dataset 1.0.0 contains two retained finding-bearing pressure incidents,
  not the longer-term 20–30-case mix. Healthy workloads, insufficient
  monitoring, counter resets, and additional policy edge cases remain absent.
- CPU-only Qwen3 prompt 1.5 is reliable for the verified CPU-throttling package
  but remains too slow for a tight interactive budget: accepted latency was
  89.324 seconds without retrieval and 181.216 seconds with retrieval. This
  single-package follow-up does not revise the inconclusive two-case prompt 1.4
  M13 comparison or establish general reliability.
- Existing schema 1.0 experiment artifacts cannot be retroactively assigned
  terminal state or provenance after their Kubernetes Jobs have disappeared;
  they remain readable and their missing lifecycle evidence stays explicit.

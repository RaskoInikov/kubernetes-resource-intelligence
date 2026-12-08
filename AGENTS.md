# Development Workflow

## Source of truth

- docs/PRODUCT.md defines intended user behavior and scope.
- docs/ARCHITECTURE.md defines component responsibilities.
- docs/CONTRACTS.md defines data interfaces.
- docs/ROADMAP.md defines implementation order and acceptance criteria.
- docs/DECISIONS.md records architectural decisions.
- docs/PROGRESS.md records verified implementation status.

Read only the documents relevant to the current task.

## Working process

Work toward completing the current milestone, not merely its next intermediate
artifact. Inspect the relevant code and source-of-truth documents, then combine
routine implementation, debugging, testing, and documentation into one
substantial task. Continue through successful intermediate steps without asking
the user to restate commands, hashes, versions, or procedures already recorded
in project files.

Implement the smallest complete change, test successful and failure behavior,
run checks proportional to the change, and update documentation only when
behavior, interfaces, verified status, or limitations change. Update
docs/PROGRESS.md for meaningful milestone progress, not every routine action.

Do not mark unfinished or unverified functionality as complete.

## Planning

Implement straightforward local tasks directly.

For cross-component changes, consult the existing design first. Update design
documents before implementation only when the accepted design or component
boundary actually changes.

Do not create a new plan, runner, checkpoint, versioned procedure, or approval
gate when an existing implementation and safety boundary can be reused.

If the requested change conflicts with an accepted architectural
decision, explain the conflict rather than silently expanding scope.

## Scope

Implement only the requested milestone.

Do not introduce unrelated components, abstractions, infrastructure,
or features.

Preserve established interfaces unless their change is explicitly
part of the requested task.

Finish all authorized work before stopping. Stop only for a substantive
blocker or a mandatory approval that has not been granted.

## Instructions and approvals

Treat short, human-readable user instructions as the default. Resolve exact
technical identities, commands, hashes, versions, and execution details from
validated repository files and immutable evidence instead of requiring the
user to repeat them.

Routine local development operations—including edits, offline tests,
diagnostics, and starting or stopping project-owned local processes within an
already authorized scope—do not require repeated confirmation.

Preserve every hard approval boundary enforced by a contract, runner, or
approved procedure. Never infer approval for Kubernetes mutations, experiments,
external acquisition, irreversible operations, or a separately gated live
stage. When approval is genuinely required, identify the blocked operation and
request concise authorization; do not require the user to reproduce technical
boilerplate that the project can validate itself.

## Data integrity

Keep raw observations, normalized data, calculated statistics,
retrieved evidence, and generated explanations distinguishable.

Never fabricate monitoring data or silently replace missing values
with zero.

Every analysis must have traceable source data and timestamps.

## Kubernetes safety

Read-only Kubernetes operations are the default.

Any persistent Kubernetes modification requires explicit approval
unless it is individually covered by a previously approved,
specific experiment operation.

Never apply an LLM-generated patch directly.

Keep experimental workloads restricted to explicitly disposable
resources.

## Verification

Use pytest, Ruff, mypy, and frontend checks where applicable.

Prefer focused checks while iterating. Run the complete mandatory suite at a
milestone or acceptance boundary, or when the change could affect the whole
repository. Do not repeat expensive full suites after documentation-only or
mechanical changes unless an acceptance rule requires it.

Use fake or recorded external responses for offline tests.

Real-service verification must be clearly distinguished from
offline verification.

Never claim real integration success based only on mocks.

## Documentation

Keep documentation concise and current.

Record architectural decisions only when decisions actually change.

Do not duplicate lengthy implementation logs across documents.

Prefer updating an existing authoritative document over adding another status,
checkpoint, or procedure document. Approval records and immutable evidence are
created only when required by an existing safety contract.

## Completion

Every completed task must leave the repository in a reproducible,
documented, tested state.

At handoff, report the milestone outcome, verification performed, and only the
remaining substantive blockers. If a hard gate is next, ask for authorization
in plain language rather than presenting a user-authored approval statement.

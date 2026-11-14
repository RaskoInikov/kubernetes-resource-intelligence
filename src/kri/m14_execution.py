"""Fail-closed, read-only execution gates for approved M14 trials."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Literal

from pydantic import Field, field_validator, model_validator

from kri.contracts import (
    ContractModel,
    EffectivenessApproval,
    EffectivenessPlanEnvelope,
    EffectivenessRole,
    ExperimentRecord,
    ExperimentState,
    KubernetesEvent,
    LoadExecutionStatus,
    PodObservation,
    WorkloadConfiguration,
    WorkloadSnapshot,
)
from kri.effectiveness import canonical_digest
from kri.observations import NORMALIZATION_SPECS

MAX_GATE_EVIDENCE_AGE = timedelta(seconds=30)
MIN_ROLLOUT_STABILIZATION = timedelta(seconds=60)
ROLLOUT_STABILIZATION_POLICY_MARKER = "m14-gate-schema-1.2"
REQUIRED_METRIC_FAMILIES = tuple(sorted(NORMALIZATION_SPECS))


class GateDecision(StrEnum):
    """Whether the prospective trial may proceed."""

    PASS = "pass"
    STOP = "stop"


class GateEventPhase(StrEnum):
    """Operational interval in which an event occurred."""

    ROLLOUT = "rollout"
    MEASUREMENT_WINDOW = "measurement_window"
    INTER_TRIAL = "inter_trial"


class MetricFamilyEvidence(ContractModel):
    """Usable finite Prometheus evidence for one required family."""

    family: str = Field(min_length=1)
    series_count: int = Field(ge=0)
    finite_sample_count: int = Field(ge=0)


class ApprovedPodRestartCount(ContractModel):
    """One Pod identity and cumulative count in an approved baseline snapshot."""

    pod_name: str = Field(min_length=1)
    pod_uid: str = Field(min_length=1)
    restart_count: int = Field(ge=0)


class ApprovedPodRestartSnapshot(ContractModel):
    """Separately approved baseline Pod restart evidence for one exact plan."""

    schema_version: Literal["1.0"] = "1.0"
    plan_id: str = Field(min_length=1)
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    captured_at: datetime
    approved: Literal[True] = True
    decided_at: datetime
    decided_by: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    pods: tuple[ApprovedPodRestartCount, ...] = Field(min_length=1)

    @field_validator("captured_at", "decided_at")
    @classmethod
    def restart_snapshot_timestamps_are_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("restart-snapshot timestamps must include a timezone")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def approval_follows_unique_snapshot(self) -> ApprovedPodRestartSnapshot:
        if self.decided_at < self.captured_at:
            raise ValueError("restart snapshot approval cannot precede capture")
        names = [item.pod_name for item in self.pods]
        uids = [item.pod_uid for item in self.pods]
        if len(names) != len(set(names)) or len(uids) != len(set(uids)):
            raise ValueError("restart snapshot Pod identities must be unique")
        return self


class RetainedTrialEvidence(ContractModel):
    """Immutable lifecycle and observation evidence retained before a next trial."""

    role: EffectivenessRole
    repetition: int = Field(ge=1)
    experiment: ExperimentRecord
    experiment_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    observation_id: str = Field(min_length=1)
    observation_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    observation_window_start: datetime
    observation_window_end: datetime
    retained_at: datetime

    @field_validator(
        "observation_window_start", "observation_window_end", "retained_at"
    )
    @classmethod
    def timestamps_are_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("retained-trial timestamps must include a timezone")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def window_is_ordered(self) -> RetainedTrialEvidence:
        if self.observation_window_end <= self.observation_window_start:
            raise ValueError("observation window must be ordered")
        return self


class RolloutStabilizationCheckpoint(ContractModel):
    """One immutable health checkpoint in a post-rollout stabilization period."""

    observed_at: datetime
    pods: tuple[PodObservation, ...] = Field(min_length=1)
    node_ready: bool
    node_pressures: tuple[str, ...]
    prometheus_ready: bool
    healthy_application_targets: int = Field(ge=0)
    cadvisor_target_healthy: bool

    @field_validator("observed_at")
    @classmethod
    def observed_at_is_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("stabilization checkpoint must include a timezone")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def pod_identities_are_unique(self) -> RolloutStabilizationCheckpoint:
        names = [pod.name for pod in self.pods]
        uids = [pod.uid for pod in self.pods]
        if len(names) != len(set(names)) or len(uids) != len(set(uids)):
            raise ValueError("stabilization checkpoint Pod identities must be unique")
        return self


class RolloutStabilizationEvidence(ContractModel):
    """Two endpoint observations proving health after rollout convergence."""

    start: RolloutStabilizationCheckpoint
    end: RolloutStabilizationCheckpoint

    @model_validator(mode="after")
    def checkpoints_are_ordered(self) -> RolloutStabilizationEvidence:
        if self.end.observed_at <= self.start.observed_at:
            raise ValueError("stabilization checkpoints must be ordered")
        return self


class M14ExecutionGateEvidence(ContractModel):
    """Fresh source evidence collected immediately before one planned trial."""

    schema_version: Literal["1.1", "1.2"] = "1.1"
    evidence_id: str = Field(pattern=r"^[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?$")
    trial_id: str = Field(pattern=r"^[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?$")
    role: EffectivenessRole
    repetition: int = Field(ge=1)
    collection_started_at: datetime
    checked_at: datetime
    event_cursor: datetime
    workload_snapshot: WorkloadSnapshot
    workload_image_identity: str = Field(min_length=1)
    load_image_identity: str = Field(min_length=1)
    load_job_spec_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    load_image_matches_plan: bool
    load_job_matches_plan: bool
    events_collection_complete: bool
    node_ready: bool
    node_pressures: tuple[str, ...]
    prometheus_ready: bool
    healthy_application_targets: int = Field(ge=0)
    cadvisor_target_healthy: bool
    metric_families: tuple[MetricFamilyEvidence, ...]
    co_tenants_stable: bool
    approved_baseline_restarts: ApprovedPodRestartSnapshot | None = None
    prior_trials: tuple[RetainedTrialEvidence, ...] = ()
    rollout_started_at: datetime | None = None
    rollout_completed_at: datetime | None = None
    prior_measurement_started_at: datetime | None = None
    prior_measurement_completed_at: datetime | None = None
    rollout_stabilization: RolloutStabilizationEvidence | None = None

    @field_validator(
        "collection_started_at",
        "checked_at",
        "event_cursor",
        "rollout_started_at",
        "rollout_completed_at",
        "prior_measurement_started_at",
        "prior_measurement_completed_at",
    )
    @classmethod
    def gate_timestamps_are_utc(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("execution-gate timestamps must include a timezone")
        return value.astimezone(UTC) if value is not None else None

    @model_validator(mode="after")
    def intervals_are_complete_and_ordered(self) -> M14ExecutionGateEvidence:
        if not self.collection_started_at <= self.checked_at:
            raise ValueError("gate evidence interval must be ordered")
        if self.event_cursor > self.collection_started_at:
            raise ValueError("event cursor cannot follow evidence collection")
        intervals = (
            ("rollout", self.rollout_started_at, self.rollout_completed_at),
            (
                "prior measurement",
                self.prior_measurement_started_at,
                self.prior_measurement_completed_at,
            ),
        )
        for name, start, end in intervals:
            if (start is None) != (end is None):
                raise ValueError(f"{name} interval must include both boundaries")
            if (
                start is not None
                and end is not None
                and not self.event_cursor <= start < end <= self.collection_started_at
            ):
                raise ValueError(f"{name} interval is outside the gate event range")
        if (
            self.rollout_started_at is not None
            and self.rollout_completed_at is not None
            and self.prior_measurement_started_at is not None
            and self.prior_measurement_completed_at is not None
            and max(self.rollout_started_at, self.prior_measurement_started_at)
            <= min(self.rollout_completed_at, self.prior_measurement_completed_at)
        ):
            raise ValueError("rollout and measurement intervals cannot overlap")
        stabilization = self.rollout_stabilization
        if self.schema_version == "1.1" and stabilization is not None:
            raise ValueError("schema 1.1 cannot carry rollout stabilization evidence")
        if stabilization is not None:
            if self.rollout_completed_at is None:
                raise ValueError("stabilization evidence requires a rollout interval")
            if not (
                self.rollout_completed_at
                <= stabilization.start.observed_at
                < stabilization.end.observed_at
                <= self.collection_started_at
            ):
                raise ValueError(
                    "stabilization checkpoints must follow rollout and precede "
                    "collection"
                )
            if (
                self.prior_measurement_started_at is not None
                and self.prior_measurement_completed_at is not None
                and max(
                    stabilization.start.observed_at,
                    self.prior_measurement_started_at,
                )
                < min(
                    stabilization.end.observed_at,
                    self.prior_measurement_completed_at,
                )
            ):
                raise ValueError(
                    "stabilization and measurement intervals cannot overlap"
                )
        return self


class ScopedGateEvent(ContractModel):
    """One post-cursor Kubernetes event with its causal interval preserved."""

    phase: GateEventPhase
    event_type: str
    reason: str
    involved_kind: str
    involved_name: str
    timestamp: datetime


class ExecutionGateIssue(ContractModel):
    """One deterministic reason an M14 trial must not start."""

    code: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    message: str = Field(min_length=1)
    phase: GateEventPhase | None = None


class M14ExecutionGateDecision(ContractModel):
    """Digest-bound result of one mutation-free pre-trial gate evaluation."""

    schema_version: Literal["1.1", "1.2"] = "1.1"
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_id: str
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    trial_id: str
    role: EffectivenessRole
    repetition: int
    checked_at: datetime
    decision: GateDecision
    scoped_events: tuple[ScopedGateEvent, ...]
    recovered_rollout_warnings: tuple[ScopedGateEvent, ...] = ()
    issues: tuple[ExecutionGateIssue, ...]


def _issue(
    issues: list[ExecutionGateIssue],
    code: str,
    message: str,
    phase: GateEventPhase | None = None,
) -> None:
    issues.append(ExecutionGateIssue(code=code, message=message, phase=phase))


def _expected_prior_trials(
    role: EffectivenessRole, repetition: int, repetitions: int
) -> tuple[tuple[EffectivenessRole, int], ...]:
    baseline = tuple(
        (EffectivenessRole.BASELINE, item) for item in range(1, repetitions + 1)
    )
    if role is EffectivenessRole.BASELINE:
        return baseline[: repetition - 1]
    candidate = tuple(
        (EffectivenessRole.CANDIDATE, item) for item in range(1, repetition)
    )
    return baseline + candidate


def _event_phase(
    evidence: M14ExecutionGateEvidence, timestamp: datetime
) -> GateEventPhase:
    if (
        evidence.rollout_started_at is not None
        and evidence.rollout_completed_at is not None
        and evidence.rollout_started_at <= timestamp <= evidence.rollout_completed_at
    ):
        return GateEventPhase.ROLLOUT
    if (
        evidence.prior_measurement_started_at is not None
        and evidence.prior_measurement_completed_at is not None
        and evidence.prior_measurement_started_at
        <= timestamp
        <= evidence.prior_measurement_completed_at
    ):
        return GateEventPhase.MEASUREMENT_WINDOW
    return GateEventPhase.INTER_TRIAL


def _recoverable_rollout_readiness_warning(
    evidence: M14ExecutionGateEvidence,
    event: KubernetesEvent,
    phase: GateEventPhase,
    policy_approved: bool,
) -> bool:
    """Return whether a warning is eligible for schema-1.2 stabilization."""

    return bool(
        policy_approved
        and evidence.schema_version == "1.2"
        and evidence.role is EffectivenessRole.CANDIDATE
        and phase is GateEventPhase.ROLLOUT
        and getattr(event, "event_type", "").casefold() == "warning"
        and getattr(event, "reason", "").casefold() == "unhealthy"
        and getattr(event, "involved_kind", "").casefold() == "pod"
        and getattr(event, "involved_name", "")
        in {pod.name for pod in evidence.workload_snapshot.pods}
        and getattr(event, "message", "")
        .casefold()
        .startswith("readiness probe failed:")
    )


def _rollout_stabilization_problem(
    evidence: M14ExecutionGateEvidence,
    expected_replicas: int,
) -> str | None:
    """Explain why supplied post-rollout stabilization evidence is insufficient."""

    stabilization = evidence.rollout_stabilization
    if stabilization is None:
        return "Post-rollout stabilization evidence is missing."
    if (
        stabilization.end.observed_at - stabilization.start.observed_at
        < MIN_ROLLOUT_STABILIZATION
    ):
        return "Post-rollout stabilization must span at least 60 seconds."

    checkpoints = (stabilization.start, stabilization.end)
    for checkpoint in checkpoints:
        if (
            len(checkpoint.pods) != expected_replicas
            or any(pod.ready is not True for pod in checkpoint.pods)
            or any(pod.restart_count is None for pod in checkpoint.pods)
            or not checkpoint.node_ready
            or checkpoint.node_pressures
            or not checkpoint.prometheus_ready
            or checkpoint.healthy_application_targets != expected_replicas
            or not checkpoint.cadvisor_target_healthy
        ):
            return "A stabilization checkpoint is incomplete or unhealthy."

    def pod_state(
        pods: tuple[PodObservation, ...],
    ) -> dict[tuple[str, str], int | None]:
        return {(pod.name, pod.uid): pod.restart_count for pod in pods}

    start_state = pod_state(stabilization.start.pods)
    end_state = pod_state(stabilization.end.pods)
    current_state = pod_state(evidence.workload_snapshot.pods)
    if start_state != end_state or end_state != current_state:
        return "Pod identities or restart counts changed during stabilization."
    if evidence.role is EffectivenessRole.CANDIDATE and any(
        count != 0 for count in current_state.values()
    ):
        return "Candidate Pods did not remain at zero restarts during stabilization."
    return None


def evaluate_execution_gate(
    plan_envelope: EffectivenessPlanEnvelope,
    approval: EffectivenessApproval,
    evidence: M14ExecutionGateEvidence,
) -> M14ExecutionGateDecision:
    """Evaluate all machine-checkable M14 stops without mutating external state."""

    plan = plan_envelope.plan
    issues: list[ExecutionGateIssue] = []
    scoped_events: list[ScopedGateEvent] = []
    recovered_rollout_warnings: list[ScopedGateEvent] = []
    stabilization_policy_approved = (
        ROLLOUT_STABILIZATION_POLICY_MARKER in plan.stop_conditions
    )
    if evidence.schema_version == "1.2" and not stabilization_policy_approved:
        _issue(
            issues,
            "execution_policy_not_approved",
            "The approved plan does not select M14 gate schema 1.2.",
        )
    if (
        not approval.approved
        or approval.plan_id != plan.plan_id
        or approval.plan_sha256 != plan_envelope.plan_sha256
    ):
        _issue(issues, "approval_invalid", "Exact positive plan approval is required.")
    if (
        evidence.event_cursor < approval.decided_at
        or evidence.collection_started_at < approval.decided_at
    ):
        _issue(
            issues,
            "gate_precedes_approval",
            "The event cursor and gate evidence must be collected after approval.",
        )
    if evidence.repetition > plan.repetitions:
        _issue(
            issues, "trial_not_planned", "Trial repetition exceeds the approved plan."
        )

    snapshot = evidence.workload_snapshot
    if (
        snapshot.identity.cluster != plan.cluster
        or snapshot.identity.namespace != plan.namespace
        or snapshot.identity.deployment_name != plan.workload
    ):
        _issue(
            issues,
            "workload_identity_drift",
            "Observed workload identity differs from the plan.",
        )
    if evidence.workload_image_identity != plan.image_identity:
        _issue(
            issues,
            "workload_image_drift",
            "Observed workload image differs from the plan.",
        )
    if not evidence.load_image_matches_plan:
        _issue(
            issues,
            "load_image_drift",
            "Resolved load image identity differs from the approved plan.",
        )
    if not evidence.load_job_matches_plan:
        _issue(
            issues,
            "load_job_drift",
            "Rendered load Job differs from the approved trial controls.",
        )
    expected_configuration: WorkloadConfiguration = (
        plan.baseline_configuration
        if evidence.role is EffectivenessRole.BASELINE
        else plan.candidate_configuration
    )
    resources = tuple(
        item
        for item in snapshot.container_resources
        if item.container_name == "application"
    )
    observed_resources = (
        (
            resources[0].cpu_request,
            resources[0].cpu_limit,
            resources[0].memory_request,
            resources[0].memory_limit,
        )
        if len(resources) == 1
        else None
    )
    expected_resources = (
        expected_configuration.cpu_request,
        expected_configuration.cpu_limit,
        expected_configuration.memory_request,
        expected_configuration.memory_limit,
    )
    if observed_resources != expected_resources:
        _issue(
            issues,
            "configuration_drift",
            "Observed resources differ from the planned trial role.",
        )
    if len(snapshot.pods) != expected_configuration.replicas:
        _issue(
            issues,
            "replica_drift",
            "Observed Pod count differs from the planned replica count.",
        )
    if any(pod.ready is not True for pod in snapshot.pods):
        _issue(issues, "pod_not_ready", "Every application Pod must report Ready.")
    restart_counts_complete = all(
        pod.restart_count is not None for pod in snapshot.pods
    )
    if not restart_counts_complete:
        _issue(
            issues,
            "restart_evidence_incomplete",
            "Every application Pod must report a cumulative restart count.",
        )
    if evidence.role is EffectivenessRole.BASELINE:
        restart_snapshot = evidence.approved_baseline_restarts
        if restart_snapshot is None:
            _issue(
                issues,
                "baseline_restart_snapshot_missing",
                "Baseline trials require an approved Pod restart snapshot.",
            )
        elif (
            restart_snapshot.plan_id != plan.plan_id
            or restart_snapshot.plan_sha256 != plan_envelope.plan_sha256
            or restart_snapshot.captured_at < approval.decided_at
            or restart_snapshot.decided_at > evidence.event_cursor
        ):
            _issue(
                issues,
                "baseline_restart_snapshot_invalid",
                "Baseline restart approval is not bound and ordered with the plan.",
            )
        else:
            approved_counts = {
                (item.pod_name, item.pod_uid): item.restart_count
                for item in restart_snapshot.pods
            }
            observed_counts = {
                (pod.name, pod.uid): pod.restart_count for pod in snapshot.pods
            }
            if observed_counts.keys() != approved_counts.keys():
                _issue(
                    issues,
                    "baseline_pod_identity_drift",
                    "Baseline Pod identities differ from the approved snapshot.",
                )
            elif restart_counts_complete:
                for identity, approved_count in approved_counts.items():
                    observed_count = observed_counts[identity]
                    if observed_count is not None and observed_count > approved_count:
                        _issue(
                            issues,
                            "container_restart_increase",
                            "A baseline Pod restart count increased after approval.",
                        )
                        break
                    if observed_count is not None and observed_count < approved_count:
                        _issue(
                            issues,
                            "restart_count_regressed",
                            "A baseline Pod restart count decreased after approval.",
                        )
                        break
    elif restart_counts_complete and any(
        pod.restart_count != 0 for pod in snapshot.pods
    ):
        _issue(
            issues,
            "candidate_restart_nonzero",
            "Candidate Pods must start and remain at zero restarts.",
        )
    non_event_missing = tuple(
        item for item in snapshot.missing_data if not item.field.startswith("events")
    )
    if non_event_missing:
        _issue(
            issues,
            "workload_evidence_incomplete",
            "Required workload evidence is missing.",
        )
    if not evidence.events_collection_complete:
        _issue(
            issues,
            "event_evidence_incomplete",
            "Kubernetes event collection is incomplete.",
        )
    if not evidence.node_ready or evidence.node_pressures:
        _issue(
            issues,
            "node_unstable",
            "Node readiness or pressure stop condition is present.",
        )
    if not evidence.co_tenants_stable:
        _issue(issues, "co_tenant_drift", "Co-tenant identity changed.")
    if (
        not evidence.prometheus_ready
        or not evidence.cadvisor_target_healthy
        or evidence.healthy_application_targets != expected_configuration.replicas
    ):
        _issue(
            issues,
            "monitoring_unhealthy",
            "Prometheus and all required targets must be healthy.",
        )

    family_counts = {item.family: item for item in evidence.metric_families}
    if len(family_counts) != len(evidence.metric_families):
        _issue(
            issues, "duplicate_metric_family", "Metric-family evidence must be unique."
        )
    if any(
        name not in family_counts
        or family_counts[name].series_count == 0
        or family_counts[name].finite_sample_count == 0
        for name in REQUIRED_METRIC_FAMILIES
    ):
        _issue(
            issues,
            "metric_evidence_incomplete",
            "Every required metric family needs finite samples.",
        )

    if evidence.checked_at - evidence.collection_started_at > MAX_GATE_EVIDENCE_AGE:
        _issue(issues, "stale_gate_evidence", "Gate evidence is older than 30 seconds.")
    if (
        snapshot.observed_at < evidence.collection_started_at
        or snapshot.observed_at > evidence.checked_at
    ):
        _issue(
            issues,
            "snapshot_outside_gate",
            "Workload snapshot is outside the gate interval.",
        )

    expected_prior = _expected_prior_trials(
        evidence.role, evidence.repetition, plan.repetitions
    )
    actual_prior = tuple((item.role, item.repetition) for item in evidence.prior_trials)
    if actual_prior != expected_prior:
        _issue(
            issues,
            "prior_trial_sequence_invalid",
            "Retained prior trials do not match the approved sequence.",
        )
    for prior in evidence.prior_trials:
        record = prior.experiment
        expected_prior_configuration = (
            plan.baseline_configuration
            if prior.role is EffectivenessRole.BASELINE
            else plan.candidate_configuration
        )
        summary = record.load_summary
        if (
            record.lifecycle_state is not ExperimentState.SUCCEEDED
            or record.schema_version != "1.2"
            or summary is None
            or summary.execution_status is not LoadExecutionStatus.COMPLETED
            or summary.exit_code != 0
            or summary.stuck_workers != 0
            or record.workload_configuration != expected_prior_configuration
            or record.load_configuration != plan.load_configuration
            or prior.experiment_sha256 != canonical_digest(record)
            or record.job_start_timestamp is None
            or record.end_timestamp is None
            or prior.observation_window_start != record.job_start_timestamp
            or prior.observation_window_end
            != record.job_start_timestamp
            + timedelta(seconds=plan.observation_window_seconds)
            or prior.retained_at > evidence.collection_started_at
        ):
            _issue(
                issues,
                "prior_trial_evidence_invalid",
                "A prior trial lacks exact terminal lifecycle or observation evidence.",
            )
            break

    stabilization_problem = (
        _rollout_stabilization_problem(evidence, expected_configuration.replicas)
        if evidence.rollout_stabilization is not None
        else None
    )
    if stabilization_problem is not None:
        _issue(
            issues,
            "rollout_stabilization_invalid",
            stabilization_problem,
            GateEventPhase.ROLLOUT,
        )

    missing_stabilization_reported = False
    for event in snapshot.events:
        if event.timestamp is None:
            _issue(
                issues,
                "event_timestamp_missing",
                "An event cannot be placed relative to the approved cursor.",
            )
            continue
        if not evidence.event_cursor < event.timestamp <= evidence.checked_at:
            continue
        phase = _event_phase(evidence, event.timestamp)
        scoped_event = ScopedGateEvent(
            phase=phase,
            event_type=event.event_type,
            reason=event.reason,
            involved_kind=event.involved_kind,
            involved_name=event.involved_name,
            timestamp=event.timestamp,
        )
        scoped_events.append(scoped_event)
        if event.event_type.casefold() == "warning":
            if _recoverable_rollout_readiness_warning(
                evidence, event, phase, stabilization_policy_approved
            ):
                if evidence.rollout_stabilization is None:
                    if not missing_stabilization_reported:
                        _issue(
                            issues,
                            "rollout_stabilization_missing",
                            "A rollout readiness warning requires explicit "
                            "post-rollout "
                            "stabilization evidence.",
                            phase,
                        )
                        missing_stabilization_reported = True
                elif stabilization_problem is None:
                    recovered_rollout_warnings.append(scoped_event)
            else:
                _issue(
                    issues,
                    "warning_event",
                    f"Warning event {event.reason!r} occurred after the approved "
                    "cursor.",
                    phase,
                )

    return M14ExecutionGateDecision(
        schema_version=evidence.schema_version,
        plan_id=plan.plan_id,
        plan_sha256=plan_envelope.plan_sha256,
        evidence_id=evidence.evidence_id,
        evidence_sha256=canonical_digest(evidence),
        trial_id=evidence.trial_id,
        role=evidence.role,
        repetition=evidence.repetition,
        checked_at=evidence.checked_at,
        decision=GateDecision.STOP if issues else GateDecision.PASS,
        scoped_events=tuple(scoped_events),
        recovered_rollout_warnings=tuple(recovered_rollout_warnings),
        issues=tuple(issues),
    )

"""Deterministic M14 pre-trial execution-gate tests."""

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from kri.contracts import (
    ContainerResources,
    EffectDirection,
    EffectivenessApproval,
    EffectivenessGuardrail,
    EffectivenessMetric,
    EffectivenessObjective,
    EffectivenessPlan,
    EffectivenessPlanEnvelope,
    EffectivenessRole,
    ExperimentRecord,
    ExperimentState,
    KubernetesEvent,
    LoadConfiguration,
    LoadExecutionStatus,
    LoadExecutionSummary,
    MissingData,
    PodObservation,
    ResourceMutation,
    TerminationSource,
    WorkloadConfiguration,
    WorkloadIdentity,
    WorkloadMode,
    WorkloadSnapshot,
)
from kri.effectiveness import canonical_digest
from kri.m14_execution import (
    MIN_ROLLOUT_STABILIZATION,
    REQUIRED_METRIC_FAMILIES,
    ROLLOUT_STABILIZATION_POLICY_MARKER,
    ApprovedPodRestartCount,
    ApprovedPodRestartSnapshot,
    GateDecision,
    GateEventPhase,
    M14ExecutionGateEvidence,
    MetricFamilyEvidence,
    RetainedTrialEvidence,
    RolloutStabilizationCheckpoint,
    RolloutStabilizationEvidence,
    _rollout_stabilization_problem,
    evaluate_execution_gate,
)
from scripts.check_m14_execution_gate import main as gate_main

NOW = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)
BASELINE = WorkloadConfiguration(
    cpu_request="90m",
    cpu_limit="140m",
    memory_request="109Mi",
    memory_limit="192Mi",
    replicas=2,
)
CANDIDATE = BASELINE.model_copy(update={"cpu_limit": "220m"})
LOAD = LoadConfiguration(
    workload_mode=WorkloadMode.MIXED,
    concurrency=4,
    request_rate=20,
    duration_seconds=120,
)


def plan_envelope(*, gate_schema: str = "1.1") -> EffectivenessPlanEnvelope:
    stop_conditions = ["stop on instability"]
    if gate_schema == "1.2":
        stop_conditions.append(ROLLOUT_STABILIZATION_POLICY_MARKER)
    plan = EffectivenessPlan(
        plan_id="m14-gated-plan",
        created_at=NOW - timedelta(days=1),
        created_by="test",
        source_analysis_id="analysis",
        source_analysis_sha256="a" * 64,
        source_observation_sha256="b" * 64,
        source_recommendation_id="recommendation",
        source_evidence_ids=("evidence",),
        context="kind-test",
        cluster="kind-test",
        namespace="payments",
        workload="kri-workload",
        image_identity="application@sha256:fixed",
        baseline_configuration=BASELINE,
        candidate_configuration=CANDIDATE,
        mutation=ResourceMutation(
            field="cpu_limit", baseline_value="140m", candidate_value="220m"
        ),
        load_configuration=LOAD,
        repetitions=2,
        observation_window_seconds=120,
        stop_conditions=tuple(stop_conditions),
        rollback_procedure="restore baseline",
        cleanup_procedure="delete owned jobs",
        experiment_artifact_root="results/experiments",
        observation_artifact_root="results/observations",
        objectives=(
            EffectivenessObjective(
                objective_id="performance",
                metric=EffectivenessMetric.THROUGHPUT_RPS,
                direction=EffectDirection.HIGHER,
                minimum_relative_improvement=0.1,
            ),
            EffectivenessObjective(
                objective_id="efficiency",
                metric=EffectivenessMetric.THROUGHPUT_PER_CPU_CORE,
                direction=EffectDirection.HIGHER,
                minimum_relative_improvement=0,
            ),
        ),
        guardrails=(
            EffectivenessGuardrail(
                guardrail_id="errors",
                metric=EffectivenessMetric.ERROR_RATIO,
                direction=EffectDirection.LOWER,
                maximum_relative_regression=0,
            ),
        ),
    )
    return EffectivenessPlanEnvelope(plan_sha256=canonical_digest(plan), plan=plan)


def approval(envelope: EffectivenessPlanEnvelope) -> EffectivenessApproval:
    return EffectivenessApproval(
        plan_id=envelope.plan.plan_id,
        plan_sha256=envelope.plan_sha256,
        approved=True,
        decided_at=NOW - timedelta(minutes=30),
        decided_by="operator",
        scope="exact gated experiment",
    )


def snapshot(
    configuration: WorkloadConfiguration = BASELINE,
    *,
    events: tuple[KubernetesEvent, ...] = (),
    missing_data: tuple[MissingData, ...] = (),
    restart_counts: tuple[int | None, int | None] = (0, 0),
) -> WorkloadSnapshot:
    return WorkloadSnapshot(
        observed_at=NOW - timedelta(seconds=1),
        identity=WorkloadIdentity(
            cluster="kind-test",
            namespace="payments",
            deployment_name="kri-workload",
            deployment_uid="deployment-uid",
        ),
        deployment_resource_version="10",
        pods=(
            PodObservation(
                name="app-1",
                uid="pod-1",
                ready=True,
                restart_count=restart_counts[0],
            ),
            PodObservation(
                name="app-2",
                uid="pod-2",
                ready=True,
                restart_count=restart_counts[1],
            ),
        ),
        container_resources=(
            ContainerResources(
                container_name="application",
                cpu_request=configuration.cpu_request,
                cpu_limit=configuration.cpu_limit,
                memory_request=configuration.memory_request,
                memory_limit=configuration.memory_limit,
            ),
        ),
        events=events,
        missing_data=missing_data,
    )


def metrics() -> tuple[MetricFamilyEvidence, ...]:
    return tuple(
        MetricFamilyEvidence(family=name, series_count=2, finite_sample_count=10)
        for name in REQUIRED_METRIC_FAMILIES
    )


def stabilization(
    *,
    duration: timedelta = MIN_ROLLOUT_STABILIZATION,
    start_pods: tuple[PodObservation, ...] | None = None,
    end_pods: tuple[PodObservation, ...] | None = None,
    start_ready: bool = True,
    end_ready: bool = True,
) -> RolloutStabilizationEvidence:
    pods = snapshot(CANDIDATE).pods
    start = NOW - timedelta(minutes=4)
    return RolloutStabilizationEvidence(
        start=RolloutStabilizationCheckpoint(
            observed_at=start,
            pods=start_pods or pods,
            node_ready=start_ready,
            node_pressures=(),
            prometheus_ready=start_ready,
            healthy_application_targets=2 if start_ready else 1,
            cadvisor_target_healthy=start_ready,
        ),
        end=RolloutStabilizationCheckpoint(
            observed_at=start + duration,
            pods=end_pods or pods,
            node_ready=end_ready,
            node_pressures=(),
            prometheus_ready=end_ready,
            healthy_application_targets=2 if end_ready else 1,
            cadvisor_target_healthy=end_ready,
        ),
    )


def approved_restarts(
    *,
    restart_counts: tuple[int, int] = (0, 0),
    envelope: EffectivenessPlanEnvelope | None = None,
) -> ApprovedPodRestartSnapshot:
    bound_plan = envelope or plan_envelope()
    return ApprovedPodRestartSnapshot(
        plan_id=bound_plan.plan.plan_id,
        plan_sha256=bound_plan.plan_sha256,
        captured_at=NOW - timedelta(minutes=25),
        decided_at=NOW - timedelta(minutes=24),
        decided_by="operator",
        scope="Exact baseline Pod identities and cumulative restart counts.",
        pods=(
            ApprovedPodRestartCount(
                pod_name="app-1",
                pod_uid="pod-1",
                restart_count=restart_counts[0],
            ),
            ApprovedPodRestartCount(
                pod_name="app-2",
                pod_uid="pod-2",
                restart_count=restart_counts[1],
            ),
        ),
    )


def retained(role: EffectivenessRole, repetition: int) -> RetainedTrialEvidence:
    configuration = BASELINE if role is EffectivenessRole.BASELINE else CANDIDATE
    start = NOW - timedelta(minutes=10 - repetition * 3)
    summary = LoadExecutionSummary(
        execution_status=LoadExecutionStatus.COMPLETED,
        exit_code=0,
        requests_started=100,
        requests_completed=100,
        requests_succeeded=100,
        request_failures=0,
        request_timeouts=0,
        stuck_workers=0,
    )
    record = ExperimentRecord(
        experiment_id=f"{role.value}-{repetition}",
        workload_configuration=configuration,
        load_configuration=LOAD,
        start_timestamp=start,
        job_uid=f"job-{role.value}-{repetition}",
        job_start_timestamp=start,
        end_timestamp=start + timedelta(seconds=125),
        lifecycle_state=ExperimentState.SUCCEEDED,
        termination_reason="Complete",
        termination_source=TerminationSource.KUBERNETES,
        load_summary=summary,
    )
    return RetainedTrialEvidence(
        role=role,
        repetition=repetition,
        experiment=record,
        experiment_sha256=canonical_digest(record),
        observation_id=f"obs-{role.value}-{repetition}",
        observation_sha256=str(repetition) * 64,
        observation_window_start=start,
        observation_window_end=start + timedelta(seconds=120),
        retained_at=start + timedelta(seconds=130),
    )


def evidence(
    *,
    role: EffectivenessRole = EffectivenessRole.BASELINE,
    repetition: int = 1,
    workload_snapshot: WorkloadSnapshot | None = None,
    prior_trials: tuple[RetainedTrialEvidence, ...] = (),
    **updates: object,
) -> M14ExecutionGateEvidence:
    observed_snapshot = workload_snapshot or snapshot(
        CANDIDATE if role is EffectivenessRole.CANDIDATE else BASELINE
    )
    values: dict[str, object] = {
        "evidence_id": f"gate-{role.value}-{repetition}",
        "trial_id": f"trial-{role.value}-{repetition}",
        "role": role,
        "repetition": repetition,
        "collection_started_at": NOW - timedelta(seconds=2),
        "checked_at": NOW,
        "event_cursor": NOW - timedelta(minutes=20),
        "workload_snapshot": observed_snapshot,
        "workload_image_identity": "application@sha256:fixed",
        "load_image_identity": "load@sha256:fixed",
        "load_job_spec_sha256": "c" * 64,
        "load_image_matches_plan": True,
        "load_job_matches_plan": True,
        "events_collection_complete": True,
        "node_ready": True,
        "node_pressures": (),
        "prometheus_ready": True,
        "healthy_application_targets": 2,
        "cadvisor_target_healthy": True,
        "metric_families": metrics(),
        "co_tenants_stable": True,
        "prior_trials": prior_trials,
    }
    if role is EffectivenessRole.BASELINE:
        values["approved_baseline_restarts"] = approved_restarts()
    values.update(updates)
    return M14ExecutionGateEvidence.model_validate(values)


def codes(result: object) -> set[str]:
    return {item.code for item in result.issues}  # type: ignore[attr-defined]


def test_first_baseline_gate_passes_with_complete_fresh_evidence() -> None:
    envelope = plan_envelope()
    historical = KubernetesEvent(
        event_type="Warning",
        reason="Historical",
        message="before approved cursor",
        involved_kind="Pod",
        involved_name="old",
        timestamp=NOW - timedelta(hours=1),
    )
    source = evidence(workload_snapshot=snapshot(events=(historical,)))
    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.decision is GateDecision.PASS
    assert result.issues == ()
    assert result.evidence_sha256 == canonical_digest(source)


def test_baseline_gate_accepts_approved_historical_restart_counts() -> None:
    envelope = plan_envelope()
    source = evidence(
        workload_snapshot=snapshot(restart_counts=(2, 2)),
        approved_baseline_restarts=approved_restarts(
            restart_counts=(2, 2), envelope=envelope
        ),
    )

    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.decision is GateDecision.PASS
    assert result.issues == ()


@pytest.mark.parametrize(
    ("observed", "approved", "expected_code"),
    [
        ((3, 2), (2, 2), "container_restart_increase"),
        ((1, 2), (2, 2), "restart_count_regressed"),
    ],
)
def test_baseline_gate_rejects_restart_count_change(
    observed: tuple[int, int], approved: tuple[int, int], expected_code: str
) -> None:
    envelope = plan_envelope()
    source = evidence(
        workload_snapshot=snapshot(restart_counts=observed),
        approved_baseline_restarts=approved_restarts(
            restart_counts=approved, envelope=envelope
        ),
    )

    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.decision is GateDecision.STOP
    assert expected_code in codes(result)


def test_schema_1_2_requires_digest_approved_policy_marker() -> None:
    warning = KubernetesEvent(
        event_type="Warning",
        reason="Unhealthy",
        message="Readiness probe failed: connection refused",
        involved_kind="Pod",
        involved_name="app-1",
        timestamp=NOW - timedelta(minutes=4, seconds=30),
    )
    source = evidence(
        schema_version="1.2",
        role=EffectivenessRole.CANDIDATE,
        workload_snapshot=snapshot(CANDIDATE, events=(warning,)),
        prior_trials=(
            retained(EffectivenessRole.BASELINE, 1),
            retained(EffectivenessRole.BASELINE, 2),
        ),
        rollout_started_at=NOW - timedelta(minutes=5),
        rollout_completed_at=NOW - timedelta(minutes=4),
        rollout_stabilization=stabilization(),
    )
    envelope = plan_envelope()

    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.decision is GateDecision.STOP
    assert "execution_policy_not_approved" in codes(result)
    assert "warning_event" in codes(result)
    assert result.recovered_rollout_warnings == ()


def test_baseline_gate_requires_exact_approved_pod_identities() -> None:
    envelope = plan_envelope()
    replacement = snapshot(restart_counts=(2, 2)).model_copy(
        update={
            "pods": (
                PodObservation(
                    name="app-1", uid="replacement", ready=True, restart_count=0
                ),
                PodObservation(name="app-2", uid="pod-2", ready=True, restart_count=2),
            )
        }
    )
    source = evidence(
        workload_snapshot=replacement,
        approved_baseline_restarts=approved_restarts(
            restart_counts=(2, 2), envelope=envelope
        ),
    )

    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert "baseline_pod_identity_drift" in codes(result)


def test_baseline_gate_requires_valid_restart_snapshot_approval() -> None:
    envelope = plan_envelope()
    missing = evidence(approved_baseline_restarts=None)
    result = evaluate_execution_gate(envelope, approval(envelope), missing)
    assert "baseline_restart_snapshot_missing" in codes(result)

    for updates in (
        {"plan_id": "different-plan"},
        {"plan_sha256": "d" * 64},
        {
            "captured_at": NOW - timedelta(minutes=40),
            "decided_at": NOW - timedelta(minutes=24),
        },
        {"decided_at": NOW - timedelta(minutes=19)},
    ):
        mismatched = approved_restarts(envelope=envelope).model_copy(update=updates)
        result = evaluate_execution_gate(
            envelope,
            approval(envelope),
            evidence(approved_baseline_restarts=mismatched),
        )
        assert "baseline_restart_snapshot_invalid" in codes(result)


def test_restart_snapshot_contract_rejects_ambiguous_approval() -> None:
    value = approved_restarts()
    with pytest.raises(ValidationError, match="timezone"):
        ApprovedPodRestartSnapshot.model_validate(
            value.model_dump() | {"captured_at": datetime(2026, 11, 13, 11, 0)}
        )
    with pytest.raises(ValidationError, match="cannot precede"):
        ApprovedPodRestartSnapshot.model_validate(
            value.model_dump()
            | {"decided_at": value.captured_at - timedelta(seconds=1)}
        )
    duplicate = value.pods[1].model_copy(update={"pod_name": value.pods[0].pod_name})
    with pytest.raises(ValidationError, match="must be unique"):
        ApprovedPodRestartSnapshot.model_validate(
            value.model_dump() | {"pods": (value.pods[0], duplicate)}
        )


def test_gate_rejects_missing_restart_count_evidence() -> None:
    envelope = plan_envelope()
    source = evidence(
        workload_snapshot=snapshot(restart_counts=(None, 0)),
        approved_baseline_restarts=approved_restarts(envelope=envelope),
    )

    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.decision is GateDecision.STOP
    assert "restart_evidence_incomplete" in codes(result)


def test_candidate_gate_requires_zero_restarts_on_every_trial() -> None:
    envelope = plan_envelope()
    prior = (
        retained(EffectivenessRole.BASELINE, 1),
        retained(EffectivenessRole.BASELINE, 2),
    )
    valid = evidence(
        role=EffectivenessRole.CANDIDATE,
        workload_snapshot=snapshot(CANDIDATE),
        prior_trials=prior,
    )
    assert (
        evaluate_execution_gate(envelope, approval(envelope), valid).decision
        is GateDecision.PASS
    )

    restarted = valid.model_copy(
        update={"workload_snapshot": snapshot(CANDIDATE, restart_counts=(1, 0))}
    )
    result = evaluate_execution_gate(envelope, approval(envelope), restarted)
    assert result.decision is GateDecision.STOP
    assert "candidate_restart_nonzero" in codes(result)


def test_rollout_and_measurement_warnings_are_distinct_and_both_stop() -> None:
    rollout_warning = KubernetesEvent(
        event_type="Warning",
        reason="Unhealthy",
        message="readiness failed during rollout",
        involved_kind="Pod",
        involved_name="candidate-1",
        timestamp=NOW - timedelta(minutes=4, seconds=30),
    )
    measurement_warning = rollout_warning.model_copy(
        update={
            "reason": "BackOff",
            "message": "warning during B1",
            "timestamp": NOW - timedelta(minutes=2, seconds=30),
        }
    )
    normal = rollout_warning.model_copy(
        update={
            "event_type": "Normal",
            "reason": "Pulled",
            "timestamp": NOW - timedelta(seconds=30),
        }
    )
    source = evidence(
        role=EffectivenessRole.CANDIDATE,
        repetition=2,
        workload_snapshot=snapshot(
            CANDIDATE, events=(rollout_warning, measurement_warning, normal)
        ),
        prior_trials=(
            retained(EffectivenessRole.BASELINE, 1),
            retained(EffectivenessRole.BASELINE, 2),
            retained(EffectivenessRole.CANDIDATE, 1),
        ),
        rollout_started_at=NOW - timedelta(minutes=5),
        rollout_completed_at=NOW - timedelta(minutes=4),
        prior_measurement_started_at=NOW - timedelta(minutes=3),
        prior_measurement_completed_at=NOW - timedelta(minutes=1),
    )
    envelope = plan_envelope()
    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.decision is GateDecision.STOP
    assert [item.phase for item in result.scoped_events] == [
        GateEventPhase.ROLLOUT,
        GateEventPhase.MEASUREMENT_WINDOW,
        GateEventPhase.INTER_TRIAL,
    ]
    assert [item.phase for item in result.issues if item.code == "warning_event"] == [
        GateEventPhase.ROLLOUT,
        GateEventPhase.MEASUREMENT_WINDOW,
    ]


def test_schema_1_2_recovers_only_stabilized_rollout_readiness_warning() -> None:
    warning = KubernetesEvent(
        event_type="Warning",
        reason="Unhealthy",
        message="Readiness probe failed: connection refused",
        involved_kind="Pod",
        involved_name="app-1",
        timestamp=NOW - timedelta(minutes=4, seconds=30),
    )
    source = evidence(
        schema_version="1.2",
        role=EffectivenessRole.CANDIDATE,
        workload_snapshot=snapshot(CANDIDATE, events=(warning,)),
        prior_trials=(
            retained(EffectivenessRole.BASELINE, 1),
            retained(EffectivenessRole.BASELINE, 2),
        ),
        rollout_started_at=NOW - timedelta(minutes=5),
        rollout_completed_at=NOW - timedelta(minutes=4),
        rollout_stabilization=stabilization(),
    )
    envelope = plan_envelope(gate_schema="1.2")
    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.schema_version == "1.2"
    assert result.decision is GateDecision.PASS
    assert result.issues == ()
    assert result.recovered_rollout_warnings == result.scoped_events
    assert result.recovered_rollout_warnings[0].phase is GateEventPhase.ROLLOUT


def test_measurement_warning_stops_after_rollout_readiness_recovery() -> None:
    rollout_warning = KubernetesEvent(
        event_type="Warning",
        reason="Unhealthy",
        message="Readiness probe failed: connection refused",
        involved_kind="Pod",
        involved_name="app-1",
        timestamp=NOW - timedelta(minutes=4, seconds=30),
    )
    measurement_warning = rollout_warning.model_copy(
        update={
            "message": "Readiness probe failed: timeout during measurement",
            "timestamp": NOW - timedelta(minutes=2),
        }
    )
    source = evidence(
        schema_version="1.2",
        role=EffectivenessRole.CANDIDATE,
        repetition=2,
        workload_snapshot=snapshot(
            CANDIDATE, events=(rollout_warning, measurement_warning)
        ),
        prior_trials=(
            retained(EffectivenessRole.BASELINE, 1),
            retained(EffectivenessRole.BASELINE, 2),
            retained(EffectivenessRole.CANDIDATE, 1),
        ),
        rollout_started_at=NOW - timedelta(minutes=5),
        rollout_completed_at=NOW - timedelta(minutes=4),
        rollout_stabilization=stabilization(),
        prior_measurement_started_at=NOW - timedelta(minutes=3),
        prior_measurement_completed_at=NOW - timedelta(minutes=1),
    )
    envelope = plan_envelope(gate_schema="1.2")
    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.decision is GateDecision.STOP
    assert len(result.recovered_rollout_warnings) == 1
    assert [(item.code, item.phase) for item in result.issues] == [
        ("warning_event", GateEventPhase.MEASUREMENT_WINDOW)
    ]


@pytest.mark.parametrize(
    ("event_update", "stabilization_evidence", "expected_code"),
    [
        ({}, None, "rollout_stabilization_missing"),
        (
            {"message": "Liveness probe failed: connection refused"},
            stabilization(),
            "warning_event",
        ),
        (
            {},
            stabilization(duration=timedelta(seconds=59)),
            "rollout_stabilization_invalid",
        ),
        (
            {},
            stabilization(end_ready=False),
            "rollout_stabilization_invalid",
        ),
        (
            {},
            stabilization(
                end_pods=(
                    PodObservation(
                        name="app-1", uid="pod-1", ready=True, restart_count=1
                    ),
                    PodObservation(
                        name="app-2", uid="pod-2", ready=True, restart_count=0
                    ),
                )
            ),
            "rollout_stabilization_invalid",
        ),
    ],
)
def test_rollout_warning_recovery_fails_closed(
    event_update: dict[str, object],
    stabilization_evidence: RolloutStabilizationEvidence | None,
    expected_code: str,
) -> None:
    warning = KubernetesEvent(
        event_type="Warning",
        reason="Unhealthy",
        message="Readiness probe failed: connection refused",
        involved_kind="Pod",
        involved_name="app-1",
        timestamp=NOW - timedelta(minutes=4, seconds=30),
    ).model_copy(update=event_update)
    source = evidence(
        schema_version="1.2",
        role=EffectivenessRole.CANDIDATE,
        workload_snapshot=snapshot(CANDIDATE, events=(warning,)),
        prior_trials=(
            retained(EffectivenessRole.BASELINE, 1),
            retained(EffectivenessRole.BASELINE, 2),
        ),
        rollout_started_at=NOW - timedelta(minutes=5),
        rollout_completed_at=NOW - timedelta(minutes=4),
        rollout_stabilization=stabilization_evidence,
    )
    envelope = plan_envelope(gate_schema="1.2")
    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert result.decision is GateDecision.STOP
    assert expected_code in codes(result)


def test_v5_schema_1_1_evidence_remains_immutable_and_stops() -> None:
    root = Path(__file__).resolve().parents[1]
    evidence_path = root / "evaluation/m14-v5-gate-b1-evidence.json"
    assert hashlib.sha256(evidence_path.read_bytes()).hexdigest() == (
        "4daf091dc77de6e51d8982481a8a6b8ac280dfad4525783307bbc5dde85ea26f"
    )
    source = M14ExecutionGateEvidence.model_validate_json(
        evidence_path.read_text(encoding="utf-8")
    )
    envelope = EffectivenessPlanEnvelope.model_validate_json(
        (root / "evaluation/m14-local-cpu-limit-plan-v5.json").read_text(
            encoding="utf-8"
        )
    )
    plan_approval = EffectivenessApproval.model_validate_json(
        (root / "evaluation/m14-local-cpu-limit-approval-v5.json").read_text(
            encoding="utf-8"
        )
    )

    result = evaluate_execution_gate(envelope, plan_approval, source)

    assert source.schema_version == "1.1"
    assert result.decision is GateDecision.STOP
    assert result.recovered_rollout_warnings == ()
    assert [(item.code, item.phase) for item in result.issues] == [
        ("warning_event", GateEventPhase.ROLLOUT),
        ("warning_event", GateEventPhase.ROLLOUT),
    ]


def test_schema_1_2_accepts_retained_v5_post_baseline_chronology() -> None:
    root = Path(__file__).resolve().parents[1]
    evidence_path = root / "evaluation/m14-v5-gate-b1-evidence.json"
    assert hashlib.sha256(evidence_path.read_bytes()).hexdigest() == (
        "4daf091dc77de6e51d8982481a8a6b8ac280dfad4525783307bbc5dde85ea26f"
    )
    retained_v5 = M14ExecutionGateEvidence.model_validate_json(
        evidence_path.read_text(encoding="utf-8")
    )
    assert retained_v5.prior_measurement_completed_at is not None
    assert retained_v5.rollout_started_at is not None
    assert retained_v5.rollout_completed_at is not None

    stabilization_start = datetime(2026, 11, 14, 8, 53, 11, tzinfo=UTC)
    stabilized = RolloutStabilizationEvidence(
        start=RolloutStabilizationCheckpoint(
            observed_at=stabilization_start,
            pods=retained_v5.workload_snapshot.pods,
            node_ready=True,
            node_pressures=(),
            prometheus_ready=True,
            healthy_application_targets=2,
            cadvisor_target_healthy=True,
        ),
        end=RolloutStabilizationCheckpoint(
            observed_at=datetime(2026, 11, 14, 8, 54, 58, tzinfo=UTC),
            pods=retained_v5.workload_snapshot.pods,
            node_ready=True,
            node_pressures=(),
            prometheus_ready=True,
            healthy_application_targets=2,
            cadvisor_target_healthy=True,
        ),
    )
    source = M14ExecutionGateEvidence.model_validate(
        retained_v5.model_dump()
        | {
            "schema_version": "1.2",
            "rollout_stabilization": stabilized.model_dump(),
        }
    )
    assert source.prior_measurement_completed_at is not None
    assert source.rollout_started_at is not None
    assert source.rollout_completed_at is not None
    assert (
        source.prior_measurement_completed_at
        < source.rollout_started_at
        <= source.rollout_completed_at
        <= stabilized.start.observed_at
        < stabilized.end.observed_at
    )

    retained_plan = EffectivenessPlanEnvelope.model_validate_json(
        (root / "evaluation/m14-local-cpu-limit-plan-v5.json").read_text(
            encoding="utf-8"
        )
    ).plan
    schema_1_2_plan = retained_plan.model_copy(
        update={
            "stop_conditions": (
                *retained_plan.stop_conditions,
                ROLLOUT_STABILIZATION_POLICY_MARKER,
            )
        }
    )
    envelope = EffectivenessPlanEnvelope(
        plan_sha256=canonical_digest(schema_1_2_plan), plan=schema_1_2_plan
    )
    retained_approval = EffectivenessApproval.model_validate_json(
        (root / "evaluation/m14-local-cpu-limit-approval-v5.json").read_text(
            encoding="utf-8"
        )
    )
    schema_1_2_approval = retained_approval.model_copy(
        update={"plan_sha256": envelope.plan_sha256}
    )

    result = evaluate_execution_gate(envelope, schema_1_2_approval, source)

    assert result.decision is GateDecision.PASS
    assert result.issues == ()
    assert len(result.recovered_rollout_warnings) == 2


def test_schema_1_2_rejects_stabilization_overlapping_retained_v5_window() -> None:
    root = Path(__file__).resolve().parents[1]
    evidence_path = root / "evaluation/m14-v5-gate-b1-evidence.json"
    assert hashlib.sha256(evidence_path.read_bytes()).hexdigest() == (
        "4daf091dc77de6e51d8982481a8a6b8ac280dfad4525783307bbc5dde85ea26f"
    )
    retained_v5 = M14ExecutionGateEvidence.model_validate_json(
        evidence_path.read_text(encoding="utf-8")
    )
    checkpoint_values = {
        "pods": retained_v5.workload_snapshot.pods,
        "node_ready": True,
        "node_pressures": (),
        "prometheus_ready": True,
        "healthy_application_targets": 2,
        "cadvisor_target_healthy": True,
    }
    stabilized = RolloutStabilizationEvidence(
        start=RolloutStabilizationCheckpoint(
            observed_at=datetime(2026, 11, 14, 8, 53, 11, tzinfo=UTC),
            **checkpoint_values,
        ),
        end=RolloutStabilizationCheckpoint(
            observed_at=datetime(2026, 11, 14, 8, 54, 58, tzinfo=UTC),
            **checkpoint_values,
        ),
    )

    with pytest.raises(ValidationError, match="cannot overlap"):
        M14ExecutionGateEvidence.model_validate(
            retained_v5.model_dump()
            | {
                "schema_version": "1.2",
                "rollout_stabilization": stabilized.model_dump(),
                "prior_measurement_started_at": datetime(
                    2026, 11, 14, 8, 54, tzinfo=UTC
                ),
                "prior_measurement_completed_at": datetime(
                    2026, 11, 14, 8, 55, tzinfo=UTC
                ),
            }
        )


def test_gate_fails_closed_for_approval_sequence_and_prior_evidence() -> None:
    envelope = plan_envelope()
    bad_prior = retained(EffectivenessRole.BASELINE, 1).model_copy(
        update={"experiment_sha256": "f" * 64}
    )
    source = evidence(
        role=EffectivenessRole.BASELINE,
        repetition=2,
        prior_trials=(bad_prior,),
    )
    denied = approval(envelope).model_copy(update={"approved": False})
    result = evaluate_execution_gate(envelope, denied, source)

    assert {"approval_invalid", "prior_trial_evidence_invalid"} <= codes(result)

    wrong_sequence = source.model_copy(update={"prior_trials": ()})
    result = evaluate_execution_gate(envelope, approval(envelope), wrong_sequence)
    assert "prior_trial_sequence_invalid" in codes(result)

    late_approval = approval(envelope).model_copy(
        update={"decided_at": NOW - timedelta(minutes=1)}
    )
    result = evaluate_execution_gate(envelope, late_approval, source)
    assert "gate_precedes_approval" in codes(result)


def test_gate_fails_closed_for_workload_monitoring_and_freshness_drift() -> None:
    envelope = plan_envelope()
    drifted = snapshot(
        CANDIDATE,
        missing_data=(
            MissingData(source="kubernetes", field="pods", reason="missing"),
        ),
    ).model_copy(
        update={
            "identity": WorkloadIdentity(
                cluster="other",
                namespace="payments",
                deployment_name="kri-workload",
                deployment_uid="uid",
            ),
            "observed_at": NOW - timedelta(minutes=2),
            "pods": (
                PodObservation(name="only", uid="pod", ready=False, restart_count=1),
            ),
            "container_resources": (),
        }
    )
    incomplete_metrics = (*metrics()[:-1], metrics()[0])
    source = evidence(
        workload_snapshot=drifted,
        workload_image_identity="wrong",
        load_image_matches_plan=False,
        load_job_matches_plan=False,
        events_collection_complete=False,
        node_ready=False,
        node_pressures=("MemoryPressure",),
        prometheus_ready=False,
        healthy_application_targets=1,
        cadvisor_target_healthy=False,
        metric_families=incomplete_metrics,
        co_tenants_stable=False,
        collection_started_at=NOW - timedelta(minutes=1),
    )
    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert {
        "workload_identity_drift",
        "workload_image_drift",
        "load_image_drift",
        "load_job_drift",
        "configuration_drift",
        "replica_drift",
        "pod_not_ready",
        "baseline_pod_identity_drift",
        "workload_evidence_incomplete",
        "event_evidence_incomplete",
        "node_unstable",
        "co_tenant_drift",
        "monitoring_unhealthy",
        "duplicate_metric_family",
        "metric_evidence_incomplete",
        "stale_gate_evidence",
        "snapshot_outside_gate",
    } <= codes(result)


def test_missing_event_timestamp_and_unplanned_repetition_stop() -> None:
    event = KubernetesEvent(
        event_type="Warning",
        reason="UnknownTime",
        message="timestamp unavailable",
        involved_kind="Pod",
        involved_name="app",
        timestamp=None,
    )
    source = evidence(
        repetition=3,
        workload_snapshot=snapshot(
            events=(event,),
            missing_data=(
                MissingData(
                    source="kubernetes", field="events.app.timestamp", reason="missing"
                ),
            ),
        ),
        prior_trials=(),
    )
    envelope = plan_envelope()
    result = evaluate_execution_gate(envelope, approval(envelope), source)

    assert {"trial_not_planned", "event_timestamp_missing"} <= codes(result)


@pytest.mark.parametrize(
    "updates,match",
    [
        ({"checked_at": NOW - timedelta(seconds=3)}, "interval"),
        ({"event_cursor": NOW}, "cursor"),
        ({"rollout_started_at": NOW - timedelta(minutes=2)}, "both boundaries"),
        (
            {
                "rollout_started_at": NOW - timedelta(minutes=30),
                "rollout_completed_at": NOW - timedelta(minutes=25),
            },
            "outside the gate event range",
        ),
        (
            {
                "rollout_started_at": NOW - timedelta(minutes=4),
                "rollout_completed_at": NOW - timedelta(minutes=2),
                "prior_measurement_started_at": NOW - timedelta(minutes=3),
                "prior_measurement_completed_at": NOW - timedelta(minutes=1),
            },
            "cannot overlap",
        ),
    ],
)
def test_gate_contract_rejects_ambiguous_intervals(
    updates: dict[str, object], match: str
) -> None:
    with pytest.raises(ValidationError, match=match):
        M14ExecutionGateEvidence.model_validate(evidence().model_dump() | updates)


def test_gate_contract_rejects_naive_and_invalid_retained_windows() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        evidence(checked_at=datetime(2026, 11, 13, 12, 0))
    prior = retained(EffectivenessRole.BASELINE, 1)
    with pytest.raises(ValidationError, match="timezone"):
        RetainedTrialEvidence.model_validate(
            prior.model_dump() | {"retained_at": datetime(2026, 11, 13, 11, 0)}
        )
    with pytest.raises(ValidationError, match="ordered"):
        RetainedTrialEvidence.model_validate(
            prior.model_dump()
            | {"observation_window_end": prior.observation_window_start}
        )


def test_gate_contract_versions_and_orders_stabilization() -> None:
    stable = stabilization()
    with pytest.raises(ValidationError, match=r"schema 1\.1"):
        evidence(
            role=EffectivenessRole.CANDIDATE,
            rollout_started_at=NOW - timedelta(minutes=5),
            rollout_completed_at=NOW - timedelta(minutes=4),
            rollout_stabilization=stable,
        )
    with pytest.raises(ValidationError, match="cannot overlap"):
        evidence(
            schema_version="1.2",
            role=EffectivenessRole.CANDIDATE,
            rollout_started_at=NOW - timedelta(minutes=5),
            rollout_completed_at=NOW - timedelta(minutes=4),
            rollout_stabilization=stable,
            prior_measurement_started_at=NOW - timedelta(minutes=3, seconds=30),
            prior_measurement_completed_at=NOW - timedelta(minutes=2),
        )


def test_stabilization_contract_and_candidate_restart_guards() -> None:
    pods = snapshot(CANDIDATE).pods
    with pytest.raises(ValidationError, match="timezone"):
        RolloutStabilizationCheckpoint(
            observed_at=datetime(2026, 11, 13),
            pods=pods,
            node_ready=True,
            node_pressures=(),
            prometheus_ready=True,
            healthy_application_targets=2,
            cadvisor_target_healthy=True,
        )
    duplicate = (pods[0], pods[0].model_copy(update={"uid": "other"}))
    with pytest.raises(ValidationError, match="identities"):
        RolloutStabilizationCheckpoint(
            observed_at=NOW,
            pods=duplicate,
            node_ready=True,
            node_pressures=(),
            prometheus_ready=True,
            healthy_application_targets=2,
            cadvisor_target_healthy=True,
        )
    stable = stabilization()
    with pytest.raises(ValidationError, match="ordered"):
        RolloutStabilizationEvidence(start=stable.end, end=stable.start)
    with pytest.raises(ValidationError, match="requires a rollout"):
        evidence(
            schema_version="1.2",
            role=EffectivenessRole.CANDIDATE,
            rollout_stabilization=stable,
        )
    too_early = stabilization()
    with pytest.raises(ValidationError, match="must follow rollout"):
        evidence(
            schema_version="1.2",
            role=EffectivenessRole.CANDIDATE,
            rollout_started_at=NOW - timedelta(minutes=5),
            rollout_completed_at=NOW - timedelta(minutes=3, seconds=30),
            rollout_stabilization=too_early,
        )

    no_stabilization = evidence(schema_version="1.2", role=EffectivenessRole.CANDIDATE)
    assert _rollout_stabilization_problem(no_stabilization, 2) is not None
    restarted_pods = tuple(pod.model_copy(update={"restart_count": 1}) for pod in pods)
    restarted = evidence(
        schema_version="1.2",
        role=EffectivenessRole.CANDIDATE,
        workload_snapshot=snapshot(CANDIDATE, restart_counts=(1, 1)),
        rollout_started_at=NOW - timedelta(minutes=5),
        rollout_completed_at=NOW - timedelta(minutes=4),
        rollout_stabilization=stabilization(
            start_pods=restarted_pods, end_pods=restarted_pods
        ),
    )
    assert "zero restarts" in (_rollout_stabilization_problem(restarted, 2) or "")


def test_duplicate_rollout_warnings_report_missing_stabilization_once() -> None:
    warning = KubernetesEvent(
        event_type="Warning",
        reason="Unhealthy",
        message="Readiness probe failed: connection refused",
        involved_kind="Pod",
        involved_name="app-1",
        timestamp=NOW - timedelta(minutes=4, seconds=30),
    )
    source = evidence(
        schema_version="1.2",
        role=EffectivenessRole.CANDIDATE,
        workload_snapshot=snapshot(CANDIDATE, events=(warning, warning)),
        prior_trials=(
            retained(EffectivenessRole.BASELINE, 1),
            retained(EffectivenessRole.BASELINE, 2),
        ),
        rollout_started_at=NOW - timedelta(minutes=5),
        rollout_completed_at=NOW - timedelta(minutes=4),
    )
    envelope = plan_envelope(gate_schema="1.2")
    result = evaluate_execution_gate(envelope, approval(envelope), source)
    assert [item.code for item in result.issues].count(
        "rollout_stabilization_missing"
    ) == 1


def test_gate_command_persists_pass_stop_and_refuses_overwrite(
    tmp_path: Path,
) -> None:
    envelope = plan_envelope()
    paths = {
        "plan": tmp_path / "plan.json",
        "approval": tmp_path / "approval.json",
        "evidence": tmp_path / "evidence.json",
        "output": tmp_path / "decision.json",
    }
    paths["plan"].write_text(envelope.model_dump_json(), encoding="utf-8")
    paths["approval"].write_text(approval(envelope).model_dump_json(), encoding="utf-8")
    paths["evidence"].write_text(evidence().model_dump_json(), encoding="utf-8")
    arguments = [
        "--plan",
        str(paths["plan"]),
        "--approval",
        str(paths["approval"]),
        "--evidence",
        str(paths["evidence"]),
        "--output",
        str(paths["output"]),
    ]

    assert gate_main(arguments) == 0
    with pytest.raises(FileExistsError, match="already exists"):
        gate_main(arguments)

    paths["approval"].write_text(
        approval(envelope).model_copy(update={"approved": False}).model_dump_json(),
        encoding="utf-8",
    )
    stopped_output = tmp_path / "stopped.json"
    arguments[-1] = str(stopped_output)
    assert gate_main(arguments) == 2

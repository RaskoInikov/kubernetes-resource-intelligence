"""Offline integrity checks for the approval-gated M14 V6 artifacts."""

# Exact artifact paths and SHA-256 literals stay adjacent for auditability.
# ruff: noqa: E501

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from kri.contracts import (
    EffectivenessApproval,
    EffectivenessClassification,
    EffectivenessPlanEnvelope,
    EffectivenessTrialManifest,
    RecommendationEffectivenessReportEnvelope,
    VerificationStatus,
)
from kri.effectiveness import canonical_digest, evaluate_effectiveness
from kri.m14_execution import (
    ROLLOUT_STABILIZATION_POLICY_MARKER,
    GateDecision,
    M14ExecutionGateDecision,
    M14ExecutionGateEvidence,
    evaluate_execution_gate,
)
from kri.workload import load_job_resource

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "evaluation/m14-local-cpu-limit-plan-v6.json"
V5_PLAN_PATH = ROOT / "evaluation/m14-local-cpu-limit-plan-v5.json"
SCOPE_PATH = ROOT / "evaluation/m14-v6-execution-scope.json"
APPROVAL_PATH = ROOT / "evaluation/m14-local-cpu-limit-approval-v6.json"
RESTART_CAPTURE_PATH = ROOT / "evaluation/m14-local-cpu-limit-restart-capture-v6.json"
G1_EVIDENCE_PATH = ROOT / "evaluation/m14-v6-g1-baseline-evidence.json"
RESTART_SNAPSHOT_PATH = ROOT / "evaluation/m14-local-cpu-limit-restart-snapshot-v6.json"
G2_INITIALIZATION_PATH = ROOT / "evaluation/m14-v6-g2-initialization-record.json"
G2_GATE_EVIDENCE_PATH = ROOT / "evaluation/m14-v6-gate-postinit-evidence.json"
G2_GATE_DECISION_PATH = ROOT / "evaluation/m14-v6-gate-postinit-decision.json"
G3_CHECKPOINT_PATH = ROOT / "evaluation/m14-v6-g3-approval-checkpoint.json"
TRIALS_PATH = ROOT / "evaluation/m14-local-cpu-limit-trials-v6.json"
REPORT_PATH = ROOT / "evaluation/m14-local-cpu-limit-report-v6.json"
POLICY_1_1_REPORT_PATH = (
    ROOT / "evaluation/m14-local-cpu-limit-report-v6-policy-1-1.json"
)

V6_ARTIFACT_SHA256 = {
    "docs/M14_G1_READ_ONLY_PREFLIGHT_V6.md": "868f832aef58f4610d24c5f8cf4bb12c3a0f94c2b322fdef2e73cd42068eb27f",
    "docs/M14_G2_INITIALIZATION_AND_LIVE_GATE_V6.md": "cb0997900a69a7b5760c4f269f5175c62dda9f95039efd8e24c381c2ecfc0d5f",
    "docs/M14_G3_APPROVAL_CHECKPOINT_V6.md": "101a6c48dca57bc6572f4f355f7844c13a7e52cdd10f7c9291a20807f6166544",
    "docs/M14_LOCAL_EXPERIMENT_PLAN_V6.md": "d3e3202585b204bb2cec7b9ff63e2d4ad312939af53d110bad99823c0f316b1b",
    "docs/M14_LOCAL_EXPERIMENT_REPORT_V6.md": "ad75d6cebd3ddda396e95fff036ae6b4def3dc059356203eb050e1ed8f8edbe4",
    "evaluation/m14-local-cpu-limit-approval-g3-v6.json": "cf2aa466f51adaae7828062eeb455d88c751a230c0395eb663a1f5a44ecb2a78",
    "evaluation/m14-local-cpu-limit-approval-v6.json": "cd247e3997eb1b35ed37fdf251c892ef7e8501ba5be7f8b693d8f1c2ef3b51ed",
    "evaluation/m14-local-cpu-limit-plan-v6.json": "a7f95f451c03b0f42748164923d785eecf216fa12e9cca12119795040b7f78b2",
    "evaluation/m14-local-cpu-limit-report-v6.json": "2273c63e937c81b28abb532dedd6e130f404581799911baff505ef870058a778",
    "evaluation/m14-local-cpu-limit-restart-capture-v6.json": "338e88525a1154dc4a31b59e1302c7c1ddd14e9d99c832e096a1567b88711aa8",
    "evaluation/m14-local-cpu-limit-restart-snapshot-v6.json": "b110702bfd33cf2262b18168c4db299a3e9dcb2d598e75509763054cc33db174",
    "evaluation/m14-local-cpu-limit-trials-v6.json": "e99e4a370d8ccf83dba71a0aa80aaa646a5be88aa759176b4515f563919d1960",
    "evaluation/m14-v6-candidate-initialization-record.json": "ee49e59939c12bbb2411c213dca024e81466132a325479f7cc71d04d4abc746c",
    "evaluation/m14-v6-candidate-restart-capture.json": "edccaea7b50da2a85db64df7632092ecd2b88a298bcb7b00411310d246830df1",
    "evaluation/m14-v6-execution-scope.json": "043c0ab6b37f410c6dd58344df1a590333df0c5121a613e8546d5a5721481eb8",
    "evaluation/m14-v6-g1-baseline-evidence.json": "28cd5ea3d2cd7226d0526008ab75f547383e072573fc9dd53d447bdf082a68f4",
    "evaluation/m14-v6-g2-initialization-record.json": "600d18d5e15bcac31ccf1eb1c162bcbf2894cfa15e7d59cbdce05d5f38947d4a",
    "evaluation/m14-v6-g3-approval-checkpoint.json": "db1d22e21c8cf4eec95c59d9364d2870047097eddf5f3df21e03f64b876f9bcf",
    "evaluation/m14-v6-g3-execution-record.json": "8e45b71f301fe64def4f5505a73491193ad6d1bbf7e3b7ad349fd27754390f07",
    "evaluation/m14-v6-gate-a1-decision.json": "df4bd9d1f7f5cafafb8c923e4662fd23aca305d02df471aac6dafbf375c7f52a",
    "evaluation/m14-v6-gate-a1-evidence.json": "f7b3db03aa76e036bd2193a71219ce7f16a3a2f23e095fe38075fcb6994fc5c8",
    "evaluation/m14-v6-gate-a2-decision.json": "7dbc8836856126a95f858e2f99e35ed22a90b6c222a2ba1d5ef24ae4c48d9f7b",
    "evaluation/m14-v6-gate-a2-evidence.json": "eb8141118b93ac190b3c31cfd3b8a9b143e538ad113e3b1bc87ff5d26c1b49fa",
    "evaluation/m14-v6-gate-b1-decision.json": "cff4c72cce50d19e3dee1746ce692dbe97cf0e281f9bff6efaa772aeafc869f8",
    "evaluation/m14-v6-gate-b1-evidence.json": "b76325f2cb74aa8bfdbe67c6d76c7e5cc1113caa9a14f73c526aacc0edf0ecfe",
    "evaluation/m14-v6-gate-b2-decision.json": "533c98965b6b33e0c62c5a5186ca1ba34a77ff192853658995e5d76c84d20365",
    "evaluation/m14-v6-gate-b2-evidence.json": "3d77dcbf79e919ea42ed29c035696f6f2824207af4752e0967e0107777dbc72a",
    "evaluation/m14-v6-gate-postinit-decision.json": "35c163a722e3508b1e589426dfb9c811fcb4474568413eed08b02b5ae9c1ee29",
    "evaluation/m14-v6-gate-postinit-evidence.json": "8fa942aa1b86f9f984d1f97a61075f2df92dbfe3b85308dcc23f505456dbce82",
    "results/experiments/m14v6-base-1-20261114.json": "1b06ab872148d690a77446a5cf86d7ab80aeddb35aefeb64e485ce565af8c63b",
    "results/experiments/m14v6-base-2-20261114.json": "e557beffdf189b2bf92c2fea9b310f723fd2d2480db25f407b02f53a7bcd5eec",
    "results/experiments/m14v6-cand-1-20261114.json": "17af7a9343de01ca798b319dc630a2532bf4e163026f77e95aaf64b2144379a1",
    "results/experiments/m14v6-cand-2-20261114.json": "e5dfe9889d7f5e1773c3208635da71ee16a863e2bdd2f27a0daf14d648ef38a0",
    "results/observations/obs-m14v6-base-1-20261114.json": "64eaaea1584b9aeb66a140ecc2f2ea323a87a3e298a39eb4fada5300cb8df96e",
    "results/observations/obs-m14v6-base-2-20261114.json": "f447e12763e2caf84acb2cc8b477eee937bb3b01e0abe49ec0e292c9d897531c",
    "results/observations/obs-m14v6-cand-1-20261114.json": "9d64e122e49531e5e35118789dc6df462df931d04e17fe652638c54544b75ab8",
    "results/observations/obs-m14v6-cand-2-20261114.json": "92be572596f97ac8ac85079d9db7ba19d694a9731dab5805fa9d55f654bb3b09",
}


def _json(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_all_retained_v6_artifacts_are_byte_immutable() -> None:
    for relative_path, expected_digest in V6_ARTIFACT_SHA256.items():
        assert hashlib.sha256((ROOT / relative_path).read_bytes()).hexdigest() == (
            expected_digest
        )


def test_policy_1_1_replays_v6_without_rewriting_policy_1_0_report() -> None:
    plan = EffectivenessPlanEnvelope.model_validate_json(PLAN_PATH.read_text())
    manifest = EffectivenessTrialManifest.model_validate_json(TRIALS_PATH.read_text())
    approval = EffectivenessApproval.model_validate_json(APPROVAL_PATH.read_text())
    retained = RecommendationEffectivenessReportEnvelope.model_validate_json(
        REPORT_PATH.read_text()
    )

    replayed = evaluate_effectiveness(
        plan.plan,
        manifest.trials,
        report_id="m14-v6-offline-policy-1-1-replay",
        approval=approval,
        rollback_status=VerificationStatus.VERIFIED,
        cleanup_status=VerificationStatus.VERIFIED,
        clock=lambda: datetime(2026, 11, 14, 15, 0, tzinfo=UTC),
    )

    assert retained.report.policy_version == "1.0"
    assert retained.report.classification is EffectivenessClassification.INCONCLUSIVE
    assert replayed.policy_version == "1.1"
    assert replayed.classification is EffectivenessClassification.INEFFECTIVE
    assert replayed.issues == ()
    assert all(not measurement.limitations for measurement in replayed.measurements)


def test_persisted_policy_1_1_report_is_immutable_and_complete() -> None:
    plan = EffectivenessPlanEnvelope.model_validate_json(PLAN_PATH.read_text())
    manifest = EffectivenessTrialManifest.model_validate_json(TRIALS_PATH.read_text())
    envelope = RecommendationEffectivenessReportEnvelope.model_validate_json(
        POLICY_1_1_REPORT_PATH.read_text()
    )
    report = envelope.report

    assert hashlib.sha256(POLICY_1_1_REPORT_PATH.read_bytes()).hexdigest() == (
        "fe256b953da80905530f44e702309356cb8e0dc65114824d58ed1f632de7136c"
    )
    assert envelope.report_sha256 == (
        "a67229d627a09da1d2ece93a4f352128c9fad0800739fed40ff5bdd9da5c62fe"
    )
    assert envelope.report_sha256 == canonical_digest(report)
    assert report.plan_id == plan.plan.plan_id
    assert report.plan_sha256 == plan.plan_sha256
    assert report.policy_version == "1.1"
    assert report.classification is EffectivenessClassification.INEFFECTIVE
    assert report.rollback_status is VerificationStatus.VERIFIED
    assert report.cleanup_status is VerificationStatus.VERIFIED
    assert report.issues == ()
    assert tuple(item.trial_id for item in report.measurements) == tuple(
        item.trial_id for item in manifest.trials
    )
    assert all(not item.limitations for item in report.measurements)


def test_v6_plan_is_digest_bound_and_preserves_v5_effectiveness_policy() -> None:
    envelope = EffectivenessPlanEnvelope.model_validate_json(
        PLAN_PATH.read_text(encoding="utf-8")
    )
    v5 = _json(V5_PLAN_PATH)
    v5_plan = v5["plan"]
    assert isinstance(v5_plan, dict)

    assert envelope.plan.plan_id == "m14-kri-workload-cpu-limit-20261114-v6"
    assert envelope.plan_sha256 == (
        "88fa622939bf5f0cebdc8bdcb670bf6a1d9bc38078ad3a0b81ba1197b7c3ea96"
    )
    assert envelope.plan_sha256 == canonical_digest(envelope.plan)
    assert ROLLOUT_STABILIZATION_POLICY_MARKER in envelope.plan.stop_conditions
    assert envelope.plan.model_dump(mode="json")["objectives"] == v5_plan["objectives"]
    assert envelope.plan.model_dump(mode="json")["guardrails"] == v5_plan["guardrails"]
    assert (
        envelope.plan.model_dump(mode="json")["load_configuration"]
        == v5_plan["load_configuration"]
    )


def test_v6_prepared_scope_has_fresh_trials_and_reproducible_renders() -> None:
    envelope = EffectivenessPlanEnvelope.model_validate_json(
        PLAN_PATH.read_text(encoding="utf-8")
    )
    scope = _json(SCOPE_PATH)
    assert scope["plan_id"] == envelope.plan.plan_id
    assert scope["plan_sha256"] == envelope.plan_sha256
    assert (
        scope["plan_envelope_file_sha256"]
        == hashlib.sha256(PLAN_PATH.read_bytes()).hexdigest()
    )
    assert scope["status"] == "prepared_unapproved"
    assert scope["approval_artifacts_created"] is False
    assert scope["kubernetes_evidence_collected"] is False
    assert scope["experiments_started"] is False

    trials = scope["trials"]
    assert isinstance(trials, list)
    assert len(trials) == 4
    assert [trial["order"] for trial in trials] == [1, 2, 3, 4]
    assert [trial["role"] for trial in trials] == [
        "baseline",
        "baseline",
        "candidate",
        "candidate",
    ]
    trial_ids = [trial["trial_id"] for trial in trials]
    assert len(trial_ids) == len(set(trial_ids))
    assert all(
        "m14v6" in trial_id and "m14v5" not in trial_id for trial_id in trial_ids
    )

    for trial in trials:
        rendered = load_job_resource(
            trial["experiment_id"],
            envelope.plan.load_configuration,
            "kri-workload:schema12-timeout-20261109",
        )
        assert rendered["metadata"]["name"] == trial["job_name"]
        assert canonical_digest(rendered) == trial["job_spec_sha256"]

    gates = scope["approval_gates"]
    assert isinstance(gates, list)
    assert [gate["gate"] for gate in gates] == ["G1", "G2", "G3"]
    assert all(gate["approval_required"] is True for gate in gates)


def test_v6_g1_capture_is_plan_bound_pending_g2_and_fail_closed() -> None:
    envelope = EffectivenessPlanEnvelope.model_validate_json(
        PLAN_PATH.read_text(encoding="utf-8")
    )
    approval = EffectivenessApproval.model_validate_json(
        APPROVAL_PATH.read_text(encoding="utf-8")
    )
    capture = _json(RESTART_CAPTURE_PATH)
    evidence = _json(G1_EVIDENCE_PATH)

    assert approval.approved is True
    assert approval.plan_id == envelope.plan.plan_id
    assert approval.plan_sha256 == envelope.plan_sha256
    assert "G1 only" in approval.scope
    assert (
        capture["g1_approval_file_sha256"]
        == hashlib.sha256(APPROVAL_PATH.read_bytes()).hexdigest()
    )
    assert capture["status"] == "awaiting_g2_approval"
    assert capture["plan_sha256"] == evidence["plan_sha256"] == approval.plan_sha256

    pods = capture["pods"]
    assert isinstance(pods, list)
    assert len(pods) == 2
    assert all(pod["ready"] is True and pod["restart_count"] == 0 for pod in pods)
    assert evidence["status"] == "g1_complete_g2_required"
    blockers = evidence["mandatory_blockers"]
    assert isinstance(blockers, list)
    assert [blocker["code"] for blocker in blockers] == [
        "required_metric_missing",
        "restart_snapshot_not_approved",
    ]


def test_v6_g2_initialization_and_live_gate_are_exact_and_reproducible() -> None:
    envelope = EffectivenessPlanEnvelope.model_validate_json(
        PLAN_PATH.read_text(encoding="utf-8")
    )
    approval = EffectivenessApproval.model_validate_json(
        APPROVAL_PATH.read_text(encoding="utf-8")
    )
    initialization = _json(G2_INITIALIZATION_PATH)
    evidence = M14ExecutionGateEvidence.model_validate_json(
        G2_GATE_EVIDENCE_PATH.read_text(encoding="utf-8")
    )
    retained = M14ExecutionGateDecision.model_validate_json(
        G2_GATE_DECISION_PATH.read_text(encoding="utf-8")
    )

    assert (
        initialization["restart_snapshot_sha256"]
        == hashlib.sha256(RESTART_SNAPSHOT_PATH.read_bytes()).hexdigest()
    )
    requests = initialization["requests"]
    assert isinstance(requests, list)
    assert len(requests) == 2
    assert all(
        request["attempt_count"] == 1
        and request["prometheus_request_count"] == 1
        and request["prometheus_error_count"] == 1
        for request in requests
    )

    replayed = evaluate_execution_gate(envelope, approval, evidence)
    assert replayed == retained
    assert retained.decision is GateDecision.PASS
    assert retained.issues == ()
    assert retained.evidence_sha256 == canonical_digest(evidence)


def test_v6_g3_checkpoint_binds_evidence_trials_and_no_execution() -> None:
    scope = _json(SCOPE_PATH)
    checkpoint = _json(G3_CHECKPOINT_PATH)
    assert checkpoint["status"] == "awaiting_g3_approval"
    assert checkpoint["plan_sha256"] == scope["plan_sha256"]
    assert (
        checkpoint["execution_scope_file_sha256"]
        == hashlib.sha256(SCOPE_PATH.read_bytes()).hexdigest()
    )
    assert checkpoint["approval_artifact_created"] is False
    assert checkpoint["experiments_started"] is False
    assert checkpoint["kubernetes_mutations_performed"] is False

    evidence_paths = {
        "g1_approval_file_sha256": APPROVAL_PATH,
        "g1_baseline_evidence_file_sha256": G1_EVIDENCE_PATH,
        "restart_capture_file_sha256": RESTART_CAPTURE_PATH,
        "approved_restart_snapshot_file_sha256": RESTART_SNAPSHOT_PATH,
        "g2_initialization_record_file_sha256": G2_INITIALIZATION_PATH,
        "g2_live_evidence_file_sha256": G2_GATE_EVIDENCE_PATH,
        "g2_pass_decision_file_sha256": G2_GATE_DECISION_PATH,
    }
    bound = checkpoint["plan_bound_evidence"]
    assert isinstance(bound, dict)
    for field, path in evidence_paths.items():
        assert bound[field] == hashlib.sha256(path.read_bytes()).hexdigest()

    trials = checkpoint["trials"]
    scoped_trials = scope["trials"]
    assert isinstance(trials, list)
    assert isinstance(scoped_trials, list)
    assert all(
        trial["trial_id"] == scoped["trial_id"]
        and trial["job_spec_sha256"] == scoped["job_spec_sha256"]
        for trial, scoped in zip(trials, scoped_trials, strict=True)
    )
    stabilization = checkpoint["rollout_stabilization"]
    assert isinstance(stabilization, dict)
    assert stabilization["gate_schema"] == "1.2"
    assert stabilization["minimum_seconds"] == 60
    assert stabilization["may_overlap_measurement"] is False

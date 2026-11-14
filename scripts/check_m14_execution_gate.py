"""Evaluate and persist one read-only M14 pre-trial execution gate."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from kri.contracts import EffectivenessApproval, EffectivenessPlanEnvelope
from kri.m14_execution import (
    GateDecision,
    M14ExecutionGateEvidence,
    evaluate_execution_gate,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Write an immutable decision and return nonzero when execution must stop."""

    arguments = _parser().parse_args(argv)
    plan = EffectivenessPlanEnvelope.model_validate_json(
        arguments.plan.read_text(encoding="utf-8")
    )
    approval = EffectivenessApproval.model_validate_json(
        arguments.approval.read_text(encoding="utf-8")
    )
    evidence = M14ExecutionGateEvidence.model_validate_json(
        arguments.evidence.read_text(encoding="utf-8")
    )
    decision = evaluate_execution_gate(plan, approval, evidence)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with arguments.output.open("x", encoding="utf-8") as output:
            output.write(decision.model_dump_json(indent=2) + "\n")
    except FileExistsError as error:
        raise FileExistsError(
            f"gate decision already exists: {arguments.output}"
        ) from error
    return 0 if decision.decision is GateDecision.PASS else 2


if __name__ == "__main__":  # pragma: no cover - exercised through main
    raise SystemExit(main())

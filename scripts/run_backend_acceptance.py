"""Run the offline-only M17 backend acceptance harness."""

from __future__ import annotations

import argparse
from pathlib import Path

from kri.acceptance import AcceptanceReportStore
from kri.acceptance_harness import OfflineAcceptanceHarness
from kri.contracts import AcceptanceCheckResult, AcceptanceDecision


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("--report-id", required=True)
    value.add_argument("--project-root", type=Path, default=Path.cwd())
    value.add_argument(
        "--manifest",
        type=Path,
        default=Path("evaluation/m17-backend-compatibility-v1-1.json"),
    )
    value.add_argument("--state-root", type=Path, default=Path(".kri-state/acceptance"))
    return value


def main() -> int:
    args = parser().parse_args()
    project_root = args.project_root.resolve()
    manifest = args.manifest
    if not manifest.is_absolute():
        manifest = project_root / manifest
    state_root = args.state_root
    if not state_root.is_absolute():
        state_root = project_root / state_root
    harness = OfflineAcceptanceHarness(
        project_root=project_root,
        manifest_path=manifest,
        report_store=AcceptanceReportStore(state_root / "reports"),
        evidence_root=state_root / "evidence",
    )
    result = harness.run(args.report_id)
    print(result.report_path)
    print(result.report.decision.value)
    for check in result.report.checks:
        if check.mandatory and check.result is not AcceptanceCheckResult.PASSED:
            print(f"mandatory:{check.check_id}:{check.result.value}:{check.details}")
    if result.report.cleanup_status.value != "verified":
        print(f"mandatory:cleanup:{result.report.cleanup_status.value}")
    return 0 if result.report.decision is AcceptanceDecision.ACCEPTED else 1


if __name__ == "__main__":
    raise SystemExit(main())

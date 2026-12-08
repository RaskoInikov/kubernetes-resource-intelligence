#!/usr/bin/env python3
"""Execute the exact approval-gated M17 FastEmbed A1 acquisition."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kri.model_acquisition_a1 import (
    FastEmbedA1Error,
    FastEmbedA1Runner,
    HuggingFaceA1Backend,
)

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the exact approval-gated M17 FastEmbed A1 acquisition."
    )
    parser.add_argument("--approval", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        envelope = FastEmbedA1Runner(ROOT, HuggingFaceA1Backend(ROOT)).run(
            arguments.approval
        )
    except FastEmbedA1Error as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "a1_id": envelope.evidence.a1_id,
                "status": envelope.evidence.status.value,
                "commit": envelope.evidence.execution.commit,
                "evidence_sha256": envelope.evidence_sha256,
            },
            sort_keys=True,
        )
    )
    return 0 if envelope.evidence.status.value == "passed" else 1


if __name__ == "__main__":  # pragma: no cover - subprocess entry point
    raise SystemExit(main())

#!/usr/bin/env python3
"""Execute the exact approval-gated M17 FastEmbed R1 metadata operation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kri.model_acquisition import (
    FastEmbedR1Error,
    FastEmbedR1Runner,
    HuggingFaceR1MetadataBackend,
)

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the exact approval-gated M17 FastEmbed R1 metadata resolution."
    )
    parser.add_argument("--approval", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        envelope = FastEmbedR1Runner(ROOT, HuggingFaceR1MetadataBackend()).run(
            arguments.approval
        )
    except FastEmbedR1Error as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "r1_id": envelope.evidence.r1_id,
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

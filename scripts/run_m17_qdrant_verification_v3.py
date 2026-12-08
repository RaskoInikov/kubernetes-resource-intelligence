#!/usr/bin/env python3
"""Execute one separately approved verification-only M17 Q1 V3 gate."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kri.qdrant_reconstruction import QdrantReconstructionError
from scripts.qdrant_verification_v3_core import live_runner


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        result = live_runner(root).run(args.approval)
    except QdrantReconstructionError as error:
        print(json.dumps({"status": "stopped", "reason": str(error)}))
        return 1
    print(
        json.dumps(
            {
                "q1_id": result.evidence.q1_id,
                "status": result.evidence.status,
                "evidence_sha256": result.evidence_sha256,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

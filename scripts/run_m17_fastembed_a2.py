#!/usr/bin/env python3
"""Execute exactly one approved M17 FastEmbed A2 cache admission."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kri.model_acquisition_a2 import FastEmbedA2Error, FastEmbedA2Runner


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        result = FastEmbedA2Runner(root).run(args.approval)
    except FastEmbedA2Error as error:
        print(json.dumps({"status": "stopped", "reason": str(error)}))
        return 1
    print(
        json.dumps(
            {
                "a2_id": result.evidence.a2_id,
                "status": result.evidence.status,
                "evidence_sha256": result.evidence_sha256,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

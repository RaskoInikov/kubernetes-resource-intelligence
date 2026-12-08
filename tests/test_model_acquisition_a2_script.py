"""Offline CLI tests for the M17 A2 runner."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from kri.model_acquisition_a2 import FastEmbedA2Error

SCRIPT = Path(__file__).parents[1] / "scripts/run_m17_fastembed_a2.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("a2_script", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Runner:
    value: Any = None

    def __init__(self, _root: Path) -> None:
        pass

    def run(self, _approval: Path) -> Any:
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


def test_a2_cli_pass_and_stop(monkeypatch: Any, capsys: Any) -> None:
    script = load_script()
    result = type("Envelope", (), {})()
    result.evidence_sha256 = "a" * 64
    result.evidence = type("Evidence", (), {"a2_id": "a2", "status": "passed"})()
    Runner.value = result
    monkeypatch.setattr(script, "FastEmbedA2Runner", Runner)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--approval", "approval.json"])
    assert script.main() == 0
    assert '"status": "passed"' in capsys.readouterr().out
    Runner.value = FastEmbedA2Error("stop")
    assert script.main() == 1
    assert '"status": "stopped"' in capsys.readouterr().out

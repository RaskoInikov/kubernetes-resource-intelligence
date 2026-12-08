"""Offline direct-CLI regressions for M17 A1 V2."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import scripts.run_m17_fastembed_a1_v2 as script
from kri.model_acquisition_a1_v2 import FastEmbedA1V2Error

ROOT = Path(__file__).resolve().parents[1]


class Runner:
    value: object

    def __init__(self, root: Path, backend: object) -> None:
        assert root == ROOT
        assert backend == "backend"

    def run(self, approval: Path) -> object:
        assert approval == Path("approval.json")
        if isinstance(self.value, BaseException):
            raise self.value
        return self.value


def envelope(status: str) -> object:
    return SimpleNamespace(
        evidence=SimpleNamespace(
            a1_id="m17-fastembed-a1-20261126-v2",
            status=SimpleNamespace(value=status),
            execution=SimpleNamespace(
                commit="d13954661f83248295ba75c1ed411eef3b7b936e"
            ),
        ),
        evidence_sha256="a" * 64,
    )


@pytest.mark.parametrize(("status", "code"), [("passed", 0), ("stopped", 1)])
def test_main_reports_result(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    status: str,
    code: int,
) -> None:
    Runner.value = envelope(status)
    monkeypatch.setattr(script, "FastEmbedA1V2Runner", Runner)
    monkeypatch.setattr(script, "HuggingFaceA1V2Backend", lambda root: "backend")
    assert script.main(["--approval", "approval.json"]) == code
    assert json.loads(capsys.readouterr().out)["status"] == status


def test_main_reports_redacted_stop(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Runner.value = FastEmbedA1V2Error("approval invalid")
    monkeypatch.setattr(script, "FastEmbedA1V2Runner", Runner)
    monkeypatch.setattr(script, "HuggingFaceA1V2Backend", lambda root: "backend")
    assert script.main(["--approval", "approval.json"]) == 1
    assert capsys.readouterr().err == "STOP: approval invalid\n"


def test_direct_script_bootstrap_and_help_are_offline() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "scripts/run_m17_fastembed_a1_v2.py",
            "--help",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0
    assert "--approval" in result.stdout

"""Offline direct-script regression for the M17 FastEmbed A1 runner."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/run_m17_fastembed_a1.py"


def test_direct_script_bootstrap_is_fail_closed_without_approval(
    tmp_path: Path,
) -> None:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    help_result = subprocess.run(
        [str(ROOT / ".venv/bin/python"), str(SCRIPT), "--help"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_result.returncode == 0
    assert "--approval APPROVAL" in help_result.stdout
    assert "ModuleNotFoundError" not in help_result.stderr

    failed = subprocess.run(
        [
            str(ROOT / ".venv/bin/python"),
            str(SCRIPT),
            "--approval",
            str(tmp_path / "absent.json"),
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert failed.returncode == 1
    assert failed.stderr == "STOP: invalid A1 approval\n"
    assert "ModuleNotFoundError" not in failed.stderr

    import_check = subprocess.run(
        [
            str(ROOT / ".venv/bin/python"),
            "-c",
            (
                "import sys; import kri.model_acquisition_a1; "
                "assert 'fastembed' not in sys.modules; "
                "assert 'onnxruntime' not in sys.modules"
            ),
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert import_check.returncode == 0, import_check.stderr

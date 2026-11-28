"""Fidelity regression: the live gate reproduces the B32 Q4 replay.

Runs the real committed artifacts (results/analysis/twin_signal_20261127)
through the real gate path, so a change to the gate, the features, or the
saved analysis that silently breaks deployment equivalence fails CI.
$0, offline, no network.
"""
import subprocess
import sys
from pathlib import Path


def test_live_gate_matches_q4_replay():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "gate_fidelity.py")],
        capture_output=True, text=True, cwd=root, timeout=600)
    assert result.returncode == 0, (
        "gate fidelity failed:\n"
        f"stdout: {result.stdout}\nstderr: {result.stderr}")
    assert "FIDELITY: PASS" in result.stdout

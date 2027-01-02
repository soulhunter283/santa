"""Rewrite optimization via subprocess isolation.

Runs relink + relink2 + target-guided passes (native_py/) in a child
process under a timeout, mirroring the notebook's rewrite_one.py. The
child can hang or crash safely; the caller keeps its best valid program.
Only strictly shorter *validated* candidates are accepted upstream
(candidate_ranker.accept_if_shorter).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

SRC_ROOT = str(Path(__file__).resolve().parents[1])


def _worker_env():
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC_ROOT + os.pathsep + env.get("PYTHONPATH", "")
    return env


def run_rewrite(puzzle, prog, timeout=8.0):
    """Return rewritten candidate program, or None on failure/timeout."""
    try:
        r = subprocess.run([sys.executable, "-m", "santa_solver.rewrite_worker"],
                           input=json.dumps([puzzle, prog]), text=True,
                           capture_output=True, timeout=timeout, env=_worker_env())
    except (subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return None


def run_dp(puzzle, timeout=15.0):
    """Run the DP constructor in a subprocess; return program or None."""
    try:
        r = subprocess.run([sys.executable, "-m", "santa_solver.dp_worker"],
                           input=json.dumps(puzzle), text=True,
                           capture_output=True, timeout=timeout, env=_worker_env())
    except (subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return None

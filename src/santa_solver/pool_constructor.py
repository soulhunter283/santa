"""Wrapper for the C++ poolc planted-pool constructor (native/poolc.cpp).

poolc grows a pool of values from the starting values, repeatedly adding
the one-op value that brings the most uncovered targets within one
operation (best-helper), falling back to a split encoder
x = q*B +/- r. It constructs programs purely from the puzzle — no
portfolio needed. Multiple configs/seeds are run by the solver and the
shortest valid result kept (candidate_ranker).

Binary management: compiled on demand into a build directory
(default <repo>/build/native, override with SANTA_NATIVE_DIR).
"""
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

NATIVE_DIR = Path(__file__).resolve().parent / "native"


@dataclass
class PoolcParams:
    runs: int = 16
    maxms: float = 6000.0
    W: float = 0.6
    JIT: float = 0.5
    PSKIP: float = 0.3
    W2: float = 0.0
    EA: float = 0.6
    EB: float = 5.3
    HUB: float = 0.0

    def argv(self, seed):
        return [str(self.runs), str(seed), str(self.maxms), str(self.W),
                str(self.JIT), str(self.PSKIP), str(self.W2), str(self.EA),
                str(self.EB), str(self.HUB)]

    @property
    def timeout(self):
        return self.maxms / 1000.0 + 10.0


# Notebook presets (cell 22): TEST uses maxms=1800, full run maxms=6000;
# both pass W=0.6 JIT=0.5 positionally (PSKIP/W2/EA/EB/HUB stay at poolc
# defaults 0.3/0/0.6/5.3/0).
NOTEBOOK_TEST = PoolcParams(maxms=1800.0)
NOTEBOOK_FULL = PoolcParams(maxms=6000.0)
# Sweep variant with the two-helper lookahead (W2) and collision hubs on.
SWEEP_W2HUB = PoolcParams(maxms=6000.0, W2=1.0, HUB=1.0)


def _build_dir():
    d = Path(os.environ.get("SANTA_NATIVE_DIR", Path(__file__).resolve().parents[2] / "build" / "native"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _compile(src, dst):
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return dst
    cxx = shutil.which("g++") or shutil.which("c++") or shutil.which("clang++")
    if not cxx:
        raise RuntimeError("no C++ compiler found (need g++/c++/clang++) to build poolc")
    for flags in (["-std=c++17", "-O3", "-march=native"], ["-std=c++17", "-O3"]):
        r = subprocess.run([cxx, *flags, str(src), "-o", str(dst)],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return dst
    raise RuntimeError(f"compiling {src} failed:\n{r.stderr[-2000:]}")


def poolc_binary():
    return _compile(NATIVE_DIR / "poolc.cpp", _build_dir() / "poolc")


def lns_binary():
    return _compile(NATIVE_DIR / "lns.cpp", _build_dir() / "lns")


def encode_puzzle_line(pid, puzzle):
    return " ".join(map(str, [pid, puzzle["limit"], len(puzzle["start"]),
                              len(puzzle["targets"])] + list(puzzle["start"]) +
                             list(puzzle["targets"]))) + "\n"


def run_poolc(pid, puzzle, params=NOTEBOOK_FULL, seed=1, binary=None, timeout=None):
    """Run poolc on one puzzle (dict format). Returns program or None."""
    binary = str(binary or poolc_binary())
    try:
        r = subprocess.run([binary, *params.argv(seed)],
                           input=encode_puzzle_line(pid, puzzle),
                           text=True, capture_output=True,
                           timeout=timeout or params.timeout)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])["program"]
    except Exception:
        return None

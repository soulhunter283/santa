"""Wrapper for the C++ large-neighbourhood search (native/lns.cpp).

The LNS engine takes a valid program (value DAG) and searches for shorter
equivalent programs. It may emit nothing (no improvement found, or its
internal register emit fails — observed on some practice puzzles); the
caller keeps the previous best in that case. Encoding follows the
notebook's lns_driver.py exactly.
"""
import subprocess

from .pool_constructor import lns_binary


def encode(pid, puzzle, prog):
    s = ["P", pid, str(len(puzzle["start"]))] + [str(x) for x in puzzle["start"]]
    s += [str(len(puzzle["targets"]))] + [str(x) for x in puzzle["targets"]]
    s += [str(puzzle["limit"]), str(puzzle["regs"]), str(len(prog))]
    lines = [" ".join(s)] + ["%s %d %d %d" % tuple(x) for x in prog]
    return "\n".join(lines) + "\n"


def parse_output(text):
    res = {}
    lines = text.split("\n")
    k = 0
    while k < len(lines):
        ln = lines[k].split()
        if ln and ln[0] == "R":
            pid, n = ln[1], int(ln[3])
            prog = []
            for t in range(n):
                op, i, j, d = lines[k + 1 + t].split()
                prog.append([op, int(i), int(j), int(d)])
            res[pid] = prog
            k += n + 1
        else:
            k += 1
    return res


def run_lns(pid, puzzle, prog, seconds=6.0, deep=1, eq=0.3, seed=1, timeout=None):
    """Run LNS on one program. Returns candidate program or None."""
    try:
        binary = str(lns_binary())
    except Exception:
        return None
    cmd = [binary, "--time", str(seconds), "--deep", str(deep),
           "--eq", str(eq), "--seed", str(seed)]
    try:
        r = subprocess.run(cmd, input=encode(pid, puzzle, prog), text=True,
                           capture_output=True, timeout=timeout or (seconds + 10.0))
    except (subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0:
        return None
    return parse_output(r.stdout).get(pid)

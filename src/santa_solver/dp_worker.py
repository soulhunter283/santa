"""Subprocess worker for the DP constructor.

Reads one puzzle dict as JSON on stdin, writes the constructed program
(JSON) or null on stdout. Run by dp_constructor's caller (solver) under a
timeout so a pathological puzzle cannot hang or OOM the main process.
"""
import json
import sys

from .dp_constructor import solve


def main():
    puzzle = json.load(sys.stdin)
    try:
        prog = solve(puzzle)
    except Exception:
        prog = None
    sys.stdout.write(json.dumps(prog, separators=(",", ":")))


if __name__ == "__main__":
    main()

"""Subprocess worker for rewrites. stdin: [puzzle_dict, program] JSON.
stdout: rewritten program JSON (best effort; caller validates).

Applies the notebook's rewrite_one sequence — relink.improve ->
relink2.improve2 -> target_guided.improve_target_guided — each guarded:
a failing pass (relink2 can raise TypeError on some DAGs) leaves the
program unchanged instead of losing it.
"""
import json
import sys


def main():
    puzzle, prog = json.load(sys.stdin)
    from santa_solver.native_py.relink import improve
    from santa_solver.native_py.relink2 import improve2
    from santa_solver.native_py.target_guided import improve_target_guided
    for fn in (improve, improve2, improve_target_guided):
        try:
            cand = fn(puzzle, prog)
        except Exception:
            continue
        if isinstance(cand, list) and len(cand) <= len(prog):
            prog = cand
    sys.stdout.write(json.dumps(prog, separators=(",", ":")))


if __name__ == "__main__":
    main()

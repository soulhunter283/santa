#!/usr/bin/env python3
"""Deterministic replay validator + scorer for Santa 2026 (Elf Calculator).

Rules (competition Data/Evaluation pages, also notebook cell 6):
  - 48 registers (or puzzle['regs']); starting values occupy registers 0..k-1.
  - Instruction: [op, i, j, d] with op in + - * /; i, j read before d writes.
  - Subtraction must be positive; division exact; every produced value a
    positive integer <= value_limit; sources must be defined.
  - Every target must appear in some register at some point (a target that is
    a starting value is already covered).
  - At most 4096 instructions; JSON cell at most 131072 UTF-8 bytes.

This module is the *only* correctness gate: optimizers propose, the
validator disposes. `load_puzzles` returns plain dicts (the notebook's
format) for compatibility with the vendored rewrite components.
"""
import csv
import json
import os
import sys

csv.field_size_limit(10 ** 9)
MAX_INSTRUCTIONS = 4096
MAX_CELL_BYTES = 131072


def load_puzzles(path="puzzles.csv"):
    """Load a puzzles CSV into {id: dict(start, targets, limit, regs, ...)}.

    Works for both scored (id, starting_values, targets, value_limit,
    registers) and practice (+ family, design_tier, lower_bound) schemas.
    """
    out = {}
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            out[r["id"]] = dict(
                start=json.loads(r["starting_values"]),
                targets=json.loads(r["targets"]),
                limit=int(r["value_limit"]),
                regs=int(r["registers"]),
                family=r.get("family"),
                tier=r.get("design_tier"),
                lower_bound=int(r["lower_bound"]) if r.get("lower_bound") else None,
            )
    return out


def cell_ok(prog):
    """True if the JSON encoding of prog fits the 128 KiB cell limit."""
    return len(json.dumps(prog, separators=(",", ":")).encode("utf-8")) <= MAX_CELL_BYTES


def check_program(p, prog):
    """Replay prog on puzzle dict p. Return (ok, message).

    p needs keys: start, targets, limit, regs.
    """
    if not isinstance(prog, list):
        return False, "program is not a list"
    if len(prog) > MAX_INSTRUCTIONS:
        return False, "too many instructions"
    R = [None] * p["regs"]
    for k, v in enumerate(p["start"]):
        R[k] = v
    need = set(p["targets"]) - set(p["start"])
    lim = p["limit"]
    for n, ins in enumerate(prog):
        if not (isinstance(ins, list) and len(ins) == 4):
            return False, f"bad instr {n}"
        op, i, j, d = ins
        if op not in ("+", "-", "*", "/"):
            return False, f"bad op {n}"
        for x in (i, j, d):
            if type(x) is not int or not (0 <= x < p["regs"]):
                return False, f"bad reg {n}"
        a, b = R[i], R[j]
        if a is None or b is None:
            return False, f"undefined source at {n}"
        if op == "+":
            v = a + b
        elif op == "-":
            if a <= b:
                return False, f"nonpositive sub at {n}"
            v = a - b
        elif op == "*":
            v = a * b
        else:
            if a % b:
                return False, f"inexact div at {n}"
            v = a // b
        if v <= 0 or v > lim:
            return False, f"value out of range at {n}"
        R[d] = v
        need.discard(v)
    if need:
        return False, f"{len(need)} targets missing"
    return True, "ok"


def validate_program(p, prog):
    """Full validation: replay + cell-size limit. (ok, message)."""
    ok, msg = check_program(p, prog)
    if ok and not cell_ok(prog):
        return False, "program cell exceeds 131072 bytes"
    return ok, msg


def puzzle_dict(puzzle):
    """Convert a puzzle_loader.Puzzle to the plain-dict validator format."""
    return dict(
        start=list(puzzle.start),
        targets=list(puzzle.targets),
        limit=puzzle.limit,
        regs=puzzle.regs,
        family=puzzle.family,
        tier=puzzle.tier,
        lower_bound=puzzle.lower_bound,
    )


def score_submission(submission_path, puzzles_path):
    """Score a submission CSV against a puzzles CSV.

    Returns dict(score, invalid, rows, missing, bad_rows). `score` is the
    total instruction count over rows present (even invalid ones, mirroring
    the notebook validator); `invalid` counts invalid/duplicate/unknown
    rows plus missing puzzles. A legitimate submission has invalid == 0.
    """
    P = load_puzzles(puzzles_path)
    with open(submission_path, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows or rows[0] != ["id", "program"]:
        raise ValueError("header must be exactly id,program")
    seen = set()
    total = 0
    bad = []
    for rid, cell in rows[1:]:
        if rid in seen or rid not in P:
            bad.append((rid, "duplicate or unknown id"))
            continue
        seen.add(rid)
        try:
            prog = json.loads(cell)
        except Exception as exc:
            bad.append((rid, f"bad JSON: {exc}"))
            continue
        total += len(prog) if isinstance(prog, list) else 0
        ok, msg = validate_program(P[rid], prog)
        if not ok:
            bad.append((rid, msg))
    missing = sorted(set(P) - seen)
    return dict(score=total, invalid=len(bad) + len(missing), rows=len(seen),
                missing=missing, bad_rows=bad)


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    sub = argv[1]
    pz = argv[argv.index("--puzzles") + 1] if "--puzzles" in argv else os.environ.get("SANTA_PUZZLES", "puzzles.csv")
    result = score_submission(sub, pz)
    for rid, msg in result["bad_rows"]:
        print("INVALID", rid, msg)
    if result["missing"]:
        print("MISSING", len(result["missing"]), result["missing"][:5])
    print(f'score {result["score"]}  invalid {result["invalid"]}  rows {result["rows"]}')
    return 1 if result["invalid"] else 0


if __name__ == "__main__":
    sys.exit(main())

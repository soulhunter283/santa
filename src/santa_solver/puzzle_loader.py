"""Puzzle loading for scored and practice schemas.

Scored:   id, starting_values, targets, value_limit, registers
Practice: id, starting_values, targets, value_limit, registers,
          family, design_tier, lower_bound

Loading is by explicit ID (dict keyed by id, file order preserved).
No assumption is made that two datasets share IDs — that assumption was
the notebook's practice-mode bug.
"""
import csv
import json
from dataclasses import dataclass, field

csv.field_size_limit(10 ** 9)


@dataclass
class Puzzle:
    id: str
    start: list
    targets: list
    limit: int
    regs: int = 48
    family: str = None
    tier: str = None
    lower_bound: int = None

    @property
    def need(self):
        """Number of distinct targets not already in the starting values.

        Each such target needs at least one instruction producing it, so
        `need` is a trivial lower bound on any valid program length
        (equal to lower_bound in practice_puzzles.csv — verified).
        """
        return len(set(self.targets) - set(self.start))

    def as_dict(self):
        return dict(start=list(self.start), targets=list(self.targets),
                    limit=self.limit, regs=self.regs, family=self.family,
                    tier=self.tier, lower_bound=self.lower_bound)


def _parse_row(r, lineno):
    try:
        pid = r["id"]
        start = json.loads(r["starting_values"])
        targets = json.loads(r["targets"])
        limit = int(r["value_limit"])
        regs = int(r.get("registers") or 48)
    except Exception as exc:
        raise ValueError(f"line {lineno}: cannot parse puzzle row: {exc}") from exc
    if not pid or not isinstance(start, list) or not isinstance(targets, list):
        raise ValueError(f"line {lineno}: malformed puzzle {pid!r}")
    if not all(type(v) is int and v > 0 for v in start + targets):
        raise ValueError(f"line {lineno}: starting/target values must be positive ints ({pid})")
    if limit <= 0 or not (1 <= len(start) <= regs):
        raise ValueError(f"line {lineno}: bad limit/registers for {pid}")
    if any(v > limit for v in start + targets):
        raise ValueError(f"line {lineno}: value exceeds value_limit in {pid}")
    lb = r.get("lower_bound")
    return Puzzle(
        id=pid, start=start, targets=targets, limit=limit, regs=regs,
        family=r.get("family"), tier=r.get("design_tier"),
        lower_bound=int(lb) if lb else None,
    )


def load_puzzles(path):
    """Load a puzzles CSV -> {id: Puzzle} in file order."""
    out = {}
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        required = {"id", "starting_values", "targets", "value_limit"}
        missing_cols = required - set(reader.fieldnames or [])
        if missing_cols:
            raise ValueError(f"{path}: missing columns {sorted(missing_cols)}")
        for lineno, r in enumerate(reader, start=2):
            p = _parse_row(r, lineno)
            if p.id in out:
                raise ValueError(f"{path}: duplicate puzzle id {p.id!r} (line {lineno})")
            out[p.id] = p
    return out


def load_one(path, pid):
    """Load a single puzzle by ID; KeyError if absent."""
    puzzles = load_puzzles(path)
    if pid not in puzzles:
        raise KeyError(f"puzzle {pid!r} not found in {path} "
                       f"(available: {sorted(puzzles)[:5]}... total {len(puzzles)})")
    return puzzles[pid]

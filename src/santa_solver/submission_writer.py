"""Official submission output: CSV with exactly two columns id,program."""
import csv
import json
from pathlib import Path

csv.field_size_limit(10 ** 9)


def write_submission(path, puzzle_order, programs):
    """Write programs ({id: program}) for puzzle_order (list of ids).

    Raises ValueError unless programs covers exactly puzzle_order —
    a competition submission must contain every scored ID exactly once.
    """
    order = list(puzzle_order)
    missing = [pid for pid in order if pid not in programs]
    extra = sorted(set(programs) - set(order))
    if missing or extra:
        raise ValueError(f"program set does not match puzzle IDs: "
                         f"missing={missing[:5]} extra={extra[:5]}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["id", "program"])
        for pid in order:
            w.writerow([pid, json.dumps(programs[pid], separators=(",", ":"))])
    return path


def read_submission(path):
    """Read an id,program CSV -> {id: program}."""
    out = {}
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            out[row["id"]] = json.loads(row["program"])
    return out

"""Optional precomputed program portfolio, matched strictly by puzzle ID.

A portfolio is a set of programs keyed by puzzle ID. It is *optional*:
puzzles without a matching portfolio entry fall back to from-scratch
construction, and portfolio entries for unknown IDs are reported and
ignored (never matched by row position — the notebook's practice bug).

Formats: .json / .json.gz ({id: program} or {"programs": {id: program}}),
.csv / .csv.gz (id,program). The scored portfolio shipped in
data/portfolio/ was extracted from the embedded bank in
santa_and_its_elf.ipynb (see extract_embedded_from_notebook).
"""
import csv
import gzip
import json
import lzma
from dataclasses import dataclass

csv.field_size_limit(10 ** 9)


@dataclass
class PortfolioMatch:
    matched: dict          # id -> program, for puzzles present in portfolio
    missing: list          # puzzle ids with no portfolio entry (fallback)
    extra: list            # portfolio ids not in the puzzle set (ignored)


def _open_text(path):
    if str(path).endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def load_portfolio(path):
    """Load {id: program} from a .json(.gz) or .csv(.gz) portfolio file."""
    path = str(path)
    if path.endswith(".json") or path.endswith(".json.gz"):
        with _open_text(path) as fh:
            data = json.load(fh)
        programs = data["programs"] if isinstance(data, dict) and "programs" in data else data
        return {str(k): v for k, v in programs.items()}
    if path.endswith(".csv") or path.endswith(".csv.gz"):
        out = {}
        with _open_text(path) as fh:
            for row in csv.DictReader(fh):
                out[row["id"]] = json.loads(row["program"])
        return out
    raise ValueError(f"unsupported portfolio format: {path} (use .json/.json.gz/.csv/.csv.gz)")


def save_portfolio(programs, path):
    """Write {id: program} as JSON (gzip if path ends .gz)."""
    payload = json.dumps({"programs": programs}, separators=(",", ":"))
    if str(path).endswith(".gz"):
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            fh.write(payload)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(payload)


def match_portfolio(puzzles, portfolio):
    """Match portfolio entries to puzzles by explicit ID.

    puzzles: mapping id -> anything (only keys used). Returns
    PortfolioMatch; never assumes positional correspondence.
    """
    pset = set(puzzles.keys())
    bset = set(portfolio.keys())
    matched = {pid: portfolio[pid] for pid in puzzles.keys() if pid in portfolio}
    return PortfolioMatch(matched=matched,
                          missing=sorted(pset - bset),
                          extra=sorted(bset - pset))


def extract_embedded_from_notebook(notebook_path):
    """Extract the notebook's embedded scored portfolio {id: program}.

    Executes only the notebook cell defining EMBEDDED (the base64/lzma
    blob), in an isolated namespace. For scored puzzles only — practice
    IDs are not in this bank, which is exactly why portfolio use must be
    optional and ID-matched.
    """
    nb = json.load(open(notebook_path, encoding="utf-8"))
    for cell in nb["cells"]:
        if cell.get("cell_type") != "code":
            continue
        src = "".join(cell.get("source", []))
        if "EMBEDDED = json.loads(lzma.decompress" in src and "%%writefile" not in src:
            g = {"json": json, "lzma": lzma}
            exec(compile(src, "<embedded-portfolio-cell>", "exec"), g)
            programs = g["EMBEDDED"]["programs"]
            return {str(k): [list(ins) for ins in v] for k, v in programs.items()}
    raise ValueError(f"no embedded portfolio cell found in {notebook_path}")

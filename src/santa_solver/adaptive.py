"""Adaptive portfolio superoptimization layer.

Sits on top of the existing constructors/optimizers (no duplicate
functionality): it adds, per puzzle,
  - a CandidatePool that preserves the best-known valid program forever,
    deduplicates candidates by canonical program hash, and dominates
    (prunes) any candidate that is not strictly shorter than the incumbent;
  - an opportunity model re-scored from *measured* staged-experiment
    results (per-arm gain/seconds by overhead stratum), replacing the
    proxy prior v1;
  - an adaptive arm policy: cheap arms first for everyone, expensive arms
    only where measured expected gain-per-second justifies them, arms
    retired in a stratum after repeated measured zero-gain trials;
  - a checkpointed runner with a global time budget (resumable JSONL).

Safety contract (unchanged): every candidate is validated independently
with `validate_program`; an invalid or non-shorter candidate never
displaces the incumbent; candidates are only ever matched to their own
puzzle ID.
"""
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from .validator import validate_program


def program_hash(prog):
    """Canonical dedup key for a program (exact structural identity)."""
    return hashlib.sha256(
        json.dumps(prog, separators=(",", ":")).encode()).hexdigest()


@dataclass
class CandidateRecord:
    puzzle_id: str
    source: str
    program: list = None          # kept only while non-dominated
    valid: bool = False
    length: int = None
    runtime: float = 0.0
    config: dict = field(default_factory=dict)
    dominated: bool = False       # valid but not shorter than incumbent at arrival
    duplicate: bool = False       # exact hash already seen for this puzzle

    def to_json(self):
        return {k: v for k, v in self.__dict__.items() if k != "program"}


class CandidatePool:
    """Best-known-valid pool for one puzzle. The incumbent is never lost:
    it is replaced only by an independently validated strictly shorter
    candidate. Safe pruning only: exact-duplicate elimination and
    dominance by incumbent length. (Heuristic ordering lives in the
    policy, never in acceptance.)"""

    def __init__(self, puzzle_id, puzzle_dict, incumbent_prog=None, incumbent_source="incumbent"):
        self.puzzle_id = puzzle_id
        self.pd = puzzle_dict
        self.records = []
        self._hashes = set()
        self.best_prog = None
        self.best_source = None
        self.best_len = None
        if incumbent_prog is not None:
            ok, _ = validate_program(puzzle_dict, incumbent_prog)
            if not ok:
                raise ValueError(f"incumbent for {puzzle_id} does not validate")
            self.best_prog = incumbent_prog
            self.best_source = incumbent_source
            self.best_len = len(incumbent_prog)
            self._hashes.add(program_hash(incumbent_prog))
            self.records.append(CandidateRecord(
                puzzle_id, incumbent_source, incumbent_prog, True,
                len(incumbent_prog), 0.0, {}))

    def add(self, source, prog, runtime=0.0, config=None):
        """Validate and maybe promote a candidate. Returns its record."""
        rec = CandidateRecord(self.puzzle_id, source, None, False, None,
                              runtime, config or {})
        if prog is None:
            self.records.append(rec)
            return rec
        h = program_hash(prog)
        if h in self._hashes:
            rec.duplicate = True
            rec.valid = True
            rec.length = len(prog)
            self.records.append(rec)
            return rec
        self._hashes.add(h)
        ok, _ = validate_program(self.pd, prog)
        if not ok:
            self.records.append(rec)
            return rec
        rec.valid = True
        rec.length = len(prog)
        if self.best_len is None or len(prog) < self.best_len:
            rec.program = prog
            self.best_prog = prog
            self.best_source = source
            self.best_len = len(prog)
        else:
            rec.dominated = True   # valid, but cannot beat incumbent: prune program
        self.records.append(rec)
        return rec

    @property
    def gain_vs_initial(self):
        if not self.records or self.best_len is None:
            return 0
        return self.records[0].length - self.best_len


def overhead_stratum(row):
    """Coarse strata for pooling measured arm statistics."""
    oh = row.get("overhead", 0)
    if oh <= 10: return "tiny_overhead"
    if oh <= 60: return "low"
    if oh <= 140: return "mid"
    return "high"


def fit_arm_stats(results):
    """results: iterable of stage-result dicts with per-arm {gain, secs}.
    Returns {(stratum, arm): {n, wins, gain, seconds, gain_per_sec}}."""
    stats = {}
    for r in results:
        st = r.get("stratum") or overhead_stratum(r)
        for arm, a in (r.get("arms") or {}).items():
            s = stats.setdefault((st, arm), dict(n=0, wins=0, gain=0, seconds=0.0))
            s["n"] += 1
            g = a.get("gain", 0)
            if g > 0: s["wins"] += 1
            s["gain"] += g
            s["seconds"] += a.get("seconds", 0.0)
    for s in stats.values():
        s["gain_per_sec"] = s["gain"] / s["seconds"] if s["seconds"] > 0 else 0.0
        s["win_rate"] = s["wins"] / s["n"] if s["n"] else 0.0
    return stats


# Arm catalogue: name -> (kind, rough cost class). Execution lives in
# run_arm below, reusing the existing wrappers.
ARM_COST_CLASS = {
    "rewrite_default": "cheap",
    "tg5": "cheap",
    "lns6_s1": "medium",
    "lns10_eq08_s3": "medium",
    "poolc_nb_s1": "expensive",
    "poolc_w2hub_s2": "expensive",
    "poolc_nb_s7": "expensive",
    "dp": "expensive",
}


def decide_arms(row, arm_stats, min_trials_to_retire=20):
    """Adaptive policy (prioritization only; acceptance stays exact).

    - Near-floor puzzles (overhead <= 2 and no dup/dead waste): implicit
      cheap arm only is still run by the runner's sweep; here we return
      just the cheap arms.
    - If dup+dead > 0: rewrite first (trivially reducible waste).
    - An arm is retired within a stratum once it has >= min_trials
      measured trials with zero wins (measured saturation, not a guess).
    - Otherwise order arms by measured gain_per_sec in the stratum,
      cheap arms first as tie-break / prior when no data exists.
    """
    st = overhead_stratum(row)
    if row.get("dup_extra", 0) + row.get("dead", 0) > 0:
        first = ["rewrite_default"]
    else:
        first = []
    arms = []
    scored = []
    for arm, cost in ARM_COST_CLASS.items():
        s = arm_stats.get((st, arm))
        if s and s["n"] >= min_trials_to_retire and s["wins"] == 0:
            continue  # measured-saturated in this stratum
        gps = s["gain_per_sec"] if s else 0.0
        prior = {"cheap": 2, "medium": 1, "expensive": 0}[cost]
        scored.append((-gps, -prior, arm))
    scored.sort()
    arms = first + [a for _, _, a in scored if a not in first]
    if row.get("overhead", 0) <= 2 and not row.get("dup_extra", 0) and not row.get("dead", 0):
        arms = [a for a in arms if ARM_COST_CLASS[a] == "cheap"]
    return arms


def run_arm(name, pid, pd, incumbent):
    """Execute one existing arm from the incumbent branch; return program."""
    from .pool_constructor import run_poolc, NOTEBOOK_FULL, SWEEP_W2HUB
    from .lns_optimizer import run_lns
    from .rewrite_optimizer import run_rewrite, run_dp
    if name == "rewrite_default":
        return run_rewrite(pd, incumbent, timeout=8.0)
    if name == "tg5":
        from .native_py.target_guided import improve_target_guided
        return improve_target_guided(pd, incumbent, max_seconds=5.0)
    if name == "lns6_s1":
        return run_lns(pid, pd, incumbent, seconds=6.0, deep=1, seed=1, timeout=16)
    if name == "lns10_eq08_s3":
        return run_lns(pid, pd, incumbent, seconds=10.0, deep=1, eq=0.8, seed=3, timeout=20)
    if name == "poolc_nb_s1":
        return run_poolc(pid, pd, NOTEBOOK_FULL, seed=1)
    if name == "poolc_w2hub_s2":
        return run_poolc(pid, pd, SWEEP_W2HUB, seed=2)
    if name == "poolc_nb_s7":
        return run_poolc(pid, pd, NOTEBOOK_FULL, seed=7)
    if name == "dp":
        return run_dp(pd, timeout=20.0)
    raise ValueError(f"unknown arm {name}")


def run_adaptive(ids, puzzles, portfolio, intelligence, arm_stats,
                 ledger_path=None, workers=2, budget_seconds=None,
                 fresh=False, stop_on_saturation=True):
    """Run the adaptive policy over `ids` (puzzle ids into `puzzles`).

    puzzles: {id: Puzzle}; portfolio: {id: program} incumbents (optional;
    puzzles without a portfolio incumbent start from scratch candidates).
    intelligence: {id: row} from puzzle_intelligence.json (policy input).
    Writes/appends a JSONL ledger of per-puzzle outcomes; resumable.
    Returns {id: CandidatePool} for completed puzzles.
    """
    done = {}
    lp = Path(ledger_path) if ledger_path else None
    if lp and not fresh and lp.exists():
        for line in lp.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                done[r["id"]] = r
    todo = [pid for pid in ids if pid not in done]
    t_start = time.time()
    pools = {}

    def work(pid):
        puz = puzzles[pid]; pd = puz.as_dict()
        inc = portfolio.get(pid) if portfolio else None
        pool = CandidatePool(pid, pd, inc, "portfolio") if inc is not None \
            else CandidatePool(pid, pd)
        row = intelligence.get(pid, {})
        for arm in decide_arms(row, arm_stats):
            if budget_seconds is not None and time.time() - t_start > budget_seconds:
                break
            t0 = time.time()
            try:
                cand = run_arm(arm, pid, pd, pool.best_prog if pool.best_prog is not None else inc_or_none(pool))
            except Exception:
                cand = None
            pool.add(arm, cand, runtime=time.time() - t0, config={"arm": arm})
        return pid, pool

    def inc_or_none(pool):
        return pool.best_prog

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(work, pid): pid for pid in todo}
        for fut in as_completed(futs):
            pid, pool = fut.result()
            pools[pid] = pool
            rec = {"id": pid, "best_len": pool.best_len, "best_source": pool.best_source,
                   "initial_len": pool.records[0].length if pool.records else None,
                   "gain": pool.gain_vs_initial,
                   "arms": {r.source: {"len": r.length, "valid": r.valid,
                                       "seconds": round(r.runtime, 2)}
                            for r in pool.records[1:]},
                   "stratum": overhead_stratum(intelligence.get(pid, {}))}
            if lp:
                with open(lp, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
            print(pid, "best", pool.best_len, pool.best_source, "gain", rec["gain"], flush=True)
    return pools

"""Solver orchestration shared by all modes (practice / scored / single).

Pipeline per puzzle (best-valid-only at every step):
  1. candidates: optional portfolio program (ID-matched upstream) +
     poolc with several configs/seeds + DP constructor (subprocess)
  2. rank candidates with the validator -> shortest valid program
  3. rewrite passes (subprocess, timeout) -> accept iff valid & shorter
  4. LNS (subprocess binary) -> accept iff valid & shorter

Per-puzzle stage lengths are recorded so benchmarks can separate
constructor / rewrite / LNS contributions on identical puzzles.
Dataset solving is parallel (threads over subprocesses), checkpointed
to JSONL (resumable), and never fabricates a program: puzzles with no
valid candidate are reported as failed with program=None.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from .candidate_ranker import rank_candidates, accept_if_shorter
from .lns_optimizer import run_lns
from .pool_constructor import PoolcParams, NOTEBOOK_FULL, SWEEP_W2HUB, run_poolc
from .rewrite_optimizer import run_rewrite, run_dp
from .validator import validate_program


@dataclass
class SolverConfig:
    workers: int = 2
    # (name, PoolcParams, seed) triples, run from scratch per puzzle
    poolc_candidates: tuple = (
        ("poolc_notebook", NOTEBOOK_FULL, 1),
        ("poolc_w2hub", SWEEP_W2HUB, 2),
        ("poolc_notebook_s7", NOTEBOOK_FULL, 7),
    )
    use_dp: bool = True
    dp_timeout: float = 15.0
    rewrite_timeout: float = 8.0     # 0 disables rewrite stage
    lns_seconds: float = 6.0         # 0 disables LNS stage
    lns_deep: int = 1
    lns_eq: float = 0.3
    lns_seed: int = 1

    @classmethod
    def quick(cls):
        """Single poolc candidate, no DP/rewrite/LNS (fast smoke runs)."""
        return cls(poolc_candidates=(("poolc_notebook", NOTEBOOK_FULL, 1),),
                   use_dp=False, rewrite_timeout=0, lns_seconds=0)


@dataclass
class PuzzleResult:
    id: str
    program: list = None
    best_source: str = None
    stage_lengths: dict = field(default_factory=dict)   # stage -> len|None
    stage_seconds: dict = field(default_factory=dict)
    seconds: float = 0.0
    valid: bool = False

    def to_json(self):
        return dict(id=self.id, program=self.program, best_source=self.best_source,
                    valid=self.valid, stage_lengths=self.stage_lengths,
                    stage_seconds=self.stage_seconds, seconds=round(self.seconds, 3))

    @classmethod
    def from_json(cls, d):
        r = cls(id=d["id"], program=d.get("program"), best_source=d.get("best_source"),
                stage_lengths=d.get("stage_lengths") or {},
                stage_seconds=d.get("stage_seconds") or {},
                seconds=d.get("seconds", 0.0), valid=bool(d.get("valid")))
        return r


def solve_puzzle(puzzle, config=None, portfolio_prog=None):
    """Solve one Puzzle (puzzle_loader.Puzzle). Returns PuzzleResult."""
    cfg = config or SolverConfig()
    pd = puzzle.as_dict()
    t0 = time.time()
    stage_lengths = {}
    stage_seconds = {}

    candidates = {}
    if portfolio_prog is not None:
        candidates["portfolio"] = portfolio_prog
    for name, params, seed in cfg.poolc_candidates:
        ts = time.time()
        candidates[name] = run_poolc(puzzle.id, pd, params, seed=seed)
        stage_seconds[name] = round(time.time() - ts, 3)
    if cfg.use_dp:
        ts = time.time()
        candidates["dp"] = run_dp(pd, timeout=cfg.dp_timeout)
        stage_seconds["dp"] = round(time.time() - ts, 3)

    best_name, best, lengths = rank_candidates(pd, candidates)
    stage_lengths.update(lengths)
    result = PuzzleResult(id=puzzle.id, stage_lengths=stage_lengths,
                          stage_seconds=stage_seconds)
    if best is None:
        result.seconds = time.time() - t0
        return result
    result.best_source = best_name
    stage_lengths["initial"] = len(best)

    if cfg.rewrite_timeout and cfg.rewrite_timeout > 0:
        ts = time.time()
        cand = run_rewrite(pd, best, timeout=cfg.rewrite_timeout)
        new_best = accept_if_shorter(pd, best, cand)
        if new_best is not best and new_best is not None and len(new_best) < len(best):
            best = new_best
            result.best_source = "rewrite"
        stage_seconds["rewrite"] = round(time.time() - ts, 3)
        stage_lengths["rewrite"] = len(best)

    if cfg.lns_seconds and cfg.lns_seconds > 0:
        ts = time.time()
        cand = run_lns(puzzle.id, pd, best, seconds=cfg.lns_seconds,
                       deep=cfg.lns_deep, eq=cfg.lns_eq, seed=cfg.lns_seed)
        new_best = accept_if_shorter(pd, best, cand)
        if new_best is not best and new_best is not None and len(new_best) < len(best):
            best = new_best
            result.best_source = "lns"
        stage_seconds["lns"] = round(time.time() - ts, 3)
        stage_lengths["lns"] = len(best)

    ok, _ = validate_program(pd, best)
    result.program = best if ok else None
    result.valid = ok
    result.stage_lengths = stage_lengths
    result.stage_seconds = stage_seconds
    if not ok:
        result.best_source = None
    result.seconds = time.time() - t0
    return result


def solve_dataset(puzzles, config=None, portfolio=None, checkpoint_path=None,
                  progress=None):
    """Solve {id: Puzzle}; portfolio: optional {id: program} ID-matched.

    Resumes from checkpoint_path (JSONL of PuzzleResult.to_json) if present.
    Returns {id: PuzzleResult} for every puzzle (failed ones included,
    with program=None — never silently skipped).
    """
    cfg = config or SolverConfig()
    results = {}
    ckpt = Path(checkpoint_path) if checkpoint_path else None
    if ckpt and ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                results[d["id"]] = PuzzleResult.from_json(d)
    todo = [pid for pid in puzzles if pid not in results]
    if progress:
        progress(f"solving {len(todo)} puzzles ({len(results)} resumed), "
                 f"workers={cfg.workers}")
    fh = open(ckpt, "a", encoding="utf-8") if ckpt else None
    try:
        with ThreadPoolExecutor(max_workers=cfg.workers) as ex:
            futs = {}
            for pid in todo:
                pprog = portfolio.get(pid) if portfolio else None
                futs[ex.submit(solve_puzzle, puzzles[pid], cfg, pprog)] = pid
            done_n = 0
            for fut in as_completed(futs):
                pid = futs[fut]
                res = fut.result()
                results[pid] = res
                done_n += 1
                if fh:
                    fh.write(json.dumps(res.to_json()) + "\n")
                    fh.flush()
                if progress and (done_n % 20 == 0 or done_n == len(todo)):
                    passed = sum(1 for r in results.values() if r.valid)
                    progress(f"  {done_n}/{len(todo)} done, valid so far {passed}")
    finally:
        if fh:
            fh.close()
    return results

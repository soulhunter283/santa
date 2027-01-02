"""Santa 2026 — Elf Calculator solver.

Modules:
  puzzle_loader      puzzle CSV schemas (scored + practice) -> Puzzle objects
  validator          deterministic replay validator/scorer (competition rules)
  portfolio_manager  optional precomputed programs, matched strictly by ID
  pool_constructor   C++ poolc planted-pool constructor (from scratch)
  dp_constructor     Python exact-cost DP constructor (factor/residual search)
  factor_search      Pollard-Rho factorization + divisor enumeration
  residual_search    reverse one-op relations over the value pool
  dag                value-DAG builder + program emission (register allocation)
  register_manager   Belady register allocation with rematerialization
  rewrite_optimizer  relink / relink2 / target-guided rewrites (subprocess-safe)
  lns_optimizer      C++ large-neighbourhood search wrapper
  candidate_ranker   validate every candidate, keep the shortest valid one
  solver             orchestration: candidates -> rewrite -> LNS (best-only)
  submission_writer  official id,program CSV output

Vendored native components (from santa_and_its_elf.ipynb, preserved):
  native/poolc.cpp, native/lns.cpp, native_py/{relink,relink2,target_guided}.py
"""

__version__ = "1.0.0"

# Lazy re-exports (PEP 562): avoids importing submodules at package import
# time, so `python -m santa_solver.validator ...` runs cleanly.
_LAZY = {
    "Puzzle": "puzzle_loader",
    "load_puzzles": "puzzle_loader",
    "load_one": "puzzle_loader",
    "check_program": "validator",
    "validate_program": "validator",
    "score_submission": "validator",
}


def __getattr__(name):
    if name in _LAZY:
        import importlib

        module = importlib.import_module(f".{_LAZY[name]}", __name__)
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(list(globals()) + list(_LAZY))


__all__ = [
    "Puzzle", "load_puzzles", "load_one",
    "check_program", "validate_program", "score_submission",
    "__version__",
]

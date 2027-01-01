"""Candidate ranking: validate everything, keep the shortest valid program.

The safety contract for the whole solver:
  preserve the best-known valid program -> generate candidates ->
  validate each independently -> accept only strictly shorter valid ones.
An invalid or missing candidate never displaces a valid program.
"""
from .validator import validate_program


def rank_candidates(puzzle_dict, candidates):
    """candidates: {name: program|None}.

    Returns (best_name, best_program, lengths) where lengths maps every
    candidate name to its instruction count or None if missing/invalid.
    best_* are None when no candidate is valid.
    """
    lengths = {}
    best_name, best_prog = None, None
    for name, prog in candidates.items():
        if prog is None:
            lengths[name] = None
            continue
        ok, _ = validate_program(puzzle_dict, prog)
        if not ok:
            lengths[name] = None
            continue
        lengths[name] = len(prog)
        if best_prog is None or len(prog) < len(best_prog):
            best_name, best_prog = name, prog
    return best_name, best_prog, lengths


def accept_if_shorter(puzzle_dict, best_prog, candidate):
    """Return candidate if valid and strictly shorter than best_prog.

    best_prog may be None (then any valid candidate is accepted).
    """
    if candidate is None:
        return best_prog
    ok, _ = validate_program(puzzle_dict, candidate)
    if not ok:
        return best_prog
    if best_prog is None or len(candidate) < len(best_prog):
        return candidate
    return best_prog

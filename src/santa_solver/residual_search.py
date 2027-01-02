"""Residual relations over the value pool.

For a target v and a pool value k, the values u with v = u op k (or
v = k op u) are the *residuals*: if u is one operation away from the pool
(u in F1), v is two operations away. `helper_hits` counts, for every such
u in F1, how many live targets it would bring within one operation —
the greedy helper signal poolc.cpp calls bestHelper.
"""


def reverse_candidates(v, k):
    """Yield (u, op, u_first): v == (u op k) if u_first else v == (k op u).

    Multiplication/addition are commutative; only one orientation is
    yielded for them. Callers must bounds-check u (<= limit) themselves.
    """
    if v > k:
        yield (v - k, "+", True)
    yield (v + k, "-", True)          # u - k = v
    if k > v:
        yield (k - v, "-", False)     # k - u = v
    if k >= 2 and v % k == 0:
        yield (v // k, "*", True)
    yield (v * k, "/", True)          # u / k = v (caller bounds-checks)
    if v >= 2 and k % v == 0:
        yield (k // v, "/", False)    # k / u = v


def f1_step(builder, u):
    """Plan step (op, a_val, b_val, u) producing F1 value u."""
    op, ia, ib = builder.F1[u]
    return (op, builder.nodes[ia][3], builder.nodes[ib][3], u)


def helper_hits(builder, live_targets):
    """Map F1 value u -> set of live targets one op away via a pool value."""
    hits = {}
    for t in live_targets:
        for k in list(builder.idx.keys()):
            for u, op, uf in reverse_candidates(t, k):
                if u in builder.F1 and u != t:
                    hits.setdefault(u, set()).add(t)
    return hits

"""Value-DAG builder and register program emission.

A DAG node is (op, ia, ib, value); starting values are nodes with op None.
The builder also maintains F1: every value producible in one operation
over existing nodes (value -> (op, ia, ib), first producer wins) — the
same frontier poolc.cpp maintains in C++.

emit() schedules kept nodes (ancestors of first target producers) with a
DFS post-order, then allocates registers with BeladyAllocator,
rematerializing evicted values when needed. Emitted length may therefore
exceed node count; the validator is the final arbiter.
"""
import sys

from .register_manager import BeladyAllocator

F1_CAP = 250_000


def apply_op(op, a, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b if a > b else None
    if op == "*":
        return a * b
    if op == "/":
        return a // b if b and a % b == 0 else None
    raise ValueError(f"bad op {op!r}")


class DagBuilder:
    def __init__(self, start, limit, regs=48):
        self.limit = limit
        self.regs = regs
        self.nodes = []      # (op, ia, ib, val)
        self.idx = {}        # val -> first node index
        self.F1 = {}         # val -> (op, ia, ib), one op over existing nodes
        for v in start:
            self._add(None, -1, -1, v)

    def _add(self, op, ia, ib, v):
        idx = len(self.nodes)
        self.nodes.append((op, ia, ib, v))
        if v not in self.idx:
            self.idx[v] = idx
        if len(self.F1) > F1_CAP:
            return idx
        lim = self.limit
        for j in range(idx):
            x = self.nodes[j][3]
            cand = (
                ("+", idx, j, v + x),
                ("*", idx, j, v * x if v <= lim // max(1, x) else -1),
                ("-", idx, j, v - x),
                ("-", j, idx, x - v),
                ("/", idx, j, v // x if x >= 2 and v % x == 0 else -1),
                ("/", j, idx, x // v if v >= 2 and x % v == 0 else -1),
            )
            for o, ia2, ib2, r in cand:
                if 2 <= r <= lim and r not in self.idx and r not in self.F1:
                    self.F1[r] = (o, ia2, ib2)
        for o, r in (("+", 2 * v), ("*", v * v if v <= lim // v else -1)):
            if 2 <= r <= lim and r not in self.idx and r not in self.F1:
                self.F1[r] = (o, idx, idx)
        return idx

    def add_step(self, op, a_val, b_val):
        """Add node for op(a_val, b_val) (values must already exist)."""
        r = apply_op(op, a_val, b_val)
        if r is None or not (1 <= r <= self.limit):
            raise ValueError(f"illegal step {op}({a_val},{b_val}) -> {r}")
        if r in self.idx:
            return self.idx[r]
        return self._add(op, self.idx[a_val], self.idx[b_val], r)

    def add_node(self, op, ia, ib):
        """Add node from operand node indices; returns new/existing index."""
        v = apply_op(op, self.nodes[ia][3], self.nodes[ib][3])
        if v is None or not (1 <= v <= self.limit):
            raise ValueError(f"illegal node {op}({ia},{ib}) -> {v}")
        if v in self.idx:
            return self.idx[v]
        return self._add(op, ia, ib, v)

    @property
    def values(self):
        return list(self.idx.keys())


def emit(builder, targets, start, regs=48):
    """Emit a register program for the DAG, or None if allocation fails.

    Mirrors poolc.cpp emit(): prune to ancestors of first producers, DFS
    schedule (each kept node emitted just before its first kept user in
    node order), Belady allocation with rematerialization.
    """
    N = builder.nodes
    n = len(N)
    ns = len(start)
    first = {}
    for t in targets:
        if t in builder.idx and t not in first:
            first[t] = builder.idx[t]
    order = []
    done = [False] * n
    for i in range(ns):
        done[i] = True
    for f in sorted(set(first.values())):
        stk = [f]
        while stk:
            x = stk[-1]
            if done[x]:
                stk.pop()
                continue
            op, a, b, v = N[x]
            if a < 0:
                done[x] = True
                stk.pop()
                continue
            if not done[a] or not done[b]:
                if not done[b]:
                    stk.append(b)
                if not done[a]:
                    stk.append(a)
                continue
            done[x] = True
            order.append(x)
            stk.pop()
    uses = [[] for _ in range(n)]
    for pos, x in enumerate(order):
        op, a, b, v = N[x]
        uses[a].append(pos)
        if b != a:
            uses[b].append(pos)
    alloc = BeladyAllocator(regs, n, ns, uses)
    prog = []
    guard = [0]
    sys.setrecursionlimit(max(100000, sys.getrecursionlimit()))

    def ensure(x, prot):
        if alloc.reg_of(x) >= 0:
            return alloc.reg_of(x)
        guard[0] += 1
        if x < ns or guard[0] > 200000:
            return -1
        op, a, b, v = N[x]
        if ensure(a, prot) < 0:
            return -1
        prot.append(a)
        if ensure(b, prot) < 0:
            return -1
        prot.append(b)
        d = alloc.alloc(prot)
        prot.pop()
        prot.pop()
        if d < 0:
            return -1
        prog.append([op, alloc.reg_of(a), alloc.reg_of(b), d])
        alloc.occupy(x, d)
        return d

    for pos, x in enumerate(order):
        op, a, b, v = N[x]
        alloc.set_cur(pos)
        prot = []
        if ensure(a, prot) < 0:
            return None
        prot.append(a)
        if ensure(b, prot) < 0:
            return None
        prot.append(b)
        ra, rb = alloc.reg_of(a), alloc.reg_of(b)
        alloc.set_cur(pos + 1)
        d = alloc.alloc([])
        if d < 0:
            return None
        prog.append([op, ra, rb, d])
        alloc.occupy(x, d)
    return prog

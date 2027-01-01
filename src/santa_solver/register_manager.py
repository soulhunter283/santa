"""Belady register allocation with rematerialization support.

Ports the allocator logic from poolc.cpp's emit(): registers holding values
whose next use is farthest in the future are evicted first; values with no
future use are evicted immediately. Starting registers are pinned.
Evicted values needed later are rematerialized by the DAG emitter
(dag.emit), which re-executes their (shared) sub-DAG — each recomputation
costs instructions, so allocation quality directly affects program size.
"""
INF_USE = 10 ** 9


class BeladyAllocator:
    def __init__(self, regs, n_nodes, n_starts, uses):
        self.regs = regs
        self.n_starts = n_starts
        self.uses = uses                      # node -> sorted [positions]
        self.reg = [-1] * n_nodes             # node -> register or -1
        self.holder = [-1] * regs             # register -> node or -1
        self.up = [0] * n_nodes               # next-use pointer per node
        self.cur = 0
        for i in range(n_starts):
            self.reg[i] = i
            self.holder[i] = i

    def set_cur(self, pos):
        self.cur = pos

    def reg_of(self, node):
        return self.reg[node]

    def occupy(self, node, r):
        self.reg[node] = r
        self.holder[r] = node

    def next_use(self, x):
        u = self.uses[x]
        i = self.up[x]
        while i < len(u) and u[i] < self.cur:
            i += 1
        self.up[x] = i
        return u[i] if i < len(u) else INF_USE

    def alloc(self, prot):
        """Return a free register, evicting the Belady choice if needed.

        Nodes in `prot` (protected operands) and pinned starts are never
        evicted. Returns -1 if every register is protected/pinned.
        """
        best_r, best_nu = -1, -1
        for r in range(self.regs):
            h = self.holder[r]
            if h < 0:
                return r
            if h < self.n_starts or h in prot:
                continue
            nu = self.next_use(h)
            if nu >= INF_USE:
                self.reg[h] = -1
                self.holder[r] = -1
                return r
            if nu > best_nu:
                best_nu, best_r = nu, r
        if best_r >= 0:
            # clear the evicted holder (poolc.cpp parity; forgetting this
            # leaves a stale alias and corrupts later operand registers)
            self.reg[self.holder[best_r]] = -1
            self.holder[best_r] = -1
        return best_r

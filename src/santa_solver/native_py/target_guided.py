"""Target-guided local optimizer for Santa / Elf Calculator.

It rewrites expensive target-producing parts of an already valid value DAG.
All arithmetic is exact, candidate costs include helper construction, and the
final emitted program is checked by the independent validator.

Search layers:
- A dynamic-programming table stores one-operation constructions by value.
- Reverse target expansion checks short paths from an existing value to a target.
- Factor meet-in-the-middle joins two cheap factor constructions.
- A bounded target-biased beam keeps promising helper values for residual search.
- The original notebook still supplies the broader pool constructor and global LNS.

This is a bounded hybrid, not an exhaustive BFS/A* proof of global optimality.
"""
from __future__ import annotations

import math
import time
try:
    from santa_solver.native_py.relink import Prog, apply
    from santa_solver.native_py.relink2 import dominator_private
    from santa_solver.validator import check_program
except ImportError:
    from relink import Prog, apply
    from relink2 import dominator_private
    from validate import check_program


def _one_step_table(values, limit):
    """Map each one-operation result to one legal way to build it."""
    vals = sorted(set(v for v in values if isinstance(v, int) and 0 < v <= limit))
    have = set(vals)
    one = {}
    n = len(vals)
    for i in range(n):
        a = vals[i]
        for j in range(i, n):
            b = vals[j]
            candidates = (('+', a, b), ('*', a, b))
            for op, x, y in candidates:
                value = apply(op, x, y)
                if value is not None and 0 < value <= limit and value not in have and value not in one:
                    one[value] = (op, x, y)
            if b > a:
                value = b - a
                if value not in have and value not in one:
                    one[value] = ('-', b, a)
            if a and b % a == 0:
                value = b // a
                if value > 0 and value not in have and value not in one:
                    one[value] = ('/', b, a)
    return one


def _select_base_values(available, start_values, target, limit, pool_size):
    """Keep a compact, target-relevant subset of earlier DAG values."""
    items = list(available.items())  # value -> node index
    chosen = []
    seen = set()

    def add_ranked(candidates, key, count=None):
        ordered = sorted(candidates, key=key)
        added = 0
        for value, _ in ordered:
            if value in seen:
                continue
            chosen.append(value)
            seen.add(value)
            added += 1
            if len(chosen) >= pool_size or (count is not None and added >= count):
                break

    # Original inputs are always retained: they are often the cheapest factors.
    add_ranked([(v, available[v]) for v in start_values if v in available], lambda item: item[1])

    # Exact factors and useful overshoot/division bases.
    factor_values = [(v, k) for v, k in items if v > 1 and (target % v == 0 or v % target == 0)]
    add_ranked(factor_values, lambda item: (abs(math.log2(item[0]) - math.log2(max(2, target)) / 2), -item[0]), 24)

    # Values close to the target are useful for residual and overshoot plans.
    near_values = [(v, k) for v, k in items if v != target]
    add_ranked(near_values, lambda item: (abs(item[0] - target), -item[0]), 24)

    # Large intermediate values often act as efficient multiplication hubs.
    add_ranked(items, lambda item: (-item[0], item[0]), 24)

    # Fill remaining slots with a balanced magnitude spread.
    remaining = [(v, k) for v, k in items if v not in seen]
    add_ranked(remaining, lambda item: (abs(math.log2(max(1, item[0])) - math.log2(max(2, target))), -item[0]))
    return {v: available[v] for v in chosen}


def _normalise_plan(raw_steps, base_values, limit):
    """Remove already available/repeated results and verify dependency order."""
    made = set(base_values)
    result = []
    for op, a, b in raw_steps:
        if a not in made or b not in made:
            return None
        value = apply(op, a, b)
        if value is None or not (0 < value <= limit):
            return None
        if value not in made:
            result.append((op, a, b, value))
            made.add(value)
    return result


def _target_plan(target, base_values, limit, max_steps=3, all_available=None):
    """Find a cheap target expression using factors, multipliers and residuals."""
    bases = sorted(base_values)
    already = set(base_values if all_available is None else all_available)
    if target in already:
        return []
    one = {v: step for v, step in _one_step_table(bases, limit).items() if v not in already}
    best = None

    def offer(raw):
        nonlocal best
        plan = _normalise_plan(raw, already, limit)
        if plan is None or len(plan) > max_steps:
            return
        if not plan or plan[-1][3] != target:
            return
        # Stable tie-break: fewer steps, then smaller helper values.
        key = (len(plan), sum(max(1, step[3]).bit_length() for step in plan))
        if best is None or key < best[0]:
            best = (key, plan)

    # 1) Direct construction and target = (one-step helper) op (base value).
    if target in one:
        op, a, b = one[target]
        offer([(op, a, b)])

    for x in bases:
        if x <= 0:
            continue
        candidates = [
            ('+', target - x, 'helper_first'),  # h + x = target
            ('-', target + x, 'helper_first'),  # h - x = target
            ('-', x - target, 'base_first'),    # x - h = target
        ]
        if target % x == 0:
            candidates.append(('*', target // x, 'helper_first'))
        candidates.append(('/', target * x, 'helper_first'))  # h / x = target
        if x % target == 0:
            candidates.append(('/', x // target, 'base_first'))  # x / h = target
        for op, helper, orientation in candidates:
            if helper in one and helper > 0:
                h_op, h_a, h_b = one[helper]
                final = (op, helper, x) if orientation == 'helper_first' else (op, x, helper)
                offer([(h_op, h_a, h_b), final])

    # 2) Factor-guided: target = factor_a * factor_b. Each factor may be
    #    already available or constructible in one operation.
    divisors = [v for v in one if v > 1 and target % v == 0]
    divisors.sort(key=lambda v: (abs(math.log2(v) - math.log2(target) / 2), v))
    for a in divisors[:160]:
        b = target // a
        if b in already:
            op, x, y = one[a]
            offer([(op, x, y), ('*', a, b)])
        elif b in one and a <= b:
            op1, x1, y1 = one[a]
            op2, x2, y2 = one[b]
            offer([(op1, x1, y1), (op2, x2, y2), ('*', a, b)])

    # 3) Residual search, including deliberate overshoot:
    #    target = (a*b) + r OR (a*b) - r.
    #    Multiplication operands are drawn from current values; residuals may
    #    be reused or built in one operation. Total cost includes all pieces.
    for i, a in enumerate(bases):
        for b in bases[i:]:
            product = a * b
            if product <= 0 or product > limit or product == target:
                continue
            residual = abs(target - product)
            if residual <= 0:
                continue
            if residual in already:
                residual_steps = []
            elif residual in one:
                rop, ra, rb = one[residual]
                residual_steps = [(rop, ra, rb)]
            else:
                continue

            if product in already:
                product_steps = []
            else:
                product_steps = [('*', a, b)]

            final_op = '+' if product < target else '-'
            offer(product_steps + residual_steps + [(final_op, product, residual)])
            if best is not None and best[0][0] == 1:
                return best[1]

    # 4) One-step factor times a current value, with residual correction.
    #    This is a small beam of mathematically relevant one-step helpers.
    f1 = sorted(one, key=lambda v: (
        0 if target % v == 0 else 1,
        abs(math.log2(max(1, v)) - math.log2(max(2, target)) / 2),
        abs(target - v),
    ))[:96]
    for a in bases:
        for b in f1[:48]:
            product = a * b
            if product <= 0 or product > limit or product == target:
                continue
            residual = abs(target - product)
            if residual not in already:
                continue
            op, x, y = one[b]
            final_op = '+' if product < target else '-'
            offer([(op, x, y), ('*', a, b), (final_op, product, residual)])

    return None if best is None else best[1]


def _apply_rewrite(G, node_index, private_nodes, plan):
    """Insert a new plan before a target and redirect its dependants."""
    N = G.nodes
    target_value = N[node_index][3]
    pos0 = N[node_index][4]
    new_nodes = list(N)
    value_to_node = {}
    for x in range(node_index):
        if x not in private_nodes:
            value_to_node.setdefault(N[x][3], x)

    previous_pos = max((N[x][4] for x in range(len(N)) if N[x][4] < pos0), default=-2.0)
    gap = (pos0 - previous_pos) / (len(plan) + 2)
    pos = previous_pos
    for op, a_value, b_value, result in plan:
        if result in value_to_node:
            continue
        if a_value not in value_to_node or b_value not in value_to_node:
            return False
        a_node = value_to_node[a_value]
        b_node = value_to_node[b_value]
        pos += gap
        new_nodes.append((op, a_node, b_node, result, pos))
        value_to_node[result] = len(new_nodes) - 1

    new_target_node = value_to_node.get(target_value)
    if new_target_node is None:
        return False

    # Redirect all later uses of the old target producer to the replacement.
    redirected = []
    for op, a, b, value, old_pos in new_nodes:
        if op is None:
            redirected.append((op, a, b, value, old_pos))
        else:
            redirected.append((op, new_target_node if a == node_index else a,
                               new_target_node if b == node_index else b, value, old_pos))
    redirected[node_index] = ('ORPH', 0, 0, -1, 1e18)
    G.nodes = redirected
    G.cleanup()
    return True


def improve_target_guided(p, prog, max_seconds=0.35, max_targets=18, maxiter=8, pool_size=64):
    """Improve a valid tape by target-guided DAG rewrites; return a valid tape."""
    started = time.monotonic()
    try:
        G = Prog(p, prog)
    except Exception:
        return prog

    original_size = len(prog)
    for _ in range(maxiter):
        if time.monotonic() - started >= max_seconds:
            break
        N = G.nodes
        private = dominator_private(G)
        candidates = []
        for target, k in G.tfirst.items():
            if k >= len(N) or N[k][0] is None:
                continue
            owned = private.get(k, set())
            private_cost = len(owned)
            if private_cost < 2:
                continue
            candidates.append((private_cost, target, k, owned))
        candidates.sort(key=lambda item: (-item[0], -item[1]))

        best_rewrite = None
        for private_cost, target, k, owned in candidates[:max_targets]:
            if time.monotonic() - started >= max_seconds:
                break
            available = {}
            for x in range(k):
                if x not in owned:
                    available.setdefault(N[x][3], x)
            if not available:
                continue
            base_nodes = _select_base_values(available, p['start'], target, p['limit'], pool_size)
            base_values = set(base_nodes)
            plan = _target_plan(target, base_values, p['limit'],
                                max_steps=min(4, private_cost - 1),
                                all_available=set(available))
            if plan is None or len(plan) >= private_cost:
                continue
            gain = private_cost - len(plan)
            key = (gain, -len(plan), target)
            if best_rewrite is None or key > best_rewrite[0]:
                best_rewrite = (key, k, owned, plan)

        if best_rewrite is None:
            break
        _, k, owned, plan = best_rewrite
        if not _apply_rewrite(G, k, owned, plan):
            break
        candidate = G.emit()
        if candidate is None:
            break
        ok, _ = check_program(p, candidate)
        if not ok or len(candidate) >= original_size:
            break
        original_size = len(candidate)

    candidate = G.emit()
    if candidate is None:
        return prog
    ok, _ = check_program(p, candidate)
    return candidate if ok and len(candidate) < len(prog) else prog

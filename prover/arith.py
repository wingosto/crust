"""Proves facts about whole numbers: prove() is only true when a sum of known facts gives the answer. What is not proved counts as unknown."""
import os
from fractions import Fraction as Q
from itertools import combinations_with_replacement
from math import gcd, lcm

BOUNDS, DEF, STATS = {}, {}, {"proofs": 0, "asked": 0, "steps": 0}
_n = 0
class P:                                # a polynomial with whole numbers as variables
    __slots__ = ("t", "h", "s", "r")
    def __init__(self, t): self.t = {k: v for k, v in t.items() if v}; self.h = self.s = self.r = None
    def __add__(self, o):
        t = dict(self.t)
        for k, v in p(o).t.items(): t[k] = t.get(k, 0) + v
        return P(t)
    __radd__ = __add__
    def __mul__(self, o):
        t = {}
        for a, x in self.t.items():
            for b, y in p(o).t.items():
                k = tuple(sorted(a + b)); t[k] = t.get(k, 0) + x * y
        return P(t)
    __rmul__ = __mul__
    def __neg__(self): return self * -1
    def __sub__(self, o): return self + -p(o)
    def __rsub__(self, o): return p(o) - self
    def key(self): return tuple(sorted(self.t.items()))
    def __eq__(self, o): return isinstance(o, P) and self.t == o.t
    def __hash__(self):
        if self.h is None: self.h = hash(frozenset(self.t.items()))
        return self.h
    def const(self): return self.t.get((), 0) if not any(self.t.keys() - {()}) else None
    def syms(self):
        if self.s is None: self.s = frozenset(s for k in self.t for s in k)
        return self.s
    def __repr__(self):
        return " + ".join("*".join([str(v)] * (v != 1 or not k) + list(k)) for k, v in sorted(self.t.items())) or "0"
def p(x): return x if isinstance(x, P) else P({(): x})
def sym(name, lo=0, hi=None):
    BOUNDS.setdefault(name, (lo, hi)); return P({(name,): 1})
def fresh(what, lo=0, hi=None):
    global _n
    _n += 1
    return sym(f"{what}#{_n}", lo, hi)
def interval(a, facts=()):
    """The least and the most it can be, from what each symbol can be. facts: those like c - n * x >= 0 are used as well."""
    tops = {}
    for f in facts:
        k = [k for k in f.t if k]
        if len(k) == 1 and len(k[0]) == 1 and f.t[k[0]] < 0:
            top = f.t.get((), 0) // -f.t[k[0]]
            tops[k[0][0]] = min(top, tops.get(k[0][0], top))
    lo = hi = 0
    for k, v in a.t.items():
        l = h = 1
        for s in k:
            a1, b1 = BOUNDS[s]
            if s in tops: b1 = tops[s] if b1 is None else min(b1, tops[s])
            if a1 is None or a1 < 0 or l is None or l < 0:      # signs: the corners (no end known: nothing is known)
                if None in (a1, b1, l, h): l = h = None; break
                c = [x * y for x in (l, h) for y in (a1, b1)]; l, h = min(c), max(c); continue
            l *= a1; h = None if h is None or b1 is None else h * b1
        l, h = (None if l is None else l * v, None if h is None else h * v) if v > 0 else (None if h is None else h * v, None if l is None else l * v)
        lo = None if lo is None or l is None else lo + l
        hi = None if hi is None or h is None else hi + h
    return lo, hi
def factors(rows):
    """x >= 0 with sum x[i] * rows[i] == -1, or None. Rows with a term that nothing can cancel are left out first."""
    keep = list(range(len(rows)))
    while True:
        sign = {}
        for i in keep:
            for k, v in rows[i].t.items():
                if k: sign[k] = sign.get(k, 0) | (1 if v > 0 else 2)
        left = [i for i in keep if all(not k or sign[k] == 3 for k in rows[i].t)]
        if len(left) == len(keep): break
        keep = left
    if not any(rows[i].t.get((), 0) < 0 for i in keep): return None
    x = simplex([rows[i] for i in keep])
    if x is None: return None
    r = [Q(0)] * len(rows)
    for i, v in zip(keep, x): r[i] = v
    return r
def simplex(rows):
    keys = sorted({k for r in rows for k in r.t if k})
    n = len(rows)
    # whole numbers: each line may be scaled by anything above 0
    A = [{j: r.t[k] for j, r in enumerate(rows) if k in r.t} for k in keys] + [{j: -r.t[()] for j, r in enumerate(rows) if () in r.t}]
    A[-1][n] = 1
    A = [whole(a) for a in A]
    basis = [n + 1 + i for i in range(len(A))]
    cost = {}
    for a in A:
        for j, v in a.items(): cost[j] = cost.get(j, 0) - v
    for _ in range(4000):
        j = min((j for j, v in cost.items() if v < 0 and j < n), default=None)
        if j is None: break
        best = None
        for i, a in enumerate(A):
            d = a.get(j, 0)
            if d > 0:
                v = a.get(n, 0)
                if best is not None: c = v * best[1] - best[0] * d
                if best is None or c < 0 or c == 0 and basis[i] < basis[best[2]]: best = (v, d, i)
        if best is None: return None
        i = best[2]; row = A[i]; d = row[j]
        STATS["steps"] += len(A)
        if STATS["steps"] > LIMIT: raise TooMuch()
        for a in (*A, cost):
            f = a.get(j)
            if f and a is not row:
                if d != 1:
                    for q in a: a[q] *= d
                for q, v in row.items():
                    w = a.get(q, 0) - f * v
                    if w: a[q] = w
                    else: a.pop(q, None)
                if d != 1:
                    g = gcd(*a.values())
                    if g > 1:
                        for q in a: a[q] //= g
        basis[i] = j
    else:
        return None
    if cost.get(n, 0) != 0: return None
    x = [Q(0)] * n
    for i, b in enumerate(basis):
        if b < n: x[b] = Q(A[i].get(n, 0), A[i][b])
    return x
def whole(a):
    m = lcm(*(Q(v).denominator for v in a.values()))
    return {k: int(v * m) for k, v in a.items()}
def shown(rows, x):
    t = {}
    for r, f in zip(rows, x):
        if f < 0: return False
        for k, v in r.t.items(): t[k] = t.get(k, 0) + f * v
    return {k: v for k, v in t.items() if v} == {(): -1}
CACHE = {}
HOPS = int(os.environ.get("HOPS", 2))
LIMIT = 10**9                           # questions, not seconds: the answer must not depend on the computer
class TooMuch(Exception): pass
def tight(f):
    """The same for whole numbers, rounded: 4q - 16n + 3 >= 0 is q - 4n >= 0"""
    if f.r is None:
        d = gcd(*(v for k, v in f.t.items() if k)); f.r = f if d < 2 else P({k: v // d for k, v in f.t.items()})
    return f.r
def parts(facts):
    """Facts in groups that share nothing"""
    r = []
    for f in facts:
        names, group = set(f.syms()), [f]; rest = []
        for n, g in r:
            if n.isdisjoint(names): rest.append((n, g))
            else: names |= n; group = g + group
        r = [*rest, (names, group)]
    return [g for _, g in r]
def prove(facts, goal):
    """Whether goal >= 0 follows, in whole numbers. (False: not found.)"""
    c = goal.const()
    if c is not None:
        if c >= 0: return True
        facts = [tight(f) for f in facts]
        return any((f.const() or 0) < 0 for f in facts) or any(derive(tuple(g), p(-1), g) for g in parts([f for f in facts if f.const() is None]))
    return derive(tuple(map(tight, facts)), tight(goal))
def derive(facts, goal, use=None):
    """Whether goal >= 0 follows. (False: not found.)"""
    lo, _ = interval(goal)
    if lo is not None and lo >= 0: return True
    if goal in facts: return True
    if goal.const() is not None and not facts: return False
    # only what has to do with it
    near, use, rest = set(goal.syms()), list(use or ()), [] if use else list(facts)
    near |= {f"2^{s}" for s in near if f"2^{s}" in BOUNDS}
    for _ in range(HOPS):
        more, far = [], []
        for f in rest: (more if not f.syms() or not near.isdisjoint(f.syms()) else far).append(f)
        if not more: break
        rest = far
        use += more
        near = near | {s for f in more for s in f.syms()}
    key = (frozenset(use), goal)
    if key in CACHE: return CACHE[key]
    STATS["asked"] += 1
    rows = list(dict.fromkeys(use)) + [-goal - 1]
    names = sorted({s for r in rows for s in r.syms()})
    edges = []
    for s in names:
        lo, hi = BOUNDS[s]
        edges.append(P({(s,): 1, (): -lo}))
        if hi is not None: edges.append(P({(s,): -1, (): hi}))
    # powers of two: x >= c means 2^x >= 2^c
    c = goal.syms()
    if len(c) == 1 and goal.t.get((*c,)) == -1 and f"2^{[*c][0]}" in BOUNDS and goal.t.get((), 0) >= 0:
        rows.append(P({(f"2^{[*c][0]}",): 1, (): -2**min(goal.t.get((), 0) + 1, 70)}))
    ok = False
    hard = any(len(k) > 1 for k in goal.t)            # products of facts, only if it is about products
    split = not hard and any(s.startswith('quotient') and any(len(k) > 1 and s in k for r in use for k in r.t) for s in goal.syms())      # or about a / b, where b * (a / b) is known
    hard = hard or split
    for step in range(2 if hard else 1):
        if step == 0: now = rows + edges
        else:                                         # those that only speak of products that are there already
            known = {k for r in rows for k in r.t if len(k) > 1}
            if split: known |= {tuple(sorted((s, y))) for k in list(known) if len(k) == 2 and any(x.startswith('quotient') for x in k) for y in k if not y.startswith('quotient') for r in rows if goal.syms() & r.syms() for s in r.syms()}
            names = {s for k in known for s in k}
            small = [r for r in sorted((rows if split else rows[:-1]) + edges, key=lambda r: len(r.t)) if all(len(k) < 2 for k in r.t) and r.syms() & names][:60]
            more = [a * b for a, b in combinations_with_replacement(small, 2)]
            more = [r for r in more if any(len(k) > 1 for k in r.t) and all(len(k) < 2 or k in known for k in r.t)]
            now = rows + edges + list(dict.fromkeys(more))[:200]
        x = factors(now)
        if x is not None:
            assert shown(now, x), "a proof does not add up"
            STATS["proofs"] += 1
            ok = True
            break
    CACHE[key] = ok
    return ok

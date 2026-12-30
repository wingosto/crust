"""Answers the questions of strict2.py by walking the C with whole numbers. Whatever it does not answer is unproved.

    python prover.py <file.c> <gcc flags...>"""
import os, re, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import arith
from arith import P, p, fresh, prove, BOUNDS
import strict2
from strict2 import T, Refuse, norm

U64 = (64, False); I32 = (32, True); U32 = (32, False)
def rng(t): b, s = t; return (-(1 << b - 1), (1 << b - 1) - 1) if s else (0, (1 << b) - 1)

class Ptr:
    """root: which object; off: how far in; path: a member of that; n: elements from here on; null: True, False or None (either)"""
    __slots__ = ('root', 'off', 'path', 'n', 'null', 'arr')
    def __init__(s, root, off, path, n, null, arr=None): s.root, s.off, s.path, s.n, s.null, s.arr = root, off, path, n, null, arr
    def key(s): return s.root, s.off.key(), s.path, s.n.key(), s.null
    def place(s): return s.root, s.off.key(), s.path

class St:
    def __init__(s): s.env, s.mem, s.facts, s.ne, s.cl, s.nulls, s.known, s.dead = {}, {}, (), (), (), {}, frozenset(), False; s.gov, s.zero0, s.leak = {}, {}, frozenset(); s.recs, s.setw, s.froz = (), {}, frozenset(); s.added, s.other = (), False
    def copy(s):
        o = St(); o.env, o.mem, o.facts, o.ne, o.cl, o.nulls, o.known, o.dead = dict(s.env), dict(s.mem), s.facts, s.ne, s.cl, dict(s.nulls), s.known, s.dead; o.gov, o.zero0, o.leak = dict(s.gov), dict(s.zero0), s.leak; o.recs, o.setw, o.froz = s.recs, dict(s.setw), s.froz; o.added, o.other = s.added, s.other; return o
    def can(s, g): return s.dead or prove(s.facts, g)
    def zero(s, g): return s.dead or (s.can(g) and s.can(-g))
    def add(s, f):
        c = f.const()
        if c is not None:
            if c < 0: s.dead = True
        elif f not in s.facts: s.facts += (f,)
    def differ(s, f):
        if f.const() is not None:
            if f.const() == 0: s.dead = True
            return
        if s.can(f): s.add(f - 1)
        elif s.can(-f): s.add(-f - 1)
        elif f not in s.ne: s.ne += (f,)
    # a formula: ('ge', P) ('eq', P) ('ne', P) ('and', ...) ('or', ...) True False
    def assume(s, f):
        if f is True: return s
        if f is False: s.dead = True; return s
        k = f[0]
        if k == 'ge': s.add(f[1])
        elif k == 'eq': s.add(f[1]); s.add(-f[1])
        elif k == 'ne': s.differ(f[1])
        elif k == 'and':
            for x in f[1:]: s.assume(x)
        elif f not in s.cl: s.cl += (f,)
        return s
    def settle(s):
        """Uses what is known: alternatives that cannot be are dropped."""
        for _ in range(4):
            old = s.facts, s.cl
            for f in s.ne:
                if s.can(f): s.add(f - 1)
                elif s.can(-f): s.add(-f - 1)
            cl, s.cl = s.cl, ()
            for c in cl:
                left = [x for x in c[1:] if not s.refuted(x)]
                if not left: s.dead = True
                elif len(left) == 1: s.assume(left[0])
                else: s.assume(('or', *left))
            if (s.facts, s.cl) == old: break
        if not s.dead and prove(s.facts, p(-1)): s.dead = True
        return s
    def refuted(s, f):
        if f is True: return False
        if f is False: return True
        k = f[0]
        if k == 'ge': return s.can(-f[1] - 1)
        if k == 'eq': return s.can(f[1] - 1) or s.can(-f[1] - 1) or f[1] in s.ne or -f[1] in s.ne
        if k == 'ne': return s.zero(f[1])
        if k == 'and': return any(map(s.refuted, f[1:]))
        return all(map(s.refuted, f[1:]))
    def shows(s, f):
        if s.dead or f is True: return True
        if f is False: return False
        k = f[0]
        if k == 'ge': return s.can(f[1])
        if k == 'eq': return s.zero(f[1])
        if k == 'ne': return s.can(f[1] - 1) or s.can(-f[1] - 1) or f[1] in s.ne or -f[1] in s.ne
        if k == 'and': return all(map(s.shows, f[1:]))
        o = s.copy()
        for x in f[1:-1]: o.assume(neg(x))
        return o.settle().shows(f[-1])
def neg(f):
    if f is True or f is False: return not f
    k = f[0]
    if k == 'ge': return ('ge', -f[1] - 1)
    if k in ('eq', 'ne'): return ('ne' if k == 'eq' else 'eq', f[1])
    return ('or' if k == 'and' else 'and', *map(neg, f[1:]))

WHY = False
def near(s, st, kind, f):
    ps = [x for x in (f[1:] if isinstance(f, tuple) else ()) if isinstance(x, P)]; names = {y for x in ps for y in x.syms()}
    fs = [x for x in st.facts if x.syms() & names] if names else st.facts[-12:]
    print(f'  WHY {s.w[1]} {kind}: {str(f)[:300]}\n      ' + '\n      '.join(str(x)[:160] for x in fs[:14]))
class Out:
    def __init__(s): s.brk, s.cont, s.jump = [], [], {}
    def take(s, o, loops=True):
        if loops: s.brk += o.brk; s.cont += o.cont
        for k, v in o.jump.items(): s.jump.setdefault(k, []).extend(v)

class Walk:
    MOST = 10
    def __init__(s, u, name, fine=True):
        s.watch = False; s.fine = fine; s.MOST = 32 if fine else 10; s.u, s.name, s.fn = u, name, u.fns[name]; s.ok, s.rec, s.w = {}, True, None; s.per, s.quot, s.roots = {}, {}, 0; u.begin(name); u.cache = None
        s.changed_ids = u.set_ids; s.locals = set()
    # ---- small structs of numbers live in env, as f.start; a number that only GROWS has a ghost there, #b.n: the last value that was seen, never more than the present one
    def small(s, t):
        t = s.u.real(t)
        if t.kind != 'struct' or t.text not in s.u.structs: return None
        m = s.u.structs[t.text]; return m if 0 < len(m) <= 8 and all(s.u.real(q).kind == 'int' and 'bits' not in q.notes for q in m.values()) else None
    def value(s, st, e):
        """[(state, {member: number})] of such a struct"""
        u = s.u; e = u.strip(e); k = e[0]
        if k == 'call': return s.call(st, e)
        if k == 'if': return [y for z, x in ((True, e[2]), (False, e[3])) for a in s.when(st, e[1], z) for y in s.value(a, x)]
        if k == 'lit':
            m = s.small(e[1]); order = list(m); r = [(st, dict.fromkeys(order, p(0)))]; i = 0
            for ds, x in e[2]:
                if ds: i = order.index(ds[0])
                if len(ds) > 1 or x[0] == 'init' or i >= len(order): u.no('an initializer that is not understood')
                w = s.it(m[order[i]]); r = [(b, {**d, order[i]: s.fit(b, v, w)}) for a, d in r for b, v in (s.truth(a, x) if w == (1, False) else s.ev(a, x))]; i += 1
            return r
        r = []
        for a, q in s.lval(st, e):
            if q[0] in s.arrs: s.element(a, e, (q[0], q[1], ()), None)
            r.append((a, {m: s.load(a, ('mem', e, m), (q[0], q[1], (*q[2], m))) for m in s.small(u.typ(e))}))
        return r
    def put_in(s, a, name, t, d):
        for m, v in d.items(): a.env[f'{name}.{m}'] = v; s.mt[f'{name}.{m}'] = s.it(s.small(t)[m])
    def said(s, st, d, t, cond, kind=None, node=None):
        """A promise about a struct that is returned, `it`: asked (kind) or known"""
        for m, v in d.items(): st.mem[('&v_', (), (m,))] = v
        s.u.scope.append({'v_': t}); c = s.u.subst(cond, {'it': ('id', 'v_')}); r = s.holds(st, kind, node, c) if kind else s.when(st, cond_ := c, True); s.u.scope.pop()
        for a in (st, *r): [a.mem.pop(k) for k in list(a.mem) if k[0] == '&v_']
        return r
    def ghost(s, place): g = f'#{place[0]}.{".".join(place[2])}'; return g if not place[1] and g in s.ghosts else None
    def deep(s, r): return r in s.deeps or isinstance(r, tuple) and r[0] in ('from', 'in', 'elem') and s.deep(r[1][0])
    def reach(s, t, seen):
        """Adds the structs that can be changed through a pointer to t. False: anything can"""
        if t.kind == 'named' and t.text == 'jmp_buf': return True
        r = s.u.real(t)
        if r.kind == 'int': return True
        if r.kind == 'ptr': return r.to.kind != 'fn' and s.reach(r.to, seen)
        if r.kind == 'arr': return s.reach(r.to, seen)
        if r.kind != 'struct' or r.text not in s.u.structs: return False
        if r.text in seen: return True
        seen.add(r.text); return all([s.reach(q, seen) for q in s.u.structs[r.text].values()])
    def touch(s, c, f, g, args):
        """Forgets what a call may have changed: not the numbers right in a parameter's struct, if no argument leads to such a struct"""
        types, members, params = set(), set(), dict(s.fn['t'].params); sure = True
        for (n, t), a in zip(f.params, args):
            r = s.u.real(t)
            if r.kind != 'ptr' or r.to.const or g[n].null is True: continue
            if s.u.real(r.to).kind == 'void': r = s.u.real(s.u.typ(a))          # what is behind a void * is what the caller has there
            if r.kind != 'ptr': sure = False; continue
            if s.u.real(r.to).kind == 'int' and g[n].path: members.add(g[n].path[-1])
            elif s.u.real(r.to).kind != 'struct' or not s.reach(r.to, types): sure = False
        def stays(q): return sure and isinstance(q[0], str) and q[0][:-1] in params and q[0][-1] == '*' and not q[1] and len(q[2]) == 1 and q[2][0] not in members and s.u.real(s.u.real(params[q[0][:-1]]).to).kind == 'struct' and s.u.real(s.u.real(params[q[0][:-1]]).to).text not in types
        keep = {q: v for q, v in c.mem.items() if stays(q)}; s.spoil(c); c.mem.update(keep)
    # ---- types
    def it(s, t):
        t = s.u.real(t)
        if t.kind != 'int': s.u.no('not a number')
        w = t.text.split()
        if w == ['size_t']: return U64
        if not w or set(w) - {'char', 'short', 'int', 'long', 'signed', 'unsigned', '_Bool', 'float', 'double', 'const'}: s.u.no(f'a type that is not known: {t.text}')
        if '_Bool' in w: return (1, False)
        b = 8 if 'char' in w else 16 if 'short' in w else 64 if w.count('long') == 2 else 32
        if 'float' in w or 'double' in w: s.u.no('floating point')
        return b, not ('unsigned' in w or w == ['char'] and False)
    @staticmethod
    def up(a): return I32 if a[0] < 32 else a
    def both(s, a, b): a, b = s.up(a), s.up(b); return max(a, b, key=lambda t: (t[0], not t[1]))
    def ct(s, e):
        u = s.u; e = u.strip(e); k = e[0]
        if k == 'num':
            x = e[1].lower(); v = s.number(e); n = x.lstrip('0123456789abcdefx') if x.startswith('0x') else x.lstrip('0123456789'); hexa = x.startswith('0')
            for t in ((32, True), (32, False), (64, True), (64, False)):
                if 'u' in n and t[1] or 'll' in n and t[0] < 64 or (not t[1] and 'u' not in n and not hexa): continue
                if v <= rng(t)[1]: return t
            u.no('a number too large')
        if k in ('sizeT', 'sizeE'): return U64
        if k == 'chr': return I32
        if k == 'un': return I32 if e[1] == '!' else s.it(u.typ(e)) if e[1] in ('*', '++', '--') else s.up(s.ct(e[2]))
        if k == 'bin':
            if e[1] in ('==', '!=', '<', '>', '<=', '>=', '&&', '||'): return I32
            if e[1] == '-' and u.isptr(e[2]) and u.isptr(e[3]): return (64, True)
            return s.up(s.ct(e[2])) if e[1] in ('<<', '>>') else s.both(s.ct(e[2]), s.ct(e[3]))
        if k == 'if': return s.both(s.ct(e[2]), s.ct(e[3]))
        if k == 'comma': return s.ct(e[2])
        if k == 'id' and not any(e[1] in x for x in u.scope) and e[1] in u.consts: return I32
        return s.it(u.typ(e))
    def number(s, e): x = re.sub(r'[uUlL]+$', '', e[1]); return int(x, 16) if x[:2].lower() == '0x' else int(x, 8) if len(x) > 1 and x[0] == '0' else int(x)
    def new(s, what, t): return fresh(what, *rng(t))
    def fit(s, st, v, t, what='v'):
        lo, hi = rng(t)
        if st.can(v - lo) and st.can(p(hi) - v): return v
        return s.new(what, t)
    # ---- questions
    def ask(s, st, kind, node, *goals):
        for g in goals:
            f = g if isinstance(g, tuple) or g is True or g is False else ('ge', g)
            if s.watch:
                if not st.shows(f): raise Refuse('looks at something that may not be there')
            elif s.rec:
                k = (*s.w, s.name, kind, norm(node)); r = st.shows(f); s.ok[k] = s.ok.get(k, True) and r
                if not r and WHY: near(s, st, kind, f)
            st.assume(f)
    # ---- memory
    @staticmethod
    def merge(a, sts):
        for o in sts:
            for k, v in o.gov.items(): a.gov[k] = v if all(k in q.gov and q.gov[k] == v for q in sts) else None
        a.zero0 = {k: v for k, v in sts[0].zero0.items() if all(o.zero0.get(k) == v for o in sts)}; a.leak = frozenset().union(*[o.leak for o in sts]); a.froz = frozenset().union(*[o.froz for o in sts])
        a.added = sts[0].added; a.other = any(o.other or o.added != a.added for o in sts)
    def rule(s, a, root, bound, names):
        """From here on what lies there is below bound"""
        if root in a.gov and (a.gov[root] is None or not a.zero(a.gov[root] - bound)): return False
        a.gov.setdefault(root, bound); return True
    # UNIQUE(dense, sparse) on n: sparse[dense[i]] == i for all i < n, so nothing is in dense twice. See lemma.py.
    #   recs: what was read of the arrays since the last change ('d' or 's', set, index, value). setw: set -> writes under way
    def pair(s, own):
        for m, q in s.u.members(own).items():
            if 'unique' in q.notes:
                f = q.notes['unique']; ms = s.u.members(own); d, p2 = (ms[s.u.strip(f[i])[1]].notes for i in (1, 2)); c = norm(d.get('count'))
                if c is None or not all(norm(x) == c for x in (d.get('each'), p2.get('count'), p2.get('each'))): s.u.no('UNIQUE needs COUNT(n) EACH(n) on both arrays, with the same n')
                return s.u.strip(f[1])[1], s.u.strip(f[2])[1], m
        return None
    def absent(s, a, S, v, n):
        """v is not among the first n: its place in sparse is not one of them, or holds something else"""
        for k, S1, j, x in a.recs:
            if k == 's' and S1 == S and a.zero(j - v):
                if a.can(x - n): return True
                if any(k2 == 'd' and S2 == S and a.zero(i - x) and a.shows(('ne', y - v)) for k2, S2, i, y in a.recs): return True
        return False
    def room(s, a, S, cap):
        """n different numbers below cap and one more: n < cap"""
        n = a.mem.get((S[0], S[1], (*S[2], s.setn[S])))
        if n is None or a.setw.get(S): return
        for k, S1, j, _ in a.recs:
            if k == 's' and S1 == S and s.absent(a, S, j, n): a.add(cap - n - 1); return
    def adds(s, a, v, node):
        f = s.fn['t'].notes.get('adds')
        if not f: return
        S = (s.u.strip(f[1])[1] + '*', (), ()); x = s.entry[s.u.strip(f[2])[1]]; c = v.const()
        s.ask(a, 'adds', node, not a.other and (c == 0 and not a.added or c == 1 and len(a.added) == 1 and a.added[0][0] == S and a.zero(a.added[0][1] - x)))
    def budget(s, body):
        """ALLOWANCE(&set, x->array) on a counter that starts at 0: #given is 1 + what the states that were added here may push. Nothing is added twice and
        nothing is taken out here, so that is at most 1 + the SUM of the array."""
        u = s.u; s.pay = None; all_ = list(u.walk(body)); params = dict(s.fn['t'].params)
        for x in all_:
            if x[0] != 'decl': continue
            for name, t, init in x[2]:
                if 'budget' not in t.notes: continue
                f = t.notes['budget']; arr = u.strip(f[2])
                if s.pay or f[0] != 'comma' or arr[0] != 'mem' or not {y[1] for y in u.walk(('expr', 0, f)) if y[0] == 'id'} <= set(params) or {y[1] for y in u.walk(('expr', 0, f)) if y[0] == 'id'} & s.changed_ids: u.no('ALLOWANCE(&set, struct->array), of parameters that do not change, once in a function')
                ty = u.real(u.typ(arr[1])).text
                if (ty, arr[2]) not in u.sums or ty not in u.facts: u.no(f'ALLOWANCE needs SUM_IN({ty}, {arr[2]}, ...)')
                s.pay = (norm(f[1]), arr, u.sums[ty, arr[2]], name)
        if not s.pay: return
        def reach(t, seen=()):
            r = u.real(t)
            if r.kind != 'ptr' or r.to.const: return False
            q = u.real(r.to); return q.kind == 'void' or q.kind == 'struct' and (s.pair(q) is not None or q.text not in seen and any(reach(T('ptr', z) if u.real(z).kind == 'struct' else z, (*seen, q.text)) for z in u.members(q).values()))
        outer = [x for x in body[2] if x[0] == 'decl' and any(d[0] == s.pay[3] for d in x[2])]
        if not outer: u.no('ALLOWANCE is for a counter of the whole function')
        for x in all_:
            if x[0] == 'call':
                f = u.callee(x)
                if 'adds' in f.notes:
                    if norm(x[2][[n for n, _ in f.params].index(u.strip(f.notes['adds'][1])[1])]) != s.pay[0]: u.no('adds to another set than that of ALLOWANCE')
                elif any(reach(t) for _, t in f.params): u.no('a call that could change the set of ALLOWANCE')
            y = u.strip(x[2]) if x[0] in ('set', 'post') or x[0] == 'un' and x[1] in ('++', '--') else None
            if y and y[0] == 'mem' and (u.members(u.typ(y[1]))[y[2]].notes.get('unique') or u.real(u.typ(y)).kind == 'struct'): u.no('changes a set by hand')
    def paid(s, c, S, v):
        """v is new in the set: what its state may push is given out"""
        arr, (e, w, total) = s.pay[1], s.pay[2]; el = ('at', arr, ('id', 'given_')); own = arr[1]; r = []
        s.u.scope.append({'given_': T('int', text='size_t')}); c.env['given_'] = v
        for a, x in s.ev(c, s.u.subst(w, {e: el})):
            for b, z in s.ev(a, s.u.subst(total, {m: ('mem', own, m) for m in s.u.members(s.u.typ(own))})):
                s.ask(b, 'adds', ('weight',), x); g = b.env['#given'] + x; b.add(z + 1 - g); b.env['#given'] = g; del b.env['given_']; r.append(b)
        s.u.scope.pop(); return r
    def close(s, a, node):
        """Others will look at the sets now, so each has to be whole"""
        for S, w in list(a.setw.items()):
            m = {k: x for k, *x in w}
            good = len(w) == 3 and set(m) == {'d', 's', 'n'} and a.zero(m['n'][0] - m['n'][1] - 1) and a.zero(m['d'][0] - m['n'][1]) and a.zero(m['s'][1] - m['n'][1]) and a.zero(m['d'][1] - m['s'][0]) and s.absent(a, S, m['d'][1], m['n'][1])
            if good: a.added += ((S, m['d'][1]),)
            else: a.other = True
            del a.setw[S]; a.recs = (); s.ask(a, 'set', node, bool(good))
        return a
    def covered(s, a, root, end, z):
        """Only what was cleared keeps the rule: cover is how many bytes of a new block were. Blocks that came with the rule keep it all through."""
        if root not in s.cover: return True
        c = s.cover[root]; return False if c is None else ('ge', c - end * z)
    def below(s, a, e, place, v):
        """A number is written to an element"""
        a.zero0.pop(place[0], None)
        if place[0] in s.sroots:
            S, k = s.sroots[place[0]]
            if any(o != S for o in a.setw) or place[2]: s.ask(a, 'set', e, False)
            a.setw[S] = (*a.setw.get(S, ()), (k, P(dict(place[1])), v))
        elif place[0] in a.froz or place[0] in s.ro: s.ask(a, 'set', e, False)
        if not (isinstance(place[0], str) and '#' in place[0]): a.zero0.clear()
        if place[0] in a.gov: s.ask(a, 'each', e, False if a.gov[place[0]] is None else a.gov[place[0]] - v - 1)
    def bound(s, a, e, notes, m, own):
        for k in s.u.names_only(e):
            if own is not None and k in m and not any('count' in q.notes and k in s.u.names_only(q.notes['count']) for q in s.u.members(own).values()): s.u.no(f'EACH({k}): {k} could change alone')
        r = s.ev(a, s.u.subst(e, m))
        if len(r) != 1: s.u.no('EACH with several cases')
        return r[0][1]
    def finished(s, root, own):
        """A struct with facts that is const here. One that is being made has nothing to go by yet"""
        if s.u.real(own).text not in s.u.facts: return False
        t = dict(s.fn['t'].params).get(root[:-1]) if isinstance(root, str) and root[-1:] == '*' else None
        return t is None and not s.local_root(root) or t is not None and s.u.real(t).kind == 'ptr' and s.u.real(t).to.const
    def steady(s, place, m, own):
        """Never changes while this function runs: a finished struct, or a length or pointer that only changes with its struct."""
        if s.deep(place[0]): return True
        if s.local_root(place[0]): return False
        if place[0] in s.fixed: return True
        if s.finished(place[0], own): return True
        q = s.u.members(own)[m]
        if 'stays' in q.notes: return True
        return s.u.is_stable and ((q.kind == 'ptr' and bool(q.notes)) or any('count' in x.notes and m in s.u.names_only(x.notes['count']) for x in s.u.members(own).values()))
    def local_root(s, r): return isinstance(r, str) and r.startswith('&')
    def tag(s, st, e): return s.holds(st, 'when', e, s.u.subst(s.u.typ(e).notes['when'], s.u.sib(e))) if s.u.union(e) else [st]
    def lval(s, st, e):
        """[(state, place)] of a struct, a member or an element"""
        u = s.u; e = u.strip(e); k = e[0]
        if k == 'un' and e[1] == '*': e = ('at', e[2], ('num', '0')); k = 'at'
        if k == 'id': return [(st, ('&' + e[1], (), ()))]
        if k == 'mem': return [(b, (q[0], q[1], (*q[2], e[2]))) for a, q in s.lval(st, e[1]) for b in s.tag(a, e)]
        if k == 'at':
            r = []
            for a, b in s.ptr(st, e[1]):
                for c, i in s.ev(a, e[2]):
                    if s.sroots.get(b.root, 'ss')[1] == 'd': s.room(c, s.sroots[b.root][0], b.off + b.n)
                    s.ask(c, 'at', e, i, b.n - i - 1); r.append((c, (b.root, (b.off + i).key(), b.path)))
            return r
        u.no('not a place')
    def element(s, st, e, place, member):
        """What is known of an element of an array in a finished struct, once it is looked at."""
        o = s.arrs.get(place[0])
        if not o or (place[0], place[1]) in st.known: return
        st.known |= {(place[0], place[1])}; own, ty, m = o; name, c = s.u.facts[ty][m]
        s.u.scope.append({'e_': s.u.typ(e)}); s.special = {'e_': place}; sib = {x: ('mem', own, x) for x in s.u.structs[ty]}
        st.assume(s.formula(st, s.u.subst(c, {**sib, name: ('id', 'e_')}))); s.special = {}; s.u.scope.pop(); st.settle()
    def single(s, place):
        if place[2]: return True
        t = dict(s.fn['t'].params).get(place[0][:-1]) if isinstance(place[0], str) and place[0][-1:] == '*' else None
        return t is not None and not place[1] and 'count' not in t.notes and place[0][:-1] not in s.changed_ids and s.u.real(s.u.real(t).to).kind == 'int'
    def load(s, st, e, place):
        """A number at a place."""
        u = s.u; t = s.it(u.typ(e)); e = u.strip(e); own = u.typ(e[1]) if e[0] == 'mem' else None
        if s.local_root(place[0]) and len(place[2]) == 1 and f'{place[0][1:]}.{place[2][0]}' in st.env: return st.env[f'{place[0][1:]}.{place[2][0]}']
        fixed = place[0] in s.arrs
        if fixed or (own is not None and place[2] and s.steady(place, e[2], own)):
            if place not in s.per: s.per[place] = s.new(''.join(map(str, (place[0], '.', '.'.join(place[2])))), t)
            v = s.per[place]
            ty = u.real(own).text if own is not None else None
            if not fixed and s.finished(place[0], own) and e[2] in u.facts[ty] and place not in st.known:
                st.known |= {place}; name, c = u.facts[ty][e[2]]; sib = {x: ('mem', e[1], x) for x in u.structs[ty]}
                st.assume(s.formula(st, u.subst(c, {**sib, name: e}))); st.settle()
            return v
        if e[0] != 'mem' and not s.local_root(place[0]) and s.single(place):
            if place not in st.mem: st.mem[place] = s.new('.'.join(place[2]) or place[0], t)
            return st.mem[place]
        if e[0] != 'mem' and not s.local_root(place[0]):
            v = s.new('element', t); g = st.gov.get(place[0])
            if g is not None and not place[2] and st.shows(s.covered(st, place[0], P(dict(place[1])) + 1, t[0] // 8)): st.add(g - v - 1)
            if place[0] in s.sroots and s.sroots[place[0]][0] not in st.setw: st.recs += ((s.sroots[place[0]][1], s.sroots[place[0]][0], P(dict(place[1])), v),)
            return v
        q = u.members(own)[e[2]] if own is not None else None
        if q is not None and 'bits' in q.notes: return s.new('bits', t)
        if place not in st.mem:
            st.mem[place] = v = s.new('.'.join(place[2]) or 'x', t)
            if q is not None and 'atmost' in q.notes:
                for a, l in s.ev(st, u.subst(q.notes['atmost'], {x: ('mem', e[1], x) for x in u.members(own)})): st.add(l - v)
            g = s.ghost(place)
            if g:
                old = st.env[g]; st.add(v - old)
                for x in dict.fromkeys(x for k, x in st.env.items() if isinstance(x, P) and x.const() is None and k not in s.ghosts):
                    if st.can(old - x - 1): st.add(v - x - 1)
                st.env[g] = v
            for m, z in (u.members(own) if own is not None else {}).items():              # n ATMOST(cap): with cap, n is of interest as well
                if m != e[2] and 'grows' in z.notes and 'atmost' in z.notes and e[2] in u.names_only(z.notes['atmost']): s.load(st, ('mem', e[1], m), (place[0], place[1], (*place[2][:-1], m)))
        return st.mem[place]
    def inside(s, t):
        t = s.u.real(t); r = set()
        if t.kind != 'struct' or t.text not in s.u.structs: return None
        for m, q in s.u.structs[t.text].items():
            r.add(m); k = s.u.real(q).kind
            if k == 'struct':
                z = s.inside(q)
                if z is None: return None
                r |= z
            elif k not in ('int', 'ptr'): return None
        return r
    def spoil(s, st, t=None, member=None, place=None):
        """Forgets what a write to a number of type t, or to this member, may have changed."""
        for q in list(st.mem):
            if s.local_root(q[0]) and (place is None or q[0] != place[0]): continue
            if member is None or not q[2] or (q[2] and q[2][-1] == member and not (place and q[0] == place[0] and q[1] == place[1] and q[2] != place[2])): del st.mem[q]
    def store(s, st, e, place, v):
        u = s.u; e = u.strip(e)
        if s.local_root(place[0]) and len(place[2]) == 1 and f'{place[0][1:]}.{place[2][0]}' in st.env: st.env[f'{place[0][1:]}.{place[2][0]}'] = v; return
        if e[0] == 'mem' and 'grows' in u.members(u.typ(e[1]))[e[2]].notes:
            s.ask(st, 'grows', e, v - s.load(st, e, place)); g = s.ghost(place)
            if g: st.env[g] = v
        if e[0] != 'mem': s.below(st, e, place, v)
        if e[0] == 'mem' and 'unique' in u.members(u.typ(e[1]))[e[2]].notes:
            S = (place[0], place[1], place[2][:-1]); old = st.mem.get(place); s.setn[S] = e[2]
            if any(o != S for o in st.setw): s.ask(st, 'set', e, False)
            if st.zero(v): st.setw.pop(S, None); st.recs = (); st.other = True
            elif not st.setw.get(S) and old is not None and st.can(old - v): st.recs = (); st.other = True
            else: st.setw[S] = (*st.setw.get(S, ()), ('n', v, old if old is not None else v))
        if e[0] == 'mem': s.spoil(st, member=e[2], place=place)
        elif not (isinstance(place[0], tuple) and place[0][0] == 'from'): s.spoil(st)     # what a struct points to is never a part of a struct ('inner')
        if e[0] == 'mem' and 'bits' not in u.members(u.typ(e[1]))[e[2]].notes: st.mem[place] = v
        if e[0] != 'mem' and not s.local_root(place[0]) and s.single(place): s.spoil(st); st.mem[place] = v
    # ---- pointers
    def root(s, what): s.roots += 1; return f'{what}#{s.roots}'
    def ptr(s, st, e):
        """[(state, Ptr)]"""
        u = s.u; e = u.strip(e); k = e[0]
        if u.null(e): return [(st, Ptr('null', p(0), (), p(0), True))]
        t = u.real(u.typ(e))
        if u.table(e): return [(a, Ptr(f'table {e[1]}', p(0), (), n, False)) for a, n in s.ev(st, u.globals[e[1]].notes['count'])]
        if t.kind == 'arr':
            n = p(s.const(t.n)); r = []
            for a, q in s.lval(st, e): r.append((a, Ptr(('in', q), p(0), (), n, False)))
            return r
        if k == 'id':
            if e[1] not in st.env: u.no('a pointer that is not known')
            return [(st, st.env[e[1]])]
        if k == 'mem':
            r = []; q = u.members(u.typ(e[1]))[e[2]]; own = u.typ(e[1])
            sibs = u.sib(e)
            for a, pl in [(b, z) for a, z in s.lval(st, e[1]) for b in s.tag(a, e)]:
                pl = (pl[0], pl[1], (*pl[2], e[2])); opt = 'opt' in q.notes; same = s.steady(pl, e[2], own); root = ('from', pl) if same or s.local_root(pl[0]) else a.mem[pl] if pl in a.mem else s.root(e[2])
                if not same and not s.local_root(pl[0]): a.mem[pl] = root         # the same pointer until something may have changed it
                if s.finished(pl[0], own) and e[2] in u.facts[u.real(own).text]: s.arrs[root] = (e[1], u.real(own).text, e[2])
                uq = s.pair(own)
                if uq and e[2] in uq[:2]: S = (pl[0], pl[1], pl[2][:-1]); s.sroots[root] = (S, 'd' if e[2] == uq[0] else 's'); s.setn[S] = uq[2]
                if 'fixed' in q.notes: s.ro.add(root)
                ways = [a.nulls[pl]] if pl in a.nulls else [True, False] if opt else [None]
                for w in ways:
                    b = a.copy() if len(ways) > 1 else a
                    if opt and same: b.nulls[pl] = w
                    if w: r.append((b, Ptr(root, p(0), (), p(0), True))); continue
                    if 'each' in q.notes and not s.rule(b, root, s.bound(b, q.notes['each'], 0, {m: ('mem', e[1], m) for m in u.members(own)}, own), 0): b.gov[root] = None
                    if 'count' in q.notes:
                        for c, n in s.ev(b, u.subst(q.notes['count'], sibs)): r.append((c, Ptr(root, p(0), (), n, w)))
                    else: r.append((b, Ptr(root, p(0), (), p(1), False if not opt else w)))
            return r
        if k == 'bin' and e[1] == '+':
            r = []
            for a, b in s.ptr(st, e[2]):
                for c, i in s.ev(a, e[3]): s.ask(c, 'add', e, i, b.n - i); r.append((c, Ptr(b.root, b.off + i, b.path, b.n - i, b.null)))
            return r
        if k == 'un' and e[1] == '&':
            x = u.strip(e[2]); r = []
            if x[0] == 'at':
                for a, b in s.ptr(st, x[1]):
                    for c, i in s.ev(a, x[2]): s.ask(c, 'amp', x, i, b.n - i); r.append((c, Ptr(b.root, b.off + i, b.path, b.n - i, b.null)))
                return r
            return [(a, Ptr(q[0], P(dict(q[1])), q[2], p(1), False)) for a, q in s.lval(st, x)]
        if k == 'if': return [y for z, b in ((True, e[2]), (False, e[3])) for a in s.when(st, e[1], z) for y in s.ptr(a, b)]
        if k == 'cast': return [(a, s.turn(a, b, e[1], e[2])) for a, b in s.ptr(st, e[2])]
        if k == 'call': return s.call(st, e)
        if k == 'at':                                           # an element that is a pointer: only in what never changes, where each points to one
            r = []
            for a, q in s.lval(st, e): s.ask(a, 'elem', e, s.deep(q[0])); r.append((a, Ptr(('elem', q), p(0), (), p(1), False)))
            return r
        u.no('a pointer that is not understood')
    def turn(s, st, b, to, e):
        """The same pointer as another type: elements of another size."""
        u = s.u
        if b.null is True or u.null(e): return Ptr('null', p(0), (), p(0), True)
        a, c = u.real(u.real(to).to), u.real(u.real(u.typ(e)).to)
        if (a.kind == 'void') == (c.kind == 'void'): return b
        if a.kind == 'void': return Ptr(b.root, b.off, b.path, b.n * s.size(c), b.null)
        z = s.size(a); return b if z == 1 else Ptr(b.root, b.off, b.path, s.divide(st, b.n, z), b.null)
    def divide(s, st, a, d):
        if a.const() is not None: return p(a.const() // d)
        k = (a.key(), d)
        if k not in s.quot: s.quot[k] = fresh('quotient', 0, 2**64 - 1)
        q = s.quot[k]; st.add(a - q * d); st.add(q * d + d - 1 - a); return q
    def const(s, e):
        r = s.ev(St(), e); v = r[0][1].const() if len(r) == 1 else None
        if v is None: s.u.no('a size that is not constant')
        return v
    def size(s, t):
        """(sizeof; strict2 has GCC confirm every one that is used)"""
        return s.layout(t)[0]
    def layout(s, t):
        u = s.u; t = u.real(t)
        if t.kind == 'ptr': return 8, 8
        if t.kind == 'int': b = max(1, s.it(t)[0] // 8); return b, b
        if t.kind == 'arr': a, b = s.layout(t.to); return a * s.const(t.n), b
        if t.kind != 'struct' or any('bits' in q.notes for q in u.members(t).values()): u.no('a size that is not known')
        at = al = 0; al = 1
        for q in u.members(t).values(): z, a = s.layout(q); at = (at + a - 1) // a * a + z; al = max(al, a)
        n = (at + al - 1) // al * al; u.sizes[u.show(t).strip()] = n; return n, al
    # ---- numbers
    def ev(s, st, e):
        """[(state, number)]; the number is what C computes, or something unknown of that type."""
        u = s.u; e = u.strip(e); k = e[0]
        if k == 'num': return [(st, p(s.number(e)))]
        if k == 'chr': return [(st, p(eval('b' + e[1])[0]))] if e[1][0] == "'" else [(st, s.new('chr', I32))]
        if k == 'sizeT': return [(st, p(s.size(e[1])))]
        if k == 'sizeE': return [(st, p(s.size(u.typ(e[1]))))]
        if k == 'id':
            if e[1] in s.special: return [(st, s.load(st, ('id', e[1]), s.special[e[1]]))]
            if e[1] in st.env: return [(st, st.env[e[1]])]
            if e[1] in u.enum: return [(st, p(u.enum[e[1]]))]
            if e[1] in u.globals and u.globals[e[1]].const and u.real(u.globals[e[1]]).kind == 'int': return [(st, s.per.setdefault(('global', (), (e[1],)), s.new(e[1], s.ct(e))))]
            return [(st, s.new(e[1], s.ct(e)))]                     # a global: anything, each time
        if k in ('at', 'mem') or (k == 'un' and e[1] == '*'):
            if k == 'mem' and u.strip(e[1]) == ('id', 'e_') and 'e_' in s.special: q = s.special['e_']; return [(st, s.load(st, e, (q[0], q[1], (*q[2], e[2]))))]
            if k == 'mem' and u.strip(e[1])[0] in ('call', 'lit') and s.small(u.typ(e[1])): return [(a, d[e[2]]) for a, d in s.value(st, e[1])]
            r = []
            for a, q in s.lval(st, e):
                if q[0] in s.arrs: s.element(a, u.strip(e[1]) if q[2] else e, (q[0], q[1], ()), None)
                r.append((a, s.load(a, e, q)))
            return r
        if k == 'cast':
            if u.real(e[1]).kind == 'void': return [(a, p(0)) for a in s.run(st, e[2])]
            t = s.it(e[1])
            if u.isptr(e[2]): return [(a, s.new('address', t)) for a, _ in s.ptr(st, e[2])]
            if t == (1, False): return s.truth(st, e[2])
            return [(a, s.fit(a, v, t)) for a, v in s.ev(st, e[2])]
        if k == 'if': t = s.ct(e); return [(b, s.fit(b, v, t)) for z, x in ((True, e[2]), (False, e[3])) for a in s.when(st, e[1], z) for b, v in s.ev(a, x)]
        if k == 'comma': return [y for a in s.run(st, e[1]) for y in s.ev(a, e[2])]
        if k == 'un':
            if e[1] == '!': return s.truth(st, e)
            if e[1] in ('++', '--') and u.limit(u.strip(e[2])): s.limited(st, e)
            if e[1] in ('++', '--'): return s.assign(st, e[2], lambda a, v: v + (1 if e[1] == '++' else -1), False)
            t = s.ct(e); f = {'-': lambda v: -v, '+': lambda v: v, '~': lambda v: -v - 1 if t[1] else p(rng(t)[1]) - v}[e[1]]
            return [(a, s.fit(a, f(s.fit(a, v, t)), t)) for a, v in s.ev(st, e[2])]
        if k == 'post':
            x = u.strip(e[2])
            if s.u.limit(x): s.limited(st, e)
            return s.assign(st, x, lambda a, v: v + (1 if e[1] == '++' else -1), True)
        if k == 'set': return s.set(st, e)
        if k == 'call': return s.call(st, e)
        if k == 'bin':
            if e[1] in ('&&', '||', '==', '!=', '<', '>', '<=', '>='): return s.truth(st, e)
            if e[1] == '-' and u.isptr(e[2]): return [(c, s.new('difference', (64, True))) for a, _ in s.ptr(st, e[2]) for c, _ in s.ptr(a, e[3])]
            t = s.ct(e); sh = e[1] in ('<<', '>>'); r = []
            for a, x in s.ev(st, e[2]):
                for b, y in s.ev(a, e[3]):
                    x1 = s.fit(b, x, t)
                    if not sh: y = s.fit(b, y, t)
                    r.append((b, s.fit(b, s.op(b, e, x1, y, t), t)))
            return r
        u.no(k)
    def limited(s, st, e):
        for a, l in s.ev(st, s.most(e[2])):
            for b, v in s.ev(a, s.u.strip(e[2])): s.ask(b, 'post', e, l - v - 1 if e[1] == '++' else v - 1)
    def op(s, st, e, x, y, t):
        o = e[1]; c = y.const()
        if o == '+': return x + y
        if o == '-': return x - y
        if o == '*': return x * y
        if o in ('/', '%', '<<', '>>') and c is None: s.ask(st, 'div', e, ('ne', y) if o in '/%' else ('and', ('ge', y), ('ge', p(t[0] - 1) - y)))
        if o in ('/', '%'):
            if c == 0 or not st.can(x): return s.new('quotient', t)
            if c and c > 0: q = s.divide(st, x, c); return q if o == '/' else x - q * c
            if st.can(y - 1):
                k = (x.key(), y.key())
                if k not in s.quot: s.quot[k] = fresh('quotient', 0, rng(t)[1])
                q = s.quot[k]; st.add(q); st.add(x - q * y); st.add(x - q); st.add(q * y + y - 1 - x); return q if o == '/' else x - q * y
            return s.new('quotient', t)
        if o == '<<' and c is not None and 0 <= c < 64: return x * (1 << c)
        if o == '>>' and c is not None and 0 <= c < 64 and st.can(x): return s.divide(st, x, 1 << c)
        v = s.new('bits', t)
        if o == '&':
            for z in (x, y):
                if st.can(z): st.add(v); st.add(z - v)
        if o in ('|', '^') and st.can(x) and st.can(y):
            st.add(v); hx, hy = arith.interval(x)[1], arith.interval(y)[1]
            if hx is not None and hy is not None: st.add(p((1 << max(hx, hy).bit_length()) - 1) - v)
            if o == '|': st.add(v - x); st.add(v - y)
        return v
    def truth(s, st, e): return [(a, p(int(z))) for z in (True, False) for a in s.when(st, e, z)]
    def cmp(s, o, x, y): return {'<': ('ge', y - x - 1), '<=': ('ge', y - x), '>': ('ge', x - y - 1), '>=': ('ge', x - y), '==': ('eq', x - y), '!=': ('ne', x - y)}[o]
    def when(s, st, e, z):
        """The states in which e is true (z), or false."""
        u = s.u; e = u.strip(e); k = e[0]
        if k == 'un' and e[1] == '!': return s.when(st, e[2], not z)
        if k == 'bin' and e[1] in ('&&', '||'):
            if (e[1] == '&&') == z: return [b for a in s.when(st.copy(), e[2], z) for b in s.when(a, e[3], z)]
            return s.when(st.copy(), e[2], z) + [b for a in s.when(st.copy(), e[2], not z) for b in s.when(a, e[3], z)]
        r = []
        if k == 'bin' and e[1] in ('==', '!=', '<', '>', '<=', '>='):
            if u.isptr(e[2]) or u.isptr(e[3]):
                if u.null(e[3]) and e[1] in ('==', '!='): return s.when(st, e[2], z == (e[1] == '!='))
                return [c for a, _ in s.ptr(st.copy(), e[2]) for c, _ in s.ptr(a, e[3])]
            t = s.both(s.ct(e[2]), s.ct(e[3]))
            for a, x in s.ev(st.copy(), e[2]):
                for b, y in s.ev(a, e[3]): f = s.cmp(e[1], s.fit(b, x, t), s.fit(b, y, t)); r.append(b.assume(f if z else neg(f)))
        elif u.isptr(e):
            for a, b in s.ptr(st.copy(), e):
                if b.null is None or b.null != z: r.append(a)
        else:
            for a, x in s.ev(st.copy(), e): r.append(a.assume(('ne', x) if z else ('eq', x)))
        return [a for a in r if not a.settle().dead]
    def given(s, st, e):
        """The states in which e is true, with an "or" kept as it is where that can be"""
        e = s.u.strip(e)
        if e[0] == 'bin' and e[1] == '&&': return [b for a in s.given(st, e[2]) for b in s.given(a, e[3])]
        a = st.copy()
        try: a.assume(s.careful(a, e))
        except Refuse: return s.when(st, e, True)
        return [] if a.settle().dead else [a]
    def careful(s, st, e):
        """A formula looks at both sides of an "or": only if neither can go wrong. Else: Refuse, and the cases are taken one by one"""
        old, s.watch = s.watch, True; depth = len(s.u.scope); sp = s.special
        try: return s.formula(st, e)
        finally: s.watch = old; del s.u.scope[depth:]; s.special = sp
    def formula(s, st, e):
        """A condition without side effects as a formula in one state."""
        u = s.u; e = u.strip(e); k = e[0]
        if k == 'un' and e[1] == '!': return neg(s.formula(st, e[2]))
        if k == 'bin' and e[1] in ('&&', '||'): return ('and' if e[1] == '&&' else 'or', s.formula(st, e[2]), s.formula(st, e[3]))
        def one(r):
            if len(r) != 1: u.no('a condition with several cases')
            if r[0][0] is not st: st.facts, st.known, st.mem, st.nulls = r[0][0].facts, r[0][0].known, r[0][0].mem, r[0][0].nulls
            return r[0][1]
        if k == 'bin' and e[1] in ('==', '!=', '<', '>', '<=', '>=') and not u.isptr(e[2]):
            t = s.both(s.ct(e[2]), s.ct(e[3])); x = one(s.ev(st, e[2])); y = one(s.ev(st, e[3])); return s.cmp(e[1], s.fit(st, x, t), s.fit(st, y, t))
        if u.isptr(e):
            b = one(s.ptr(st, e))
            if b.null is None: u.no('a pointer that may be null in a condition')
            return not b.null
        return ('ne', one(s.ev(st, e)))
    def holds(s, st, kind, node, cond):
        """Asks whether a condition holds, in each case of the pointers in it."""
        c = st.copy()
        try: easy = c.shows(s.careful(c, cond))
        except Refuse: easy = False
        for a in [] if easy else s.when(st.copy(), cond, False):
            if s.rec:
                s.ok[(*s.w, s.name, kind, norm(node))] = False
                if WHY: near(s, a, kind, cond)
        if s.rec: s.ok.setdefault((*s.w, s.name, kind, norm(node)), True)
        return s.when(st, cond, True)
    def most(s, x): x = s.u.strip(x); m = s.u.members(s.u.typ(x[1])); return s.u.subst(m[x[2]].notes['atmost'], {k: ('mem', x[1], k) for k in m})
    def assign(s, st, x, f, old):
        u = s.u; x = u.strip(x); t = s.it(u.typ(x)); r = []
        for a, v in s.ev(st, x):
            w = s.fit(a, f(a, v), t)
            if x[0] == 'id': a.env[x[1]] = w; r.append((a, v if old else w))
            else:
                for b, q in s.lval(a, x): s.store(b, x, q, w); r.append((b, v if old else w))
        return r
    def set(s, st, e):
        u = s.u; _, o, a, b = e; x = u.strip(a); t = u.real(u.typ(x))
        if t.kind == 'ptr' and x[0] == 'mem': return s.regrow(st, e, x, b)
        if t.kind == 'ptr':
            r = []
            for c, v in s.ptr(st, b): c = c.copy(); c.env[x[1]] = s.turn(c, v, t, b); r.append((c, p(0)))
            return r
        if t.kind in ('struct', 'union'):
            y = u.strip(b); r = []
            push = s.pushes(x); whole = y[0] == 'lit' and (u.holds(y[1], 'ptr') or push) and not s.has_bits(y[1])
            if push and not whole: u.no('pushes something else than a literal')
            if x[0] == 'id' and s.small(t) and not push and x[1] not in s.exposed:
                for c, d in s.value(st, y): c = c.copy(); s.put_in(c, x[1], t, d); r.append((c, p(0)))
                return r
            for c in s.fill(st, y, whole) if y[0] == 'lit' else [z for z, _ in (s.value(st, y) if s.small(t) else s.lval(st, y))]:
                for d, q in s.lval(c, x):
                    if push:
                        u.scope.append({'v_': t}); d = d.copy(); s.holds(d, 'fills', e, u.subst(s.fills[push], {'it': ('id', 'v_')})); u.scope.pop()
                        for k in [k for k in d.mem if k[0] == '&v_']: del d.mem[k]
                    names = s.inside(t)
                    if names is None or q[2]: s.spoil(d)
                    else: [s.spoil(d, member=z) for z in names]
                    [d.mem.pop(k) for k in list(d.mem) if k[0] == q[0]]; [d.mem.__setitem__((q[0], q[1], (*q[2], *k[2])), d.mem.pop(k)) for k in list(d.mem) if k[0] == '&v_']; r.append((d, p(0)))
            return r
        t = s.it(u.typ(x)); r = []
        for c, v in s.ev(st, b):
            if o == '=': todo = [(c, v if t != (1, False) else None)]
            else: todo = [(d, w) for d, w in s.ev(c, ('bin', o[:-1], x, ('id', 'w_')))] if False else [(d, s.fit(d, s.op(d, ('bin', o[:-1], x, b), s.fit(d, w, s.both(t, s.ct(b))), s.fit(d, v, s.both(t, s.ct(b))), s.both(t, s.ct(b))), s.both(t, s.ct(b)))) for d, w in s.ev(c, x)]
            for d, w in todo:
                w = s.new('bool', t) if w is None and v.const() is None else p(int(v.const() != 0)) if w is None else s.fit(d, w, t)
                if u.limit(x):
                    for d, l in s.ev(d, s.most(x)): s.ask(d, 'setmax', e, l - w)
                if x[0] == 'id': d.env[x[1]] = w; r.append((d, w))
                else:
                    for f, q in s.lval(d, x): s.store(f, x, q, w); r.append((f, w))
        return r
    def regrow(s, st, e, x, b):
        """s->p = f(.., &s->cap, ..): afterwards there is as much as s->cap says, and what may be at most s->cap still is"""
        u = s.u; own = u.members(u.typ(x[1])); q = own[x[2]]; sib = u.sib(x); cap = u.strip(q.notes['count'])[1]; r = []
        lim = [m for m, z in own.items() if 'atmost' in z.notes and (m == cap or cap in u.names_only(z.notes['atmost']))]; sts = [st]
        for m in lim: sts = [a for c in sts for a, _ in s.ev(c, sib[m])]           # as they are before: not known from the note afterwards
        for a in sts:
            for pl_ in s.lval(a.copy(), x[1])[:1]: base = pl_[1]
            before = {m: a.mem.get((base[0], base[1], (*base[2], m))) for m in lim}
            for c, v in s.ptr(a, b):
                c = c.copy(); v = s.turn(c, v, q, b); here = lambda m: (base[0], base[1], (*base[2], m))
                raw = c.mem.get(here(cap)); s.ask(c, 'regrow', e, False if raw is None else v.n - raw)
                for m in lim:
                    now = c.mem.get(here(m)); good = now is not None and (m == cap or now is before[m])
                    for d, l in s.ev(c, u.subst(own[m].notes['atmost'], sib)): s.ask(d, 'regrow', (m, e), l - now if good else False)
                s.spoil(c, member=x[2]); r.append((c, p(0)))
        return r
    def has_bits(s, t): return any('bits' in q.notes or s.u.real(q).kind in ('struct', 'union') and s.has_bits(q) for q in s.u.members(t).values())
    def fill(s, st, y, keep=False):
        """(struct){...}: what its notes ask for."""
        u = s.u; sts = [st]; t = y[1]
        if not u.holds(t, 'ptr') and not keep:
            def go(v, sts):
                for _, x in v: sts = go(x[1], sts) if x[0] == 'init' else [b for a in sts for b in s.run(a, x)]
                return sts
            return go(y[2], sts)
        def scalars(t, v, at, a):
            m = u.members(t); order = list(m); i = 0
            for ds, x in v:
                if ds: i = order.index(ds[0])
                q = m[order[i]]; pl = (at[0], at[1], (*at[2], order[i]))
                if x[0] == 'init': yield from scalars(q, x[1], pl, a)
                elif q.kind != 'ptr': yield pl, x, s.it(q)
                i += 1
        def missing(t, at):
            for m, q in u.members(t).items():
                if u.real(q).kind == 'struct': yield from missing(q, (at[0], at[1], (*at[2], m)))
                elif u.real(q).kind == 'int': yield at[0], at[1], (*at[2], m)
        u.scope.append({'v_': t}); at = ('&v_', (), ())
        for pl in missing(t, at): st.mem[pl] = p(0)
        for pl, x, w in scalars(t, y[2], at, st):
            n = []
            for a in sts:
                for b, v in s.ev(a, x): b = b.copy(); b.mem[pl] = s.fit(b, v, w); n.append(b)
            sts = n
        for pl, q, own, x in list(u.leaves(t, y[2], ('id', 'v_'))):
            n = []
            for a in sts:
                for b, v in s.ptr(a, x):
                    b = b.copy(); v = s.turn(b, v, q, x)
                    if 'opt' in q.notes and v.null: n.append(b); continue
                    for c, l in s.ev(b, u.subst(q.notes['count'], {m: ('mem', own, m) for m in u.members(u.typ(own))}) if 'count' in q.notes else ('num', '1')): 
                        s.ask(c, 'fit', pl, v.n - l); s.ask(c, 'inner', pl, not v.path and not (isinstance(v.root, tuple) and v.root[0] == 'in')); n.append(c)
                        plain = not u.real(q).to.const and 'each' not in q.notes and u.real(u.real(q).to).kind in ('int', 'void')
                        if plain: s.ask(c, 'each', pl, v.root not in c.gov); c.leak |= {v.root}
                        if 'each' in q.notes:
                            g = s.bound(c, q.notes['each'], 0, {m: ('mem', own, m) for m in u.members(u.typ(own))}, u.typ(own))
                            if v.root in c.gov: s.ask(c, 'each', pl, s.rule(c, v.root, g, 0)); s.ask(c, 'each', pl, s.covered(c, v.root, v.off + l, s.size(u.real(q).to)))
                            else:
                                have = c.zero0.get(v.root); z = s.size(u.real(q).to)
                                s.ask(c, 'each', pl, False if have is None or v.root in c.leak else ('and', ('ge', have - (v.off + l) * z), ('or', ('eq', l), ('ge', g - 1)))); c.gov[v.root] = g; c.zero0.pop(v.root, None); s.cover[v.root] = have if s.cover.get(v.root, have) == have else None
            sts = n
        for a in sts:                                   # new sets: empty, in a new block, apart from each other, and nobody else can write there
            mine, rest = [], []
            for pl, q, own, x in list(u.leaves(t, y[2], ('id', 'v_'))):
                uq = s.pair(u.typ(own)); r = s.ptr(a.copy(), x)
                if len(r) != 1: mine.append(None) if uq and pl[2] in uq[:2] else rest.append((None, q)); continue
                v = s.turn(r[0][0], r[0][1], q, x)
                if uq and pl[2] in uq[:2]:
                    c, l = s.ev(r[0][0], u.subst(q.notes['count'], {m: ('mem', own, m) for m in u.members(u.typ(own))}))[0]; z = s.ev(c, ('mem', own, uq[2]))[0][1]
                    mine.append((v.root, v.off, l) if c.zero(z) else None)
                else: rest.append((v.root, q))
            if not mine: continue
            roots = {z[0] for z in mine if z}
            good = None not in mine and all(s.fresh_root(r) and r not in a.froz and r not in a.leak or (r, 'lit') in s.now for r in roots)
            good = good and all(z[0] != w[0] or a.can(w[1] - z[1] - z[2]) or a.can(z[1] - w[1] - w[2]) for i, z in enumerate(mine) for w in mine[:i])
            good = good and all(r is not None and r not in roots or 'fixed' in q.notes for r, q in rest); s.ask(a, 'set', y, bool(good)); a.froz |= roots
        for pl in list(u.limits(t, ('id', 'v_'))):
            for a in sts:
                for b, v in s.ev(a, pl):
                    for c, l in s.ev(b, s.most(pl)): s.ask(c, 'fitmax', pl, l - v)
        for a in sts:
            for k in [k for k in a.mem if k[0] == '&v_' and not keep]: del a.mem[k]
        u.scope.pop(); return sts
    def call(s, st, e):
        u = s.u; f = u.callee(e); args = e[2]; name = u.strip(e[1])[1]; m = {n: a for (n, _), a in zip(f.params, args)}; sts = [(st, {})]
        if 'from' in f.notes and (name in u.borrows or not u.fns[name]['body'] and u.real(u.real(f.to).to).kind != 'void'): u.no('a borrowed result, which the prover does not follow')
        for (n, t), a in zip(f.params, args):
            nx = []
            for c, got in sts:
                if u.real(t).kind == 'ptr':
                    for d, v in s.ptr(c, a): nx.append((d, {**got, n: s.turn(d, v, t, a)}))
                elif s.small(t):
                    for d, v in s.value(c, a): nx.append((d, {**got, n: v}))
                else:
                    for d, v in s.ev(c, a): nx.append((d, {**got, n: s.fit(d, v, s.it(t))}))
            sts = nx
        for (n, t), a in zip(f.params, args):
            if 'with' in t.notes: sts = [(d, g) for c, g in sts for d in s.holds(c, 'with', (n, e), u.subst(t.notes['with'], m))]
            if 'below' in t.notes:
                for c, g in sts:
                    for d, l in s.ev(c, u.subst(t.notes['below'], m)): s.ask(d, 'below', (n, e), g[n], l - g[n] - 1)
            if u.real(t).kind == 'ptr' and name != 'free' and not ('owned' in t.notes and u.real(t).to.kind == 'void'):
                nx = []
                for c, g in sts:
                    if 'opt' in t.notes and g[n].null is True: nx.append((c, g)); s.ask(c, 'arg', (n, e), True); continue
                    for d, l in s.ev(c, u.subst(t.notes['count'], m) if 'count' in t.notes else ('num', '1')): s.ask(d, 'arg', (n, e), g[n].n - l); nx.append((d, g))
                sts = nx
        for c, g in sts:
            for (n, t), a in zip(f.params, args):
                if u.real(t).kind != 'ptr' or g[n].null is True: continue
                root, const = g[n].root, u.real(t).to.const
                if 'each' in t.notes:
                    l = s.bound(c, t.notes['each'], 0, m, None); h = c.gov.get(root); s.ask(c, 'each', (n, e), False if h is None else ('ge', l - h) if const else ('eq', l - h)); s.ask(c, 'each', (n, e), s.covered(c, root, g[n].off + g[n].n, s.size(u.real(t).to)))
                elif not const and name != 'free' and 'owned' not in t.notes:       # handed over: gone from here
                     s.ask(c, 'each', (n, e), root not in c.gov)
                if 'deep' in t.notes: s.ask(c, 'fixed', (n, e), s.deep(root))
                if 'fixed' in t.notes: s.ask(c, 'fixed', (n, e), root in s.fixed or (s.local_root(root) and not any(g[k].root == root for (k, q), _ in zip(f.params, args) if k != n and u.real(q).kind == 'ptr' and not u.real(q).to.const)))
                if not const and 'owned' not in t.notes and name != 'free' and (root in s.sroots or root in c.froz or root in s.ro): s.ask(c, 'set', (n, e), False)
                if not const: c.zero0.pop(root, None)
                if not const and not (isinstance(root, str) and '#' in root): c.zero0.clear()
            if name == 'memset' and g[f.params[0][0]].off == p(0) and g[f.params[1][0]] == p(0) and s.fresh_root(g[f.params[0][0]].root): c.zero0[g[f.params[0][0]].root] = g[f.params[2][0]]
        for c, g in sts: s.close(c, e)
        if name in u.fns and u.fns[name]['stops']: return []
        quiet = name in ('__builtin_ctz',) or all(u.real(t).kind != 'ptr' or u.real(t).to.const for _, t in f.params)
        r = []
        for c, g in sts:
            c = c.copy()
            if not quiet:
                s.touch(c, f, g, args); c.recs = (); c.other = True
                for (n, t), a in zip(f.params, args):
                    if u.real(t).kind == 'ptr' and not u.real(t).to.const:
                        root = g[n].root
                        if s.local_root(root):
                            for k in [k for k in c.mem if k[0] == root and k[2][:len(g[n].path)] == g[n].path]: del c.mem[k]
                            if root[1:] in c.env and not g[n].path: c.env[root[1:]] = s.new(root, s.it(u.typ(('id', root[1:]))))
            if 'after' in f.notes:
                for d in s.when(c, u.subst(f.notes['after'], m), True): r.append((d, p(0)))
                continue
            if u.real(f.to).kind == 'void': r.append((c, p(0))); continue
            if s.small(f.to):
                d = {}
                for z, q in s.small(f.to).items(): d[z] = s.new(f'{name}.{z}', s.it(q))
                for a in s.said(c, d, f.to, u.subst(f.notes['gives'], m)) if 'gives' in f.notes else [c]: r.append((a, d))
                continue
            if u.real(f.to).kind == 'ptr':
                for null in ([True, False] if 'opt' in f.notes else [False]):
                    d = c.copy()
                    if null: r.append((d, Ptr('null', p(0), (), p(0), True))); continue
                    early = 'gives' in f.notes and 'it' not in u.names_only(f.notes['gives'])           # says nothing of the pointer: known before its length is worked out
                    for d, l in [y for z in (s.when(d, u.subst(f.notes['gives'], m), True) if early else [d]) for y in s.ev(z, u.subst(f.notes.get('count', ('num', '1')), m))]:
                        if 'gives' in f.notes and not early:
                            u.scope.append({'v_': f.to}); d.env['v_'] = q = Ptr(s.root(name), p(0), (), l, False); s.owned_roots[q.root] = 'owned' in f.notes; d = s.when(d, u.subst(f.notes['gives'], {**m, 'it': ('id', 'v_')}), True); u.scope.pop()
                            for a in d: del a.env['v_']; r.append((a, q))
                        else: q = s.root(name); s.owned_roots[q] = 'owned' in f.notes; r.append((d, Ptr(q, p(0), (), l, False)))
                continue
            if 'adds' in f.notes and '#given' in c.env:
                yes = c.copy(); r.append((c, p(0))); r += [(b, p(1)) for b in s.paid(yes, None, g[s.u.strip(f.notes['adds'][2])[1]])]; continue
            if u.real(f.to).kind == 'struct': r.append((c, p(0))); continue
            v = s.new(name, s.it(f.to))
            if name == '__builtin_ctz': c.add(v); c.add(p(31) - v)
            if 'gives' in f.notes:
                u.scope.append({'v_': f.to}); c.env['v_'] = v; o = s.when(c, u.subst(f.notes['gives'], {**m, 'it': ('id', 'v_')}), True); u.scope.pop()
                for a in o: del a.env['v_']; r.append((a, v))
            else: r.append((c, v))
        return r
    def fresh_root(s, r): return isinstance(r, str) and '#' in r and s.owned_roots.get(r, False)
    def run(s, st, e):
        """For its effects."""
        u = s.u; x = u.strip(e)
        if x[0] == 'lit': return s.fill(st, x)
        t = u.real(u.typ(e))
        if x[0] == 'call' or x[0] == 'set': return [a for a, _ in (s.call(st, x) if x[0] == 'call' else s.set(st, x))]
        if t.kind in ('ptr', 'arr'): return [a for a, _ in s.ptr(st, e)]
        if t.kind in ('struct', 'union'): return [a for a, _ in s.lval(st, e)]
        return [a for a, _ in s.ev(st, e)]
    # ---- several states as one
    def shape(s, a, moving=()): return tuple((n, v.key()) if isinstance(v, Ptr) else (n, v.const() if (s.fine or s.constant(n)) and n not in moving and v.const() in (0, 1) else None) for n, v in sorted(a.env.items())), tuple(sorted(a.nulls.items(), key=str))
    def constant(s, n):
        for z in reversed(s.u.scope):
            if n in z: return z[n].const
        return False
    def tidy(s, sts, most=None):
        sts = [a for a in sts if not a.dead]; seen, r = {}, []
        for a in sts:
            k = (s.shape(a), tuple((n, v.key()) for n, v in sorted(a.env.items()) if isinstance(v, P)), frozenset(a.facts), a.cl)
            if k not in seen: seen[k] = 1; r.append(a)
        if len(r) <= (most or s.MOST): return r
        g = {}
        for a in r: g.setdefault(s.shape(a), []).append(a)
        return [s.join(v) for v in g.values()]
    def common(s, sts):
        f = tuple(dict.fromkeys(x for o in sts for x in o.facts))       # what any of them says, if it holds in all
        for o in sts: f = tuple(x for x in f if x in o.facts or prove(o.facts, x))
        return f
    def join(s, sts):
        if len(sts) == 1: return sts[0]
        for o in sts: s.close(o, ('join',))
        a = St(); a.facts = s.common(sts); a.nulls = dict(sts[0].nulls); a.cl = tuple(c for c in dict.fromkeys(c for o in sts for c in o.cl) if all(c in o.cl or o.shows(c) for o in sts)); a.ne = tuple(c for c in sts[0].ne if all(c in o.ne for o in sts)); a.known = frozenset.intersection(*[o.known for o in sts])
        s.merge(a, sts); a.mem = {k: v for k, v in sts[0].mem.items() if all(o.mem.get(k) == v for o in sts)}; moved = {}
        for n, v in sts[0].env.items():
            if isinstance(v, Ptr) or all(o.env[n] == v for o in sts): a.env[n] = v
            else: a.env[n] = moved[n] = s.anew(n)
        for rel in s.guesses(a, moved):
            if all(o.can(s.put(rel, moved, o)) for o in sts): a.add(rel)
        return a
    def put(s, rel, moved, o):
        """rel with the values that o has for the variables that moved"""
        m = {next(iter(v.t))[0]: o.env[n] for n, v in moved.items()}; r = p(0)
        for k, c in rel.t.items():
            x = p(c)
            for y in k: x = x * (m[y] if y in m else P({(y,): 1}))
            r = r + x
        return r
    def guesses(s, a, moved):
        pool = [p(0), p(1), p(2), p(2**32 - 1), p(2**33 - 2)]
        for n, v in a.env.items():
            w = v.n if isinstance(v, Ptr) else v
            if n not in moved and w not in pool and sum(map(len, w.t)) <= 6: pool.append(w)
        for v in s.per.values():
            if v not in pool: pool.append(v)
        r = []
        for n, v in moved.items():
            for t in [*pool, *[w for m, w in moved.items() if m != n]]: r += [t - v - 1, v - t - 1, t - v, v - t]
        return list(dict.fromkeys(r))
    def kept(s, c, a, moved):
        names = {y for n, v in a.env.items() if n not in moved for w in [v.n if isinstance(v, Ptr) else v] for y in w.syms()} | {y for v in (*s.per.values(), *s.quot.values()) for y in v.syms()}
        return [f for f in c.facts if f.syms() <= names]
    def arrive(s, a, c):
        """What a round changed about the memory counts for the start of the loop as well"""
        mem = {k: v for k, v in a.mem.items() if s.local_root(k[0]) or c.mem.get(k) == v}; lost = len(mem) < len(a.mem); a.mem = mem
        old = len(a.zero0), len(a.leak), dict(a.gov); held = {w.root for w in a.env.values() if isinstance(w, Ptr)}
        a.zero0 = {k: v for k, v in a.zero0.items() if c.zero0.get(k) == v}; a.leak |= c.leak; now = a.froz; a.froz |= c.froz
        for k, v in c.gov.items():
            if k in a.gov:
                if a.gov[k] != v: a.gov[k] = None
            elif k in held or isinstance(k, str) and '#' in k and s.owned_roots.get(k): a.gov[k] = None
        return old != (len(a.zero0), len(a.leak), a.gov) or now != a.froz or lost
    def anew(s, n): return fresh('given', 0, 2**70) if n == '#given' else s.new(n, s.mt[n]) if n in s.mt else s.new(n, s.it(s.u.typ(('id', n))))
    def sums(s, o, moved):
        """Two that move together: what they add up to stays, or how far apart they are"""
        m = [n for n in moved if isinstance(o.env.get(n), P)]; r = []
        for i, x in enumerate(m):
            for y in m[:i]:
                for k in (1, -1): d = moved[x] + moved[y] * k - (o.env[x] + o.env[y] * k); r += [d, -d]
        return r
    def add_all(s, b, inv):
        """Only those that say something new"""
        for r in inv:
            if not b.can(r): b.add(r)
    def loop(s, sts, body, ids):
        """body(states) gives (states at the end of a round, states that left)."""
        u = s.u; sts = [a for a in sts if not a.dead];
        if not sts: return []
        ids = set(ids) | {n for n in sts[0].env if n in s.ghosts or '.' in n and n.split('.')[0] in ids}
        for a in sts: s.close(a, ('loop',))
        rec, s.rec = s.rec, False; heads = {}; base = {}
        def key(a): return s.shape(a, ids)
        g = {}
        for a in sts: g.setdefault(key(a), []).append(a)
        common = s.common(sts); keep = lambda a: {k: v for k, v in a.mem.items() if s.local_root(k[0]) and k[0][1:] not in ids and k[0][1:] not in s.exposed}
        def head(k, v, first):
            a = St(); o = v[0]; a.facts = s.common(v) if first else common; a.nulls = dict(o.nulls); moved = {}
            a.known = frozenset(x for x in o.known if all(x in q.known for q in v)) if first else frozenset.intersection(*[q.known for q in sts])
            a.cl = tuple(c for c in v[0].cl if all(c in q.cl for q in v)) if first else ()
            a.mem = {x: y for x, y in o.mem.items() if all(q.mem.get(x) == y for q in v) and (x in keep(o) or not s.local_root(x[0]))} if first else {}
            s.merge(a, v if first else [*v, *sts]); a.other = True
            for n, w in o.env.items():
                if isinstance(w, Ptr): a.env[n] = w
                elif n in ids or any(q.env[n] != w for q in v): a.env[n] = moved[n] = s.anew(n)
                else: a.env[n] = w
            old = () if first else s.kept(v[0], a, moved)           # each has to hold whenever this case comes up again
            inv = [r for r in dict.fromkeys([*old, *(s.sums(o, moved) if first else ()), *s.guesses(a, moved)]) if all(q.can(s.put(r, moved, q)) for q in v)]; heads[k] = [a, moved, inv]
        for k, v in g.items(): head(k, v, True)
        done = {}                               # a case is done again only if it knows less than then: what it gives was held against more
        for _ in range(40):
            again = False
            for k in list(heads):
                a, moved, inv = heads[k]; b = a.copy()
                now = len(inv), len(a.mem), len(a.zero0), len(a.leak), len(a.froz), tuple(sorted(map(str, a.gov.items())))
                if done.get(k) == now: continue
                done[k] = now
                s.add_all(b, inv)
                for c in body([b])[0]:
                    s.close(c, ('round',))
                    if c.dead: continue
                    c.env = {n: v for n, v in c.env.items() if n in a.env}; q = key(c)
                    if q not in heads:
                        if len(heads) > 40: u.no('too many cases in a loop')
                        head(q, [c], False); again = True; continue
                    if s.arrive(heads[q][0], c): again = True
                    h = heads[q]; left = [r for r in h[2] if c.can(s.put(r, h[1], c))]
                    if len(left) < len(h[2]): h[2] = left; again = True
            if not again: break
        else: u.no('a loop that does not settle')
        s.rec = rec; out = []
        for a, moved, inv in heads.values():
            b = a.copy()
            s.add_all(b, inv)
            ends, gone = body([b]); out += gone
            for c in ends: s.close(c, ('round',))
        return out
    # ---- statements
    def ids(s, x): return ({'#given'} if any(y[0] == 'call' and 'adds' in s.u.callee(y).notes for y in s.u.walk(x)) else set()) | {f'{s.u.strip(s.u.strip(y[2])[1])[1]}.{s.u.strip(y[2])[2]}' for y in s.u.walk(x) if (y[0] in ('set', 'post') or y[0] == 'un' and y[1] in ('++', '--')) and s.u.strip(y[2])[0] == 'mem' and s.u.strip(s.u.strip(y[2])[1])[0] == 'id'} | {s.u.strip(y[2])[1] for y in s.u.walk(x) if (y[0] in ('set', 'post') or y[0] == 'un' and y[1] in ('++', '--', '&')) and s.u.strip(y[2])[0] == 'id'}
    def block(s, sts, body):
        o = Out(); s.u.scope.append({})
        for x in body:
            if x[0] == 'label': sts = sts + o.jump.pop(x[2], [])
            if x[0] == 'case' and s.switch is not None: sts = sts + s.switch(x[2])
            sts = s.tidy(sts); sts, q = s.do(sts, x); o.take(q)
        names = s.u.scope.pop()
        for v in (sts, o.brk, o.cont, *o.jump.values()):
            for a in v:
                for n in names: a.env.pop(n, None); [a.env.pop(k) for k in list(a.env) if k.startswith(n + '.')]; [a.mem.pop(k) for k in list(a.mem) if k[0] == '&' + n]
        return s.tidy(sts), o
    def do(s, sts, x):
        k, s.w = x[0], x[1]; w = x[1]; o = Out(); u = s.u
        if k in ('empty', 'label', 'case'): return sts, o
        if k == 'block': old, s.switch = s.switch, None; r = s.block(sts, x[2]); s.switch = old; return r
        if k == 'expr': return [b for a in sts for b in s.run(a, x[2])], o
        if k == 'break': o.brk = sts; return [], o
        if k == 'continue': o.cont = sts; return [], o
        if k == 'goto': o.jump[x[2]] = sts; return [], o
        if k == 'if':
            yes = [b for a in sts for b in s.when(a, x[2], True)]; no = [b for a in sts for b in s.when(a, x[2], False)]
            old, s.switch = s.switch, None; r, q = s.scoped(yes, x[3]); o.take(q)
            if x[4]: no, q = s.scoped(no, x[4]); o.take(q)
            s.switch = old; return r + no, o
        if k in ('while', 'for'):
            u.scope.append({}); c, step, body = (x[2], None, x[3]) if k == 'while' else (x[3], x[4], x[5])
            if k == 'for': sts, _ = s.do(sts, x[2])
            jump = Out(); old, s.switch = s.switch, None
            def once(v):
                s.w = w; go = [b for a in v for b in s.when(a, c, True)] if c else v; left = [b for a in v for b in s.when(a, c, False)] if c else []
                f, q = s.scoped(s.tidy(go), body); s.w = w; f = s.tidy(f + q.cont)
                if s.rec: jump.take(q, False)
                if step: f = [b for a in f for b in s.run(a, step)]
                return f, left + q.brk
            r = s.loop(s.tidy(sts), once, s.ids((c or (), step or (), body))); s.switch = old; names = u.scope.pop(); o.take(jump)
            for v in (r, *o.jump.values()):
                for a in v:
                    for n in names: a.env.pop(n, None); [a.env.pop(k) for k in list(a.env) if k.startswith(n + '.')]
            return s.tidy(r), o
        if k == 'switch':
            vals = [(b, v) for a in sts for b, v in s.ev(a, x[2])]; every = [s.const(y[2]) for y in x[3][2] if y[0] == 'case' and y[2]]
            if any(y[0] == 'case' for z in x[3][2] if z[0] != 'case' for y in u.walk(z)): u.no('a case inside a block')
            def enter(c):
                r = []
                for a, v in vals:
                    b = a.copy()
                    if c is None: [b.assume(('ne', v - z)) for z in every]
                    else: b.assume(('eq', v - s.const(c)))
                    if not b.settle().dead: r.append(b)
                return r
            old, s.switch = s.switch, enter; f, q = s.block([], x[3][2]); s.switch = old; f = f + q.brk; q.brk = []; o.take(q)
            if not any(y[0] == 'case' and y[2] is None for y in x[3][2]): f += enter(None)
            return f, o
        if k == 'return':
            if x[2] is None:
                for a in sts: s.close(a, ('end',)); s.after(a)
                return [], o
            r, notes = u.real(s.fn['t'].to), s.fn['t'].notes
            for a in sts:
                if r.kind == 'ptr':
                    for b, v in s.ptr(a, x[2]):
                        s.close(b, ('end',)); [s.ask(z, 'retlen', x[2], True if v.null and 'opt' in notes else s.turn(z, v, r, x[2]).n - l) for z, l in s.ev(b, notes.get('count', ('num', '1')))]
                        if 'gives' in notes: u.scope.append({'v_': s.fn['t'].to}); b = b.copy(); b.env['v_'] = v; s.holds(b, 'gives', x[2], u.subst(notes['gives'], {'it': ('id', 'v_')})); u.scope.pop()
                    continue
                if s.small(r):
                    for b, d in s.value(a, x[2]):
                        s.close(b, ('end',))
                        if 'gives' in notes: s.said(b.copy(), d, s.fn['t'].to, notes['gives'], 'gives', x[2])
                    continue
                for b, v in (s.ev(a, x[2]) if s.it(r) != (1, False) else s.truth(a, x[2]) if not u.isptr(x[2]) else []):
                    s.close(b, ('end',)); s.adds(b, v, x[2])
                    if 'gives' in notes:
                        u.scope.append({'v_': r}); b.env['v_'] = s.fit(b, v, s.it(r)); s.holds(b, 'gives', x[2], u.subst(notes['gives'], {'it': ('id', 'v_')})); u.scope.pop()
            return [], o
        if k == 'decl':
            for name, t, init in x[2]:
                r = u.real(t); n = []
                if any(name in a.env for a in sts) or any(name in z for z in u.scope[:-1]): u.no(f'{name} hides another variable')
                if r.kind == 'ptr': u.scope[-1][name] = T('ptr', t.to if t.kind == 'ptr' else r.to)
                for a in sts:
                    if r.kind == 'ptr':
                        for b, v in (s.ptr(a, init) if init else [(a, Ptr('null', p(0), (), p(0), True))]):
                            b = b.copy(); v = s.turn(b, v, t, init) if init else v; b.env[name] = v
                            if s.rec: k2 = (*s.w, s.name, 'whole', name); s.ok[k2] = s.ok.get(k2, True) and b.can(v.n - 1)
                            n.append(b)
                    elif r.kind == 'int':
                        if init:
                            for b, v in (s.truth(a, init) if s.it(t) == (1, False) else s.ev(a, init)): b = b.copy(); b.env[name] = s.fit(b, v, s.it(t)); n.append(b)
                        else: a.env[name] = s.new(name, s.it(t)); n.append(a)
                    elif s.small(t) and name not in s.exposed and not (init and s.pops(init)):
                        for b, d in (s.value(a, ('lit', t, init[1]) if init[0] == 'init' else init) if init else [(a, dict.fromkeys(s.small(t), p(0)))]): b = b.copy(); s.put_in(b, name, t, d); n.append(b)
                    elif init and init[0] == 'init':
                        q = [a]
                        def go(v, q):
                            for _, y in v: q = go(y[1], q) if y[0] == 'init' else [c for b in q for c in s.run(b, y)]
                            return q
                        n += go(init[1], q)
                    elif init and s.pops(init):
                        u.scope[-1][name] = t
                        for b in s.run(a, init): n += s.given(b, u.subst(s.fills[s.pops(init)], {'it': ('id', name)}))
                    elif init: n += s.run(a, init)
                    else: n.append(a)
                sts = n; u.scope[-1][name] = u.scope[-1].get(name, t)
                if 'budget' in t.notes:
                    if init is None or u.strip(init) != ('num', '0'): u.no('ALLOWANCE belongs to a counter that starts at 0')
                    s.budget(s.budget_later)
                    for a in sts: a.env['#given'] = p(1)
            return sts, o
        u.no(k)
    def pushes(s, x):
        x = s.u.strip(x)
        if x[0] != 'at': return None
        a, i = s.u.strip(x[1]), s.u.strip(x[2])
        if a[0] == 'id' and i[0] == 'post' and i[1] == '++' and s.u.strip(i[2])[0] == 'id': k = (a[1], s.u.strip(i[2])[1]); return k if k in s.fills else None
    def pops(s, x):
        x = s.u.strip(x)
        if x[0] != 'at': return None
        a, i = s.u.strip(x[1]), s.u.strip(x[2])
        if a[0] == 'id' and i[0] == 'un' and i[1] == '--' and s.u.strip(i[2])[0] == 'id': k = (a[1], s.u.strip(i[2])[1]); return k if k in s.fills else None
    def stacks(s, body):
        """FILLS(stack, rule) on its counter: what is below the counter follows the rule. Only stack[n++] = literal and T x = stack[--n] may touch either."""
        u = s.u; s.fills = {}; params = dict(s.fn['t'].params); all_ = list(u.walk(body))
        for x in all_:
            if x[0] == 'decl':
                for name, t, init in x[2]:
                    if 'fills' not in t.notes: continue
                    f = t.notes['fills']; a = u.strip(f[1])[1] if f[0] == 'comma' else None
                    if a not in params or init is None or u.strip(init) != ('num', '0'): u.no('FILLS(array, rule) belongs to a counter that starts at 0')
                    s.fills[a, name] = f[2]
        if len({a for a, _ in s.fills}) != len(s.fills) or len({n for _, n in s.fills}) != len(s.fills): u.no('two rules for one stack')
        for (a, n), c in s.fills.items():
            fine = [x for x in all_ if x[0] == 'set' and x[1] == '=' and s.pushes(x[2]) == (a, n)]; pop = [i for x in all_ if x[0] == 'decl' for _, _, i in x[2] if i and s.pops(i) == (a, n)]
            uses = sum(1 for x in all_ if x == ('id', a)); moves = sum(1 for x in all_ if x[0] in ('set', 'post', 'un') and (x[0] != 'un' or x[1] in ('++', '--', '&')) and u.strip(x[2]) == ('id', n))
            if uses != len(fine) + len(pop) or moves != len(fine) + len(pop): u.no(f'{a} or {n} is used in another way than FILLS allows')
            el = u.real(params[a]).to; ms = u.members(el); free = u.names_only(c) - set(ms) - {'it'}
            if free & s.changed_ids: u.no('a rule about something that changes')
            kinds = {s.it(ms[y[2]]) for y in u.walk(('expr', 0, c)) if y[0] == 'mem' and u.strip(y[1]) == ('id', 'it')}
            def reach(t, seen):
                r = u.real(t)
                if r.kind == 'ptr':
                    q = u.real(r.to)
                    if r.to.const: return False
                    if q.kind == 'void' or q.kind == 'int' and s.it(q)[0] == 8: return True
                    return q.kind == 'struct' and (q.text == u.real(el).text or q.text not in seen and any(reach(z, seen | {q.text}) for z in u.members(q).values()))
                return False
            for k, t in params.items():
                r = u.real(t)
                if k != a and (reach(t, set()) or r.kind == 'ptr' and not r.to.const and u.real(r.to).kind == 'int' and s.it(r.to) in kinds): u.no(f'{k} could write into {a}')
    def after(s, a):
        n = s.fn['t'].notes.get('after')
        if n:
            if s.u.names_only(n) & s.changed_ids: s.u.no('AFTER about something that changes')
            s.holds(a.copy(), 'after', ('end',), n)
    def scoped(s, sts, x): return s.block(sts, x[2] if x[0] == 'block' else [x])
    def go(s):
        u = s.u; f = s.fn; s.mt, s.ghosts = {}, set(); s.deeps = {n + '*' for n, t in f['t'].params if 'deep' in t.notes and u.real(t).to.const}; s.arrs, s.special, s.switch = {}, {}, None; s.owned_roots = {}; s.cover = {}; s.sroots, s.setn, s.ro, s.now = {}, {}, set(), set(); s.fixed = {n + '*' for n, t in f['t'].params if 'fixed' in t.notes and u.real(t).to.const}; s.w = (f['file'], f['tok'].line); st = St(); u.fn = f; u.scope = [dict(f['t'].params)]; sts = [st]
        body = u.ast(s.name); s.stacks(body); s.entry = {}; s.pay = None; s.exposed = {u.strip(y[2])[1] for y in u.walk(body) if y[0] == 'un' and y[1] == '&' and u.strip(y[2])[0] == 'id'}
        for n, t in f['t'].params:
            r = u.real(t)
            if r.kind == 'int': st.env[n] = s.entry[n] = s.new(n, s.it(t))
            elif r.kind == 'ptr': st.env[n] = Ptr(n + '*', p(0), (), p(1), False)
            elif s.small(t) and n not in s.exposed: s.put_in(st, n, t, {m: s.new(f'{n}.{m}', s.it(q)) for m, q in s.small(t).items()})
            else: u.no('a struct as a parameter')
            if r.kind == 'ptr' and u.real(r.to).kind == 'struct' and n not in s.changed_ids and not {'opt', 'count'} & set(t.notes):
                for m, q in u.structs.get(u.real(r.to).text, {}).items():
                    if 'grows' in q.notes: k = f'#{n}*.{m}'; s.ghosts.add(k); s.mt[k] = s.it(q); st.env[k] = s.new(k, s.it(q))
        for n, t in f['t'].params:                                 # limits that need no length come first: the lengths may depend on them
            if 'with' in t.notes and u.real(t).kind in ('int', 'ptr'):
                hold = {k: st.env.pop(k) for k, q in f['t'].params if 'count' in q.notes or 'opt' in q.notes}
                try: z = s.given(sts[0].copy(), t.notes['with'])
                except Refuse: z = []
                st.env.update(hold)
                if len(z) == 1: z[0].env = {k: hold.get(k, z[0].env.get(k)) for k in st.env}; st = z[0]; sts = [st]
        for n, t in f['t'].params:                                 # lengths, once everything has a name
            if u.real(t).kind != 'ptr': continue
            nx = []
            for a in sts:
                if 'opt' in t.notes: b = a.copy(); b.env[n] = Ptr('null', p(0), (), p(0), True); nx.append(b)
                if 'count' in t.notes:
                    for c, l in s.ev(a, t.notes['count']): c = c.copy(); c.env[n] = Ptr(n + '*', p(0), (), l, False if 'opt' in t.notes else None); nx.append(c)
                else: nx.append(a)
                if 'in' in t.notes:
                    w = u.strip(t.notes['in'])
                    for c in nx:
                        for d, q in s.ptr(c, w): i = fresh('index', 0, 2**64 - 1); d.add(q.n - i - 1); d.env[n] = Ptr(q.root, i, (), p(1), False)
            sts = nx
        for n, t in 2 * f['t'].params:                             # twice: the limits may come after what needs them
            if 'below' in t.notes: sts = [b for a in sts for b in s.when(a, ('bin', '<', ('id', n), t.notes['below']), True)]
            if 'with' in t.notes: sts = [b for a in sts for b in s.given(a, t.notes['with'])]
            if 'each' in t.notes:
                for a in sts:
                    if a.env[n].null is not True: a.gov[n + '*'] = s.bound(a, t.notes['each'], 0, {}, None)
            if 'in' in t.notes: s.ok[(*s.w, s.name, 'whole', n)] = True
        s.ok = {k: v for k, v in s.ok.items() if k[3] == 'whole'}
        s.budget_later = body; ends, o = s.block(sts, body[2])
        for a in ends: s.close(a, ('end',)); s.after(a)
        if o.jump or o.brk or o.cont: u.no('a goto backwards')
        return s.ok

U_, ARGS = None, None
PART = bool(os.environ.get('PART'))                 # goes on when functions are refused, to see how far it is. Never PROVED then
def begin(path, flags):
    global U_
    U_ = strict2.convert(Path(path), flags, PART); U_[2].sizes = {}
def work(job):
    name, fine = job; u = U_[2]; t = time.time(); w = Walk(u, name, fine); arith.LIMIT = 4 * 10**6 if fine else 4 * 10**7; arith.STATS['steps'] = 0; arith.CACHE.clear()
    try: r = w.go(); return name, r, u.sizes, '', time.time() - t
    except arith.TooMuch: return name, {}, u.sizes, f'{w.w[0]}:{w.w[1]}: more than {arith.LIMIT} steps', time.time() - t
    except Refuse as e: return name, {}, u.sizes, f'{w.w[0]}:{w.w[1]}: {str(e).split(": ", 1)[-1]}', time.time() - t

def main(path, flags, show=True):
    text, errors, u, done = strict2.convert(Path(path), flags, PART)
    if errors and not PART: return 'REFUSED', errors
    t0 = time.time(); ok, stopped, sizes, times = {}, [], {}, {}
    jobs = [(n, fine) for fine in (False, True) for n in sorted(done) if n not in u.refused]
    if os.environ.get('ONLY'): jobs = [j for j in jobs if j[0] == os.environ['ONLY']]; done = {j[0]: 1 for j in jobs}      # for tests: the rest stays unproved
    def take(results):
        seen = {}
        for n, r, z, why, t in results:         # two walks, each a proof by itself: cases kept together, and apart
            sizes.update(z); times[n] = max(t, times.get(n, 0)); seen.setdefault(n, []).append(why)
            for k, v in r.items(): ok[k] = ok.get(k, False) or v
        stopped.extend(f'{w[0]}  [{n}: the prover stops here]' for n, w in seen.items() if all(w))
    if len(done) < 4: begin(path, flags); take(map(work, jobs))
    else:
        with ProcessPoolExecutor(8, initializer=begin, initargs=(path, flags)) as ex: take(ex.map(work, jobs))
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / 'x.c'; c.write_text(text + ''.join(f'\n_Static_assert(sizeof({k}) == {v}, "size");' for k, v in sizes.items()), encoding='utf-8', newline='\n')
        r = subprocess.run(['gcc', '-c', '-DPROVE', '-fwrapv', '-fno-strict-aliasing', '-ftrivial-auto-var-init=zero', '-fmax-errors=0', *flags, '-fno-aggressive-loop-optimizations', '-fno-delete-null-pointer-checks', '-fno-builtin-malloc', '-fno-builtin-calloc', '-fno-builtin-free', str(c), '-o', d + '/x.o'], capture_output=True, text=True, encoding='utf-8')
    gcc = {int(x) for x in re.findall(r"call to '?.?fail_(\d+)", r.stderr)}
    if r.returncode and not gcc or 'static assertion' in r.stderr: return 'FAILED', [r.stderr[-1500:]]
    gcc |= u.ours; own = {k: v for k, v in ok.items() if k[3] in ('each', 'inner', 'fills', 'fixed', 'set', 'adds', 'grows', 'regrow', 'after', 'elem')}
    noted = [1 for f in u.fns.values() if f['body'] for _, q in f['t'].params if {'each', 'fixed'} & set(q.notes)] or any({'each'} & set(q.notes) for z in u.structs.values() for q in z.values()) or '__fills__' in text
    lost0 = bool(stopped)                    # its own questions were not all asked
    asked = {v[-1] for v in u.log.values()}; lost = [k for k, v in ok.items() if not v and k not in asked and k[3] in ('gives', 'with', 'below', 'arg', 'fit', 'fitmax', 'at', 'add', 'setmax', 'post', 'retlen', 'div', 'when')]      # a no that nobody would hear about
    stopped += [f'{k[0]}:{k[1]}: a {k[3]} that fails was never asked  [{k[2]}]' for k in lost]
    def ours(k):
        key = u.log[k][-1]
        if key in ok: return ok[key]
        q = key[-1] if key else None; return bool(key) and key[3] == 'at' and isinstance(q, tuple) and q[0] == 'at' and q[2] == ('num', '0') and ((q[1][0] == 'un' and q[1][1] == '&') or (q[1][0] == 'id' and q[1][1] in u.firm.get(key[2], ())))
    left = [k for k in sorted(gcc) if not ours(k)]; mine = [k for k in u.log if not ours(k)]; lines = []
    for k in left:
        f, l, fn, kind, i, n, key = u.log[k]; i, n = re.sub(r'\s+', ' ', i), re.sub(r'\s+', ' ', n)
        lines.append(f'UNPROVED {f}:{l} [{fn}] ' + (f'{i[:140]} < {n[:100]}' if kind == 'index' else f'{i[:140]} <= {n[:100]}' if kind != 'needs' else i[:200]) + ('' if key in ok else '   (never reached)'))
    bad = sorted((k for k, v in own.items() if not v), key=str); lines += [f'UNPROVED {k[0]}:{k[1]} [{k[2]}] ' + {'each': 'values may not be below what EACH says', 'inner': 'keeps the address of a part of something', 'fills': 'what is pushed may break the rule of FILLS', 'fixed': 'may be written while it is UNTOUCHED', 'set': 'may break UNIQUE: something could be in there twice', 'adds': 'may say that something is new when it is not', 'grows': 'may get smaller, against GROWS', 'regrow': 'the new memory and its length may not fit together', 'after': 'what AFTER says may not be so', 'elem': 'a pointer out of an array that may change'}[k[3]] for k in bad]; left = [*left, *bad] + [0] * lost0
    lines = list(dict.fromkeys(lines))
    lines = [f'REFUSED {x}' for x in errors] + lines
    return 'PROVED' if not left and not lost and not errors else 'UNPROVED', [*stopped, *lines, f'{len(own)} questions of its own, {len(bad)} not proved.', f'{len(u.log)} questions: GCC alone leaves {len(gcc)}, the prover alone {len(mine)}, both together {len(left)}. {time.time() - t0:.0f} s; slowest: ' + ', '.join(f'{n} {t:.0f} s' for n, t in sorted(times.items(), key=lambda x: -x[1])[:4])]

if __name__ == '__main__':
    verdict, lines = main(sys.argv[1], sys.argv[2:]); print('\n'.join(lines)); print(verdict); raise SystemExit(verdict != 'PROVED')

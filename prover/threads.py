"""Threads for crust: what a job may contain, what the code in a thread may touch, and which mutex is locked where.

No two threads may use the same memory while one of them writes it. That holds because, in all that a thread runs:
  * globals and statics are only named when they are constant, _Atomic, a mutex, or GUARDED by one (races)
  * a job reaches memory through its own pointers only (Jobs): what it may write, no other job reaches; asked once, before the threads start
  * what jobs may share and still write is a struct of _Atomic numbers and members GUARDED by a mutex in it, used only while that is locked (Locks)
  * what is GUARDED owns all it leads to (whole), and a pointer into it is dead after unlock() (Owners.gate, in strict2.py)
"""
import re
class Wrong(Exception): pass
DENY = {'strerror', 'getenv', 'rand', 'srand', 'system', 'exit', 'perror'}
ATOMS = {'__atomic_fetch_add', '__atomic_fetch_sub', '__atomic_fetch_and', '__atomic_fetch_or', '__atomic_fetch_xor', '__atomic_exchange_n', '__atomic_compare_exchange_n'}
WAIT, TIME = {'__wait_on__': 2, '__wait_until__': 3}, '__time_ms__'      # how many arguments
SLEEP = {*WAIT, '__wake_one__', '__wake_all__'}
WORDS = {'__parallel__', '__lock__', '__unlock__', TIME} | SLEEP | ATOMS
MUTEX, CONDITION = 'struct mutex_', 'struct condition_'
OURS = {'par_nap_', 'par_rouse_', 'par_pause_', 'par_time_', 'par_wait_until_', 'par_spin_', 'par_next_', 'par_take_', 'par_give_', 'par_asleep_', 'par_awake_', 'par_ask_', 'par_go_', 'par_lock_', 'par_unlock_', 'par_thread_', 'par_work_', 'par_doze_', 'par_wake_', 'par_rest_', 'par_extra_', 'par_second_', 'par_help_', 'par_wait_on_', 'par_enter_', 'par_leave_'}      # in parallel_run.h

# ---- types
def over(u, t):
    """The type and what it is another name for."""
    yield t
    while t.kind == 'named' and t.text in u.typedefs: t = u.typedefs[t.text]; yield t
def noted(u, t, n): return any(n in q.notes for q in over(u, t))
def islock(u, t): return u.real(t).kind == 'struct' and u.real(t).text == MUTEX
def ismutex(u, t): return u.real(t).kind == 'struct' and u.real(t).text in (MUTEX, CONDITION)      # or a condition: the same rules
def atomic(u, t):
    r = u.real(t); return noted(u, t, 'atomic') or r.kind == 'arr' and atomic(u, r.to)
def shares(u, t, seen=()):
    """Has a mutex, an _Atomic or something GUARDED in it: may never be written, copied or looked at as a whole."""
    r = u.real(t)
    if ismutex(u, t) or noted(u, t, 'atomic') or noted(u, t, 'guarded'): return True
    if r.kind == 'arr': return shares(u, r.to, seen)
    return r.kind in ('struct', 'union') and r.text not in seen and any(shares(u, q, (*seen, r.text)) for q in u.structs.get(r.text, {}).values())
def sync(u, t):
    """Any number of threads may use it at the same time."""
    r = u.real(t)
    if ismutex(u, t) or noted(u, t, 'guarded'): return True
    if r.kind == 'arr': return sync(u, r.to)
    if r.kind == 'int': return (noted(u, t, 'atomic') or r.const) and not noted(u, t, 'bits')
    return r.kind == 'struct' and bool(u.structs.get(r.text)) and all(sync(u, q) for q in u.structs[r.text].values())
def whole(u, t, seen=()):
    """May be GUARDED: numbers, and memory that it owns itself, all the way down. So whoever has not locked the mutex has no way to it."""
    r = u.real(t)
    if r.kind == 'ptr':
        if {'from', 'stays'} & set(t.notes): return False
        if 'owned' not in t.notes: return 'text' in t.notes and u.real(r.to).const
        return u.real(r.to).text.startswith('system type') or whole(u, r.to, seen)
    if ismutex(u, t) or noted(u, t, 'atomic') or r.text.startswith('system type'): return False
    if r.kind == 'arr': return whole(u, r.to, seen)
    if r.kind in ('struct', 'union'): return r.text in seen or bool(u.structs.get(r.text)) and all(not noted(u, q, 'guarded') and whole(u, q, (*seen, r.text)) for q in u.structs[r.text].values())
    return r.kind == 'int'
def leads(u, t, seen=()):
    """Has pointers in it that can be used without a mutex."""
    r = u.real(t)
    if noted(u, t, 'guarded') or ismutex(u, t): return False
    if r.kind == 'arr': return leads(u, r.to, seen)
    if r.kind == 'struct': return r.text not in seen and any(leads(u, q, (*seen, r.text)) for q in u.structs.get(r.text, {}).values())
    return u.holds(t, 'ptr')
def shape(u):
    """What is wrong with the structs and globals that say something about threads."""
    def one(where, m, t, among):
        if noted(u, t, 'guarded'):
            g = next(q.notes['guarded'] for q in over(u, t) if 'guarded' in q.notes); g = u.strip(g) if isinstance(g, tuple) else ('',)
            if g[0] != 'id' or g[1] not in among or not islock(u, among[g[1]]): yield f'{where}: {m} is GUARDED by something that is no mutex next to it'
            if 'count' in t.notes: yield f'{where}: {m} is GUARDED: put this pointer and its length in a struct, and make that GUARDED'
            elif u.real(t).kind == 'ptr' and among is u.globals: yield f'{where}: {m} is GUARDED: put this pointer in a struct, and make that GUARDED'
            elif not whole(u, t): yield f'{where}: {m} is GUARDED: that works for numbers, for pointers that are OWNED, and for arrays and structs of those (without a mutex or _Atomic in them)'
            elif set(t.notes) - {'guarded', 'static', 'owned', 'opt', 'text'}: yield f'{where}: {m} is GUARDED, so it can have no other note than OWNED, OPT and TEXT'
        if atomic(u, t) and set(t.notes) - {'atomic', 'static'}: yield f'{where}: {m} is _Atomic, so it can have no note, and no width in bits'
    for tag, ms in u.structs.items():
        yes = {m for m, t in ms.items() if shares(u, t)}
        for m, t in ms.items():
            yield from one(tag, m, t, ms)
            q = u.real(t)
            while q.kind == 'arr': q = u.real(q.to)
            if tag.startswith('union') and m in yes or q.kind == 'union' and any(shares(u, z) for z in u.structs.get(q.text, {}).values()): yield f'{tag}: {m}: what threads share cannot be in a union'
            for k, v in t.notes.items():
                if k != 'guarded' and isinstance(v, tuple) and yes & u.names(v): yield f'{tag}: the note of {m} depends on a number that other threads may change'
            for q in under(u, t): yield f'{tag}: {m}: {q}'
    for n, t in u.globals.items():
        yield from one('global', n, t, u.globals)
        for q in under(u, t): yield f'{n}: {q}'
        if shares(u, t) and n in u.hasinit and not (n in u.values and start(u, t, u.values[n])): yield f'{n}: what threads share starts as {{0}}, or with names: {{.limit = 5}}'
def under(u, t):
    while t.kind in ('ptr', 'arr'):
        if t.kind == 'ptr' and atomic(u, t.to): yield 'a pointer to an _Atomic number: use a pointer to the struct it is in'
        t = t.to
def T_(t): return type(t)(t.kind, t.to, t.text, t.const, t.n, t.params, {k: v for k, v in t.notes.items() if k != 'guarded'})
def start(u, t, v):
    """Whether this may be the first value of something with a mutex in it: that has to start as zero."""
    if not shares(u, t): return True
    r = u.real(t)
    if v[0] != 'init': return r.kind == 'int' or r.kind == 'ptr' and u.null(v)
    if v[1] == [] or v[1] == [([], ('num', '0'))]: return True
    if r.kind == 'arr': return all(shares(u, r.to) and x[0] == 'init' and not ds and start(u, r.to, x) for ds, x in v[1]) or not holdsmutex(u, r)
    if r.kind != 'struct' or ismutex(u, t): return False
    ms = u.structs.get(r.text, {})
    return all(len(ds) == 1 and ds[0] in ms and start(u, ms[ds[0]], x) for ds, x in v[1])
def holdsmutex(u, t):
    r = u.real(t); return ismutex(u, t) or r.kind == 'arr' and holdsmutex(u, r.to) or r.kind == 'struct' and any(holdsmutex(u, q) for q in u.structs.get(r.text, {}).values())

# ---- which mutex is locked where, and what a thread may not do
class Locks:
    """Goes over every expression of a function, by the statements they are in. All ways to one place have to have the same locked."""
    def __init__(s, u, f):
        s.u, s.f = u, f; s.race = None; s.calls = set(); s.held = frozenset(); body = f['ast']
        s.many = [n for n, _ in f['t'].params] + [n for x in u.walk(body) if x[0] == 'decl' for n, _, _ in x[2]]
        s.moved = set(u.set_ids)
        for x in u.walk(body):
            if x[0] == 'un' and x[1] == '&' and u.strip(x[2])[0] == 'id': s.moved.add(u.strip(x[2])[1])
            if x[0] == 'call' and u.strip(x[1]) == ('id', '__take__'): s.moved |= {u.strip(a)[1] for a in x[2] if u.strip(a)[0] == 'id'}
    def no(s, why): raise Wrong(why)
    def params(s, u, f):
        for n, t in f['t'].params:
            if atomic(u, t) or any(under(u, t)): s.no(f'{n}: _Atomic numbers live in a struct or a global')
            if u.real(t).kind == 'struct' and shares(u, t): s.no(f'{n}: a struct that threads share cannot be copied: use a pointer')
            for v in t.notes.values():
                if isinstance(v, tuple): s.mention(u.names(v) - {q for q, _ in f['t'].params})
    def loose(s, v):
        u = s.u; ns = u.names(v); params = {n for n, _ in s.f['t'].params}
        for n in sorted(ns):
            if n in u.globals and n not in params and (noted(u, u.globals[n], 'guarded') or noted(u, u.globals[n], 'atomic')): return n
            if any(x[0] == 'mem' and x[2] == n for x in s.parts(v)) and any(n in ms and (noted(u, ms[n], 'guarded') or atomic(u, ms[n])) for ms in u.structs.values()): return n
    def parts(s, v): return (x for x in s.u.walk(('expr', 0, v)))
    def mention(s, ns):
        for n in sorted(ns):
            if n in s.u.globals and not alone(s.u, n): s.race = s.race or f'uses {n}, which another thread may change: make it const, _Atomic or GUARDED'
    def run(s):
        s.u.scope = [dict(s.f['t'].params)]; s.w = (s.f['file'], s.f['tok'].line); s.out, s.next = [], []
        try:
            s.params(s.u, s.f)
            for t in [s.f['t'], *(t for _, t in s.f['t'].params), *(t for x in s.u.walk(s.f['ast']) if x[0] == 'decl' for _, t, _ in x[2])]:
                for k, v in t.notes.items():                       # asked when it is called, and nobody knows what is locked then
                    if k not in ('from', 'into') and isinstance(v, tuple) and s.loose(v): s.no(f'a note depends on {s.loose(v)}, which other threads may change')
            r = s.stmt(s.f['ast'])
            if r and s.held: s.no('ends with a mutex still locked')
        except Exception as e:
            if isinstance(e, Wrong) or type(e).__name__ == 'Refuse' and not str(e).startswith('@'): raise s.u.refuse(f'@{s.w[0]}:{s.w[1]}: ' + re.sub(r'^\S+:\d+: ', '', str(e)))
            raise
    def local(s, n): return any(n in z for z in s.u.scope)
    def key(s, x, name=True):
        """What a mutex, or a member that needs one, is called here: only something that stays the same."""
        x = s.u.strip(x); ms = []
        while x[0] == 'mem': ms.append(x[2]); x = s.u.strip(x[1])
        far = False
        if x[0] == 'un' and x[1] == '*': x = s.u.strip(x[2]); far = True
        elif x[0] == 'at' and s.u.strip(x[2]) == ('num', '0'): x = s.u.strip(x[1]); far = True
        if far and x[0] == 'un' and x[1] == '&': x = s.u.strip(x[2]); far = False
        if x[0] != 'id': return None
        n = x[1]; pointer = s.u.real(s.u.typ(x)).kind == 'ptr'
        if pointer != far or s.local(n) and s.many.count(n) != 1 or pointer and (n in s.moved or not s.local(n)): return None
        return (n, *reversed(ms))
    def lockof(s, e):
        x = s.u.strip(e)
        if x[0] != 'un' or x[1] != '&' or not islock(s.u, s.u.typ(x[2])): s.no('lock() and unlock() need &s->m, where m is a mutex')
        k = s.key(x[2])
        if not k: s.no('lock through a pointer variable that stays the same, as in  struct shared *s = j->s; lock(&s->m);')
        if s.u.real(s.u.typ(x[2])).const: s.no('locks something const')
        return k
    # expressions
    def look(s, e, top=True):
        u = s.u; k = e[0]
        if k == 'par': return s.look(e[1], top)
        if k in ('mem', 'at', 'id') or k == 'un' and e[1] == '*': return s.chain(e, top)
        if k == 'un' and e[1] == '&':
            x = u.strip(e[2])
            if x[0] in ('mem', 'at', 'id') or x[:2] == ('un', '*'): return s.chain(x, 'address')
            return s.look(x)
        if k == 'call':
            n = u.direct(e)
            if n in ('__lock__', '__unlock__') or n in SLEEP: s.no(f'{n.strip("_")}() is a statement of its own')
            if n is None: s.race = s.race or 'calls through a pointer, so nobody knows what the thread runs'; s.look(e[1])
            elif n == TIME: return
            elif n in ATOMS:
                x = u.strip(e[2][0])
                if x[0] != 'un' or x[1] != '&' or not noted(u, u.typ(x[2]), 'atomic'): s.no(f'{n}() needs the address of an _Atomic number')
                s.chain(u.strip(x[2]), 'atomic')
                for a in e[2][1:]: s.look(a)
                return
            elif n == '__parallel__': s.calls.add(u.strip(e[2][0])[1]); s.look(e[2][1]); s.look(e[2][2]); return
            elif n in DENY and not (n in u.fns and u.fns[n]['body']): s.race = s.race or f'calls {n}(), which is not made for threads'
            else: s.calls.add(n)
            for a in e[2]: s.look(a)
            return
        if (k == 'set' and e[1] != '=' or k in ('un', 'post') and e[1] in ('++', '--')) and noted(u, u.typ(e[2]), 'atomic') and set(u.real(u.typ(e[2])).text.split()) & {'float', 'double'}: s.no('+= on an _Atomic float or double: use a mutex, or add up in the job')
        if k == 'lit' and shares(u, e[1]): s.no('a struct that threads share is made where it is declared, or by calloc()')
        for x in u.kids(e): s.look(x)
    def chain(s, e, top):
        """A place: s->a.b[i]. top: True when its value is used, 'address' for &, 'atomic' in an atomic function, False when it is part of a longer one."""
        u = s.u; x = u.strip(e); k = x[0]
        if k not in ('mem', 'at', 'id') and x[:2] != ('un', '*'): return s.look(x)
        t = u.typ(x); r = u.real(t); need = None
        if k == 'id':
            if not s.local(x[1]):
                if x[1] in u.fns and x[1] not in u.globals: return
                s.mention({x[1]})
                if x[1] in u.globals and noted(u, u.globals[x[1]], 'guarded'): need = (u.strip(next(q.notes['guarded'] for q in over(u, u.globals[x[1]]) if 'guarded' in q.notes))[1],)
        elif k == 'mem':
            m = u.members(u.typ(x[1]))[x[2]]
            if ismutex(u, u.typ(x[1])): s.no('the inside of a mutex or condition')
            if noted(u, m, 'guarded'):
                b = s.key(x); need = b and (*b[:-1], u.strip(next(q.notes['guarded'] for q in over(u, m) if 'guarded' in q.notes))[1])
                if not b: s.no(f'{x[2]} is GUARDED: use it through a pointer variable that stays the same, as in  struct shared *s = j->s;')
        if need and need not in s.held: s.no(f'{x[1] if k == "id" else x[2]} is GUARDED, and its mutex is not locked here')
        if top == 'address' and atomic(u, t): s.no('the address of an _Atomic number')
        if top is True:
            q = r
            while q.kind == 'arr': q = u.real(q.to)
            if r.kind == 'arr' and shares(u, T_(t)) and (q.kind != 'struct' or ismutex(u, q)): s.no('an array that threads share: use its elements, one by one')
            if r.kind == 'struct' and shares(u, T_(r)): s.no('a struct that threads share cannot be read or written as a whole')
        if k == 'mem': s.chain(x[1], False)
        elif k == 'at':
            s.chain(x[1], False if u.real(u.typ(x[1])).kind == 'arr' else True); s.look(x[2])
        elif k == 'un': s.chain(x[2], True) if u.strip(x[2])[:2] != ('un', '&') else s.chain(u.strip(x[2])[2], top)
    # statements: True when what comes after can be reached
    def same(s, a, what):
        if a != s.held: s.no(f'a mutex is locked in one case and not in another: {what}')
    def stmt(s, x):
        u = s.u; k = x[0]
        s.w = x[1]
        if k == 'block':
            u.scope.append({}); on = True
            for y in x[2]: on = s.after(y, on)
            u.scope.pop(); return on
        if k == 'decl':
            for n, t, init in x[2]:
                if atomic(u, t) or any(under(u, t)): s.no(f'{n}: _Atomic numbers live in a struct or a global')
                if 'static' in t.notes and not constant(u, t): s.race = s.race or f'has a static, {n}, which another thread may change'
                if 'guarded' in t.notes: s.no(f'{n}: GUARDED is for members of a struct, and globals')
                if init and shares(u, t) and u.real(t).kind != 'ptr' and not (init[0] == 'init' and start(u, t, init)): s.no(f'{n}: what threads share starts as {{0}}, or with names: {{.limit = 5}}')
                u.scope[-1][n] = t
                if init: s.look(init)
            return True
        if k == 'expr':
            e = u.strip(x[2]); n = u.direct(e) if e[0] == 'call' else None
            if n in SLEEP:
                if len(e[2]) != WAIT.get(n, 1): s.no('wrong number of arguments')
                c = u.strip(e[2][0])
                if c[:2] != ('un', '&') or u.real(u.typ(c[2])).text != CONDITION: s.no(f'{n.strip("_")}() needs &s->c, where c is a condition')
                if u.real(u.typ(c[2])).const: s.no('wakes something const')
                s.chain(u.strip(c[2]), 'address')
                if n in WAIT:
                    q = s.lockof(e[2][1]); s.chain(u.strip(u.strip(e[2][1])[2]), 'address')
                    if q not in s.held: s.no(f'{n.strip("_")}() needs its mutex locked here')
                    for a in e[2][2:]: s.look(a)
                return True
            if n in ('__lock__', '__unlock__'):
                if len(e[2]) != 1: s.no('wrong number of arguments')
                q = s.lockof(e[2][0]); s.chain(u.strip(u.strip(e[2][0])[2]), 'address')
                if n == '__lock__':
                    if q in s.held: s.no('locks a mutex that is locked already')
                    s.held |= {q}
                else:
                    if q not in s.held: s.no('unlocks a mutex that is not locked here')
                    s.held -= {q}
                return True
            s.look(x[2]); return not (e[0] == 'call' and (u.known(e, 'exit', 'abort') or u.fns.get(u.direct(e), {}).get('stops')))
        if k == 'if':
            s.look(x[2]); a = s.held; one = s.after(x[3], True); h = s.held; s.held = a; two = s.after(x[4], True) if x[4] else True
            if one and two: s.same(h, 'after an if')
            elif one: s.held = h
            return one or two
        if k in ('while', 'for', 'do'):
            u.scope.append({}); body = x[5] if k == 'for' else x[3]
            if k == 'for': s.stmt(x[2])
            c = x[3] if k == 'for' else x[2]; a = s.held; s.out.append(a); s.next.append(a)
            if c and k != 'do': s.look(c)
            if s.after(body, True): s.same(a, 'round a loop')
            s.held = a
            if c and k == 'do': s.look(c)
            if k == 'for' and x[4]: s.look(x[4])
            s.held = a; s.out.pop(); s.next.pop(); u.scope.pop(); return True
        if k == 'switch':
            s.look(x[2]); a = s.held; s.out.append(a)
            if s.after(x[3], True): s.same(a, 'after a switch')
            s.held = a; s.out.pop(); return True
        if k == 'case':
            if s.out and s.held != s.out[-1]: s.no('a mutex is locked in one case and not in another: at a case')
            return True
        if k in ('break', 'continue'):
            q = s.out if k == 'break' else s.next
            if q: s.same(q[-1], f'at a {k}')
            return False
        if k in ('label', 'goto'):
            if s.held: s.no(f'a {k} while a mutex is locked')
            return k == 'label'
        if k == 'return':
            if x[2]: s.look(x[2])
            if s.held: s.no('returns with a mutex still locked')
            return False
        if k == 'empty': return True
        s.no(k)
    def after(s, y, on):
        """The next statement. One that is only reached by a jump starts with what is locked at the switch, or nothing."""
        if not on:
            z = y
            if z[0] == 'case': s.held = s.out[-1] if s.out else frozenset()
            elif z[0] == 'label': s.held = frozenset()
        return s.stmt(y) or False

def constant(u, t):
    """Never changes, nor does anything it leads to."""
    r = u.real(t)
    if ismutex(u, t) or sync(u, t): return True
    if r.kind == 'arr': return constant(u, r.to)
    if r.kind == 'ptr': return r.const and u.real(r.to).const and not u.holds(r.to, 'ptr')
    if r.kind == 'func': return r.const
    if r.kind == 'struct': return r.const and all(u.real(q).kind != 'ptr' and not u.holds(q, 'ptr') or u.real(q).kind == 'ptr' and u.real(u.real(q).to).const and not u.holds(u.real(q).to, 'ptr') for q in u.structs.get(r.text, {}).values())
    return r.kind == 'int' and r.const
def alone(u, n, seen=()):
    """A global that threads may name: nobody changes it, or only as threads may."""
    t = u.globals[n]
    if noted(u, t, 'guarded') or sync(u, t): return True
    if not constant(u, t): return False
    if not u.holds(t, 'ptr'): return True
    if n not in u.values: return n not in u.hasinit and n not in u.outside
    return all(x[1] in u.fns or x[1] in u.enum or x[1] in seen or x[1] in u.globals and alone(u, x[1], (*seen, n)) for x in u.walk(u.values[n]) if x[0] == 'id')

# ---- what a job reaches
def place(at): return 'job' if at[1:] == (('id', 'pj_'), ('id', 'pi_')) else f'{place(at[1])}.{at[2]}' if at[0] == 'mem' else f'{place(at[1])}[{at[2][1]}]'
class Jobs:
    def __init__(s, u, e):
        s.u = u; w, s.jobs, s.n = e[2] if len(e[2]) == 3 else u.no('parallel(work, jobs, n)')
        w = u.strip(w)
        if w[0] != 'id' or w[1] not in u.fns or any(w[1] in z for z in u.scope): u.no('parallel() needs the name of a function')
        s.work = w[1]; f = u.fns[s.work]['t']; t = u.real(u.typ(s.jobs))
        if t.kind not in ('ptr', 'arr'): u.no('parallel() needs an array of jobs')
        s.t = u.real(t.to)
        if u.real(f.to).kind != 'void' or len(f.params) != 1 or f.notes or f.params[0][1].notes or u.real(f.params[0][1]).kind != 'ptr' or not u.same(u.real(f.params[0][1]).to, t.to): u.no(f'{s.work}() has to be  void {s.work}(T *job)  for an array of T')
        if s.t.kind not in ('int', 'struct') or s.t.kind == 'struct' and not u.structs.get(s.t.text): u.no('a job is a number or a struct')
        if not u.pure(s.jobs): u.no('parallel() with side effects in its array')
        if u.isptr(s.n): u.no('parallel(work, jobs, n): n is a number')
    def same(s, a, b): return s.u.real(a).kind == s.u.real(b).kind and s.u.real(a).text == s.u.real(b).text
    def pointers(s, t, at):
        """(place, type) of every pointer in a job"""
        u = s.u; r = u.real(t)
        if r.kind == 'ptr': yield at, t; return
        if r.kind == 'func': u.no('a job with a pointer to a function')
        if r.kind == 'union' and (r.text.startswith('system type') or u.holds(r, 'ptr')): u.no('a job with a pointer in a union')
        if r.kind == 'arr' and u.holds(r, 'raw') and not ismutex(u, r.to):
            n = u.fold(r.n) if r.n else None
            if n is None or n > 64: u.no('a job with a long array of pointers')
            for i in range(n): yield from s.pointers(r.to, ('at', at, ('num', str(i))))
        elif r.kind == 'struct' and not ismutex(u, r):
            for m, q in u.structs.get(r.text, {}).items():
                if not noted(u, q, 'guarded'): yield from s.pointers(q, ('mem', at, m))      # what is GUARDED: only with the mutex, and nobody else has a pointer into it
    def kinds(s, t, seen):
        """All types that can be reached from it."""
        u = s.u; r = u.real(t)
        if r.kind in ('ptr', 'arr'): return s.kinds(r.to, seen)
        if (r.kind, r.text) in seen: return seen
        seen.add((r.kind, r.text))
        for q in u.structs.get(r.text, {}).values() if r.kind in ('struct', 'union') else (): s.kinds(q, seen)
        return seen
    def owns(s, t, seen=()):
        """Every pointer in it owns what it points to, all the way down."""
        u = s.u; r = u.real(t)
        if r.kind == 'ptr': return 'owned' in t.notes and s.owns(r.to, seen)
        if r.kind == 'arr': return s.owns(r.to, seen)
        if r.kind == 'func' or r.text.startswith('system type'): return False
        if r.kind in ('struct', 'union'): return r.text in seen or bool(u.structs.get(r.text)) and all(s.owns(q, (*seen, r.text)) for q in u.structs[r.text].values())
        return r.kind == 'int'
    def reaches(s):
        """(place, type, how) for the question before the threads start; or refuses what can never be known."""
        u = s.u; out = []
        for at, t in s.pointers(s.t, ('at', ('id', 'pj_'), ('id', 'pi_'))):
            to = u.real(t).to; r = u.real(to); own = 'owned' in t.notes; name = place(at)
            if r.kind == 'union' and r.text.startswith('system type'): out.append((at, t, 'own1' if own else 'see1', False)); continue
            if r.kind not in ('int', 'struct') or r.kind == 'struct' and not u.structs.get(r.text): u.no(f'{name}: threads cannot be given this kind of pointer')
            if ismutex(u, r): u.no(f'{name}: a pointer to a mutex: use one to the struct it is in')
            deep = leads(u, to)
            if deep and not s.owns(to): u.no(f'{name} leads to pointers that borrow: nobody knows what else leads there')
            if deep and not own and not r.const: u.no(f'{name} leads to more pointers: a job may own such memory, or only read it (const)')
            out.append((at, t, 'own' if own else 'see' if r.const or sync(u, to) else 'write', deep))
        plain = [x for x in out if x[2] == 'write' or x[2] == 'see' and not sync(u, u.real(x[1]).to)]; owned = [x for x in out if x[2] == 'own']
        for at, t, how, deep in out:
            if not deep: continue
            name = place(at); k = s.kinds(t, set())
            if how == 'own' and any(x[2] in ('write', 'see') and (x in plain or (u.real(u.real(x[1]).to).kind, u.real(u.real(x[1]).to).text) in k) for x in out): u.no(f'{name} owns memory with more pointers in it, and another pointer of a job could lead into that')
            if how == 'see' and (owned or any(x[2] == 'write' for x in out)): u.no(f'{name} leads to more pointers, and a job can write through another pointer: it could be the same memory')
            if how == 'see' and (s.t.kind, s.t.text) in k: u.no(f'{name} leads to memory that can hold the jobs themselves')
        return out

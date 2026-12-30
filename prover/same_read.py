"""Whether src/ (crust in crust) reads C exactly as the Python version does: every test program, and programs broken at random.
    python same_read.py [seconds] [seed]"""
import hashlib, os, random, re, subprocess, sys, tempfile, time
os.environ['CRUST_RUN'] = '1'
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H)); INC = ['-I', str(H.parent / 'include')]
import strict2 as S
SETS = ('lib ', 'known ', 'const ', 'inside ', 'outside ', 'static ', 'hasinit ', 'vec ')
def node(e):
    if e is None: return '-'
    k = e[0]
    if k in ('num', 'chr', 'str', 'id'): return f'({k} {e[1]})'
    if k == 'cast': return f'(cast {typ(e[1])} {node(e[2])})'
    if k == 'sizeT': return f'(sizeT {typ(e[1])})'
    if k == 'lit': return f'(lit {typ(e[1])} {items(e[2])})'
    if k == 'init': return f'(init {items(e[1])})'
    if k == 'call': return f"(call {node(e[1])} [{' '.join(map(node, e[2]))}])"
    if k == 'mem': return f'(mem {node(e[1])} {e[2]})'
    return '(' + ' '.join([k, *(x if isinstance(x, str) else node(x) for x in e[1:])]) + ')'
def items(v): return '[' + ' '.join('(item' + ''.join('.' + m for m in d) + f' {node(x)})' for d, x in v) + ']'
def stmt(s):
    if s is None: return '-'
    k, w = s[0], f'{s[1][0]}:{s[1][1]}'; r = f'({k} {w}'
    if k == 'block': return r + ' [' + ' '.join(map(stmt, s[2])) + '])'
    if k == 'empty': return r + (' ' + s[2] if len(s) > 2 else '') + ')'
    if k == 'if': return f'{r} {node(s[2])} {stmt(s[3])} {stmt(s[4])})'
    if k in ('while', 'switch', 'do'): return f'{r} {node(s[2])} {stmt(s[3])})'
    if k == 'for': return f'{r} {stmt(s[2])} {node(s[3])} {node(s[4])} {stmt(s[5])})'
    if k in ('case', 'return', 'expr'): return f'{r} {node(s[2])})'
    if k in ('break', 'continue'): return r + ')'
    if k in ('goto', 'label'): return f'{r} {s[2]})'
    return r + ' [' + ' '.join(f'(var {n} {typ(t)} {node(e)})' for n, t, e in s[2]) + '])'
def typ(t):
    if t is None: return '-'
    return f"<{t.kind}{' const' if t.const else ''} '{t.text}' {node(t.n)} ({' '.join(f'{n}:{typ(q)}' for n, q in t.params or [])}) {{{' '.join(k if v is True or v == 1 else f'{k}={node(v)}' for k, v in t.notes.items())}}} {typ(t.to)}>"
WORDS_OF = {}
def fresh(path):
    """A file split into words, not read yet. Words do not change, so all comparisons use the same ones."""
    if path not in WORDS_OF: WORDS_OF.clear(); u = S.Unit(Path(path).read_bytes().decode('latin-1')); WORDS_OF[path] = u.text, u.t, list(u.odd), u.mine, set(u.vec); return u
    u = S.Unit(''); u.text, u.t, odd, u.mine, vec = WORDS_OF[path]; u.odd, u.vec = list(odd), set(vec); return u
def dump(path):
    out = []; p = out.append; sys.setrecursionlimit(4000)
    u = fresh(path)
    skip = shared(path)
    for k in u.t:
        if not (skip and k.sys): p(f"t {k.k[0]} {k.at} {k.end} {k.line} {int(k.sys)} {k.file} {k.v}")
    try: u.top(); why = None
    except S.Refuse as e: why = str(e)
    except (IndexError, RecursionError, KeyError, ValueError): why = '?'
    out += [f'odd {x}' for x in u.odd] + [f'skipped {f} {m}' for f, m in u.skipped]
    if why: return out + [f'REFUSED {why}']
    out += [f'typedef {n} {typ(t)}' for n, t in u.typedefs.items()] + [f'global {n} {typ(t)}' for n, t in u.globals.items()]
    out += [' '.join([f'struct {n}', *(f'{m}:{typ(t)}' for m, t in z.items())]) for n, z in u.structs.items()]
    for w, z in (('const', u.consts), ('inside', u.inside_), ('outside', u.outside), ('static', u.mine_static), ('hasinit', u.hasinit), ('vec', u.vec)): out += [f'{w} {x}' for x in z]
    out += [f'enum {n} {v}' for n, v in u.enum.items()] + [f'value {n} {node(e)}' for n, e in u.values.items()]
    for n, f in u.fns.items(): p(f"fn {n} {int(f['stops'])} {f['start']} {int(bool(f['body']))} {f.get('brace', 0)} {f.get('end', 0)} {f['file']} {typ(f['t'])}")
    for n, f in u.fns.items():
        if not f['body'] or u.t[f['brace']].sys: continue
        u.i = f['brace']
        try: p(f'body {n} {stmt(u.stmt())}')
        except S.Refuse as e: p(f'body {n} REFUSED {e}')
        except (IndexError, RecursionError, KeyError, ValueError): p(f'body {n} REFUSED ?')
    p(f'threaded {int(u.threaded)} anon {u.anon}'); return out
def bits(u, t): return ''.join(str(int(bool(u.holds(t, w)))) for w in ('ptr', 'owned', 'mine', 'lent', 'raw')) + str(int(bool(u.muts(t)))) + str(int(bool(u.size1(t))))
def shared(path):
    """How many lines all tests of a set start with: what is in there is compared once."""
    m = re.match(r'(tests\d?)_.*_(\d+)$', Path(path).stem); return HEADS[m[1]] if m and int(m[2]) else 0
import tests as A_, tests2 as B_; HEADS = {'tests': B_.A.HEAD.count('\n'), 'tests2': B_.A.HEAD.count('\n'), 'tests3': B_.A.HEAD.count('\n')}
LIBS = []
def types(path):
    """What each expression is: its type, what it calls, names and changes."""
    out = []; p = out.append; sys.setrecursionlimit(4000); lib = S.library(); u = fresh(path)
    try: u.top(); why = None
    except S.Refuse as e: why = str(e)
    except (IndexError, RecursionError, KeyError, ValueError): why = '?'
    if why == '?': return ['REFUSED ?']
    if not LIBS: LIBS[:] = [f'lib {n} {typ(t)}' for n, t in lib.items()] + [f'known {n} {typ(t)}' for n, t in S.Unit.KNOWN.items()]
    out += LIBS; after = shared(path)
    if why: return out + [f'REFUSED {why}']
    u.used = set(); u.scope = [{}]
    def line(k, f):
        try: p(k + f()); return True
        except S.Refuse as e: p(f'{k}!{e}')
        except RecursionError: p(f'{k}!?')      # any other crash of the Python version is a mistake in it
    def fits(t, e): u.match(t, e); return 'ok'
    def look(e):
        p('E ' + node(e))
        if line('t ', lambda: typ(u.typ(e))): line('h ', lambda: str(int(bits(u, u.typ(e)), 2)) if e[0] != 'init' else '')
        line('p ', lambda: str(int(bool(u.null(e))) * 2 + int(bool(u.pure(e))))); line('n', lambda: ''.join(' ' + x for x in sorted(u.names(e)))); line('c', lambda: ''.join(' ' + x for x in sorted(u.changed(e))))
        if e[0] == 'call': line('f ', lambda: typ(u.callee(e)))
        if e[0] == 'set': line('m ', lambda: fits(u.typ(e[2]), e[3]))
    def all_(e):
        for x in u.walk(('expr', 0, e)):
            if x[0] != 'expr' or len(x) != 3 or x[1] != 0: look(x)
    def probe(s):
        if s is None: return
        k = s[0]
        if k in ('block', 'for'): u.scope.append({})
        if k == 'block':
            for x in s[2]: probe(x)
        elif k == 'decl':
            for n, t, e in s[2]:
                if e is not None: all_(e); line('m ', lambda: fits(t, e))
                u.scope[-1][n] = t
        elif k == 'if': all_(s[2]); probe(s[3]); probe(s[4])
        elif k in ('while', 'switch', 'do'): all_(s[2]); probe(s[3])
        elif k == 'for': probe(s[2]); [all_(x) for x in s[3:5] if x is not None]; probe(s[5])
        elif k in ('case', 'return', 'expr') and s[2] is not None: all_(s[2])
        if k in ('block', 'for'): u.scope.pop()
    for n, f in u.fns.items():
        if not f['body'] or u.t[f['brace']].sys or f['tok'].line <= after: continue
        if not line(f'body {n} ', lambda: stmt(u.ast(n))): continue
        u.i = f['brace']; u.scope = [dict(f['t'].params)]; probe(u.asts[n])
    line('used', lambda: ''.join(' ' + x for x in sorted(u.used))); return out
class Told(S.Owners):
    """Owners that tells the state after every statement."""
    out = None
    def stmt(s, x, st):
        z = super().stmt(x, st); t = f'S {s.w[1]}'
        s.out.append(t + ' never' if z is None else t + ''.join(f' [{k} {v}]' for k, v in z[0].items()) + ''.join(f' {k}:' + ''.join(f'{y},' for y in sorted(v)) for k, v in z[1].items() if v)); return z
def owned(path):
    """Who owns what in every function."""
    out = []; sys.setrecursionlimit(4000); S.library(); u = fresh(path)
    try: u.top()
    except S.Refuse as e: return [f'REFUSED {e}']
    except (IndexError, RecursionError, KeyError, ValueError): return ['REFUSED ?']
    u.used = set(); u.scope = [{}]; u.touch = S.touching(u, ()); u.loose = set(); after = shared(path); out.append('touch' + ''.join(' ' + x for x in sorted(u.touch)))
    for n, f in u.fns.items():
        if not f['body'] or u.t[f['brace']].sys or f['tok'].line <= after: continue
        out.append(f'owners {n}'); u.i = f['brace']; u.scope = [{}]
        try:
            f['ast'] = u.ast(n)
            try: u.begin(n)
            except S.Refuse: pass      # about a function that is called: for the step that writes the C
            u.i = f['brace']; u.fn = f; u.main_args(f); u.scope = [dict(f['t'].params)]; o = Told(u, f); o.out = out; o.run(f['ast']); out.append('fine')
        except S.Refuse as e: out.append('!' + str(e).lstrip('@'))
        except RecursionError: out.append('!?')
    return out + [k + ''.join(' ' + x for x in sorted(v)) for k, v in (('loose', u.loose), ('borrows', u.borrows))]
def threads(u): return [f'race {n} {w}' for n, w in u.race.items() if w] + [f'worker {n} {f}:{l}' for n, (f, l) in u.workers.items()] + [f'const call {n} {c}' for n, z in u.calls.items() for c in z]
def written(path):
    """Each function as it is written out, and what was asked on the way."""
    out = []; sys.setrecursionlimit(4000); S.library(); u = fresh(path)
    try: u.top()
    except S.Refuse as e: return [f'REFUSED {e}']
    except (IndexError, RecursionError, KeyError, ValueError): return ['REFUSED ?']
    u.used = set(); u.scope = [{}]; u.touch = S.touching(u, ()); u.loose = set(); after = shared(path); u.key = lambda kind, x: (kind, x[1] if isinstance(x, tuple) and x[0] == 0 else x)
    if True:
        for n, f in u.fns.items():
            if not f['body'] or u.t[f['brace']].sys or f['tok'].line <= after: continue
            out.append(f'code {n}'); u.i = f['brace']; u.scope = [{}]; k = u.checks
            try: f['ast'] = u.ast(n); out += [*u.function(n).removesuffix('\n').split('\n')]
            except S.Refuse as e: out.append('!' + str(e).lstrip('@'))
            except RecursionError: out.append('!?')
            for q in range(k + 1, u.checks + 1): file, line, _, kind, i, m, key = u.log[q]; a, x = key or ('', None); name, x = x if a in ('below', 'with', 'str', 'over', 'arg') and isinstance(x[0], str) and isinstance(x[1], tuple) and x[1][0] == 'call' else ('', x) if not isinstance(x, str) else (x, None); out += f"? {q} {file}:{line} {['needs', 'index', 'past the end'].index(kind)} {i} | {m} | {a} {name} {node(x)}".split('\n')
    return out + [f'start {q}' for q in u.starts] + [k + ''.join(' ' + x for x in sorted(v)) for k, v in (('regrown', u.regrown), ('used', u.used))] + threads(u)
RUN_H = H.parent / 'include' / 'parallel_run.h'
def whole(path):
    """The whole file: what is wrong with it, or the C that comes out."""
    sys.setrecursionlimit(4000); S.library(); u = fresh(path)
    name = next((m[1] for m in re.finditer(r'(?m)^# \d+ "([^"]*)"', u.text) if m[1][:1] != '<'), 'none'); unit = S.Unit
    S.Unit = lambda text: fresh(path)
    try: text, errors, u, done = S.convert(Path(name.replace('\\\\', '\\')), [], ready=subprocess.CompletedProcess([], 0, '', ''))
    except (S.Refuse, SystemExit) as e: return [f'ERROR {e}']
    except (IndexError, RecursionError, KeyError, ValueError): return ['REFUSED ?']
    finally: S.Unit = unit
    return [f'ERROR {e}' for e in errors] + (text or '').split('\n') + [k + ''.join(' ' + x for x in sorted(v)) for k, v in (('touch', u.touch), ('used', u.used))] + threads(u)
def clean(lines): return [l for l in lines if not l.startswith(SETS)] + sorted(l for l in lines if l.startswith(SETS))
DUMP = dump
def compare(path, c, dump=dump):
    """None, or the first difference"""
    a, b = clean('\n'.join(dump(path)).split('\n')), clean(c.split('\n'))
    if dump is whole and a == ['REFUSED ?']: return None
    for x, y in zip(a + ['(end)'], b + ['(end)']):
        if x == y: continue
        if x.endswith('!?') and y.startswith(x[:-1]): continue
        if x.endswith('REFUSED ?') and y.startswith(x[:-1]): 
            if x == 'REFUSED ?' or dump is not DUMP: return None
            continue
        i = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y))); i = max(0, i - 60); return f'Python: {x[i:i + 200]}\n     C: {y[i:i + 200]}'
    return None if len(a) == len(b) else f'{len(a)} lines in Python, {len(b)} in C'
def many(job):
    exe, paths = job
    bad = []; cs = []
    for flag in [], ['-t'], ['-o'], ['-w'], ['-c', str(RUN_H)]:
        r = subprocess.run([exe, *flag, *[x for p in paths for x in ('-after', str(shared(p)), p)]], capture_output=True, timeout=60)
        c = r.stdout.decode('latin-1').replace('\r\n', '\n').split('\n=====\n'); cs.append(c)
        if r.returncode or len(c) != len(paths) + 1: return [(paths[min(len(c) - 1, len(paths) - 1)], f'the C version stopped: {r.returncode} {r.stderr[-300:]}')]
    for i, q in enumerate(paths):
        for c, f in zip(cs, (dump, types, owned, written, whole)):
            d = compare(q, c[i], f)
            if d: bad.append((q, d)); break
    return bad
SAMPLES = ['''
enum e { A, B = 5, C, D = -3, E, F = sizeof(int), G, H = 1 << 4 | 3, I = 0x10u * 2 - 7, J = 010, K, L_ = 'a', M, N = B + C, O = 1 + -2, P = 0b101, Q = -(3) - 4, R = 5 % 2, S };
enum e e1; enum { X1, X2, } e2; enum never e3; enum big { Y1 = 0xFFFFFFFFFFFFFFFFull, Y2, Y3 = 9223372036854775807 }; typedef enum { T1 = -1 } te; typedef int same; typedef same same; typedef same same2; typedef same2 same; typedef same2 *same; same s3; const te tv = T1;
int prec(int a, int b, int c) { return a || b && c | a ^ b & c == a != b < c > a <= b >= c << a >> b + c - a * b / c % a, a = b += c -= a *= b /= c %= a &= b |= c ^= a <<= b >>= c; }
int prec2(int a, int b, int c) { return a ^ b | c ^ a & b ^ c && a | b || c == a & b != c ? a ? b : c : b ? c : a, !~-+a - -b - --c + ++a + a++ + b-- & *&a; }
''', '''
typedef int num; typedef num num2, *pn, an[3], fn(int a, char *b); typedef const num cnum; typedef cnum *pcn; typedef void (*handler)(void *p __opt__, const char *s __text__) ; typedef fn *pf; typedef const fn cfn; typedef struct { int x; } anon; typedef const struct { int y; } canon; typedef union { int a; float b; } au; typedef struct tag *ptag; typedef _Atomic int ai; typedef _Atomic(long) al;
struct tag { int a : 3, b : 4; unsigned c; struct { int d, e; }; union { int f; char g; } u; struct tag *next __owned__ __opt__; handler h; fn *p2; void (*q[2])(int, ...); int (*row)[4]; int (*grid)[2][3]; const char *const *names __count__(c); int a; _Atomic int n __guarded__(m); int g2 __guarded__(m) __atmost__(c); al k; };
cnum x1 = 1, *x2 = &x1; pcn x3; canon x4; an x5; const an x6; fn declared; pf x7 = declared; cfn *x8; int (*x9)(cfn *f, cnum *n, an r, int z[], int w[static_], const pn q, fn g, struct tag t[2] __count__(3));
''', '''
_Noreturn void die(int x); void die(int x) { for (;;) ; } extern int ext, ext2 = 3; extern int ext; static int st = 1; int inner, a_ = 2, b__c, __d; static struct tag2 { int v; } first = { 1 }, second = { .v = 2 }, third = { [0] = 1 }; int bad = ({ 1; }), after; int bad2 = { struct { int; } }, after2; struct { int k; } later; struct { int k; } later2 = { .a.b = { 1, { 2 } }, 3, }; char text[] = "a" "b" L"c", chr = 'x', esc = '\\n';
int noted(const int *p __count__(n), int n) __gives__(it > 0); int noted(const int *p, int n) { return p[n - 1]; } int noted(const int *p, int n); int noted2(int a __below__(4)); int noted2(int b) { return b; } int noted3(int a __below__(4)); int noted3(int a __below__(4)) { return a; } int plain(int a); int plain(int c) { return c; } int plain(int d) { return d; }
__sum__(struct tag2, v, e, e->v, 3) __sum__(struct tag2, v, e, e->v, 4) __fact__(struct tag2, v, e, e->v < 3) __fact__(struct tag2, w, e, 1) _Static_assert(1, "x"); __attribute__((unused)) static inline int at1(void) { return 1; } __attribute__((noreturn)) void at2(void); [[nodiscard]] int at3(void); __attribute__((__noinline__, format(printf, 1, 2))) int at4(const char *f, ...); typedef int v4 __attribute__((vector_size(16))); int __attribute__((__vector_size__(8))) v8; __declspec(dllexport) int at5;
''', '''
int body(int argc, char **argv) { int a = 1, *p = &a, b[3] = { 1, 2 }, c[2][3], n = sizeof(int) + sizeof a + sizeof(a) + sizeof(int *) * sizeof(struct tag3 { int x; }); struct tag3 { int x; char y[4]; }; struct tag3 s = { 1, "abc" }, *q = &s; static int count, count2 = 4; static const int tab[2] = { 1, 2 }; ; const int k = (int)a + (unsigned char)b[1] * (int)-1; int (*f)(int, char **) = body; void (*g)(void) = 0;
  if (a) b[0] = 1; else if (b[1]) { a++; } else ; if (a) if (b[0]) a--; else a = 2; while (a--) continue; do a++; while (a < 3); do { break; } while (0); for (int i = 0, j = 1; i < 3; i++, j--) { } for (;;) break; for (a = 0; ; ) { break; } for (; a < 3; a++) ;
  switch (a) { case 1: case B: a = 2; break; case 'x': { } default: a = 3; } goto out; label1: a = 1; label2: out: q->x = s.y[1] + (*q).x + q->y[a + 1]; s = (struct tag3){ 5, { 1 } }; q = &(struct tag3){ .x = 1, .y = { 2 } }; f(1, argv)[2]->z.w++; ((a)); (void)a; (*f)(1, 0); x ? y : z ? w : (v, u); return; return a, b[0]; extern int no; }
int body2(void) { register int r; } int body3(void) { int x = 1 } int body4(void) { asm("x"); } int body5(void) { __asm__("x"); } int body6(void) { a = [1]; } int body7(void) { int; struct s { int x; } ; union u { int z; } v; enum { LOCAL = 3 } l; l = LOCAL; __take__(v.z); stdin; } int body8(void) { do x; if (1) ; } void body9(void) { case 1 ? 2 : 3: ; default : ; sizeof (int){1}; sizeof (int) - 1; -(int)1; (int)(1)[2]; }
''', '''# 1 "C:\\\\dir\\\\other.h" 1
#pragma GCC diagnostic push
#pragma pack(1)
  # pragma once
#pragma GCC optimize("Ofast")
#pragma omp parallel
#pragma message "x"
#pragma GCC warning_x
#
int other(void) { return 1; }
# 5 "/usr/include/sys.h" 1 3 4
#pragma pack(2)
typedef unsigned int u32; typedef u32 u32b; typedef struct foo { int x; } foo_t; typedef int (*cb)(int); typedef _Atomic u32 au32; typedef _Atomic unsigned long aul; typedef struct foo bar[2]; extern int sysf(int x); static inline int sysg(int x) { int y = x; return y; } struct after_fn { int (*f)(int); }; int sysarr[] = { 1, 2 }; enum { SYS_ }; typedef u32b *pu; __extension__ typedef long long ll; __extension__ int ex(void);
# 9 "t.c" 2
int use(u32 a, u32b b, foo_t *c, cb d, au32 e, aul f, bar g, ll h, pu i) { return a + 0x1.8p+3 - .5e-3f - 1.e+5 - 1..2 ... 3; } int *restrict rp, *__restrict rq; $ int dollar; int \\ back; "loose" ; 'c' ; int last
''', '''
typedef unsigned long long size_t; struct own { char *a __owned__ __opt__; const char *t __text__; struct own *next __owned__ __opt__; }; struct low { int *p; const struct own *c; struct low *up; }; struct plain { int a, b[4]; char c; const int *q; }; union raw { int a; char *b; }; union tagged { int a __when__(1); char *b __when__(2); }; struct uses { union raw r; }; struct uses2 { union tagged t; int k; };
typedef int (*cmp)(const int *a __count__(n), int n); typedef int (*cmp2)(const int *a, int n); int one(const int *x __count__(m), int m) { return x[0] + m; } int two(const int *x, int n) { return n; } int three(int *x __count__(n), int n) { return n; } int four(const int *x __count__(n + 1), int n) { return n; } int six(const int *m __count__(x), int x) { return x; } int seven(const int *n __count__(m), int m) __gives__(it > 0) { return m; } int dots(int a, ...) { return a; } int away(int x);
int fits(int k, cmp f, cmp2 g) { cmp h = one; cmp i = two; cmp j = three; cmp l = four; cmp m = six; cmp o = seven; cmp2 p = two; h = k ? one : six; h = k ? one : two; h = 0; h = k; h = f; h = g; k = one; f = &one; f = *one; f = (cmp)0; f = away; return f(&k, 1) + (*g)(&k, 1) + h(0, 1) + (k ? f : h)(&k, 1) + dots(1, 2) + away(1) + nothing(1) + k(1); }
int sides(int k, int *a, const int *b, void *v, const void *w, char *s, int **pp, const int **qq, struct own *o, const struct own *u, int (*r3)[3], int (*r4)[4]) { int x[3]; const int y[2] = { 1, 2 }; k ? a : b; k ? b : a; k ? a : v; k ? v : b; k ? a : w; k ? a : s; k ? a : 0; k ? 0 : b; k ? (void *)0 : a; k ? x : y; k ? y : x; k ? x : 0; k ? pp : qq; k ? pp : pp; k ? o : u; k ? "ab" : ""; k ? k : 1; k ? a : k; k ? k : a; k ? r3 : r4; k ? r3 : r3; k ? one : two; k ? one : 0; k ? (k ? a : b) : a; return 0; }
int deep(const struct plain *p, struct plain *q, const struct own *o, struct own *w, struct low *l, struct uses *us, struct uses2 *ut, const struct low *cl, struct plain v) { p->a; p->b; p->b[1]; p->q; p->c; q->b; o->a; o->a[0]; o->next; o->next->a; o->next->next->t; w->a; w->next->a[2]; l->p; l->c->a; l->up->up->p; cl->p; cl->up; cl->up->p[0]; us->r; us->r.a; ut->t; ut->t.b; v.b[0]; v.none; p->none.x; k.a; (*p).b; (&v)->b; (&p->a)[0]; &p->b; &p->b[2]; *w; *o; &w; *&w; p.a; v->a; w[1].a; 1[p]; return p->a; }
int numbers(int k, int *a, int *b, unsigned long z, char c, double d) { a - b; a + 1; a - 1; 1 + a; k - a; a < b; a && b; a == 0; !a; !k; ~k; -c; +d; -a; *a; &a; &*a; *&a; &k; *k; k[a]; a[k]; k[k]; (k, a); (a, k); (char)k; (int *)a; (void *)a; sizeof k; sizeof(int); 'a'; 1.5; "a"; a++; ++a; k++; a += 1; a = b; k *= 2; (((k))); -1 + !z; one; &one; *one; **one; sizeof(a[0]); (struct plain){ 1 }; (int[2]){ 1, 2 }; return a[0]; }
int texts(void) { ""; "abc"; "a\\n"; "\\0"; "\\01"; "\\012"; "\\0123"; "\\1234\\567"; "\\08"; "\\x4"; "\\x41"; "\\x41g"; "\\xabcdef"; "\\\\"; "\\\\\\\\n"; "\\""; "a" "b"; "a\\"" "\\1" "2"; "\\?\\a"; L"wide"; "x" L"y"; "\\x"; return 0; }
''', '''
typedef unsigned long long size_t; extern int printf(const char *f, ...); extern int scanf(const char *f, ...); extern int snprintf(char *d, size_t n, const char *f, ...); extern int sscanf(const char *s, const char *f, ...); struct file; extern int fprintf(struct file *f, const char *s, ...); extern int puts(const char *s); extern size_t strlen(const char *s);
int prints(int k, char *s, char *b __count__(8), long long l) { printf("x"); printf("%d", k); printf("%d %s\\n", k, s); printf("%o %x %X %u %i %c", k, k, k, k, k, k); printf("%%"); printf("%5d%-5d%+d% d%05d%#x", k, k, k, k, k, k); printf("%*d", k, k); printf("%.*s", k, s); printf("%*.*f", k, k, 1.0); printf("%.3s%8.2f", s, 1.0); printf("%lld%llu%ld%zu%hhd%hd%jd%td%I64d", l, l, l, l, k, k, l, l, l); printf("%f%g%e%E%G%lf", 1.0, 1.0, 1.0, 1.0, 1.0, 1.0); printf("%p", s); printf("%ls", s); printf("%n", &k); printf("%Lf", 1.0); printf("%hf", 1.0); printf("%lle", 1.0);
  printf("%"); printf("%5"); printf("%."); printf("%l"); printf("%ll"); printf("%5 d"); printf("%y"); printf(s); printf(s, k); printf("a" "%d" "b%s", k, s); printf("%" "d", k); printf(("%d"), k); printf(k ? "%d" : "%s", k); snprintf(b, 8, "%d", k); snprintf(b, 8, s); snprintf(b, 8); fprintf(0, "%d", k); fprintf(0, s); fprintf("%d", k); printf(); puts(s); puts(); strlen(s); return 0; }
int scans(int k, char *s, char *b __count__(8), long long *l, float *f, double *d) { scanf("%d", &k); scanf("%7s", b); scanf("%s", b); scanf("%7[a-z]", b); scanf("%[a]", b); scanf("%7[]a]", b); scanf("%7[^]a]%d", b, &k); scanf("%7[^]", b); scanf("%7[]", b); scanf("%7[^\\n]", b); scanf("%7[a", b); scanf("%c", b); scanf("%3c", b); scanf("%*d%d", &k); scanf("%*s"); scanf("%*5d"); scanf("%*[a-z]%d", &k); scanf("%lld%llu%hhd%hd%ld%zu%jd%td", l, l, b, b, &k, l, l, l); scanf("%u%x%X%o%i", &k, &k, &k, &k, &k);
  scanf("%f%lf%e%g%lg", f, d, f, f, d); scanf("%7ls", b); scanf("%lc", b); scanf("%lf%Lf", d, d); scanf("%hf", f); scanf("%llf", d); scanf("%5"); scanf("%"); scanf("%%%d", &k); scanf("%0s", b); scanf("%99999999999999999999s", b); scanf("%p", b); scanf("%n", &k); sscanf(s, "%d", &k); sscanf(s, "%s", b); sscanf(s, s); sscanf(s); scanf("%*"); scanf("%*5"); scanf("%*l"); scanf("%l"); scanf("%I64d", l); return 0; }
int makes(int n, char *s) { char *p = malloc(n); int *q = calloc(n, sizeof *q); realloc(p, n * 2); free(p); memcpy(p, s, n); memmove(p, s, n); memset(p, 0, n); memcmp(p, s, n); strcmp(p, s); abort(); exit(1); getchar(); putchar(1); __builtin_ctz(n); fopen(s, s); fclose(0); time(0); clock(); getenv(s); atoi(s); memchr(s, 0, n); memchr_(s, 0, n); strchr(s, 1); qsort(q, n, 4, 0); __take__(p); __take__(); __take__(n); return 0; }
int moves(int n, char *p, char **pp, struct z { char *q; int n; } *s) { char *a = p; int c; p++; ++p; p += 2; p--; p -= 1; p++, a++; n++; n += 1; a = p++; (p)++; *p++; s->q++; pp[0]++; for (a = p; *a; a++) n++; for (; n; p += n, n--) { } while (n) p++; do a++; while (n); if (n) p++; else a++; switch (n) { case 1: p++; } { int p = 1; p++; } { char *n = a; n++; n += 1; } { char *c = a; c++; } return p[0]; }
int does(int n, int *a, struct y { int *v __count__(len); int len; int **w; } *s, int (*f)(int x)) { a[n]; s->v[n]; s->v; s->w[n][1]; a[n] = 1; s->v[1] = 2; s->len++; *a = 1; *a++; n = f(n); f(n); s->w[0][0] = n = 3; (n)++; (a[0])--; --s->len; n ? n = 1 : 2; strlen("a"); strlen("a") + n; n == strlen((char *)a); (a + 1)[n]; f(n)[a]; &s->v[s->len - 1]; sizeof(n++); (int[2]){ n++, 1 }; n = 1, a = 0; !n; -n; return n; }
''', '''
extern int puts(int s); static unsigned strlen(const char *s) { return *s ? 1 : 0; } static void *malloc(int n) { return 0; } int printf(int a) { return a; } int abort; int same_as(int one(int a), int two(int b)) { return strlen("a") + printf(1); } int own_names(int free, int n) { free(n); malloc(n); puts("a"); puts(1); abort(); abort; strlen; malloc; n = strlen("a"); fprintf(0, "%d", n); return printf("%d"); }
''', '''
typedef unsigned long long size_t; typedef int (*op)(int a); typedef int (*rop)(int a) __unsafe__; int risky(int a) __unsafe__ { return a; } int calm(int a) { return a; } static int still(int a) { return a; } int uses(int k, _Atomic int *n, int **p, _Atomic size_t *z) { op a = risky; op b = calm; op c = still; a = k ? risky : calm; a = k ? still : risky; int e = 0; __atomic_compare_exchange_n(n, &e, 1, 0, 5, 5); __atomic_compare_exchange_n(&n[0], &e, 1, 0, 5, 5); __atomic_compare_exchange_n(&z[0], &e, 1, 0, 5, 5); __atomic_fetch_add(&z[0], 1, 5); __atomic_fetch_add(&n[0], 1, 5); __atomic_fetch_sub(z, 1); __atomic_fetch_sub(&z[0], 1); rop q = risky; q = calm; q = k ? risky : risky; __atomic_exchange_n(p, 0, 5); __atomic_exchange_n(&p[0], 0, 5); __atomic_exchange_n(&z[0], 1, 5); __atomic_exchange_n(&k, 1, 5); __atomic_exchange_n(&none, 1, 5); __atomic_fetch_or(); __lock__(n); __time_ms__(); __wait_until__(n, n, 3); __parallel__(uses, n, 2); (&z[0])[0]; return 0; }
''']
# Who owns what: one function for every rule that the tests do not reach. Most of them are wrong on purpose.
WHO = '''#include "parallel.h"
struct vw { int *p OPT; }; struct mix { struct list a; struct vw b; struct list v[2]; size_t k; }; struct own2 { int *a OWNED OPT; const int *b OPT; }; struct wrap { struct str s; struct wrap *next OWNED OPT; };
struct gd { mutex m; condition c; struct list l GUARDED(m); }; int *spare OWNED OPT;
int psh(struct list *l, int x) { push(l, x); return x; } void two_of(struct list *l, const int *x OPT) { push(l, x ? *x : 1); } void with_view(struct list *l, struct vw v) { push(l, v.p ? *v.p : 1); }
int *mk(struct list *l) OWNED OPT { push(l, 1); return 0; } int eat(const int *a OPT, int *b OWNED OPT) { free(b); return a ? *a : 0; } int look3(const int *p OPT, int k) { return p ? *p : k; } _Noreturn struct list *die1(void) { abort(); } _Noreturn struct list die2(void) { for (;;) ; }
void wait1(struct gd *s) { lock(&s->m); __wait_on__(&s->c); unlock(&s->m); } void wait2(struct gd *s) { lock(&s->m); __wait_until__(&s->c, &s->m); unlock(&s->m); } void wait3(struct gd *s) { lock(&s->m); __wait_on__(&s->c, &s->m, 1); } void wait4(struct gd *s) { lock(&s->m); int *p = s->l.v; wait_on(&s->c, &s->m); if (p) *p = 1; unlock(&s->m); }
void lane1(void) { struct mix t = {0}; two_of(&t.a, t.b.p); } void lane2(void) { struct mix t = {0}; two_of(&t.v[0], t.a.v); } void lane3(void) { struct mix t = {0}; two_of(&t.a, &t.v[t.k++].v[0]); } void lane4(void) { struct mix t = {0}; two_of(&t.a, &t.v[t.k = 1].v[0]); }
void lane5(struct mix *t) { two_of(&t->a, t->v[0].v); } void lane6(struct mix *t, struct mix *u) { two_of(&t->a, u->v[0].v); } void lane7(struct mix *t) { struct mix *u = t; two_of(&t->a, u->v[0].v); } void lane8(struct mix *t) { two_of(&t->v[0], t->v[1].v); } void lane9(void) { struct mix t = {0}; two_of(&t.a, at(&t.v[1], psh(&t.a, 1))); }
void by_value1(struct list *l) { with_view(l, (struct vw){l->v}); } void by_value2(struct list *l) { struct vw v = {l->v}; with_view(l, v); } void by_value3(struct list *l, struct vw v) { with_view(l, v); }
void both1(struct list *l) { eat(l->v, mk(l)); } void both2(struct list *l, struct list *k) { eat(k->v, mk(l)); } void both3(struct list *l) { eat(at(l, 0), mk(l)); }
void taken1(struct list *l) { look3(TAKE(l->v), psh(l, 2)); } void taken2(struct node *n) { look3(&TAKE(n->next)->x, 1); } void taken3(struct list *l, struct list *k) { look3(TAKE(k->v), psh(l, 2)); }
void again1(int k) { int g = 1; int *p = &g; for (int i = 0; i < 9; i += *p) { int x = 1; p = &x; if (k) continue; p = &g; } } void again2(int k) { int g = 1; int *p = &g; do { int x = 1; p = &x; if (k) continue; p = &g; } while (*p > k); } void again3(int k) { int g = 1; int *p = &g; while (*p) { int x = 1; if (k) { p = &x; break; } } *p = 1; }
struct list *ever1(void) OWNED { while (1) ; } struct list *ever2(void) OWNED { for (;;) ; } struct list *ever3(int k) OWNED { while (k) ; } struct list *ever4(void) OWNED { while (0) ; } struct list *ever5(void) OWNED { do { } while (1); } struct list ever6(int k) { while (1) if (k) break; }
int *arena1(struct list *a, struct list *b) FROM(a) { int *p = at(b, 0); return p; } int *arena2(struct list *a, struct list *b) FROM(a) { int *p; p = at(a, 0); p = at(b, 1); return p; } int *arena3(struct list *a, struct list *b) FROM(a) { int *p = at(a, 0); return p; } int *arena4(struct list *a, struct list *b) FROM(a) { a = b; int *p = at(a, 0); return p; } int *arena5(struct list *a) FROM(a) { int x = 1; int *p = &x; return p; } int *arena6(struct list *a, int *q) FROM(a) { return q; }
void counted1(struct node *t COUNT(n), int n) { free(t->next); } void counted2(struct node *t) { free(t->next); } void counted3(struct node *t) { free(t->next); t->next = 0; } void counted4(struct node *t COUNT(1)) { struct node x = *t; free(x.next); } void counted5(struct node *t COUNT(2)) { free(t[1].next); }
void init1(int *p OWNED) { struct own2 x = {p, p}; free(x.a); } void init2(int *p OWNED) { const int *q = p; struct own2 x = {p, q}; if (x.b) one(*x.b); free(x.a); } void init3(int *p OWNED, int *r OWNED) { const int *q = r; free(r); struct own2 x = {p, q}; free(x.a); } void init4(int *p OWNED) { struct own2 x = {p, &p[1]}, y = x; free(y.a); one(*x.b); } void init5(struct list *l) { struct own2 x = {mk(l), l->v}; free(x.a); } void init6(struct node *n OWNED) { struct own2 x = {0, &n->x}; free(n); one(*x.b); }
void fixed1(void) { const struct wrap w = {0}; struct str x = w.s; free(x.s); } void fixed2(const struct wrap *w OWNED) { struct str x = w->s; free(x.s); } void fixed3(const struct wrap *w) { struct str x = w->s; free(x.s); } void fixed4(struct wrap *w OWNED) { struct str x = w->s; free(x.s); free(w); } void fixed5(struct wrap *w) { struct str x = w->s; free(x.s); } void fixed6(struct wrap *const w OWNED) { struct str x = w->s; free(x.s); free(w); }
void keep1(struct list *l) { struct vw *h OWNED = malloc(sizeof *h); if (!h) return; h->p = l->v; push(l, 1); if (h->p) *h->p = 1; free(h); } void keep2(struct list *l) { spare = l->v; } void keep3(void) { int *p = spare; psh(0, 1); free(TAKE(spare)); if (p) *p = 1; } void keep4(struct vw *a, struct vw *b) { a->p = b->p; } void keep5(struct vw *a, int *b INTO(a)) { a->p = b; }
struct mix2 { struct list a; struct own2 o; }; struct hv { struct own2 *o OWNED OPT; const int *t OPT; }; struct sw { struct vw *w STAYS; }; struct ln { int x; struct ln *next OPT; };
void lane10(void) { struct mix2 t = {0}; two_of(&t.a, t.o.a); } _Noreturn struct list die3(int k) { if (k) abort(); } int star1(const int *const *pv) { return look3(*pv, 1); }
void init7(struct own2 *p OWNED) { struct hv x = {p, p->b}; free(x.o); } void init8(struct own2 *p OWNED) { struct hv x = {(struct own2 *)p, p->b}; free(x.o); } void init9(struct hv y) { struct hv x = {y.o, y.o->b}; free(x.o); } void init10(struct hv y) { struct hv x = {y.o, 0}; free(x.o); } void init11(struct own2 *y) { struct own2 x = {y->a, y->a}; y->a = 0; free(x.a); } void init12(struct own2 *y) { struct own2 x = {y->a, y->b}; y->a = 0; free(x.a); }
void init13(void) { int k = 1; struct own2 *o OWNED = malloc(sizeof *o); if (!o) return; o->b = &k; struct hv y = {o, 0}, x = {y.o, 0}; if (x.o && x.o->b) one(*x.o->b); free(x.o); } void stay1(struct sw *s, struct vw *v) { int *p = s->w->p; v->p = p; } void stay2(struct sw *s, int *q) { s->w->p = q; } int *stay3(struct sw *s) FROM(s) { return s->w->p; }
void cross(struct ln *a INTO(b), struct ln *b INTO(a)) { a->next = b; b->next = a; } void cross1(void) { struct ln x = {0}, y = {0}; cross(&x, &y); } void cross2(struct ln *x, struct ln *y) { cross(x, y); }
int main(void) { return 0; }
'''
# How it is written out: one function for every kind of check that the tests do not reach. Many are wrong on purpose.
WRITE = '''#include "parallel.h"
struct pt2 { int a, b; }; struct fx { const int *v COUNT(n); const struct pt2 *q COUNT(n); int n, lim; const int *w COUNT(n); int *z COUNT(n); };
int fact1(const struct fx *s, int i) { return s->v[i] + s->q[i].a + s->lim + s->w[i] + s->z[i]; } int fact2(const struct fx *s, int i) { const struct pt2 *p = &s->q[i]; const int *v = s->v + 1; const int *w = s->w; return p->a + p[0].b + p->b + p[1].a + v[i] + w[i] + *v; } int fact3(struct fx *s, int i) { const int *v = s->v; return s->v[i] + v[i] + s->lim; }
int fact4(const struct fx *s, const struct pt2 *p) { return p->a + p[0].b; } int fact5(const struct fx *s, const struct fx *t, int i) { return fact4(s, &s->q[i]) + fact4(t, &t->q[i]) + fact4(s, s->q); } int fact6(const struct fx *s, const struct fx *t, int i) { return fact4(s, &t->q[i]); } int fact7(const struct fx *s, const struct pt2 *p) { return fact4(s, p); } int fact8(const struct fx *s, const int *p) { return *p; } int fact9(const struct fx *s, const struct pt2 *p) { p = &p[1]; return p->a; }
int fact10(const struct fx *s, int i) { const struct pt2 *p; p = &s->q[i]; return p->a; } int fact11(const struct fx *s, int i) { const struct pt2 *p = &s->q[i]; p = &p[1]; return p->a; } int fact12(const struct fx *s, int i) { return s->q[i++].a + s->v[one(i)]; } int fact13(const struct fx *s) { const struct pt2 *p = s->q; return p->a + sizeof(s->q[0].a) + sizeof(*p); }
struct lm { int *p COUNT(cap); size_t n ATMOST(cap), cap; int k ATMOST(9), g STAYS; const int *y STAYS; }; struct lms { struct lm in; int x; struct lm two[2]; };
void lim1(struct lm *s) { s->n++; ++s->n; s->n--; --s->n; s->n += 2; s->n = 3; s->k = 4; s->n -= one(1); } void lim2(struct lm *s) { s->g++; } void lim3(struct lm *s) { s->g = 4; } void lim4(struct lm *s, int *y) { s->y = y; } void lim5(struct lm *s, struct lm t) { *s = t; } void lim6(struct lms *s, int i) { s->two[i].n++; s->two[i & 1].k = i; s->in.k -= 1; s->x++; } void lim7(struct lms *s, int i) { s->two[i++].n++; } void lim8(struct lms *s, int i) { s->two[i++].n += 1; }
void lim9(int *p, size_t n) { struct lm t = {p, 0, 1, 3, 4, p}; t.n = n; } void lim10(void) { struct lms t = {0}; t.x = 1; t.in.k = 2; } void lim11(int *p) { struct lms t = {{p, 1, 1}, 2}; t.x++; } void take_num(int *p) { *p = 1; } void take_size(size_t *p) { *p = 1; } void lim12(struct lm *s) { take_num(&s->k); } void lim13(struct lm *s) { take_num(&s->g); } void lim14(struct lm *s) { take_size(&s->cap); } void lim15(struct lm *s, int a) { s->n = s->k = a; } void lim16(struct lm *s) { s->cap = 1; } void lim17(struct lm *s) { s->n = s->p; }
int below1(int i BELOW(n), int n, int *p COUNT(n)) { return p[i]; } int below2(int *p COUNT(4), int k) { return below1(k, 4, p) + below1(k + 1, 4, p); } int below3(int *p COUNT(4), int k) { return below1(k++, 4, p); } int below4(int *p COUNT(4), int k) { return below1(1, k++, p); } int with1(int a, int b WITH(a < b)) { return b - a; } int with2(int k) { return with1(k, 4) + with1(one(k), 4); } int with3(int k) { return with1(k, k++); } int with4(int k, int b WITH(b != k)) { return with1(1, b); }
int gives1(int k) GIVES(it >= 0) { return k & 7; } int gives2(int k) GIVES(it < k) { if (k) return k - 1; return one(k); } int gives3(int k) { return gives1(k) + gives2(k) + gives2(k++); } int *gives4(int *p COUNT(4), int k) FROM(p) OPT GIVES(it == 0 || *it > 0) { if (k) return 0; return &p[k]; } int *gives5(int *p COUNT(4)) FROM(p) GIVES(*it > 0) { return p; } int *gives6(void) OWNED OPT GIVES(it == 0) { return malloc(4); } int *gives7(int *p COUNT(4)) FROM(p) GIVES(*it > 0) { return 0; } int gives8(int *p COUNT(4)) { int *q = gives4(p, 1); return q ? *q : 0; }
struct ar { size_t used; }; void *grab(struct ar *a, size_t *cap, size_t n) FROM(a) COUNT(*cap) UNSAFE; void *grab2(struct ar *a, size_t *cap) COUNT(*cap) OWNED UNSAFE; struct vv { int *p FROM(a) COUNT(cap); size_t n, cap; struct ar *a; int **pp FROM(a) COUNT(m); size_t m; int *q FROM(any) COUNT(k), *q2 FROM(any) COUNT(k); size_t k; int *r FROM(any) COUNT(j); size_t j; int *s FROM(any) COUNT(2); };
void arena_a(struct vv *s) { s->p = grab(s->a, &s->cap, 9); } void arena_b(struct vv *s, struct ar *b) { s->p = grab(b, &s->cap, 9); } void arena_c(struct vv *s) { s->p = grab(s->a, &s->n, 9); } void arena_d(struct vv *s) { s->pp = grab(s->a, &s->m, 9); } void arena_e(struct vv *s, struct ar *b) { s->r = grab(b, &s->j, 9); } void arena_f(struct vv *s) { s->q = grab(s->a, &s->k, 9); } void arena_g(struct vv *s) { s->p = grab2(s->a, &s->cap); } void arena_h(struct vv *s, int *b) { s->p = b; } void arena_i(struct vv *s, int i) { s[i++].p = grab(s->a, &s->cap, 9); } void arena_j(struct vv *s, struct ar *b) { s->s = grab(b, &s->j, 9); } void arena_k(struct vv *s) { s->p += 1; } void arena_l(struct vv *s, struct vv *t) { s->p = grab(s->a, &t->cap, 9); }
struct keep2 { int *p OWNED OPT COUNT(cap); size_t cap; }; void renew(int *p OWNED OPT, size_t *cap) { free(p); *cap = 0; } void renew1(struct keep2 *s) { renew(s->p, &s->cap); } void renew2(struct keep2 *s) { renew(TAKE(s->p), &s->cap); } void renew3(struct keep2 *s) { renew(0, &s->cap); } void renew4(struct keep2 *s) { renew((s->p), (&s->cap)); }
int climb1(int *p COUNT(n), int n) { int t = 0; for (int i = 0; i < n; i++) t += p[i]; for (int i = 0; i + 1 < n; i++) t += p[i + 1] - p[i]; for (int i = 1; i <= n - 1; ++i) t += p[i - 1] + p[1 + i] + p[(size_t)i] + p[(long)i + 1] + p[(short)i] + p[2] + p[i * 2] + p[2 - i]; for (int i = 0; i < n; i += 1) { p[i] = t; t = i; } for (int i = 0; i < t; i++) t = p[i]; return t; } int climb2(int m[4][5], int k) { int t = 0; for (int i = 0; i < 5; i++) t += m[k][i] + m[i][k] + m[i][i + 1]; for (int i = 0; i + 2 < k; i++) { int j = i; t += m[1][j] + m[1][i + 2]; } return t; }
int climb3(int *p COUNT(n), int n) { int t = 0; int *q = &t; for (int i = 0; i < n; i++) { *q = p[i]; if (p[i]) break; } for (int i = 0; i < n; i++) { int *r = &i; *r = 2; t += p[i]; } for (short i = 0; i < n; i++) t += p[i]; for (int i = 0; i < n; i++) for (int j = 0; j < n; j++) t += p[j] * p[i]; for (int i = 0; i < one(n); i++) t += p[i]; for (size_t i = 0; i < 4; i++) { static int c; c++; t += p[i]; } for (int i = 0; n > i; i++) t += p[i]; for (int i = 0; i < n; ) t += p[i++]; for (;;) { t++; break; } for (int i = 0; i < n; i++) t++; int i; for (i = 2; i < n; i++) p[i] = p[i] / 2; return t; }
int name1(int *p COUNT(4)) { int *q = p, *r = p; return one(*(q = p)) + *(r = &p[1]) + q[one(1)] + *(p ? q : r); } int *mine1(int k) OWNED OPT { return k ? malloc(sizeof(int)) : 0; } int name2(int k) { int *p OWNED OPT = (int *)malloc(4); int *q OWNED OPT = k ? mine1(k) : mine1(one(k)); int *w OWNED OPT = mine1(one(k)); free(p); free(q); free(w); return 0; } int name3(void) { char *p OWNED OPT = (int *)mine1(1); free(p); return 0; } int name4(int *p COUNT(4), int k) { int *q = &p[one(k)]; int *r = p + one(k); return *q + *r + (p + one(1))[one(2)] + (k ? p : &k)[0]; } int name5(int *p COUNT(4), int k) { int *q; one(*(q = k ? p : 0)); return look4(q = p, k++); }
static const char *const tab1[] = {"a", "b", 0}; static const char *tab2[2][2] = {{"a", "b"}, {"c"}}; static int cell = 3; static int *const tab3[] = {&cell, 0}; static int *tab4 = &cell; static struct { const char *s TEXT; int *p OPT; int n; } tab5[] = {{"x", &cell, 1}, {"y"}}, tab6 = {0, 0, 2}; static struct { int *p COUNT(n); int n; } tab7 = {&cell, 1}, tab8 = {&cell, 9}; static int cells[4]; static int *tab9 = cells; static int *tab10[2] = {&cells[1], cells}; static struct { int *p; } tab11; int *tab12 = (int *)3;
int res1(int k) GIVES(it < k) { k = 1000; return 900; } int res2(int k) GIVES(it < k) { int *q = &k; *q = 9; return 5; } int res3(int k, int *q) GIVES(it < k) { *q = 1; return k - 1; } int res4(int k) { return res3(k, &k) + res3(one(k), &k); } int res5(int k, int z) { return res3(k, &z) + res3(4, &z) + res3(k + 1, &z); } int res6(struct pt2 *p) { return res3(p->a, &p->a) + res3(p[0].b, &p->a); } int res7(void) { static int k = 3; struct pt2 q = {1, 2}; return res3(k, &q.a) + res3(q.b, &q.a) + res3(q.a > 1 ? 2 : -q.b, &cell) + res3(cell, &cell); }
int *res8(int k, int *q) OWNED OPT COUNT(k) { *q = 9; return calloc(k, sizeof(int)); } int *res9(int k) OWNED OPT COUNT(k) { k = 2; return calloc(k, sizeof(int)); } int *res10(int k) OWNED OPT COUNT(k) { int *q = &k; *q = 2; return 0; } void res11(int k) { int *p OWNED OPT = res8(k, &k); free(p); } void res12(struct pt2 *s) { int *p OWNED OPT = res8(s->a, &s->a); free(p); p = res8(s->a + s->b, &s->a); free(p); } void res13(int k) { int z = 0, *p OWNED OPT = res8(k, &z); free(p); p = k ? res8(cell, &cell) : res8(z, &z); free(p); } void res14(struct keep2 *s) { free(s->p); s->p = res8(s->cap, &cell); s->cap = 0; }
int *res15(size_t *k, int *q) OWNED OPT COUNT(*k) { *q = 1; return calloc(*k, sizeof(int)); } void res16(size_t **k, struct keep2 *s, int i) { int z = 0, *p OWNED OPT = res15(&s->cap, &z); free(p); p = res15(*k, &z); free(p); p = res15(&s[i].cap, &i); free(p); p = res15(&s[1].cap, &z); free(p); } int *res17(struct pt2 s, int *q) OWNED OPT COUNT(s.a) { *q = 1; return calloc(s.a, sizeof(int)); } void res18(struct pt2 s, struct pt2 *t) { int *p OWNED OPT = res17(s, &s.a); free(p); p = res17(*t, &s.b); free(p); }
int *res19(int k) OWNED OPT COUNT(k) GIVES(it == 0 || it[0] == 0) { return calloc(k, sizeof(int)); } int *res20(int k) OWNED COUNT(k) GIVES(k > 0) { return 0; } int *res21(int k) OWNED OPT COUNT(k) GIVES(k > 0) { int *p OWNED OPT = calloc(k, sizeof(int)); return p; } int *res22(int k) { int *p OWNED OPT = res19(k); free(p); return 0; } const char *res23(int k) GIVES(it[0] == 'a') TEXT { return k ? "a" : "b"; }
struct vm { int *p FROM(a) COUNT(cap); size_t n ATMOST(cap), cap, m; int k ATMOST(n); struct ar *a; int *z OWNED OPT COUNT(m); }; void grow1(struct vm *s) { s->p = grab(s->a, &s->cap, 9); } void grow2(struct vm *s, int i) { s[i].p = (int *)grab(s[i].a, &s[i].cap, s[i].n); } void grow3(struct vm *s) { s->p = grab(s->a, &s->cap, one(9)); }
int see1(int i) { return tab1[i][0] + tab2[i][i][0]; } int see2(int i) { return *tab3[i]; } int see3(void) { return *tab4; } int see4(int i) { return tab5[i].s[0] + *tab5[i].p; } int see5(void) { return tab6.s[0] + tab6.n; } int see6(int i) { return tab7.p[i]; } int see7(int i) { return tab8.p[i]; } int see8(int i) { return tab9[i] + *tab10[i]; } int see9(void) { return *tab11.p; } int see10(void) { return *tab12; } int see11(void) { return *spare2; } int see12(int i) { static const char *const s[] = {"a", "bc"}; static const char *t = "a"; return s[i][1] + *t; } int see13(int i) { static int k = 1; int *s[2] = {&k, &k}; static int *z[2]; int *y[2] = {0}; return *s[i] + *z[i] + (y[i] ? 1 : 0); }
int see14(int *p, int i) { static int *z[1] = {&cell}; const char *t[] = {"a", p ? "b" : "c"}; const char *u[] = {(const char *)p}; return *z[0] + t[i][0] + u[0][0]; } int see15(void) { int k = 1; static int *z[1] = {&k}; return *z[0]; }
union un1 { int i WHEN(k == 1); float f WHEN(k == 2); int *p WHEN(k == 3); }; struct tg { int k; union un1 u; int other; }; int tag1(struct tg *s) { return s->k == 1 ? s->u.i : 0; } void tag2(struct tg *s) { s->u.i = 1; s->u.f = 2; s->other = 1; } void tag3(struct tg *s) { s->k = 2; } void tag4(struct tg *s) { take_num(&s->k); } void tag5(struct tg *s, int *p) { *s = (struct tg){3, {.p = p}, 1}; *s = (struct tg){.k = 1, .u = {.i = 5}}; *s = (struct tg){0}; } void tag6(struct tg *s, int *p) { s->u.p = p; } void tag7(union un1 *u) { u->i = 1; } void tag8(struct tg *s, int i) { s[i++].u.i = 1; } int tag9(struct tg *s, int i) { return s[i++].u.i; } void tag10(struct tg *s) { s->u.i++; s->k++; } void tag11(struct tg *s, struct tg *t) { s->u = t->u; } int tag12(struct tg s) { return *s.u.p; }
int math1(int a, int b) { return a / b + a % b + (a << b) + (a >> b) + a / 2 + a % 0 + a / 0u + (a << 31) + (a << 32) + a / sizeof(int) + a / (2 * 2) + a / 'a' + a / one(b) + (a << one(b)) + one(a) / one(b) + (one(a) << one(b)); } double math2(double a, int b, float c) { return a / b + b / a + b / 0.5 + 1e3 / b + (b ? a : c) / b + -a / b + 0x1e / b + (a + 1) / b + (a < 1) / b; } int math3(int a) { a /= 2; a /= a; a <<= a; a %= one(a); return ~a + -a + !a + +a; }
int sizes1(int n, int *p) { int a[3][2] = {{1, 2}, {3}}; char b[] = "abc"; int c[n]; return sizeof(a) + sizeof a[0] + sizeof(b) + sizeof(*p) + sizeof(n + 1) + a[n][n]; } int sizes2(int n) { int c[2 * 3], d[sizeof(int)], e['a']; int f[-(-4)]; return c[n] + d[n] + e[n] + f[n]; } enum { FOUR = 4 }; int sizes3(int n) { int c[FOUR + 1], d[(int)FOUR]; return c[n] + d[n]; } int sizes4(int n, int k) { int c[4 + n]; return c[k]; } int sizes5(void) { char b[4] = "abc", *q = b; int *w = b; return *q; }
struct own3 { const char *s OWNED OPT TEXT; char *bad OWNED OPT TEXT; const char *t TEXT; const char *o OPT TEXT; int *one1; }; void text1(struct own3 *s) { free(s->s); s->s = strdup("a"); s->t = "b"; s->t = 0; } void text2(struct own3 *s, const char *x TEXT) { s->t = x; } void text3(struct own3 *s) { s->o = 0; s->o = s->t; s->o = 1 ? "a" : "b"; } void text4(struct own3 *s) { s->bad = strdup("a"); } void text5(struct own3 *s, int *p) { s->one1 = p; s->one1 = 0; } void text6(int *p) { struct own3 x = {strdup("a"), 0, "b", "c", p}; free(x.s); } void text7(int *p, const char *y TEXT) { struct own3 x = {0, 0, y, 0, p}; one(*x.t); } void text8(struct own3 *s, int i, int *p) { s[i++].one1 = p; } void text9(struct own3 *s, char *b COUNT(4)) { s->s = b; }
char *back1(const char *s TEXT) OWNED OPT TEXT { return strdup(s); } char *back2(char *b COUNT(4)) FROM(b) TEXT { return b; } char *back3(char *b COUNT(4)) FROM(b) OPT TEXT { return b + 1; } int *back4(int n) OWNED COUNT(n) { return malloc(n * sizeof(int)); } int *back5(int n) OWNED OPT COUNT(n) { n++; return malloc(n * sizeof(int)); } int *back6(int n) OWNED OPT COUNT(n) { int *p OWNED OPT = calloc(n, sizeof(int)); return p; } int *back7(int *p COUNT(n), int n) FROM(p) { return p + n; } int back8(int *p) { return p; } int *back9(int k) { return k; } int back10(void) { return; } void back11(void) { return; } int *back12(void) OWNED { return 0; }
int copy1(char *d COUNT(9), const char *s TEXT) { strcpy(d, s); strcat(d, s); strcat(d, "x"); strncpy(d, s, 9); strcpy(d, d); snprintf(d, 9, "%s", s); snprintf(d, 9, "%s%s", d, s + 1); memset(d, 0, 9); memset(d, 0, one(9)); memcpy(d, s, 3); return strlen(d) + strcmp(d, s) + (int)strtol(s, 0, 10); } int copy2(const char *s TEXT) { return (int)strtol(s, s, 10); } int copy3(int *p) { puts(p); return 0; } int copy4(const char *s TEXT) { strcat(s, "a"); return 0; } int copy5(struct keep2 *s) { memset(s, 0, sizeof *s); return 0; } int copy6(int *p OWNED OPT) { p = realloc(p, 8); p = realloc(p, one(16)); free(p); p = 0; p = realloc(0, 4); free(p); return 0; } int copy7(FILE *f) { free(f); return 0; } int copy8(FILE *f OWNED) { free(f); return 0; }
int kinds1(int (*f)(int), int k) { int (*g)(int) = f, (*h[2])(int) = {f, f}; g = one; g = &one; g = *f; h[0] = g; return f(1) + g(k) + h[k](1) + (*f)(2) + (f != 0) + !f + (f ? 1 : 0) + (f == one); } int kinds2(int (*f)(int)) { return f + 1; } int kinds3(int (*f)(int)) { f++; return 1; } int kinds4(int (*f)(int)) { return ((int (*)(int))f)(1); } int kinds5(int (*f)(int)) { f += 1; return -f; } int kinds6(int k) { int (*g)(int) = k ? one : 0; return (k ? g : one)(k); } int kinds7(struct list *l) { return ((char)1 ? l : 0)->n + (int)(size_t)l->n + (int)l; } int kinds8(int k) { void *p = &k; int *q = p; char *c = (char *)&k; const void *v = &k; return *q + c[1] + *(const int *)v; } int kinds9(struct list *l) { void *p = l; const char *c = (const char *)l; return c[0]; }
void lits(struct list *l, struct pt2 *q, int k) { *q = (struct pt2){1, k}; *q = (struct pt2){.b = one(1)}; struct pt2 a = {k, k}, b = a, c[2] = {{1}, {2, 3}}, d; d = c[k]; *l = (struct list){malloc(4), 1, 1}; struct list x = (struct list){0}, y = {calloc(k, 4), one(1), k}, z = *l; *q = k ? a : b; a.b += 2; (void)x; (void)(k, 1); k = (1, 2); int *w = (int[2]){1, 2}; int **ww = (int *[1]){w}; ; }
void bad1(struct list *l) { l->v++; } void bad2(int *p) { p--; p -= 1; } void bad3(int *p COUNT(4)) { int *q = p - 1; } void bad4(int *p) { int k = p; } void bad5(int k) { int *p = k; } void bad6(int *p) { int a[2]; a = p; } void bad7(struct list *l) { *&l->v = 0; } void bad8(struct list *l) { l->cap = 1; } void bad9(int **p) { *p = 0; } void bad10(int *p, int k) { p * 2; } void bad11(int *p, int k) { k - p; } void bad12(int k) { &one(k); } void bad13(int h_) { } void bad14(void) { int h_; } void bad15(int k) { int k; } void bad16(int k) { extern int z; } _Noreturn void bad17(int k) { if (k) return; abort(); } _Noreturn void bad18(void) { abort(); } void bad19(const struct list *l) { l->n = 1; } void bad20(int k) { one(k, 1); } void bad21(void) { one(); } void bad22(int k) { sizeof(int[k]); } void bad23(const int *p) { int *q = (int *)p; } void bad24(int *p) { static int *q; }
void bad25(int k) { switch (k) { case 1: k++; break; default: k--; } while (k) { k--; continue; } do { k++; } while (k < 3); if (k) goto end; else k = 2; end: ; } void bad26(int *p COUNT(k), int k) { p[k = 1]; } void bad27(struct list *l) { l->v[l->n = 2] = 1; } void bad28(struct list *l) { l->v[l->n++] = l->n; } int steps(char *p TEXT) { int n = 0; while (*p++) n++; return n; } int steps2(struct list *l) { return *l->v++; }
void bad29(void) { union { int a; char *b; } u; u.a = 1; } void bad30(struct tg *s, int *p) { s->u = (union un1){.p = p}; } void bad31(struct mutex_ *m) { lock(m); } void bad32(mutex *m, condition *c, _Atomic int *a, int *k) { lock(&*m); unlock(&*m); wake_one(&*c); wake_all(&*c); wake_one(&*m); __time_ms__(1); __atomic_fetch_add(a, 1, 5); } void bad33(_Atomic int *a, int k) { __atomic_fetch_add(&*a, 1, 5); __atomic_fetch_add(&*a, 1, k); } void bad34(int *a) { __atomic_fetch_add(&*a, 1, 5); } void at1(_Atomic int *a, int k) { int e = 0; __atomic_fetch_add(&*a, one(k), 5); __atomic_exchange_n(&*a, 1, 5); __atomic_compare_exchange_n(&*a, &e, k, 0, 5, 5); *a = 1; (*a)++; k = *a / *a; } void bad35(_Atomic int *a, long e) { __atomic_compare_exchange_n(&*a, &e, 1, 0, 5, 5); } void bad36(_Atomic int *a, int *p) { __atomic_exchange_n(&*a, p, 5); }
struct sty { int a STAYS; }; struct otc { const char *s OWNED OPT TEXT COUNT(n); size_t n; const char *t TEXT COUNT(n); }; typedef int (*op1)(int); typedef int (*op2)(int *); static int tabc[] COUNT(3) = {1, 2, 3}; extern int tabd[] COUNT(5); static const int tabe[3] = {1}; extern int far1(struct list *l) UNSAFE; extern int far2(const struct list *l) UNSAFE; extern int far3(int *p OWNED) UNSAFE; extern int far4(int *p, int k, int (*f)(int)) UNSAFE;
void sty1(struct sty *s) { take_num(&s->a); } void sty2(struct sty *s) { s->a = 1; } void otc1(void) { struct otc x = {strdup("a"), 1}; free(x.s); } void otc2(struct otc *s) { s->s = strdup("a"); } void otc3(struct otc *s) { s->t = "a"; } void otc4(void) { struct otc x = {0, 0, "a"}; } int tabs1(int i) { return tabc[i] + tabd[i] + tabe[i] + *tabc + tabd[4]; } int tabs2(int i) { int *p = tabd, *q = &tabc[i]; return p[i] + q[i]; }
op1 ret1(void) { return one; } op1 ret2(void) { return steps; } op1 ret3(void) { return 0; } int ret4(void) { return one; } op1 ret5(int k) { return k ? one : fact1; } op1 ret6(int k) { return k; }
int still1(struct list *l) { struct vw2 { int *p OPT; } v = {0}; return l->v[0] + l->v[1] + (v.p ? 1 : 0); } int still2(struct list *l, int k) { puts("a"); printf("%d", k); return l->v[0] + l->v[l->cap - 1] + abs(k); } int still3(struct list *l) { return l->v[0] + far1(l) + l->v[1]; } int still4(struct list *l) { return l->v[0] + far2(l) + l->v[1]; } int still5(struct list *l, int *p OWNED) { return l->v[0] + far3(p) + l->v[1]; } int still6(struct list *l, int *p) { return l->v[0] + far4(p, 1, one) + l->v[1]; } int still7(struct list *l) { return l->v[0] + still2(l, 1) + still7(l); } int still8(struct list *l) { push(l, 1); return l->v[0]; } int still9(struct list *l) { still8(l); return l->v[0]; }
int still10(struct list *l) { int k = 0; { size_t k = 1; k++; } return l->v[k] + l->v[1]; } int still11(struct list *l) { { int k = 1; k++; } { int *k = l->v; if (k) k[0] = 1; } return l->v[0] + l->v[1]; } int still12(struct list *l) { { int k = 1; k++; } { int k = 2; k--; } { char k = 2; k--; } return l->v[0] + l->v[1]; } int still13(struct list *l COUNT(2)) { return l->v[0] + l[1].v[1]; } int still14(struct list *l OPT) { return l ? l->v[0] + l->v[1] : 0; } int still15(struct list *l, struct list *k) { l = k; return l->v[0] + k->v[1]; } int still16(struct list *l, int (*f)(int)) { return l->v[0] + f(1) + l->v[1]; } int still17(struct list *l) { l->n++; return l->v[0] + l->v[1]; } int still18(struct list *l) { size_t *p = &l->n; *p = 1; return l->v[0] + l->v[1]; } int still19(struct list *l) { take_size(&l->cap); return l->v[0]; } int still20(struct list *l) { int *p = l->v; p[0] = 1; memset(l->v, 0, l->cap * 4); return l->v[0] + (int)strlen("a"); } int still21(struct list *l) { free(TAKE(l->v)); return l->v[0]; } int still22(struct list *l) { l->cap = 1; return l->v[0]; }
void ap1(struct list *l) { l->v[l->cap = 2] = 1; } void ap2(struct list *l) { int *p = &l->v[l->cap = 2]; *p = 1; } void ap3(struct list *l) { int *p = l->v + (l->cap = 2); *p = 1; } void ap4(struct list *l) { l->v[0] = l->cap = 2; } void ap5(struct list *l) { l->v[l->n] = l->n++; } void ap6(struct list *l, struct list *k, int i) { l[i].n = i++; k[i].n += i; } int pick(struct pt2 p, int k BELOW(p.b), int m WITH(p.a < m)) { return p.a + k + m; } int ap7(struct pt2 *q, int i) { return pick(q[i++], 1, 2); } int ap8(struct pt2 q, int i) { return pick(q, i, 2) + pick(q = (struct pt2){1, 2}, q.a, 2) + pick(q, 1, i++); } int below5(int k BELOW(n), int n) { return k; } int ap9(int k) { struct pt2 q = {1, 2}; return below5(k++, 4) + pick(q, k++, k) + below5(k, k++); }
void index1(struct list *l, int *p COUNT(n), int n) { int t = 0; for (int i = 0; i < n; i++) { t = p[i]; p[t + i] = p[i + t]; p[i + i] = p[n - i]; p[n - 1] = p[i - n]; l->v[i] = p[i & 1]; p[(i)] = 1; } for (int i = 0; i < n; i++) { n--; p[i] = 1; } for (int i = 0; i < n; i++) p[i++] = 1; for (int i = 0; i < n + t; i++) p[i] = 1; for (int i = 0; i < p[0]; i++) p[i] = 1; for (long long i = 0; i < n; i++) p[i] = 1; for (unsigned i = 0; i <= 3; i++) p[i] = 1; for (const int i = 0; i < 4; i++) p[i] = 1; for (int i = 0; i < n; i++) { if (p[i]) continue; again: p[i] = 1; } for (int i = 0; n < i; i++) p[i] = 1; for (int i = 0; i < n; i--) p[i] = 1; for (int i = 0; i < n; i += 2) p[i] = 1; for (int i = 0; i + n < n; i++) p[i] = 1; for (int i = 0; i - 1 < n; i++) p[i] = 1; }
struct vwc { int *p OPT; }; void fixed_a(int *p) { const struct vwc v = {p}; v.p = 0; } void fixed_b(const struct vwc *v) { v->p = 0; } void fixed_c(int *const p) { p = 0; } void fixed_d(int *p, int *q) { int *const r = p; r = q; } void fixed_e(int (*const f)(int)) { f = one; } int fixed_f(const struct list *l) { int *p = l->v; return *p; } void fixed_g(const int a[4]) { int *p = a; *p = 1; } void waits1(mutex *m, condition *c) { __lock__(m); } void waits2(mutex *m, condition *c) { lock(&*m); __wait_on__(&*c, m); unlock(&*m); } void waits3(int *m) { lock(&*m); } void waits4(mutex *m, condition *c, int i) { __wait_on__(&*c, &m[i++]); }
int below6(int i BELOW(n), int n, int x) { return i + n + x; } int ap10(int k) { return below6(0, k, k++); } int ap11(int k) { return below6(0, k, one(k)) + below6(k, 9, k = 2); } int ap12(int *p COUNT(n), int n) { return *(p + (n = 2)); } int ap13(int *p COUNT(n), int n) { return *(p + n++); } int sizes6(int k) { int c[k + 4]; return c[0]; } int climb4(int *p COUNT(n), int n) { int t = 0; for (int i = 0; i + 1 < n; i++) t += p[1 + i]; for (int i = 0; i < n; i++) t += p[t + i]; for (int i = 0; i < n; i++) t += p[i + t]; for (int i = 1; i < n; i++) t += p[i - 1]; for (int i = 0; i < n; i++) t += p[(size_t)i]; return t; }
long long times(void) { return time_ms() + 1; } void nap1(mutex *m, condition *c, int k) { lock(&*m); wait_on(&*c, &*m); wait_until(&*c, &*m, time_ms() + k); unlock(&*m); } void nap2(mutex *m, condition *c, int *k) { lock(&*m); wait_until(&*c, &*m, k); unlock(&*m); } void nap3(mutex *m, condition *c) { lock(&m[one(0)]); wait_until(&*c, &*m, 1.5); unlock(&*m); } void nap4(mutex *m, condition *c, int i) { wait_on(&c[i++], &*m); }
int main(int argc, char **argv) { return argv[1][0] + (argc > 2 ? argv[2][1] : 0); }
'''
# Whole files: functions of system headers that are used, two that call through a pointer, vectors, things that were not read. Preprocessed already.
FILES = [b'''# 1 "/sys/a.h" 1 3
typedef unsigned long long size_t; void *malloc(size_t n); void free(void *p); void abort(void);
static inline int zz(int x) { return x + 1; } static inline int bb(int x) { return zz(x); } static inline int aa(int x) { return bb(x) + zz(2); } static inline int cc(int x) { return x; } static inline int bad(int *p) { return p[5]; } static inline int never(int *p) { p++; return *p; } static inline int wrong(int *p) { p--; return *p; }
# 2 "x.c" 2
int two(int x) { return cc(x) + aa(x); } int one(int x) { return two(x) + bad(&x); } int three(int x) { return wrong(&x) + one(1); }
''', b'''# 1 "/sys/a.h" 1 3
static inline int zz(int x) { return x + 1; } static inline int bb(int x) { return zz(x); } static inline int aa(int x) { return bb(x) + zz(2); } static inline int cc(int x) { return x; } int proto(int x); int proto(int x) { return x / 2; }
# 2 "x.c" 2
int two(int x) { return cc(x) + aa(x); } int one(int x) { return two(x) + proto(x); }
# 1 "own.h" 1
static int mine(int x) { return x + 7; }
# 5 "x.c" 2
int last(int x) { return mine(x); }
''', b'''int a(int x) { return x; } int b(int x __gone__(IN)) { return x; } __gone__(FACT) int c(int x) { return x; } struct s { int a __gone__(GROWS); int b; }; int d(struct s *x) { return x->b; } __gone__ int e(int x) { return x; }
''', b'''int f(int x) { return x; } int g(int x) { return x; } __gone__
''', b'''struct ow { int *p __owned__ __opt__ __count__(n); int n; }; static struct ow g; static struct ow h;
int first(int (*f)(int)) { return f(1); } int touches(int (*f)(int)) { if (g.n) g.p[0] = 1; return f(2); } int plain1(int x) { return x; } int calls(int x) { return first(plain1) + touches(plain1) + x; } int second(int (*f)(int)) { return f(3); } int also(int x) { h.n; return second(plain1); }
''', b'''struct ow { int *p __owned__ __opt__ __count__(n); int n; }; static struct ow g; int first(int (*f)(int)) { return f(1); } int uses(int (*f)(int)) { if (g.n) return g.p[0] + first(f); return 0; } int touches(int (*f)(int)) { if (g.n) g.p[0] = 1; return f(2); }
''', b'''typedef float v4 __attribute__((vector_size(16))); typedef int plain; typedef v4 v5; int f1(int x) { v4 a; return x; } v4 gv; struct sv { v4 q; }; int f2(int x) __unsafe__ { v4 b; return x; } int f3(int x) { return x; } int f4(v4 *p) { return 0; } int f5(v5 *p) { return 0; }
''', b'''typedef float v4 __attribute__((vector_size(16))); int f2(int x) __unsafe__ { v4 b; return x; } int f3(int x) { return x; }
''', b'''int f(int x) { return x; } float gg __attribute__((vector_size(16))); int f3(int x) { return x; }
''', b'''struct a { struct b { int x; } b; struct a *p; struct { struct b c[2]; } q; }; struct c { struct c c; }; int f(int x) { return x; }
''', b'''struct a; struct b { struct a *a; }; struct a { struct b b[3][2]; int z; }; union u { struct a a; struct b b; }; int f(struct a *x) { return x->z; }
''', b'''struct a; struct b { struct a *a; union u { int i; struct d { int e; } d; } u; }; struct a { struct b b[3][2]; }; int f(int x) { static int k = 3; static int t[2] = {1, 2}; return x + k + t[x]; } int trust(int *p) __unsafe__ { return p[9]; } int g(int x) { static int k = 4; return trust(&x) + k; }
''', b'''int f(int x) { return x; } int @; int g(int x) { return x +; } int h(int x) { return y; } int f(int x); _Static_assert(1, "x"); int k(int x) { return k(x); } int i__j; int h2(int x) { return h3(x); }
''', b'''typedef struct mutex_ { unsigned state; } mutex; typedef struct mutex_ mutex2; const char *f(void) __from__(0) __text__ { return "typedef struct mutex_ { unsigned state; } mutex;"; } int g(int x) { return x; }
''', b'''const char *f(void) __text__ { return "typedef struct mutex_ {} mutex;"; } typedef struct mutex_ mutex3; typedef struct mutex_ { int a; } other; struct mutex_ mm; int g(int x) { return x; }
''']
# Threads: structs, globals and functions that say something about them, many of them wrong on purpose.
LOCKED = '''#include "parallel.h"
struct tre { int v; struct tre *l OWNED OPT, *r OWNED OPT; }; typedef int gnum GUARDED(m); typedef _Atomic int anum; struct g1 { mutex m, m2; condition c; gnum a; int b GUARDED(m); int arr[4] GUARDED(m); anum n; _Atomic int k[3]; const int lim; struct list l GUARDED(m); struct { int x GUARDED(m); } in; int *p OWNED OPT GUARDED(m); _Atomic double d; }; struct g2 { struct g1 g; struct g1 two[2]; int plain; };
struct s1 { int a GUARDED(b); int b; }; struct s2 { mutex m; int *p GUARDED(m) COUNT(n); int n GUARDED(m); }; struct s3 { mutex m; int *p GUARDED(m); const char *t GUARDED(m) TEXT; const char *u GUARDED(m) OPT; int g GUARDED(m); mutex z GUARDED(m); _Atomic int y GUARDED(m); }; struct s4 { _Atomic int n; int *p COUNT(n); _Atomic int *q; _Atomic int **r; int w GUARDED(1); int v GUARDED(nope); }; union s5 { mutex m; int a; }; struct s6 { union { _Atomic int a; int b; } u; int q; }; struct s7 { mutex m; struct s7 *next OWNED OPT GUARDED(m); struct tre *t OWNED OPT GUARDED(m); FILE *f OWNED OPT GUARDED(m); struct { int *p; } bad GUARDED(m); };
static struct g1 z1, z2 = {0}, z3 = {.lim = 5}, z4 = {.a = 1}, z5 = {{0}}, z6 = {.k = {1, 2}}, z7 = {.p = 0}, z8 = {.p = (int *)0, .lim = 2}; static struct g2 y1[2] = {{0}, {0}}, y2 = {.g = {0}, .plain = 3}, y3 = {.two = {{0}, {.lim = 1}}}, y4 = {.two = {[1] = {0}}}, y5 = {.g = {.b = 1}}; static mutex gm, gm2 = {0}, gms[2], gmi[2] = {{0}, {0}}, gmj = {1}; static condition gc; static int gn GUARDED(gm), *gp GUARDED(gm), go2 GUARDED(gn), garr[3] GUARDED(gm); static _Atomic int ga = 3, gb[2] = {1, 2}, *gq; static struct list gl GUARDED(gm); int open1; static int hid1; static const int con1 = 1; static const int *cp1 = &con1; static const int *const cp2 = &con1, *const cp3 = &hid1; static const struct g3 { const int *p; int (*f)(int); } cs1 = {&con1, one}, cs2 = {&hid1, one}; static int (*fp1)(int) = one; static int (*const fp2)(int) = one; extern const int *const cp4; static const char *const names1[] = {"a", "b"}; static const char *names2[] = {"a"}; static const int *const cp5 = &cs1.p[0]; static const struct ring { const struct ring *r; } ra, rb = {&ra}, rc = {&rc};
int use1(void) { return con1 + ga + gb[1]; } int use2(void) { return hid1; } int use3(void) { return open1; } int use4(void) { return *cp1; } int use5(void) { return *cp2; } int use6(void) { return *cp3; } int use7(void) { return *cs1.p + cs1.f(1); } int use8(void) { return *cs2.p; } int use9(void) { return fp1(1); } int use10(void) { return fp2(1); } int use11(void) { return *cp4; } int use12(int i) { return names1[i][0]; } int use13(int i) { return names2[i][0]; } int use14(void) { return *cp5; } int use15(void) { return rb.r == 0; } int use16(void) { static int k; k++; return k; } int use17(void) { static const int k = 2; return k; } int use18(void) { static _Atomic int k; return k; } int use19(void) { return rand() + (int)strlen(getenv("A")); } int use20(int (*f)(int)) { return f(1); } int use21(void) { return z1.lim + z3.n; } int use22(void) { hid1 = 1; return rand(); } int use23(void) { return rc.r == 0; } int use24(void) { return sizeof(hid1); }
int lk1(struct g1 *s) { lock(&s->m); int t = s->a + s->b + s->arr[1] + s->l.v[0]; s->a++; unlock(&s->m); return t + s->n + s->k[1] + s->lim; } int lk2(struct g1 *s) { return s->a; } int lk3(struct g1 *s) { lock(&s->m); return s->b; } int lk4(struct g1 *s) { lock(&s->m2); int t = s->b; unlock(&s->m2); return t; } void lk5(struct g1 *s) { lock(&s->m); lock(&s->m); unlock(&s->m); } void lk6(struct g1 *s) { unlock(&s->m); } void lk7(struct g1 *s) { lock(&s->m); } void lk8(struct g1 *s, int k) { if (k) lock(&s->m); s->b = 1; if (k) unlock(&s->m); } void lk9(struct g1 *s, int k) { lock(&s->m); if (k) { s->b = 1; unlock(&s->m); return; } s->b = 2; unlock(&s->m); } void lk10(struct g1 *s, int k) { lock(&s->m); if (k) unlock(&s->m); else unlock(&s->m); } void lk11(struct g1 *s, int k) { if (k) { lock(&s->m); } else { return; } s->b = 1; unlock(&s->m); } void lk12(struct g1 *s, int k) { if (k) return; else lock(&s->m); s->b++; unlock(&s->m); } void lk13(struct g1 *s, int k) { lock(&s->m); if (k) abort(); unlock(&s->m); }
void lp1(struct g1 *s, int k) { while (k--) { lock(&s->m); s->b++; unlock(&s->m); } } void lp2(struct g1 *s, int k) { while (k--) lock(&s->m); } void lp3(struct g1 *s, int k) { for (;;) { lock(&s->m); if (s->b) { unlock(&s->m); break; } unlock(&s->m); } } void lp4(struct g1 *s, int k) { for (;;) { lock(&s->m); if (s->b) break; unlock(&s->m); } unlock(&s->m); } void lp5(struct g1 *s, int k) { for (int i = 0; i < k; i++) { lock(&s->m); if (i) continue; unlock(&s->m); } } void lp6(struct g1 *s, int k) { do { lock(&s->m); s->b++; unlock(&s->m); } while (s->b); } void lp7(struct g1 *s, int k) { lock(&s->m); do { s->b++; } while (s->b < k); for (s->b = 0; s->b < k; s->b++) ; while (s->b) s->b--; unlock(&s->m); } void lp8(struct g1 *s, int k) { switch (k) { case 1: lock(&s->m); s->b = 1; unlock(&s->m); break; case 2: lock(&s->m); case 3: unlock(&s->m); break; default: break; } } void lp9(struct g1 *s, int k) { lock(&s->m); switch (k) { case 1: s->b = 1; break; case 2: unlock(&s->m); return; default: s->b = 3; } unlock(&s->m); } void lp10(struct g1 *s, int k) { lock(&s->m); if (k) goto out; s->b = 1; out: unlock(&s->m); } void lp11(struct g1 *s, int k) { if (k) goto out; lock(&s->m); s->b = 1; unlock(&s->m); return; out: lock(&s->m); unlock(&s->m); } void lp12(struct g1 *s, int k) { switch (k) { case 1: lock(&s->m); break; } } void lp13(struct g1 *s, int k) { for (;;) { switch (k) { case 1: lock(&s->m); continue; } } } void lp14(struct g1 *s) { lock(&s->m); for (;;) { return; } }
void nm1(struct g1 *s, struct g1 *t) { lock(&s->m); t->b = 1; unlock(&s->m); } void nm2(struct g1 *s, struct g1 *t) { s = t; lock(&s->m); unlock(&s->m); } void nm3(struct g2 *s) { lock(&s->g.m); s->g.b = 1; unlock(&s->g.m); lock(&s->two[0].m); unlock(&s->two[0].m); } void nm4(struct g2 *s) { struct g1 *a = &s->two[1]; lock(&a->m); a->b = 1; a[0].b = 2; (*a).b = 3; unlock(&a->m); } void nm5(void) { lock(&gm); gn = 1; garr[2] = 2; unlock(&gm); gn = 2; } void nm6(void) { lock(&gms[0]); unlock(&gms[0]); } void nm7(void) { lock(&z1.m); z1.b = 1; unlock(&z1.m); } void nm8(void) { struct g1 x = {0}; lock(&x.m); x.b = 1; unlock(&x.m); (&x)->b = 1; } void nm9(struct g1 *s, int k) { { struct g1 *q = s; lock(&q->m); q->b = k; unlock(&q->m); } { struct g1 *q = s; q->n = 1; } } void nm10(struct g1 *s) { struct g1 **q = &s; lock(&s->m); unlock(&s->m); } void nm11(const struct g1 *s) { lock(&s->m); unlock(&s->m); } void nm12(struct g1 *s) { lock(s); } void nm13(struct g1 *s) { lock(&s->b); } void nm14(struct g1 *s) { lock(&s->c); } void nm15(struct g1 *s COUNT(2), int i) { lock(&s[i].m); unlock(&s[i].m); } void nm16(struct g1 *s COUNT(2), int i) { s[i].b = 1; } void nm17(struct g1 *s) { lock(&(*s).m); s->b = 1; unlock(&s[0].m); } void nm18(void) { static struct g1 *q; lock(&q->m); }
void in1(struct g1 *s) { s->m.state = 1; } void in2(struct g1 *s) { int k = s->k; } void in3(struct g1 *s, struct g1 *t) { *s = *t; } void in4(struct g1 *s) { struct g1 x = *s; } void in5(struct g1 *s) { mutex x = s->m; } void in6(struct g1 *s) { *s = (struct g1){0}; } void in7(struct g1 *s) { _Atomic int *p = &s->n; } void in8(struct g1 *s) { lock(&s->m); int *p = &s->b; *p = 1; unlock(&s->m); } void in9(struct g1 *s) { int *p = &s->b; } void in10(struct g1 *s) { lock(&s->m); struct list *l = &s->l; l->n = 1; unlock(&s->m); l->n = 2; } void in11(struct g1 *s) { s->d += 1; } void in12(struct g1 *s) { s->d = s->d + 1; s->n += 2; s->n++; --s->n; } void in13(struct g1 *s) { memset(s, 0, sizeof *s); } void in14(void) { _Atomic int k = 1; } void in15(void) { int k GUARDED(gm) = 1; } void in16(void) { struct g1 x = {.b = 2}; } void in17(void) { struct g1 x = {.lim = 2}, y[2] = {{0}}; struct g1 *p OWNED OPT = calloc(1, sizeof *p); free(p); } void in18(_Atomic int a) { } void in19(struct g1 a) { } void in20(_Atomic int *a) { } void in21(int *p COUNT(ga)) { } void in22(int *p COUNT(gn)) { } void in23(int *p COUNT(hid1)) { } int in24(struct s4 *s, int i) { return s->p[i]; } void in25(struct g1 *s, int *p COUNT(s->b)) { } int *in26(struct g1 *s) FROM(s) { return &s->b; } void in27(struct g1 *s) { lock(&s->m); s->l = (struct list){0}; struct list q = s->l; unlock(&s->m); } void in28(struct g1 *s) { lock(&s->m); int *q = s->arr; q[1] = 2; unlock(&s->m); } void in29(void) { gb[1] = 2; int k = gb[0]; const int *p = gb; }
void sl1(struct g1 *s) { lock(&s->m); while (!s->b) wait_on(&s->c, &s->m); s->b = 0; unlock(&s->m); wake_one(&s->c); wake_all(&s->c); } void sl2(struct g1 *s) { wait_on(&s->c, &s->m); } void sl3(struct g1 *s) { lock(&s->m); wait_on(&s->m, &s->c); unlock(&s->m); } void sl4(struct g1 *s) { lock(&s->m); long long t = time_ms(); wait_until(&s->c, &s->m, t + s->b); unlock(&s->m); } void sl5(const struct g1 *s) { wake_one(&s->c); } void sl6(struct g1 *s, int k) { k = 1, wake_one(&s->c); } void sl7(struct g1 *s) { if (s->n) wake_one(&s->c); else (wake_all(&s->c)); } void sl8(struct g1 *s) { lock(&s->m), unlock(&s->m); } void sl9(struct g1 *s) { lock(&s->m); wait_until(&s->c, &s->m, s->a); unlock(&s->m); } void sl10(struct g1 *s) { lock(&s->m2); wait_on(&s->c, &s->m); unlock(&s->m2); }
struct job { struct g1 *s; const int *in COUNT(n); int *out COUNT(n); size_t n; long sum; }; void w1(struct job *j) { for (size_t i = 0; i < j->n; i++) j->sum += j->in[i]; struct g1 *s = j->s; lock(&s->m); s->b++; unlock(&s->m); } void w2(int *k) { *k += 1; } void w3(int *k, int b) { } int w4(int *k) { return 1; } void w5(int *k OPT) { } void w6(const int *k) { } void w7(void) { } void w8(struct job *j) { w1(j); parallel(w2, &j->out[0], 1); } void w9(long *k) { *k = hid1; }
void pr1(struct job *j COUNT(n), size_t n) { parallel(w1, j, n); } void pr2(void) { int a[4] = {0}; parallel(w2, a, 4); parallel(w2, a, one(3)); parallel(w2, &a[1], 2); parallel(w2, a + 1, 2); } void pr3(int *a COUNT(4)) { parallel(w3, a, 4); } void pr4(int *a COUNT(4)) { parallel(w4, a, 4); } void pr5(int *a COUNT(4)) { parallel(w5, a, 4); } void pr6(int *a COUNT(4)) { parallel(w6, a, 4); } void pr7(int *a COUNT(4)) { parallel(w7, a, 4); } void pr8(long *a COUNT(4)) { parallel(w2, a, 4); } void pr9(int *a COUNT(4)) { parallel(w2, a, a); } void pr10(int *a COUNT(4), int i) { parallel(w2, &a[i++], 1); } void pr11(int a) { parallel(w2, a, 1); } void pr12(int *a COUNT(4), int w2) { parallel(w2, a, 4); } void pr13(int *a COUNT(4), void (*f)(int *)) { parallel(f, a, 4); } void pr14(int *a COUNT(4)) { __parallel__(w2, a); } void pr15(int *a COUNT(4)) { for (int i = 0; i < 4; i++) { parallel(w2, a, i); a[i] = 1; } } void pr16(int *a COUNT(4)) { int k = 0; k = 1, parallel(w2, a, 4); } void pr17(struct job *j COUNT(n), size_t n) { parallel(w8, j, n); parallel(w1, j, n); parallel(w8, j, n); } void pr18(long *a COUNT(4)) { parallel(w9, a, 4); parallel(nope1, a, 4); }
struct j1 { int *a[3]; int *o OWNED OPT COUNT(n); int n; struct { const int *q OPT; } in[2]; }; void k1(struct j1 *j) { } struct j2 { int *a[70]; }; void k2(struct j2 *j) { } struct j3 { int (*f)(int); }; void k3(struct j3 *j) { } struct j4 { union { int *p; int k; } u; }; void k4(struct j4 *j) { } struct j5 { struct tre *t; }; void k5(struct j5 *j) { } struct j6 { const struct tre *t; }; void k6(struct j6 *j) { } struct j7 { const struct tre *t; int *o COUNT(n); int n; }; void k7(struct j7 *j) { } struct j8 { struct tre *t OWNED OPT; }; void k8(struct j8 *j) { } struct j9 { struct tre *t OWNED OPT; int *o; }; void k9(struct j9 *j) { } struct j10 { mutex *m; }; void k10(struct j10 *j) { } struct j11 { int **pp; }; void k11(struct j11 *j) { } struct j12 { void *v; }; void k12(struct j12 *j) { } struct j13 { FILE *f; FILE *g OWNED OPT; }; void k13(struct j13 *j) { } struct j14 { const struct list *l; }; void k14(struct j14 *j) { } struct j15 { const struct j15 *up OWNED OPT; const struct tre *t; }; void k15(struct j15 *j) { } struct j16 { mutex m; int a GUARDED(m); int *own OWNED OPT GUARDED(m); struct g1 *s; const struct g1 *cs; }; void k16(struct j16 *j) { } struct j17 { struct job *deep; }; void k17(struct j17 *j) { } struct tree2 { int v; struct tree2 *l OWNED OPT; int *b; }; struct j18 { const struct tree2 *t; }; void k18(struct j18 *j) { } struct j19 { struct j19 *n OWNED OPT; const struct j19 *see; }; void k19(struct j19 *j) { } struct j20 { struct tre *t OWNED OPT; const int *see; }; void k20(struct j20 *j) { } struct j21 { struct tre *t OWNED OPT; struct g1 *s; int m[2]; }; void k21(struct j21 *j) { } void k22(struct tre **t) { } struct nope2; struct j23 { struct nope2 *n; }; void k23(struct j23 *j) { } struct j24 { const char *t TEXT; char *b OWNED OPT TEXT; }; void k24(struct j24 *j) { }
#define RUN(x) void r##x(struct j##x *j COUNT(n), size_t n) { parallel(k##x, j, n); }
RUN(1) RUN(2) RUN(3) RUN(4) RUN(5) RUN(6) RUN(7) RUN(8) RUN(9) RUN(10) RUN(11) RUN(12) RUN(13) RUN(14) RUN(15) RUN(16) RUN(17) RUN(18) RUN(19) RUN(20) RUN(21) RUN(23) RUN(24) void r22(struct tre **t COUNT(2)) { parallel(k22, t, 2); }
struct j30 { struct tre *t[2]; }; void k30(struct j30 *j) { } struct j31 { const struct tre *t[2]; int k; }; void k31(struct j31 *j) { } struct j32 { const struct tre *t; struct tre *o OWNED OPT; }; void k32(struct j32 *j) { } struct j33 { const struct tre *t; const int *see; const struct g1 *g; }; void k33(struct j33 *j) { } struct j34 { struct tre *t OWNED OPT; const struct tre *see; }; void k34(struct j34 *j) { } struct j35 { int v; struct tre *t OWNED OPT; struct j35 *n OWNED OPT; const _Atomic int *q; }; void k35(struct j35 *j) { } struct j36 { const struct j36 *n; int k; }; void k36(struct j36 *j) { } struct j37 { struct tre *t OWNED OPT; struct sync1 *s; }; struct sync1 { mutex m; struct tre *t OWNED OPT GUARDED(m); }; void k37(struct j37 *j) { } struct j38 { struct tre *t OWNED OPT; struct tre *u OWNED OPT; int *w OWNED COUNT(3); struct sync1 *s; }; void k38(struct j38 *j) { } struct own5 { struct tre t; struct own5 *n OWNED OPT; }; struct j39 { const struct own5 *o; }; void k39(struct j39 *j) { } struct j40 { struct { const struct j40 *n OWNED OPT; } in; }; struct j41 { const struct j41w *n; }; struct j41w { struct j41 *n OWNED OPT; }; void k41(struct j41 *j) { } struct j42 { struct { struct tre *t OWNED OPT; } in; const struct tre *see; }; void k42(struct j42 *j) { } struct empty1 { }; struct j43 { struct empty1 *e; mutex ms[2]; struct tre *own[2] OWNED OPT; }; void k43(struct j43 *j) { }
RUN(30) RUN(31) RUN(32) RUN(33) RUN(34) RUN(35) RUN(36) RUN(37) RUN(38) RUN(39) RUN(41) RUN(42) RUN(43)
static struct { condition c; int plain; } gcp; static struct { mutex m; int plain; } gmp; static const struct { int a; const int *p; int *q; } cs3, cs4 = {1, &con1, 0}; static const struct { int a; const int *p; const int *const *z; } cs5 = {1}; static const struct { int a, b; const int *p; } cs6 = {1, 2, &con1}, cs7 = {.p = &hid1}, cs8; static const int *const ca1[2] = {&con1, &hid1}, *const ca2[2] = {&con1, 0}, *const ca3[2]; static struct list lst1; static const struct list lst2 = {0}; static const struct { _Atomic int a; int b; } syn1 = {1, 2}; static struct { _Atomic int a; const int b; const int c : 3; } syn2; static struct { _Atomic int a; int b; } syn3;
int al1(void) { return cs3.a; } int al2(void) { return cs4.a; } int al3(void) { return cs5.a; } int al4(void) { return cs6.a; } int al5(void) { return cs7.a; } int al6(void) { return cs8.a; } int al7(int i) { return ca1[i] == 0; } int al8(int i) { return ca2[i] == 0; } int al9(int i) { return ca3[i] == 0; } int al10(void) { return cp4 == 0; } int al11(void) { return (int)lst1.n + (int)lst2.n; } int al12(void) { return (int)lst2.n; } int al13(void) { return syn1.b; } int al14(void) { return syn2.b; } int al15(void) { return syn3.b; } int al16(void) { return cp2 == 0; } int al17(void) { return cp3 == 0; } int al18(void) { return cp5 == 0; }
void wk1(void) { wake_one(&gcp.c); } void wk2(void) { lock(&gmp.m); unlock(&gmp.m); } void wk3(int k) { if (hid1) k = 1; } void wk4(int k) { while (hid1) k = 1; } void wk5(int k) { do { k = 1; } while (hid1); } void wk6(int k) { for (k = hid1; k; k--) ; } void wk7(int k) { for (; k; k = hid1) ; } void wk8(int k) { switch (hid1) { default: k = 1; } } int wk9(int k) { return hid1; } void wk10(int k) { one(hid1); } void wk11(int k) { int z = hid1; } void wk12(int *k COUNT(9)) { k[hid1 & 7] = 1; } void wk13(void) { (void)(hid1); } void wk14(struct g1 *s) { __atomic_fetch_add(&s->n, hid1, 5); } void wk15(struct g1 *s) { lock(&s->m); wait_until(&s->c, &s->m, hid1); unlock(&s->m); } void wk16(int k) { if (k) { } else hid1 = 2; } void wk17(int k) { struct pt3 { int a, b; } q = {.b = hid1}; q = (struct pt3){hid1}; } void wk18(int k) { int a[2] = {k, hid1}; } void wk19(int k) { k = k ? 1 : (k, hid1); } int wk20(int (*f)(int), int k) { return (k ? f : one)(1); } void wk21(struct g1 *s) { lock(&s->m); s->b++; wake_one(&s->c); s->b = 2; unlock(&s->m); s->b = 1; } void wk22(int *a COUNT(2)) { parallel(w2, a, hid1); }
void ar1(struct g1 *s) { if (s->k) ; } void ar2(struct g1 *s) { const struct g1 *q = s; lock(&s->m); if (s->arr) s->arr[0] = 1; unlock(&s->m); } void ar3(struct g2 *s) { struct g1 *q = s->two; q->n = 1; } void ar4(void) { if (gms) ; if (gb) ; } void tk1(struct g1 *s OWNED OPT) { struct g1 *q OWNED OPT = TAKE(s); if (q) { lock(&q->m); q->b = 1; unlock(&q->m); } if (s) { lock(&s->m); unlock(&s->m); } free(q); } void tk2(struct g1 *s OWNED) { lock(&s->m); s->b = 1; unlock(&s->m); free(s); } void ad1(struct g1 *s) { int k = 1, *p = &k; *p = 2; struct g1 *q = s; if (k) { lock(&q->m); q->b = k; unlock(&q->m); } } void dr1(struct g1 *s) { lock(&(&*s)->m); unlock(&s->m); }
struct ow7 { int v; struct ow7 *n OWNED OPT; struct sync1 *s OWNED OPT; }; struct j44 { struct ow7 *t OWNED OPT; struct sync1 *s; }; void k44(struct j44 *j) { } struct ow8 { int v; struct ow8 *n OWNED OPT; }; struct j45 { struct ow8 *t OWNED OPT; struct sync1 *s; }; void k45(struct j45 *j) { } struct j46 { int k; struct ow9 *t OWNED OPT; }; struct ow9 { int v, w; struct { int z; int *lent; } in; struct ow9 *n OWNED OPT; }; void k46(struct j46 *j) { } struct j47 { const struct ow10 *t; }; struct ow10 { int v; struct ow10 *n OWNED OPT; struct j47 *back OWNED OPT; }; void k47(struct j47 *j) { }
RUN(44) RUN(45) RUN(46) RUN(47)
struct s8 { mutex m; struct { int a; int *p; } b1 GUARDED(m); struct { int a, b; int *p; } b2 GUARDED(m); struct { int a; mutex p; } b3 GUARDED(m); struct { int a; int q GUARDED(a); } b4 GUARDED(m); struct { int a; char *t OWNED OPT TEXT; struct tre *u OWNED OPT; } ok GUARDED(m); int *f FROM(m) OWNED OPT GUARDED(m); }; static const struct { int a; struct { int b; const int *p; } in; } cs9 = {1, {2, &con1}}; static const struct { struct { int *o OWNED OPT; } in[2]; } cs10; static int garr2[2] GUARDED(m) = {1}, gcnt COUNT(3); static _Atomic int gat BELOW(3); static _Atomic int galias GUARDED(gm);
int al20(void) { return cs9.a; } int al21(void) { return cs10.in[0].o == 0; } void at2(void) { __atomic_fetch_add(&syn3.a, 1, 5); } void at3(struct s8 *s) { __atomic_fetch_add(&galias, 1, 5); } void at4(void) { __atomic_fetch_add(&ga, 1, 5); __atomic_exchange_n(&syn2.a, 2, 5); __atomic_fetch_add(&gb[hid1 & 1], 1, 5); } void sw1(struct g1 *s, int k) { lock(&s->m); switch (k) { default: k = 1; } } int sw2(struct g1 *s, int k) { lock(&s->m); switch (k) { default: k = 1; } unlock(&s->m); return k; } void wk23(void) { __lock__(); } void wk24(struct g1 *s) { __lock__(&s->m, 1); } void wk25(struct g1 *s) { __wake_one__(&s->c, 1); } void bl1(struct g1 *s) { { { lock(&s->m); } } } void bl2(struct g1 *s, int k) { while (k) { while (k) { lock(&s->m); if (k) { unlock(&s->m); break; } unlock(&s->m); } k--; } } void bl3(struct g1 *s, int k) { switch (k) { case 1: return; lock(&s->m); case 2: k = 1; } } void bl4(struct g1 *s, int k) { return; lock(&s->m); } void bl5(struct g1 *s, int k) { lock(&s->m); return; unlock(&s->m); } void bl6(struct g1 *s, int k) { lock(&s->m); unlock(&s->m); goto on; lock(&s->m); on: k = 1; }
struct np9 { int *x; }; struct ns9 { int *p COUNT(n); int n; }; struct no9 { struct ns9 in; int k; }; static int tw9[2] = {3, 4}; static struct ns9 v1 = {tw9, 2}, v2 = (struct ns9){tw9, 5}; static struct no9 v3 = {{tw9, 2}, 1}, v4 = {(struct ns9){tw9, 5}, 1}; static struct ns9 v5[2] = {{tw9, 2}, (struct ns9){tw9, 5}};
int vv1(void) { return v1.n; } int vv2(void) { return v2.n; } int vv3(void) { return v3.k; } int vv4(void) { return v4.k; } int vv5(void) { return v5[0].n; } void vv6(void) { struct np9 b = {tw9}, a[1] = {b}; } void vv7(void) { struct np9 a[1] = {(struct np9){tw9}}; } void vv8(void) { static const struct np9 a = (const struct np9){tw9}; } void vv9(void) { struct np9 a[1] = {{tw9}}; a[0] = (struct np9){tw9}; } void vv10(void) { struct no9 a[1] = {{(struct ns9){tw9, 2}, 1}}; } void vv11(void) { struct no9 a[1] = {{{tw9, 2}, 1}}; }
void ov1(void) { int *q = (int *){tw9}; } void ov2(void) { struct np9 b = {tw9}; b = (struct np9){(int *){tw9}}; } int ov3(void) { int (*f)(int) = (int (*)(int)){one}; return f(1); } int ov4(void) { return (int){3} + *(int *){tw9}; } int ov5(void) { return ((int (*)(int)){one})(2); } void ov6(void) { struct np9 b; b = (struct np9){&(int){3}}; } int ov7(void) { return ((struct np9){tw9}).x[0]; }
int main(int argc, char **argv) { (void)argv; return argc; }
'''
WORDS = '( ) [ ] { } , ; : . ... -> ? = += - * & && || == < << ! ~ ++ -- 0 1 010 0x1Fu 1.5e+3 \'a\' "s" "\\"" L"x" if else while for do switch case default break continue goto return sizeof struct union enum const static extern typedef int char void unsigned _Atomic _Noreturn volatile restrict x p s v list f __count__ __owned__ __opt__ __from__ __text__ __guarded__ __sum__ __fact__ __attribute__ __asm__ _Static_assert stdin || && | ^ & == != < > <= >= << >> + - * / % += -= <<= >>= -- ! ~ do int struct } ; ; ; { { ( ) 7 \\ @ $ é'.split()
SMALL = '# 1 "/usr/include/x.h" 1 3\ntypedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);\ntypedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }\n# 1 "t.c" 2\n'
def mutate(text, rnd):
    lines = text.split('\n'); own = max((i for i, l in enumerate(lines) if l.startswith('# ') and ' 3' in l and '<' not in l), default=0)
    lo = own if rnd.random() < .97 else 0; cut = '\n'.join(lines[:lo]) if rnd.random() < .03 else SMALL; body = '\n'.join(lines[lo:])
    toks = [m.span() for m in S.TOK.finditer(body) if m.lastgroup != 'ws']
    for _ in range(rnd.choice((1, 1, 2, 3, 6))):
        if len(toks) < 4: break
        i, j = sorted(rnd.sample(range(len(toks)), 2)); (a, b), (c, d) = toks[i], toks[j]; op = rnd.randrange(6)
        body = [body[:a] + body[b:], body[:a] + rnd.choice(WORDS) + body[b:], body[:a] + rnd.choice(WORDS) + ' ' + body[a:], body[:a] + body[c:d] + body[b:c] + body[a:b] + body[d:], body[:b] + ' ' + body[a:b] + body[b:], body[:a] + body[d:] if j - i < 12 else body[:c] + body[a:b] + body[d:]][op]
        toks = [m.span() for m in S.TOK.finditer(body) if m.lastgroup != 'ws']
        if rnd.random() < .01: body = body[:toks[-1][0]] if toks else body
    return cut + '\n' + body
def attack(job):
    exe, seeds, seed, end = job; rnd = random.Random(seed); n = 0; bad = []
    with tempfile.TemporaryDirectory() as d:
        while time.time() < end and not bad:
            ps = []
            for k in range(40): q = Path(d) / f'{k}.i'; q.write_bytes(mutate(Path(rnd.choice(seeds[-len(SAMPLES):] if rnd.random() < .6 else seeds)).read_bytes().decode('latin-1'), rnd).encode('latin-1', 'replace')); ps.append(str(q))
            n += len(ps); bad = [(Path(q).read_bytes(), w) for q, w in many((exe, ps))]
    return n, bad
def build(d):
    exe = str(Path(d) / 'dump.exe'); r = subprocess.run([sys.executable, str(H / 'crust.py'), str(H.parent / 'src' / 'dump.c'), '-o', exe, '-O2', '-w'], capture_output=True, text=True)
    if r.returncode: raise SystemExit(r.stdout[-3000:] + r.stderr[-3000:])
    print('dump.c:', r.stdout.strip().splitlines()[-1]); return exe
def sources():
    import tests as A, tests2 as B, tests3 as C
    g = {}
    for m in (A, B, C):
        for z in vars(m).values():
            if isinstance(z, dict) and z and all(isinstance(k, str) for k in z):
                for n, x in z.items():
                    x = x[0] if isinstance(x, tuple) else x
                    if isinstance(x, str) and 'main' in x: g[f'{m.__name__}_{n}_{len(g)}'] = B.A.HEAD + x
    for q in [*(H / 'programs').glob('*.c'), *(H.parent / 'src').glob('*.c')]: g[q.stem + '_c'] = q
    g['who'] = B.A.HEAD + WHO
    g['write'] = B.A.HEAD + WRITE
    g['who_locks'] = B.A.HEAD + LOCKED
    g |= {f'file{i}': x for i, x in enumerate(FILES)}
    for i, x in enumerate(SAMPLES): g[f'sample{i}'] = x.encode()
    return g
BITS = ['#', '# ', '%:', '??=', 'line', 'line 5', ' 7 "x.h"', 'include_next', 'include_next <a.h>', 'pragma', ' GCC', ' system_header', 'pragma GCC system_header', '\n', '\n', '\n', '\r\n', '\r', ' ', '\t', '\\', '\\\n', '\\ \n', '/*', '*/', '//', '"', "'", '\\"', 'liner', 'define line', 'x', '"/*"', '/* # */', '/', '*', 'é']
def hidden(d, rnd):
    """Files that may say with #line, in some hidden way, that they are something else."""
    out = []
    for k in range(8):
        t = SMALL
        for i in range(120): q = Path(d) / f'h{k}_{i}.h'; q.write_bytes(''.join(rnd.choice(BITS) for _ in range(rnd.randrange(1, 14))).encode()); t += f'# 1 "{str(q)}" 1\n'.replace('\\', '\\\\')
        z = Path(d) / f'hidden{k}.i'; z.write_bytes(t.encode()); out.append(str(z))
    return out
def prepare(job):
    n, src, d = job
    if isinstance(src, bytes): z = Path(d) / f'{n}.i'; z.write_bytes(SMALL.encode() + src); return str(z)
    q = src if isinstance(src, Path) else None; text = q.read_bytes() if q else src.encode()
    k = Path(tempfile.gettempdir()) / 'crust_same_read' / hashlib.sha1(KEY[bool(q)] + n.encode() + text).hexdigest()[:20]; z = k / f'{n}.i'      # the preprocessor is slow: what it said is kept, by content
    if z.exists(): return str(z)
    k.mkdir(parents=True, exist_ok=True)
    if not q: q = k / f'{n}.c'; q.write_bytes(text)
    r = subprocess.run(['gcc', '-E', '-DCRUST_NOTES', *S.PLAIN, *INC, str(q)], capture_output=True)
    if r.returncode: return None
    y = k / f'{os.getpid()}.tmp'; y.write_bytes(r.stdout.replace(b'\r\n', b'\n')); os.replace(y, z); return str(z)
KEY = [str(S.PLAIN).encode() + b''.join(q.read_bytes() for z in w for q in sorted((H.parent / z).glob('*.h'))) for w in (['include'], ['include', 'src'])]
if __name__ == '__main__':
    sec = float(sys.argv[1]) if len(sys.argv) > 1 else 40; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1; t0 = time.time()
    with tempfile.TemporaryDirectory() as d, ProcessPoolExecutor(14) as ex:
        with ThreadPoolExecutor(12) as th: b = th.submit(build, d); ps = [p for p in th.map(prepare, [(n, s, d) for n, s in sources().items()]) if p]; t1 = time.time() - t0; skipped = len(sources()) - len(ps); exe = b.result(); print(f'ready to compare after {t1:.0f} s, built after {time.time() - t0:.0f} s' + (f'; {skipped} programs that GCC cannot read are left out' if skipped else ''))
        ps = hidden(d, random.Random(seed)) + ps
        bad = [x for r in ex.map(many, [(exe, ps[i:i + 10]) for i in range(0, len(ps), 10)]) for x in r]
        print(f'{len(ps) - len(bad)} of {len(ps)} programs read the same, {time.time() - t0:.0f} s')
        for q, w in bad[:8]: print('DIFFERENT', Path(q).name, w)
        if not bad and sec:
            rs = list(ex.map(attack, [(exe, ps, seed * 1000 + k, time.time() + sec) for k in range(14)])); wrong = [b for _, z in rs for b in z]
            print(f'{sum(n for n, _ in rs)} broken programs, {len(wrong)} read differently')
            for k, (src, w) in enumerate(wrong[:6]): Path(tempfile.gettempdir(), f'diff{k}.i').write_bytes(src); print('DIFFERENT', f'diff{k}.i', w)
            bad = wrong
    raise SystemExit(bool(bad))

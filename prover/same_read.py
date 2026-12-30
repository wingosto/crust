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
    out += [f'sum {a} {m} {e} {node(c)} {node(z)}' for (a, m), (e, c, z) in u.sums.items()] + [f'fact {a} {m} {e} {node(c)} -' for a, f in u.facts.items() for m, (e, c) in f.items()]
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
def clean(lines): return [l for l in lines if not l.startswith(SETS)] + sorted(l for l in lines if l.startswith(SETS))
DUMP = dump
def compare(path, c, dump=dump):
    """None, or the first difference"""
    a, b = clean('\n'.join(dump(path)).split('\n')), clean(c.split('\n'))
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
    for flag in [], ['-t'], ['-o']:
        r = subprocess.run([exe, *flag, *[x for p in paths for x in ('-after', str(shared(p)), p)]], capture_output=True, timeout=60)
        c = r.stdout.decode('latin-1').replace('\r\n', '\n').split('\n=====\n'); cs.append(c)
        if r.returncode or len(c) != len(paths) + 1: return [(paths[min(len(c) - 1, len(paths) - 1)], f'the C version stopped: {r.returncode} {r.stderr[-300:]}')]
    for i, q in enumerate(paths):
        for c, f in zip(cs, (dump, types, owned)):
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

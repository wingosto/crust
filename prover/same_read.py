"""Whether src/ (crust in crust) reads C exactly as the Python version does: every test program, and programs broken at random.
    python same_read.py [seconds] [seed]"""
import os, random, subprocess, sys, tempfile, time
os.environ['CRUST_RUN'] = '1'
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H)); INC = ['-I', str(H.parent / 'include')]
import strict2 as S
SETS = ('const ', 'inside ', 'outside ', 'static ', 'hasinit ', 'vec ')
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
def dump(path):
    text = Path(path).read_bytes().decode('latin-1'); out = []; p = out.append; sys.setrecursionlimit(4000)
    u = S.Unit(text)
    for k in u.t: p(f"t {k.k[0]} {k.at} {k.end} {k.line} {int(k.sys)} {k.file} {k.v}")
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
def clean(lines): return [l for l in lines if not l.startswith(SETS)] + sorted(l for l in lines if l.startswith(SETS))
def compare(path, c):
    """None, or the first difference"""
    a, b = clean('\n'.join(dump(path)).split('\n')), clean(c.split('\n'))
    for x, y in zip(a + ['(end)'], b + ['(end)']):
        if x == y: continue
        if x.endswith('REFUSED ?') and y.startswith(x[:-1]): 
            if x == 'REFUSED ?': return None
            continue
        i = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y))); i = max(0, i - 60); return f'Python: {x[i:i + 200]}\n     C: {y[i:i + 200]}'
    return None if len(a) == len(b) else f'{len(a)} lines in Python, {len(b)} in C'
def many(job):
    exe, paths = job
    r = subprocess.run([exe, *paths], capture_output=True, timeout=60)
    c = r.stdout.decode('latin-1').replace('\r\n', '\n').split('\n=====\n'); bad = []
    if r.returncode or len(c) != len(paths) + 1: return [(paths[min(len(c) - 1, len(paths) - 1)], f'the C version stopped: {r.returncode} {r.stderr[-300:]}')]
    for q, x in zip(paths, c):
        d = compare(q, x)
        if d: bad.append((q, d))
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
''']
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
    q = src if isinstance(src, Path) else Path(d) / f'{n}.c'
    if q is not src: q.write_text(src, encoding='utf-8')
    r = subprocess.run(['gcc', '-E', '-DCRUST_NOTES', *S.PLAIN, *INC, str(q)], capture_output=True)
    if r.returncode: return None
    z = Path(d) / f'{n}.i'; z.write_bytes(r.stdout.replace(b'\r\n', b'\n')); return str(z)
if __name__ == '__main__':
    sec = float(sys.argv[1]) if len(sys.argv) > 1 else 40; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1; t0 = time.time()
    with tempfile.TemporaryDirectory() as d, ProcessPoolExecutor(10) as ex:
        exe = build(d)
        with ThreadPoolExecutor(10) as th: ps = [p for p in th.map(prepare, [(n, s, d) for n, s in sources().items()]) if p]
        ps = hidden(d, random.Random(seed)) + ps
        bad = [x for r in ex.map(many, [(exe, ps[i:i + 10]) for i in range(0, len(ps), 10)]) for x in r]
        print(f'{len(ps) - len(bad)} of {len(ps)} programs read the same, {time.time() - t0:.0f} s')
        for q, w in bad[:8]: print('DIFFERENT', Path(q).name, w)
        if not bad and sec:
            rs = list(ex.map(attack, [(exe, ps, seed * 1000 + k, time.time() + sec) for k in range(10)])); wrong = [b for _, z in rs for b in z]
            print(f'{sum(n for n, _ in rs)} broken programs, {len(wrong)} read differently')
            for k, (src, w) in enumerate(wrong[:6]): Path(tempfile.gettempdir(), f'diff{k}.i').write_bytes(src); print('DIFFERENT', f'diff{k}.i', w)
            bad = wrong
    raise SystemExit(bool(bad))

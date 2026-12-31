"""The command itself: several files that have to agree, flags, objects, what it says. python tests4.py [names]"""
import os, subprocess, sys, tempfile, time, tool
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).parent; T0 = time.time()
N = '#include <stdio.h>\n#include <stdlib.h>\n#include "notes.h"\n'; P = '#include <stdio.h>\n#include <stdlib.h>\n#include "parallel.h"\n'
LST = 'struct list { int *v OWNED OPT COUNT(cap); size_t n, cap; };\n'
# name: (files, arguments, what has to be in the answer, what the program says; None: it is not built)
W = {
'two': ({'a.c': N + 'int add(int a, int b); int main(void) { printf("%d\\n", add(2, 3)); return 0; }', 'b.c': 'int add(int a, int b) { return a + b; }'}, 'a.c b.c -o p.exe', ['SAFE'], '5'),
'three': ({'a.c': N + 'int f(int a); int main(void) { printf("%d\\n", f(2)); return 0; }', 'b.c': 'int g(int a); int f(int a) { return g(a) + 1; }', 'sub/c.c': 'int g(int a) { return a * 10; }'}, 'a.c b.c sub/c.c -o p.exe -O2', ['SAFE'], '21'),
'swapped': ({'a.c': N + 'int f(const int *v COUNT(n), int n, int m); int main(void) { int a[2] = {1, 2}; printf("%d", f(a, 2, 9)); return 0; }', 'b.c': N + 'int f(const int *v COUNT(n), int m, int n) { return v[n - 1] + m; }'}, 'a.c b.c -o p.exe', ['declared with other notes'], None),
'renamed': ({'a.c': N + 'int f(const int *v COUNT(size), int size, int); int main(void) { int a[2] = {1, 2}; printf("%d", f(a, 2, 9)); return 0; }', 'b.c': N + 'int f(const int *w COUNT(n), const int n, int m) { return w[n - 1] + m; }'}, 'a.c b.c -o p.exe', ['SAFE'], '11'),
'missing': ({'a.c': N + 'int add(int a, int b); int main(void) { return add(2, 3); }'}, 'a.c -o p.exe', ['a.c: add() has no source here'], None),
'trusted': ({'a.c': N + 'int add(int a, int b) UNSAFE; int main(void) { printf("%d\\n", add(2, 3)); return 0; }', 'b.c': 'int add(int a, int b) { return a + b; }'}, 'a.c b.c -o p.exe', ['trusted: add(), used in a.c: UNSAFE', '1 functions are trusted'], '5'),
'other_notes': ({'a.c': N + 'int sum(int *p COUNT(2)); int main(void) { int a[2] = {1, 2}; return sum(a); }', 'b.c': N + 'int sum(int *p COUNT(20)) { return p[19]; }'}, 'a.c b.c -o p.exe', ['a.c: sum() is declared with other notes than where it is made'], None),
'other_owner': ({'a.c': N + 'void drop(int *p); int main(void) { int k = 1; drop(&k); return 0; }', 'b.c': N + 'void drop(int *p OWNED OPT) { free(p); }'}, 'a.c b.c -o p.exe', ['drop() is declared with other notes'], None),
'other_struct': ({'a.c': N + 'struct s { int a; int b[2]; }; int f(struct s *s); int main(void) { struct s x = {0}; return f(&x); }', 'b.c': N + 'struct s { int a; int b[200]; }; int f(struct s *s) { return s->b[199]; }'}, 'a.c b.c -o p.exe', ['f() has a struct in it that is another one where it is made'], None),
'other_deep': ({'a.c': N + 'struct t { int *p COUNT(3); }; struct s { struct t *t; }; int f(struct s *s); int main(void) { int a[3] = {0}; struct t t = {a}; struct s x = {&t}; return f(&x); }', 'b.c': N + 'struct t { int *p COUNT(4); }; struct s { struct t *t; }; int f(struct s *s) { return s->t->p[3]; }'}, 'a.c b.c -o p.exe', ['another one where it is made'], None),
'same_enum': ({'a.c': N + 'enum { K = 3 }; struct s { int b[K]; }; int f(struct s *s); int main(void) { struct s x = {{1, 2, 3}}; printf("%d\\n", f(&x)); return 0; }', 'b.c': 'struct s { int b[3]; }; int f(struct s *s) { return s->b[2]; }'}, 'a.c b.c -o p.exe', ['SAFE'], '3'),
'global': ({'a.c': N + 'extern int t[]; extern int k; int main(void) { printf("%d\\n", k); return 0; }', 'b.c': 'int k = 7; int t[4];'}, 'a.c b.c -o p.exe', ['SAFE'], '7'),
'global_size': ({'a.c': N + 'extern int t[9]; int main(void) { return t[8]; }', 'b.c': 'int t[4];'}, 'a.c b.c -o p.exe', ['a.c: t is declared in another way than where it is made'], None),
'global_const': ({'a.c': N + 'extern int k; int main(void) { k = 2; return 0; }', 'b.c': 'const int k = 7;'}, 'a.c b.c -o p.exe', ['k is declared in another way'], None),
'global_none': ({'a.c': N + 'extern int k; int main(void) { return k; }'}, 'a.c -o p.exe', ['a.c: k is not made in any file given'], None),
'global_twice': ({'a.c': N + 'int k; int main(void) { return k; }', 'b.c': 'long long k;'}, 'a.c b.c --check', ['b.c: k is declared in another way than in another file'], None),
'global_elsewhere': ({'a.c': N + 'extern int k; int main(void) { return k; }'}, 'a.c --check -lm', ['trusted: k, a global used in a.c: made elsewhere', 'and 1 globals are made in files that were not given'], None),
'touch': ({'a.c': N + LST + 'extern void reset(void); extern struct list g; int main(void) { int *p = g.v; if (!p) return 0; reset(); return *p; }', 'b.c': N + LST + 'struct list g; void reset(void) { free(TAKE(g.v)); g = (struct list){0}; }'}, 'a.c b.c -o p.exe', ['ERROR'], None),
'touch_hidden': ({'a.c': N + LST + 'static struct list g; void reset(void) { free(TAKE(g.v)); g = (struct list){0}; } int far_away(void); int main(void) { g = (struct list){calloc(2, 4), 2, 2}; int *p = g.v; if (!p) return 0; far_away(); return *p; }', 'b.c': 'void reset(void); int far_away(void) { reset(); return 1; }'}, 'a.c b.c -o p.exe', ['ERROR'], None),
'touch_pointer': ({'a.c': N + LST + 'static struct list g; void reset(void) { free(TAKE(g.v)); g = (struct list){0}; } int far_away(void (*f)(void)); int main(void) { g = (struct list){calloc(2, 4), 2, 2}; int *p = g.v; if (!p) return 0; far_away(reset); return *p; }', 'b.c': 'int far_away(void (*f)(void)) { f(); return 1; }'}, 'a.c b.c -o p.exe', ['ERROR'], None),
'race': ({'a.c': P + 'struct jb { int n; }; int count(int k); void work(struct jb *j) { j->n = count(j->n); } int main(void) { struct jb j[4] = {0}; parallel(work, j, 4); return 0; }', 'b.c': 'int all; int count(int k) { all += k; return all; }'}, 'a.c b.c -o p.exe', ['threads run work() -> count(), which'], None),
'threads': ({'a.c': P + 'struct jb { int n; }; int count(int k); void work(struct jb *j) { j->n = count(j->n); } int main(void) { struct jb j[4] = {{1}, {2}, {3}, {4}}; parallel(work, j, 4); printf("%d\\n", j[0].n + j[3].n); return 0; }', 'b.c': 'int count(int k) { return k * 2; }'}, 'a.c b.c -o p.exe', ['SAFE'], '10'),
'void_lent': ({'a.c': N + 'struct ar { int mem[4]; }; void *grab(struct ar *a) FROM(a); int main(void) { struct ar a = {0}; double *d = grab(&a); return *d > 1; }', 'b.c': N + 'struct ar { int mem[4]; }; void *grab(struct ar *a) FROM(a) { return a->mem; }'}, 'a.c b.c -o p.exe', ['ERROR'], None),
'object': ({'a.c': N + 'int f(int k) { return k; }'}, 'a.c -c -o a.o', ['SAFE'], None),
'objects_two': ({'a.c': 'int f(void) { return 1; }', 'b.c': 'int g(void) { return 1; }'}, 'a.c b.c -c -o a.o', ['crust'], None),
'flag': ({'a.c': N + 'int main(void) { return 0; }'}, 'a.c -o p.exe -ffast-math', ['the flag -ffast-math is not allowed'], None),
'flag_linker': ({'a.c': N + 'int main(void) { return 0; }'}, 'a.c -o p.exe -Wl,--wrap=free', ['is not allowed'], None),
'flag_file': ({'a.c': N + 'int main(void) { return 0; }'}, 'a.c -o p.exe @more', ['is not allowed'], None),
'flag_unknown': ({'a.c': N + 'int main(void) { return 0; }'}, 'a.c -o p.exe --help', ['unknown: --help'], None),
'flags_good': ({'a.c': N + 'int main(void) { printf("%s %d\\n", WHO, sub()); return 0; }'.replace('sub()', 'K'), 'inc/k.h': '#define K 4\n'}, ['a.c', '-o', 'p.exe', '-O2', '-g', '-std=c11', '-Wall', '-march=x86-64-v2' if __import__('platform').machine().lower() in ('amd64', 'x86_64') else '-g', '-DWHO="a b"', '-I', 'inc', '-Iinc', '-DK=4'], ['SAFE'], 'a b 4'),
'space': ({"my dir/it's $(a) & b.c": N + 'int main(void) { printf("here\\n"); return 0; }'}, ["my dir/it's $(a) & b.c", '-o', 'my dir/p q.exe'], ['SAFE'], 'here'),
'nothing': ({}, '', ['crust a.c b.c -o program'], None),
'not_there': ({}, 'no.c -o p.exe', ['the C compiler says', 'NOT SAFE'], None),
'syntax': ({'a.c': 'int main(void) { return 0 }'}, 'a.c -o p.exe', ['NOT SAFE'], None),
'undefined': ({'a.c': N + 'int f(void) UNSAFE; int main(void) { return f(); }'}, 'a.c -o p.exe', ['ERROR', 'NOT SAFE'], None),
'where': ({'a.c': N + 'int main(int argc, char **argv) {\n int a[2] = {0};\n return a[argc];\n}'}, 'a.c --check', ['checked when it runs: a.c:6: index out of bounds, or a null pointer [main]', 'SAFE: 0 of 1 accesses need no check, 1 are checked when it runs'], None),
'quote_name': ({'a.c': N + '#line 1 "x\\"y.c"\nint main(int argc, char **argv) { int a[2] = {0}; return a[argc]; }'}, 'a.c --check', ['SAFE'], None),
'unused_header': ({'a.c': N + '#include "h.h"\nint main(void) { return one(1); }', 'h.h': 'static inline int one(int k) { return k - k; } static int bad(int *p) { p--; return *p; }\n'}, 'a.c -o p.exe', ['h.h:1: '], None),
'assert': ({'a.c': '#include <assert.h>\n' + N + 'int half(int k) { assert(k % 2 == 0 && "100% even"); return k / 2; } int main(void) { int *p OWNED = malloc(4); assert(p); *p = 8; printf("%d\\n", half(*p)); free(p); return 0; }'}, 'a.c -o p.exe', ['SAFE'], '4'),
'assert_off': ({'a.c': '#include <assert.h>\n' + N + 'int main(void) { assert(1 == 2); printf("on\\n"); return 0; }'}, 'a.c -o p.exe -DNDEBUG', ['SAFE'], 'on'),
'no_count': ({'a.c': N + 'int last(int *a, int n) { return a[n - 1]; } int main(void) { int a[2] = {1, 2}; return last(a, 2); }'}, 'a.c -o p.exe', ['a is used as an array', 'write COUNT(...) after it'], None),
'no_text': ({'a.c': N + '#include <string.h>\nint size(const char *s) { return (int)strlen(s); } int main(void) { return size("abc"); }'}, 'a.c -o p.exe', ['s is used as text', 'write TEXT after it'], None),
'math_h': ({'a.c': N + '#include <string.h>\n#include <math.h>\n' + 'static const double big = INFINITY; double none = NAN; static double t[2] = {HUGE_VAL, M_PI};\nint main(void) { double z = 0.0, d = z / z; float f = (float)big; double ip; int ex; long double l = NAN;\n printf("%d %d %d %d %d %d\\n", isnan(d), isinf(-big) != 0, isfinite(1.0), signbit(-1.0) != 0, isnan(f), isnan(l));\n double fr = modf(3.25, &ip), m = frexp(8.0, &ex); printf("%.2f %.2f %.2f %d %d\\n", fr, ip, m, ex, fpclassify(0.0) == FP_ZERO);\n printf("%d %.3f %.1f %ld\\n", isinf(t[0]), t[1], (double)sqrtl(16.0L), lround(2.5)); return isnan(none) ? 0 : 1; }\n'}, 'a.c -o p.exe -lm', ['SAFE'], '1 1 1 1 0 1\n0.25 3.00 0.50 4 1\n1 3.142 4.0 3'),
'chain': ({'a.c': N + '#include <string.h>\n#include <math.h>\n' + 'struct s { struct s *n OPT; int *o OWNED OPT; int k; };\nint main(void) { int x = 3; int *p OPT, *q OPT, a, b, c[3]; struct s u = {0}, w = {0}; a = b = 5; p = q = &x; p = q = NULL; u.n = w.n = NULL; u.o = w.o = 0; int i = 2; c[0] = c[1] = c[i] = 0; if (a) a = b = 0; else p = q = 0; for (a = b = 0; a < 3; a++) b += a;\n printf("%d %d %d %d %d\\n", a, b, c[0] + c[1] + c[2], p == q, i); return 0; }\n'}, 'a.c -o p.exe', ['SAFE'], '3 3 0 1 2'),
'windows_words': ({'a.c': N + '#include <string.h>\n#include <math.h>\n' + '#ifndef _WIN32\n#define __cdecl\n#define __stdcall\n#define DLL __attribute__((visibility("default")))\n#else\n#define DLL __declspec(dllexport)\n#endif\n#pragma GCC visibility push(default)\ntypedef struct hooks { int (__cdecl *go)(int k); } hooks;\nDLL int __stdcall twice(int k) { return 2 * k; }\n#pragma GCC visibility pop\nDLL const char *__stdcall nm(void) FROM(0) TEXT { return "nm"; }\nstatic int __cdecl one(int k) { return k + 1; }\nint main(void) { hooks h = {one}; printf("%d %d %s\\n", h.go(3), twice(4), nm()); return 0; }\n'}, 'a.c -o p.exe', ['SAFE'], '4 8 nm'),
'sprintf': ({'a.c': N + '#include <string.h>\n#include <math.h>\n' + 'static const char *ver(void) FROM(0) TEXT { static char v[15]; sprintf(v, "%i.%i.%i", 1, 7, 19); return v; }\nint main(void) { char b[8]; int k = sprintf(b, "%d", 41); sprintf(b + strlen(b), "%s", "abcde"); printf("%d %s %s\\n", k, b, ver()); return 0; }'}, 'a.c -o p.exe', ['SAFE'], '2 41abcde 1.7.19'),
'sprintf_long': ({'a.c': N + 'int main(int argc, char **argv) { char b[4]; sprintf(b, "%d", argc + 999); return 0; }'}, 'a.c -o p.exe', ['SAFE'], 'stopped: the text does not fit'),
'sprintf_null': ({'a.c': N + 'int main(int argc, char **argv) { char *b OWNED = argc > 9 ? malloc(4) : 0; sprintf(b, "%d", argc); free(b); return 0; }'}, 'a.c -o p.exe', ['SAFE'], 'stopped: fewer elements'),
'sprintf_over': ({'a.c': N + 'int main(void) { char b[9] = "abc"; sprintf(b, "x%s", b); return 0; }'}, 'a.c -o p.exe', ['SAFE'], 'stopped: text written over'),
'case_labels': ({'a.c': '#include <stdio.h>\n#include "notes.h"\n#define A (1 << 2)\nenum { B = 1 << 3, C = 64 / 4, D = -5 % 3 }; static const int t[3] = {1 << 4, 100 / 7, \'a\' + 1}; static int g = 1 << 5; static unsigned long long big = 1ull << 40; int sized[1 << 3]; struct bits { unsigned a : 1 << 1; };\n_Static_assert(A == 4, "x");\nstatic int f(int k) { switch (k) { case A: return 1; case B: return 2; case 64 / 4: return 3; case -1: return 4; case (int)\'x\' - 1: return 5; case sizeof(int) * 5: return 6; case ~7 & 32: return 7; default: return 0; } }\nint main(void) { static int s = 3 << 2; int loc[1 << 2] = {0}; printf("%d %d %d %d %d %d %d %d\\n", f(4), f(8), f(16), f(-1), f(\'w\'), f(20), f(32), f(99)); printf("%d %d %d %d %llu %zu %d\\n", t[0], t[1], g, s, big, sizeof sized / sizeof sized[0], loc[3]); return 0; }\n'}, 'a.c -o p.exe', ['SAFE'], '1 2 3 4 5 6 7 0\n16 14 32 12 1099511627776 8 0'),
'static_assert': ({'a.c': '#include <assert.h>\n#include "notes.h"\n_Static_assert(sizeof(int) == 4, "int"); static_assert(1 + 1 == 2, "two");\nint main(void) { int a[2] = {0}; static_assert(sizeof a == 8, "a"); if (a[0]) { _Static_assert(1, "x"); } else a[1] = 3; return a[1] - 3; }\n'}, 'a.c -o p.exe', ['SAFE'], ''),
'static_assert_wrong': ({'a.c': '#include <assert.h>\n#include "notes.h"\n_Static_assert(sizeof(int) == 4, "int"); static_assert(1 + 1 == 2, "two");\nint main(void) { int a[2] = {0}; static_assert(sizeof a == 9, "a"); if (a[0]) { _Static_assert(1, "x"); } else a[1] = 3; return a[1] - 3; }\n'}, 'a.c -o p.exe', ['static assertion failed', 'NOT SAFE'], None),
'macros': ({'a.c': N + '#define fail_1() ((void)0)\nint main(int argc, char **argv) { int a[2] = {0}; return a[argc + 5]; }'}, 'a.c -o p.exe', ['1 are checked'], ''),
}
MEASURED = (Path(__file__).parent / 'samples' / 'measured.c').read_text(encoding='utf-8')      # text whose length was just taken: 0 is right, each other number has no zero somewhere, or is null
W |= {f'measured_{i}': ({'a.c': MEASURED}, f'a.c -o p.exe -DWHICH={i}', ['SAFE'], 'stopped: text without a zero' if i else '10 5 1 2 2 4 world') for i in range(13)}
def run(job):
    n, (files, args, want, says) = job; args = args.split() if isinstance(args, str) else args
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for q, s in files.items(): z = Path(d) / q; z.parent.mkdir(parents=True, exist_ok=True); z.write_text(s, encoding='utf-8')
        r = subprocess.run([tool.EXE, *args], cwd=d, capture_output=True, text=True, encoding='utf-8', errors='replace'); o = r.stdout
        out = args[args.index('-o') + 1] if '-o' in args else None; made = bool(out) and (Path(d) / out).exists()
        ok = all(w in o for w in want) and not r.stderr.strip() and made == ('SAFE:' in o and out is not None and 'NOT SAFE' not in o) and r.returncode == (0 if 'SAFE:' in o and 'NOT SAFE' not in o else 1 if 'NOT SAFE' in o else 2)
        ok = ok and (made or says is None)      # 'NOT SAFE' has SAFE in it too
        if ok and says is not None:
            q = subprocess.run([str(Path(d) / out)], capture_output=True, text=True); ok = says.startswith('stopped: ') and q.returncode != 0 and q.stderr.startswith('stopped: ') and says[9:] in q.stderr or q.stdout.strip().replace('\r', '') == says and (q.returncode == 0 or n == 'macros' and q.stderr.startswith('stopped: ')); o += q.stdout + q.stderr
        return ok, n, o + r.stderr
if __name__ == '__main__':
    tool.ready()
    J = [(n, x) for n, x in W.items() if not sys.argv[1:] or n in sys.argv[1:]]
    with ThreadPoolExecutor(6) as ex: X = list(ex.map(run, J))
    for ok, n, o in X:
        if not ok or sys.argv[1:]: print('ok   ' if ok else 'WRONG', n, '|', o.strip()[:600])
    print(sum(x[0] for x in X), 'of', len(X), f'right, {time.time() - T0:.0f} s'); raise SystemExit(any(not x[0] for x in X))

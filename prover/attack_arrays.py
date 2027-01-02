"""Random programs with arrays whose size is a variable, int v[n], and pointers to such arrays, while the variable changes in any order.
The stack has no pages that may not be touched, so the program itself remembers the real sizes and says HOLE when an access went past them.
    python attack_arrays.py [seconds] [seed]"""
import random, attack_pairs
CASES = 8
HEAD = '''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"
struct s { int k; };
static int g = 3;
static void past(long long i, size_t n) { if (i < 0 || (size_t)i >= n) fprintf(stderr, "HOLE index %lld of %d", i, (int)n); }
static void most(size_t want, size_t n) { if (want > n) fprintf(stderr, "HOLE %d of %d", (int)want, (int)n); }
static int up(int *n) { *n = *n + 7; g = 90; return *n; }
static int sum(const int *v COUNT(n), int n) { int s = 0; for (int i = 0; i < n; i++) s += v[i]; return s; }
static void fill(int *v COUNT(n), int n, int x) { for (int i = 0; i < n; i++) v[i] = x; }
'''
class P:
    def __init__(p, r): p.r = r; p.k = 0; p.arrays = []      # name, how many sizes, the names of the real sizes
    def num(p): return p.r.choice(['0', '1', '2', '3', '5', '9', 'x', 'n', 'm', 'n - 1', 'm - 1', 'n + 1', 'g', 'n * 2', '-1', 'x + m', '40'])
    def size(p): return p.r.choice([p.num().replace('-1', 'x - 2'), 'n', 'm', 'n', 'n + 1', 'x + 1', '(int)sizeof(int) + x', 'n++', 'up(&n)', 'n = m + 2', 'g'])
    def make(p):
        r = p.r; p.k += 1; a = f'a{p.k}'; dims = r.choice([1, 1, 1, 2, 2, 3]); ptr = r.random() < .3; S = []; pre = ''
        for i in range(dims): S.append((f'{a}s{i}', r.choice([p.size(), p.size(), p.size(), '3']) if i or not ptr else r.choice(['1', '2', 'n'])))
        # the program works the size out by itself, in variables that change with it: only what is pure can be said twice
        S = [(n, e if not ('++' in e or 'up(' in e or ' = ' in e) else r.choice(['n', 'm'])) for n, e in S]
        for n, e in S: pre += f'const long long {n} = {e}; '
        if ptr:
            if dims == 1: S.append((f'{a}s1', 'm')); pre += f'const long long {a}s1 = m; '; dims = 2
            inner = ''.join(f'[{e}]' for _, e in S[1:]); q = f'int (*{a}){inner} = {r.choice(["malloc", "calloc"])}'
            q += f'({S[0][1]}, sizeof *{a});' if 'calloc' in q else f'(({S[0][1]}) * sizeof *{a});'
            pre += q + f' if (!{a}) return;'
        else: pre += f'int {a}' + ''.join(f'[{e}]' for _, e in S) + ';'
        p.arrays.append((a, dims, ptr)); return pre
    def use(p):
        r = p.r
        if not p.arrays: return p.make()
        a, dims, ptr = r.choice(p.arrays); I = [r.choice([p.num(), '0', '1', f'{r.choice("nm")} - 1']) for _ in range(dims)]; at = a + ''.join(f'[{i}]' for i in I); seen = ' '.join(f'past({i}, (size_t){a}s{k});' for k, i in enumerate(I))
        row = a + ''.join(f'[{i}]' for i in I[:-1]); last = f'{a}s{dims - 1}'; w = p.num(); k = r.randrange(10)
        if k < 3: return f'{at} = {r.choice("123")}; {seen}'
        if k < 5: return f'{{ const int t = {at} & 1; {seen} x += t; }}'
        if k == 5: return f'{{ const int t = sum({row}, {w}) & 1; if ({w} > 0) most((size_t)({w}), (size_t){last}); x += t; }}'
        if k == 6: return f'fill({row}, {w}, 1); if ({w} > 0) most((size_t)({w}), (size_t){last});'
        if k == 7: return f'memset({row}, 0, (size_t)({w}) * sizeof(int)); most((size_t)({w}), (size_t){last});'
        if k == 8 and r.random() < .4: i = r.choice(['n', 'm', '9']); return f'for (int i = 0; i < {i}; i++) {{ const int size = {r.choice(["n", "m", "i + 1", "m - i"])}; if (size < 1) break; int b[size]; {r.choice(["", "n = 2;", "m = 90;"])} b[i] = 1; past(i, (size_t)size); x += b[i]; }}'
        if k == 8 and r.random() < .4: i = r.choice(['w', 'w + 1', 'w + 2', 'm']); return f'{{ int w = {r.choice(["n", "m", "7", "x + 3"])}; if (w > 0 && w < 60) {{ {r.choice(["", "const "])}int w0 = w; int b[{r.choice(["w--", "--w", "w -= 1"])}]; for (int i = 0; i < {i}; i++) {{ b[i] = i; past(i, sizeof b / sizeof(int)); past(i, (size_t)w0); x += b[i]; }} }} }}'      # the size must be worked out once
        if k == 8: i = r.choice(['n', 'm', 'x + 3', 'g']); return f'for (int i = 0; i < {i}; i++) {{ {row}[i] = i; past(i, (size_t){last}); }}'
        return f'memset({a}, 0, sizeof {a if not ptr else "*" + a});'
    def change(p): return p.r.choice(['n = 90;', 'm = 90;', 'n = m;', 'n++;', 'm--;', 'n = x;', 'up(&n);', 'g = 60;', 'n = n * 3;', 'm = 1;', 'x = 2;', 'n = 4; m = 5;', 'n = -2;'])
    def line(p, deep=0):
        r = p.r; k = r.randrange(12)
        if k < 3: return p.make()
        if k < 7: return p.use()
        if k < 10: return p.change()
        if deep: return p.use()
        was = list(p.arrays); body = '\n    '.join(p.line(1) for _ in range(r.randrange(1, 4))); p.arrays = was
        return r.choice(['if (x < 5) {{ {} }}', 'for (int j = 0; j < 3; j++) {{ {} }}', '{{ {} }}', 'while (n < 6) {{ {} n = n + 1; }}']).format(body)
def program(seed):
    r = random.Random(seed); out = HEAD
    for i in range(CASES):
        p = P(r); x = [p.make()] + [p.line() for _ in range(r.randrange(2, 7))] + [p.use()]
        out += f'static void f{i}(int n, int m, int x) {{ ' + '\n    '.join(x) + ' ' + ' '.join(f'free({a});' for a, _, q in p.arrays if q) + ' printf("%d", x); }\n'
    return out + 'int main(int argc, char **argv) { (void)argv; int v0 = argc % 3;\n    '
def split(src):
    a = src.index('static void f0('); b = src.index('int main(')
    return [src[:a] + 'static void f' + f + src[b:] + f'f{i}(v0 + 2, 4, v0); puts("end"); return 0; }}\n' for i, f in enumerate(src[a:b].split('static void f')[1:])]
if __name__ == '__main__': attack_pairs.main('attack_arrays')

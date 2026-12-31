"""Random programs with lists of rows, int *COUNT(w) *v COUNT(n), that change the rows, the list and both lengths in any order.
Every allocation ends at a page that may not be touched, and look() touches all that the two COUNTs say.
    python attack_rows.py [seconds] [seed]"""
import random, attack_pairs
CASES = 10
def head(r):
    n, w = r.choice(['int', 'size_t', 'short', 'unsigned']), r.choice(['int', 'size_t', 'int', 'unsigned char', 'short']); one = r.random() < .3
    many = 'w' if one else r.choice(['n', 'n', 'n', 'n + 1', '4'])
    return f'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"
struct s {{ int *OWNED{r.choice([' OPT'] * 9 + [''])} COUNT(w) *v OWNED OPT COUNT({many}); {w} w; {n} n; int k; struct s *next OPT; }};
static int sum;
static void look(const struct s *s) {{ for (long long i = 0; i < (long long)({many.replace('w', 's->w').replace('n', 's->n')}) && i < 3000; i++) for (long long j = 0; j < (long long)s->w && j < 3000; j++) if (s->v && s->v[i]) sum += s->v[i][j]; }}
static void rows(int *OWNED OPT COUNT(m) const *a COUNT(c), int c, int m) {{ for (int i = 0; i < c && i < 3000; i++) for (int j = 0; j < m && j < 3000; j++) if (a[i]) sum += a[i][j]; }}
static void fill(int *OWNED OPT COUNT(m) *a COUNT(c), int c, int m) {{ for (int i = 0; i < c && i < 100; i++) {{ free(TAKE(a[i])); a[i] = calloc(m, sizeof(int)); }} }}
static int *OWNED OPT COUNT(m) *make(int c, int m) OWNED OPT COUNT(c) {{ int *OWNED OPT COUNT(m) *a OWNED = calloc(c, sizeof *a); if (!a) return NULL; fill(a, c, m); return a; }}
static int change(struct s *s, int x) {{ s->w = {r.choice(['0', '1', 's->w / 2', '9'])}; look(s); return x + 1; }}
static int swap(struct s *s, int x) {{ if (s->v && {many.replace('w', 's->w').replace('n', 's->n')} > 0) {{ free(TAKE(s->v[0])); s->v[0] = calloc({r.choice(['s->w', '1', 's->w + 1'])}, sizeof(int)); }} return x; }}
'''
def num(r): return r.choice(['0', '1', '2', '3', '5', '8', '40', 'x', 'x + 1', 's->n', 's->w', 's->w * 2', 's->n + 1', 's->w - 1', 's->k', '-1', '260'])
def row(r):
    n = r.choice([num(r), 's->w', 's->w', 's->w + 1', '9'])
    return r.choice([f'malloc(({n}) * sizeof(int))', f'calloc({n}, sizeof(int))', f'realloc(TAKE(s->v[{num(r)}]), ({n}) * sizeof(int))', 'NULL', f'TAKE(s->v[{num(r)}])', 'calloc(9, sizeof(int))'])
def whole(r):
    n = r.choice([num(r), 's->n', 's->n', '4'])
    return r.choice([f'malloc(({n}) * sizeof *s->v)', f'calloc({n}, sizeof *s->v)', f'realloc(s->v, ({n}) * sizeof *s->v)', f'realloc(TAKE(s->v), ({n}) * sizeof *s->v)', 'NULL', 'calloc(9, sizeof *s->v)', f'make({r.choice(["4", "x", "9"])}, {r.choice(["2", "x", "9"])})', 'make(s->n, s->w)', 'TAKE(s->next->v)'])
def line(r, deep=0):
    f = r.choice(['n', 'w', 'w', 'w']); k = r.randrange(24)
    if k < 3: return f's->v = {whole(r)};'
    if k < 7: return f'if (s->v) s->v[{num(r)}] = {row(r)};'
    if k < 11: return f's->{f} = {num(r)};'
    if k == 11: return r.choice([f's->{f}++;', f's->{f}--;', f's->{f} *= 2;', f's->{f} += x;', f's->{f} -= 1;', f's->{f} /= 2;', 's->n = s->w = 3;', 's->w = (s->w = 90, 3);'])
    if k < 14 and not deep: return r.choice(['if (!s->v) return;', f'if (x) {{ {line(r, 1)} {line(r, 1)} }}', f'for (int i = 0; i < 3; i++) {{ {line(r, 1)} {line(r, 1)} }}', f'if (s->w > {num(r)}) {{ look(s); return; }}', f'while (s->w > 2) {{ {line(r, 1)} s->w = s->w - 1; }}'])
    if k < 17: return r.choice(['look(s);', 'x = change(s, x);', 'x = swap(s, x);', 's->w = change(s, x);', 's->w = swap(s, x);', f'if (s->v) rows(s->v, s->n, {r.choice(["s->w", "s->w", num(r)])});', f'if (s->v) fill(s->v, s->n, {r.choice(["s->w", "s->w", num(r)])});', f'if (s->v) rows(s->v, {num(r)}, s->w);'])
    if k < 19: a, b = num(r), num(r); return f'if (s->v && s->v[{a}]) s->v[{a}][{b}] = 1;'
    if k == 19: return r.choice(['if (s->v) for (int i = 0; i < s->n; i++) free(TAKE(s->v[i]));', 'free(TAKE(s->v));', f'free(TAKE(s->v)); s->w = {num(r)};', '{ struct s *t = s; t->w = 2; }', 's->next = s; s->next->w = 7;', 'if (s->next) { s->next->v = calloc(4, sizeof *s->v); s->next->w = 9; }'])
    if k == 20: a = r.choice(['x', '3', '9']); return f'{{ const int c = {r.choice(["4", "x"])}, m = {a}; int *OWNED OPT COUNT(m) *a OWNED = {r.choice(["make(c, m)", "calloc(c, sizeof *a)", "TAKE(s->v)", "malloc(c * sizeof *a)", "make(c, 2)"])}; {r.choice(["if (a && c > 1) a[1] = calloc(m, 4);", "if (a) rows(a, c, m);", ""])} {r.choice(["s->v = a; s->n = c;", "s->n = c; s->v = a;", "s->w = m; s->v = a;", "free(a);", "*s = (struct s){.v = a, .w = m, .n = c};", "*s = (struct s){.v = a, .w = 9, .n = 1};"])} }}'
    if k == 21: a, b = num(r), num(r); return f'if (s->v) {{ int *p = s->v[{a}]; {r.choice(["", "s->w = 1;", "x = swap(s, x);", "s->v[0] = calloc(s->w, 4);"])} if (p) p[{b}] = 2; }}'
    if k == 22: return f'*s = (struct s){{.v = {r.choice(["TAKE(s->v)", "NULL", "calloc(4, sizeof *s->v)"])}, .w = {num(r)}, .n = {num(r)}}};'
    return 'if (s->v) for (int i = 0; i < s->n; i++) for (int j = 0; j < s->w; j++) if (s->v[i]) s->v[i][j] = i + j;'
OPEN = 'int main(int argc, char **argv) { (void)argv; int v0 = argc % 3; struct s z = {make(2, 3), 3, 2, 3, NULL};\n    '
CLOSE = ' look(&z); puts(""); return 0; }\n'
def program(seed):
    r = random.Random(seed); out = head(r)
    for i in range(CASES):
        x = [line(r) for _ in range(r.randrange(2, 7))]
        if r.random() < .5: x[r.randrange(len(x)):0] = r.choice([['s->v = calloc(4, sizeof *s->v);', 's->w = 5;', 's->n = 4;', 'if (s->v) s->v[1] = calloc(5, sizeof(int));'], ['if (s->v) for (int i = 0; i < s->n; i++) free(TAKE(s->v[i]));', f's->w = {num(r)};'], ['free(TAKE(s->v)); s->n = 0;', f's->w = {num(r)};']])
        out += f'static void f{i}(struct s *s, int x) {{ ' + '\n    '.join(x) + '\n    look(s); printf("%d", x); }\n'
    return out + OPEN
def split(src):
    a = src.index('static void f0('); b = src.index('int main(')
    return [src[:a] + 'static void f' + f + OPEN + f'f{i}(&z, v0);' + CLOSE for i, f in enumerate(src[a:b].split('static void f')[1:])]
if __name__ == '__main__': attack_pairs.main('attack_rows')

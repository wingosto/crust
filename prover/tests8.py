"""Members of a struct that go together and change one after the other: programs that must work as in plain C, and programs that must be refused or stopped.
    python tests8.py [names]"""
import sys, tests5
H = tests5.H
L = 'struct list { int *v OWNED OPT COUNT(cap); size_t n ATMOST(cap), cap; };\n'
T = 'struct two { int *a OWNED OPT COUNT(n); char *b OWNED OPT COUNT(n + 1); int n; };\n'
V = 'struct view { const int *p COUNT(n); size_t n; };\n'
M = lambda b, g='': H + g + 'int main(int argc, char **argv) { (void)argc; (void)argv; ' + b + ' return 0; }\n'
NEW = 'struct list l = {calloc(4, sizeof(int)), 2, 4}; if (!l.v) return 1; '
G = {
'pointer_first': M('struct list l = {0}; if (!init(&l, 5)) return 1; l.v[4] = 7; printf("%d %zu", l.v[4], l.cap); free(l.v);', L + 'static int init(struct list *l, size_t n) { l->v = malloc(n * sizeof *l->v); if (!l->v) return 0; l->n = 0; l->cap = n; return 1; }\n'),
'length_first': M('struct list l = {0}; l.cap = 5; l.v = malloc(l.cap * sizeof *l.v); if (!l.v) return 1; l.v[4] = 7; printf("%d", l.v[4]); free(l.v);', L),
'grow': M('struct list l = {0}; for (int i = 0; i < 20; i++) push(&l, i); for (size_t i = 0; i < l.n; i++) printf("%d ", l.v[i]); free(l.v);', L + 'static void push(struct list *l, int x) { if (l->n == l->cap) { l->cap = l->cap ? l->cap * 2 : 1; l->v = realloc(l->v, l->cap * sizeof *l->v); if (!l->v) { fprintf(stderr, "full"); exit(1); } } l->v[l->n++] = x; }\n'),
'by_way_of': M(NEW + 'int *p OWNED OPT = realloc(l.v, 9 * sizeof *p); if (!p) return 1; l.v = p; l.cap = 9; l.v[8] = 1; printf("%d", l.v[8]); free(l.v);', L),
'end': M(NEW + 'free(l.v); l.v = NULL; l.n = 0; l.cap = 0; printf("%zu", l.cap); free(l.v);', L),
'null_alone': M(NEW + 'free(l.v); l.v = NULL; printf("%zu", l.cap);', L),
'shrink': M(NEW + 'l.n = 1; l.cap = 2; l.cap--; printf("%zu", l.cap); free(l.v);', L),
'shrink_if': M(NEW + 'if (l.cap > 3) l.cap = 3; else l.cap = 2; printf("%zu", l.cap); free(l.v);', L),
'same_size': M(NEW + 'free(l.v); l.v = calloc(4, sizeof(int)); if (l.v) printf("%d", l.v[3]); free(l.v);', L),
'two': M('struct two t = {0}; t.a = calloc(3, sizeof(int)); t.b = calloc(4, 1); t.n = 3; if (!t.a || !t.b) return 1; printf("%d %d", t.a[2], t.b[3]); free(t.a); free(t.b);', T),
'two_ifs': M('struct two t = {0}; if (make(&t, 3)) printf("%d %d", t.a[2], t.b[3]); free(t.a); free(t.b);', T + 'static int make(struct two *t, int n) { t->n = n; t->a = calloc((size_t)n, sizeof *t->a); if (!t->a) return 0; t->b = calloc((size_t)n + 1, 1); if (!t->b) { return 0; } return 1; }\n'),
'borrowed': M('int a[3] = {1, 2, 3}, b[2] = {4, 5}; struct view v = {a, 3}; v.p = b; v.n = 2; printf("%d", v.p[1]); v.n = 3; v.p = a; printf("%d", v.p[2]);', V),
'in_an_array': M('struct view v[2] = {0}; int a[3] = {1, 2, 3}; for (int i = 0; i < 2; i++) { v[i].p = a; v[i].n = 3; } printf("%d", v[1].p[2]);', 'struct view { const int *p OPT COUNT(n); size_t n; };\n'),
'from_a_call': M('struct list l = {0}; l.cap = five(); l.v = calloc(l.cap, sizeof *l.v); if (l.v) printf("%d", l.v[4]); free(l.v);', L + 'static size_t five(void) { return 5; }\n'),
'made_by': M('struct list l = {0}; l.v = make(5); l.cap = 5; if (l.v) printf("%d", l.v[4]); free(l.v);', L + 'static int *make(size_t n) OWNED OPT COUNT(n) { return calloc(n, sizeof(int)); }\n'),
'twice': M(NEW + 'l.cap = 1; l.n = 0; l.v = realloc(l.v, sizeof *l.v); if (!l.v) return 1; l.cap = 1; l.v = realloc(l.v, 6 * sizeof *l.v); l.cap = 6; if (l.v) { l.v[5] = 3; printf("%d", l.v[5]); } free(l.v);', L),
'leaves_loop': M('struct list l = {0}; for (int i = 1; i < 4; i++) { free(l.v); l.v = malloc((size_t)i * sizeof *l.v); if (!l.v) break; l.cap = (size_t)i; l.v[i - 1] = i; } if (l.v) printf("%d", l.v[2]); free(l.v);', L),
'limit_first': M(NEW + 'l.n = 6; l.cap = 6; l.v = realloc(l.v, 6 * sizeof *l.v); if (l.v) { l.v[5] = 2; printf("%d", l.v[l.n - 1]); } free(l.v);', L),
}
B = {
'grows': (M(NEW + 'l.cap = 5; free(l.v);', L), 'fewer elements'),
'grows_step': (M(NEW + 'l.cap++; free(l.v);', L), 'fewer elements'),
'too_few': (M('struct list l = {0}; l.v = malloc(3 * sizeof *l.v); l.cap = 4; free(l.v);', L), 'fewer elements'),
'too_few_first': (M('struct list l = {0}; l.cap = 4; l.v = malloc(3 * sizeof *l.v); free(l.v);', L), 'fewer elements'),
'smaller_block': (M(NEW + 'free(l.v); l.v = malloc(2 * sizeof *l.v); puts("x"); l.cap = 2; free(l.v);', L), 'fewer elements'),
'apart': (M('struct list l = {0}; l.v = malloc(3 * sizeof *l.v); puts("x"); l.cap = 3; free(l.v);', L), 'fewer elements'),
'seen_between': (M('struct list l = {0}; l.cap = 3; l.cap = count(&l); l.v = calloc(2, sizeof *l.v); free(l.v);', L + 'static size_t count(const struct list *l) { return l->cap; }\n'), 'fewer elements'),
'hidden_look': (M(NEW + 'l.n = (l.cap = 90, look(&l)); free(l.v);', L + 'static size_t look(const struct list *l) { return l->v ? (size_t)l->v[l->cap - 1] : 0; }\n'), 'can only change together'),
'nested': (M(NEW + 'size_t k = l.cap++; printf("%zu", k); free(l.v);', L), 'can only change together'),
'negative': (M('struct two t = {calloc(3, sizeof(int)), NULL, 3}; t.n = -1; free(t.a);', T), 'fewer elements'),
'null_no_opt': (M('int a[2] = {1, 2}; struct view v = {a, 2}; v.p = NULL; printf("%d", v.p[0]);', V), 'fewer elements'),
'one_of_two': (M('struct two t = {0}; t.a = calloc(3, sizeof(int)); t.b = calloc(3, 1); t.n = 3; free(t.a); free(t.b);', T), 'fewer elements'),
'leaves_wrong': (M(NEW + 'f(&l, 1); if (l.v) printf("%d", l.v[8]); free(l.v);', L + 'static void f(struct list *l, int k) { l->cap = 9; if (k) return; l->v = realloc(l->v, 9 * sizeof *l->v); }\n'), 'fewer elements'),
'limit': (M('struct lim l = {8, 8}; l.cap = 2; printf("%zu", l.n);', 'struct lim { size_t cap, n ATMOST(cap); };\n'), 'more than ATMOST'),
'limit_over': (M(NEW + 'l.n = 5; free(l.v);', L), ''),
'other_one': (M('struct list a = {calloc(4, sizeof(int)), 0, 4}, b = {0}; b.cap = 4; a.v = realloc(a.v, 4 * sizeof(int)); free(a.v); free(b.v); b.v = NULL; if (b.v) puts("x"); b.cap = 1; b.v = calloc(1, 1);', L), 'fewer elements'),
'stale': (M(NEW + 'int *p = l.v; free(l.v); l.v = calloc(4, sizeof(int)); l.cap = 4; if (l.v) printf("%d", p[0]); free(l.v);', L), 'is used'),
'in_union': (M('int a[2] = {1, 2}; struct s s = {.k = 1, .n = 2, .u = {.p = a}}; s.n = argc + 5; printf("%d", s.u.p[4]);', 'struct s { int k, n; union { int *p COUNT(n) WHEN(k == 1); int x WHEN(k == 2); } u; };\n'), 'is the length of u'),
'in_a_struct': (M('int a[2] = {1, 2}; struct s s = {{2}, a}; s.i.n = 7; printf("%d", s.p[4]);', 'struct in { size_t n; };\nstruct s { struct in i; int *p COUNT(i.n); };\n'), 'plain numbers of that same struct'),
'in_a_list': (M('int a[2] = {1, 2}; struct s s = {{2, 2}, a}; s.n[1] = 7; printf("%d", s.p[4]);', 'struct s { size_t n[2]; int *p COUNT(n[1]); };\n'), 'plain numbers of that same struct'),
'tag_in_a_struct': (M('struct s s = {{1}, {.x = 5}}; s.i.k = 2; printf("%d", *s.u.p);', 'struct in { int k; };\nstruct s { struct in i; union { long long x WHEN(i.k == 1); int *p WHEN(i.k == 2); } u; };\n'), 'plain numbers of that same struct'),
}
if __name__ == '__main__':
    raise SystemExit(tests5.main(G, B, sys.argv[1:], 0))

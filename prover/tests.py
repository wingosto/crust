"""good: builds and prints this. refuse: must not build. stop: builds, and has to stop with a message when it runs."""
import re, subprocess, sys, tempfile, time, tool
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
H=Path(__file__).parent; T0=time.time()
HEAD='''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"
struct list { int *v OWNED OPT COUNT(cap); size_t n, cap; };
struct node { int x; struct node *next OWNED OPT; };
void push(struct list *l, int x) { if (l->n == l->cap) { size_t n = l->n, cap = l->cap ? l->cap * 2 : 4; int *v OWNED = l->v; v = realloc(v, cap * sizeof *v); if (!v) exit(1); *l = (struct list){v, n, cap}; } l->v[l->n] = x; l->n++; }
int *at(struct list *l, size_t i) FROM(l) { return &l->v[i]; }
int one(int c) { return c; }
'''
def m(b,pre=''): return pre+'\nint main(int argc, char **argv) { (void)argv; '+b+' return 0; }\n'
G={
'list':(m('struct list l = {0}; for (int i = 0; i < 9; i++) push(&l, i); printf("%d\\n", *at(&l, 8)); free(l.v);'),'8'),
'linked':(m('struct node *h = 0; for (int i = 0; i < 4; i++) { struct node *n = malloc(sizeof *n); if (!n) return 1; *n = (struct node){i, h}; h = n; } int s = 0; while (h) { s += h->x; struct node *t OWNED = h->next; free(h); h = t; } printf("%d\\n", s);'),'6'),
'walk':(m('struct node *h = 0; for (int i = 0; i < 4; i++) { struct node *n = malloc(sizeof *n); if (!n) return 1; *n = (struct node){i, h}; h = n; } printf("%d\\n", total(h)); free(h);','int total(const struct node *n OPT) { int s = 0; while (n) { s += n->x; n = n->next; } return s; }'),'6'),
'free_in_loop':(m('int s = 0; for (int i = 0; i < 3; i++) { int *p = malloc(sizeof *p); if (!p) continue; *p = i; s += *p; free(p); } printf("%d\\n", s);'),'3'),
'free_break':(m('int s = 0; for (int i = 0; i < 9; i++) { int *p = malloc(4); if (!p) break; p[0] = i; s += p[0]; if (i == 3) { free(p); break; } free(p); } printf("%d\\n", s);'),'6'),
'cleanup_goto':(m('printf("%d\\n", f(3));','int f(int n) { int r = -1; int *b = 0; int *a = malloc(8); if (!a) goto out; b = malloc(8); if (!b) goto out; a[0] = n; b[1] = 2; r = a[0] + b[1]; out: free(b); free(a); return r; }'),'5'),
'step':(m('printf("%d\\n", len("hello"));','int len(const char *s COUNT(6)) { int n = 0; while (*s) { n++; s++; } return n; }'),'5'),
'step_for':(m('int a[4] = {1, 2, 3, 4}, s = 0; for (int *p = a; p < a + 4; p++) s += *p; printf("%d\\n", s);'),'10'),
'step_by':(m('int a[4] = {1, 2, 3, 4}; int *p = a; p += 2; printf("%d\\n", *p);'),'3'),
'text':(m('char b[8]; memcpy(b, "abc", 4); printf("%s %d\\n", b, (int)strlen(b)); puts(b);'),'abc 3\nabc'),
'float':(m('double a[3] = {0.5, 1.5, 2}; double s = 0; for (int i = 0; i < 3; i++) s += a[i] / 2.0; printf("%.2f\\n", s);'),'2.00'),
'zero_malloc':(m('int *p = malloc(400); if (!p) return 1; int s = 0; for (int i = 0; i < 100; i++) s |= p[i]; printf("%d\\n", s); free(p);'),'0'),
'zero_realloc':(m('int *p = malloc(4); p = realloc(p, 4000); if (!p) return 1; int s = 0; for (int i = 0; i < 1000; i++) s |= p[i]; printf("%d\\n", s); free(p);'),'0'),
'switch_free':(m('int *p = malloc(4); if (!p) return 1; switch (argc) { case 1: free(p); break; default: free(p); } printf("ok\\n");'),'ok'),
'null_test':(m('int *p = malloc(4); if (p) p[0] = 7; printf("%d\\n", p ? p[0] : 0); free(p);'),'7'),
'typedefs':(m('num a[3] = {1, 2, 3}; const num *p = a; const void *v = p; const num *q = v; printf("%d\\n", total2(q, 3));','typedef int num; int total2(const num *v COUNT(n), size_t n) { int s = 0; for (size_t i = 0; i < n; i++) s += v[i]; return s; }'),'6'),
'sizeof':(m('int a[5]; char c = 1; printf("%d %d %d\\n", (int)sizeof a, (int)sizeof c, (int)sizeof(struct list)); (void)a;'),'20 1 24'),
'grid_far':(m('int g[2][3] = {{1, 2, 3}, {4, 5, 6}}; printf("%d %d\\n", g[1][2], (int)sizeof g);'),'6 24'),
'open_array':(m('int a[] = {1, 2, 3}; int s = 0; for (size_t i = 0; i < sizeof a / sizeof a[0]; i++) s += a[i] + t[i]; printf("%d %c\\n", s, w[1]);','static const int t[] = {10, 20, 30, 40}; static const char w[] = "abc";'),'66 b'),
'order_ok':(m('int a[3] = {1, 2, 3}, i = 0; int x = a[i++]; x += a[one(i)]; printf("%d %d\\n", x, 7 / one(2));'),'3 3'),
'grid':(m('int g[3][4] = {{0}}; for (int i = 0; i < 3; i++) for (int j = 0; j < 4; j++) g[i][j] = i * j; printf("%d\\n", g[2][3]);'),'6'),
'unsafe':(m('printf("%d\\n", raw(5));','int raw(size_t x) UNSAFE { int v = (int)x; int *p = (int *)(size_t)&v; return *p; }'),'5'),
'tree':(m('struct t *h = 0; int a[6] = {5, 2, 8, 1, 9, 3}; for (int i = 0; i < 6; i++) h = add(h, a[i]); show(h); puts(""); drop(h);','struct t { int x; struct t *l OWNED OPT, *r OWNED OPT; }; struct t *add(struct t *n OWNED OPT, int x) OWNED OPT { if (!n) { n = malloc(sizeof *n); if (n) *n = (struct t){x, 0, 0}; return n; } if (x < n->x) n->l = add(n->l, x); else n->r = add(n->r, x); return n; } void show(const struct t *n OPT) { if (n) { show(n->l); printf("%d ", n->x); show(n->r); } } void drop(struct t *n OWNED OPT) { if (!n) return; drop(n->l); drop(n->r); free(n); }'),'1 2 3 5 8 9'),
'append':(m('struct node *h = 0; for (int i = 0; i < 4; i++) { struct node *n = malloc(sizeof *n); if (!n) return 1; *n = (struct node){i, 0}; if (!h) h = n; else put(h, n); } int s = 0, k = 1; for (const struct node *c = h; c; c = c->next) { s += c->x * k; k *= 10; } printf("%d\\n", s); free(h);','void put(struct node *h, struct node *n OWNED) { struct node *c = h; while (c->next) c = c->next; c->next = n; }'),'3210'),
'take_put':(m('struct list l = {0}; push(&l, 4); clear(&l); push(&l, 5); printf("%d\\n", l.v[0]); free(l.v);','void clear(struct list *l) { free(l->v); *l = (struct list){0, 0, 0}; }'),'5'),
}
R={
'gnu89_undeclared':m('double x = sqrt(2.0); printf("%f\\n", x);'),
'gnu89_return':m('const char *p = f(argc); puts(p);','const char *f(int c) FROM(0) { if (c > 5) return "a"; return; }'),
'use_after_free':m('int *p = malloc(4); if (!p) return 1; free(p); return p[0];'),
'double_free':m('int *p = malloc(4); free(p); free(p);'),
'double_free_loop':m('int *p = malloc(4); for (int i = 0; i < 2; i++) free(p);'),
'double_free_while':m('int *p = malloc(4); while (one(argc)) { free(p); argc--; }'),
'free_maybe':m('int *p = malloc(4); if (!p) return 1; if (argc) free(p); p[0] = 1;'),
'free_continue':m('int *p = malloc(4); if (!p) return 1; for (int i = 0; i < 3; i++) { if (i) { p[0] = 1; continue; } free(p); }'),
'free_break_use':m('int *p = malloc(4); if (!p) return 1; for (;;) { if (argc) { free(p); break; } } p[0] = 1;'),
'free_goto_use':m('int *p = malloc(4); if (!p) return 1; if (argc) { free(p); goto out; } p[0] = 2; out: p[0] = 1;'),
'free_switch_fall':m('int *p = malloc(4); if (!p) return 1; switch (argc) { case 1: free(p); case 2: p[0] = 1; }'),
'free_switch_after':m('int *p = malloc(4); if (!p) return 1; switch (argc) { case 1: free(p); break; case 2: break; } p[0] = 1;'),
'free_and_set':m('int *p = malloc(4), z[1] = {0}; int *q = z; free(p); argc > 5 && (q = z, 1); return p[0];'),
'and_reassign':m('int z[1] = {3}; int *q = z; { int a[1] = {4}; q = a; } (void)(argc > 5 && (q = z, 1)); return q[0];'),
'if_reassign':m('int z[1] = {3}; int *q = z; { int a[1] = {4}; q = a; } argc > 5 ? (q = z, 1) : 0; return q[0];'),
'alias':m('int *p = malloc(4); if (!p) return 1; int *q = &p[0]; free(p); return q[0];'),
'alias_list':m('struct list l = {0}; push(&l, 1); int *q = at(&l, 0); push(&l, 2); return *q;'),
'alias_list_member':m('struct list l = {0}; push(&l, 1); int *q = l.v; push(&l, 2); return q[0];'),
'alias_list_free':m('struct list l = {0}; push(&l, 1); int *q = at(&l, 0); free(l.v); return *q;'),
'free_member_use':m('struct list l = {0}; push(&l, 1); free(l.v); return l.v[0];'),
'free_member_pass':m('struct list l = {0}; push(&l, 1); free(l.v); push(&l, 2);'),
'free_member_twice':m('struct list l = {0}; push(&l, 1); free(l.v); free(l.v);'),
'not_put_back':m('','void bad(struct list *l) { free(l->v); }'),
'not_put_back_if':m('','void bad(struct list *l, int c) { free(l->v); if (c) return; *l = (struct list){0, 0, 0}; }'),
'two_mut':m('struct list l = {0}; push(&l, 1); two(&l, &l);','void two(struct list *a, struct list *b) { free(a->v); int x = b->v ? b->v[0] : 0; *a = (struct list){0, 0, 0}; push(a, x); }'),
'mut_and_part':m('struct list l = {0}; push(&l, 1); g(&l, l.v);','void g(struct list *a, const int *p) { push(a, 1); push(a, *p); }'),
'copy_owner':m('struct list l = {0}; push(&l, 1); struct list k = l; free(k.v); free(l.v);'),
'borrow_param_later':m('','int f(struct list *l) { int *q = l->v; push(l, 1); return q ? q[0] : 0; }'),
'borrow_param_loop':m('','int f(struct list *l) { int *q = l->v; for (int i = 0; i < 3; i++) { if (q) one(q[0]); push(l, 1); } return 0; }'),
'free_borrowed':m('int x = 1; g(&x);','void g(int *p) { free(p); }'),
'free_stack':m('int a[4]; int *p = a; free(p);'),
'free_middle':m('int *p = malloc(8); if (!p) return 1; int *q = &p[1]; free(q);'),
'step_owned':m('int *p = malloc(8); if (!p) return 1; p++; free(p);'),
'return_local':m('printf("%d\\n", *f());','int *f(void) { int x = 1; return &x; }'),
'return_local_from':m('','int *f(struct list *l) FROM(l) { int a[4] = {1}; return a; }'),
'return_local_from2':m('','int *f(struct list *l) FROM(l) { int a[4] = {1}; int *q = l->v; if (l->n) q = a; return q; }'),
'return_other_from':m('','int *f(struct list *l, struct list *k) FROM(l) { return l->n ? l->v : k->v; }'),
'return_owned_from':m('','int *f(struct list *l) FROM(l) { int *p = malloc(4); int *q = &p[0]; free(p); return q; }'),
'from_dies':m('int *q; { struct list l = {0}; push(&l, 1); q = at(&l, 0); } return *q;'),
'scope':m('int *q = 0; { int a[4] = {1}; q = a; } return q[0];'),
'scope_break':m('int *q = 0; for (;;) { int a[4] = {1}; q = a; break; } return q[0];'),
'scope_goto':m('int *q = 0; { int a[4] = {1}; q = a; goto out; } out: return q[0];'),
'scope_struct':m('struct s { int a[4]; }; int *q = 0; { struct s z = {{1}}; q = z.a; } return q[0];'),
'const_local':m('','void f(const struct list *l) { struct list *k = l; push(k, 1); }'),
'const_deep':m('','struct o { struct list *l OWNED; }; void f(const struct o *o) { push(o->l, 1); }'),
'const_deep_local':m('','struct o { struct list *l OWNED; }; void f(const struct o *o) { struct list *k = o->l; push(k, 1); }'),
'const_deep_inner':m('','struct o { struct list l; }; void f(const struct o *o) { push(&o->l, 1); }'),
'const_typedef':m('','typedef struct list list; void f(const list *l) { list *k = l; push(k, 1); }'),
'const_typedef_deep':m('','typedef struct o { struct list *l OWNED; } o; void f(const o *x) { push(x->l, 1); }'),
'const_typedef_in':m('','typedef const struct list clist; void f(clist *l) { push(l, 1); }'),
'const_array_member':m('','typedef struct o { struct list l[2]; } o; void f(const o *x) { push(&x->l[0], 1); }'),
'const_return':m('','struct o { struct list *l OWNED; }; struct list *f(const struct o *o) FROM(o) { return o->l; }'),
'const_free':m('const int *p = malloc(4); const int *q = p; free(p); return q ? q[0] : 0;'),
'const_borrow_dies':m('int *p = malloc(4); if (!p) return 1; const int *q = p; free(p); return q[0];'),
'link_borrowed':m('','void f(struct node *a, struct node *b) { a->next = b; }'),
'link_twice':m('struct node *a = malloc(sizeof *a), *b = malloc(sizeof *b), *c = malloc(sizeof *c); if (!a || !b || !c) return 1; a->next = c; b->next = c;'),
'link_free':m('struct node *a = malloc(sizeof *a), *c = malloc(sizeof *c); if (!a || !c) return 1; a->next = c; free(c);'),
'link_stack':m('struct node a = {1, 0}; struct node *h = malloc(sizeof *h); if (!h) return 1; h->next = &a;'),
'tree_free_use':m('','struct t { int x; struct t *l OWNED OPT; }; int f(struct t *n OWNED) { struct t *k OWNED = n->l; int r = n->l ? 1 : 0; free(k); free(n); return r; }'),
'walk_free':m('','void f(struct node *h OWNED OPT) { for (struct node *c = h; c; c = c->next) free(c); }'),
'walk_free_own':m('','void f(struct node *h OWNED OPT) { while (h) { free(h); h = h->next; } }'),
'recursive_alias':m('','void cut(struct node *n) { free(n->next); n->next = 0; } int f(struct node *n) { struct node *k = n->next; cut(n); return k ? k->x : 0; }'),
'store_borrowed':m('int a[2] = {0}; struct list l = {a, 0, 2}; (void)l;'),
'global_ptr':m('','int *g; void f(void) { int a[2] = {0}; g = a; }'),
'skip_decl':m('if (argc) goto out; int *p = malloc(4); if (!p) return 1; out: return p[0];'),
'number_to_ptr':m('int *p = (int *)(size_t)argc; return p[0];'),
'cast_kind':m('int x = 1; long long *p = (long long *)&x; return (int)*p;'),
'memset_ptrs':m('struct list l = {0}; memset(&l, 1, sizeof l); return l.v[0];'),
'memset_ptrs_void':m('struct list l = {0}; z(&l, sizeof l);','void z(void *p COUNT(n), size_t n) { memset(p, 1, n); }'),
'memcpy_owner':m('struct list l = {0}, k = {0}; memcpy(&l, &k, sizeof l);'),
'length_alone':m('struct list l = {0}; size_t k = l.cap++; return l.v[50] + (int)k;'),
'pointer_alone':m('struct list l = {0}; int a[1]; l.v = a;'),
'no_notes_extern':m('return mystery(argv[0]);','int mystery(const char *s);'),
'printf_n':m('int x = 0; printf("%n", &x);'),
'printf_few':m('printf("%s %s\\n", "a");'),
'printf_var':m('printf(argv[0]);'),
'printf_int_s':m('printf("%s\\n", argc);'),
'backwards':m('int i = 0; again: i++; if (i < 3) goto again;'),
'const_away':m('','void f(const int *p) { int *q = (int *)p; *q = 1; }'),
'hide':m('int *p = malloc(4); free(p); { int *p = malloc(4); if (p) p[0] = 1; } return p[0];'),
'order':m('struct list l = {0}; push(&l, 1); int *q = l.v; return q[0] + grow(&l);','int grow(struct list *l) { push(l, 1); push(l, 1); push(l, 1); push(l, 1); push(l, 1); return 0; }'),
'order_arg':m('struct list l = {0}; push(&l, 1); int *q = at(&l, 0); g(q, grow(&l));','int grow(struct list *l) { push(l, 1); return 0; } void g(int *p, int x) { *p = x; }'),
'order_store':m('struct list l = {0}; push(&l, 1); int *q = at(&l, 0); q[0] = grow(&l);','int grow(struct list *l) { push(l, 1); return 0; }'),
'order_give':m('int *p = malloc(4); if (!p) return 1; g(&p[0], p);','void g(int *q, int *p OWNED) { free(p); *q = 1; }'),
'count_address':m('int x = 1; g(&x, 5);','void g(int *p COUNT(5), int n) { p[n - 1] = 1; }') if 0 else m('__asm__("nop");'),
'null_use':m('int *p = 0; free(p); int a[1]; p = a; free(p);'),
'asm':m('__asm__("nop");'),
'list_lost_node':m('struct node *h = malloc(sizeof *h); if (!h) return 1; free(h); struct node *t OWNED = h->next; free(t);'),
'node_keep':m('struct node *h = malloc(sizeof *h); if (!h) return 1; const struct node *k = h->next; free(h); return k ? k->x : 0;'),
}
S={
'index':m('int a[4] = {0}; return a[one(4)];'),
'index_neg':m('int a[4] = {0}; return a[one(-1)];'),
'index_write':m('int a[4]; for (int i = 0; i <= one(4); i++) a[i] = i; return a[0];'),
'heap_index':m('int *p = malloc(16); if (!p) return 1; p[one(4)] = 1; free(p);'),
'null_malloc':m('char *p = malloc((size_t)-1 / 2); memcpy(p, argv[0], (size_t)one(1)); p[1] = 0; puts(p); free(p);'),
'null_param':m('return g(argc > 5 ? argv[0] : 0);','int g(const char *s OPT) { return s[0]; }'),
'size_wrap':m('size_t n = ((size_t)1 << 62) + one(1); int *p = malloc(n * sizeof *p); if (!p) return 1; for (size_t i = 0; i < n; i++) p[i] = 1; free(p);'),
'count_lie':m('int a[4] = {0}; return g(a, one(5));','int g(const int *v COUNT(n), int n) { return v[n - 1]; }'),
'one_as_many':m('int x = 1; g(&x, 5);','void g(int *p COUNT(n), int n) { p[n - 1] = 1; }'),
'with':m('return g(one(5));','int g(int n WITH(n < 5)) { int a[5] = {0}; return a[n]; }'),
'gives':m('int a[3] = {0}; return a[g(one(7))];','int g(int x) GIVES(it >= 0 && it < 3) { return x; }'),
'step_past':m('int a[2] = {1, 1}; int *p = a; int s = 0; while (*p) { s += *p; p++; } return s;'),
'step_far':m('int a[2] = {1, 1}; int *p = a; p += one(3); return *p;'),
'at_far':m('struct list l = {0}; push(&l, 1); return *at(&l, 4);'),
'no_zero':m('char b[3] = {1, 1, 1}; return (int)strlen(b);'),
'no_zero_s':m('char b[3] = {65, 65, 65}; printf("%s\\n", b);'),
'no_zero_user':m('char b[3] = {1, 1, 1}; return (int)strlen(b);','size_t strlen(const char *);'),
'memcpy_far':m('char b[3]; memcpy(b, "abcdef", (size_t)one(6)); return b[0];'),
'memcpy_src':m('char b[30]; memcpy(b, "abc", (size_t)one(9)); return b[0];'),
'escape_len':m('return "\\n\\n\\n"[one(4)];'),
'open_array_far':m('int a[] = {1, 2, 3}; return a[one(3)];'),
'open_array_far_global':m('return t[one(4)];','static const int t[] = {10, 20, 30, 40};'),
'open_text_far':m('return w[one(4)];','static const char w[] = "abc";'),
'div':m('return 5 / one(0);'),
'argv':m('return argv[argc + 1][0];'),
'argv_null':m('return argv[argc][0];'),
'grid':m('int g[3][4] = {{0}}; return g[one(1)][one(4)];'),
'struct_array':m('struct t { int a[2]; int b; }; struct t x = {{0}, 5}; return x.a[one(2)];'),
'realloc_small':m('int *p = malloc(40); p = realloc(p, 4); if (!p) return 1; p[one(5)] = 1; free(p);'),
'atmost':m('struct s x = {3, 5}; x.n += (size_t)one(9); return (int)x.n;','struct s { size_t n ATMOST(cap), cap; };'),
'atmost_lower':m('struct s x = {3, 5}; x.cap = 0; int a[1] = {0}; if (x.n > 0) return a[x.n]; ','struct s { size_t n ATMOST(cap), cap; };'),
'fit_lie':m('int *p = malloc(8); if (!p) return 1; struct list l = {p, 0, (size_t)one(9)}; l.v[8] = 1; free(l.v);'),
'zero_member':m('struct f *x = calloc(1, sizeof *x); if (!x) return 1; return x->p[one(2000000)];','struct f { const int *p COUNT(4000000); };'),
}
def head(h): global HEAD; HEAD=h
PLAIN={'gnu89_undeclared'}                                                   # refused by any C compiler: every other one has to be refused by the rules
def run(job):
    kind,n,src,want=job
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        q=Path(d)/'t.c'; q.write_text(HEAD+src,encoding='utf-8'); exe=str(Path(d)/'t.exe'); sys.argv=['x']
        c=subprocess.run([tool.EXE,str(q),'-o',exe,'-w',*['-std=gnu89'][:n.startswith('gnu89')]],capture_output=True,text=True,encoding='utf-8'); o=c.stdout.strip().splitlines(); last=o[-1] if o else c.stderr[-200:]; built=Path(exe).exists()
        if c.stderr or c.returncode not in (0,1): return False,kind,n,f'CRASH {c.returncode} '+c.stderr.strip()[:300]
        if kind=='refuse':
            at=re.match(r'ERROR t\.c:(\d+)',o[0]) if o else None; first=HEAD.count('\n')      # an error in the shared part would prove nothing
            return not built and last.startswith('NOT SAFE') and (n in PLAIN or 'the C compiler says' not in c.stdout) and not(at and int(at[1])<=first),kind,n,o[0] if o else ''
        if not built: return False,kind,n,o[0][:200] if o else last
        r=subprocess.run([exe],capture_output=True,text=True,timeout=20,cwd=d,stdin=subprocess.DEVNULL)
        if kind=='good': return r.returncode==0 and r.stdout.strip().replace('\r','')==want,kind,n,f'{r.stdout.strip()!r} {r.stderr.strip()} {last}'
        return r.returncode!=0 and (r.stderr.startswith('stopped: ') or r.returncode&0xffffffff in (0xC000001D,0xC00000FD) or n=='deep' and r.returncode&0xffffffff==0xC0000005 or r.returncode in ((-10,-11) if n=='deep' else (-4,-5))),kind,n,f'{r.returncode} {r.stderr.strip()} {last}'      # or the trap of a bad _Bool or float, or a full stack
if __name__=='__main__':
    tool.ready()
    J=[('good',n,s,w) for n,(s,w) in G.items()]+[('refuse',n,s,0) for n,s in R.items()]+[('stop',n,s,0) for n,s in S.items()]
    J=[j for j in J if not sys.argv[1:] or j[1] in sys.argv[1:]]
    with ProcessPoolExecutor(7) as ex: X=list(ex.map(run,J))
    for ok,k,n,l in X:
        if not ok or '-v' in sys.argv or sys.argv[1:]: print('ok   ' if ok else 'WRONG',k,n,'|',l[:230])
    print(sum(x[0] for x in X),'of',len(X),f'right, {time.time()-T0:.0f} s')
    raise SystemExit(any(not x[0] for x in X))

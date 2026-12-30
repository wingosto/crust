#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"
struct list { int *v OWNED OPT COUNT(cap); size_t n, cap; };
struct node { int x; struct node *next OWNED OPT; };
void push(struct list *l, int x) { if (l->n == l->cap) { size_t n = l->n, cap = l->cap ? l->cap * 2 : 4; int *v OWNED = l->v; v = realloc(v, cap * sizeof *v); if (!v) exit(1); *l = (struct list){v, n, cap}; } l->v[l->n] = x; l->n++; }
int *at(struct list *l, size_t i) FROM(l) { return &l->v[i]; }
int one(int c) { return c; }
#include <ctype.h>
#include <math.h>
#include <errno.h>
struct view { const char *p COUNT(n); size_t n; };
struct str { char *s OWNED OPT COUNT(n); size_t n; };
struct vec { struct str *v OWNED OPT COUNT(cap); size_t n, cap; };
struct cur { struct list *l; size_t i; };
struct str dup(const char *t TEXT) { size_t n = strlen(t) + 1; char *s = malloc(n); if (!s) exit(1); memcpy(s, t, n); return (struct str){s, n}; }
struct view cut(struct view v, size_t n) FROM(v) { if (n > v.n) n = v.n; return (struct view){v.p, n}; }
void add(struct vec *a, struct str x) { if (a->n == a->cap) { size_t n = a->n, cap = a->cap * 2 + 2; struct str *v OWNED = a->v; v = realloc(v, cap * sizeof *v); if (!v) exit(1); *a = (struct vec){v, n, cap}; } a->v[a->n] = x; a->n++; }
void drop(struct vec *a) { for (size_t i = 0; i < a->n; i++) { struct str x = TAKE(a->v[i]); free(x.s); } free(a->v); *a = (struct vec){0, 0, 0}; }
void keep(struct view *v, const char *p COUNT(n) INTO(v), size_t n) { *v = (struct view){p, n}; }
#include "parallel.h"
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
void init1(int *p OWNED) { struct own2 x = {p, p}; free(x.a); } void init2(int *p OWNED) { const int *q = p; struct own2 x = {p, q}; if (x.b) one(*x.b); free(x.a); } void init3(int *p OWNED, int *r OWNED) { const int *q = r; free(r); struct own2 x = {p, q}; free(x.a); } void init4(int *p OWNED COUNT(2)) { struct own2 x = {p, &p[1]}, y = x; free(y.a); one(*x.b); } void init5(struct list *l) { struct own2 x = {mk(l), l->v}; free(x.a); } void init6(struct node *n OWNED) { struct own2 x = {0, &n->x}; free(n); one(*x.b); }
void fixed1(void) { const struct wrap w = {0}; struct str x = w.s; free(x.s); } void fixed2(const struct wrap *w OWNED) { struct str x = w->s; free(x.s); } void fixed3(const struct wrap *w) { struct str x = w->s; free(x.s); } void fixed4(struct wrap *w OWNED) { struct str x = w->s; free(x.s); free(w); } void fixed5(struct wrap *w) { struct str x = w->s; free(x.s); } void fixed6(struct wrap *const w OWNED) { struct str x = w->s; free(x.s); free(w); }
void keep1(struct list *l) { struct vw *h OWNED = malloc(sizeof *h); if (!h) return; h->p = l->v; push(l, 1); if (h->p) *h->p = 1; free(h); } void keep2(struct list *l) { spare = l->v; } void keep3(void) { int *p = spare; psh(0, 1); free(TAKE(spare)); if (p) *p = 1; } void keep4(struct vw *a, struct vw *b) { a->p = b->p; } void keep5(struct vw *a, int *b INTO(a)) { a->p = b; }
struct mix2 { struct list a; struct own2 o; }; struct hv { struct own2 *o OWNED OPT; const int *t OPT; }; struct sw { struct vw *w STAYS; }; struct ln { int x; struct ln *next OPT; };
void lane10(void) { struct mix2 t = {0}; two_of(&t.a, t.o.a); } _Noreturn struct list die3(int k) { if (k) abort(); } int star1(const int *const *pv) { return look3(*pv, 1); }
void init7(struct own2 *p OWNED) { struct hv x = {p, p->b}; free(x.o); } void init8(struct own2 *p OWNED) { struct hv x = {(struct own2 *)p, p->b}; free(x.o); } void init9(struct hv y) { struct hv x = {y.o, y.o->b}; free(x.o); } void init10(struct hv y) { struct hv x = {y.o, 0}; free(x.o); } void init11(struct own2 *y) { struct own2 x = {y->a, y->a}; y->a = 0; free(x.a); } void init12(struct own2 *y) { struct own2 x = {y->a, y->b}; y->a = 0; free(x.a); }
void init13(void) { int k = 1; struct own2 *o OWNED = malloc(sizeof *o); if (!o) return; o->b = &k; struct hv y = {o, 0}, x = {y.o, 0}; if (x.o && x.o->b) one(*x.o->b); free(x.o); } void stay1(struct sw *s, struct vw *v) { int *p = s->w->p; v->p = p; } void stay2(struct sw *s, int *q) { s->w->p = q; } int *stay3(struct sw *s) FROM(s) { return s->w->p; }
void cross(struct ln *a INTO(b), struct ln *b INTO(a)) { a->next = b; b->next = a; } void cross1(void) { struct ln x = {0}, y = {0}; cross(&x, &y); } void cross2(struct ln *x, struct ln *y) { cross(x, y); }
int main(void) { return 0; }

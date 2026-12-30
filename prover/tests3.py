"""Threads: programs that have to work, that have to be refused, and that have to be stopped before the threads start."""
import sys, time, tests as A
from concurrent.futures import ProcessPoolExecutor
m=A.m; T0=time.time()
A.HEAD+='''#include "parallel.h"
struct sh { mutex m; long total GUARDED(m); long hist[8] GUARDED(m); struct pt2 { int x, y; } best GUARDED(m); _Atomic size_t next; atomic_int seen; _Atomic int each[8]; const int limit; };
struct jb { struct sh *s; const int *in COUNT(n); int *out COUNT(n); size_t n; long sum; };
struct ow { int *v OWNED OPT COUNT(n); size_t n; };
struct tr { int v; struct tr *l OWNED OPT, *r OWNED OPT; };
struct jt { const struct tr *t; long sum; };
static mutex gm; static long gt GUARDED(gm); static _Atomic long ga; static int plain; static const int tab[4] = {1, 2, 3, 4};
long sumt(const struct tr *t OPT) { return t ? t->v + sumt(t->l) + sumt(t->r) : 0; }
void dropt(struct tr *t OWNED OPT) { if (!t) return; dropt(t->l); dropt(t->r); free(t); }
'''
J='struct sh s = {.limit = 5}; int a[64] = {0}, b[64] = {0}; for (int i = 0; i < 64; i++) a[i] = i; struct jb js[4] = {0}; for (size_t i = 0; i < 4; i++) js[i] = (struct jb){&s, a + i * 16, b + i * 16, 16, 0}; parallel(work, js, 4); '
def w(body,main='printf("ok\\n");',more=''): return m(J+main,more+' void work(struct jb *j) { struct sh *s = j->s; (void)s; '+body+' }')
def v(main,decl): return m(main,decl)
GH='''struct ls { int *v OWNED OPT COUNT(cap); size_t n, cap; };
struct nd { int v; char *text OWNED OPT; struct nd *next OWNED OPT; };
struct sq { mutex m; struct ls l GUARDED(m); struct nd *head OWNED OPT GUARDED(m); int left GUARDED(m); _Atomic int done; mutex m2; struct ls l2 GUARDED(m2); };
struct jq { struct sq *s; int id; long sum; int *p OPT; };
void push2(struct ls *l, int x) { if (l->n == l->cap) { size_t n = l->n, cap = l->cap ? l->cap * 2 : 4; int *v OWNED = l->v; v = realloc(v, cap * sizeof *v); if (!v) { abort(); } *l = (struct ls){v, n, cap}; } l->v[l->n] = x; l->n++; }
int *atl(struct ls *l, size_t i) FROM(l) { return &l->v[i]; }
void put(struct sq *s, struct nd *n OWNED) { lock(&s->m); n->next = TAKE(s->head); s->head = n; unlock(&s->m); }
struct nd *get(struct sq *s) OWNED OPT { lock(&s->m); struct nd *n OWNED = TAKE(s->head); if (n) s->head = TAKE(n->next); unlock(&s->m); return n; }
void dropn(struct nd *n OWNED OPT) { while (n) { struct nd *q OWNED = TAKE(n->next); free(TAKE(n->text)); free(n); n = q; } }
static mutex qm; static struct ls ql GUARDED(qm); static struct { mutex m; struct ls l GUARDED(m); } qg;
'''
def q(body,main='',more=''): return m('struct sq s = {0}; struct jq js[6] = {0}; for (int i = 0; i < 6; i++) js[i] = (struct jq){&s, i, 0, 0}; parallel(wq, js, 6); '+main,GH+more+' void wq(struct jq *j) { struct sq *s = j->s; (void)s; '+body+' }')
G={
'give_array':(w('lock(&s->m); s->hist[0] = 5; memset(s->hist, 0, 8); unlock(&s->m);','lock(&s.m); printf("%ld\\n", s.hist[0]); unlock(&s.m);'),'0'),
'atomic_small':(v('int j[4] = {0}; parallel(f, j, 4); printf("%d %d\\n", flag, uc);','static atomic_bool flag; static _Atomic unsigned char uc; void f(int *x) { flag = 1; uc += 70; }'),'1 24'),
'atomic_loop':(w('int t[8] = {0}; for (size_t i = 0; i < s->next % 8; i++) t[i] = 1; s->next++; j->sum = t[7] + 100 / (int)s->next;','printf("%d\\n", js[0].sum > 0);'),'1'),
'do_while':(w('int i = 0; do { lock(&s->m); if (i++ > 3) { unlock(&s->m); continue; } s->total++; unlock(&s->m); } while (i < 9);','lock(&s.m); printf("%ld\\n", s.total); unlock(&s.m);'),'16'),
'file':(v('FILE *f OWNED = tmpfile(); if (!f) f = fopen("t_p.bin", "w+b"); if (!f) return 1; struct fj j[2] = {0}; j[0] = (struct fj){f, 1}; j[1] = (struct fj){f, 2}; parallel(ff, j, 2); printf("%ld\\n", ftell(f)); fclose(f);','struct fj { FILE *f OPT; int x; }; void ff(struct fj *j) { if (j->f) fprintf(j->f, "%d", j->x); }'),'2'),
'split':(w('for (size_t i = 0; i < j->n; i++) { j->out[i] = j->in[i] * 2; j->sum += j->in[i]; }','printf("%d %ld\\n", b[63], js[0].sum + js[1].sum + js[2].sum + js[3].sum);'),'126 2016'),
'guarded':(w('for (size_t i = 0; i < j->n; i++) { lock(&s->m); s->total += j->in[i]; s->hist[i & 7]++; unlock(&s->m); }','lock(&s.m); printf("%ld %ld\\n", s.total, s.hist[3]); unlock(&s.m);'),'2016 8'),
'guarded_struct':(w('lock(&s->m); if (j->in[0] > s->best.x) s->best = (struct pt2){j->in[0], 1}; unlock(&s->m);','lock(&s.m); struct pt2 p = s.best; unlock(&s.m); printf("%d %d\\n", p.x, p.y);'),'48 1'),
'early':(w('lock(&s->m); if (s->total > 1) { unlock(&s->m); return; } s->total++; unlock(&s->m);','lock(&s.m); printf("%ld\\n", s.total); unlock(&s.m);'),'2'),
'loop_break':(w('for (;;) { lock(&s->m); if (s->total >= 100) { unlock(&s->m); break; } s->total++; unlock(&s->m); }','lock(&s.m); printf("%ld\\n", s.total); unlock(&s.m);'),'100'),
'lock_in_switch':(w('for (int i = 0; i < 4; i++) { switch (i) { case 1: lock(&s->m); s->total++; unlock(&s->m); break; case 2: continue; default: s->seen++; } }','lock(&s.m); printf("%ld %d\\n", s.total, s.seen); unlock(&s.m);'),'4 8'),
'atomics':(w('for (;;) { size_t i = s->next++; if (i >= 64) break; atomic_fetch_add(&s->seen, 1); s->each[i & 7]++; }','printf("%d %d\\n", atomic_load(&s.seen), s.each[2]);'),'64 8'),
'cas':(w('for (int i = 0; i < 100; i++) { int o = s->seen; while (!atomic_compare_exchange_weak(&s->seen, &o, o + 2)) ; }','printf("%d\\n", s.seen);'),'800'),
'exchange':(w('if (!atomic_exchange(&s->seen, 1)) j->sum = 1; atomic_store(&s->each[1], 3);','printf("%ld %d\\n", js[0].sum + js[1].sum + js[2].sum + js[3].sum, s.each[1]);'),'1 3'),
'atomic_index':(w('int t[8] = {0}; size_t i = s->next++; t[i & 7] = 1; j->sum = t[i & 7] + s->limit;','printf("%ld\\n", js[2].sum);'),'6'),
'globals':(w('lock(&gm); gt += tab[1]; unlock(&gm); ga += 3;','lock(&gm); printf("%ld %ld\\n", gt, ga); unlock(&gm);'),'8 12'),
'through_calls':(w('add1(s, 5); j->sum = tab[2];','lock(&s.m); printf("%ld\\n", s.total); unlock(&s.m);','void add1(struct sh *q, long n) { lock(&q->m); q->total += n; unlock(&q->m); }'),'20'),
'own_part':(v('struct ow o[8] = {0}; for (size_t i = 0; i < 8; i++) o[i].n; parallel(fill, o, 8); long t = 0; for (size_t i = 0; i < 8; i++) { t += (long)o[i].n; struct ow x = o[i]; o[i] = (struct ow){0, 0}; free(x.v); } printf("%ld\\n", t);'.replace('for (size_t i = 0; i < 8; i++) o[i].n; ','').replace('struct ow x = o[i]; o[i] = (struct ow){0, 0}; free(x.v);','struct ow x = TAKE(o[i]); free(x.v);'),'void fill(struct ow *o) { int *p OWNED = calloc(10, sizeof *p); if (!p) return; p[3] = 4; struct ow old = TAKE(*o); free(old.v); *o = (struct ow){p, 10}; }'.replace('struct ow old = TAKE(*o); free(old.v); *o = (struct ow){p, 10};','struct ow old = *o; *o = (struct ow){p, 10}; free(old.v);')),'80'),
'numbers':(v('int a[100] = {0}; parallel(sq, a, 100); printf("%d\\n", a[99]);','void sq(int *x) { *x = *x + 7; }'),'7'),
'none':(v('int a[3] = {0}; parallel(sq, a, 0); printf("%d\\n", a[2]);','void sq(int *x) { *x = 7; }'),'0'),
'many':(v('size_t n = 5000; int *a OWNED COUNT(n) = calloc(n, sizeof *a); if (!a) return 1; parallel(sq, a, n); int t = 0; for (size_t i = 0; i < n; i++) t += a[i]; printf("%d\\n", t); free(a);','void sq(int *x) { *x = 1; }'),'5000'),
'tree_read':(v('struct tr *t OWNED = calloc(1, sizeof *t); if (!t) return 1; t->v = 4; struct jt j[3] = {0}; for (size_t i = 0; i < 3; i++) j[i] = (struct jt){t, 0}; parallel(st, j, 3); printf("%ld\\n", j[0].sum + j[2].sum); dropt(t);','void st(struct jt *j) { j->sum = sumt(j->t); }'),'8'),
'nested':(v('struct ro r[3] = {0}; parallel(row, r, 3); printf("%d\\n", r[0].x[3] + r[2].x[0]);','struct ro { int x[4]; }; void one1(int *x) { *x += 2; } void row(struct ro *r) { parallel(one1, r->x, 4); }'),'4'),
'again':(w('j->sum++;','for (int k = 0; k < 20; k++) parallel(work, js, 4); printf("%ld\\n", js[3].sum);'),'21'),
'print':(w('if (j->in[0] == 0) printf("hi\\n");',''),'hi'),
'alloc':(w('for (int i = 0; i < 50; i++) { int *p OWNED = malloc(40); if (!p) return; p[9] = i; j->sum += p[9]; free(p); }','printf("%ld\\n", js[1].sum);'),'1225'),
'mutex_global_struct':(v('int a[9] = {0}; parallel(inc, a, 9); lock(&g.m); printf("%ld\\n", g.n); unlock(&g.m);','static struct { mutex m; long n GUARDED(m); } g; void inc(int *x) { lock(&g.m); g.n++; unlock(&g.m); }'),'9'),
'const_names':(v('int a[2] = {0}; parallel(sq, a, 2); printf("%d\\n", a[1]);','static const char *const names[] = {"ab", "cde"}; void sq(int *x) { *x = (int)strlen(names[1]); }'),'3'),
}
R={

'atomic_double':v('int j[4] = {0}; parallel(f, j, 4);','static _Atomic double d; void f(int *x) { d += 1.5; }'),
'two_locks':w('if (j->in[0]) { lock(&s->m); s2.total++; unlock(&s->m); } else { lock(&s2.m); s2.total++; unlock(&s2.m); }',more='static struct sh s2;'),
'half_lock':w('if (j->in[0]) lock(&s->m); s->total++; if (j->in[0]) unlock(&s->m);'),
'address_kept':w('int *p = 0; lock(&s->m); p = &s->best.x; unlock(&s->m); *p = 1;'),
'elem_wrong':w('struct sh *q = &two[1]; lock(&two[0].m); q->total++; unlock(&two[0].m);',more='static struct sh two[2];'),
'dead_lock':w('for (;;) { break; lock(&s->m); } s->total++;'),
'racy_total':w('s->total++;'),
'racy_read':w('j->sum = s->total;'),
'racy_after':w('lock(&s->m); s->total++; unlock(&s->m); s->total++;'),
'racy_path':w('if (j->n > 3) lock(&s->m); s->total++; unlock(&s->m);'),
'racy_loop':w('lock(&s->m); for (int i = 0; i < 3; i++) { s->total++; unlock(&s->m); }'),
'racy_cond':w('lock(&s->m); while (s->total < 9) { s->total++; unlock(&s->m); }'),
'racy_continue':w('for (int i = 0; i < 3; i++) { lock(&s->m); switch (i) { case 1: continue; default: s->total++; } unlock(&s->m); }'),
'racy_case':w('switch (j->n) { case 1: lock(&s->m); case 2: s->total++; unlock(&s->m); }'),
'racy_goto':w('if (j->n) goto x; lock(&s->m); x: s->total++; unlock(&s->m);'),
'other_lock':w('lock(&s2.m); s->total++; unlock(&s2.m);',more='static struct sh s2;'),
'other_pointer':w('struct sh *q = j->s; lock(&q->m); s->total++; unlock(&q->m);'),
'pointer_moves':w('struct sh *q = s; lock(&q->m); q = &s2; q->total++; q = s; unlock(&q->m);',more='static struct sh s2;'),
'through_job':w('lock(&j->s->m); j->s->total++; unlock(&j->s->m);'),
'shadow':w('lock(&s->m); { struct sh *s = &s2; s->total++; } unlock(&s->m);',more='static struct sh s2;'),
'keep_address':w('lock(&s->m); long *p = &s->total; unlock(&s->m); *p = 1;'),
'keep_array':w('lock(&s->m); long *p = s->hist; unlock(&s->m); p[0] = 1;'),
'keep_elem':w('lock(&s->m); long *p = &s->hist[2]; unlock(&s->m); *p = 1;'),
'keep_member':w('lock(&s->m); int *p = &s->best.x; unlock(&s->m); *p = 1;'),
'atomic_address':w('int *p = (int *)&s->seen; *p = 1;'),
'atomic_address2':w('_Atomic int *p = &s->seen; *p = 1;'),
'atomic_array':w('memset(s->each, 0, 8);'),
'whole_write':w('*s = (struct sh){0};'),
'whole_read':w('struct sh c = *s; j->sum = c.limit;'),
'whole_set':w('memset(s, 0, sizeof *s);'),
'whole_print':w('fwrite(s, sizeof *s, 1, stdout);'),
'whole_bytes':w('const char *p = (const char *)s; j->sum = p[9];'),
'whole_zero':w('*s = s2;',more='static struct sh s2;'),
'mutex_inside':w('s->m.raw_[0] = 0;'),
'mutex_start':m('struct sh s = {{{5}}}; lock(&s.m); unlock(&s.m);'),
'mutex_start2':m('mutex q = {{5}}; lock(&q); unlock(&q);'),
'mutex_global':m('lock(&q); unlock(&q);','static mutex q = {{5}};'),
'mutex_copy':w('mutex c = s->m; lock(&c); unlock(&c);'),
'unlock_free':w('unlock(&s->m);'),
'unlock_twice':w('lock(&s->m); unlock(&s->m); unlock(&s->m);'),
'lock_twice':w('lock(&s->m); lock(&s->m); unlock(&s->m); unlock(&s->m);'),
'never_unlock':w('lock(&s->m); s->total++;'),
'return_locked':w('lock(&s->m); if (s->total) return; unlock(&s->m);'),
'lock_value':w('int x = (lock(&s->m), 1); j->sum = x; unlock(&s->m);'),
'global_plain':w('plain++;'),
'global_read':w('j->sum = plain;'),
'global_far':w('deep1();',more='void deep2(void) { plain++; } void deep1(void) { deep2(); }'),
'global_guarded':w('gt++;'),
'static_local':w('static int n; n++; j->sum = n;'),
'static_far':w('j->sum = cnt();',more='int cnt(void) { static int n; return ++n; }'),
'const_leads':w('j->sum = *cp;',more='static const int *const cp = &plain;'),
'by_pointer':w('j->sum = f1.f(1);',more='struct fs { int (*f)(int); }; static int in(int x) { return plain + x; } static const struct fs f1 = {in};'),
'library':w('j->sum = rand();'),
'exits':w('if (j->n > 90) exit(1);'),
'job_function':m('struct jf j[2] = {0}; parallel(wf, j, 2);','struct jf { int (*f)(int); int x; }; void wf(struct jf *j) { j->x = 1; }'),
'job_deep_write':m('struct jw j[2] = {0}; parallel(ww, j, 2);','struct jw { struct tr *t OPT; }; void ww(struct jw *j) { struct tr *t = j->t; if (t) t->v = 1; }'),
'job_deep_mixed':m('struct jw j[2] = {0}; parallel(ww, j, 2);','struct jw { const struct tr *t OPT; int *p OPT; }; void ww(struct jw *j) { if (j->t && j->p) *j->p = j->t->v; }'),
'job_owns_deep_mixed':m('struct jw j[2] = {0}; parallel(ww, j, 2);','struct jw { struct tr *t OWNED OPT; const int *p OPT; int x; }; void ww(struct jw *j) { if (j->p) j->x = *j->p; if (j->t) j->t->v++; }'),
'job_lent_deep':m('struct jw j[2] = {0}; parallel(ww, j, 2);','struct li { const int *p; }; struct jw { const struct li *t OPT; int x; }; void ww(struct jw *j) { if (j->t) j->x = *j->t->p; }'),
'job_shared_plain':m('struct mix { atomic_int a; int b; } x = {0}; ','struct mx { atomic_int a; int b; struct mx *n OPT; }; struct jw { struct mx *t OPT; }; void ww(struct jw *j) { struct mx *t = j->t; if (t) t->b++; } void go(struct jw *j COUNT(n), size_t n) { parallel(ww, j, n); }'),
'work_two':m('int a[2] = {0}; parallel(w2, a, 2);','void w2(int *x, int y) { *x = y; }'),
'work_type':m('long a[2] = {0}; parallel(w2, a, 2);','void w2(int *x) { *x = 1; }'),
'work_count':m('int a[2] = {0}; parallel(w2, a, 2);','void w2(int *x COUNT(9)) { x[8] = 1; }'),
'work_variable':m('int a[2] = {0}; void (*f)(int *) = w2; parallel(f, a, 2);','void w2(int *x) { *x = 1; }'),
'jobs_freed':m('int *a OWNED = calloc(2, 4); if (!a) return 1; free(a); parallel(w2, a, 2);','void w2(int *x) { *x = 1; }'),
'jobs_view_freed':m('int *a OWNED = calloc(2, 4); if (!a) return 1; struct jw j[2] = {0}; j[0] = (struct jw){a, 0}; free(a); parallel(ww, j, 2);','struct jw { const int *p OPT; int x; }; void ww(struct jw *j) { if (j->p) j->x = *j->p; }'),
'guard_pointer':m('','struct gp { mutex m; int *p GUARDED(m); };'),
'guard_nothing':m('','struct gp { int m; int p GUARDED(m); };'),
'guard_note':m('','struct gp { mutex m; int n GUARDED(m); int *p OWNED OPT COUNT(n); };'),
'atomic_note':m('','struct gp { _Atomic int n; int *p OWNED OPT COUNT(n); };'),
'atomic_union':m('','struct gp { int k; union { _Atomic int n WHEN(k == 1); int p WHEN(k == 2); } u; };'),
'guard_bits':m('','struct gp { mutex m, q; unsigned a : 3 GUARDED(m); unsigned b : 3 GUARDED(q); };').replace(' : 3 GUARDED(m)',' GUARDED(m) : 3').replace(' : 3 GUARDED(q)',' GUARDED(q) : 3'),
'atomic_pointer':m('','struct gp { int *_Atomic p; };'),
'locked_free':m('struct sh *s OWNED = calloc(1, sizeof *s); if (!s) return 1; lock(&s->m); free(s); unlock(&s->m);'),
'lock_const':w('look(s);',more='long look(const struct sh *s) { lock(&s->m); long t = s->total; unlock(&s->m); return t; }'),
'name':m('int a[2] = {1, 2}; return a[i_];','int i_ = 1;'),
}
C='struct cj { const int *in COUNT(n); int *out COUNT(n); size_t n; }; void cp(struct cj *j) { for (size_t i = 0; i < j->n; i++) j->out[i] = j->in[i]; } '
def o(fill): return m('int a[64] = {0}, b[64] = {0}; struct cj j[4] = {0}; '+fill+' parallel(cp, j, 4); return b[0];',C)
S={
'two_ptrs':m('struct aj j[2] = {0}; int x = 0; j[0] = (struct aj){{&x, 0}}; j[1] = (struct aj){{0, &x}}; parallel(f, j, 2);','struct aj { int *p[2] OPT; }; void f(struct aj *j) { if (j->p[0]) *j->p[0] = 1; if (j->p[1]) *j->p[1] = 2; }'),
'nested_same':m('struct ro r[3] = {0}; parallel(row, r, 3);','struct np { int *x; }; struct ro { int x[4]; }; void one1(struct np *p) { *p->x += 2; } void row(struct ro *r) { struct np n[2]; n[0] = (struct np){r->x}; n[1] = (struct np){r->x}; parallel(one1, n, 2); }'),
'out_overlaps':o('for (size_t i = 0; i < 4; i++) j[i] = (struct cj){a + i * 16, b + i * 15, 16};'),
'out_same':o('for (size_t i = 0; i < 4; i++) j[i] = (struct cj){a, b, 16};'),
'in_is_out':o('for (size_t i = 0; i < 4; i++) j[i] = (struct cj){b, b + i * 16, 16};'),
'in_last':o('for (size_t i = 0; i < 4; i++) j[i] = (struct cj){a, b + i * 16, 16}; j[0] = (struct cj){b + 63, b, 1};'),
'too_many':m('int a[4] = {0}; parallel(w2, a, (size_t)one(5)); return a[0];','void w2(int *x) { *x = 1; }'),
'negative':m('int a[4] = {0}; parallel(w2, a, (size_t)one(-1)); return a[0];','void w2(int *x) { *x = 1; }'),
'jobs_null':m('int *a OWNED = one(1) ? 0 : calloc(4, 4); parallel(w2, a, 2); free(a);','void w2(int *x) { *x = 1; }'),
'in_thread':m('int a[4] = {0}; parallel(w2, a, 4); return a[0];','void w2(int *x) { int b[2] = {0}; *x = b[one(5)]; }'),
'shared_null':m('struct jn j[2] = {0}; parallel(w2, j, 2); return 0;','struct jn { struct sh *s OPT; }; void w2(struct jn *j) { struct sh *s = j->s; lock(&s->m); s->total++; unlock(&s->m); }'),
'shared_into_job':m('struct js { struct sh s; int *p OPT; }; struct js x = {0}; return x.p[one(0)];'),
}
A.PLAIN|={'whole_write','whole_zero','work_two','work_type'}
GP={
'list':(q('for (int i = 0; i < 100; i++) { lock(&s->m); push2(&s->l, i); unlock(&s->m); }','lock(&s.m); long t = 0; for (size_t i = 0; i < s.l.n; i++) t += s.l.v[i]; printf("%zu %ld\\n", s.l.n, t); struct ls x = TAKE(s.l); unlock(&s.m); free(x.v);'),'600 29700'),
'list_local':(q('for (int i = 0; i < 50; i++) { lock(&s->m); struct ls *l = &s->l; push2(l, 1); int *p = atl(l, l->n - 1); *p += 1; for (size_t k = 0; k < l->n; k++) j->sum += l->v[k]; unlock(&s->m); }','lock(&s.m); printf("%zu %d\\n", s.l.n, s.l.v[299]); unlock(&s.m);'),'300 2'),
'list_loop':(q('lock(&s->m); push2(&s->l, j->id); for (size_t k = 0; k < s->l.n; k++) j->sum += s->l.v[k] * 0 + 1; unlock(&s->m);','printf("%ld\\n", js[0].sum + js[1].sum + js[2].sum + js[3].sum + js[4].sum + js[5].sum);'),'21'),
'stack':(q('for (int i = 0; i < 40; i++) { struct nd *n OWNED = calloc(1, sizeof *n); if (!n) return; n->v = i; put(s, n); } for (int i = 0; i < 40; i++) { struct nd *n OWNED = get(s); if (n) { j->sum += n->v; dropn(n); } }','long t = 0; for (int i = 0; i < 6; i++) t += js[i].sum; struct nd *z OWNED = get(&s); printf("%ld %d\\n", t, z == 0); dropn(z);'),'4680 1'),
'text':(q('struct nd *n OWNED = calloc(1, sizeof *n); if (!n) return; char *t OWNED = malloc(8); if (!t) { free(n); return; } t[0] = (char)(65 + j->id); *n = (struct nd){j->id, 0, 0}; free(t); put(s, n); lock(&s->m); if (s->head) j->sum = s->head->v + 1; unlock(&s->m);','printf("%d\\n", js[0].sum > 0); dropn(get(&s));'.replace('dropn(get(&s));','struct nd *z OWNED = get(&s); dropn(z);')),'1'),
'queue_end':(q('if (j->id < 2) { for (int i = 1; i <= 100; i++) { lock(&s->m); push2(&s->l, i); unlock(&s->m); } s->done++; return; } for (;;) { int got = 0; int over = s->done == 2; lock(&s->m); if (s->l.n) { struct ls *l = &s->l; got = l->v[l->n - 1]; l->n--; } unlock(&s->m); if (got) j->sum += got; else if (over) break; }','printf("%ld\\n", js[2].sum + js[3].sum + js[4].sum + js[5].sum);'),'10100'),
'global_list':(q('for (int i = 0; i < 30; i++) { lock(&qm); push2(&ql, i); unlock(&qm); lock(&qg.m); push2(&qg.l, 2); unlock(&qg.m); }','lock(&qm); lock(&qg.m); printf("%zu %zu\\n", ql.n, qg.l.n); unlock(&qg.m); unlock(&qm);'),'180 180'),
'global_pointer':(q('typeof(qg) *g = &qg; lock(&g->m); push2(&g->l, 2); unlock(&g->m);'.replace('typeof(qg)','struct gg').replace('&qg','&qh'),'lock(&qh.m); printf("%zu\\n", qh.l.n); unlock(&qh.m);','struct gg { mutex m; struct ls l GUARDED(m); }; static struct gg qh;'),'6'),
'two_mutexes':(q('lock(&s->m); lock(&s->m2); push2(&s->l, 1); push2(&s->l2, (int)s->l.n); int *p = &s->l.v[0]; unlock(&s->m2); *p = 5; unlock(&s->m);','lock(&s.m); lock(&s.m2); printf("%zu %d\\n", s.l.n + s.l2.n, s.l.v[0]); unlock(&s.m2); unlock(&s.m);'),'12 5'),
'swap':(q('struct ls mine = {0}; push2(&mine, j->id); lock(&s->m); struct ls old = TAKE(s->l); s->l = mine; unlock(&s->m); j->sum = old.v ? 1 : 0; free(old.v);','long t = 0; for (int i = 0; i < 6; i++) t += js[i].sum; printf("%ld\\n", t);'),'5'),
'numbers_address':(q('lock(&s->m); int *p = &s->left; *p += 2; unlock(&s->m);','lock(&s.m); printf("%d\\n", s.left); unlock(&s.m);'),'12'),
'by_param':(q('for (int i = 0; i < 20; i++) add(s, i);','lock(&s.m); printf("%zu\\n", s.l.n); unlock(&s.m);','void add(struct sq *s, int x) { lock(&s->m); push2(&s->l, x); push2(&s->l, x); unlock(&s->m); }'),'240'),
'heap_shared':(m('struct sq *s OWNED = calloc(1, sizeof *s); if (!s) return 1; struct jq js[3] = {0}; for (int i = 0; i < 3; i++) js[i] = (struct jq){s, i, 0, 0}; parallel(wq, js, 3); lock(&s->m); struct ls x = TAKE(s->l); unlock(&s->m); printf("%zu\\n", x.n); free(x.v); free(s);','%s void wq(struct jq *j) { struct sq *s = j->s; lock(&s->m); push2(&s->l, 1); unlock(&s->m); }'%GH),'3'),
'buckets':(m('struct bk *b OWNED COUNT(8) = calloc(8, sizeof *b); if (!b) return 1; struct jb2 js[4] = {0}; for (int i = 0; i < 4; i++) js[i] = (struct jb2){b, i}; parallel(wb, js, 4); size_t t = 0; for (int i = 0; i < 8; i++) { struct bk *k = &b[i]; lock(&k->m); t += k->l.n; unlock(&k->m); } printf("%zu\\n", t); free(b);','%s struct bk { mutex m; struct ls l GUARDED(m); }; struct jb2 { struct bk *b COUNT(8); int id; }; void wb(struct jb2 *j) { for (int i = 0; i < 64; i++) { struct bk *k = &j->b[(i * 7 + j->id) & 7]; lock(&k->m); push2(&k->l, i); unlock(&k->m); } }'%GH),'256'),
'inner_parallel':(q('','lock(&s.m); for (int i = 0; i < 8; i++) push2(&s.l, i); parallel(sq1, s.l.v, 8); printf("%d\\n", s.l.v[7]); unlock(&s.m);','void sq1(int *x) { *x *= 3; }'),'21'),
'params_take':(q('lock(&s->m); int *v OWNED = TAKE(s->l.v); if (v) j->sum = 1; free(v); s->l = (struct ls){0, 0, 0}; unlock(&s->m);','printf("%ld\\n", js[0].sum);').replace('int *v OWNED = TAKE(s->l.v); if (v) j->sum = 1; free(v); s->l = (struct ls){0, 0, 0};','struct ls o = TAKE(s->l); if (o.v) j->sum = 1; free(o.v);'),'0'),
'file_log':(m('struct lg g = {0}; lock(&g.m); g.f = fopen("t_log.txt", "w"); unlock(&g.m); struct jl j[4] = {0}; for (int i = 0; i < 4; i++) j[i] = (struct jl){&g, i}; parallel(wl, j, 4); lock(&g.m); FILE *f OWNED = TAKE(g.f); printf("%d\\n", g.n); unlock(&g.m); if (f) fclose(f);','struct lg { mutex m; FILE *f OWNED OPT GUARDED(m); int n GUARDED(m); }; struct jl { struct lg *g; int id; }; void wl(struct jl *j) { struct lg *g = j->g; lock(&g->m); if (g->f) fprintf(g->f, "%d\\n", j->id); g->n++; unlock(&g->m); }'),'4'),
}
GP.update({
'job_owns_node':(m('struct sq s = {0}; struct jn js[4] = {0}; for (int i = 0; i < 4; i++) js[i] = (struct jn){&s, calloc(1, sizeof(struct nd)), {0}}; parallel(wn, js, 4); struct nd *z OWNED = get(&s); int c = 0; while (z) { c++; free(z); z = get(&s); } printf("%d\\n", c);',GH+'struct jn { struct sq *s; struct nd *n OWNED OPT; struct ls mine; }; void wn(struct jn *j) { struct sq *s = j->s; struct nd *n OWNED = TAKE(j->n); push2(&j->mine, 3); if (n) { n->v = 4; put(s, n); } }'),'4'),
'jobs_are_shared':(m('struct sq t[3] = {0}; parallel(wt, t, 3); struct sq *s = &t[1]; lock(&s->m); printf("%zu\\n", s->l.n); unlock(&s->m);',GH+'void wt(struct sq *s) { lock(&s->m); push2(&s->l, 1); unlock(&s->m); }'),'1'),
'global_jobs_shared':(m('int a[4] = {0}; parallel(outer, a, 4); struct sq *s = &gt3[1]; lock(&s->m); printf("%zu\\n", s->l.n); unlock(&s->m);',GH+'static struct sq gt3[3]; void wt(struct sq *s) { lock(&s->m); push2(&s->l, 1); unlock(&s->m); } void outer(int *x) { *x = 1; parallel(wt, gt3, 3); }'),'4'),
'take_ok':(q('lock(&s->m); push2(&s->l, j->id); struct ls o = TAKE(s->l); unlock(&s->m); int *p = o.v; if (p) { *p = 1; j->sum = *p; } free(o.v);','printf("%ld\\n", js[4].sum);'),'1'),
'array_text':(m('struct st s = {0}; struct ja a[4] = {0}; for (int i = 0; i < 4; i++) a[i] = (struct ja){&s, i}; parallel(wa, a, 4); printf("ok\\n");','struct en { char *t OWNED OPT; int k; }; struct st { mutex m; struct en e[4] GUARDED(m); }; struct ja { struct st *s; int i; }; void wa(struct ja *j) { struct st *s = j->s; char *n OWNED = malloc(4); if (!n) return; n[0] = 1; lock(&s->m); s->e[j->i & 3].t = n; char *o OWNED = TAKE(s->e[0].t); unlock(&s->m); free(o); }'),'ok'),
})
G.update(GP)
RP={
'gp_after':q('lock(&s->m); int *p = s->l.v; unlock(&s->m); if (p) *p = 1;'),
'gp_after_call':q('lock(&s->m); int *p = atl(&s->l, 0); unlock(&s->m); *p = 1;'),
'gp_after_local':q('lock(&s->m); struct ls *l = &s->l; unlock(&s->m); push2(l, 1);'),
'gp_after_if':q('lock(&s->m); struct ls *l = &s->l; if (j->id) { unlock(&s->m); lock(&s->m); } l->n = 0; unlock(&s->m);'),
'gp_after_loop':q('lock(&s->m); struct nd *n = s->head; for (int i = 0; i < 3; i++) { if (n) n->v = 1; unlock(&s->m); lock(&s->m); } unlock(&s->m);'),
'gp_in_job':q('lock(&s->m); j->p = s->l.v; unlock(&s->m);'),
'gp_in_job2':q('lock(&s->m); *j = (struct jq){j->s, 1, 1, s->l.v}; unlock(&s->m);'),
'gp_in_struct':q('struct jq k = {0}; lock(&s->m); k = (struct jq){s, 1, 1, s->l.v}; unlock(&s->m); if (k.p) *k.p = 1;'),
'gp_in_struct2':q('struct jq k = {s, 1, 1, 0}; lock(&s->m); k.p = &s->left; unlock(&s->m); if (k.p) *k.p = 1;'),
'gp_choose':q('int z = 0; lock(&s->m); int *p = j->id ? &z : &s->left; unlock(&s->m); *p = 1;'),
'gp_arith':q('lock(&s->m); int *p = s->l.v + 1; unlock(&s->m); *p = 1;'),
'gp_cast':q('lock(&s->m); unsigned char *p = (unsigned char *)&s->left; unlock(&s->m); *p = 1;'),
'gp_node':q('lock(&s->m); struct nd *n = s->head; if (n) n = n->next; unlock(&s->m); if (n) n->v = 1;'),
'gp_two':q('lock(&s->m); lock(&s->m2); int *p = s->l2.v; unlock(&s->m2); if (p) *p = 1; unlock(&s->m);'),
'gp_wrong':q('lock(&s->m2); push2(&s->l, 1); unlock(&s->m2);'),
'gp_none':q('push2(&s->l, 1);'),
'gp_read_none':q('j->sum = (long)s->l.n;'),
'gp_head_none':q('if (s->head) j->sum = 1;'),
'gp_given':q('int *v OWNED = malloc(16); if (!v) return; int *p = v; lock(&s->m); struct ls o = TAKE(s->l); s->l = (struct ls){v, 0, 4}; unlock(&s->m); free(o.v); *p = 1;'),
'gp_given2':q('struct nd *n OWNED = calloc(1, sizeof *n); if (!n) return; struct nd *k = n; put(s, n); k->v = 1;'),
'gp_given3':q('struct nd *n OWNED = calloc(1, sizeof *n); if (!n) return; int *k = &n->v; lock(&s->m); struct nd *o OWNED = TAKE(s->head); s->head = n; unlock(&s->m); *k = 1; dropn(o);'),
'gp_given4':q('struct ls a = {0}; push2(&a, 1); int *k = a.v; lock(&s->m); struct ls o = TAKE(s->l); s->l = a; unlock(&s->m); free(o.v); if (k) *k = 1;'),
'gp_not_back':q('take1(s);',more='void take1(struct sq *s) { lock(&s->m); struct nd *n OWNED = s->head; unlock(&s->m); dropn(n); }'),
'gp_not_back2':q('take1(s);',more='void take1(struct sq *s) { lock(&s->m); struct ls n = s->l; unlock(&s->m); free(n.v); lock(&s->m); s->l = (struct ls){0, 0, 0}; unlock(&s->m); }'),
'gp_free':q('lock(&s->m); free(s->l.v); unlock(&s->m);'),
'gp_dangling':q('lock(&s->m); int *p = atl(&s->l, 0); push2(&s->l, 2); *p = 1; unlock(&s->m);'),
'gp_dangling2':q('lock(&s->m); int *p = s->l.v; struct ls o = TAKE(s->l); free(o.v); if (p) *p = 1; unlock(&s->m);'),
'gp_dangling3':q('lock(&s->m); struct ls *l = &s->l; int *p = l->v; push2(&s->l, 1); if (p) *p = 1; unlock(&s->m);'),
'gp_both':q('lock(&s->m); mix(&s->l, s->l.v); unlock(&s->m);',more='void mix(struct ls *l, int *p OPT) { push2(l, 1); if (p) *p = 1; }'),
'gp_freed_shared':m('struct sq *s OWNED = calloc(1, sizeof *s); if (!s) return 1; lock(&s->m); struct ls *l = &s->l; free(s); l->n = 1; abort();',GH),
'gp_freed_block':m('struct ls *l = 0; { struct sq x = {0}; struct sq *s = &x; lock(&s->m); l = &s->l; } l->n = 1; abort();',GH),
'gp_freed_job':q('own(j);',more='struct oo { struct sq *s OWNED OPT; }; void own(struct jq *j) { struct oo o = {calloc(1, sizeof(struct sq))}; struct sq *s = o.s; lock(&s->m); struct ls *l = &s->l; free(TAKE(o.s)); push2(l, 1); abort(); }'),
'gp_return':q('int *p = lost(s); if (p) *p = 1;',more='int *lost(struct sq *s) FROM(s) OPT { lock(&s->m); int *p = s->l.v; unlock(&s->m); return p; }'),
'gp_return2':q('int *p = lost(s); if (p) *p = 1;',more='int *lost(struct sq *s) FROM(s) OPT { return s->l.v; }'),
'gp_into':q('lock(&s->m); keep(j, &s->left); unlock(&s->m);',more='void keep(struct jq *j, int *p INTO(j)) { j->p = p; }'),
'gp_borrowed_in':m('','struct bb { mutex m; int *p GUARDED(m); };'),
'gp_borrowed_deep':m('','struct b1 { int *p OPT; }; struct bb { mutex m; struct b1 b GUARDED(m); };'),
'gp_borrowed_far':m('','struct b1 { int *p OPT; }; struct bb { mutex m; struct b1 *b OWNED OPT GUARDED(m); };'),
'gp_mutex_in':m('','struct b1 { mutex q; int p GUARDED(q); }; struct bb { mutex m; struct b1 *b OWNED OPT GUARDED(m); };'),
'gp_atomic_in':m('','struct b1 { atomic_int p; }; struct bb { mutex m; struct b1 b GUARDED(m); };'),
'gp_function_in':m('','struct b1 { void (*f)(void) OPT; }; struct bb { mutex m; struct b1 b GUARDED(m); };'),
'gp_count':m('','struct bb { mutex m; size_t n GUARDED(m); int *v OWNED OPT COUNT(n) GUARDED(m); };'),
'gp_count_out':m('','struct bb { mutex m; size_t n; int *v OWNED OPT COUNT(n) GUARDED(m); };'),
'gp_note_with':q('lock(&s->m); use(s, 1); unlock(&s->m);',more='void use(struct sq *s, int i WITH(s->left > i)) { (void)s; (void)i; }'),
'gp_note_count':q('int z[4]; use(s, z);',more='void use(struct sq *s, int *p COUNT(s->left)) { (void)s; (void)p; }'),
'gp_note_gives':q('j->sum = use(s);',more='int use(struct sq *s) GIVES(it < s->left) { (void)s; return -1; }'),
'gp_note_global':q('use(1);',more='void use(int i WITH(gt > i)) { (void)i; }'),
'gp_jobs_after':q('','lock(&s.m); push2(&s.l, 1); js[0].p = s.l.v; js[1].p = 0; unlock(&s.m); parallel(wq, js, 6);'),
'gp_global':q('lock(&qm); int *p = ql.v; unlock(&qm); if (p) *p = 1;'),
'gp_global2':q('lock(&qg.m); int *p = qg.l.v; unlock(&qg.m); if (p) *p = 1;'),
'gp_global_none':q('push2(&ql, 1);'),
'gp_global_return':q('int *p = lost(); if (p) *p = 1;',more='int *lost(void) FROM(0) OPT { lock(&qm); int *p = ql.v; unlock(&qm); return p; }'),
'gp_global_pointer':m('','static mutex am; static struct nd *an OWNED OPT GUARDED(am);').replace('static mutex am',"struct nd { int v; }; static mutex am"),
'gp_struct_copy':q('lock(&s->m); struct ls x = *&s->l; unlock(&s->m); if (x.v) x.v[0] = 1;'),
'gp_early':q('for (int i = 0; i < 3; i++) { lock(&s->m); struct nd *n = s->head; if (!n) { unlock(&s->m); if (n) n->v = 1; continue; } unlock(&s->m); }'),
'gp_static':q('static int *p; lock(&s->m); p = s->l.v; unlock(&s->m);'),
'gp_whole':q('*s = (struct sq){0};'),
'gp_whole2':q('*s = t2;',more='static struct sq t2;'),
'gp_kept_alias':q('lock(&s->m); struct ls *l = &s->l, *k = &s->l; int *p = l->v; push2(l, 1); push2(k, 1); unlock(&s->m);'),
'gp_kept_part':q('lock(&s->m); struct ls *l = &s->l; int *p = l->v; push2(l, 1); if (p) *p = 1; unlock(&s->m);'),
'gp_kept_node':q('struct nd *n OWNED = get(s); if (!n) return; struct nd *k = n->next, *z = k; if (k) { cut(k); if (z) z->v = 1; } dropn(n);',more='void cut(struct nd *n) { struct nd *x OWNED = TAKE(n->next); dropn(x); }'),
'gp_kept_node2':q('struct nd *n OWNED = get(s); if (!n) return; struct nd *a = n, *k = n->next; cut(a); if (k) k->v = 1; dropn(n);',more='void cut(struct nd *n) { struct nd *x OWNED = TAKE(n->next); dropn(x); }'),
'gp_through_job':q('lock(&j->s->m); push2(&j->s->l, 1); unlock(&j->s->m);'),
'gp_moves':q('struct sq *k = s; lock(&k->m); k = &t2; push2(&k->l, 1); k = s; unlock(&k->m);',more='static struct sq t2;'),
}
RP.update({
'kind_node':q('struct nd *a = j->sum ? 0 : get2(s); (void)a;',more='struct nd *get2(struct sq *s) OPT { return s->head; }'),
'kind_inner':m('struct hn h = {0}; h.n = calloc(1, sizeof(struct nd)); struct nd *k = h.n; dropn(TAKE(h.n)); if (k) k->v = 1;',GH+'struct hn { struct nd *n OWNED OPT; };').replace('dropn(TAKE(h.n))','struct nd *z OWNED = TAKE(h.n); dropn(z)'),
'kind_wrapped':m('struct hn h = {0}; h.n = calloc(1, sizeof(struct wr)); struct wr *w = h.n; if (!w) return 1; struct nd *k = &w->in; emp(&h); k->v = 1;',GH+'struct wr { int a; struct nd in; }; struct hn { struct wr *n OWNED OPT; }; void emp(struct hn *h) { struct wr *w OWNED = TAKE(h->n); free(w); }'),
'kind_lent':m('struct hn h = {0}; int *v OWNED = calloc(4, 4); if (!v) return 1; h.v = v; struct vw x = {0}; struct vw *y = &x; x.p = h.v; emp(&h); if (y->p) *y->p = 1;',GH+'struct vw { int *p OPT; }; struct hn { int *v OWNED OPT; }; void emp(struct hn *h) { int *w OWNED = TAKE(h->v); free(w); }'),
'share_array_atomic':w('int *p = (int *)s->each; *p = 1;'),
'share_array_bytes':m('struct sq t[3] = {0}; memset(t, 0, sizeof t);',GH),
'share_array_write':m('struct sq t[3] = {0}; fwrite(t, sizeof *t, 3, stdout);',GH),
'gp_self':m('','struct ss { mutex m; struct ss in; };'),
})
A.PLAIN|={'gp_self'}
R.update(RP)
S.update({
'gp_index':q('lock(&s->m); s->l.v[3] = 1; unlock(&s->m);'),
'gp_index_local':q('lock(&s->m); struct ls *l = &s->l; push2(l, 1); int k = 0; for (int i = 0; i < 9; i++) k += l->v[i]; j->sum = k; unlock(&s->m);'),
'gp_null':q('lock(&s->m); j->sum = s->head->v; unlock(&s->m);'),
'gp_same_out':q('','int z = 0; for (int i = 0; i < 6; i++) js[i] = (struct jq){&s, i, 0, &z}; parallel(wq, js, 6);'),
})
WH=GH+'''struct wq { mutex m; condition more, room; struct ls l GUARDED(m); struct nd *head OWNED OPT GUARDED(m); int open GUARDED(m); int turn GUARDED(m); condition each[4]; };
struct wj { struct wq *s; int id; long sum; };
'''
def c(body,main='',more='',n=6,first=''): return m('struct wq s = {0}; struct wj js[%d] = {0}; for (int i = 0; i < %d; i++) js[i] = (struct wj){&s, i, 0}; %s parallel(ww, js, %d); '%(n,n,first,n)+main,WH+more+' void ww(struct wj *j) { struct wq *s = j->s; (void)s; '+body+' }')
TOTAL='long t = 0; for (size_t i = 0; i < sizeof js / sizeof js[0]; i++) t += js[i].sum; printf("%ld\\n", t);'
EAT='for (;;) { lock(&s->m); while (!s->l.n && s->open) wait_on(&s->more, &s->m); if (!s->l.n) { unlock(&s->m); return; } struct ls *l = &s->l; j->sum += l->v[l->n - 1]; l->n--; unlock(&s->m); wake_one(&s->room); } '
MAKE='for (int i = 1; i <= 200; i++) { lock(&s->m); while (s->l.n >= 5) wait_on(&s->room, &s->m); push2(&s->l, i); unlock(&s->m); wake_one(&s->more); } lock(&s->m); s->open--; unlock(&s->m); wake_all(&s->more); '
GW={
'sleep_queue':(c('if (j->id >= 4) { '+MAKE+'} else { '+EAT+'}',TOTAL,first='lock(&s.m); s.open = 2; unlock(&s.m);'),'40200'),
'sleep_all_cores':(c('if (j->id == 599) { '+MAKE+'} else { '+EAT+'}',TOTAL,n=600,first='lock(&s.m); s.open = 1; unlock(&s.m);'),'20100'),
'sleep_all_wait':(c('lock(&s->m); s->turn++; if (s->turn == 300) wake_all(&s->more); while (s->turn < 300) wait_on(&s->more, &s->m); unlock(&s->m); j->sum = 1;',TOTAL,n=300),'300'),
'sleep_turns':(c('for (int r = 0; r < 50; r++) { lock(&s->m); while (s->turn % 4 != j->id) wait_on(&s->each[j->id & 3], &s->m); j->sum += s->turn; s->turn++; unlock(&s->m); wake_one(&s->each[(j->id + 1) & 3]); }',TOTAL,n=4),'19900'),
'sleep_list':(c('if (j->id == 0) { for (int i = 1; i <= 100; i++) { struct nd *n OWNED = calloc(1, sizeof *n); if (!n) abort(); n->v = i; lock(&s->m); n->next = TAKE(s->head); s->head = n; unlock(&s->m); wake_one(&s->more); } return; } for (int i = 0; i < 20; i++) { lock(&s->m); while (!s->head) wait_on(&s->more, &s->m); struct nd *n OWNED = TAKE(s->head); if (n) s->head = TAKE(n->next); unlock(&s->m); if (n) j->sum += n->v; dropn(n); }',TOTAL),'5050'),
'sleep_nested':(m('struct wq s = {0}; struct wj js[2] = {0}; js[0] = (struct wj){&s, 0, 0}; js[1] = (struct wj){&s, 1, 0}; parallel(outer, js, 2); printf("%ld\\n", js[0].sum);',WH+'void inner(struct wj *j) { struct wq *s = j->s; lock(&s->m); while (!s->open) wait_on(&s->more, &s->m); unlock(&s->m); j->sum = 1; } void outer(struct wj *j) { struct wq *s = j->s; if (j->id == 0) { struct wj in[40] = {0}; for (int i = 0; i < 40; i++) in[i] = (struct wj){s, i, 0}; parallel(inner, in, 40); for (int i = 0; i < 40; i++) j->sum += in[i].sum; } else { lock(&s->m); s->open = 1; unlock(&s->m); wake_all(&s->more); } }'),'40'),
'sleep_global':(m('int a[40] = {0}; parallel(gw, a, 40); printf("%d\\n", a[7]);','static mutex wm; static condition wc; static int in GUARDED(wm); void gw(int *x) { lock(&wm); in++; wake_all(&wc); while (in < 40) wait_on(&wc, &wm); *x = in; unlock(&wm); }'),'40'),
'sleep_param':(c('if (j->id) hold(s); else { lock(&s->m); s->open = 1; unlock(&s->m); wake_all(&s->more); } j->sum = 1;',TOTAL,more='void hold(struct wq *s) { lock(&s->m); while (!s->open) wait_on(&s->more, &s->m); unlock(&s->m); }'),'6'),
'wake_nobody':(c('wake_one(&s->more); wake_all(&s->more); j->sum = 1;',TOTAL),'6'),
'sleep_again':(c('lock(&s->m); s->turn++; if (s->turn % 20 == 0) wake_all(&s->more); int until = (s->turn + 19) / 20 * 20; while (s->turn < until) wait_on(&s->more, &s->m); unlock(&s->m);','for (int r = 0; r < 10; r++) parallel(ww, js, 20); lock(&s.m); printf("%d\\n", s.turn); unlock(&s.m);',n=20),'220'),
}
FILL='lock(&s->m); push2(&s->l, 1); unlock(&s->m); '
RW={
'sl_pointer':c('lock(&s->m); int *p = s->l.v; wait_on(&s->more, &s->m); if (p) *p = 1; unlock(&s->m);'),
'sl_woken':c('if (j->id == 1) { lock(&s->m); push2(&s->l, 1); wake_all(&s->more); while (!s->open) wait_on(&s->room, &s->m); for (int i = 0; i < 20; i++) push2(&s->l, i); s->open = 2; unlock(&s->m); wake_all(&s->more); return; } lock(&s->m); while (!s->l.n) wait_on(&s->more, &s->m); int *p = s->l.v; s->open = 1; wake_all(&s->room); while (s->open == 1) wait_on(&s->more, &s->m); if (p) *p = 1; unlock(&s->m);',n=2),
'sl_woken_local':c('if (j->id == 1) { lock(&s->m); push2(&s->l, 1); wake_all(&s->more); while (!s->open) wait_on(&s->room, &s->m); for (int i = 0; i < 20; i++) push2(&s->l, i); s->open = 2; unlock(&s->m); wake_all(&s->more); return; } lock(&s->m); while (!s->l.n) wait_on(&s->more, &s->m); struct jq k = {0, 1, 1, s->l.v}; s->open = 1; wake_all(&s->room); while (s->open == 1) wait_on(&s->more, &s->m); if (k.p) j->sum = *k.p; unlock(&s->m);',n=2),
'sl_local':c('lock(&s->m); struct ls *l = &s->l; while (!l->n) wait_on(&s->more, &s->m); unlock(&s->m);'),
'sl_node':c('lock(&s->m); struct nd *n = s->head; if (!n) wait_on(&s->more, &s->m); if (n) n->v = 1; unlock(&s->m);'),
'sl_struct':c('struct jq k = {0}; lock(&s->m); k.p = s->l.v; wait_on(&s->more, &s->m); if (k.p) *k.p = 1; unlock(&s->m);'),
'sl_loop':c('lock(&s->m); int *p = 0; for (int i = 0; i < 3; i++) { if (p) *p = 1; p = s->l.v; wait_on(&s->more, &s->m); } unlock(&s->m);'),
'sl_taken':c('zz(s);',more='void zz(struct wq *s) { lock(&s->m); struct nd *n OWNED = s->head; wait_on(&s->more, &s->m); s->head = n; unlock(&s->m); }'),
'sl_not_locked':c('wait_on(&s->more, &s->m);'),
'sl_unlocked':c('lock(&s->m); unlock(&s->m); wait_on(&s->more, &s->m);'),
'sl_half':c('if (j->id) lock(&s->m); wait_on(&s->more, &s->m); if (j->id) unlock(&s->m);'),
'sl_after':c('lock(&s->m); wait_on(&s->more, &s->m); unlock(&s->m); s->open = 1;'),
'sl_still':c('lock(&s->m); wait_on(&s->more, &s->m);'),
'sl_other':c('lock(&s2.m); wait_on(&s->more, &s->m); unlock(&s2.m);',more='static struct wq s2;'),
'sl_swapped':c('lock(&s->m); wait_on(&s->m, &s->more); unlock(&s->m);'),
'sl_lock_condition':c('lock(&s->more); unlock(&s->more);'),
'sl_wake_mutex':c('wake_one(&s->m);'),
'sl_value':c('int x = (wake_one(&s->more), 1); j->sum = x;'),
'sl_in_if':c('lock(&s->m); if ((wait_on(&s->more, &s->m), 1)) j->sum = 1; unlock(&s->m);'),
'sl_copy':c('condition k = s->more; wake_one(&k);'),
'sl_inside':c('s->more.raw_[0] = 5;'),
'sl_bytes':c('memset(&s->more, 0, 8);'),
'sl_start':m('condition k = {{7}}; wake_one(&k);'),
'sl_guard':m('','struct gg { condition c; int n GUARDED(c); };'),
'sl_guarded':m('','struct gg { mutex m; condition c GUARDED(m); };'),
'sl_union':m('','struct gg { int k; union { condition c WHEN(k == 1); int p WHEN(k == 2); } u; };'),
'sl_union_mutex':m('','struct gg { int k; union { mutex m WHEN(k == 1); int p WHEN(k == 2); } u; };'),
'sl_union_deep':m('','struct in { mutex m; }; struct gg { int k; union { struct in m WHEN(k == 1); int p WHEN(k == 2); } u[2]; };'),
'sl_union_named':m('union uu { mutex m; int p; } u = {0}; u.p = 1;'),
'sl_const':c('look(s);',more='void look(const struct wq *s) { wake_one(&s->more); }'),
'sl_global_pointer':m('int a[2] = {0}; parallel(gw, a, 2);',GH+'static condition qc; void gw(int *x) { lock(&qm); int *p = ql.v; wait_on(&qc, &qm); if (p) *x = *p; unlock(&qm); }'),
'sl_name':m('int wait = 1; return wait_on;'),
'sl_job':m('condition k = {0}; struct kj a[2] = {{&k}, {&k}}; parallel(gw, a, 2);','struct kj { condition *c; }; void gw(struct kj *j) { condition *c = j->c; wake_one(c); }'),
}
A.PLAIN|={'sl_name','sl_swapped','sl_lock_condition','sl_wake_mutex'}
SW={'sl_index':c('lock(&s->m); if (s->l.n > 0) { if (j->id < 9) { unlock(&s->m); lock(&s->m); } s->l.n = 0; } j->sum = s->l.v[s->l.n]; unlock(&s->m);')}
RI={      # jobs that point into other jobs
'free_seen':m('struct mw j[2] = {0}; int *p OWNED = calloc(4, 4); if (!p) return 1; j[0] = (struct mw){p, 4, 0, 0}; const int *q = j[0].v; j[1] = (struct mw){0, 0, q, 0}; parallel(mwf, j, 2);','struct mw { int *v OWNED OPT COUNT(n); size_t n; const int *see OPT; int got; }; void mwf(struct mw *j) { if (j->see) j->got = *j->see; else free(TAKE(j->v)); }'),
'into_jobs':m('struct vj j[2] = {0}; j[0] = (struct vj){&j[1].x, 1}; parallel(vw, j, 2); return j[0].x;','struct vj { const int *p OPT; int x; }; void vw(struct vj *j) { if (j->p) j->x = *j->p; else j->x++; }'),
'into_owned':m('int *p OWNED = calloc(4, 4); if (!p) return 1; struct oj j[2] = {0}; j[0] = (struct oj){p, 4, 0, 0}; const int *q = j[0].v; j[1].x = 0; j[1] = (struct oj){0, 0, q + 2, 0}; parallel(vw, j, 2); struct oj a = TAKE(j[0]); free(a.v); return j[1].x;','struct oj { int *v OWNED OPT COUNT(n); size_t n; const int *p OPT; int x; }; void vw(struct oj *j) { if (j->p) j->x = *j->p; if (j->v) j->v[2] = 5; }'.replace('if (j->v) j->v[2] = 5;','if (j->v) j->v[one(2)] = 5;')),
}
R.update(RI); G.update(GW); R.update(RW); S.update(SW)
GT={
'until_end':(c('lock(&s->m); long long a = time_ms(), end = a + 60; while (!s->open && time_ms() < end) wait_until(&s->more, &s->m, end); unlock(&s->m); long long d = time_ms() - a; j->sum = d >= 60 && d < 2000;',TOTAL),'6'),
'until_woken':(c('if (j->id == 0) { lock(&s->m); s->open = 1; unlock(&s->m); wake_all(&s->more); return; } lock(&s->m); long long end = time_ms() + 20000; while (!s->open && time_ms() < end) wait_until(&s->more, &s->m, end); j->sum = s->open; unlock(&s->m);',TOTAL),'5'),
'until_past':(c('lock(&s->m); wait_until(&s->more, &s->m, 0); wait_until(&s->more, &s->m, -5); wait_until(&s->more, &s->m, time_ms() - 1); s->turn++; unlock(&s->m);','lock(&s.m); printf("%d\\n", s.turn); unlock(&s.m);'),'6'),
'until_far':(c('lock(&s->m); s->turn++; wake_all(&s->more); while (s->turn < 6) wait_until(&s->more, &s->m, 0x7fffffffffffffffLL); unlock(&s->m); j->sum = 1;',TOTAL),'6'),
'until_guarded':(c('lock(&s->m); s->open = 5; wait_until(&s->more, &s->m, time_ms() + s->open); unlock(&s->m); j->sum = 1;',TOTAL),'6'),
'until_many':(c('lock(&s->m); s->turn++; if (s->turn == 200) wake_all(&s->more); long long end = time_ms() + 20000; while (s->turn < 200 && time_ms() < end) wait_until(&s->more, &s->m, end); j->sum = s->turn == 200; unlock(&s->m);',TOTAL,n=200),'200'),
'time_forward':(m('long long a = time_ms(); int bad = 0; for (int i = 0; i < 100000; i++) { long long b = time_ms(); if (b < a) bad++; a = b; } printf("%d %d\\n", bad, a > 0);'),'0 1'),
}
RT={
'ut_pointer':c('lock(&s->m); int *p = s->l.v; wait_until(&s->more, &s->m, time_ms() + 5); if (p) *p = 1; unlock(&s->m);'),
'ut_local':c('lock(&s->m); struct ls *l = &s->l; while (!l->n) wait_until(&s->more, &s->m, time_ms() + 5); unlock(&s->m);'),
'ut_taken':c('zz(s);',more='void zz(struct wq *s) { lock(&s->m); struct nd *n OWNED = s->head; wait_until(&s->more, &s->m, 5); s->head = n; unlock(&s->m); }'),
'ut_not_locked':c('wait_until(&s->more, &s->m, 5);'),
'ut_guarded':c('lock(&s->m); wait_until(&s->more, &s->m, s2.open); unlock(&s->m);',more='static struct wq s2;'),
'ut_global':c('lock(&s->m); wait_until(&s->more, &s->m, plain); unlock(&s->m);'),
'ut_freed':c('int *p OWNED = calloc(1, 4); if (!p) return; free(p); lock(&s->m); wait_until(&s->more, &s->m, *p); unlock(&s->m);'),
'ut_double':c('lock(&s->m); wait_until(&s->more, &s->m, 5.5); unlock(&s->m);'),
'ut_value':c('lock(&s->m); int x = (wait_until(&s->more, &s->m, 5), 1); j->sum = x; unlock(&s->m);'),
'ut_order':c('lock(&s->m); wait_until(&s->m, &s->more, 5); unlock(&s->m);'),
'ut_void':c('int *p = time_ms(); (void)p;'),
}
A.PLAIN|={'ut_order','ut_void'}
G.update(GT); R.update(RT); S['ut_index']=c('int t[2] = {0}; lock(&s->m); wait_until(&s->more, &s->m, t[one(7)]); unlock(&s->m);')
# A whole struct as one value of a list: what its pointers lead to has to be seen. And parameters that no thread rule allows.
NP='struct np { int *x; }; struct ns { int *p COUNT(n); int n; }; struct no { struct ns in; int k; }; static int two[2] = {3, 4}; '
SUM='long t = 0; for (int i = 0; i < %s.n; i++) t += %s.p[i]; printf("%%ld\\n", t);'
HEAPS='int *p OWNED OPT = malloc(sizeof *p); if (!p) return 1; *p = 7; %s free(p); printf("%%d\\n", *a[0].x);'
G|={'whole_list':(m(SUM%('g','g'),NP+'static struct ns g = {two, 2};'),'7'),'whole_nested':(m(SUM%('g.in','g.in'),NP+'static struct no g = {{two, 2}, 1};'),'7'),'whole_after':(m('struct np b = {two + 1}; struct np a[1] = {{two}}; a[0] = b; printf("%d\\n", *a[0].x);',NP),'4')}
S|={'whole_length':m(SUM%('g','g'),NP+'static struct ns g = {two, 500000};')}
R|={'whole_global':m(SUM%('g','g'),NP+'static struct ns g = (struct ns){two, 500000};'),
'whole_global_nested':m(SUM%('g.in','g.in'),NP+'static struct no g = {(struct ns){two, 500000}, 1};'),
'whole_global_array':m(SUM%('g[1]','g[1]'),NP+'static struct ns g[2] = {{two, 2}, (struct ns){two, 500000}};'),
'whole_static':m('static const struct np g = (const struct np){two}; printf("%d\\n", *g.x);',NP),
'whole_local':m(HEAPS%'struct np a[1] = {(struct np){p}};',NP),
'whole_copy':m(HEAPS%'struct np b = {p}; struct np a[1] = {b};',NP),
'one_value':m('int *q = (int *){two}; printf("%d\\n", *q);',NP),'one_value_given':m('struct np b = {two}; b = (struct np){(int *){two}}; printf("%d\\n", *b.x);',NP),'one_value_call':m('int (*f)(int) = (int (*)(int)){one}; printf("%d\\n", f(1));'),
'atomic_param':m('',"int fa(_Atomic int a) { return a; }"),
'shared_param':m('',"int fs(struct sh a) { return a.limit; }")}
# What a function says of its result: asked where it is made, and gone by with what the function really got.
MK='int *mk(int k, int *q) OWNED OPT COUNT(k) { *q = 9; return calloc(k, sizeof(int)); } struct kn { int n, z; }; '
USE='int *p OWNED OPT = %s; if (p) printf("%%d\\n", p[%s]); free(p);'
AR='struct ar { int mem[64]; }; struct vv { int *p FROM(a) COUNT(cap); size_t n ATMOST(cap), cap; struct ar *a; }; int *grab(struct ar *a, size_t *cap, size_t n, size_t say) FROM(a) COUNT(*cap) UNSAFE { (void)n; *cap = say; return a->mem; } '
GR='struct ar a = {0}; struct vv s = {a.mem, %s, 9, &a}; s.p = grab(s.a, &s.cap, 4, %s); printf("%%d\\n", s.p[%s]);'
G|={'result_same':(m('int k = 3; '+USE%('mk(k, &k)','2'),MK),'0'),'result_member':(m('struct kn s = {3, 1}; '+USE%('mk(s.n, &s.n)','2'),MK),'0'),'result_other':(m('int k = 3, z = 0; '+USE%('mk(k, &z)','k - 1'),MK),'0'),
'gives_pointer':(m('int a[2] = {5, 6}; printf("%d\\n", *big(a, 1));','int *big(int *p COUNT(2), int i) FROM(p) GIVES(*it > 0) { return &p[i]; } '),'6'),
'regrow_fits':(m(GR%('1','9','8'),AR),'0')}
S|={'result_moved':m('int k = 3; '+USE%('mk(k, &k)','one(5)'),MK),'result_moved_member':m('struct kn s = {3, 1}; '+USE%('mk(s.n, &s.n)','one(5)'),MK),'result_moved_global':m('g = 3; '+USE%('mk(g, &g)','one(5)'),MK+'static int g; '),
'result_short':m('size_t n = 4294967296u + (size_t)argc + 3; '+USE%('ms(n)','n - 1'),'int *ms(int n) OWNED OPT COUNT(n) { return calloc(n, sizeof(int)); } '),
'count_short':m('int *p OWNED OPT = calloc(70000, 4); if (!p) return 1; printf("%d\\n", pk(p, 65534 + argc, 100000000)); free(p);','int pk(int *p COUNT(n), short n, int i) { return p[i]; } '),
'count_sign':m('int a[4] = {0}; printf("%d\\n", pk(a, 3, one(999)));','int pk(int *p COUNT((n - 5) / 2 > 100 ? 1000 : 1), size_t n, int i) { return p[i]; } '),
'with_short':m('static int a[70000]; printf("%d\\n", a[0] + in(70000, 40000 + argc));','int in(int n, short i WITH(i >= 0 && i < n)) { return n + i; } '),
'gives_moved':m('int k = argc + 7; static int a[10]; int i = low(k, &k); if (i < k) a[0] = 1; printf("%d\\n", a[i * 100]);','int low(int k, int *q) GIVES(it < k) { *q = 1; return 5; } '),
'gives_pointer_not':m('int a[2] = {5, 0}; printf("%d\\n", *big(a, 1));','int *big(int *p COUNT(2), int i) FROM(p) GIVES(*it > 0) { return &p[i]; } '),
'gives_null':m('int *p OWNED OPT = no(3); free(p);','int *no(int n) OWNED OPT COUNT(n) GIVES(it != 0) { return 0; } '),
'regrow_atmost':m(GR%('9','3','0'),AR),'regrow_past':m(GR%('1','4','one(5)'),AR)}
R|={'result_changes':m(USE%('ms(9)','8'),'int *ms(int n) OWNED OPT COUNT(n) { n = 2; return calloc(n, sizeof(int)); } '),
'result_aimed':m(USE%('ms(9)','8'),'int *ms(int n) OWNED OPT COUNT(n) { int *q = &n; *q = 2; int *p OWNED OPT = calloc(n, sizeof(int)); return p; } '),
'gives_changes':m('static int a[10]; printf("%d\\n", a[low(9)]);','int low(int k) GIVES(it < k) { k = 1000; return 900; } '),
'gone_grows':m('','struct gg { int n GROWS; }; '),'gone_fact':m('','struct gg { const int *v COUNT(n); int n; }; FACT(struct gg, v, e, e < n) '),'gone_in':m('','int gi(const int *v COUNT(3), const int *p IN(v)) { return *p + v[0]; } ')}
if __name__=='__main__':
    A.tool.ready()
    J=[('good',n,s,w) for n,(s,w) in G.items()]+[('refuse',n,s,0) for n,s in R.items()]+[('stop',n,s,0) for n,s in S.items()]
    J=[j for j in J if not sys.argv[1:] or j[1] in sys.argv[1:]]
    with ProcessPoolExecutor(8,initializer=A.head,initargs=(A.HEAD,)) as ex: X=list(ex.map(A.run,J))
    for ok,k,n,l in X:
        if not ok or sys.argv[1:] or k=='refuse' and '-r' in __import__('os').environ.get('SHOW',''): print('ok   ' if ok else 'WRONG',k,n,'|',l[:230])
    print(sum(x[0] for x in X),'of',len(X),f'right, {time.time()-T0:.0f} s')
    raise SystemExit(any(not x[0] for x in X))

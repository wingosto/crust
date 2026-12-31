"""qsort, strtok, memchr, strtod and its family, div: programs that must work as in plain C, and programs that must be refused or stopped.
Then the sort and the strtok that crust has for them, by themselves, with comparisons that contradict themselves and without memory.
    python tests5.py [names]"""
import re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tool
T0 = time.time(); N0 = '#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include "notes.h"\n'; H = N0
CI='static int cmp(const void *a, const void *b) { int x = *(const int *)a, y = *(const int *)b; return (x > y) - (x < y); }\n'
M=lambda b,g='':H+g+'int main(int argc, char **argv) { (void)argc; (void)argv; '+b+' return 0; }\n'
G={ # must work, same output as plain
'q_int':M('int v[] = {5, -3, 9, 1, 1, 0}; qsort(v, 6, sizeof v[0], cmp); for (int i = 0; i < 6; i++) printf("%d ", v[i]);',CI),
'q_sloppy':M('int v[] = {5, -3, 9}; qsort(v, 3, sizeof(int), cmp); for (int i = 0; i < 3; i++) printf("%d ", v[i]);','int cmp(const void *a, const void *b) { return *(int *)a - *(int *)b; }\n'),
'q_var':M('double v[] = {5, -3, 9}; qsort(v, 3, sizeof *v, &cmp); for (int i = 0; i < 3; i++) printf("%g ", v[i]);','static int cmp(const void *p, const void *q) { double *x = (double *)p, *y = (double *)q; return *x < *y ? -1 : *x > *y; }\n'),
'q_struct':M('struct p v[3] = {{"bo", 3}, {"al", 7}, {"cy", 1}}; qsort(v, 3, sizeof(struct p), by); for (int i = 0; i < 3; i++) printf("%s%d ", v[i].name, v[i].age); qsort(v, 3, sizeof *v, age); printf("%s", v[0].name);','struct p { char name[8]; int age; };\nstatic int age(const void *a, const void *b);\nstatic int by(const void *a, const void *b) { const struct p *x = a, *y = b; return strncmp(x->name, y->name, 8); }\nstatic int age(const void *a, const void *b) { return ((const struct p *)a)->age - ((const struct p *)b)->age; }\n'),
'q_owned':M('struct p *v = malloc(3 * sizeof *v); if (!v) return 1; for (int i = 0; i < 3; i++) v[i] = (struct p){strdup(i == 1 ? "a" : i ? "b" : "c"), i}; qsort(v, 3, sizeof *v, by); for (int i = 0; i < 3; i++) { if (v[i].s) printf("%s%d ", v[i].s, v[i].k); free((char *)TAKE(v[i].s)); } free(v);','struct p { const char *s OWNED OPT TEXT; int k; };\nstatic int by(const void *a, const void *b) { const struct p *x = a, *y = b; if (!x->s || !y->s) return 0; return strcmp(x->s, y->s); }\n'),
'q_cast':M('int v[] = {5, -3, 9}; qsort((void *)v, 3, sizeof(int), (int (*)(const void *, const void *))typed); printf("%d", v[0]);','static int typed(const int *a, const int *b) { return *a - *b; }\n'),
'q_big':M('int n = 100000; int *v = malloc((size_t)n * sizeof *v); if (!v) return 1; unsigned r = 1; for (int i = 0; i < n; i++) { r = r * 1103515245u + 12345u; v[i] = (int)(r >> 12) % 5000; } qsort(v, (size_t)n, sizeof *v, cmp); long long s = 0; for (int i = 0; i < n; i++) s = s * 3 + v[i]; for (int i = 1; i < n; i++) if (v[i - 1] > v[i]) printf("BAD"); printf("%lld", s); free(v);'.replace('long long s','unsigned long long s').replace('%lld','%llu'),CI),
'q_part':M('int v[] = {5, -3, 9, 1, 1, 0}; qsort(&v[2], 3, sizeof v[0], cmp); for (int i = 0; i < 6; i++) printf("%d ", v[i]);',CI),
'q_fn':M('int v[] = {3, 1, 2}; sort(v, 3); sort(v, 0); printf("%d%d%d", v[0], v[1], v[2]);',CI+'static void sort(int *v COUNT(n), size_t n) { qsort(v, n, sizeof *v, cmp); }\n'),
'tok':M('char s[] = "  one, two,,three "; for (char *p = strtok(s, " ,"); p; p = strtok(NULL, " ,")) printf("[%s]", p);'),
'tok_while':M('char s[40]; strcpy(s, "a=1;b=2"); char *p = strtok(s, "=;"); while (p != NULL) { printf("%s %zu|", p, strlen(p)); p = strtok(NULL, "=;"); } printf("%s", s);'),
'tok_param':M('char s[] = "x y z"; printf("%d", words(s));','static int words(char *line TEXT) { int n = 0; char *t = strtok(line, " "); while (t) { n++; t = strtok(NULL, " "); } return n; }\n'),
'tok_owned':M('char *s = strdup("k v"); if (!s) return 1; const char *k = strtok(s, " "); if (k) printf("%s", k); k = strtok(NULL, " "); if (k) printf("%s", k); k = strtok(NULL, " "); printf("%d", k == NULL); free(s);'),
'tok_empty':M('char s[] = ",,,"; char *p = strtok(s, ","); printf("%d", p == NULL); p = strtok(NULL, ","); printf("%d", p == NULL); char e[] = ""; (void)e;'),
'tok_other':M('char s[] = "a,b c"; char *p = strtok(s, ","); if (p) printf("%s", p); p = strtok(NULL, " "); if (p) printf("%s", p);'),
'tok_twice':M('for (int i = 0; i < 2; i++) { char s[] = "a b"; for (char *p = strtok(s, " "); p; p = strtok(NULL, " ")) printf("%s", p); }'),
'mem':M('char b[8] = "ab\\ncd"; char *p = memchr(b, 10, sizeof b); if (p) { *p = 0; printf("%s %d %s", b, (int)(p - b), p + 1); } if (!memchr(b, 120, 8)) printf("no");'),
'mem_step':M('const char *s = "a:b:c", *e = 0; size_t n = strlen(s); while ((e = memchr(s, 58, n))) { printf("%d ", (int)(e - s)); n -= (size_t)(e - s) + 1; s = e + 1; }'),
'mem_u':M('unsigned char b[4] = {1, 2, 3, 4}; const unsigned char *p = memchr(b, 3, 4); printf("%d", p ? p[1] : -1);'),
'num':M('const char *s = "12.5abc"; char *end; double d = strtod(s, &end); printf("%g [%s]", d, end); if (end == s) printf("none"); if (*end) printf("rest");'),
'num_loop':M('char s[] = "10 20 30x"; char *p = s, *e; long sum = 0; for (;;) { long v = strtol(p, &e, 10); if (e == p) break; sum += v; p = e; } printf("%ld [%s]", sum, p);'),
'num_self':M('const char *p = "1 2 3"; int n = 0; while (*p) { n += (int)strtol(p, (char **)&p, 10); } printf("%d", n);'),
'num_two':M('char *a, *b; const char *s = "7z", *t = "0x1fg"; printf("%ld %ld", strtol(s, &a, 10), strtol(t, &b, 16)); printf("%s%s", a, b);'),
'num_all':M('const char *s = "42x"; char *e; float f = strtof(s, &e); long double l = strtold(s, &e); unsigned long u = strtoul(s, &e, 0); long long q = strtoll(s, &e, 10); unsigned long long z = strtoull(s, &e, 8); printf("%g %g %lu %lld %llu %s", (double)f, (double)l, u, q, z, e); printf(" %g", strtod("1.5", NULL));'),
'num_arg':M('char *e; double d; if (argc < 2) { d = strtod("3.5kg", &e); if (*e != 0 && d > 3) printf("%s", e); }'),
'div':M('div_t d = div(17, 5); ldiv_t l = ldiv(-7, 2); lldiv_t q = lldiv(9, 4); printf("%d %d %ld %ld %lld %lld %d", d.quot, d.rem, l.quot, l.rem, q.quot, q.rem, div(9, 2).rem);'),
'num_mixed':M('char w[] = "1a"; const char *s = "2b"; char *e; long v = strtol(w, &e, 10); v += strtol(s, &e, 10); printf("%ld%s", v, e);'),
'num_write':M('char w[] = "12,34"; char *e; long v = strtol(w, &e, 10); *e = 0; printf("%ld %s", v, w);'),
'num_calls':M('char *a, *b; printf("%ld", add(strtol("3x", &a, 10), strtol("4yz", &b, 10))); printf("%s%s", a, b);','static long add(long x, long y) { return x * 10 + y; }\n'),
'num_errno':M('char *e; errno = 0; long long v = strtoll("99999999999999999999", &e, 10); printf("%d %d %d", errno == ERANGE, v > 0, *e);','#include <errno.h>\n'),
'num_while':M('const char *p = "1,2,3"; char *e; long n = 0; while (1) { n = n * 10 + strtol(p, &e, 10); if (*e != 44) break; p = e + 1; } printf("%ld", n);'),
'q_header':M('int v[] = {2, 1}; qsort(v, 2, sizeof *v, cmp); printf("%d", v[0]);','int cmp(const void *, const void *);\nstatic void other(int *w COUNT(2)) { qsort(w, 2, sizeof *w, cmp); }\n'+CI.replace('static ','')+'static void third(void) { int v[2] = {4, 3}; other(v); printf("%d", v[0]); }\nstatic void (*const all[])(void) = {third};\n').replace('(void)argv;','(void)argv; third(); (void)all;'),
'q_direct':M('int a = 3, b = 4; printf("%d", cmp(&a, &b));',CI),
'q_typedef':M('item v[2] = {{3}, {1}}; qsort(v, 2, sizeof(item), by); printf("%d", v[0].k);','typedef struct { int k; } item;\nstatic int by(const void *a, const void *b) { const item *x = a; const item *y = b; return x->k - y->k; }\n'),
'q_desc_text':M('struct w v[3] = {{"b", 1}, {"c", 2}, {"a", 3}}; qsort(v, 3, sizeof v[0], by); for (int i = 0; i < 3; i++) printf("%s%d", v[i].s, v[i].k);','struct w { const char *s TEXT; int k; };\nstatic int by(const void *a, const void *b) { return -strcmp(((const struct w *)a)->s, ((const struct w *)b)->s); }\n'),
'q_threads':M('int v[8] = {8, 7, 6, 5, 4, 3, 2, 1}; struct job j[2] = {0}; j[0] = (struct job){v, 4}; j[1] = (struct job){&v[4], 4}; parallel(work, j, 2); for (int i = 0; i < 8; i++) printf("%d", v[i]);','#include "parallel.h"\n'+CI+'struct job { int *v COUNT(n); size_t n; };\nstatic void work(struct job *j) { qsort(j->v, j->n, sizeof(int), cmp); }\n'),
'own_names':M('int memchr = 3, div = 4; char v[] = "a b"; printf("%d %s", memchr + div, my(v));','static const char *my(const char *strtok TEXT) FROM(strtok) TEXT { return strtok; }\n'),
'own_strtok':M('printf("%d", strtok2(3));','static int strtok2(int k) { return k; }\n'),
'o_fine':M('int i = 0, j = 3, v[4] = {4, 3, 2, 1}; const char *a = "ab", *b = "abc"; while (*a && *a++ == *b++) j++; if ((i = v[1]) > 0 && i < 4) j += v[i]; int k = (i = 2, i + 1), l = i++ ? i : 0; v[i - 1] = k; i = i + 1; i += j++; for (i = 0, j = 3; i < j; i++, j--) { int t = v[i]; v[i] = v[j]; v[j] = t; } printf("%d %d %d %d %s", v[0], v[1], k, l, a);'),
'mem_part':M('char w[] = "ab 12"; char *p = memchr(w, 32, strlen(w)); if (p) printf("%s %ld", p, strtol(p, NULL, 10)); p = memchr(w + 1, 98, 1); if (p) printf("%s", p); p = memchr(w, 97, 1); if (p) printf("%c", p[4]);'),
}
B={ # refused, or stopped, with this in the message
'q_too_many':(M('int v[3] = {3, 2, 1}; qsort(v, 9, sizeof v[0], cmp); return v[0];',CI),'fewer elements'),
'q_size':(M('int v[4] = {3, 2, 1}; qsort(v, 2, 8, cmp); return v[0];',CI),''),
'q_type':(M('long long v[3] = {3, 2, 1}; qsort(v, 3, sizeof v[0], cmp);',CI),'compares something else'),
'q_const':(M('static const int v[3] = {3, 2, 1}; qsort((void *)v, 3, sizeof v[0], cmp);',CI),'const'),
'q_vague':(M('int v[3] = {3, 2, 1}; qsort(v, 3, sizeof v[0], c2);','static int c2(const void *a, const void *b) { return a != b; }\n'),'needs a function'),
'q_out':(M('int v[3] = {3, 2, 1}; qsort(v, 3, sizeof v[0], c2);','static int c2(const void *a, const void *b) { const int *x = a, *y = b; return x[1] - y[0]; }\n'),''),
'q_write':(M('int v[3] = {3, 2, 1}; qsort(v, 3, sizeof v[0], c2);','static int c2(const void *a, const void *b) { int *x = (int *)a; *x = 4; return *(int *)b; }\n'),'const'),
'q_free':(M('g.v = calloc(3, sizeof(int)); g.n = 3; if (!g.v) return 1; qsort(g.v, g.n, sizeof(int), c2); free(TAKE(g.v));','static struct g { int *v OWNED OPT COUNT(n); size_t n; } g;\nstatic int c2(const void *a, const void *b) { g.n = 0; free(TAKE(g.v)); return *(const int *)a - *(const int *)b; }\n'),''),
'q_free2':(M('int *v = calloc(3, sizeof(int)); if (!v) return 1; g = (struct g){v, 3}; int *w = g.v; if (w) qsort(w, 3, sizeof(int), c2);','static struct g { int *v OWNED OPT COUNT(n); size_t n; } g;\nstatic void wipe(void) { free(g.v); g = (struct g){0}; }\nstatic int c2(const void *a, const void *b) { wipe(); return *(const int *)a - *(const int *)b; }\n'),'uses globals'),
'q_stale':(M('struct p v[2] = {0}; v[0] = (struct p){strdup("b")}; v[1] = (struct p){strdup("a")}; const char *k = v[0].s; qsort(v, 2, sizeof *v, by); free((char *)TAKE(v[1].s)); if (k) puts(k); free((char *)TAKE(v[0].s));','struct p { const char *s OWNED OPT TEXT; };\nstatic int by(const void *a, const void *b) { const struct p *x = a, *y = b; return x->s && y->s ? strcmp(x->s, y->s) : 0; }\n'),'taken out'),
'q_ptr':(M('int v[3] = {3, 2, 1}; int (*f)(const void *, const void *) = cmp; qsort(v, 3, sizeof v[0], f);',CI),''),
'q_keep':(M('int v[3] = {3, 2, 1}; qsort(v, 3, sizeof v[0], c2);','static const int *last;\nstatic int c2(const void *a, const void *b) { last = a; return *(const int *)a - *(const int *)b; }\n'),''),
'tok_freed':(M('char *s = strdup("k v"); if (!s) return 1; char *k = strtok(s, " "); free(s); k = strtok(NULL, " "); if (k) puts(k);'),'freed'),
'tok_use':(M('char *s = strdup("k v"); if (!s) return 1; char *k = strtok(s, " "); free(s); if (k) puts(k);'),'freed'),
'tok_literal':(M('char *p = strtok("a b", " "); if (p) puts(p);'),'variable'),
'tok_const':(M('const char *s = "a b"; char *p = strtok(s, " "); if (p) puts(p);'),'const'),
'tok_alone':(M('char *p = strtok(NULL, " "); if (p) puts(p);'),'same function'),
'tok_two':(M('char a[] = "a b", b[] = "c d"; char *p = strtok(a, " "); p = strtok(b, " "); p = strtok(NULL, " "); if (p) puts(p);'),'two texts'),
'tok_moves':(M('char a[] = "a b"; char *s = a; char *p = strtok(s, " "); s = s + 1; p = strtok(NULL, " "); if (p) puts(p);'),'changes'),
'tok_nozero':(M('char s[3] = {97, 98, 99}; char *p = strtok(s, " "); if (p) puts(p);'),'zero'),
'tok_local':(H+'static char *f(void) FROM(0) OPT TEXT { char s[] = "a b"; return strtok(s, " "); }\nint main(void) { const char *p = f(); if (p) puts(p); return 0; }\n',''),
'mem_far':(M('char b[4] = "abc"; char *p = memchr(b, 99, 9); if (p) *p = 0;'),'fewer elements'),
'mem_past':(M('char b[4] = "abc"; char *p = memchr(b, 99, 4); if (p) p[argc + 1] = 1;'),'out of bounds'),
'mem_const':(M('static const char b[4] = "abc"; char *p = memchr(b, 99, 4); if (p) *p = 1;'),'const'),
'mem_freed':(M('char *b = calloc(4, 1); if (!b) return 1; char *p = memchr(b, 0, 4); free(b); if (p) *p = 1;'),'freed'),
'mem_null':(M('char b[4] = "abc"; char *p = memchr(b, 120, 4); *p = 1;'),''),
'num_const':(M('const char *s = "12x"; char *e; strtol(s, &e, 10); *e = 0;'),'const'),
'num_freed':(M('char *s = strdup("12x"); if (!s) return 1; char *e; long v = strtol(s, &e, 10); free(s); printf("%ld%s", v, e);'),'freed'),
'num_base':(M('const char *s = "12x"; char *e; long v = strtol(s, &e, 99 + argc); printf("%ld%s", v, e);'),''),
'num_far':(M('const char *s = "12x"; char *e; long v = strtol(s, &e, 10); printf("%ld%c", v, e[argc + 1]);'),'out of bounds'),
'num_nozero':(M('char s[2] = {49, 50}; char *e; long v = strtol(s, &e, 10); printf("%ld%s", v, e);'),'zero'),
'num_wrong':(M('char e = 0; long v = strtol("1", &e, 10); printf("%ld", v); (void)e;'),''),
'div_zero':(M('printf("%d", div(5, argc - 1).quot);'),'does not allow'),
'num_member':(M('struct r x = {"5+6"}; long a = strtol(x.at, (char **)&x.at, 10); printf("%ld%c", a, x.at[0]);','struct r { const char *at TEXT; };\n') ,'written in the program'),
'q_race':(M('int v[4] = {4, 3, 2, 1}; struct job j[2] = {0}; j[0] = (struct job){v, 2}; j[1] = (struct job){&v[2], 2}; parallel(work, j, 2); printf("%d", v[0]);','#include "parallel.h"\nstatic int seen;\nstatic int c2(const void *a, const void *b) { seen++; return *(const int *)a - *(const int *)b; }\nstruct job { int *v COUNT(n); size_t n; };\nstatic void work(struct job *j) { qsort(j->v, j->n, sizeof(int), c2); }\n'),'seen'),
'q_overlap':(M('int v[4] = {4, 3, 2, 1}; struct job j[2] = {0}; j[0] = (struct job){v, 3}; j[1] = (struct job){&v[2], 2}; parallel(work, j, 2); printf("%d", v[0]);','#include "parallel.h"\n'+CI+'struct job { int *v COUNT(n); size_t n; };\nstatic void work(struct job *j) { qsort(j->v, j->n, sizeof(int), cmp); }\n'),'stopped'),
'q_two_types':(M('int v[2] = {2, 1}; qsort(v, 2, sizeof *v, c2);','static int c2(const void *a, const void *b) { const int *x = a; const double *y = b; return *x > *y; }\n'),''),
'q_no_body':(M('int v[2] = {2, 1}; qsort(v, 2, sizeof *v, c2);','int c2(const void *a, const void *b);\n'),'same file'),
'q_freed':(M('int *v = calloc(2, sizeof *v); if (!v) return 1; free(v); qsort(v, 2, sizeof *v, cmp);',CI),'freed'),
'q_null':(M('int *v = argc > 5 ? calloc(2, 4) : 0; qsort(v, 2, sizeof *v, cmp); free(v);',CI),'fewer elements'),
'q_negative':(M('int v[2] = {2, 1}; qsort(v, (size_t)(argc - 2), sizeof *v, cmp);',CI),'fewer elements'),
'tok_scope':(M('{ char s[] = "a b"; char *p = strtok(s, " "); if (p) puts(p); } char *q = strtok(NULL, " "); if (q) puts(q);'),''),
'tok_shadow':(M('for (int i = 0; i < 2; i++) { if (!i) { char s[9] = "a b c d"; char *p = strtok(s, " "); if (p) puts(p); } else { char s[2] = "x"; char *p = strtok(NULL, " "); if (p) puts(p); } }'),'changes'),
'tok_return':(H+'static char *f(char *s TEXT) OPT TEXT { return strtok(s, " "); }\nint main(void) { char s[] = "a b"; const char *p = f(s); if (p) puts(p); return 0; }\n','OWNED'),
'mem_zero':(M('char b[4] = "abc"; char *p = memchr(b, 97, (size_t)(argc - 2)); if (p) puts("x");'),'fewer elements'),
'mem_int':(M('int b[4] = {1}; int *p = memchr(b, 1, sizeof b); if (p) *p = 1;'),'array of char'),
'mem_self':(M('char b[4] = "abc"; char *p = b; p = memchr(p, 99, 4); if (p) { p = memchr(p, 0, 3); if (p) puts("x"); }'),'fewer elements'),
'num_opt':(M('const char *s = argc > 5 ? "1" : NULL; char *e; long v = strtol(s, &e, 10); printf("%ld%s", v, e);'),'zero'),
'num_effect':(M('const char *s[2] = {"1", "2"}; int i = 0; char *e; long v = strtol(s[i++], &e, 10); printf("%ld%s", v, e);'),'side effects'),
'ldiv_zero':(M('printf("%ld", ldiv(5, argc - 1).rem);'),'does not allow'),
'num_twice':(M('const char *s = "1 2 3"; char *e; long v = strtol(s, &e, 10) + strtol(s + 2, &e, 10); printf("%ld%s", v, e);'),'which comes first'),
'num_chain':(M('const char *s = "1 2 3"; long v = strtol(s, (char **)&s, 10) + strtol(s, (char **)&s, 10); printf("%ld%s", v, s);'),'which comes first'),
'num_uses':(M('const char *s = "1 2 3"; long v = strtol(s, (char **)&s, 10) + s[4]; printf("%ld%s", v, s);'),'which comes first'),
'num_index':(M('const char *s = "1 2 3"; int v[3] = {0}; char *e = 0; v[strtol(s, &e, 10)] = e[0]; printf("%d", v[1]);'),''),
'num_two_args':(M('const char *s = "1 2 3"; char *e; printf("%ld %ld%s", strtol(s, &e, 10), strtol(s + 2, &e, 10), e);'),'which comes first'),
'num_owner':(M('char *e = malloc(4); const char *s = "1"; long v = strtol(s, &e, 10); printf("%ld", v); free(e);'),''),
'num_block':(M('char *e = 0; { char w[4] = "12"; long v = strtol(w, &e, 10); printf("%ld", v); } if (e) puts(e);'),''),
'num_global':(M('char w[4] = "12"; long v = strtol(w, &g, 10); printf("%ld", v); if (g) puts(g);','static char *g;\n'),'global'),
'q_change':(M('for (int i = 0; i < 3; i++) v[i] = (struct p){strdup("a")}; qsort(v, 3, sizeof *v, by); for (int i = 0; i < 3; i++) free((char *)TAKE(v[i].s));','struct p { const char *s OWNED OPT TEXT; };\nstatic struct p v[3];\nstatic int by(const void *a, const void *b) { const struct p *x = a, *y = b; free((char *)TAKE(v[0].s)); return x->s && y->s ? strcmp(x->s, y->s) : 0; }\n'),'uses globals'),
'q_change2':(M('for (int i = 0; i < 3; i++) v[i] = (struct p){strdup("a")}; qsort(v, 3, sizeof *v, by); for (int i = 0; i < 3; i++) free((char *)TAKE(v[i].s));','struct p { const char *s OWNED OPT TEXT; };\nstatic struct p v[3];\nstatic void wipe(void) { free((char *)TAKE(v[0].s)); }\nstatic int by(const void *a, const void *b) { const struct p *x = a, *y = b; if (x == y) return 0; wipe(); return 1; }\n'),'uses globals'),
'q_struct_part':(M('struct p v[2] = {{{1, 2}}, {{3, 4}}}; qsort(v, 2, sizeof *v, c2); printf("%d", v[0].k[0]);','struct p { int k[2]; };\nstatic int c2(const void *a, const void *b) { const struct p *x = a, *y = b; int i = x->k[0] + 5; return x->k[i] - y->k[0]; }\n'),'out of bounds'),
'q_long_way':(M('int v[2][2] = {{1, 2}, {3, 4}}; qsort(v, 2, sizeof v[0], c2); printf("%d", v[0][0]);','static int c2(const void *a, const void *b) { const int *x = a, *y = b; return x[1] - y[1]; }\n'),'something else'),
'q_pointers':(M('const char *v[2] = {"b", "a"}; qsort(v, 2, sizeof *v, c2); puts(v[0]);','static int c2(const void *a, const void *b) { return strcmp(*(const char *const *)a, *(const char *const *)b); }\n'),''),
'tok_nested':(M('char a[] = "a b"; for (char *p = strtok(a, " "); p; p = strtok(NULL, " ")) { char b[] = "c;d"; char *q = strtok(b, ";"); if (q) puts(q); }'),'two texts'),
'tok_both':(M('char a[] = "a b c"; const char *p = 0, *q = 0; strtok(a, " "); if ((p = strtok(NULL, " ")) && (q = strtok(NULL, " "))) printf("%s%s%c", p, q, q[argc + 4]);'),'out of bounds'),
'mem_two':(M('char b[4] = "abc"; char *p; int n = ((p = memchr(b, 99, 4)) != 0) + p[3]; printf("%d", n);'),''),
'mem_static':(M('char *p = find(argc); if (p) puts(p);','static char *find(int c) { char b[4] = "abc"; return memchr(b, c, 4); }\n'),''),
'o_call':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; printf("%d", at(s, 8, 5) + sub(s = m.two));','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),'which comes first'),
'o_call2':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; printf("%d", ((s = m.two) != 0) + at(s, 8, 5));','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),'which comes first'),
'o_len':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; s = m.two; n = 2; printf("%d", at(s, n, 5) + (int)(n = 8));','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),'which comes first'),
'o_star':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; *s = (s = 0, 5);','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),'which comes first'),
'o_member':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; e->k = (e = 0, 5);','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),' expression '),
'o_member2':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; printf("%d", e->k + (e = 0, 5));','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),'which comes first'),
'o_plus':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; e->k += (e = 0, 5);','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),' expression '),
'o_print':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; printf("%d %d", *s, (s = 0, 1));','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),'which comes first'),
'o_twice':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; int i = 0; printf("%d %d", i++, i++);','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),'which comes first'),
'o_list':(M('int *s = m.big; size_t n = 8; struct k kk = {3}, *e = &kk; (void)s; (void)n; (void)e; int i = 0; int v[2] = {i++, i}; printf("%d", v[0]);','static struct { int big[8], two[2], guard[8]; } m = {{1, 2, 3, 4, 5, 6, 7, 8}, {-1, -2}, {99, 99, 99, 99, 99, 99, 99, 99}};\nstatic int at(int *v COUNT(n), size_t n, size_t i) { return i < n ? v[i] : 0; }\nstatic int sub(int *p OPT) { return p != 0; }\nstruct k { int k; };\nstatic size_t gn = 2;\nstatic int bump(void) { gn = 8; return 0; }\n'),'which comes first'),
'mem_effect':(M('char w[] = "ab 12"; char *s = w; char *p = memchr(s++, 97, 2); if (p) puts(p); puts(s);'),''),
'mem_part_far':(M('char w[8] = "ab 12"; char *p = memchr(w + 1, 98, 1); if (p) printf("%d", p[argc + 6]);'),'out of bounds'),
}
S_ = (Path(tool.__file__).parent.parent / 'src' / 'special.h').read_text(encoding='utf-8')
def helper(n):
    b=S_[S_.index('char '+n+'[] =')+len('char '+n+'[] ='):]; out=''
    for l in b.split('\n'):
        m=re.match(r'\s*"((?:\\.|[^"\\])*)"(;?)',l)
        if m: out+=m[1].encode().decode('unicode_escape')
        if m and m[2]: break
    return out
HELPERS = ('#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <time.h>\n'
'static int no_memory; static char *block; static size_t blocks;\n'
'static void *my_malloc(size_t n) { if (no_memory) return 0; block = malloc(n + 64); blocks = n; memset(block + n, 0x5a, 64); return block; }\n'
'static void my_free(void *p) { for (int i = 0; i < 64; i++) if (block[blocks + i] != 0x5a) { puts("OVERRUN of the copy"); exit(1); } free(p); }\n'
+helper('SORT_HELP').replace('__builtin_malloc','my_malloc').replace('__builtin_free','my_free')+helper('TOKEN_HELP')+r'''
static unsigned x = 12345; static unsigned rnd(void) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x; }
static int mode; static char *lo, *hi, *blo; static size_t zz;
static int cmp(const void *a, const void *b) {
    const unsigned char *p = a, *q = b;
    int in = (char *)p >= lo && (char *)p + zz <= hi || !no_memory && (char *)p >= block && (char *)p + zz <= block + blocks, on = (char *)q >= lo && (char *)q + zz <= hi || !no_memory && (char *)q >= block && (char *)q + zz <= block + blocks;
    if (!in || !on) { puts("compares outside"); exit(1); }
    if (mode == 1) return (int)rnd() ; if (mode == 2) return 1; if (mode == 3) return -1; if (mode == 4) return 0;
    return *p - *q;
}
int main(void) {
    static const size_t Z[] = {1, 2, 3, 4, 7, 8, 12, 16, 24, 40, 100}; long runs = 0;
    for (int round = 0; round < 60000; round++) {
        size_t z = Z[rnd() % 11], n = rnd() % (round % 50 ? 40 : 700); mode = rnd() % 6; if (mode > 4) mode = 0; no_memory = rnd() % 3 == 0; zz = z;
        char *raw = malloc(n * z + 32), *v = raw + 16; memset(raw, 0x77, n * z + 32); long long sum = 0, sum2 = 0;
        for (size_t i = 0; i < n; i++) { unsigned k = rnd(); for (size_t j = 0; j < z; j++) v[i * z + j] = (char)(k * (j + 1) >> 8); unsigned h = 0; for (size_t j = 0; j < z; j++) h = h * 31 + (unsigned char)v[i * z + j]; sum += h; }
        lo = v; hi = v + n * z; crust_sort_(v, n, z, cmp); runs++;
        for (int i = 0; i < 16; i++) if (raw[i] != 0x77 || raw[n * z + 16 + i] != 0x77) { puts("OVERRUN"); return 1; }
        for (size_t i = 0; i < n; i++) { unsigned h = 0; for (size_t j = 0; j < z; j++) h = h * 31 + (unsigned char)v[i * z + j]; sum2 += h; if (!mode && i && (unsigned char)v[(i - 1) * z] > (unsigned char)v[i * z]) { puts("NOT SORTED"); return 1; } }
        if (sum != sum2) { puts("LOST ELEMENTS"); return 1; }
        free(raw);
    }
    long toks = 0;
    for (int round = 0; round < 300000; round++) {      /* the same as the real strtok, also with other separators each time */
        char a[24], b[24], d[4]; size_t n = rnd() % 23, t[2] = {0}; for (size_t i = 0; i < n; i++) a[i] = "ab ,;\xff"[rnd() % 6]; a[n] = 0; memcpy(b, a, 24);
        for (int k = 0; k < 12; k++) {
            int dn = rnd() % 4; for (int i = 0; i < dn; i++) d[i] = " ,;\xff"[rnd() % 4]; d[dn] = 0;
            char *p = k ? crust_tok2_(t, a, d) : crust_tok1_(t, a, d), *q = strtok(k ? 0 : b, d); toks++;
            if (!p != !q || p && (p - a != q - b || strcmp(p, q))) { printf("strtok differs %d\n", k); return 1; }
            if (!p) break;
        }
    }
    for (int round = 0; round < 300000; round++) {      /* and when the text is overwritten in between: never outside, always with a zero */
        char raw[40]; memset(raw, 0x77, 40); char *a = raw + 8; size_t n = rnd() % 20, t[2] = {0}; for (size_t i = 0; i < n; i++) a[i] = "ab ,"[rnd() % 4]; a[n] = 0;
        for (int k = 0; k < 9; k++) { char *p = k ? crust_tok2_(t, a, " ,") : crust_tok1_(t, a, " ,"); if (p && (p < a || p > a + n || !memchr(p, 0, (size_t)(a + n + 1 - p)))) { puts("strtok outside"); return 1; } for (int i = 0; i < 3; i++) a[rnd() % (n + 1)] = "ab ,"[rnd() % 4]; }
        for (int i = 0; i < 8; i++) if (raw[i] != 0x77 || a[n + 1 + i] != 0x77) { puts("strtok wrote outside"); return 1; }
    }
    printf("%ld sorts, %ld strtok calls: all right\n", runs, toks); return 0;
}
''')
def run(a, **k):
    try: r = subprocess.run(a, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=100, **k); return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired: return -1, 'TIMEOUT', ''
def one(n, G=G, B=B):
    good = n in G; text, want = (G[n], '') if good else B[n]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        (Path(d) / 'a.c').write_text(text, encoding='utf-8'); x = str(Path(d) / 'a.exe')
        c, o, e = run([tool.EXE, 'a.c', '-o', x, '-O2'], cwd=d); no = 'NOT SAFE' in o
        if good:
            g = run(['gcc', '-w', '-O2', '-pthread', *tool.INC, 'a.c', '-o', 'p.exe'], cwd=d); p = run([str(Path(d) / 'p.exe')]) if not g[0] else g
            if no or c: return False, n, 'REFUSED ' + o[:500] + e[:300]
            r = run([x]); return r[0] == 0 and r[1] == p[1] and p[0] == 0, n, f'{r} plain {p}'
        if no: return want in o and want != 'stopped' and 'tool uses' not in o, n, 'refused: ' + o.split('\nNOT')[0][:260]
        if not Path(x).exists(): return False, n, f'crust itself failed: {c} {o[:400]} {e[:600]}'
        r = run([x]); return r[0] != 0 and 'stopped' in r[2] and want in r[2], n, f'ran {r[0]} {r[1][:60]!r} {r[2].strip()[:160]}'
def helpers(o):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        (Path(d) / 'h.c').write_text(HELPERS, encoding='utf-8'); x = str(Path(d) / 'h.exe'); g = run(['gcc', '-w', o, 'h.c', '-o', x], cwd=d)
        r = run([x]) if not g[0] else g; return r[0] == 0 and 'all right' in r[1], 'helpers' + o, r[1][:200] + r[2][:300]
def main(G, B, args, own):
    tool.ready(); names = [n for n in [*G, *B] if not args or n in args]
    with ThreadPoolExecutor(6) as ex: L = [ex.submit(helpers, o) for o in ('-O0', '-O3') if own and not args]; X = list(ex.map(lambda n: one(n, G, B), names)) + [f.result() for f in L]
    for ok, n, t in X:
        if not ok or args: print('ok   ' if ok else 'WRONG', n, '|', t)
    print(sum(bool(x[0]) for x in X), 'of', len(X), f'right, {time.time() - T0:.0f} s'); return any(not x[0] for x in X)
if __name__ == '__main__': raise SystemExit(main(G, B, sys.argv[1:], 1))

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"
#ifndef WHICH
#define WHICH 0
#endif
struct s { const char *t OWNED OPT TEXT; const char *k TEXT; }; struct o { const char *t OWNED TEXT; };
static char *copy(const char *s TEXT) OWNED OPT TEXT { size_t n = strlen(s) + 1; char *p OWNED = malloc(n); if (!p) return 0; memcpy(p, s, n); return p; }
static size_t len(const char *s TEXT) { return strlen(s); }
static size_t maybe(const char *s OPT TEXT) { if (!s) return 0; return strlen(s); }
size_t a1(const struct s *x) { return len(x->k) + maybe(x->t); }                     /* only null can be wrong */
size_t a2(const struct s *x) { return strlen(x->t); }                               /* can be null: a check */
int a3(struct s *x) { x->t = copy("abc"); return x->t != 0; }                       /* copy() says it is TEXT */
char *a4(const struct s *x) OWNED OPT TEXT { return copy(x->k); }
size_t a5(int c) { return len(c ? "a" : "bc"); }
size_t b1(char *p COUNT(n), size_t n) { return strlen(p); }                         /* one search, and it has to find a zero */
size_t b2(const struct s *x) { return len(x->k + 1); }                              /* may be past the zero */
size_t b3(void) { char b[4]; memset(b, 'x', 4); return len(b); }
size_t b4(char *q COUNT(4)) { const char *p = q; size_t n = strlen(p); memset(q, 'x', 4); return n + len(p); }
char *b5(void) OWNED OPT TEXT { char *p OWNED = malloc(2); if (!p) return 0; p[0] = p[1] = 'x'; return p; }
int b6(struct s *x) { char *p OWNED = malloc(1); if (!p) return 0; p[0] = 'x'; x->t = p; return 1; }
int b7(void) { char *p OWNED = copy("a"); if (!p) return 0; p[1] = 'x'; struct s x = {p, "b"}; int k = x.t != 0; free((char *)TAKE(x.t)); return k; }
size_t b8(char *s TEXT) { s[strlen(s)] = 'x'; return len(s); }
int main(int argc, char **argv)
{
    struct s x = {copy("hello"), "world"}, y = {0}; char b[4] = "ab"; int k = argc > 1 ? atoi(argv[1]) : WHICH;
    if (k == 1) printf("%zu\n", a2(&y)); if (k == 2) printf("%zu\n", a1(&y)); if (k == 3) { b[2] = 'x'; b[3] = 'x'; printf("%zu\n", b1(b, 4)); }
    if (k == 4) { char *p OWNED = b5(); free(p); } if (k == 5) printf("%zu\n", b3()); if (k == 6) printf("%zu\n", b4(b)); if (k == 7) b6(&x); if (k == 8) b7(); if (k == 9) printf("%zu\n", b8(b)); if (k == 10) { struct s e = {0, ""}; printf("%zu\n", b2(&e) + b2(&e)); }
    if (k == 12) printf("%zu\n", b1(b, 0));                                          /* nothing there, so no last one either */
    if (k == 11) { struct s e = {0, ""}; const char *z = e.k + 1; printf("%zu\n", strlen(z)); }
    char *c OWNED = a4(&x); printf("%zu %zu %d %zu %zu %zu %s\n", a1(&x), a2(&x), a3(&y), a5(0), b1(b, 4), b2(&x), c ? c : "");
    free(c); free((char *)TAKE(x.t)); free((char *)TAKE(y.t)); return 0;
}

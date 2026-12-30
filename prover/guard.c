/* For attack.py: every allocation ends at a page that may not be touched, and freed memory is never used again. */
#define _GNU_SOURCE
#include "system.h"
#define MAX 100000
static struct { char *p; size_t n; int live; } a[MAX]; static int used; static big_lock big;
static void bad(const char *m) { fprintf(stderr, "HOLE %s\n", m); fflush(stderr); END_NOW(77); }
static void *get(size_t n)
{
    if (n > ((size_t)1 << 28) || used >= MAX) return 0;
    size_t g = PAGE, room = (n + g - 1) / g * g; char *b = pages(room + g); if (!b) return 0;
    close_pages(b + room, g);
    char *p = b + room - n; memset(p, 0xA5, n); a[used].p = p; a[used].n = n; a[used++].live = 1; return p;
}
#define ONE(T, e) TAKE_BIG(); T r = e; GIVE_BIG(); return r
void *__wrap_malloc(size_t n) { ONE(void *, get(n)); }
void *__wrap_calloc(size_t x, size_t y) { size_t n; if (__builtin_mul_overflow(x, y, &n)) return 0; void *p = __wrap_malloc(n); if (p) memset(p, 0, n); return p; }
int guard_has(void *q) { char *p = q; int r = 0; TAKE_BIG(); for (int i = 0; i < used && !r; i++) r = p >= a[i].p && p < a[i].p + a[i].n; GIVE_BIG(); return r; }
#ifdef RACE
extern void race_free(void *, size_t);
#else
#define race_free(p, n) ((void)0)
#endif
static int find(void *p) { for (int i = used; i-- > 0;) if (a[i].p == p && a[i].live) return i; return -1; }
void __wrap_free(void *p) { if (!p) return; TAKE_BIG(); int i = find(p); if (i < 0) bad("free of something that is not there"); size_t n = a[i].n; GIVE_BIG(); race_free(p, n); TAKE_BIG(); if (!a[i].live) bad("free of something that is not there"); a[i].live = 0; close_pages(p, a[i].n); GIVE_BIG(); }
void *__wrap_realloc(void *p, size_t n) { if (!p) return __wrap_malloc(n); TAKE_BIG(); int i = find(p); GIVE_BIG(); if (i < 0) bad("realloc of something that is not there"); if (!n) { __wrap_free(p); return 0; } void *q = __wrap_malloc(n); if (q) { memcpy(q, p, n < a[i].n ? n : a[i].n); __wrap_free(p); } return q; }
char *__wrap_strdup(const char *s) { size_t n = strlen(s) + 1; char *p = __wrap_malloc(n); if (p) memcpy(p, s, n); return p; }
#ifdef _WIN32
#define __wrap_size __wrap__msize
#else
#define __wrap_size __wrap_malloc_usable_size
#endif
size_t __wrap_size(void *p) { TAKE_BIG(); int i = find(p); GIVE_BIG(); if (i < 0) bad("size of something that is not there"); return a[i].n; }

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
#ifndef _WIN32
/* Both end a program in the same way here: a full stack, which is a clean stop, and memory that is not its own. The address tells which. */
#include <signal.h>
#include <stdlib.h>
static __thread uintptr_t low;
static void say(const char *m) { if (write(2, m, strlen(m))) {} }
static void fault(int s, siginfo_t *i, void *x) { uintptr_t p = (uintptr_t)i->si_addr; (void)s; (void)x; if (p >= low - (1 << 21) && p < low + (1 << 21)) { say("stopped: the stack is full\n"); END_NOW(80); }
    char t[] = "HOLE touched 0000000000000000\n"; for (int k = 28; k > 12; k--, p >>= 4) t[k] = "0123456789abcdef"[p & 15]; say(t); END_NOW(77); }
void guard_thread(void) {      /* each thread needs its own: a handler has no room on a full stack */
    uintptr_t high; if (low) return; my_stack(&low, &high); stack_t o = {0}; o.ss_sp = pages(65536); o.ss_size = 65536; if (o.ss_sp) sigaltstack(&o, 0);
}
__attribute__((constructor)) static void watch(void) {
    guard_thread();
    struct sigaction a; memset(&a, 0, sizeof a); a.sa_sigaction = fault; a.sa_flags = SA_SIGINFO | SA_ONSTACK; sigaction(SIGSEGV, &a, 0); sigaction(SIGBUS, &a, 0);
}
#else
void guard_thread(void) { static __thread int done; ULONG n = 1 << 16; if (!done) SetThreadStackGuarantee(&n); done = 1; }      /* room to say that the stack is full, which takes more on new processors */
__attribute__((constructor)) static void watch(void) { guard_thread(); }
#endif

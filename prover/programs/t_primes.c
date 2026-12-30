#include "parallel.h"
#include <stdio.h>
/* Threads take the next number from an _Atomic counter, and add to totals that a mutex guards. */
struct shared { mutex m; long count GUARDED(m); long last[10] GUARDED(m); atomic_int next; const int end; };
struct job { struct shared *s; };
static int prime(int n) { if (n < 2) return 0; for (int d = 2; d * d <= n; d++) if (n % d == 0) return 0; return 1; }
static void work(struct job *j)
{
    struct shared *s = j->s;
    for (;;) {
        int from = atomic_fetch_add(&s->next, 1000); if (from >= s->end) return;
        for (int n = from; n < from + 1000 && n < s->end; n++)
            if (prime(n)) { lock(&s->m); s->count++; s->last[n % 10]++; unlock(&s->m); }
    }
}
int main(void)
{
    struct shared s = {.end = 6000000}; struct job j[16] = {0};
    for (int i = 0; i < 16; i++) j[i] = (struct job){&s};
    parallel(work, j, 16);
    lock(&s.m); printf("%ld %ld\n", s.count, s.last[7]); unlock(&s.m); return 0;
}

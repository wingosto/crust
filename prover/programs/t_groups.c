/* Many threads put numbers in shared lists that grow: each list has its own mutex. */
#include "parallel.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define GROUPS 1024
#define JOBS 64
#define NUMBERS 125000

struct list { uint32_t *v OWNED OPT COUNT(cap); size_t n, cap; };
struct group { mutex m; struct list l GUARDED(m); };
struct job { struct group *g COUNT(GROUPS); uint32_t seed; };

static void push(struct list *l, uint32_t x)
{
    if (l->n == l->cap) {
        size_t n = l->n, cap = l->cap ? l->cap * 2 : 4;
        uint32_t *v OWNED = l->v;
        v = realloc(v, cap * sizeof *v);
        if (!v) abort();
        *l = (struct list){v, n, cap};
    }
    l->v[l->n] = x;
    l->n++;
}

static void work(struct job *j)
{
    uint32_t x = j->seed;
    for (int i = 0; i < NUMBERS; i++) {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        struct group *g = &j->g[x % GROUPS];
        lock(&g->m);
        push(&g->l, x);
        unlock(&g->m);
    }
}

int main(void)
{
    struct group *g OWNED COUNT(GROUPS) = calloc(GROUPS, sizeof *g);
    if (!g) return 1;
    struct job jobs[JOBS] = {0};
    for (uint32_t i = 0; i < JOBS; i++) jobs[i] = (struct job){g, i * 7919 + 1};
    parallel(work, jobs, JOBS);

    size_t most = 0, all = 0; uint64_t sum = 0;
    for (size_t i = 0; i < GROUPS; i++) {
        struct group *k = &g[i];
        lock(&k->m);
        struct list l = TAKE(k->l);
        unlock(&k->m);
        all += l.n;
        if (l.n > most) most = l.n;
        for (size_t q = 0; q < l.n; q++) sum += l.v[q];
        free(l.v);
    }
    free(g);
    printf("%zu %zu %llu\n", all, most, (unsigned long long)sum);
    return 0;
}

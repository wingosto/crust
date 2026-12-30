/* Threads that make work and threads that do it, with a queue of 64 between them. Who has nothing to do sleeps. */
#include "parallel.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define ROOM 64
#define MAKERS 4
#define JOBS 12
#define NUMBERS 250000

struct ring { uint32_t v[ROOM]; size_t from, n; };
struct shared { mutex m; condition more, room; struct ring q GUARDED(m); int open GUARDED(m); };
struct job { struct shared *s; int id; uint64_t sum; };

static void make(struct shared *s, uint32_t x)
{
    for (int i = 0; i < NUMBERS; i++) {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        lock(&s->m);
        while (s->q.n == ROOM) wait_on(&s->room, &s->m);
        s->q.v[(s->q.from + s->q.n) % ROOM] = x;
        s->q.n++;
        unlock(&s->m);
        wake_one(&s->more);
    }
    lock(&s->m);
    s->open--;
    unlock(&s->m);
    wake_all(&s->more);
}

static uint64_t use(struct shared *s)
{
    uint64_t sum = 0;
    for (;;) {
        lock(&s->m);
        while (!s->q.n && s->open) wait_on(&s->more, &s->m);
        if (!s->q.n) { unlock(&s->m); return sum; }
        uint32_t x = s->q.v[s->q.from % ROOM];
        s->q.from = (s->q.from + 1) % ROOM;
        s->q.n--;
        unlock(&s->m);
        wake_one(&s->room);
        sum += x;
    }
}

static void work(struct job *j)
{
    if (j->id < MAKERS) make(j->s, (uint32_t)j->id * 7919 + 1);
    else j->sum = use(j->s);
}

int main(void)
{
    struct shared s = {0};
    lock(&s.m); s.open = MAKERS; unlock(&s.m);
    struct job jobs[JOBS] = {0};
    for (int i = 0; i < JOBS; i++) jobs[i] = (struct job){&s, i, 0};
    parallel(work, jobs, JOBS);
    uint64_t sum = 0;
    for (int i = 0; i < JOBS; i++) sum += jobs[i].sum;
    printf("%llu\n", (unsigned long long)sum);
    return 0;
}

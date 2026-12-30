#ifndef PARALLEL_H
#define PARALLEL_H
/* parallel(work, jobs, n): runs work(&jobs[i]) for every i < n, on as many threads as there are cores, and returns when all are done.
 * mutex: all zero is unlocked, so it needs no start and no end. lock(&s->m); unlock(&s->m);
 * GUARDED(m): this member may only be used while m, in the same struct, is locked. Also for OWNED pointers and structs with them:
 * a pointer into that memory cannot be used after unlock().
 * condition: also all zero. wait_on(&s->more, &s->m) sleeps until another thread calls wake_one(&s->more) or wake_all(&s->more). s->m has to be
 * locked; it is unlocked during the sleep. It can also wake up for nothing, so ask again:  while (!s->n) wait_on(&s->more, &s->m);
 * wait_until(&s->more, &s->m, end): the same, but not longer than until time_ms() is end:
 *     long long end = time_ms() + 100;  while (!s->n && time_ms() < end) wait_until(&s->more, &s->m, end);
 * time_ms(): milliseconds, from a clock that only goes forward. Good for differences, it is not the time of day.
 * With crust, a program where two threads could use the same memory while one writes it is refused, or stopped before the threads start.
 * Works in plain C too (GCC or Clang), without those checks. */
#include "notes.h"
#include <stdatomic.h>
typedef struct condition_ { unsigned long long raw_[1]; } condition;      /* small: what is used together is in one cache line */
typedef struct mutex_ { unsigned long long raw_[1]; } mutex;
#ifdef CRUST_NOTES
#define GUARDED(m) __guarded__(m)
#define parallel(work, jobs, n) __parallel__(work, jobs, n)
#undef atomic_load
#undef atomic_store
#undef atomic_exchange
#undef atomic_compare_exchange_strong
#undef atomic_compare_exchange_weak
#define atomic_load(p) (*(p))
#define atomic_store(p, v) ((void)(*(p) = (v)))
#define atomic_exchange(p, v) __atomic_exchange_n(p, v, 5)
#define atomic_compare_exchange_strong(p, e, v) __atomic_compare_exchange_n(p, e, v, 0, 5, 5)
#define atomic_compare_exchange_weak(p, e, v) __atomic_compare_exchange_n(p, e, v, 0, 5, 5)
#define lock(m) __lock__(m)
#define unlock(m) __unlock__(m)
#define wait_on(c, m) __wait_on__(c, m)
#define wait_until(c, m, end) __wait_until__(c, m, end)
#define time_ms() __time_ms__()
#define wake_one(c) __wake_one__(c)
#define wake_all(c) __wake_all__(c)
#else
#include "parallel_run.h"
#define GUARDED(m)
#define parallel(work, jobs, n) ((void)sizeof((work)(jobs), 0), par_go_((void (*)(void *))(work), (void *)(jobs), sizeof *(jobs), (n)))
#define lock(m) par_lock_(m)
#define unlock(m) par_unlock_(m)
#define wait_on(c, m) par_wait_on_(c, m)
#define wait_until(c, m, end) par_wait_until_(c, m, end)
#define time_ms() par_time_()
#define wake_one(c) par_wake_(c, 0)
#define wake_all(c) par_wake_(c, 1)
#endif
#endif

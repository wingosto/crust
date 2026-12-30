/* What parallel(), lock() and unlock() do. Names of the system are only used here under other names, so they never clash. */
#ifndef PARALLEL_RUN_H
#define PARALLEL_RUN_H
#define PAR_FN_ static __attribute__((unused))
typedef __SIZE_TYPE__ par_size_;
/* extra: threads started while others sleep. coming: those without a job yet. last: the extra thread that ended last, if any did (ended) */
struct par_all_ { void (*run)(void *); char *jobs; par_size_ size, n, next, extra, coming; struct par_all_ *outer; void *last; int ended; };
#ifdef PAR_TEST_                                             /* race.c: watches every access */
extern void par_test_go_(void *, int), par_test_job_(void *, par_size_, int), par_test_lock_(void *, int);
#else
#define par_test_go_(a, on) ((void)0)
#define par_test_job_(a, i, on) ((void)0)
#define par_test_lock_(m, on) ((void)0)
#endif
#ifdef _WIN32
#define PAR_ONE_ __attribute__((selectany))
#else
#define PAR_ONE_ __attribute__((weak))
#endif
/* All parallel() calls that are running, in all files together. If every thread slept while a job that would wake them has not
 * started, nothing would ever happen. So who goes to sleep first starts a thread for a job that waits for one. */
struct par_live_ { struct mutex_ m; struct condition_ done; struct par_all_ *first; unsigned waiting; };      /* waiting: how many of them have a job that has not started */
PAR_ONE_ struct par_live_ par_live_ = {{{0}}, {{0}}, 0, 0};
PAR_FN_ par_size_ par_next_(struct par_all_ *a) { par_size_ i = __atomic_fetch_add(&a->next, 1, __ATOMIC_SEQ_CST); if (i == a->n - 1) __atomic_fetch_sub(&par_live_.waiting, 1, __ATOMIC_SEQ_CST); return i; }
PAR_FN_ void par_work_(struct par_all_ *a) {
    for (;;) { par_size_ i = par_next_(a); if (i >= a->n) return; par_test_job_(a, i, 1); a->run(a->jobs + i * a->size); par_test_job_(a, i, 0); }
}
/* What the system has to do: threads, a clock, and sleeping while a number is still `was`: par_nap_(number, was, milliseconds or -1),
 * which may also come back too early. par_rouse_ wakes who sleeps there. Everything else is the same everywhere. */
#define PAR_TEXT2_(x) #x
#define PAR_TEXT_(x) PAR_TEXT2_(x)
#define PAR_NAME_(n) __asm__(PAR_TEXT_(__USER_LABEL_PREFIX__) n)
typedef unsigned __attribute__((may_alias)) par_state_;
#ifdef _WIN32
extern void *__stdcall par_module_(const char *) __asm__("GetModuleHandleA");
extern void *__stdcall par_find_(void *, const char *) __asm__("GetProcAddress");
extern void __stdcall par_sleep_(unsigned long) __asm__("Sleep");
extern int __stdcall par_ticks_(long long *) __asm__("QueryPerformanceCounter");
extern int __stdcall par_second_ticks_(long long *) __asm__("QueryPerformanceFrequency");
PAR_FN_ long long par_time_(void) { long long t = 0, f = 1; par_ticks_(&t); par_second_ticks_(&f); return t / f * 1000 + t % f * 1000 / f; }
extern void *__stdcall par_create_(void *, par_size_, unsigned long (__stdcall *)(void *), void *, unsigned long, unsigned long *) __asm__("CreateThread");
extern unsigned long __stdcall par_wait_(void *, unsigned long) __asm__("WaitForSingleObject");
extern int __stdcall par_close_(void *) __asm__("CloseHandle");
extern void *__stdcall par_process_(void) __asm__("GetCurrentProcess");
extern void *__stdcall par_this_(void) __asm__("GetCurrentThread");
extern int __stdcall par_copy_(void *, void *, void *, void **, unsigned long, int, unsigned long) __asm__("DuplicateHandle");
extern unsigned long __stdcall par_cores_(unsigned short) __asm__("GetActiveProcessorCount");
PAR_FN_ void *par_ask_(void **at, const char *name) {      /* a function of Windows, looked up once; two threads may both do that and find the same */
    void *f = __atomic_load_n(at, __ATOMIC_ACQUIRE); if (!f) { f = par_find_(par_module_("kernelbase.dll"), name); __atomic_store_n(at, f, __ATOMIC_RELEASE); } return f;
}
PAR_FN_ void par_nap_(par_state_ *f, unsigned was, long ms) {
    static void *at; int (__stdcall *wait)(volatile void *, void *, par_size_, unsigned long) = (int (__stdcall *)(volatile void *, void *, par_size_, unsigned long))par_ask_(&at, "WaitOnAddress");
    if (wait) wait((void *)f, &was, sizeof was, ms < 0 ? 0xffffffffu : (unsigned long)ms); else par_sleep_(1);
}
PAR_FN_ void par_rouse_(par_state_ *f, int all) {
    static void *at[2]; void (__stdcall *wake)(void *) = (void (__stdcall *)(void *))par_ask_(&at[all], all ? "WakeByAddressAll" : "WakeByAddressSingle"); if (wake) wake((void *)f);
}
typedef void *par_id_;
#define PAR_RUNS_(name, body) PAR_FN_ unsigned long __stdcall name(void *a) { body((struct par_all_ *)a); return 0; }
#define PAR_CORES_() par_cores_(0xffff)
#define PAR_START_(t, run, a) ((t = par_create_(0, 0, run, a, 0, 0)) != 0)
#define PAR_JOIN_(t) (par_wait_(t, 0xffffffffu), par_close_(t))
#define PAR_LEAVE_(t) par_close_(t)                          /* the thread itself makes another one, for who waits for it */
#define PAR_SELF_(t) par_copy_(par_process_(), par_this_(), par_process_(), &t, 0, 0, 2)
#else
struct par_when_ { long s, ns; };
extern int par_clock_(int, struct par_when_ *) PAR_NAME_("clock_gettime");
#ifdef __APPLE__                                             /* the numbers of <time.h>, <unistd.h> and <sys/syscall.h> */
#define PAR_CLOCK_ 6
#define PAR_ONLINE_ 58
/* what the C++ library of macOS sleeps with too; 1: compare and wait, 0x100: wake all, 0x1000000: leave errno alone. In microseconds, 0: for ever */
extern int par_ulock_wait_(unsigned, void *, unsigned long long, unsigned) PAR_NAME_("__ulock_wait");
extern int par_ulock_wake_(unsigned, void *, unsigned long long) PAR_NAME_("__ulock_wake");
PAR_FN_ void par_nap_(par_state_ *f, unsigned was, long ms) { if (ms) par_ulock_wait_(0x1000001, (void *)f, was, ms < 0 ? 0 : ms > 1000000 ? 1000000000u : (unsigned)ms * 1000); }
PAR_FN_ void par_rouse_(par_state_ *f, int all) { par_ulock_wake_(all ? 0x1000101 : 0x1000001, (void *)f, 0); }
#elif defined __linux__
#define PAR_CLOCK_ 1
#define PAR_ONLINE_ 84
extern long par_system_(long, ...) __asm__("syscall");
extern int *par_errno_(void) __asm__("__errno_location");
#if defined __x86_64__
#define PAR_FUTEX_ 202
#elif defined __aarch64__ || defined __riscv
#define PAR_FUTEX_ 98
#else
#error "parallel.h does not know this processor yet"
#endif
PAR_FN_ void par_nap_(par_state_ *f, unsigned was, long ms) { struct par_when_ t = {ms / 1000, ms % 1000 * 1000000}; int e = *par_errno_(); par_system_(PAR_FUTEX_, (void *)f, 128, was, ms < 0 ? (void *)0 : (void *)&t, (void *)0, 0); *par_errno_() = e; }
PAR_FN_ void par_rouse_(par_state_ *f, int all) { int e = *par_errno_(); par_system_(PAR_FUTEX_, (void *)f, 129, all ? 0x7fffffff : 1, (void *)0, (void *)0, 0); *par_errno_() = e; }
#else
#error "parallel.h does not know this system yet"
#endif
_Static_assert(sizeof(void *) == 8 && sizeof(long) == 8, "only for 64 bits");
PAR_FN_ long long par_time_(void) { struct par_when_ t = {0, 0}; par_clock_(PAR_CLOCK_, &t); return (long long)t.s * 1000 + t.ns / 1000000; }
extern long par_conf_(int) PAR_NAME_("sysconf");
typedef void *par_id_;                                       /* a number on Linux, just as big */
extern int par_create_(par_id_ *, const void *, void *(*)(void *), void *) PAR_NAME_("pthread_create");
extern int par_join_(par_id_, void **) PAR_NAME_("pthread_join");
extern par_id_ par_self_(void) PAR_NAME_("pthread_self");
#define PAR_RUNS_(name, body) PAR_FN_ void *name(void *a) { body((struct par_all_ *)a); return 0; }
#define PAR_CORES_() par_conf_(PAR_ONLINE_)
#define PAR_START_(t, run, a) (!par_create_(&t, 0, run, a))
#define PAR_JOIN_(t) par_join_(t, 0)
#define PAR_LEAVE_(t) ((void)(t))
#define PAR_SELF_(t) (t = par_self_(), 1)
#endif
PAR_FN_ inline void par_pause_(void) {
#if defined __x86_64__ || defined __i386__
    __builtin_ia32_pause();
#elif defined __aarch64__
    __asm__ __volatile__("yield");
#endif
}
/* The mutex is one number: 0 free, 1 locked, 2 locked and somebody may be asleep. Only then the system is asked, so locking is one instruction.
 * After the number is 0 the mutex itself is not looked at any more: another thread may have freed it.
 * par_spin_: tries again for a moment while it is locked and nobody sleeps. When somebody does, trying only gets in the way. */
PAR_FN_ unsigned par_spin_(par_state_ *f) { unsigned v = 1; for (int i = 0; i < 100 && (v = __atomic_load_n(f, __ATOMIC_RELAXED)) == 1; i++) par_pause_(); return v; }
__attribute__((unused, noinline, cold)) static void par_asleep_(par_state_ *f) {
    unsigned v = par_spin_(f); if (!v && __atomic_compare_exchange_n(f, &v, 1, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) return;
    for (;;) {
        if (v != 2 && !__atomic_exchange_n(f, 2, __ATOMIC_ACQUIRE)) return;
        par_nap_(f, 2, -1);
        v = par_spin_(f);
    }
}
__attribute__((unused, noinline, cold)) static void par_awake_(par_state_ *f) { par_rouse_(f, 0); }
/* A condition is two numbers: how often it was woken, and how many threads wait. Who waits looked at the first before it unlocked the mutex, so no wake is missed. */
PAR_FN_ void par_doze_(struct condition_ *c, unsigned was, const long long *end) {
    long ms = -1;                                           /* for ever */
    if (end) { long long now = par_time_(); if (now >= *end) return; unsigned long long left = (unsigned long long)*end - (unsigned long long)now; ms = left > 1000000000 ? 1000000000 : (long)left; }
    par_nap_((par_state_ *)c, was, ms);
}
PAR_FN_ void par_wake_(struct condition_ *c, int all) {
    par_state_ *s = (par_state_ *)c; __atomic_fetch_add(s, 1, __ATOMIC_SEQ_CST); if (__atomic_load_n(s + 1, __ATOMIC_SEQ_CST)) par_rouse_(s, all);
}
PAR_FN_ inline void par_take_(struct mutex_ *m) {
    par_state_ *f = (par_state_ *)m; unsigned z = 0;
    if (__builtin_expect(!__atomic_compare_exchange_n(f, &z, 1, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED), 0)) par_asleep_(f);
}
PAR_FN_ inline void par_give_(struct mutex_ *m) { if (__builtin_expect(__atomic_exchange_n((par_state_ *)m, 0, __ATOMIC_RELEASE) == 2, 0)) par_awake_((par_state_ *)m); }
PAR_RUNS_(par_thread_, par_work_)
PAR_FN_ inline void par_lock_(struct mutex_ *m) { par_take_(m); par_test_lock_(m, 1); }
PAR_FN_ inline void par_unlock_(struct mutex_ *m) { par_test_lock_(m, 0); par_give_(m); }
/* Unlocks m, does what is asked (help), sleeps, and locks m again. */
PAR_FN_ void par_rest_(struct condition_ *c, struct mutex_ *m, void (*help)(void), const long long *end) {
    par_state_ *s = (par_state_ *)c; unsigned was = __atomic_load_n(s, __ATOMIC_SEQ_CST); __atomic_fetch_add(s + 1, 1, __ATOMIC_SEQ_CST);
    par_give_(m); if (help) help(); par_doze_(c, was, end); __atomic_fetch_sub(s + 1, 1, __ATOMIC_SEQ_CST); par_take_(m);
}
#define PAR_QUIET_ __attribute__((unused, noinline, no_sanitize("thread"))) static
/* Every extra thread waits for the one that ended before it, and parallel() for the last. So none is left when parallel() returns:
 * if main() ends while a thread is still going away, Windows can lose what printf() has not written yet. */
PAR_QUIET_ void par_extra_(struct par_all_ *a) {
    par_size_ i = par_next_(a); par_id_ me = 0, before = 0; int known = PAR_SELF_(me), wait = 0;
    par_take_(&par_live_.m); a->coming--; par_give_(&par_live_.m);
    if (i < a->n) { par_test_job_(a, i, 1); a->run(a->jobs + i * a->size); par_test_job_(a, i, 0); par_work_(a); }
    par_take_(&par_live_.m); if (known) { wait = a->ended; before = a->last; a->last = me; a->ended = 1; }
    a->extra--; par_wake_(&par_live_.done, 1); par_give_(&par_live_.m);      /* from here on a may be gone */
    if (wait) PAR_JOIN_(before);
}
PAR_RUNS_(par_second_, par_extra_)
PAR_QUIET_ void par_help_(void) {
    if (!__atomic_load_n(&par_live_.waiting, __ATOMIC_SEQ_CST)) return;
    par_take_(&par_live_.m);
    for (struct par_all_ *a = par_live_.first; a; a = a->outer) {
        par_size_ next = __atomic_load_n(&a->next, __ATOMIC_SEQ_CST); par_id_ t;
        if (next < a->n && a->n - next > a->coming) { a->coming++; a->extra++; if (PAR_START_(t, par_second_, a)) PAR_LEAVE_(t); else { a->coming--; a->extra--; } }
    }
    par_give_(&par_live_.m);
}
PAR_FN_ void par_wait_on_(struct condition_ *c, struct mutex_ *m) { par_test_lock_(m, 0); par_rest_(c, m, par_help_, 0); par_test_lock_(m, 1); }
PAR_FN_ void par_wait_until_(struct condition_ *c, struct mutex_ *m, long long end) { par_test_lock_(m, 0); par_rest_(c, m, par_help_, &end); par_test_lock_(m, 1); }
PAR_QUIET_ void par_enter_(struct par_all_ *a) { par_take_(&par_live_.m); a->outer = par_live_.first; par_live_.first = a; __atomic_fetch_add(&par_live_.waiting, 1, __ATOMIC_SEQ_CST); par_give_(&par_live_.m); }
PAR_QUIET_ void par_leave_(struct par_all_ *a) {
    par_take_(&par_live_.m); while (a->extra) par_rest_(&par_live_.done, &par_live_.m, 0, 0);
    struct par_all_ **p = &par_live_.first; while (*p != a) p = &(*p)->outer;
    *p = a->outer; par_give_(&par_live_.m);
    if (a->ended) PAR_JOIN_(a->last);
}
/* A thread that cannot start is no problem: the others, and the caller, do all the jobs. */
PAR_FN_ void par_go_(void (*run)(void *), void *jobs, par_size_ size, par_size_ n) {
    if (!n) return;
    struct par_all_ a = {run, (char *)jobs, size, n, 0, 0, 0, 0, 0, 0}; par_id_ t[256]; int k = 0; par_test_go_(&a, 1); par_enter_(&a); long c = (long)PAR_CORES_(); if (c > 256) c = 256;
    while (k + 1 < c && (par_size_)k + 1 < n && PAR_START_(t[k], par_thread_, &a)) k++;
#ifdef PAR_TEST_
    if (!k)                                                 /* so that no job runs on the stack of another */
#endif
    par_work_(&a);
    while (k) { k--; PAR_JOIN_(t[k]); }
    par_leave_(&a);
    par_test_go_(&a, 0);
}
#ifdef CRUST
/* The memory a job can reach: from `at`, n bytes; w: it may write or free it. Two jobs may only share what neither writes. */
struct par_span_ { char *at; par_size_ n, job; int w; };
#ifdef _WIN32
extern par_size_ par_block_(void *) __asm__("_msize");
#elif defined __APPLE__
extern par_size_ par_block_(void *) PAR_NAME_("malloc_size");
#else
extern par_size_ par_block_(void *) __asm__("malloc_usable_size");
#endif
PAR_FN_ void par_down_(struct par_span_ *s, par_size_ i, par_size_ n) {
    for (par_size_ c; (c = 2 * i + 1) < n; i = c) {
        if (c + 1 < n && s[c + 1].at > s[c].at) c++;
        if (s[i].at >= s[c].at) return;
        struct par_span_ x = s[i]; s[i] = s[c]; s[c] = x;
    }
}
struct par_far_ { char *end[2]; par_size_ job[2]; };       /* the furthest end, and the furthest of another job */
PAR_FN_ int par_hit_(const struct par_far_ *f, const struct par_span_ *s) { return (f->end[0] > s->at && f->job[0] != s->job) || (f->end[1] > s->at && f->job[1] != s->job); }
PAR_FN_ void par_add_(struct par_far_ *f, const struct par_span_ *s) {
    char *e = s->at + s->n;
    if (f->job[0] == s->job) { if (e > f->end[0]) f->end[0] = e; }
    else if (e > f->end[0]) { f->end[1] = f->end[0]; f->job[1] = f->job[0]; f->end[0] = e; f->job[0] = s->job; }
    else if (e > f->end[1]) { f->end[1] = e; f->job[1] = s->job; }
}
PAR_FN_ int par_apart_(void *jobs, par_size_ n, par_size_ k, void (*see)(void *, par_size_, struct par_span_ *)) {
    par_size_ all, bytes, m = 0; if (n < 2) return 1;
    if (__builtin_mul_overflow(n, k, &all) || __builtin_mul_overflow(all, sizeof(struct par_span_), &bytes)) return 0;
    struct par_span_ *s = (struct par_span_ *)__builtin_malloc(bytes); if (!s) return 0;
    for (par_size_ i = 0; i < n; i++) see(jobs, i, s + i * k);
    for (par_size_ i = 0; i < all; i++) if (s[i].at && s[i].n) s[m++] = s[i];
    for (par_size_ i = m / 2; i--; ) par_down_(s, i, m);
    for (par_size_ i = m; i-- > 1; ) { struct par_span_ x = s[0]; s[0] = s[i]; s[i] = x; par_down_(s, 0, i); }
    struct par_far_ any = {{0, 0}, {~(par_size_)0, ~(par_size_)0}}, wr = any; int ok = 1;
    for (par_size_ i = 0; ok && i < m; i++) { ok = !par_hit_(s[i].w ? &any : &wr, &s[i]); par_add_(&any, &s[i]); if (s[i].w) par_add_(&wr, &s[i]); }
    __builtin_free(s); return ok;
}
#endif
#endif

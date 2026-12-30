/* For attack_threads.py: finds data races. GCC's -fsanitize=thread calls these at every access; this is what they do here.
 * Two jobs that may run at the same time use the same byte, one writes, not both atomic, and no mutex that both hold: a race,
 * no matter in which order the threads really ran. Only memory from malloc may be handed over: if one unlocked a mutex after it
 * used it, and the other locked that mutex before it did, all is well (clocks). Knows nothing of crust's rules. Memory is never handed out twice (guard.c). */
#define _GNU_SOURCE
#include "system.h"
#define DEEP 4
#define JOBS 64
typedef struct { unsigned t[JOBS]; } clock_;
extern int guard_has(void *); extern void guard_thread(void);
#define LOCKS 6
#define SLOTS (1u << 18)
struct step { unsigned region; unsigned long long job; };
struct who { struct step at[DEEP]; int deep; void *held[LOCKS]; int locks; uintptr_t low, high; clock_ now; unsigned id, luck; };
struct seen { struct step at[DEEP]; void *held[LOCKS]; unsigned char deep, locks, write, atomic; unsigned id, when; };
struct slot { uintptr_t key; unsigned age; int n; struct seen s[8]; };
struct region { void *a; unsigned id; struct who from; int live; clock_ end; };
static struct { void *m; clock_ c; } mutexes[256]; static unsigned ids;
static void join(clock_ *a, const clock_ *b) { for (int i = 0; i < JOBS; i++) if (b->t[i] > a->t[i]) a->t[i] = b->t[i]; }

static struct slot table[SLOTS]; static struct region regions[256]; static unsigned last, age = 1; static big_lock big; static __thread struct who *mine; static int ready;
static void bad(uintptr_t p, const char *how) { fprintf(stderr, "RACE at %p: %s\n", (void *)p, how); fflush(stderr); END_NOW(78); }
static struct who *me(void) {
    if (!ready) return 0;
    if (!mine) { mine = pages(sizeof *mine); if (!mine) END_NOW(79); my_stack(&mine->low, &mine->high); guard_thread(); }
    return mine;
}
__attribute__((constructor)) static void first(void) { ready = 1; }
void par_test_go_(void *a, int on) {
    struct who *w = me(); TAKE_BIG();
    if (on) { if (!w->deep) { age++; ids = 0; memset(mutexes, 0, sizeof mutexes); memset(&w->now, 0, sizeof w->now); w->id = JOBS; } for (int i = 0; i < 256; i++) if (!regions[i].live) { regions[i].a = a; regions[i].id = ++last; regions[i].from = *w; memset(&regions[i].end, 0, sizeof(clock_)); regions[i].live = 1; if (w->id < JOBS) w->now.t[w->id]++; break; } }
    else for (int i = 0; i < 256; i++) if (regions[i].live && regions[i].a == a) { regions[i].live = 0; join(&w->now, &regions[i].end); w->id = regions[i].from.id; }
    GIVE_BIG();
}
void par_test_job_(void *a, unsigned long long job, int on) {
    struct who *w = me();
    TAKE_BIG();
    if (!on) { for (int i = 0; i < 256; i++) if (regions[i].live && regions[i].a == a) join(&regions[i].end, &w->now); w->deep--; if (w->deep < 0) w->deep = 0; GIVE_BIG(); return; }
    for (int i = 0; i < 256; i++) if (regions[i].live && regions[i].a == a && regions[i].from.deep < DEEP) {
        memcpy(w->at, regions[i].from.at, sizeof w->at); w->deep = regions[i].from.deep; w->at[w->deep].region = regions[i].id; w->at[w->deep++].job = job; w->locks = 0; w->now = regions[i].from.now; w->id = ids < JOBS ? ids++ : JOBS; if (w->id < JOBS) w->now.t[w->id] = 1; break; }
    GIVE_BIG();
}
void par_test_lock_(void *m, int on) {
    struct who *w = me(); if (!w) return;
    w->luck = w->luck * 1103515245u + 12345u + (unsigned)(uintptr_t)w; if (!(w->luck >> 16 & 7)) YIELD();
    if (w->deep) {
        TAKE_BIG();
        for (int i = 0; i < 256; i++) if (!mutexes[i].m || mutexes[i].m == m) { mutexes[i].m = m; if (on) join(&w->now, &mutexes[i].c); else { join(&mutexes[i].c, &w->now); if (w->id < JOBS) w->now.t[w->id]++; } break; }
        GIVE_BIG();
    }
    if (on) { if (w->locks < LOCKS) w->held[w->locks++] = m; return; }
    for (int i = 0; i < w->locks; i++) if (w->held[i] == m) { w->held[i] = w->held[--w->locks]; return; }
    if (w->locks < LOCKS) bad((uintptr_t)m, "unlock of a mutex that is not held");
}
static int together(const struct seen *s, const struct who *w) {
    for (int i = 0; i < s->deep && i < w->deep; i++) if (s->at[i].region != w->at[i].region) return 0; else if (s->at[i].job != w->at[i].job) return 1;
    return 0;
}
static void touch(void *q, size_t n, int write, int atomic) {
    struct who *w = me(); uintptr_t p = (uintptr_t)q; if (!w || !w->deep || p >= w->low && p < w->high) return;
    TAKE_BIG();
    for (; n--; p++) {
        unsigned h = (unsigned)((p * 0x9E3779B97F4A7C15ull) >> 46); int tries = 0;
        while (table[h].age == age && table[h].key != p && tries++ < 64) h = (h + 1) & (SLOTS - 1);
        struct slot *t = &table[h]; if (t->age != age || t->key != p) { t->key = p; t->age = age; t->n = 0; }
        int have = 0;
        for (int i = 0; i < t->n && i < 8; i++) {
            struct seen *s = &t->s[i]; int both = 0;
            for (int j = 0; j < s->locks; j++) for (int k = 0; k < w->locks; k++) both |= s->held[j] == w->held[k];
            if ((s->write || write) && !(s->atomic && atomic) && !both && together(s, w) && !((s->id >= JOBS || w->now.t[s->id] >= s->when) && guard_has((void *)p))) bad(p, write ? "a write" : "a read");
            int same = s->deep == w->deep && !memcmp(s->at, w->at, sizeof(struct step) * w->deep) && s->write >= write && s->atomic == atomic && s->locks == w->locks && !memcmp(s->held, w->held, sizeof(void *) * w->locks);
            if (same) { have = 1; s->id = w->id; s->when = w->id < JOBS ? w->now.t[w->id] : 0; }
        }
        if (!have) { struct seen *s = &t->s[t->n++ % 8]; memcpy(s->at, w->at, sizeof s->at); memcpy(s->held, w->held, sizeof s->held); s->deep = w->deep; s->locks = w->locks; s->write = write; s->atomic = atomic; s->id = w->id; s->when = w->id < JOBS ? w->now.t[w->id] : 0; }
    }
    GIVE_BIG();
}
void race_free(void *p, size_t n) { touch(p, n, 1, 0); }
void __tsan_init(void) {} void __tsan_func_entry(void *p) {} void __tsan_func_exit(void) {}
#define RW(n) void __tsan_read##n(void *p) { touch(p, n, 0, 0); } void __tsan_write##n(void *p) { touch(p, n, 1, 0); }
RW(1) RW(2) RW(4) RW(8) RW(16)
#define UN(n) void __tsan_unaligned_read##n(void *p) { touch(p, n, 0, 0); } void __tsan_unaligned_write##n(void *p) { touch(p, n, 1, 0); }
UN(2) UN(4) UN(8) UN(16)
void __tsan_read_range(void *p, size_t n) { touch(p, n, 0, 0); } void __tsan_write_range(void *p, size_t n) { touch(p, n, 1, 0); }
#define F(b, T, op) T __tsan_atomic##b##_fetch_##op(T *p, T v, int o) { touch(p, sizeof *p, 1, 1); return __atomic_fetch_##op(p, v, 5); }
#define AT(b, T) T __tsan_atomic##b##_load(const T *p, int o) { touch((void *)p, sizeof *p, 0, 1); return __atomic_load_n(p, 5); } void __tsan_atomic##b##_store(T *p, T v, int o) { touch(p, sizeof *p, 1, 1); __atomic_store_n(p, v, 5); } \
    T __tsan_atomic##b##_exchange(T *p, T v, int o) { touch(p, sizeof *p, 1, 1); return __atomic_exchange_n(p, v, 5); } F(b, T, add) F(b, T, sub) F(b, T, and) F(b, T, or) F(b, T, xor) \
    int __tsan_atomic##b##_compare_exchange_strong(T *p, T *e, T v, int o, int f) { touch(p, sizeof *p, 1, 1); return __atomic_compare_exchange_n(p, e, v, 0, 5, 5); } \
    int __tsan_atomic##b##_compare_exchange_weak(T *p, T *e, T v, int o, int f) { touch(p, sizeof *p, 1, 1); return __atomic_compare_exchange_n(p, e, v, 0, 5, 5); }
AT(8, unsigned char) AT(16, unsigned short) AT(32, unsigned) AT(64, unsigned long long)
void __tsan_atomic_thread_fence(int o) {} void __tsan_atomic_signal_fence(int o) {}

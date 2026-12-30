/* What guard.c and race.c need from the system. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#undef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#include <windows.h>
typedef SRWLOCK big_lock;
#define TAKE_BIG() AcquireSRWLockExclusive(&big)
#define GIVE_BIG() ReleaseSRWLockExclusive(&big)
#define END_NOW(code) TerminateProcess(GetCurrentProcess(), code)
#define YIELD() SwitchToThread()
#define PAGE 4096
static inline void *pages(size_t n) { return VirtualAlloc(0, n, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); }
static inline void close_pages(void *p, size_t n) { DWORD o; if (n) VirtualProtect(p, n, PAGE_NOACCESS, &o); }
static inline void my_stack(uintptr_t *low, uintptr_t *high) { ULONG_PTR a, b; GetCurrentThreadStackLimits(&a, &b); *low = a; *high = b; }
#else
#include <pthread.h>
#include <sched.h>
#include <sys/mman.h>
#include <unistd.h>
typedef struct { pthread_mutex_t m; } big_lock;
#define TAKE_BIG() pthread_mutex_lock(&big.m)
#define GIVE_BIG() pthread_mutex_unlock(&big.m)
#define END_NOW(code) _exit(code)
#define YIELD() sched_yield()
#define PAGE ((size_t)sysconf(_SC_PAGESIZE))
static inline void *pages(size_t n) { void *p = mmap(0, n, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); return p == MAP_FAILED ? 0 : p; }
static inline void close_pages(void *p, size_t n) { size_t g = PAGE; uintptr_t a = (uintptr_t)p / g * g; if (n) mprotect((void *)a, ((uintptr_t)p + n - a + g - 1) / g * g, PROT_NONE); }
static inline void my_stack(uintptr_t *low, uintptr_t *high) { pthread_attr_t t; void *p = 0; size_t n = 0; if (!pthread_getattr_np(pthread_self(), &t)) { pthread_attr_getstack(&t, &p, &n); pthread_attr_destroy(&t); } *low = (uintptr_t)p; *high = *low + n; }
#endif

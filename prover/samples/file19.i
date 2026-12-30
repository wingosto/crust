# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2
# 1 "C:\\dir\\other.h" 1
#pragma GCC diagnostic push
#pragma pack(1)
  # pragma once
#pragma GCC optimize("Ofast")
#pragma omp parallel
#pragma message "x"
#pragma GCC warning_x
#
int other(void) { return 1; }
# 5 "/usr/include/sys.h" 1 3 4
#pragma pack(2)
typedef unsigned int u32; typedef u32 u32b; typedef struct foo { int x; } foo_t; typedef int (*cb)(int); typedef _Atomic u32 au32; typedef _Atomic unsigned long aul; typedef struct foo bar[2]; extern int sysf(int x); static inline int sysg(int x) { int y = x; return y; } struct after_fn { int (*f)(int); }; int sysarr[] = { 1, 2 }; enum { SYS_ }; typedef u32b *pu; __extension__ typedef long long ll; __extension__ int ex(void);
# 9 "t.c" 2
int use(u32 a, u32b b, foo_t *c, cb d, au32 e, aul f, bar g, ll h, pu i) { return a + 0x1.8p+3 - .5e-3f - 1.e+5 - 1..2 ... 3; } int *restrict rp, *__restrict rq; $ int dollar; int \ back; "loose" ; 'c' ; int last

# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2
# 1 "/sys/a.h" 1 3
typedef unsigned long long size_t; void *malloc(size_t n); void free(void *p); void abort(void);
static inline int zz(int x) { return x + 1; } static inline int bb(int x) { return zz(x); } static inline int aa(int x) { return bb(x) + zz(2); } static inline int cc(int x) { return x; } static inline int bad(int *p) { return p[5]; } static inline int never(int *p) { p++; return *p; } static inline int wrong(int *p) { p--; return *p; }
# 2 "x.c" 2
int two(int x) { return cc(x) + aa(x); } int one(int x) { return two(x) + bad(&x); } int three(int x) { return wrong(&x) + one(1); }

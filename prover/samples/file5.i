# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2
struct ow { int *p __owned__ __opt__ __count__(n); int n; }; static struct ow g; int first(int (*f)(int)) { return f(1); } int uses(int (*f)(int)) { if (g.n) return g.p[0] + first(f); return 0; } int touches(int (*f)(int)) { if (g.n) g.p[0] = 1; return f(2); }

# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2
struct a; struct b { struct a *a; }; struct a { struct b b[3][2]; int z; }; union u { struct a a; struct b b; }; int f(struct a *x) { return x->z; }

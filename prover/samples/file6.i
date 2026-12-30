# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2
typedef float v4 __attribute__((vector_size(16))); typedef int plain; typedef v4 v5; int f1(int x) { v4 a; return x; } v4 gv; struct sv { v4 q; }; int f2(int x) __unsafe__ { v4 b; return x; } int f3(int x) { return x; } int f4(v4 *p) { return 0; } int f5(v5 *p) { return 0; }

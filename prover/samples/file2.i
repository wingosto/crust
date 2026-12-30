# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2
int a(int x) { return x; } int b(int x __gone__(IN)) { return x; } __gone__(FACT) int c(int x) { return x; } struct s { int a __gone__(GROWS); int b; }; int d(struct s *x) { return x->b; } __gone__ int e(int x) { return x; }

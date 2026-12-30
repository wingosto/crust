# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2
typedef struct mutex_ { unsigned state; } mutex; typedef struct mutex_ mutex2; const char *f(void) __from__(0) __text__ { return "typedef struct mutex_ { unsigned state; } mutex;"; } int g(int x) { return x; }

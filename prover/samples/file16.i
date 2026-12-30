# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2

typedef int num; typedef num num2, *pn, an[3], fn(int a, char *b); typedef const num cnum; typedef cnum *pcn; typedef void (*handler)(void *p __opt__, const char *s __text__) ; typedef fn *pf; typedef const fn cfn; typedef struct { int x; } anon; typedef const struct { int y; } canon; typedef union { int a; float b; } au; typedef struct tag *ptag; typedef _Atomic int ai; typedef _Atomic(long) al;
struct tag { int a : 3, b : 4; unsigned c; struct { int d, e; }; union { int f; char g; } u; struct tag *next __owned__ __opt__; handler h; fn *p2; void (*q[2])(int, ...); int (*row)[4]; int (*grid)[2][3]; const char *const *names __count__(c); int a; _Atomic int n __guarded__(m); int g2 __guarded__(m) __atmost__(c); al k; };
cnum x1 = 1, *x2 = &x1; pcn x3; canon x4; an x5; const an x6; fn declared; pf x7 = declared; cfn *x8; int (*x9)(cfn *f, cnum *n, an r, int z[], int w[static_], const pn q, fn g, struct tag t[2] __count__(3));

# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2

extern int puts(int s); static unsigned strlen(const char *s) { return *s ? 1 : 0; } static void *malloc(int n) { return 0; } int printf(int a) { return a; } int abort; int same_as(int one(int a), int two(int b)) { return strlen("a") + printf(1); } int own_names(int free, int n) { free(n); malloc(n); puts("a"); puts(1); abort(); abort; strlen; malloc; n = strlen("a"); fprintf(0, "%d", n); return printf("%d"); }

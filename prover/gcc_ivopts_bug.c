/* Valid C. GCC 16.1.0 (x86_64-w64-mingw32) -O2 deletes the check "k >= n" and writes to b[4294967295]. Right at -O0, -O1, -O3, -Os and with -fno-ivopts: it prints "stopped". */
#include <stdio.h>
#include <stdlib.h>
typedef unsigned long long u64;
__attribute__((noreturn, cold, noinline)) static void stop(void) { puts("stopped"); exit(0); }
__attribute__((noinline)) static unsigned f(const int *a, int *b, u64 n, int p)
{
    unsigned sum = 1; int steps = 0;
    for (unsigned j = 0; j < n; ++j) {
        if (++steps > 40) break;
        u64 i = (unsigned)j - p;  if (i >= n) stop();
        sum = sum * 31 + (unsigned)a[i];
        u64 k = 5 - j;            if (k >= n) stop();
        b[k] = (int)sum;
    }
    return sum + (unsigned)steps;
}
int main(int argc, char **argv) { int a[8] = {3, 1, 4, 1, 5, 9, 2, 6}, b[8] = {0}; printf("%u\n", f(a, b, 8, argc - 1)); return 0; }

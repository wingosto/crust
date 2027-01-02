#include <stdio.h>
#include <stdlib.h>
#include "notes.h"
static unsigned f13(const int *a COUNT(n), int *b COUNT(n), size_t n, int p, int p2, unsigned q, unsigned q2, size_t r, size_t r2, long long s, long long s2)
{ unsigned sum = 1; int steps = 0; for (unsigned j = n + p2; j < n + s; j++) { if (++steps > 40) break; sum = sum * 31 + (unsigned)a[j]; sum = sum * 31 + (unsigned)a[j - (unsigned)s2 - p2 + (int)7]; } return sum + (unsigned)steps; }
static const unsigned long long rows[2][3] = {{2147483646ull, 4294967298ull, 2147483646ull}, {2147483646ull, 4294967295ull, 2147483646ull}};
int main(int argc, char **argv) { int a[8] = {3, 1, 4, 1, 5, 9, 2, 6}, b[8] = {0}; int m = argc > 1; printf("%u\n", f13(a, b, 8, 0, (int)rows[m][0], 1, 0, 1, 1, (long long)rows[m][1], (long long)rows[m][2])); return 0; }

/* The same as matrix.c written index by index, the slow way for checks. Matrix product and a grid that is smoothed, with double. */
#include <stdio.h>
#include <stdlib.h>
#include "notes.h"
static void mul(const double *a COUNT(n * n), const double *b COUNT(n * n), double *c COUNT(n * n), size_t n)
{
    for (size_t i = 0; i < n; i++) for (size_t k = 0; k < n; k++) { double x = a[i * n + k]; for (size_t j = 0; j < n; j++) c[i * n + j] += x * b[k * n + j]; }
}
static void smooth(const double *a COUNT(n * n), double *b COUNT(n * n), size_t n)
{
    for (size_t i = 1; i + 1 < n; i++) for (size_t j = 1; j + 1 < n; j++) b[i * n + j] = (a[i * n + j - 1] + a[i * n + j + 1] + a[(i - 1) * n + j] + a[(i + 1) * n + j]) * 0.25;
}
int main(int argc, char **argv)
{
    size_t n = argc > 1 ? 20 : 700; (void)argv; double *a = malloc(n * n * sizeof *a), *b = malloc(n * n * sizeof *b), *c = calloc(n * n, sizeof *c);
    if (!a || !b || !c) return 1;
    for (size_t i = 0; i < n * n; i++) { a[i] = (double)(i % 7); b[i] = (double)(i % 5); }
    mul(a, b, c, n); for (int t = 0; t < 40; t++) { smooth(c, a, n); smooth(a, c, n); }
    double s = 0; for (size_t i = 0; i < n * n; i++) s += c[i]; printf("%.3f\n", s); free(a); free(b); free(c); return 0;
}

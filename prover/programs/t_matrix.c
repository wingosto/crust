#include "parallel.h"
#include <stdio.h>
#include <stdlib.h>
/* Rows of a matrix product, some rows for each job. */
struct part { const double *a COUNT(n * n), *b COUNT(n * n); double *c COUNT(rows * n); size_t n, first, rows; };
static void multiply(struct part *p)
{
    size_t n = p->n; const double *a = p->a, *b = p->b; double *c = p->c;
    for (size_t i = 0; i < p->rows; i++)
        for (size_t k = 0; k < n; k++) {
            double x = a[(p->first + i) * n + k];
            for (size_t j = 0; j < n; j++) c[i * n + j] += x * b[k * n + j];
        }
}
int main(void)
{
    size_t n = 1000, step = 20;
    double *a OWNED COUNT(n * n) = calloc(n * n, sizeof *a), *b OWNED COUNT(n * n) = calloc(n * n, sizeof *b), *c OWNED COUNT(n * n) = calloc(n * n, sizeof *c);
    if (!a || !b || !c) { free(a); free(b); free(c); return 1; }
    for (size_t i = 0; i < n * n; i++) { a[i] = (double)(i % 7); b[i] = (double)(i % 5); }
    struct part p[50] = {0};
    for (size_t i = 0; i < n / step; i++) p[i] = (struct part){a, b, c + i * step * n, n, i * step, step};
    parallel(multiply, p, n / step);
    double s = 0; for (size_t i = 0; i < n * n; i++) s += c[i];
    printf("%.0f\n", s); free(a); free(b); free(c); return 0;
}

/* Quicksort and a heap. */
#include <stdio.h>
#include <stdlib.h>
#include "notes.h"
static void quick(int *v COUNT(n), size_t n)
{
    if (n < 16) { for (size_t i = 1; i < n; i++) { int x = v[i]; size_t j = i; while (j > 0 && v[j - 1] > x) { v[j] = v[j - 1]; j--; } v[j] = x; } return; }
    int p = v[n / 2]; size_t i = 0, j = n - 1;
    for (;;) { while (v[i] < p) i++; while (v[j] > p) j--; if (i >= j) break; int t = v[i]; v[i] = v[j]; v[j] = t; i++; j--; }
    quick(v, i); quick(&v[i], n - i);
}
static void sift(int *v COUNT(n), size_t i, size_t n)
{
    for (;;) { size_t k = 2 * i + 1; if (k >= n) return; if (k + 1 < n && v[k + 1] > v[k]) k++; if (v[i] >= v[k]) return; int t = v[i]; v[i] = v[k]; v[k] = t; i = k; }
}
static void heap(int *v COUNT(n), size_t n) { for (size_t i = n / 2; i > 0; i--) sift(v, i - 1, n); for (size_t e = n; e > 1; e--) { int t = v[0]; v[0] = v[e - 1]; v[e - 1] = t; sift(v, 0, e - 1); } }
static void fill(int *v COUNT(n), size_t n) { unsigned r = 7; for (size_t i = 0; i < n; i++) { r = r * 1103515245u + 12345u; v[i] = (int)(r >> 8); } }
static int sorted(const int *v COUNT(n), size_t n) { for (size_t i = 1; i < n; i++) if (v[i - 1] > v[i]) return 0; return 1; }
int main(int argc, char **argv)
{
    size_t n = argc > 1 ? 1000 : 3000000; int *v = malloc(n * sizeof *v); (void)argv; if (!v) return 1;
    fill(v, n); quick(v, n); int a = sorted(v, n), x = v[n / 3]; fill(v, n / 2); heap(v, n / 2); printf("%d %d %d\n", a, sorted(v, n / 2), x); free(v); return 0;
}

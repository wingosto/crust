/* Base64 there and back, a checksum and a sieve. */
#include <stdio.h>
#include <stdlib.h>
#include "notes.h"
static const char digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
static size_t encode(const unsigned char *s COUNT(n), size_t n, char *d COUNT(room), size_t room)
{
    size_t k = 0;
    for (size_t i = 0; i + 2 < n && k + 4 <= room; i += 3) { unsigned x = (unsigned)s[i] << 16 | (unsigned)s[i + 1] << 8 | s[i + 2]; d[k] = digits[x >> 18 & 63]; d[k + 1] = digits[x >> 12 & 63]; d[k + 2] = digits[x >> 6 & 63]; d[k + 3] = digits[x & 63]; k += 4; }
    return k;
}
static size_t decode(const char *s COUNT(n), size_t n, unsigned char *d COUNT(room), size_t room)
{
    unsigned char back[256] = {0}; for (int i = 0; i < 64; i++) back[(unsigned char)digits[i]] = (unsigned char)i;
    size_t k = 0;
    for (size_t i = 0; i + 3 < n && k + 3 <= room; i += 4) { unsigned x = (unsigned)back[(unsigned char)s[i]] << 18 | (unsigned)back[(unsigned char)s[i + 1]] << 12 | (unsigned)back[(unsigned char)s[i + 2]] << 6 | back[(unsigned char)s[i + 3]]; d[k++] = (unsigned char)(x >> 16); d[k++] = (unsigned char)(x >> 8); d[k++] = (unsigned char)x; }
    return k;
}
static unsigned adler(const unsigned char *p COUNT(n), size_t n) { unsigned a = 1, b = 0; const unsigned char *end = &p[n]; for (; p < end; p++) { a = (a + *p) % 65521u; b = (b + a) % 65521u; } return b << 16 | a; }
static int primes(unsigned char *v COUNT(n), size_t n) { int c = 0; for (size_t i = 0; i < n; i++) v[i] = 0; for (size_t i = 2; i < n; i++) if (!v[i]) { c++; for (size_t j = i * i; j < n; j += i) v[j] = 1; } return c; }
int main(int argc, char **argv)
{
    size_t n = argc > 1 ? 3000 : 12000000, m = n / 3 * 4; (void)argv; unsigned char *a = malloc(n), *b = malloc(n); char *t = malloc(m); if (!a || !b || !t) return 1;
    unsigned r = 9; for (size_t i = 0; i < n; i++) { r = r * 1103515245u + 12345u; a[i] = (unsigned char)(r >> 16); }
    size_t k = decode(t, encode(a, n, t, m), b, n); unsigned x = adler(a, n), y = adler(b, k); printf("%u %u %d\n", x, y, primes(b, n)); free(a); free(b); free(t); return 0;
}

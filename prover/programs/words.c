/* Counts words in a hash table that grows. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"
struct slot { char word[16]; unsigned count; };
struct map { struct slot *v OWNED OPT COUNT(cap); size_t cap, n; };
static unsigned hash(const char *s COUNT(n), size_t n) { unsigned h = 2166136261u; for (size_t i = 0; i < n; i++) h = (h ^ (unsigned char)s[i]) * 16777619u; return h; }
static size_t find(const struct slot *v COUNT(cap), size_t cap WITH(cap > 0), const char *w COUNT(16), size_t n WITH(n < 16))
{
    size_t i = hash(w, n) & (cap - 1);
    while (v[i].count && memcmp(v[i].word, w, 16) != 0) i = (i + 1) & (cap - 1);
    return i;
}
static void grow(struct map *m)
{
    size_t cap = m->cap ? m->cap * 2 : 64, n = m->n; struct slot *v = calloc(cap, sizeof *v), *old OWNED = m->v;
    if (!v) exit(1);
    for (size_t i = 0; i < m->cap; i++) if (old[i].count) { size_t len = strlen(old[i].word); if (len < 16) { size_t k = find(v, cap, old[i].word, len); v[k] = old[i]; } }
    free(old); *m = (struct map){v, cap, n};
}
static void add(struct map *m, const char *s COUNT(n), size_t n WITH(n < 16))
{
    char w[16] = {0}; memcpy(w, s, n);
    if (m->n * 2 >= m->cap) grow(m);
    if (!m->v || !m->cap) return;
    size_t i = find(m->v, m->cap, w, n);
    if (!m->v[i].count) { memcpy(m->v[i].word, w, 16); m->n++; }
    m->v[i].count++;
}
int main(int argc, char **argv)
{
    size_t size = argc > 1 ? 1000 : 60000000, len = 0; char *text = malloc(size); (void)argv; if (!text) return 1;
    unsigned r = 1; while (len + 12 < size) { r = r * 1103515245u + 12345u; unsigned k = (r >> 16) % 20000u; for (int j = 0; j < 4; j++) { text[len++] = (char)('a' + k % 13u); k /= 13u; } text[len++] = ' '; }
    struct map m = {0}; size_t start = 0;
    for (size_t i = 0; i < len; i++) if (text[i] == ' ') { if (i - start < 16) add(&m, &text[start], i - start); start = i + 1; }
    unsigned long long s = 0; for (size_t i = 0; i < m.cap; i++) s = s * 31 + m.v[i].count;
    printf("%d words, %llu\n", (int)m.n, s); free(m.v); free(text); return 0;
}

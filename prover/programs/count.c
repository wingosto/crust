/* Counts the words in a file, with a hash map that grows. Makes its own file when none is given. */
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"

struct entry { const char *key OWNED OPT TEXT; int count; };
struct map { struct entry *e OWNED OPT COUNT(cap); size_t n, cap; };
struct top { const char *key TEXT OPT; int count; };

static void die(const char *why TEXT) { fprintf(stderr, "%s\n", why); exit(1); }

static size_t hash(const char *s TEXT)
{
    size_t h = 1469598103934665603u;
    for (size_t i = 0; s[i]; i++) h = (h ^ (unsigned char)s[i]) * 1099511628211u;
    return h;
}

static size_t find(const struct map *m, const char *key TEXT)
{
    size_t i = hash(key) & (m->cap - 1);
    for (;;) {
        const char *k = m->e[i].key;
        if (!k || strcmp(k, key) == 0) return i;
        i = (i + 1) & (m->cap - 1);
    }
}

static void grow(struct map *m)
{
    size_t cap = m->cap ? m->cap * 2 : 16;
    struct entry *e = calloc(cap, sizeof *e);
    if (!e) die("no memory");
    struct map to = {e, 0, cap};
    for (size_t i = 0; i < m->cap; i++) {
        if (!m->e[i].key) continue;
        struct entry x = TAKE(m->e[i]);
        size_t j = 0;
        if (x.key) j = find(&to, x.key);
        to.e[j] = x;
        to.n++;
    }
    free(m->e);
    *m = to;
}

static void add(struct map *m, const char *word TEXT)
{
    if (m->n * 2 >= m->cap) grow(m);
    size_t i = find(m, word);
    if (!m->e[i].key) {
        char *copy = strdup(word);
        if (!copy) die("no memory");
        m->e[i] = (struct entry){copy, 0};
        m->n++;
    }
    m->e[i].count++;
}

static void clear(struct map *m)
{
    for (size_t i = 0; i < m->cap; i++) free(TAKE(m->e[i].key));
    free(m->e);
    *m = (struct map){0};
}

static void read_words(struct map *m, FILE *f)
{
    char word[32];
    size_t n = 0;
    int c;
    do {
        c = fgetc(f);
        if (c != EOF && isalpha(c)) {
            if (n + 1 < sizeof word) word[n++] = (char)tolower(c);
        } else if (n) {
            word[n] = 0;
            add(m, word);
            n = 0;
        }
    } while (c != EOF);
}

static void make(const char *path TEXT)
{
    static const char *const part[] = {"al", "be", "cor", "du", "en", "fi", "gam", "ho"};
    FILE *f = fopen(path, "w");
    if (!f) die("cannot write");
    unsigned x = 12345;
    for (int i = 0; i < 400000; i++) {
        x = x * 1103515245u + 12345u;
        fprintf(f, "%s%s%s%c", part[x >> 16 & 7], part[x >> 20 & 7], part[x >> 24 & 7], i % 12 == 11 ? '\n' : ' ');
    }
    fclose(f);
}

int main(int argc, char **argv)
{
    const char *path = "count_words.tmp";
    if (argc > 1) path = argv[1];
    else make(path);
    FILE *f = fopen(path, "r");
    if (!f) die("cannot read");
    struct map m = {0};
    for (int k = 0; k < 5; k++) { rewind(f); read_words(&m, f); }
    fclose(f);
    if (argc < 2) remove(path);
    int best = 0;
    size_t at = 0;
    long total = 0;
    for (size_t i = 0; i < m.cap; i++) {
        total += m.e[i].count;
        if (m.e[i].count > best) { best = m.e[i].count; at = i; }
    }
    const char *k = m.cap ? m.e[at].key : 0;
    if (k) printf("%d words, %ld in all, most often %s (%d)\n", (int)m.n, total, k, best);
    clear(&m);
    return 0;
}

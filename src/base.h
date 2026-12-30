/* What everything else is made of: lists that grow, text, names as numbers, maps from number to number.
 * Everything points to everything else by index, so nothing has two owners. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"

static void full(void) { fputs("crust: out of memory\n", stderr); exit(3); }

#define LIST(name, type) \
    struct name { type *v OWNED OPT COUNT(cap); size_t n, cap; }; \
    static int name##_add(struct name *l, type x) \
    { \
        if (l->n == l->cap) { \
            size_t n = l->n, cap = l->cap ? l->cap * 2 : 16; \
            type *v OWNED = l->v; \
            v = realloc(v, cap * sizeof *v); \
            if (!v) { full(); abort(); } \
            *l = (struct name){v, n, cap}; \
        } \
        l->v[l->n] = x; \
        l->n++; \
        return (int)l->n - 1; \
    }

LIST(ints, int)
LIST(text, char)

static void put_n(struct text *t, const char *s COUNT(n), size_t n) { for (size_t i = 0; i < n; i++) text_add(t, s[i]); }
static void put(struct text *t, const char *s TEXT) { size_t n = strlen(s); put_n(t, s, n); }
static void put_int(struct text *t, long long x) { char b[32]; snprintf(b, sizeof b, "%lld", x); put(t, b); }

/* A map from a number that is not negative to another one. It remembers the order in which things came. */
struct pair { int k, v; };
LIST(pairs, struct pair)
struct map { struct pairs p; struct ints spot; };
static size_t spread(int k) { return (size_t)((unsigned)k * 2654435769u >> 3); }
static int map_find(const struct map *m, int k)
{
    size_t n = m->spot.n;
    if (!n) return -1;
    for (size_t i = spread(k) & (n - 1);; i = (i + 1) & (n - 1)) {
        int x = m->spot.v[i];
        if (!x) return -1;
        if (m->p.v[x - 1].k == k) return x - 1;
    }
}
static int map_get(const struct map *m, int k) { int i = map_find(m, k); return i < 0 ? -1 : m->p.v[i].v; }
static int map_has(const struct map *m, int k) { return map_find(m, k) >= 0; }
static void map_place(struct map *m, int k, int at)
{
    size_t n = m->spot.n, i = spread(k) & (n - 1);
    while (m->spot.v[i]) i = (i + 1) & (n - 1);
    m->spot.v[i] = at + 1;
}
static void map_set(struct map *m, int k, int v)
{
    int i = map_find(m, k);
    if (i >= 0) { m->p.v[i].v = v; return; }
    struct pair x = {k, v};
    int at = pairs_add(&m->p, x);
    if (m->p.n * 2 > m->spot.n) {
        size_t n = m->spot.n ? m->spot.n * 2 : 16;
        m->spot.n = 0;
        for (size_t j = 0; j < n; j++) ints_add(&m->spot, 0);
        for (size_t j = 0; j < m->p.n; j++) if (m->p.v[j].k >= 0) map_place(m, m->p.v[j].k, (int)j);
    } else map_place(m, k, at);
}
static void map_drop(struct map *m, int k) { int i = map_find(m, k); if (i >= 0) m->p.v[i].k = -1; }
static void map_free(struct map m) { free(m.p.v); free(m.spot.v); }

/* Every word of the program once, as a number. */
struct names { struct text chars; struct ints at, spot; };
static const char *word(const struct names *n, int id) FROM(n) TEXT { return &n->chars.v[n->at.v[id]]; }
static unsigned hash(const char *s COUNT(n), size_t n) { unsigned h = 2166136261u; for (size_t i = 0; i < n; i++) h = (h ^ (unsigned char)s[i]) * 16777619u; return h; }
static size_t name_spot(const struct names *n, const char *s COUNT(len), size_t len)
{
    size_t size = n->spot.n;
    for (size_t i = hash(s, len) & (size - 1);; i = (i + 1) & (size - 1)) {
        int x = n->spot.v[i];
        if (!x) return i;
        const char *w = word(n, x - 1);
        if (strlen(w) == len && !memcmp(w, s, len)) return i;
    }
}
/* s may not point into n: what comes from there has a number already */
static int name(struct names *n, const char *s COUNT(len), size_t len)
{
    if (n->at.n * 2 >= n->spot.n) {
        size_t size = n->spot.n ? n->spot.n * 2 : 1024;
        n->spot.n = 0;
        for (size_t j = 0; j < size; j++) ints_add(&n->spot, 0);
        for (size_t j = 0; j < n->at.n; j++) { const char *w = word(n, (int)j); size_t i = name_spot(n, w, strlen(w)); n->spot.v[i] = (int)j + 1; }
    }
    size_t i = name_spot(n, s, len);
    if (n->spot.v[i]) return n->spot.v[i] - 1;
    int at = (int)n->chars.n;
    put_n(&n->chars, s, len);
    text_add(&n->chars, 0);
    int id = ints_add(&n->at, at);
    n->spot.v[i] = id + 1;
    return id;
}
static int name_text(struct names *n, const char *s TEXT) { size_t len = strlen(s); return name(n, s, len); }
static int name_of(struct names *n, const struct text *t) { return t->n ? name(n, t->v, t->n) : name(n, "", 0); }
static void names_free(struct names n) { free(n.chars.v); free(n.at.v); free(n.spot.v); }

static int is_digit(int c) { return c >= '0' && c <= '9'; }
static int is_letter(int c) { return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c == '_'; }
static int is_word(int c) { return is_letter(c) || is_digit(c); }
static int is_space(int c) { return c == ' ' || c >= 9 && c <= 13; }

/* The whole file; 0 if it cannot be read */
static int read_file(struct text *t, const char *path TEXT)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    char b[4096]; size_t n;
    while ((n = fread(b, 1, sizeof b, f)) > 0) put_n(t, b, n);
    fclose(f);
    return 1;
}

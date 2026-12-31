/* A list that owns its texts, a table of lists, and a tree whose nodes have a list of children. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"

struct names { const char *OWNED OPT TEXT *v OWNED OPT COUNT(cap); size_t n, cap; };
struct node { int k; struct node *OWNED OPT child[3]; };

static void add(struct names *l, const char *s TEXT)
{
    if (l->n == l->cap) {
        size_t n = l->n, cap = l->cap ? l->cap * 2 : 2;
        const char *OWNED OPT TEXT *v OWNED = l->v;
        v = realloc(v, cap * sizeof *v);
        if (!v) abort();
        *l = (struct names){v, n, cap};
    }
    l->v[l->n] = strdup(s);
    l->n++;
}

static const char *pop(struct names *l) OWNED OPT TEXT
{
    if (!l->n) return NULL;
    l->n--;
    return TAKE(l->v[l->n]);
}

static int by_text(const void *a, const void *b)
{
    const char *OWNED OPT TEXT const *x = a;
    const char *OWNED OPT TEXT const *y = b;
    return *x && *y ? strcmp(*x, *y) : 0;
}

static struct node *grow(int k, int deep) OWNED
{
    struct node *n OWNED = calloc(1, sizeof *n);
    if (!n) abort();
    n->k = k;
    for (int i = 0; i < 3 && deep; i++) n->child[i] = grow(k * 3 + i, deep - 1);
    return n;
}

static int sum(const struct node *n)
{
    int s = n->k;
    for (int i = 0; i < 3; i++) if (n->child[i]) s += sum(n->child[i]);
    return s;
}

static void cut(struct node *n OWNED)
{
    for (int i = 0; i < 3; i++) {
        struct node *c OWNED = TAKE(n->child[i]);
        if (c) cut(c);
    }
    free(n);
}

int main(void)
{
    struct names l = {0};
    add(&l, "plum"); add(&l, "fig"); add(&l, "pear"); add(&l, "apple");
    qsort(l.v, l.n, sizeof *l.v, by_text);
    const char *last OWNED = pop(&l);
    if (last) printf("%s:", last);
    free(last);
    for (size_t i = 0; i < l.n; i++) if (l.v[i]) printf(" %s", l.v[i]);
    for (size_t i = 0; i < l.n; i++) free(TAKE(l.v[i]));
    free(l.v);
    struct node *t OWNED = grow(1, 3);
    printf("\n%d\n", sum(t));
    cut(t);
    return 0;
}

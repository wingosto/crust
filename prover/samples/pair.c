#include <stdio.h>
#include <stdlib.h>
#include "notes.h"
struct list { int *v OWNED OPT COUNT(cap); size_t n ATMOST(cap), cap; };
static int init(struct list *l, size_t n) { l->v = malloc(n * sizeof *l->v); if (!l->v) return 0; l->n = 0; l->cap = n; return 1; }
static int push(struct list *l, int x)
{
    if (l->n == l->cap) {
        l->cap = l->cap ? l->cap * 2 : 1;
        l->v = realloc(l->v, l->cap * sizeof *l->v);
        if (!l->v) { l->cap = 0; l->n = 0; return 0; }
    }
    l->v[l->n++] = x;
    return 1;
}
static void end(struct list *l) { free(l->v); l->v = NULL; l->n = 0; l->cap = 0; }
int main(void) { struct list l = {0}; if (!init(&l, 2)) return 1; for (int i = 0; i < 9; i++) push(&l, i); for (size_t i = 0; i < l.n; i++) printf("%d", l.v[i]); printf(" %zu\n", l.cap); l.n = 1; l.cap = 3; end(&l); return 0; }

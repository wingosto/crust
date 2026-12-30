/* A search tree and a linked list, made and freed node by node. */
#include <stdio.h>
#include <stdlib.h>
#include "notes.h"
struct tree { int key, n; struct tree *l OWNED OPT, *r OWNED OPT; };
struct item { int key; struct item *next OWNED OPT; };
static struct tree *insert(struct tree *t OWNED OPT, int key) OWNED OPT
{
    if (!t) { t = malloc(sizeof *t); if (!t) exit(1); *t = (struct tree){key, 1, 0, 0}; return t; }
    if (key < t->key) t->l = insert(t->l, key); else if (key > t->key) t->r = insert(t->r, key); else t->n++;
    return t;
}
static int count(const struct tree *t OPT, int key) { while (t) { if (key == t->key) return t->n; t = key < t->key ? t->l : t->r; } return 0; }
static void drop(struct tree *t OWNED OPT) { if (!t) return; drop(t->l); drop(t->r); free(t); }
int main(int argc, char **argv)
{
    int n = argc > 1 ? 100 : 400000; (void)argv; struct tree *t = 0; struct item *h = 0; unsigned r = 3; long long s = 0;
    for (int i = 0; i < n; i++) { r = r * 1103515245u + 12345u; int k = (int)((r >> 12) % 200000u); t = insert(t, k); struct item *x = malloc(sizeof *x); if (!x) return 1; *x = (struct item){k, h}; h = x; }
    for (const struct item *i = h; i; i = i->next) s += count(t, i->key) * (long long)(i->key % 9);
    while (h) { struct item *x OWNED = h->next; free(h); h = x; }
    drop(t); printf("%lld\n", s); return 0;
}

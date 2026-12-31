/* The address of a local pointer: a function that fills in, takes over or swaps what a local owns. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"

struct item { int k; struct item *next OWNED OPT; };

static int make(const char *OWNED OPT TEXT *out, const char *from TEXT)
{
    *out = strdup(from);
    return *out != NULL;
}
static void swap(const char *OWNED OPT TEXT *a, const char *OWNED OPT TEXT *b)
{
    const char *t OWNED = TAKE(*a);
    *a = TAKE(*b);
    *b = t;
}
static void push(struct item *OWNED OPT *head, int k)
{
    struct item *q OWNED = calloc(1, sizeof *q);
    if (!q) abort();
    q->k = k;
    q->next = TAKE(*head);
    *head = q;
}
static int row(int *OWNED OPT COUNT(4) *out)
{
    *out = calloc(4, sizeof(int));
    return *out != NULL;
}
int main(void)
{
    const char *a = NULL, *b;
    if (!make(&a, "one") || !make(&b, "two")) return 1;
    swap(&a, &b);
    if (a && b) printf("%s %s\n", a, b);
    free((char *)a);
    free((char *)b);

    struct item *list = NULL;
    for (int i = 0; i < 3; i++) push(&list, i);
    for (const struct item *q = list; q; q = q->next) printf("%d\n", q->k);
    while (list) { struct item *n OWNED = TAKE(list->next); free(list); list = n; }

    int *v = NULL;
    if (row(&v) && v) { v[3] = 5; printf("%d\n", v[3]); }
    free(v);
    return 0;
}

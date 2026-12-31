/* The library functions that have rules of their own: a list of "name amount" is read, sorted and shown. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"

struct item { char name[12]; double amount; };

static int by_amount(const void *a, const void *b)
{
    const struct item *x = a, *y = b;
    return x->amount < y->amount ? 1 : x->amount > y->amount ? -1 : strcmp(x->name, y->name);
}

static size_t read_items(char *text TEXT, struct item *items COUNT(room), size_t room)
{
    size_t n = 0;
    for (char *word = strtok(text, ";\n"); word && n < room; word = strtok(NULL, ";\n")) {
        const char *space = memchr(word, ' ', strlen(word));
        if (!space) continue;
        char *end;
        double amount = strtod(space, &end);
        if (end == space || *end) continue;
        snprintf(items[n].name, sizeof items[n].name, "%.*s", (int)(space - word), word);
        items[n].amount = amount;
        n++;
    }
    return n;
}

int main(void)
{
    char text[] = "pear 3.5;fig 12\nplum x;apple 3.5;;nut 1e2;bad 4z";
    struct item items[8] = {0};
    size_t n = read_items(text, items, 8);
    qsort(items, n, sizeof *items, by_amount);
    for (size_t i = 0; i < n; i++) printf("%s %g\n", items[i].name, items[i].amount);
    div_t d = div((int)n, 3);
    printf("%d %d\n", d.quot, d.rem);
    return 0;
}

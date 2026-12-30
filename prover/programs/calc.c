/* A small language: text to a tree, the tree made simpler, then worked out many times. */
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"

enum kind { NUM, VAR, OP };
struct pair { struct expr *a OWNED OPT, *b OWNED OPT; int (*f)(int, int); };
struct expr {
    enum kind kind;
    union {
        int num WHEN(kind == NUM);
        int var WHEN(kind == VAR);
        struct pair op WHEN(kind == OP);
    } u;
};
struct reader { const char *s TEXT; size_t at; };

static int add(int a, int b) { return (int)((unsigned)a + (unsigned)b); }
static int sub(int a, int b) { return (int)((unsigned)a - (unsigned)b); }
static int mul(int a, int b) { return (int)((unsigned)a * (unsigned)b); }
static int divide(int a, int b) { return b == 0 || b == -1 ? 0 : a / b; }
static const struct sign { char c; int level; int (*f)(int, int); } signs[] = {{'+', 1, add}, {'-', 1, sub}, {'*', 2, mul}, {'/', 2, divide}};

static struct expr *node(struct expr e) OWNED
{
    struct expr *p = malloc(sizeof *p);
    if (!p) exit(1);
    *p = e;
    return p;
}

static void done(struct expr *e OWNED OPT)
{
    if (!e) return;
    if (e->kind == OP) { done(TAKE(e->u.op.a)); done(TAKE(e->u.op.b)); }
    free(e);
}

static char next(struct reader *r)
{
    while (r->s[r->at] == ' ') r->at++;
    return r->s[r->at];
}

static struct expr *parse(struct reader *r, int level) OWNED;
static struct expr *one(struct reader *r) OWNED
{
    char c = next(r);
    if (c == '(') {
        r->at++;
        struct expr *e = parse(r, 0);
        if (next(r) == ')') r->at++;
        return e;
    }
    if (c >= 'a' && c <= 'z') { r->at++; return node((struct expr){VAR, {.var = c - 'a'}}); }
    int n = 0;
    while (c >= '0' && c <= '9') { n = n * 10 + (c - '0'); r->at++; c = r->s[r->at]; }
    return node((struct expr){NUM, {.num = n}});
}

static struct expr *parse(struct reader *r, int level)
{
    struct expr *left = one(r);
    for (;;) {
        char c = next(r);
        size_t i = 0;
        while (i < sizeof signs / sizeof signs[0] && signs[i].c != c) i++;
        if (i == sizeof signs / sizeof signs[0] || signs[i].level <= level) return left;
        r->at++;
        struct expr *right = parse(r, signs[i].level);
        left = node((struct expr){OP, {.op = {left, right, signs[i].f}}});
    }
}

static int work(const struct expr *e, const int *vars COUNT(26))
{
    switch (e->kind) {
    case NUM: return e->u.num;
    case VAR: return vars[e->u.var];
    case OP: {
        int a = e->u.op.a ? work(e->u.op.a, vars) : 0;
        int b = e->u.op.b ? work(e->u.op.b, vars) : 0;
        return e->u.op.f ? e->u.op.f(a, b) : 0;
    }
    }
    return 0;
}

int main(void)
{
    struct reader r = {"(a + 3) * (b - 2) + a * a / (c + 1) - 7 * (d + 2 * (a + b))", 0};
    struct expr *e = parse(&r, 0);
    int vars[26] = {0};
    unsigned sum = 0;
    for (int i = 0; i < 6000000; i++) {
        vars[0] = i & 255; vars[1] = i >> 3 & 63; vars[2] = i & 7; vars[3] = i % 11;
        sum = sum * 31 + (unsigned)work(e, vars);
    }
    printf("%u\n", sum);
    done(e);
    return 0;
}

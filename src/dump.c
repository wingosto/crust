/* Prints everything the reader understood of a preprocessed file. prover/same_read.py compares it with the Python version. */
#include "read.h"
#include "parse.h"
static void show_node(const struct reader *r, int e); static void show_type(const struct reader *r, int t);
static void show_word(const struct reader *r, int id) { fputs(say(r, id), stdout); }
static void show_list(const struct reader *r, struct node n) { putchar('['); for (int i = 0; i < n.n; i++) { if (i) putchar(' '); show_node(r, r->kids.v[n.at + i]); } putchar(']'); }
static void show_notes(const struct reader *r, struct type t)
{
    putchar('{');
    for (int i = 0; i < t.nnotes; i += 2) { if (i) putchar(' '); show_word(r, r->kids.v[t.notes + i]); int e = r->kids.v[t.notes + i + 1]; if (e) { putchar('='); show_node(r, e); } }
    putchar('}');
}
static void show_type(const struct reader *r, int t)
{
    if (!t) { putchar('-'); return; }
    struct type y = r->types.v[t];
    const char *k = y.k == Y_INT ? "int" : y.k == Y_VOID ? "void" : y.k == Y_PTR ? "ptr" : y.k == Y_ARR ? "arr" : y.k == Y_STRUCT ? "struct" : y.k == Y_UNION ? "union" : y.k == Y_FN ? "fn" : y.k == Y_NAMED ? "named" : "func";
    printf("<%s%s '", k, y.fixed ? " const" : ""); show_word(r, y.text); printf("' "); show_node(r, y.size); printf(" (");
    for (int i = 0; i < y.nparams; i += 2) { if (i) putchar(' '); show_word(r, r->kids.v[y.params + i]); putchar(':'); show_type(r, r->kids.v[y.params + i + 1]); }
    printf(") "); show_notes(r, y); putchar(' '); show_type(r, y.to); putchar('>');
}
static void show_node(const struct reader *r, int e)
{
    if (!e) { putchar('-'); return; }
    struct node n = r->nodes.v[e]; const char *k;
#define PART(x) { putchar(' '); show_node(r, x); }
    switch (n.k) {
    case E_NUM: k = "num"; break; case E_CHR: k = "chr"; break; case E_STR: k = "str"; break; case E_ID: k = "id"; break; case E_PAR: k = "par"; break; case E_UN: k = "un"; break; case E_POST: k = "post"; break;
    case E_BIN: k = "bin"; break; case E_SET: k = "set"; break; case E_COMMA: k = "comma"; break; case E_AT: k = "at"; break; case E_IF: k = "if"; break; case E_MEM: k = "mem"; break; case E_CALL: k = "call"; break;
    case E_CAST: k = "cast"; break; case E_SIZET: k = "sizeT"; break; case E_SIZEE: k = "sizeE"; break; case E_LIT: k = "lit"; break; case E_INIT: k = "init"; break; case E_ITEM: k = "item"; break;
    case S_BLOCK: k = "block"; break; case S_EMPTY: k = "empty"; break; case S_IF: k = "if"; break; case S_WHILE: k = "while"; break; case S_FOR: k = "for"; break; case S_SWITCH: k = "switch"; break; case S_CASE: k = "case"; break;
    case S_BREAK: k = "break"; break; case S_CONTINUE: k = "continue"; break; case S_GOTO: k = "goto"; break; case S_RETURN: k = "return"; break; case S_LABEL: k = "label"; break; case S_DO: k = "do"; break;
    case S_DECL: k = "decl"; break; case S_VAR: k = "var"; break; default: k = "expr"; break;
    }
    printf("(%s", k);
    if (n.k >= S_BLOCK && n.k != S_VAR) { putchar(' '); show_word(r, n.file); printf(":%d", n.line); }
    switch (n.k) {
    case E_NUM: case E_CHR: case E_STR: case E_ID: case S_GOTO: case S_LABEL: putchar(' '); show_word(r, n.s); break;
    case S_EMPTY: if (n.s) { putchar(' '); show_word(r, n.s); } break;
    case E_UN: case E_POST: putchar(' '); show_word(r, n.s); PART(n.a) break;
    case E_BIN: case E_SET: putchar(' '); show_word(r, n.s); PART(n.a) PART(n.b) break;
    case E_COMMA: case E_AT: PART(n.a) PART(n.b) break;
    case E_PAR: case E_SIZEE: case S_CASE: case S_RETURN: case S_EXPR: PART(n.a) break;
    case E_IF: case S_IF: PART(n.a) PART(n.b) PART(n.c) break;
    case E_MEM: PART(n.a) putchar(' '); show_word(r, n.s); break;
    case E_CALL: PART(n.a) putchar(' '); show_list(r, n); break;
    case E_CAST: putchar(' '); show_type(r, n.t); PART(n.a) break;
    case E_SIZET: putchar(' '); show_type(r, n.t); break;
    case E_LIT: putchar(' '); show_type(r, n.t); putchar(' '); show_list(r, n); break;
    case E_INIT: case S_BLOCK: case S_DECL: putchar(' '); show_list(r, n); break;
    case E_ITEM: for (int i = 0; i < n.n; i++) { putchar('.'); show_word(r, r->kids.v[n.at + i]); } PART(n.a) break;
    case S_WHILE: case S_SWITCH: case S_DO: PART(n.a) PART(n.b) break;
    case S_FOR: PART(n.a) PART(n.b) PART(n.c) PART(n.d) break;
    case S_VAR: putchar(' '); show_word(r, n.s); putchar(' '); show_type(r, n.t); PART(n.a) break;
    default: break;
    }
    putchar(')');
}
static void show_set(const struct reader *r, const char *what TEXT, const struct map *m) { for (size_t i = 0; i < m->p.n; i++) if (m->p.v[i].k >= 0) { printf("%s ", what); show_word(r, m->p.v[i].k); putchar('\n'); } }
static void show_types(const struct reader *r, const char *what TEXT, const struct map *m) { for (size_t i = 0; i < m->p.n; i++) if (m->p.v[i].k >= 0) { printf("%s ", what); show_word(r, m->p.v[i].k); putchar(' '); show_type(r, m->p.v[i].v); putchar('\n'); } }
static void show_sum(const struct reader *r, const char *what TEXT, struct sum s) { printf("%s ", what); show_word(r, s.text); putchar(' '); show_word(r, s.m); putchar(' '); show_word(r, s.e); putchar(' '); show_node(r, s.c); putchar(' '); show_node(r, s.z); putchar('\n'); }
static void show(struct reader *r)
{
    static const char kinds[] = "nscio e";
    for (size_t i = 0; i < r->t.n; i++) { struct tok k = r->t.v[i]; printf("t %c %d %d %d %d ", kinds[k.k], k.at, k.end, k.line, k.sys); show_word(r, k.file); putchar(' '); show_word(r, k.v); putchar('\n'); }
    for (size_t i = 0; i < r->odd.n; i++) { printf("odd "); show_word(r, r->odd.v[i]); putchar('\n'); }
    for (size_t i = 0; i + 1 < r->skipped.n; i += 2) { printf("skipped "); show_word(r, r->skipped.v[i]); putchar(' '); show_word(r, r->skipped.v[i + 1]); putchar('\n'); }
    if (r->bad) { printf("REFUSED "); show_word(r, r->why); putchar('\n'); return; }
    show_types(r, "typedef", &r->typedefs); show_types(r, "global", &r->globals);
    for (size_t i = 0; i < r->structs.p.n; i++) {
        struct pair p = r->structs.p.v[i];
        if (p.k < 0) continue;
        struct members m = r->shapes.v[p.v];
        printf("struct "); show_word(r, p.k);
        for (int j = 0; j < m.n; j += 2) { putchar(' '); show_word(r, r->kids.v[m.at + j]); putchar(':'); show_type(r, r->kids.v[m.at + j + 1]); }
        putchar('\n');
    }
    show_set(r, "const", &r->consts); show_set(r, "inside", &r->inside); show_set(r, "outside", &r->outside); show_set(r, "static", &r->mine_static); show_set(r, "hasinit", &r->hasinit); show_set(r, "vec", &r->vec);
    for (size_t i = 0; i < r->enums.p.n; i++) { struct pair p = r->enums.p.v[i]; struct num x = r->nums.v[p.v]; printf("enum "); show_word(r, p.k); printf(" %s%llu\n", x.neg ? "-" : "", x.v); }
    for (size_t i = 0; i < r->values.p.n; i++) { struct pair p = r->values.p.v[i]; printf("value "); show_word(r, p.k); putchar(' '); show_node(r, p.v); putchar('\n'); }
    for (size_t i = 0; i < r->sums.n; i++) show_sum(r, "sum", r->sums.v[i]);
    for (size_t i = 0; i < r->facts.n; i++) show_sum(r, "fact", r->facts.v[i]);
    for (size_t i = 0; i < r->fns.n; i++) {
        struct fn f = r->fns.v[i];
        printf("fn "); show_word(r, f.name); printf(" %d %d %d %d %d ", f.stops, f.start, f.body, f.brace, f.end); show_word(r, f.file); putchar(' '); show_type(r, f.t); putchar('\n');
    }
    for (size_t i = 0; i < r->fns.n; i++) {
        struct fn f = r->fns.v[i];
        if (!f.body || r->t.v[f.brace].sys) continue;
        r->i = f.brace; r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0;
        int s = stmt(r);
        printf("body "); show_word(r, f.name); putchar(' ');
        if (r->bad) { printf("REFUSED "); show_word(r, r->why); } else show_node(r, s);
        putchar('\n');
    }
    printf("threaded %d anon %d\n", r->threaded, r->anon);
}
int main(int argc, char **argv)
{
    for (int i = 1; i < argc; i++) {
        struct reader r = {0}; struct text x = {0};
        if (!read_file(&x, argv[i])) { printf("cannot read %s\n", argv[i]); free(x.v); return 1; }
        words_first(&r);
        put_n(&r.text, x.v, x.n);
        node_none(&r);
        split(&r, &x); promises(&r); top(&r); show(&r);
        printf("=====\n");
        free(x.v); reader_free(r);
    }
    return 0;
}

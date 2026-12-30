/* Prints everything the reader understood of a preprocessed file. prover/same_read.py compares it with the Python version. */
#include "read.h"
#include "parse.h"
#include "types.h"
#include "owners.h"
#include "write.h"
#include "threads.h"
#include "unit.h"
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
    const char *k = y.k ? kind_name(y.k) : "init";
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
static void show(struct reader *r, int after)      /* after: the words of system headers were compared before */
{
    static const char kinds[] = "nscio e";
    for (size_t i = 0; i < r->t.n; i++) { struct tok k = r->t.v[i]; if (after && k.sys) continue; printf("t %c %d %d %d %d ", kinds[k.k], k.at, k.end, k.line, k.sys); show_word(r, k.file); putchar(' '); show_word(r, k.v); putchar('\n'); }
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
/* ---- what each expression is, for part 2 */
static int failed(struct reader *r, int at)      /* says what went wrong, and goes on */
{
    if (!r->bad) return 0;
    putchar('!'); show_word(r, r->why); putchar('\n');
    r->bad = 0; r->dead = 0; r->i = at; r->deep = 0; r->tmp.n = 0;
    return 1;
}
static void show_sorted(const struct reader *r, struct map m)
{
    struct ints o = {0};
    for (size_t i = 0; i < m.p.n; i++) { ints_add(&o, m.p.v[i].k); for (size_t j = o.n - 1; j && strcmp(say(r, o.v[j]), say(r, o.v[j - 1])) < 0; j--) { int x = o.v[j]; o.v[j] = o.v[j - 1]; o.v[j - 1] = x; } }
    for (size_t i = 0; i < o.n; i++) { putchar(' '); show_word(r, o.v[i]); }
    putchar('\n'); free(o.v); map_free(m);
}
static void look(struct reader *r, int e)
{
    int at = r->i; struct node n = nd(r, e);
    printf("E "); show_node(r, e); printf("\nt ");
    int t = typ(r, e);
    if (!failed(r, at)) {
        show_type(r, t); printf("\nh ");
        if (n.k != E_INIT) {
            int h = holds(r, t, H_PTR) * 64 + holds(r, t, H_OWNED) * 32 + holds(r, t, H_MINE) * 16 + holds(r, t, H_LENT) * 8 + holds(r, t, H_RAW) * 4 + muts(r, t) * 2 + is_char(r, t);
            if (!failed(r, at)) printf("%d\n", h);
        } else putchar('\n');
    }
    printf("p ");
    int p = null(r, e) * 2 + pure(r, e);
    if (!failed(r, at)) printf("%d\n", p);
    struct map m = {0}, c = {0};
    printf("n"); names(r, e, &m);
    if (failed(r, at)) map_free(m); else show_sorted(r, m);
    printf("c"); changed(r, e, &c); show_sorted(r, c);
    if (n.k == E_CALL) { printf("f "); int f = callee(r, e); if (!failed(r, at)) { show_type(r, f); putchar('\n'); } }
    if (n.k == E_SET) { printf("m "); int l = typ(r, n.a); if (!r->bad) match(r, l, n.b); if (!failed(r, at)) printf("ok\n"); }
}
static void look_all(struct reader *r, int e)
{
    struct ints all = {0};
    walk(r, e, &all);
    for (size_t i = 0; i < all.n; i++) if (nd(r, all.v[i]).k != E_ITEM) look(r, all.v[i]);
    free(all.v);
}
static void probe(struct reader *r, int x)
{
    if (!x) return;
    struct node n = nd(r, x);
    if (n.k < S_BLOCK) { look_all(r, x); return; }
    if (n.k == S_BLOCK || n.k == S_FOR) scope_open(r);
    for (int i = 0; i < n.n; i++) {
        int q = r->kids.v[n.at + i]; struct node v = nd(r, q);
        if (n.k != S_DECL) { probe(r, q); continue; }
        if (v.a) { look_all(r, v.a); int at = r->i; printf("m "); match(r, v.t, v.a); if (!failed(r, at)) printf("ok\n"); }
        scope_add(r, v.s, v.t);
    }
    if (n.k != S_VAR) { probe(r, n.a); probe(r, n.b); probe(r, n.c); probe(r, n.d); }
    if (n.k == S_BLOCK || n.k == S_FOR) scope_close(r);
}
static void show_types_of(struct reader *r, int after)      /* only functions after this line */
{
    show_types(r, "lib", &r->lib); show_types(r, "known", &r->known);
    if (r->bad) { printf("REFUSED "); show_word(r, r->why); putchar('\n'); return; }
    for (size_t i = 0; i < r->fns.n; i++) {
        struct fn f = r->fns.v[i];
        if (!f.body || r->t.v[f.brace].sys || r->t.v[f.tok].line <= after) continue;
        r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; r->i = f.brace;
        printf("body "); show_word(r, f.name); putchar(' ');
        int s = ast(r, (int)i);
        if (failed(r, f.brace)) continue;
        show_node(r, s); putchar('\n');
        scope_clear(r); r->i = f.brace;
        struct type y = ty(r, f.t);
        for (int k = 0; k < y.nparams; k += 2) { int n = r->kids.v[y.params + k], t = r->kids.v[y.params + k + 1]; scope_add(r, n, t); }
        probe(r, s);
    }
    printf("used"); struct map m = TAKE(r->used); show_sorted(r, m);
}
/* ---- who owns what: the state after every statement */
static void show_owners(struct reader *r, int after)
{
    if (r->bad) { printf("REFUSED "); show_word(r, r->why); putchar('\n'); return; }
    touching(r);
    struct map m = map_copy(&r->o.touch);
    printf("touch"); show_sorted(r, m);
    for (size_t i = 0; i < r->fns.n; i++) {
        struct fn f = r->fns.v[i];
        if (!f.body || r->t.v[f.brace].sys || r->t.v[f.tok].line <= after) continue;
        r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; r->i = f.brace;
        printf("owners "); show_word(r, f.name); putchar('\n');
        int s = ast(r, (int)i);
        if (failed(r, f.brace)) continue;
        r->fns.v[i].body = s; r->i = f.brace; r->o.trace = 1;
        begin_fn(r, (int)i); owners(r, (int)i);
        if (!failed(r, f.brace)) printf("fine\n");
    }
    m = map_copy(&r->o.loose); printf("loose"); show_sorted(r, m);
    m = map_copy(&r->o.borrows); printf("borrows"); show_sorted(r, m);
}
/* ---- each function as it is written out, and what was asked on the way */
static void show_threads(const struct reader *r)
{
    for (size_t i = 0; i < r->w.race.p.n; i++) if (r->w.race.p.v[i].k >= 0) { printf("race "); show_word(r, r->w.race.p.v[i].k); putchar(' '); show_word(r, r->w.race.p.v[i].v); putchar('\n'); }
    for (size_t i = 0; i < r->w.workers.p.n; i++) { printf("worker "); show_word(r, r->w.workers.p.v[i].k); putchar(' '); show_word(r, r->w.workers.p.v[i].v); putchar('\n'); }
    for (size_t i = 0; i + 1 < r->w.calls.n; i += 2) { printf("const call "); show_word(r, r->w.calls.v[i]); putchar(' '); show_word(r, r->w.calls.v[i + 1]); putchar('\n'); }
}
static void show_code(struct reader *r, int after)
{
    if (r->bad) { printf("REFUSED "); show_word(r, r->why); putchar('\n'); return; }
    touching(r);
    for (size_t i = 0; i < r->fns.n; i++) {
        struct fn f = r->fns.v[i];
        if (!f.body || r->t.v[f.brace].sys || r->t.v[f.tok].line <= after) continue;
        r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; r->i = f.brace;
        printf("code "); show_word(r, f.name); putchar('\n');
        size_t from = r->w.log.n; int s = body_code(r, (int)i);
        if (failed(r, f.brace)) continue;
        s = checked(r, (int)i);
        if (!failed(r, f.brace)) show_word(r, s);
        for (size_t k = from; k < r->w.log.n; k++) { struct check c = r->w.log.v[k]; printf("? %d ", (int)k + 1); show_word(r, c.file); printf(":%d %d ", c.line, c.kind); show_word(r, c.i); printf(" | "); show_word(r, c.n); printf(" | "); show_word(r, c.key); putchar(' '); show_word(r, c.name); putchar(' '); show_node(r, c.node); putchar('\n'); }
    }
    for (size_t i = 0; i < r->w.starts.n; i++) { printf("start "); show_word(r, r->w.starts.v[i]); putchar('\n'); }
    printf("ours"); for (size_t i = 0; i < r->w.ours.n; i++) printf(" %d", r->w.ours.v[i]);
    struct map a = map_copy(&r->w.hard), b = map_copy(&r->w.regrown), c = map_copy(&r->used);
    printf("\nhard"); show_sorted(r, a); printf("regrown"); show_sorted(r, b); printf("used"); show_sorted(r, c); show_threads(r);
}
/* ---- the whole file */
static void show_file(const struct text *x, const struct text *run)
{
    struct map touch = {0}; int how = AGAIN;
    while (how == AGAIN) {
        struct reader r = {0}; struct text out = {0}; struct ints errors = {0};
        begin(&r); r.o.touch = map_copy(&touch);
        put_n(&r.text, x->v, x->n);
        split(&r, x); promises(&r); top(&r);
        how = convert(&r, run, &out, &errors);
        if (how == AGAIN) { map_free(touch); touch = map_copy(&r.o.touch); for (size_t i = 0; i < r.o.loose.p.n; i++) if (r.o.loose.p.v[i].k >= 0) map_set(&touch, r.o.loose.p.v[i].k, 1); }
        else {
            for (size_t i = 0; i < errors.n; i++) { printf("ERROR "); show_word(&r, errors.v[i]); putchar('\n'); }
            for (size_t i = 0; i < out.n; i++) putchar(out.v[i]);
            struct map a = map_copy(&r.o.touch), b = map_copy(&r.used);
            printf("\ntouch"); show_sorted(&r, a); printf("used"); show_sorted(&r, b); show_threads(&r);
        }
        free(out.v); free(errors.v); owners_clear(&r); reader_free(r);
    }
    map_free(touch);
}
int main(int argc, char **argv)
{
    int types = 0, after = 0; struct text run = {0};
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-t")) { types = 1; continue; }
        if (!strcmp(argv[i], "-o")) { types = 2; continue; }
        if (!strcmp(argv[i], "-w")) { types = 3; continue; }
        if (!strcmp(argv[i], "-after") && i + 1 < argc) { after = atoi(argv[i + 1]); i++; continue; }
        if (!strcmp(argv[i], "-c") && i + 1 < argc) { types = 4; run.n = 0; read_file(&run, argv[i + 1]); i++; continue; }      /* -c parallel_run.h */
        struct text x = {0};
        if (!read_file(&x, argv[i])) { printf("cannot read %s\n", argv[i]); free(x.v); free(run.v); return 1; }
        if (types == 4) { show_file(&x, &run); printf("=====\n"); free(x.v); continue; }
        struct reader r = {0};
        begin(&r);
        put_n(&r.text, x.v, x.n);
        split(&r, &x); promises(&r); top(&r);
        if (types == 3) show_code(&r, after); else if (types == 2) show_owners(&r, after); else if (types) show_types_of(&r, after); else show(&r, after);
        printf("=====\n");
        free(x.v); owners_clear(&r); reader_free(r);
    }
    free(run.v);
    return 0;
}

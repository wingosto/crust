/* What an expression is: its type, what it calls, what it names and changes; and what a type owns or lends. */
#include "library.h"

/* ---- expressions */
static struct node nd(const struct reader *r, int e) { return r->nodes.v[e]; }
static struct node snd(const struct reader *r, int e) { return r->nodes.v[strip(r, e)]; }
static struct type ty(const struct reader *r, int t) { return r->types.v[t]; }
static int id_of(const struct reader *r, int e) { struct node n = snd(r, e); return n.k == E_ID ? n.s : 0; }      /* the variable that e is, or 0 */
static int is_zero(const struct reader *r, int e) { struct node n = snd(r, e); return n.k == E_NUM && n.s == W_ZERO; }
static int is_step(struct node n) { return n.k == E_UN && (n.s == W_INC || n.s == W_DEC); }
/* The parts of an expression: the first is 0. No more: -1. Not the function of a call, and nothing of sizeof. */
static int kid(const struct reader *r, int e, int i)
{
    struct node n = nd(r, e);
    switch (n.k) {
    case E_PAR: case E_UN: case E_POST: case E_MEM: case E_CAST: return i ? -1 : n.a;
    case E_BIN: case E_SET: case E_COMMA: case E_AT: return i > 1 ? -1 : i ? n.b : n.a;
    case E_IF: return i > 2 ? -1 : i == 2 ? n.c : i ? n.b : n.a;
    case E_CALL: return i < n.n ? r->kids.v[n.at + i] : -1;
    case E_LIT: case E_INIT: return i < n.n ? nd(r, r->kids.v[n.at + i]).a : -1;
    default: return -1;
    }
}
static int arg(const struct reader *r, struct node call, int i) { return i < call.n ? r->kids.v[call.at + i] : 0; }
/* All expressions and statements in x, the outer ones first */
static void walk(const struct reader *r, int x, struct ints *out)
{
    if (!x) return;
    struct node n = nd(r, x);
    ints_add(out, x);
    walk(r, n.a, out); walk(r, n.b, out); walk(r, n.c, out); walk(r, n.d, out);
    if (n.k == E_ITEM) return;      /* its list has names in it */
    for (int i = 0; i < n.n; i++) walk(r, r->kids.v[n.at + i], out);
}
/* e with other expressions in the place of names */
static int subst(struct reader *r, int e, const struct map *m)
{
    struct node n = nd(r, e);
    if (!e || n.k == E_NUM || n.k == E_CHR || n.k == E_STR || n.k == E_SIZET || n.k == E_INIT || n.k == E_LIT) return e;
    if (n.k == E_ID) { int x = map_get(m, n.s); return x < 0 ? e : pairs_of(r, E_PAR, 0, x, 0); }
    n.a = subst(r, n.a, m); n.b = subst(r, n.b, m); n.c = subst(r, n.c, m);
    size_t from = r->tmp.n;
    for (int i = 0; i < n.n; i++) { int x = subst(r, r->kids.v[n.at + i], m); ints_add(&r->tmp, x); }
    n.at = keep(r, from);
    return make(r, n);
}

/* ---- types */
static int with_type(const struct reader *r, int t, int note)      /* the value of a note. 0: it has no value. -1: the note is not there */
{
    struct type y = ty(r, t);
    for (int i = 0; i < y.nnotes; i += 2) if (r->kids.v[y.notes + i] == note) return r->kids.v[y.notes + i + 1];
    return -1;
}
static int noted_any(const struct reader *r, int t, int note)      /* also where the type is another name for one with that note */
{
    for (;;) {
        if (noted(r, t, note)) return 1;
        if (ty(r, t).k != Y_NAMED) return 0;
        t = map_get(&r->typedefs, ty(r, t).text);
        if (t < 0) return 0;
    }
}
static int shape_of(const struct reader *r, int text) { return map_get(&r->structs, text); }
static struct members inside_of(const struct reader *r, int text) { struct members none = {0}; int k = shape_of(r, text); return k < 0 ? none : r->shapes.v[k]; }
static int is_mutex(struct reader *r, int t) { struct type y = ty(r, real(r, t)); return y.k == Y_STRUCT && (y.text == W_MUTEX || y.text == W_CONDITION); }
static int is_atomic(struct reader *r, int t) { if (noted_any(r, t, W_ATOM)) return 1; struct type y = ty(r, real(r, t)); return y.k == Y_ARR && is_atomic(r, y.to); }
static int all_when(const struct reader *r, int text)      /* a union that may be used, because each member says when */
{
    struct members m = inside_of(r, text);
    for (int i = 1; i < m.n; i += 2) if (!noted(r, r->kids.v[m.at + i], W_WHEN)) return 0;
    return m.n > 0;
}
enum what { H_PTR, H_OWNED, H_MINE, H_LENT, H_RAW };
struct seen { int text; const struct seen *up OPT; };
static int was_seen(const struct seen *s OPT, int text) { while (s) { if (s->text == text) return 1; s = s->up; } return 0; }
/* PTR: has pointers. OWNED: that it has to free. MINE: the same, but not what is GUARDED. LENT: that belong to something else. RAW: anything that may not be made up from bytes. */
static int holds_(struct reader *r, int t, int what, const struct seen *up OPT)
{
    if (r->deep > DEEP) { give_up(r, "a type that is too deep"); return 1; }
    if (what == H_RAW && r->threaded) {
        if (is_mutex(r, t)) return 1;
        struct type y = ty(r, real(r, t));
        if (y.k == Y_STRUCT) { struct members m = inside_of(r, y.text); for (int i = 1; i < m.n; i += 2) { int q = r->kids.v[m.at + i]; if (is_atomic(r, q) || noted_any(r, q, W_GUARDED)) return 1; } }
    }
    if (what == H_MINE) {
        if (r->threaded && noted_any(r, t, W_GUARDED)) return 0;
        if (real_kind(r, t) == Y_PTR) return noted(r, real(r, t), W_OWNED) || noted(r, t, W_OWNED);
    }
    t = real(r, t);
    struct type y = ty(r, t);
    if (y.k == Y_FUNC) return what == H_RAW;
    if (y.k == Y_PTR) {
        if (what == H_PTR || what == H_RAW) return 1;
        int own = noted(r, t, W_OWNED);
        if (what == H_OWNED) return own;
        if (!own) return !noted(r, t, W_TEXT) && !noted(r, t, W_STAYS) && !noted(r, t, W_FROM);
        struct type q = ty(r, real(r, y.to));
        if (q.k == Y_STRUCT && was_seen(up, q.text)) return 0;
        r->deep++; int x = holds_(r, real(r, y.to), what, up); r->deep--;
        return x;
    }
    if (y.k != Y_ARR && y.k != Y_UNION && y.k != Y_STRUCT) return 0;
    int yes = 0; struct seen s = {y.text, up};
    r->deep++;
    if (y.k == Y_ARR) yes = holds_(r, y.to, what, up);
    else if (y.k == Y_UNION && !all_when(r, y.text)) yes = 1;
    else if (y.k == Y_UNION || !was_seen(up, y.text)) {
        struct members m = inside_of(r, y.text);
        for (int i = 1; !yes && i < m.n; i += 2) { int q = r->kids.v[m.at + i]; yes = y.k == Y_UNION ? holds_(r, q, what, up) : holds_(r, q, what, &s); }
    }
    r->deep--;
    return yes;
}
static int holds(struct reader *r, int t, int what) { return holds_(r, t, what, 0); }
/* Whether who may write to this may free something */
static int muts_(struct reader *r, int t, const struct seen *up OPT)
{
    if (r->deep > DEEP) { give_up(r, "a type that is too deep"); return 1; }
    t = real(r, t);
    struct type y = ty(r, t);
    if (y.fixed) return 0;
    int yes = 0; struct seen s = {y.text, up};
    r->deep++;
    if (y.k == Y_ARR) yes = muts_(r, y.to, up);
    else if (y.k == Y_PTR) yes = noted(r, t, W_OWNED) || muts_(r, y.to, up);
    else if ((y.k == Y_STRUCT || y.k == Y_UNION) && !was_seen(up, y.text)) {
        struct members m = inside_of(r, y.text);
        for (int i = 1; !yes && i < m.n; i += 2) {
            int q = r->kids.v[m.at + i]; struct type z = ty(r, q);
            yes = (noted(r, q, W_OWNED) || muts_(r, z.k == Y_PTR ? z.to : q, &s)) && !(r->threaded && noted_any(r, q, W_GUARDED));
        }
    }
    r->deep--;
    return yes;
}
static int muts(struct reader *r, int t) { return muts_(r, t, 0); }
static int digits(struct reader *r, struct num x) { struct text t = {0}; char b[32]; if (x.neg) text_add(&t, '-'); snprintf(b, sizeof b, "%llu", x.v); put(&t, b); int id = name_of(&r->names, &t); free(t.v); return id; }
static int same_expr(const struct reader *r, int a, int b, int f, int g);
static int same_size(const struct reader *r, struct type x, struct type y)      /* two arrays */
{
    struct num a = x.size ? fold(r, x.size) : (struct num){0}, b = y.size ? fold(r, y.size) : (struct num){0};
    return a.ok && b.ok ? a.v == b.v && a.neg == b.neg : same_expr(r, x.size, y.size, 0, 0);
}
static int same(struct reader *r, int a, int b)
{
    struct type x = ty(r, real(r, a)), y = ty(r, real(r, b));
    if (x.k != y.k) return 0;
    if (x.k == Y_ARR) return same_size(r, x, y) && same(r, x.to, y.to);
    return x.k == Y_PTR ? same(r, x.to, y.to) : x.text == y.text;
}
static int is_char(struct reader *r, int t) { struct type y = ty(r, real(r, t)); return y.k == Y_INT && (y.text == W_CHAR || y.text == W_UCHAR || y.text == W_SCHAR); }

/* ---- two expressions or types that say the same. f and g: functions whose parameters count by their place, or 0. */
static int place_in(const struct reader *r, int f, int name)
{
    struct type y = ty(r, f); int at = -1;
    for (int i = 0; i < y.nparams; i += 2) if (r->kids.v[y.params + i] == name) at = i;
    return at;
}
static int looks_same(const struct reader *r, int a, int b)
{
    if (!a || !b) return a == b;
    struct type x = ty(r, a), y = ty(r, b);
    return x.k == y.k && x.text == y.text && (x.k != Y_ARR || same_size(r, x, y)) && looks_same(r, x.to, y.to);
}
static int same_expr(const struct reader *r, int a, int b, int f, int g)
{
    if (!a || !b) return a == b;
    struct node x = snd(r, a), y = snd(r, b);
    if (x.k != y.k || x.n != y.n || !looks_same(r, x.t, y.t)) return 0;
    if (x.k == E_ID) { int i = place_in(r, f, x.s), j = place_in(r, g, y.s); return i == j && (i >= 0 || x.s == y.s); }
    if (x.s != y.s || !same_expr(r, x.a, y.a, f, g) || !same_expr(r, x.b, y.b, f, g) || !same_expr(r, x.c, y.c, f, g)) return 0;
    for (int i = 0; i < x.n; i++) { int p = r->kids.v[x.at + i], q = r->kids.v[y.at + i]; if (x.k == E_ITEM ? p != q : !same_expr(r, p, q, f, g)) return 0; }
    return 1;
}
static int counted_notes(const struct reader *r, struct type y) { int n = 0; for (int i = 0; i < y.nnotes; i += 2) { int k = r->kids.v[y.notes + i]; n += k != W_K_UNSAFE && k != W_STATIC; } return n; }
static int same_notes(const struct reader *r, int a, int b, int f, int g)
{
    struct type x = ty(r, a), y = ty(r, b);
    if (counted_notes(r, x) != counted_notes(r, y)) return 0;
    for (int i = 0; i < x.nnotes; i += 2) {
        int k = r->kids.v[x.notes + i], e = r->kids.v[x.notes + i + 1], q = with_type(r, b, k);
        if (k == W_K_UNSAFE || k == W_STATIC) continue;
        if (q < 0 || !same_expr(r, e, q, f, g)) return 0;
    }
    return 1;
}
static int same_type(struct reader *r, int a, int b);
static int same_param(struct reader *r, int a, int b)      /* const int n and int n are the same to who calls it */
{
    struct type x = ty(r, real(r, a)), y = ty(r, real(r, b));
    if (x.k == Y_PTR && y.k == Y_PTR) return same_type(r, x.to, y.to);
    return x.k == Y_INT && y.k == Y_INT ? x.text == y.text : same_type(r, a, b);
}
static int same_fn(struct reader *r, int f, int g)      /* functions with the same types and the same notes */
{
    struct type x = ty(r, f), y = ty(r, g);
    if (x.nparams != y.nparams || !same_type(r, x.to, y.to) || !same_notes(r, f, g, f, g)) return 0;
    for (int i = 1; i < x.nparams; i += 2) { int p = r->kids.v[x.params + i], q = r->kids.v[y.params + i]; if (!same_param(r, p, q) || !same_notes(r, p, q, f, g)) return 0; }
    return 1;
}
static int same_type(struct reader *r, int a, int b)
{
    struct type x = ty(r, real(r, a)), y = ty(r, real(r, b)); int yes = 0;
    if (x.k != y.k) return 0;
    if (!deeper(r)) { r->deep--; return 0; }
    if (x.k == Y_FUNC) yes = same_fn(r, x.to, y.to);
    else if (x.fixed == y.fixed) yes = x.k == Y_PTR || x.k == Y_ARR && same_size(r, x, y) ? same_type(r, x.to, y.to) : x.k != Y_ARR && x.text == y.text;
    r->deep--;
    return yes;
}

/* ---- names in the function that is looked at */
static void scope_clear(struct reader *r) { r->scope.n = 0; r->blocks.n = 0; }
static void scope_open(struct reader *r) { int n = (int)r->scope.n; ints_add(&r->blocks, n); }
static void scope_close(struct reader *r) { if (r->blocks.n) { r->blocks.n--; r->scope.n = (size_t)r->blocks.v[r->blocks.n]; } }
static void scope_add(struct reader *r, int name, int t) { ints_add(&r->scope, name); ints_add(&r->scope, t); }
static int scope_get(const struct reader *r, int name) { for (size_t i = r->scope.n; i >= 2; i -= 2) if (r->scope.v[i - 2] == name) return r->scope.v[i - 1]; return 0; }

/* ---- the type of an expression. An error gives 0, and r->bad is set. */
static int typ(struct reader *r, int e);
static int null(struct reader *r, int e)
{
    struct node n = snd(r, e);
    return n.k == E_NUM && n.s == W_ZERO || n.k == E_CAST && real_kind(r, n.t) == Y_PTR && null(r, n.a);
}
static const char *kind_name(int k) FROM(0) TEXT
{
    return k == Y_INT ? "int" : k == Y_VOID ? "void" : k == Y_PTR ? "ptr" : k == Y_ARR ? "arr" : k == Y_STRUCT ? "struct" : k == Y_UNION ? "union" : k == Y_FN ? "fn" : k == Y_NAMED ? "named" : "func";
}
static int member(const struct reader *r, struct members m, int name);
static int only_numbers(struct reader *r, int c, struct members m)      /* a note of a member: were it about a part of something, that could change unseen */
{
    struct ints all = {0}; int ok = 1;
    if (c > 0) walk(r, c, &all);
    for (size_t i = 0; i < all.n && ok; i++) {
        struct node n = nd(r, all.v[i]);
        if (n.k == E_MEM || n.k == E_AT || n.k == E_CALL || n.k == E_UN && (n.s == W_MUL || n.s == W_AND)) ok = 0;
        for (int j = 0; n.k == E_ID && j < m.n; j += 2) if (r->kids.v[m.at + j] == n.s && real_kind(r, r->kids.v[m.at + j + 1]) != Y_INT) ok = 0;
        if (n.k == E_ID && n.s != W_ROW && !member(r, m, n.s) && !map_has(&r->enums, n.s)) { int g = map_get(&r->globals, n.s); ok &= g >= 0 && ty(r, real(r, g)).fixed; }      /* a global that changes would say something new of every struct */
    }
    free(all.v);
    return ok;
}
static int sound(struct reader *r, struct members in, struct members m)      /* the notes in a struct m, or in a union in it, are about plain numbers of m */
{
    int ok = 1;
    for (int i = 1; i < in.n && ok; i += 2) {
        int t = r->kids.v[in.at + i]; struct type u = ty(r, real(r, t));
        ok = only_numbers(r, with_type(r, t, W_COUNT), m) && only_numbers(r, with_type(r, t, W_K_ATMOST), m) && only_numbers(r, with_type(r, t, W_WHEN), m);
        if (ok && u.k == Y_UNION) { struct members z = inside_of(r, u.text); for (int j = 1; j < z.n && ok; j += 2) { int q = r->kids.v[z.at + j]; ok = only_numbers(r, with_type(r, q, W_COUNT), m) && only_numbers(r, with_type(r, q, W_WHEN), m); } }
    }
    return ok;
}
static int plain_rows(struct reader *r, struct members m)      /* the rows of a list in a struct are as long as one number in it, and the list is OWNED: nobody else has it */
{
    for (int i = 1; i < m.n; i += 2) {
        int t = r->kids.v[m.at + i], c = with_type(r, t, W_K_ROWS); struct type u = ty(r, real(r, t)); struct node n = c > 0 ? snd(r, c) : (struct node){0};
        if (u.k == Y_UNION) { struct members z = inside_of(r, u.text); for (int j = 1; j < z.n; j += 2) if (noted(r, r->kids.v[z.at + j], W_K_ROWS)) return 0; }
        if (c <= 0) continue;
        int q = n.k == E_ID ? member(r, m, n.s) : 0;
        if (!q || real_kind(r, q) != Y_INT || noted_any(r, q, W_ATOM) || noted_any(r, q, W_GUARDED) || !noted(r, t, W_OWNED)) return 0;
    }
    return 1;
}
static struct members members(struct reader *r, int t)
{
    struct members none = {0};
    if (r->bad) return none;
    struct type y = ty(r, real(r, t));
    if (y.k == Y_STRUCT && shape_of(r, y.text) >= 0 && !map_has(&r->sound, y.text)) {
        struct members m = inside_of(r, y.text);
        if (!sound(r, m, m)) { here(r); put(&r->msg, "a note in a struct may only name plain numbers of that same struct: "); put(&r->msg, word(&r->names, y.text)); stop(r); return none; }
        if (!plain_rows(r, m)) { no(r, "rows in a struct: the list has to be OWNED, not in a union, and the COUNT of its entries a plain number of that same struct"); return none; }
        map_set(&r->sound, y.text, 1);
    }
    if (y.k == Y_UNION && all_when(r, y.text) || y.k == Y_STRUCT && shape_of(r, y.text) >= 0) return inside_of(r, y.text);
    here(r); put(&r->msg, "cannot look inside ");
    if (y.text) put(&r->msg, word(&r->names, y.text)); else put(&r->msg, kind_name(y.k));
    stop(r);
    return none;
}
static int member(const struct reader *r, struct members m, int name) { for (int i = 0; i < m.n; i += 2) if (r->kids.v[m.at + i] == name) return r->kids.v[m.at + i + 1]; return 0; }
static int ptr_to(struct reader *r, int t) { return type_new(r, (struct type){.k = Y_PTR, .to = t}); }
static void no_name(struct reader *r, const char *why TEXT, int id) { if (r->bad) return; here(r); put(&r->msg, why); put(&r->msg, word(&r->names, id)); stop(r); }
static int wide(const char *s COUNT(n), size_t n) { for (size_t i = 0; i < n;) { if (s[i] == 'L') return 1; size_t j = s[i] == '"' ? quoted(s, n, i) : 0; i = j ? j : i + 1; } return 0; }
/* The next piece of text between "" in a string token, from i. The end is n when there is none. */
struct range { size_t from, to; };
static struct range next_text(const char *s COUNT(n), size_t n, size_t i)
{
    struct range g = {n, n};
    while (i < n && s[i] != '"') i++;
    size_t z = i < n ? quoted(s, n, i) : 0;
    if (z) { g.from = i + 1; g.to = z - 1; }
    return g;
}
static int is_hex(int c) { return is_digit(c) || c >= 'a' && c <= 'f' || c >= 'A' && c <= 'F'; }
static int is_octal(int c) { return c >= '0' && c <= '7'; }
static int text_size(struct reader *r, int id)      /* how many char it takes, with the zero at its end */
{
    int size = 1; struct text t = {0};
    put(&t, say(r, id));
    if (wide(t.v, t.n)) { no(r, "a wide string"); free(t.v); return 1; }
    for (struct range g = next_text(t.v, t.n, 0); g.from < t.n; g = next_text(t.v, t.n, g.to + 1))
        for (size_t i = g.from; i < g.to; size++) {
            if (t.v[i] != '\\') { i++; continue; }
            i++;
            if (i + 1 < g.to && t.v[i] == 'x' && is_hex(t.v[i + 1])) { i++; while (i < g.to && is_hex(t.v[i])) i++; }
            else if (i < g.to && is_octal(t.v[i])) { for (int k = 0; k < 3 && i < g.to && is_octal(t.v[i]); k++) i++; }
            else i++;
        }
    free(t.v);
    return size;
}
static int number(struct reader *r, long long x) { struct text t = {0}; put_int(&t, x); int id = name_of(&r->names, &t); free(t.v); return leaf(r, E_NUM, id); }
static int is_func(struct reader *r, int e) { int t = typ(r, e); return !r->bad && real_kind(r, t) == Y_FUNC; }
static int is_ptr(struct reader *r, int e) { int t = typ(r, e); if (r->bad) return 0; int k = real_kind(r, t); return k == Y_PTR || k == Y_ARR; }
static int decay(struct reader *r, int t) { struct type y = ty(r, real(r, t)); return y.k == Y_ARR ? ptr_to(r, y.to) : t; }
static int either(struct reader *r, struct node e)      /* c ? a : b. An array is a pointer there, const on one side counts, and void * wins. */
{
    int a = typ(r, e.b), b = r->bad ? 0 : typ(r, e.c);
    if (r->bad) return 0;
    a = decay(r, a); b = decay(r, b);
    struct type x = ty(r, real(r, a)), y = ty(r, real(r, b)); int p1 = x.k == Y_PTR || x.k == Y_FUNC, p2 = y.k == Y_PTR || y.k == Y_FUNC;
    if (p2 && null(r, e.b)) return b;
    if (p1 && null(r, e.c) || !p1 && !p2) return a;
    if (!x.to || !y.to) { no(r, "the two sides of ? : are different kinds of pointers"); return 0; }
    struct type p = ty(r, real(r, x.to)), q = ty(r, real(r, y.to));
    if (x.k == Y_PTR && y.k == Y_PTR && (p.k == Y_VOID || q.k == Y_VOID)) return ptr_to(r, type_new(r, (struct type){.k = Y_VOID, .text = W_VOID, .fixed = p.fixed || q.fixed}));
    int ok = x.k == y.k;
    if (ok && x.k == Y_PTR) ok = p.k == q.k && (p.k == Y_PTR || p.k == Y_ARR ? same_type(r, p.to, q.to) && (p.k == Y_PTR || same_expr(r, p.size, q.size, 0, 0)) : p.text == q.text);
    if (!ok) { no(r, "the two sides of ? : are different kinds of pointers"); return 0; }
    return q.fixed && !p.fixed ? b : a;
}
static int callee(struct reader *r, int e);
static int typ_(struct reader *r, int e)
{
    struct node n = nd(r, e);
    switch (n.k) {
    case E_PAR: case E_POST: case E_SET: return typ(r, n.a);
    case E_ID: {
        int t = scope_get(r, n.s), g = map_get(&r->globals, n.s), f = map_get(&r->fn, n.s);
        if (t) return t;
        if (map_has(&r->consts, n.s)) return r->t_int;
        if (g >= 0) return g;
        if (f >= 0) { if (!r->bad) map_set(&r->used, n.s, 1); return type_new(r, (struct type){.k = Y_FUNC, .to = r->fns.v[f].t}); }
        no_name(r, "unknown name ", n.s);
        return 0;
    }
    case E_NUM: case E_CHR: case E_SIZET: case E_SIZEE: return r->t_size;
    case E_STR: { int size = text_size(r, n.s); return type_new(r, (struct type){.k = Y_ARR, .to = type_new(r, (struct type){.k = Y_INT, .text = W_CHAR, .fixed = 1}), .size = number(r, size)}); }      /* const, though C says otherwise */
    case E_AT: {
        int t = typ(r, n.a);
        if (r->bad) return 0;
        struct type y = ty(r, real(r, t));
        if (y.k != Y_PTR && y.k != Y_ARR) { no(r, "indexes something that is no array"); return 0; }
        return y.to;
    }
    case E_MEM: {
        int t = typ(r, n.a); struct members m = members(r, t);
        if (r->bad) return 0;
        int q = member(r, m, n.s);
        if (!q) { no_name(r, "no member ", n.s); return 0; }
        struct type y = ty(r, q);
        if (!ty(r, real(r, t)).fixed) return q;      /* const goes all the way down */
        if (y.k == Y_PTR || y.k == Y_ARR) { struct type z = ty(r, y.to); z.fixed = 1; z.twin = 0; y.to = type_new(r, z); y.params = 0; y.nparams = 0; }
        else if (y.k != Y_STRUCT && y.k != Y_NAMED && y.k != Y_UNION) return q;
        y.fixed = 1; y.twin = 0;
        return type_new(r, y);
    }
    case E_UN: {
        int t = typ(r, n.a);
        if (r->bad) return 0;
        if (n.s == W_MUL || n.s == W_AND) {
            struct type y = ty(r, real(r, t));
            if (y.k == Y_FUNC) return t;
            if (n.s == W_AND) return ptr_to(r, t);
            if (y.k != Y_PTR && y.k != Y_ARR) { no(r, "indexes something that is no array"); return 0; }
            return y.to;
        }
        return n.s == W_NOT ? r->t_int : t;
    }
    case E_BIN: {
        int a = typ(r, n.a), b = r->bad ? 0 : typ(r, n.b);
        if (r->bad) return 0;
        struct type x = ty(r, real(r, a)), y = ty(r, real(r, b)); int p = x.k == Y_PTR || x.k == Y_ARR, q = y.k == Y_PTR || y.k == Y_ARR;
        if (n.s != W_ADD && n.s != W_SUB) return r->t_size;
        if (p && q && n.s == W_SUB) return r->t_diff;
        if (p) return ptr_to(r, x.to);
        if (q) { no(r, "number + pointer"); return 0; }
        return r->t_size;
    }
    case E_IF: return either(r, n);
    case E_CAST: case E_LIT: return n.t;
    case E_COMMA: return typ(r, n.b);
    case E_CALL: { int f = callee(r, e); return r->bad ? 0 : ty(r, f).to; }
    case E_INIT: return plain(r, Y_NONE, W_NONE);
    default: give_up(r, "not an expression"); return 0;
    }
}
static int typ(struct reader *r, int e) { int t = 0; if (deeper(r)) t = typ_(r, e); r->deep--; return r->bad ? 0 : t; }

/* ---- what is called */
static int thread_word(int id) { return flags_of(id) & THREAD; }
static int direct(const struct reader *r, int e)      /* the name of the function that is called; 0: a pointer */
{
    int f = id_of(r, nd(r, e).a);
    return f && (thread_word(f) || !scope_get(r, f) && !map_has(&r->globals, f)) ? f : 0;
}
static int body_of(const struct reader *r, int f) { int i = map_get(&r->fn, f); return i >= 0 && r->fns.v[i].body; }
static int knows(const struct reader *r, int e, int name) { return nd(r, e).k == E_CALL && direct(r, e) == name && !body_of(r, name); }
static void param(struct reader *r, int name, int t) { ints_add(&r->tmp, name); ints_add(&r->tmp, t); }
static void param_no(struct reader *r, size_t from, char c, const char *end TEXT, int t)      /* named after its place: a3_ */
{
    struct text s = {0};
    text_add(&s, c); put_int(&s, (long long)((r->tmp.n - from) / 2)); put(&s, end);
    param(r, name_of(&r->names, &s), t);
    free(s.v);
}
static int fn_of(struct reader *r, size_t from, int to, int notes, int nnotes)      /* a function with the parameters gathered in tmp */
{
    struct type y = {.k = Y_FN, .to = to, .notes = notes, .nnotes = nnotes};
    y.nparams = (int)(r->tmp.n - from); y.params = keep(r, from);
    return type_new(r, y);
}
static int star(struct reader *r, int text, int fixed) { return ptr_to(r, type_new(r, (struct type){.k = text == W_VOID ? Y_VOID : Y_INT, .text = text, .fixed = fixed})); }
static int many(struct reader *r, int text, int fixed, int count) { return with_note(r, star(r, text, fixed), W_COUNT, count); }      /* a pointer to `count` of them */
static int in_set(int c, const char *s TEXT) { return c && strchr(s, c) != 0; }

struct conv { size_t end; int stars, width, dot, conv, set; size_t w0, w1; char len[4]; };      /* one % in a format: end is where the next thing starts */
static size_t length_word(const char *s COUNT(n), size_t n, size_t i, int scan)      /* hh h ll l z j t I64: how long */
{
    if (stands(s, n, i, "hh") || stands(s, n, i, "ll")) return 2;
    if (!scan && stands(s, n, i, "I64")) return 3;
    return i < n && in_set(s[i], "hlzjt") ? 1 : 0;
}
static void no_format(struct reader *r, const char *s COUNT(n), size_t n, int f, int wide)      /* s: the % that is refused */
{
    if (r->bad) return;
    here(r); put_n(&r->msg, s, n); put(&r->msg, " in "); put(&r->msg, word(&r->names, f));
    if (wide) put(&r->msg, ": give it a width, one less than the size of the array");
    stop(r);
}
static void scan_format(struct reader *r, size_t from, const char *s COUNT(n), size_t n, int f)
{
    for (size_t i = 0; i < n && !r->bad;) {
        if (s[i] != '%') { i++; continue; }
        size_t at = i++;
        if (i == n) return;
        if (s[i] == '%') { i++; continue; }
        int drop = s[i] == '*'; size_t w = i + (size_t)drop, z = w;
        while (z < n && is_digit(s[z])) z++;
        size_t l = length_word(s, n, z, 1), c = z + l;
        if (c >= n) { if (drop && n - at > 2) return; no_format(r, &s[at], n - at, f, 0); return; }      /* it ends in the middle */
        size_t end = c + 1;
        if (s[c] == '[') {
            size_t q = c + 1;
            if (q < n && s[q] == '^') q++;
            if (q < n && s[q] == ']') q++;
            while (q < n && s[q] != ']') q++;
            if (q < n) end = q + 1;
            else if (c + 2 < n && s[c + 1] == '^' && s[c + 2] == ']') end = c + 3;      /* [^] is a set too, if nothing better is found */
            else if (c + 1 < n && s[c + 1] == ']') end = c + 2;
        }
        i = end;
        if (drop) continue;
        char k = s[c], one = l ? s[z] : 0; int t = 0;
        if ((k == 's' || k == '[') && z > w && !l) {
            struct text d = {0};
            put_n(&d, &s[w], z - w);
            unsigned long long x = 0; int big = d.n > 17;
            for (size_t j = 0; j < d.n; j++) x = x * 10 + (unsigned long long)(d.v[j] - '0');
            free(d.v);
            if (big) { no_format(r, &s[at], end - at, f, 1); return; }
            t = many(r, W_CHAR, 0, number(r, (long long)x + 1));
        } else if (k == 'c' && !l) t = many(r, W_CHAR, 0, leaf(r, E_NUM, z > w ? name(&r->names, &s[w], z - w) : W_ONE));
        else if (in_set(k, "diuxXo")) {
            struct text q = {0};
            if (in_set(k, "uxXo")) put(&q, "unsigned ");
            if (!l) put(&q, "int"); else if (one == 'h') put(&q, l == 2 ? "char" : "short"); else if (one == 'l' && l == 1) put(&q, "long"); else put(&q, "long long");
            t = star(r, name_of(&r->names, &q), 0);
            free(q.v);
        } else if (in_set(k, "feg") && (!l || one == 'l' && l == 1)) t = star(r, l ? W_DOUBLE : W_FLOAT, 0);
        else { no_format(r, &s[at], end - at, f, k == 's' || k == '['); return; }
        param_no(r, from, 'a', "_", t);
    }
}
static void print_format(struct reader *r, size_t from, const char *s COUNT(n), size_t n, int f)
{
    for (size_t i = 0; i < n && !r->bad;) {
        if (s[i] != '%') { i++; continue; }
        size_t at = i++;
        if (i == n) return;
        if (s[i] == '%') { i++; continue; }
        int stars = 0;
        while (i < n && in_set(s[i], "-+ #0")) i++;
        if (i < n && s[i] == '*') { stars++; i++; } else while (i < n && is_digit(s[i])) i++;
        if (i < n && s[i] == '.') { i++; if (i < n && s[i] == '*') { stars++; i++; } else while (i < n && is_digit(s[i])) i++; }
        size_t l = length_word(s, n, i, 0); char one = l ? s[i] : 0;
        if (i + l >= n) { no_format(r, &s[at], (l == 3 ? i + 1 : n) - at, f, 0); return; }      /* it ends in the middle */
        i += l;
        char k = s[i]; int t = 0;
        i++;
        while (stars--) param_no(r, from, 'a', "_", r->t_size);
        if (k == 's' && !l) t = with_note(r, star(r, W_CHAR, 1), W_TEXT, 0);
        else if (in_set(k, "diuxXoc") || in_set(k, "feEgG") && (!l || one == 'l' && l == 1)) t = r->t_size;
        else if (k == 'p') t = with_note(r, with_note(r, star(r, W_VOID, 1), W_OPT, 0), W_COUNT, leaf(r, E_NUM, W_ZERO));
        else { no_format(r, &s[at], i - at, f, 0); return; }
        param_no(r, from, 'a', "_", t);
    }
}
static int format_fn(struct reader *r, struct node call, int f)      /* what printf and the like take, with this format */
{
    int file = f == W_F_FPRINTF || f == W_F_FSCANF, scan = f == W_SCANF || f == W_F_FSCANF || f == W_F_SSCANF, k = f == W_F_SNPRINTF ? 2 : file || f == W_F_SSCANF || f == W_F_SPRINTF; size_t from = r->tmp.n;
    struct node a = snd(r, arg(r, call, k));
    if (a.k != E_STR) { if (r->bad) return 0; here(r); put(&r->msg, word(&r->names, f)); put(&r->msg, " needs its format written out"); stop(r); return 0; }
    if (file) param(r, W_V_F, ptr_to(r, plain(r, Y_NAMED, W_T_FILE)));
    if (f == W_F_SSCANF) param(r, W_V_S, with_note(r, star(r, W_CHAR, 1), W_TEXT, 0));
    if (f == W_F_SPRINTF) param(r, W_V_D0, many(r, W_CHAR, 0, leaf(r, E_NUM, W_ONE)));      /* that all of it fits is asked after it has been written: see call_code */
    if (f == W_F_SNPRINTF) { param(r, W_V_D0, many(r, W_CHAR, 0, leaf(r, E_ID, W_V_N0))); param(r, W_V_N0, plain(r, Y_INT, name_text(&r->names, "unsigned long long"))); }
    param(r, W_V_F0, with_note(r, star(r, W_CHAR, 1), W_TEXT, 0));
    struct text t = {0}, v = {0};
    put(&t, say(r, a.s));
    for (struct range g = next_text(t.v, t.n, 0); g.from < t.n; g = next_text(t.v, t.n, g.to + 1)) for (size_t i = g.from; i < g.to; i++) text_add(&v, t.v[i]);
    if (scan) scan_format(r, from, v.v, v.n, f); else print_format(r, from, v.v, v.n, f);
    free(t.v); free(v.v);
    return fn_of(r, from, r->t_int, 0, 0);
}
static void wrong_name(struct reader *r, const char *a TEXT, int name, const char *b TEXT) { if (r->bad) return; here(r); put(&r->msg, a); put(&r->msg, word(&r->names, name)); put(&r->msg, b); stop(r); }
static int free_of_const(struct reader *r, int t) { struct type y = ty(r, t); if (!y.fixed) return t; y.fixed = 0; y.twin = 0; return type_new(r, y); }
static int needs_header(const struct reader *r, int t) { while (ty(r, t).k == Y_PTR) t = ty(r, t).to; return ty(r, t).k == Y_NAMED && !map_has(&r->typedefs, ty(r, t).text); }
static int memchr_fn(struct reader *r, struct node n)      /* what it finds is of the kind that it looks in */
{
    if (n.n != 3) { no(r, "wrong number of arguments"); return 0; }
    int t = typ(r, arg(r, n, 0));
    if (r->bad) return 0;
    struct type y = ty(r, real(r, decay(r, t)));
    if (y.k != Y_PTR || !is_char(r, y.to)) { no(r, "memchr() looks for a byte: it needs an array of char"); return 0; }
    int count = leaf(r, E_ID, W_V_N), s = with_note(r, ptr_to(r, y.to), W_COUNT, count), to = ptr_to(r, y.to), borrow = leaf(r, E_ID, W_V_S); size_t from = r->tmp.n;
    param(r, W_V_S, s); param(r, W_V_C, r->t_int); param(r, W_V_N, r->t_size);
    int f = fn_of(r, from, to, 0, 0);
    f = with_note(r, f, W_FROM, borrow); f = with_note(r, f, W_OPT, 0);
    return with_note(r, f, W_COUNT, count);
}
static int qsort_fn(struct reader *r, struct node n)      /* for an array of what the comparison function takes */
{
    if (n.n != 4) { no(r, "wrong number of arguments"); return 0; }
    struct node g = snd(r, arg(r, n, 3));
    if (g.k == E_UN && g.s == W_AND) g = snd(r, g.a);
    int f = g.k == E_ID && !scope_get(r, g.s) ? map_get(&r->fn, g.s) : -1, t = typ(r, arg(r, n, 0));
    if (r->bad) return 0;
    if (f < 0) { no(r, "qsort() needs the name of a comparison function"); return 0; }
    struct type y = ty(r, r->fns.v[f].t), a = ty(r, real(r, decay(r, t)));
    int p = y.nparams == 4 && !y.nnotes ? r->kids.v[y.params + 1] : 0, q = p ? r->kids.v[y.params + 3] : 0, to = p && real_kind(r, p) == Y_PTR ? ty(r, real(r, p)).to : 0;
    if (!r->fns.v[f].body) { wrong_name(r, "qsort() needs to see what ", g.s, "() does: it has to be in the same file"); return 0; }
    if (!to || real_kind(r, to) == Y_VOID || ty(r, p).nnotes || ty(r, q).nnotes || !same_type(r, p, q) || !ty(r, real(r, to)).fixed || real_kind(r, y.to) != Y_INT) {
        wrong_name(r, "qsort() needs a function  int ", g.s, "(const void *a, const void *b)  that casts a and b to pointers to the elements"); return 0;
    }
    if (a.k != Y_PTR) { no(r, "qsort() needs an array"); return 0; }
    if (!same(r, a.to, to)) { wrong_name(r, "", g.s, "() compares something else than what is in the array"); return 0; }
    int count = leaf(r, E_ID, W_V_N), size = make(r, (struct node){.k = E_SIZET, .t = to}), v = with_note(r, ptr_to(r, free_of_const(r, to)), W_COUNT, count);
    int z = with_note(r, r->t_size, W_K_WITH, pairs_of(r, E_BIN, W_EQ, leaf(r, E_ID, W_V_X), size)), h = type_new(r, (struct type){.k = Y_FUNC, .to = r->fns.v[f].t}); size_t from = r->tmp.n;
    param(r, W_V_A, v); param(r, W_V_N, r->t_size); param(r, W_V_X, z); param(r, W_V_F, h);
    return fn_of(r, from, r->t_void, 0, 0);
}
static int callee(struct reader *r, int e)
{
    struct node n = nd(r, e); int f = direct(r, e);
    if (!f) {
        int t = typ(r, n.a);
        if (r->bad) return 0;
        struct type y = ty(r, real(r, t));
        if (y.k != Y_FUNC) { no(r, "a call of something that is no function"); return 0; }
        return y.to;
    }
    if (f == W_N_TAKE) {
        if (!n.n) { no(r, "TAKE of nothing"); return 0; }
        int t = typ(r, arg(r, n, 0));
        if (r->bad) return 0;
        struct type y = ty(r, t), to = {.k = y.k, .to = y.to, .text = y.text, .size = y.size, .params = y.params, .nparams = y.nparams}; size_t from = r->tmp.n;
        tmp_notes(r, y); tmp_pair(r, from, W_OWNED, 0);
        int nn = (int)(r->tmp.n - from), at = keep(r, from);
        param(r, W_V_P, r->t_void);
        return fn_of(r, from, type_new(r, to), at, nn);
    }
    int own = map_get(&r->fn, f);
    if (f == W_F_MEMCHR && !body_of(r, f)) return memchr_fn(r, n);
    if (f == W_F_QSORT && !body_of(r, f)) return qsort_fn(r, n);
    if (!(own >= 0 && (r->fns.v[own].body || noted(r, r->fns.v[own].t, W_K_UNSAFE)))) {
        if (flags_of(f) & FORMATF) return format_fn(r, n, f);
        int t = map_get(&r->lib, f);
        if (t < 0) t = map_get(&r->known, f);
        if (t >= 0) {
            struct type y = ty(r, t); int bad = needs_header(r, y.to);
            for (int i = 1; i < y.nparams; i += 2) bad |= needs_header(r, r->kids.v[y.params + i]);
            if (bad) { here(r); put(&r->msg, word(&r->names, f)); put(&r->msg, "() needs its header"); stop(r); return 0; }
            return t;
        }
    }
    if (thread_word(f)) {
        struct type q = {.k = Y_VOID, .text = W_VOID}; size_t from = r->tmp.n;
        if (f == W_TIME_MS) { q.k = Y_INT; q.text = W_LLONG; }
        if (flags_of(f) & ATOMF) {
            struct node a = snd(r, arg(r, n, 0));
            q.k = Y_INT; q.text = W_INT;
            if (n.n > 2 && a.k == E_UN && a.s == W_AND && f != W_AT_CAS) { int t = typ(r, a.a); if (r->bad) return 0; struct type y = ty(r, real(r, t)); q.k = y.k; q.text = y.text; }
            if (q.k != Y_INT) { no(r, "atomic functions work on numbers only"); return 0; }
        }
        for (int i = 0; i < n.n; i++) param_no(r, from, 'x', "", r->t_int);
        return fn_of(r, from, type_new(r, q), 0, 0);
    }
    if (own < 0) { here(r); put(&r->msg, "nothing is known of "); put(&r->msg, word(&r->names, f)); put(&r->msg, "()"); stop(r); return 0; }
    if (!r->bad) map_set(&r->used, f, 1);
    int t = r->fns.v[own].t;
    for (int i = 0; i < ty(r, t).nparams; i += 2) if (r->kids.v[ty(r, t).params + i] == W_DOTS) { here(r); put(&r->msg, word(&r->names, f)); put(&r->msg, "() takes any number of arguments"); stop(r); return 0; }
    return t;
}
static void match(struct reader *r, int t, int e)      /* a function goes only where one with the same notes is expected */
{
    struct node n = snd(r, e);
    if (r->bad || nd(r, e).k == E_INIT) return;
    if (n.k == E_IF) { match(r, t, n.b); match(r, t, n.c); return; }
    struct type y = ty(r, real(r, t)); int a = y.k == Y_FUNC, b = is_func(r, e);
    if (r->bad || a && null(r, e)) return;
    if (a != b) { no(r, b ? "a function where a number or pointer belongs" : "a function pointer made from something else"); return; }
    if (!a) return;
    if (n.k == E_CAST) { no(r, "a cast of a function"); return; }
    int q = typ(r, e);
    if (!r->bad && !same_fn(r, y.to, ty(r, real(r, q)).to)) no(r, "a function with other types or notes than expected");
}

/* ---- what an expression does */
static int lively(struct reader *r, int e)      /* another number each time it is read */
{
    if (r->bad) return 0;
    int i = r->i; size_t n = r->tmp.n; int t = typ(r, e);
    if (r->bad) { r->bad = 0; r->dead = 0; r->i = i; r->tmp.n = n; return 0; }
    return real_kind(r, t) == Y_INT && noted_any(r, t, W_ATOM);
}
static int pure(struct reader *r, int e)
{
    struct node n = nd(r, e);
    if (r->threaded && (n.k == E_ID || n.k == E_MEM || n.k == E_AT) && lively(r, e)) return 0;
    if (n.k == E_SET || n.k == E_POST || is_step(n)) return 0;
    if (n.k == E_CALL && !(id_of(r, n.a) == W_F_STRLEN && !map_has(&r->fn, W_F_STRLEN))) return 0;
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) if (!pure(r, k)) return 0;
    return 1;
}
static int elem_name(struct reader *r, struct node x, int elem)      /* x, or []x for an element of it, or * for anything else */
{
    if (x.k != E_ID && x.k != E_MEM) return elem ? W_STAR : W_MUL;
    if (!elem) return x.s;
    struct text t = {0};
    put(&t, "[]"); put(&t, say(r, x.s));
    int id = name_of(&r->names, &t);
    free(t.v);
    return id;
}
static void changed(struct reader *r, int e, struct map *out)      /* the names of what it assigns */
{
    struct node n = nd(r, e);
    if (n.k == E_SET || n.k == E_POST || is_step(n)) {
        struct node x = snd(r, n.a); int elem = 0;
        while (x.k == E_AT) { x = snd(r, x.a); elem = 1; }
        map_set(out, x.k == E_ID || x.k == E_MEM ? elem_name(r, x, elem) : W_MUL, 1);
    }
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) changed(r, k, out);
}
static void names_only(const struct reader *r, int e, struct map *out)
{
    struct node n = nd(r, e);
    if (n.k == E_ID || n.k == E_MEM) map_set(out, n.s, 1);
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) names_only(r, k, out);
}
static void names(struct reader *r, int e, struct map *out)      /* the names it uses, with those that lengths depend on */
{
    struct node n = nd(r, e);
    if (n.k == E_ID || n.k == E_MEM) map_set(out, n.s, 1);
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) names(r, k, out);
    if (n.k == E_AT) { struct node x = n; while (x.k == E_AT) x = snd(r, x.a); map_set(out, elem_name(r, x, 1), 1); }
    if (!r->bad && (n.k == E_ID || n.k == E_MEM)) {
        int i = r->i; size_t from = r->tmp.n; int t = typ(r, e);
        if (r->bad) { if (!r->dead) { r->bad = 0; r->i = i; r->tmp.n = from; } return; }
        int c = with_type(r, t, W_COUNT);
        if (c > 0 && n.k == E_MEM) names_only(r, c, out);
    }
}

/* ---- the body of a function. p++ and p += n of a pointer become p = &p[n], so that there is one rule for them. */
static int one_step(struct reader *r, int e, const struct map *ptrs)
{
    struct node z = snd(r, e);
    if (z.k == E_COMMA) { int a = one_step(r, z.a, ptrs), b = one_step(r, z.b, ptrs); return pairs_of(r, E_COMMA, 0, a, b); }
    int v = z.k == E_POST || z.k == E_UN || z.k == E_SET ? strip(r, z.a) : 0, by = 0;
    if (!v || nd(r, v).k != E_ID || map_get(ptrs, nd(r, v).s) != 1) return e;
    if (z.k != E_SET && z.s == W_INC) by = leaf(r, E_NUM, W_ONE);
    else if (z.k == E_SET && z.s == W_SETADD) by = z.b;
    else return e;
    int at = pairs_of(r, E_AT, 0, v, by);
    return pairs_of(r, E_SET, W_SET, v, pairs_of(r, E_UN, W_AND, at, 0));
}
static void steps(struct reader *r, int x, const struct map *ptrs)
{
    if (!x) return;
    struct node n = nd(r, x);
    if (n.k == S_EXPR) { int e = one_step(r, n.a, ptrs); r->nodes.v[x].a = e; }
    else if (n.k == S_FOR) { steps(r, n.a, ptrs); if (n.c) { int e = one_step(r, n.c, ptrs); r->nodes.v[x].c = e; } steps(r, n.d, ptrs); }
    else if (n.k == S_BLOCK) for (int i = 0; i < n.n; i++) steps(r, r->kids.v[n.at + i], ptrs);
    else if (n.k == S_IF) { steps(r, n.b, ptrs); steps(r, n.c, ptrs); }
    else if (n.k == S_WHILE || n.k == S_SWITCH || n.k == S_DO) steps(r, n.b, ptrs);
}
static int ast(struct reader *r, int f)      /* the body of the function number f; 0 and r->bad: it was not understood */
{
    int i = r->i;
    r->i = r->fns.v[f].brace;
    int s = stmt(r);
    if (r->bad) return 0;
    r->i = i;
    struct map kinds = {0}; struct ints all = {0}; struct type y = ty(r, r->fns.v[f].t);      /* 1: all variables with this name are pointers. 2: not all */
    for (int k = 0; k < y.nparams; k += 2) { int n = r->kids.v[y.params + k], p = real_kind(r, r->kids.v[y.params + k + 1]) == Y_PTR; map_set(&kinds, n, map_get(&kinds, n) == 2 || !p ? 2 : 1); }
    walk(r, s, &all);
    for (size_t k = 0; k < all.n; k++) { struct node v = nd(r, all.v[k]); if (v.k == S_VAR) { int p = real_kind(r, v.t) == Y_PTR; map_set(&kinds, v.s, map_get(&kinds, v.s) == 2 || !p ? 2 : 1); } }
    steps(r, s, &kinds);
    map_free(kinds); free(all.v);
    return s;
}

/* ---- the C library */
static int fn_note(struct reader *r, int f, int note, int value) { return with_note(r, f, note, value); }
static void known(struct reader *r)
{
    int v = plain(r, Y_VOID, W_VOID), z = r->t_size, i = r->t_int, n = leaf(r, E_ID, W_V_N); size_t t = r->tmp.n;
    int own = with_note(r, with_note(r, ptr_to(r, v), W_OWNED, 0), W_OPT, 0), text = with_note(r, star(r, W_CHAR, 1), W_TEXT, 0), to = with_note(r, ptr_to(r, v), W_COUNT, n), from = many(r, W_VOID, 1, n), f;
    int product = pairs_of(r, E_BIN, W_MUL, leaf(r, E_ID, W_V_A), leaf(r, E_ID, W_V_B));
#define DEF(name, to) f = fn_of(r, t, to, 0, 0); map_set(&r->known, name, f);
#define NEW(name, zero, count) f = fn_of(r, t, ptr_to(r, v), 0, 0); f = fn_note(r, f, W_OWNED, 0); f = fn_note(r, f, W_OPT, 0); if (zero) f = fn_note(r, f, W_ZEROED, 0); f = fn_note(r, f, W_COUNT, count); map_set(&r->known, name, f);
    param(r, W_V_P, own); DEF(W_F_FREE, v)
    param(r, W_V_N, z); NEW(W_F_MALLOC, 0, n)
    param(r, W_V_A, z); param(r, W_V_B, z); NEW(W_F_CALLOC, 1, product)
    param(r, W_V_P, own); param(r, W_V_N, z); NEW(W_F_REALLOC, 0, n)
    param(r, W_V_D, to); param(r, W_V_S, from); param(r, W_V_N, z); DEF(W_F_MEMCPY, v)
    param(r, W_V_D, to); param(r, W_V_S, from); param(r, W_V_N, z); DEF(W_F_MEMMOVE, v)
    param(r, W_V_A, from); param(r, W_V_B, from); param(r, W_V_N, z); DEF(W_F_MEMCMP, i)
    param(r, W_V_D, to); param(r, W_V_C, z); param(r, W_V_N, z); DEF(W_F_MEMSET, v)
    param(r, W_V_S, text); DEF(W_F_STRLEN, z)
    param(r, W_V_A, text); param(r, W_V_B, text); DEF(W_F_STRCMP, i)
    param(r, W_V_S, text); DEF(W_F_PUTS, i)
    param(r, W_V_C, i); DEF(W_F_PUTCHAR, i)
    DEF(W_F_GETCHAR, i) DEF(W_F_ABORT, v)
    param(r, W_V_C, i); DEF(W_F_EXIT, v)
    param(r, W_V_X, plain(r, Y_INT, W_UNSIGNED)); DEF(W_F_CTZ, i)
}
static void map_clear(struct map *m) { m->p.n = 0; m->spot.n = 0; }
/* Gets ready to read a program: first reads what the C library has. */
static void begin(struct reader *r)
{
    words_first(r); node_none(r);
    r->t_int = plain(r, Y_INT, W_INT); r->t_size = plain(r, Y_INT, W_SIZE_T); r->t_diff = plain(r, Y_INT, W_PTRDIFF_T); r->t_long2 = plain(r, Y_INT, W_LLONG); r->t_void = plain(r, Y_VOID, W_VOID);
    map_set(&r->typedefs, W_TIME_T, r->t_long2); map_set(&r->typedefs, W_CLOCK_T, r->t_long2); map_set(&r->typedefs, W_T_FILE, r->t_long2);
    struct text x = {0};
    put(&x, LIBRARY); put(&r->text, LIBRARY);
    split(r, &x); promises(r); top(r);
    free(x.v);
    if (r->bad || r->skipped.n) { fputs("crust: its own library is not understood\n", stderr); abort(); }
    for (size_t i = 0; i < r->fns.n; i++) { struct fn f = r->fns.v[i]; map_set(&r->lib, f.name, f.t); }
    r->text.n = 0; r->t.n = 0; r->i = 0; r->fns.n = 0; r->anon = 0; r->threaded = 0; r->odd.n = 0;
    map_clear(&r->typedefs); map_clear(&r->fn);
    known(r);
}

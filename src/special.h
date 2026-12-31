/* Functions of the C library that no note can describe. A call of them is read as something else, that the other rules know:
 *     x = strtod(s, &end)      x = (got = crust_strtod_(s, &used), end = &s[used], got)      also strtol and its family
 *     strtok(s, d)             crust_tok1_(at, s, d), and strtok(NULL, d) is crust_tok2_(at, s, d): how far it got is a local variable, not a secret of the library
 * The comparison function of qsort gets const void *. What it takes them for, by a cast or in a variable, is what they are. */
static int new_name(struct reader *r, const char *what TEXT, int nr)      /* used3_ */
{
    struct text t = {0};
    put(&t, what); put_int(&t, nr); put(&t, "_");
    int id = name_of(&r->names, &t);
    free(t.v);
    return id;
}
static int calls(const struct reader *r, struct node n, int name) { return n.k == E_CALL && id_of(r, n.a) == name && !body_of(r, name); }
static int leads_from(const struct reader *r, int e)      /* the variable in v[i], *v, v[i].x */
{
    struct node n = snd(r, e);
    while (n.k == E_AT || n.k == E_UN && n.s == W_MUL || n.k == E_MEM) n = snd(r, n.a);
    return n.k == E_ID ? n.s : 0;
}
static int sets(struct node n) { return n.k == E_SET || n.k == E_POST || is_step(n); }
static int is_plain_text(struct reader *r, int t, int fixed)      /* char * or char[], or with const */
{
    struct type y = ty(r, real(r, t));
    return (y.k == Y_PTR || y.k == Y_ARR) && is_char(r, y.to) && !!ty(r, real(r, y.to)).fixed == fixed;
}
static int with_const(struct reader *r, int t)      /* a pointer to the same, that may not be written to */
{
    struct type y = ty(r, t); int from = y.k == Y_PTR ? t : real(r, t);
    y = ty(r, from);
    struct type q = ty(r, y.to);
    if (q.fixed) return t;
    q.fixed = 1; q.twin = 0;
    y.to = type_new(r, q); y.twin = 0;
    return type_new(r, y);
}
static void declare(struct ints *more, struct reader *r, int name, int t)      /* c: it is ours, so its name may end in _ */
{
    int v = make(r, (struct node){.k = S_VAR, .s = name, .t = t, .c = 1}); ints_add(more, v);
}
static int call_of(struct reader *r, int name, size_t from) { struct node n = {.k = E_CALL, .a = leaf(r, E_ID, name)}; n.n = (int)(r->tmp.n - from); n.at = keep(r, from); return make(r, n); }

static int led_by(struct reader *r, int g, int i)      /* what the parameter i of the library function g points to */
{
    struct type y = ty(r, map_get(&r->lib, g));
    return ty(r, real(r, r->kids.v[y.params + 2 * i + 1])).to;
}

/* ---- strtod and its family */
static int number_reader(struct reader *r, struct node n)      /* crust_strtod_ for strtod, or 0 */
{
    int f = n.k == E_CALL && n.n > 1 ? id_of(r, n.a) : 0;
    if (!f || body_of(r, f) || !map_has(&r->lib, f)) return 0;
    int g = line_of(r, "crust_", f, "_", 0, "");
    return map_has(&r->lib, g) ? g : 0;
}
static void one_number(struct reader *r, int e, int g, struct ints *more, struct map *ends)
{
    struct node n = nd(r, e), end = snd(r, arg(r, n, 1)); int s = arg(r, n, 0), f = id_of(r, n.a), nr = (int)more->n + 1;
    if (null(r, arg(r, n, 1))) return;
    while (end.k == E_CAST) end = snd(r, end.a);
    if (end.k != E_UN || end.s != W_AND) { wrong_name(r, "", f, "() needs NULL, or & and a pointer: strtod(s, &end)"); return; }
    if (!pure(r, s) || !pure(r, end.a)) { wrong_name(r, "", f, "() with side effects in it: put the text in a variable first"); return; }
    int got = new_name(r, "got", nr), used = new_name(r, "used", nr), v = id_of(r, end.a); size_t from = r->tmp.n;
    declare(more, r, got, ty(r, map_get(&r->lib, g)).to); declare(more, r, used, led_by(r, g, 1));
    int to = pairs_of(r, E_UN, W_AND, leaf(r, E_ID, used), 0);
    ints_add(&r->tmp, s); ints_add(&r->tmp, to);
    for (int i = 2; i < n.n; i++) { int a = arg(r, n, i); ints_add(&r->tmp, a); }
    int c = call_of(r, g, from), at = pairs_of(r, E_AT, 0, s, leaf(r, E_ID, used)), first = pairs_of(r, E_SET, W_SET, leaf(r, E_ID, got), c);
    int move = pairs_of(r, E_SET, W_SET, end.a, pairs_of(r, E_UN, W_AND, at, 0)), both = pairs_of(r, E_COMMA, 0, first, move);
    int value = leaf(r, E_ID, got);
    r->nodes.v[e] = (struct node){.k = E_COMMA, .a = both, .b = value};
    map_set(&r->w.helps, g, f);
    if (v) { int have = map_get(ends, v), b = id_of(r, s); if (have <= 0) map_set(ends, v, b ? b : W_ZERO); }
}
/* char *end; strtod(s, &end) with a const s: C takes the const away there. So end is const too, if nothing is written through it. */
static void end_const(struct reader *r, int f, const struct ints *all, const struct map *ends)
{
    struct type y = ty(r, r->fns.v[f].t); struct map open = {0};      /* the variables that lead to text that may be written to */
    if (!ends->p.n) return;
    for (int i = 0; i < y.nparams; i += 2) if (is_plain_text(r, r->kids.v[y.params + i + 1], 0)) map_set(&open, r->kids.v[y.params + i], 1);
    for (size_t i = 0; i < all->n; i++) {
        struct node x = nd(r, all->v[i]);
        if (x.k == S_VAR && !map_has(ends, x.s) && is_plain_text(r, x.t, 0)) map_set(&open, x.s, 1);
        int v = sets(x) && snd(r, x.a).k != E_ID ? leads_from(r, x.a) : 0;
        if (v && map_has(ends, v)) map_set(&open, v, 1);
    }
    for (size_t i = 0; i < all->n; i++) {
        struct node x = nd(r, all->v[i]);
        if (x.k != S_VAR || !map_has(ends, x.s) || map_has(&open, x.s) || map_has(&open, map_get(ends, x.s)) || real_kind(r, x.t) != Y_PTR || !is_plain_text(r, x.t, 0)) continue;
        int t = with_const(r, x.t);
        r->nodes.v[all->v[i]].t = t;
    }
    map_free(open);
}

/* ---- strtok */
static void tokens(struct reader *r, int f, const struct ints *all, struct ints *more)
{
    int name = intern(r, "strtok"), one = intern(r, "crust_tok1_"), two = intern(r, "crust_tok2_"), text = 0, first = 0, next = 0, made = 0; struct type y = ty(r, r->fns.v[f].t);
    for (size_t i = 0; i < all->n && !r->bad; i++) {
        struct node n = nd(r, all->v[i]);
        if (!calls(r, n, name) || n.n != 2) continue;
        if (null(r, arg(r, n, 0))) { next = 1; continue; }
        int v = id_of(r, arg(r, n, 0));
        if (!v) { no(r, "strtok() needs a variable: put the text in one first"); return; }
        if (text && text != v) { no(r, "strtok() on two texts in one function: make a function for each"); return; }
        text = v; first = 1;
    }
    if (r->bad || !first && !next) return;
    if (!text) { no(r, "strtok(NULL, ...) has to be in the same function as the strtok() that it goes on with"); return; }
    for (int i = 0; i < y.nparams; i += 2) made += r->kids.v[y.params + i] == text;
    for (size_t i = 0; i < all->n && next; i++) {
        struct node n = nd(r, all->v[i]);
        made += n.k == S_VAR && n.s == text;
        if (sets(n) && id_of(r, n.a) == text || n.k == E_UN && n.s == W_AND && id_of(r, n.a) == text) made = 2;
    }
    if (made > 1) { wrong_name(r, "strtok(NULL, ...) goes on in ", text, ", which changes in this function: use a variable that stays the same"); return; }
    int at = intern(r, "tok_"), size = number(r, 2), t = type_new(r, (struct type){.k = Y_ARR, .to = led_by(r, one, 0), .size = size});
    declare(more, r, at, t);
    for (size_t i = 0; i < all->n; i++) {
        struct node n = nd(r, all->v[i]); size_t from = r->tmp.n;
        if (!calls(r, n, name) || n.n != 2) continue;
        int g = null(r, arg(r, n, 0)) ? two : one, d = arg(r, n, 1), a = leaf(r, E_ID, at), s = leaf(r, E_ID, text);
        ints_add(&r->tmp, a); ints_add(&r->tmp, s); ints_add(&r->tmp, d);
        int c = call_of(r, g, from);
        struct node now = nd(r, c); r->nodes.v[all->v[i]] = now;
    }
    map_set(&r->w.helps, one, name);
}
static int special(struct reader *r, int f, int s)      /* the body s of the function number f, with these calls as what they are read as */
{
    struct ints all = {0}, more = {0}; struct map ends = {0};
    walk(r, s, &all);
    for (size_t i = all.n; i > 0 && !r->bad; i--) { int e = all.v[i - 1], g = number_reader(r, nd(r, e)); if (g) one_number(r, e, g, &more, &ends); }
    end_const(r, f, &all, &ends);
    if (!r->bad) tokens(r, f, &all, &more);
    for (size_t i = 0; i < all.n && !r->bad; i++) {      /* qsort(v, n, sizeof *v, (int (*)(const void *, const void *))f): the casts say nothing */
        struct node n = nd(r, all.v[i]);
        if (!calls(r, n, W_F_QSORT) || n.n != 4) continue;
        for (int k = 0; k < 4; k += 3) {
            struct node a = snd(r, arg(r, n, k)); int t = a.k == E_CAST ? real(r, a.t) : 0;
            if (t && (ty(r, t).k == Y_FUNC || ty(r, t).k == Y_PTR && real_kind(r, ty(r, t).to) == Y_VOID)) { int in = a.a; r->kids.v[n.at + k] = in; }
        }
    }
    if (more.n && !r->bad) {      /* { its variables; the body } */
        struct node b = nd(r, s), d = b; size_t from = r->tmp.n;
        for (size_t i = 0; i < more.n; i++) { int v = more.v[i]; ints_add(&r->tmp, v); }
        d.k = S_DECL; d.n = (int)more.n; d.at = keep(r, from);
        int decls = make(r, d);
        ints_add(&r->tmp, decls); ints_add(&r->tmp, s);
        b.k = S_BLOCK; b.n = 2; b.at = keep(r, from);
        s = make(r, b);
    }
    free(all.v); free(more.v); map_free(ends);
    return r->bad ? 0 : s;
}

/* ---- lists of pointers with notes: v[i] is v[i].<entry>, see entry_type in parse.h */
static int struct_type_of(struct reader *r, int t) { int text = real_text(r, t); return plain(r, Y_STRUCT, text); }
static int is_entry(struct reader *r, int e)
{
    int i = r->i, t = typ(r, e); size_t from = r->tmp.n;
    if (r->bad) { if (!r->dead) { r->bad = 0; r->i = i; r->tmp.n = from; } return 0; }      /* said when it is written out */
    struct type y = ty(r, real(r, t));
    return y.k == Y_STRUCT && map_has(&r->entries, y.text);
}
static int is_entry_type(struct reader *r, int t) { struct type y = ty(r, real(r, t)); return y.k == Y_STRUCT && map_has(&r->entries, y.text); }
static int in_braces(struct reader *r, int k, int t, int x)      /* { x }, for something of the type t */
{
    int item = make(r, (struct node){.k = E_ITEM, .a = x}); size_t from = r->tmp.n;
    ints_add(&r->tmp, item);
    struct node l = {.k = k, .t = t, .n = 1};
    l.at = keep(r, from);
    return make(r, l);
}
static void entry_list(struct reader *r, int t, int e)      /* the initializer e of something of the type t: "a" for an entry becomes {"a"} */
{
    struct type y = ty(r, real(r, t)); struct node l = nd(r, e); struct members m = {0};
    if (y.k == Y_STRUCT && !map_has(&r->entries, y.text)) m = inside_of(r, y.text); else if (y.k != Y_ARR) return;
    if (!deeper(r)) { r->deep--; return; }
    for (int i = 0, at = 0; i < l.n && !r->bad; i++, at++) {
        int item = r->kids.v[l.at + i], to = y.to; struct node x = nd(r, item), v = nd(r, x.a);
        if (l.n == 1 && !x.n && v.k == E_NUM && v.s == W_ZERO) break;      /* {0} */
        if (y.k == Y_STRUCT) {
            if (x.n) for (at = 0; at * 2 < m.n && r->kids.v[m.at + at * 2] != r->kids.v[x.at];) at++;
            if (at * 2 >= m.n || x.n > 1) break;      /* said when it is written out */
            to = r->kids.v[m.at + at * 2 + 1];
        }
        if (v.k == E_INIT) entry_list(r, to, x.a);
        else if (y.k == Y_ARR && is_entry_type(r, to)) { int in = in_braces(r, E_INIT, 0, x.a); r->nodes.v[item].a = in; }
    }
    r->deep--;
}
static void entry(struct reader *r, int e, int whole)      /* whole: the place itself is meant, as after & */
{
    struct node n = nd(r, e);
    if (n.k == E_LIT) entry_list(r, n.t, e);
    if (n.k == E_SET && n.s == W_SET) {      /* v[i] = x, where v[i] has a COUNT: they change together, as (struct ...){x} */
        entry(r, n.a, 0); entry(r, n.b, 0);
        struct node x = snd(r, n.a);
        if (r->bad || x.k != E_MEM || x.s != W_ENTRY) return;
        int t = typ(r, x.a), note = r->bad ? -1 : with_type(r, map_get(&r->entries, ty(r, real(r, t)).text), W_COUNT);
        if (note < 0) return;
        int l = in_braces(r, E_LIT, struct_type_of(r, t), n.b);
        r->nodes.v[e].a = x.a; r->nodes.v[e].b = l;
        return;
    }
    int in = n.k == E_PAR ? whole : n.k == E_UN && n.s == W_AND || n.k == E_MEM && n.s == W_ENTRY;
    for (int i = 0, k; !r->bad && (k = kid(r, e, i)) >= 0; i++) entry(r, k, in);
    if (n.k == E_SIZEE) entry(r, n.a, 1);
    if (r->bad || whole || n.k != E_AT && n.k != E_ID && !(n.k == E_UN && n.s == W_MUL) || !is_entry(r, e)) return;
    int place = make(r, n);
    r->nodes.v[e] = (struct node){.k = E_MEM, .s = W_ENTRY, .a = place};
}
static void entries_in(struct reader *r, int s)
{
    if (!s || r->bad) return;
    if (!deeper(r)) { r->deep--; return; }
    struct node n = nd(r, s);
    if (n.k == S_BLOCK || n.k == S_FOR) scope_open(r);
    if (n.k == S_BLOCK) for (int i = 0; i < n.n; i++) entries_in(r, r->kids.v[n.at + i]);
    else if (n.k == S_DECL) for (int i = 0; i < n.n; i++) { struct node v = nd(r, r->kids.v[n.at + i]); if (v.a) { if (nd(r, v.a).k == E_INIT) entry_list(r, v.t, v.a); entry(r, v.a, 0); } scope_add(r, v.s, v.t); }
    else if (n.k == S_FOR) { entries_in(r, n.a); if (n.b) entry(r, n.b, 0); if (n.c) entry(r, n.c, 0); entries_in(r, n.d); }
    else if (n.k == S_EXPR || n.k == S_RETURN || n.k == S_IF || n.k == S_WHILE || n.k == S_DO || n.k == S_SWITCH) {
        if (n.a) entry(r, n.a, 0);
        if (n.k != S_EXPR && n.k != S_RETURN) entries_in(r, n.b);
        if (n.k == S_IF) entries_in(r, n.c);
    }
    if (n.k == S_BLOCK || n.k == S_FOR) scope_close(r);
    r->deep--;
}
/* char *p; make(&p): p has the type that make() says, also a struct with one member. So its name stands for p.<entry>, and &p is the address of the struct. */
static int led_to(struct reader *r, int t)      /* t is a pointer to one entry: the type of that, or 0 */
{
    struct type y = ty(r, real(r, t));
    return y.k == Y_PTR && is_entry_type(r, y.to) && !ty(r, real(r, y.to)).fixed ? struct_type_of(r, y.to) : 0;
}
static void addressed_as(struct reader *r, int e, int t, struct map *out)      /* e goes to something of the type t */
{
    struct node n = snd(r, e); int v = n.k == E_UN && n.s == W_AND ? id_of(r, n.a) : 0, to = v ? led_to(r, t) : 0;
    if (to && !map_has(out, v)) map_set(out, v, to);
}
static void addressed(struct reader *r, int s)
{
    struct ints all = {0}; struct map out = {0};
    walk(r, s, &all);
    for (size_t i = 0; i < all.n && !r->bad; i++) {
        struct node n = nd(r, all.v[i]); int f = n.k == E_CALL ? map_get(&r->fn, id_of(r, n.a)) : -1;
        if (n.k == S_VAR && n.a) addressed_as(r, n.a, n.t, &out);
        struct type y = ty(r, f < 0 ? 0 : r->fns.v[f].t);
        for (int k = 0; f >= 0 && k < n.n && k * 2 < y.nparams; k++) addressed_as(r, arg(r, n, k), r->kids.v[y.params + k * 2 + 1], &out);
    }
    for (size_t i = 0; i < all.n && out.p.n && !r->bad; i++) {
        struct node n = nd(r, all.v[i]); int to = n.k == S_VAR ? map_get(&out, n.s) : -1;
        if (to <= 0 || real_kind(r, n.t) != Y_PTR || noted(r, n.t, W_STATIC)) continue;
        struct type a = ty(r, real(r, n.t)), b = ty(r, map_get(&r->entries, ty(r, to).text));
        if (!same_type(r, a.to, b.to)) continue;      /* said when it is written out */
        int init = n.a ? in_braces(r, E_INIT, 0, n.a) : 0;
        r->nodes.v[all.v[i]].t = to; r->nodes.v[all.v[i]].a = init;
    }
    free(all.v); map_free(out);
}
static void entries(struct reader *r, int f, int s)      /* the body s of the function number f. What is looked at now keeps its names */
{
    struct ints names = TAKE(r->scope), blocks = TAKE(r->blocks); struct type y = ty(r, r->fns.v[f].t);
    scope_open(r);
    for (int i = 0; i < y.nparams; i += 2) scope_add(r, r->kids.v[y.params + i], r->kids.v[y.params + i + 1]);
    addressed(r, s);
    entries_in(r, s);
    free(r->scope.v); free(r->blocks.v);
    r->scope = names; r->blocks = blocks;
}

static void entry_globals(struct reader *r)
{
    for (size_t i = 0; i < r->values.p.n && !r->bad; i++) {
        struct pair g = r->values.p.v[i]; int t = g.k < 0 ? -1 : map_get(&r->globals, g.k);
        if (t >= 0 && nd(r, g.v).k == E_INIT) entry_list(r, t, g.v);
    }
}

/* ---- the comparison function of qsort */
static int is_void_ptr(struct reader *r, int t) { struct type y = ty(r, real(r, t)); if (y.k != Y_PTR || ty(r, t).nnotes) return 0; struct type q = ty(r, real(r, y.to)); return q.k == Y_VOID && q.fixed; }
static void compares(struct reader *r, int f, int s)      /* the function number f, int f(const void *a, const void *b), with the body s */
{
    struct ints all = {0}; struct type y = ty(r, r->fns.v[f].t); int a = r->kids.v[y.params], b = r->kids.v[y.params + 2], t = 0;
    walk(r, s, &all);
    for (size_t i = 0; i < all.n; i++) {
        struct node n = nd(r, all.v[i]); int v = n.k == E_CAST || n.k == S_VAR && n.a ? id_of(r, n.a) : 0;
        if (n.k == S_VAR && n.a && snd(r, n.a).k == E_CAST) v = id_of(r, snd(r, n.a).a);
        if (!v || v != a && v != b || real_kind(r, n.t) != Y_PTR || is_void_ptr(r, n.t)) continue;
        int q = with_const(r, n.t);
        r->nodes.v[all.v[i]].t = q;
        if (!t) t = ty(r, real(r, q)).to;
    }
    if (t) {
        size_t from = r->tmp.n; int p = ptr_to(r, t);
        param(r, a, p); param(r, b, p);
        int q = fn_of(r, from, y.to, 0, 0);
        r->fns.v[f].t = q; r->fns.v[f].cast = 1;
    }
    free(all.v);
}
static int may_compare(struct reader *r, struct fn f)
{
    struct type y = ty(r, f.t);
    if (!f.body || f.cast || r->t.v[f.tok].sys || y.nparams != 4 || y.nnotes) return 0;
    if (real_kind(r, y.to) != Y_INT || r->bad) return 0;
    return is_void_ptr(r, r->kids.v[y.params + 1]) && is_void_ptr(r, r->kids.v[y.params + 3]);
}

/* ---- the functions that these calls become, in C. They are part of what is trusted. */
static const char TOKEN_HELP[] =
    "static __attribute__((unused)) char *crust_tok2_(size_t *t, char *s, const char *d)\n"      /* t[0]: how much of s it may use, t[1]: where it goes on */
    "{\n"
    "    size_t i = t[1], n = t[0]; unsigned long long in[4] = {0};\n"
    "#define IN_(c) (in[(unsigned char)(c) >> 6] >> ((unsigned char)(c) & 63) & 1)\n"
    "    for (; *d; d++) in[(unsigned char)*d >> 6] |= 1ull << ((unsigned char)*d & 63);\n"
    "    while (i < n && s[i] && IN_(s[i])) i++;\n"
    "    if (i >= n || !s[i]) { t[1] = n; return 0; }\n"
    "    size_t from = i;\n"
    "    while (i < n && s[i] && !IN_(s[i])) i++;\n"
    "#undef IN_\n"
    "    if (i >= n) { t[1] = n; return 0; }\n"
    "    if (s[i]) s[i++] = 0;\n"
    "    t[1] = i;\n"
    "    return s + from;\n"
    "}\n"
    "static __attribute__((unused)) char *crust_tok1_(size_t *t, char *s, const char *d) { t[0] = __builtin_strlen(s) + 1; t[1] = 0; return crust_tok2_(t, s, d); }\n";
/* A merge sort, so equal elements stay in their order. Whatever the comparison says, it stays inside the array, which the qsort of some systems does not.
 * Always inlined: GCC then knows the size and the comparison. Without memory for a copy it is a heap sort. */
static const char SORT_HELP[] =
    "static inline __attribute__((always_inline, unused)) void crust_sort_(void *v, size_t n, size_t z, int (*f)(const void *, const void *))\n"
    "{\n"
    "    char *a = v; const size_t run = 8;\n"
    "    if (n < 2 || !z) return;\n"
    "    char *raw = __builtin_malloc(n * z + z + 192);\n"
    "    if (!raw) {\n"
    "#define SWAP_(p, q) for (size_t w_ = 0; w_ < z; w_++) { char c_ = (p)[w_]; (p)[w_] = (q)[w_]; (q)[w_] = c_; }\n"
    "        for (size_t start = n / 2, end = n; end > 1;) {\n"
    "            if (start) start--; else { end--; SWAP_(a, a + end * z) if (end < 2) break; }\n"
    "            for (size_t i = start, k; (k = 2 * i + 1) < end; i = k) {\n"
    "                if (k + 1 < end && f(a + k * z, a + (k + 1) * z) < 0) k++;\n"
    "                if (f(a + i * z, a + k * z) >= 0) break;\n"
    "                SWAP_(a + i * z, a + k * z)\n"
    "            }\n"
    "        }\n"
    "#undef SWAP_\n"
    "        return;\n"
    "    }\n"
    "    char *one = (char *)(((__UINTPTR_TYPE__)raw + 63) & ~(__UINTPTR_TYPE__)63), *b = one + ((z + 63) & ~(size_t)63);\n"
    "    for (size_t from = 0; from < n; from += run) {\n"
    "        size_t to = n - from < run ? n : from + run;\n"
    "        for (size_t i = from + 1; i < to; i++) {\n"
    "            size_t j = i;\n"
    "            if (f(a + (i - 1) * z, a + i * z) <= 0) continue;\n"
    "            __builtin_memcpy(one, a + i * z, z);\n"
    "            do { __builtin_memcpy(a + j * z, a + (j - 1) * z, z); j--; } while (j > from && f(a + (j - 1) * z, one) > 0);\n"
    "            __builtin_memcpy(a + j * z, one, z);\n"
    "        }\n"
    "    }\n"
    "    char *s = a, *d = b;\n"
    "    for (size_t w = run; w < n; w *= 2) {\n"
    "        for (size_t from = 0; from < n; from += 2 * w) {\n"
    "            size_t mid = n - from < w ? n : from + w, to = n - mid < w ? n : mid + w, i = from, j = mid, k = from;\n"
    "            if (mid < to && f(s + (mid - 1) * z, s + mid * z) > 0)\n"
    "                while (i < mid && j < to) {\n"
    "                    if (f(s + i * z, s + j * z) <= 0) { __builtin_memcpy(d + k * z, s + i * z, z); i++; } else { __builtin_memcpy(d + k * z, s + j * z, z); j++; }\n"
    "                    k++;\n"
    "                }\n"
    "            __builtin_memcpy(d + k * z, s + i * z, (mid - i) * z); k += mid - i;\n"
    "            __builtin_memcpy(d + k * z, s + j * z, (to - j) * z);\n"
    "        }\n"
    "        char *x = s; s = d; d = x;\n"
    "    }\n"
    "    if (s != a) __builtin_memcpy(a, s, n * z);\n"
    "    __builtin_free(raw);\n"
    "}\n";

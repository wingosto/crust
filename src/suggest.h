/* crust --notes: which notes a program without them probably needs. These are guesses, from the loops around an index, from what is called and from what
 * is returned. A wrong one does no harm: crust checks it like any other. A guess counts at once, so that what calls the function can follow from it. */
struct limit { int ok, e; long long more; int weak; };      /* less than e + more; e is 0: only the number. weak: only that v[e] is used, no loop says how far it goes */
struct edit { int tok, words; };      /* words to put after a token */
LIST(edits, struct edit)
struct guess { int f, body; struct ints loops, seen; };
enum { ROUNDS = 6 };

static int ints_has(const struct ints *l, int x) { for (size_t i = 0; i < l->n; i++) if (l->v[i] == x) return 1; return 0; }
static void put_expr(const struct reader *r, struct text *t, int e)
{
    struct node n = nd(r, e);
    if (n.k == E_ID || n.k == E_NUM) put(t, say(r, n.s));
    else if (n.k == E_PAR) { put(t, "("); put_expr(r, t, n.a); put(t, ")"); }
    else if (n.k == E_UN) { put(t, say(r, n.s)); put_expr(r, t, n.a); }
    else if (n.k == E_BIN) {
        int low = n.s == W_MUL && nd(r, n.a).k == E_BIN && nd(r, n.a).s != W_MUL, right = n.s == W_MUL && nd(r, n.b).k == E_BIN;
        put(t, low ? "(" : ""); put_expr(r, t, n.a); put(t, low ? ") " : " "); put(t, say(r, n.s)); put(t, right ? " (" : " "); put_expr(r, t, n.b); put(t, right ? ")" : "");
    }
}
static int is_int_param(struct reader *r, const struct guess *g, int name)
{
    struct type y = ty(r, r->fns.v[g->f].t);
    for (int i = 0; i < y.nparams; i += 2) if (r->kids.v[y.params + i] == name) return real_kind(r, r->kids.v[y.params + i + 1]) == Y_INT;
    return 0;
}
static int param_of(const struct reader *r, const struct guess *g, int name)
{
    struct type y = ty(r, r->fns.v[g->f].t);
    for (int i = 0; i < y.nparams; i += 2) if (r->kids.v[y.params + i] == name) return 1;
    return 0;
}
static int only_value(struct reader *r, const struct guess *g, int name)      /* what a local variable always is: the one thing that is put in it, or 0 */
{
    struct ints all = {0}; int v = 0, times = 0;
    walk(r, g->body, &all);
    for (size_t i = 0; i < all.n; i++) {
        struct node n = nd(r, all.v[i]);
        if (n.k == S_VAR && n.s == name && n.a) { v = n.a; times++; }
        else if (n.k == E_SET && id_of(r, n.a) == name) { v = n.b; times += n.s == W_SET ? 1 : 2; }
        else if ((n.k == E_POST || is_step(n)) && id_of(r, n.a) == name) times = 2;
    }
    free(all.v);
    return times == 1 ? v : 0;
}
static struct limit no_limit(void) { return (struct limit){0}; }
static struct limit exactly(struct reader *r, const struct guess *g, int e, int deep)      /* e as something that a note can say: made of parameters */
{
    struct node n = snd(r, e); struct num c = fold(r, e);
    if (c.ok && !c.neg && c.v < 1000000000) return (struct limit){1, 0, (long long)c.v, 0};
    if (deep > 5) return no_limit();
    if (n.k == E_CAST && real_kind(r, n.t) == Y_INT) return exactly(r, g, n.a, deep + 1);
    if (n.k == E_ID && is_int_param(r, g, n.s)) return (struct limit){1, strip(r, e), 0, 0};
    if (n.k == E_ID && !param_of(r, g, n.s)) { int v = only_value(r, g, n.s); return v ? exactly(r, g, v, deep + 1) : no_limit(); }
    if (n.k != E_BIN) return no_limit();
    struct limit a = exactly(r, g, n.a, deep + 1), b = exactly(r, g, n.b, deep + 1);
    if (!a.ok || !b.ok) return no_limit();
    if (n.s == W_ADD && !(a.e && b.e)) return (struct limit){1, a.e ? a.e : b.e, a.more + b.more, 0};
    if (n.s == W_SUB && !b.e) return (struct limit){1, a.e, a.more - b.more, 0};
    if (n.s != W_ADD && n.s != W_MUL || a.more && a.e || b.more && b.e || !a.e || !b.e) return no_limit();
    return (struct limit){1, pairs_of(r, E_BIN, n.s, a.e, b.e), 0, 0};
}
static struct limit below(struct reader *r, const struct guess *g, int e, int deep);
static struct limit by_test(struct reader *r, const struct guess *g, int test, int name, int deep)      /* what a condition says of the variable */
{
    struct node n = snd(r, test);
    if (n.k != E_BIN) return no_limit();
    if (n.s == W_LAND) { struct limit a = by_test(r, g, n.a, name, deep); return a.ok ? a : by_test(r, g, n.b, name, deep); }
    int left = id_of(r, n.a) == name, other = left ? n.b : n.a, less = n.s == (left ? W_LT : W_GT) || n.s == W_NE, upto = n.s == (left ? W_LE : W_GE);
    if (!left && id_of(r, n.b) != name || !less && !upto) return no_limit();
    struct limit x = exactly(r, g, other, deep + 1);
    if (!x.ok) { x = below(r, g, other, deep + 1); if (x.ok && less) x.more--; }      /* j < i, and i < n */
    if (x.ok && upto) x.more++;
    return x;
}
static struct limit from_top(struct reader *r, const struct guess *g, struct node loop, int name, int deep)      /* for (i = n - 1; i >= 0; i--) */
{
    struct node a = nd(r, loop.a), c = snd(r, loop.c); int start = 0;
    int down = (c.k == E_POST || is_step(c)) && c.s == W_DEC && id_of(r, c.a) == name || c.k == E_SET && c.s == W_SETSUB && id_of(r, c.a) == name;
    if (!down) return no_limit();
    if (a.k == S_DECL) for (int i = 0; i < a.n; i++) { struct node v = nd(r, r->kids.v[a.at + i]); if (v.s == name) start = v.a; }
    struct node s = a.k == S_EXPR ? snd(r, a.a) : a;
    while (s.k == E_COMMA) s = snd(r, id_of(r, snd(r, s.b).a) == name ? s.b : s.a);
    if (s.k == E_SET && id_of(r, s.a) == name) start = s.b;
    struct limit x = start ? exactly(r, g, start, deep + 1) : no_limit();
    if (x.ok) x.more++;
    return x;
}
static struct limit below(struct reader *r, const struct guess *g, int e, int deep)      /* what e is always less than, as far as the loops around it tell */
{
    struct node n = snd(r, e);
    if (deep > 5) return no_limit();
    struct limit x = exactly(r, g, e, deep + 1);
    if (x.ok && !x.e) { x.more++; return x; }
    if (n.k == E_CAST) return below(r, g, n.a, deep + 1);
    if (n.k == E_ID) {
        for (size_t i = g->loops.n; i > 0; i--) {
            struct node l = nd(r, g->loops.v[i - 1]); int test = l.k == S_FOR ? l.b : l.a;
            struct limit y = test ? by_test(r, g, test, n.s, deep) : no_limit();
            if (!y.ok && l.k == S_FOR && l.c) y = from_top(r, g, l, n.s, deep);
            if (y.ok) return y;
        }
        int v = param_of(r, g, n.s) ? 0 : only_value(r, g, n.s);
        if (v) return below(r, g, v, deep + 1);
        if (x.ok) { x.more++; x.weak = 1; }
        return x;
    }
    if (n.k == E_BIN && n.s == W_ADD) {
        struct node m = snd(r, n.a); int j = n.b;
        if (m.k != E_BIN || m.s != W_MUL) { m = snd(r, n.b); j = n.a; }
        if (m.k == E_BIN && m.s == W_MUL) {      /* v[i * w + j] */
            for (int k = 0; k < 2; k++) {
                struct limit w = exactly(r, g, k ? m.a : m.b, deep + 1), i = below(r, g, k ? m.b : m.a, deep + 1), z = below(r, g, j, deep + 1);
                if (!w.ok || !i.ok || !z.ok || i.more || z.more != w.more || w.more && w.e || !i.e || !w.e || !same_expr(r, z.e, w.e, 0, 0)) continue;
                return (struct limit){1, pairs_of(r, E_BIN, W_MUL, i.e, w.e), 0, i.weak | z.weak};
            }
            return no_limit();
        }
    }
    if (n.k == E_BIN && (n.s == W_ADD || n.s == W_SUB)) {
        struct num c = fold(r, n.b); struct limit a = below(r, g, n.a, deep + 1);
        if (!a.ok || !c.ok || c.neg || c.v > 1000000) return no_limit();
        a.more += n.s == W_ADD ? (long long)c.v : -(long long)c.v;
        return a;
    }
    if (n.k == E_BIN && n.s == W_MOD) return exactly(r, g, n.b, deep + 1);
    return no_limit();
}

static int says_length(const char *s TEXT)      /* n, len, arr_size, numsSize, num_items */
{
    static const char *const all[] = {"len", "length", "size", "count", "num", "cnt", "sz"};
    size_t n = strlen(s); struct text low = {0}; int yes = n == 1 && (s[0] == 'n' || s[0] == 'N');
    for (size_t i = 0; i < n; i++) text_add(&low, s[i] >= 'A' && s[i] <= 'Z' ? (char)(s[i] + 32) : s[i]);
    for (size_t k = 0; k < sizeof all / sizeof all[0]; k++) {
        size_t m = strlen(all[k]);
        for (size_t i = 0; i + m <= n && !yes; i++) yes = stands(low.v, n, i, all[k]) && (i == 0 || i + m == n);
    }
    free(low.v);
    return yes;
}
/* ---- all uses of one parameter */
struct uses { int text, index, steps, votes, best, weak, unknown, passed, written; long long more; };
static int zero_like(struct reader *r, int e) { struct num c = fold(r, e); struct node n = snd(r, e); return c.ok && !c.v || n.k == E_CHR && !strcmp(say(r, n.s), "'\\0'"); }
static int element_of(struct reader *r, int e, int p)      /* *p, p[i] or *p++ */
{
    struct node n = snd(r, e);
    if (n.k == E_AT) return id_of(r, n.a) == p;
    if (n.k != E_UN || n.s != W_MUL) return 0;
    struct node in = snd(r, n.a);
    return id_of(r, n.a) == p || in.k == E_POST && id_of(r, in.a) == p;
}
static void vote(struct reader *r, struct uses *u, struct limit x)      /* the length that is said most often, and the longest of those */
{
    if (!x.ok) { u->unknown = 1; return; }
    int named = id_of(r, u->best), again = u->votes && x.e && u->best && x.weak != u->weak;
    if (again && same_expr(r, x.e, u->best, 0, 0)) {      /* v[last] next to a loop up to last. But v[n] says nothing if n is the length */
        int length = named && says_length(say(r, named));
        if (length ? u->weak : x.more > u->more) u->more = x.more;
        u->weak = 0;
        return;
    }
    if (!u->votes || !u->best && x.e || u->weak && !x.weak && x.e) { u->best = x.e; u->more = x.more; u->weak = x.weak; u->votes = 1; return; }
    if (x.weak && !u->weak && u->best) return;
    if (!x.e && u->best) return;
    if (!x.e && !u->best || x.e && u->best && same_expr(r, x.e, u->best, 0, 0)) { u->votes++; if (x.more > u->more) u->more = x.more; return; }
    u->votes--;
    if (u->votes <= 0) { u->best = x.e; u->more = x.more; u->weak = x.weak; u->votes = 1; }
}
static int type_of_fn(const struct reader *r, int name)      /* what crust knows of the C library says more than its headers */
{
    int f = name ? map_get(&r->fn, name) : -1;
    if (f >= 0 && r->fns.v[f].body || !name) return f >= 0 ? r->fns.v[f].t : 0;
    return map_has(&r->lib, name) ? map_get(&r->lib, name) : map_has(&r->known, name) ? map_get(&r->known, name) : f >= 0 ? r->fns.v[f].t : 0;
}
static void truth(struct reader *r, int e, int p, struct uses *u)      /* a condition: `while (*p)` says that a zero comes */
{
    struct node n = snd(r, e);
    if (!e) return;
    if (n.k == E_BIN && (n.s == W_LAND || n.s == W_LOR)) { truth(r, n.a, p, u); truth(r, n.b, p, u); return; }
    if (n.k == E_UN && n.s == W_NOT) { truth(r, n.a, p, u); return; }
    if (n.k == E_BIN && (n.s == W_NE || n.s == W_EQ) && zero_like(r, n.b)) e = n.a;
    if (element_of(r, e, p)) u->text = 1;
}
static void passed_on(struct reader *r, const struct guess *g, struct node n, int p, struct uses *u)      /* a call */
{
    int f = id_of(r, n.a), t = type_of_fn(r, f), prints = flags_of(f) & FORMATF; struct type y = ty(r, t);
    for (int i = 0; i < n.n; i++) {
        int a = arg(r, n, i); struct node x = snd(r, a);
        while (x.k == E_CAST) { a = x.a; x = snd(r, a); }
        if (id_of(r, a) != p) continue;
        if (prints) { u->text = 1; continue; }
        if (i * 2 >= y.nparams) continue;
        int q = r->kids.v[y.params + i * 2 + 1], c = with_type(r, q, W_COUNT);
        if (noted(r, q, W_TEXT)) { u->text = 1; continue; }
        if (c <= 0 || real_kind(r, q) != Y_PTR || real_kind(r, to_of(r, q)) == Y_VOID) continue;
        struct map m = {0};
        for (int k = 0; k < n.n && k * 2 < y.nparams; k++) { int given = arg(r, n, k); map_set(&m, r->kids.v[y.params + k * 2], given); }
        int many = subst(r, c, &m);
        map_free(m);
        struct limit l = exactly(r, g, many, 0);
        u->passed = 1;
        vote(r, u, l);
    }
}
static void uses_of(struct reader *r, struct guess *g, int e, int p, struct uses *u)
{
    struct node n = nd(r, e);
    if (!e) return;
    if (!deeper(r)) { r->deep--; return; }
    if (n.k == E_AT && id_of(r, n.a) == p) { struct num c = fold(r, n.b); u->index |= !c.ok || c.v != 0; struct limit x = below(r, g, n.b, 0); vote(r, u, x); }
    if (n.k == E_SET && id_of(r, n.a) == p) {      /* p++ is p = &p[1] */
        struct node b = snd(r, n.b), at = b.k == E_UN && b.s == W_AND ? snd(r, b.a) : (struct node){0};
        u->steps = 1;
        if (at.k == E_AT && id_of(r, at.a) == p) { uses_of(r, g, at.b, p, u); r->deep--; return; }
    }
    if (n.k == E_POST && id_of(r, n.a) == p) u->steps = 1;
    if (n.k == E_SET && element_of(r, n.a, p) || (n.k == E_POST || is_step(n)) && element_of(r, n.a, p)) u->written = 1;
    if (n.k == E_CALL) passed_on(r, g, n, p, u);
    if (n.k == E_IF) truth(r, n.a, p, u);
    if (n.k == E_BIN && (n.s == W_NE || n.s == W_EQ) && zero_like(r, n.b) && element_of(r, n.a, p) && snd(r, n.b).k == E_CHR) u->text = 1;
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) uses_of(r, g, k, p, u);
    r->deep--;
}
static void uses_in(struct reader *r, struct guess *g, int s, int p, struct uses *u)
{
    if (!s) return;
    if (!deeper(r)) { r->deep--; return; }
    struct node n = nd(r, s); int loop = n.k == S_FOR || n.k == S_WHILE || n.k == S_DO;
    if (loop) { ints_add(&g->loops, s); truth(r, n.k == S_FOR ? n.b : n.a, p, u); }
    if (n.k == S_BLOCK) for (int i = 0; i < n.n; i++) uses_in(r, g, r->kids.v[n.at + i], p, u);
    else if (n.k == S_DECL) for (int i = 0; i < n.n; i++) { struct node v = nd(r, r->kids.v[n.at + i]); uses_of(r, g, v.a, p, u); }
    else if (n.k == S_FOR) { uses_in(r, g, n.a, p, u); uses_of(r, g, n.b, p, u); uses_of(r, g, n.c, p, u); uses_in(r, g, n.d, p, u); }
    else if (n.k == S_IF || n.k == S_WHILE || n.k == S_DO || n.k == S_SWITCH) {
        if (n.k == S_IF) truth(r, n.a, p, u);
        uses_of(r, g, n.a, p, u); uses_in(r, g, n.b, p, u);
        if (n.k == S_IF) uses_in(r, g, n.c, p, u);
    } else if (n.k == S_EXPR || n.k == S_RETURN) uses_of(r, g, n.a, p, u);
    if (loop && g->loops.n) g->loops.n--;
    r->deep--;
}
static int top_index(struct reader *r, struct type y)      /* search(int *v, int left, int right): the number that is called like a last index */
{
    static const char *const all[] = {"r", "r_", "right", "high", "hi", "end", "last", "ub", "upper"};
    for (int j = 0; j < y.nparams; j += 2) {
        int name = r->kids.v[y.params + j];
        if (real_kind(r, r->kids.v[y.params + j + 1]) != Y_INT) continue;
        for (size_t k = 0; k < sizeof all / sizeof all[0]; k++) if (stands(say(r, name), strlen(say(r, name)), 0, all[k]) && (strlen(say(r, name)) == strlen(all[k]) || strlen(all[k]) > 1)) return leaf(r, E_ID, name);
    }
    return 0;
}
static int length_after(struct reader *r, struct type y, int i)      /* f(int *v, int n): the number that comes after the pointer at i and is called like a length */
{
    for (int j = i + 2; j < y.nparams; j += 2) {
        int name = r->kids.v[y.params + j];
        if (real_kind(r, r->kids.v[y.params + j + 1]) != Y_INT) continue;
        if (says_length(say(r, name))) return leaf(r, E_ID, name);
    }
    return 0;
}

/* ---- where the words go */
static size_t closing(const struct reader *r, size_t i)      /* the token that closes the bracket at i */
{
    int n = 0;
    for (; i < r->t.n; i++) { int v = r->t.v[i].v; n += (v == W_LPAR || v == W_LBRA || v == W_LCUR) - (v == W_RPAR || v == W_RBRA || v == W_RCUR); if (!n) return i; }
    return 0;
}
static size_t list_of(const struct reader *r, struct fn f)      /* the ( after the name of the function */
{
    for (size_t i = (size_t)f.tok; i + 1 < r->t.n && i < (size_t)f.brace; i++) if (r->t.v[i].v == f.name && r->t.v[i + 1].v == W_LPAR) return i + 1;
    return 0;
}
static size_t spot_of(const struct reader *r, struct fn f, int name)      /* the token after which the notes of a parameter go; 0: not found */
{
    size_t i = list_of(r, f), end = i ? closing(r, i) : 0;
    for (; i < end; i++) {
        if (r->t.v[i].v != name || r->t.v[i + 1].v != W_COMMA && r->t.v[i + 1].v != W_RPAR && r->t.v[i + 1].v != W_LBRA) continue;
        while (i + 1 < end && r->t.v[i + 1].v == W_LBRA) i = closing(r, i + 1);
        return i;
    }
    return 0;
}
static void put_limit(const struct reader *r, struct text *t, int e, long long more)
{
    if (!e) { put_int(t, more); return; }
    put_expr(r, t, e);
    if (more) { put(t, more > 0 ? " + " : " - "); put_int(t, more > 0 ? more : -more); }
}
static int limit_node(struct reader *r, int e, long long more)
{
    int n = number(r, more < 0 ? -more : more);
    return !e ? n : more ? pairs_of(r, E_BIN, more > 0 ? W_ADD : W_SUB, e, n) : e;
}
static void say_so(struct reader *r, struct edits *out, size_t tok, const struct text *t)
{
    if (!tok || !t->n) return;
    int w = name_of(&r->names, t);
    edits_add(out, (struct edit){(int)tok, w});
}
static void set_param(struct reader *r, int f, int i, int t)      /* the parameter i now has the type t */
{
    struct type y = ty(r, r->fns.v[f].t); size_t from = r->tmp.n;
    for (int k = 0; k < y.nparams; k++) { int x = r->kids.v[y.params + k]; ints_add(&r->tmp, k == i + 1 ? t : x); }
    y.params = keep(r, from); y.twin = 0;
    int q = type_new(r, y);
    r->fns.v[f].t = q;
}
static int calls_itself(struct reader *r, const struct guess *g)
{
    struct ints all = {0}; int yes = 0;
    walk(r, g->body, &all);
    for (size_t i = 0; i < all.n; i++) { struct node n = nd(r, all.v[i]); yes |= n.k == E_CALL && id_of(r, n.a) == r->fns.v[g->f].name; }
    free(all.v);
    return yes;
}
static int guess_param(struct reader *r, struct guess *g, int i, int last, struct edits *out)      /* whether a note was found. last: now also by the name of a parameter */
{
    struct fn f = r->fns.v[g->f]; struct type y = ty(r, f.t); int name = r->kids.v[y.params + i], t = r->kids.v[y.params + i + 1];
    if (real_kind(r, t) != Y_PTR || noted(r, t, W_COUNT) || noted(r, t, W_TEXT) || !name) return 0;
    int k = real_kind(r, to_of(r, t));
    if (k == Y_VOID || k == Y_FN || k == Y_NONE) return 0;
    struct uses u = {0}; struct text w = {0}; int ch = is_char(r, to_of(r, t));
    uses_in(r, g, g->body, name, &u);
    if (ch && last && (u.steps || u.index) && !u.written && !u.best && !length_after(r, y, i) && !top_index(r, y)) u.text = 1;
    if (ch && u.text) { put(&w, " TEXT"); t = with_note(r, t, W_TEXT, 0); }
    else {
        int named = u.best ? id_of(r, u.best) : 0, open = !u.votes || !u.best || u.weak && !(named && says_length(say(r, named)) && u.more <= 0);
        int by_name = last && open && (u.index || u.steps) ? length_after(r, y, i) : 0, top = last && open && !by_name && u.index ? top_index(r, y) : 0;
        if (by_name) { u.votes = 1; u.best = by_name; u.more = 0; u.index = 1; }
        else if (top) { u.votes = 1; u.best = top; u.more = 1; }
        else if (open && u.best && (!last || u.passed || calls_itself(r, g))) return 0;      /* better no note than a wrong one */
        if (u.votes <= 0 || !u.index && !u.passed || !u.best && (u.more <= 1 || !last || u.unknown)) return 0;
        put(&w, " COUNT("); put_limit(r, &w, u.best, u.more); put(&w, ")");
        int c = limit_node(r, u.best, u.more);
        t = with_note(r, t, W_COUNT, c);
    }
    say_so(r, out, spot_of(r, f, name), &w);
    free(w.v);
    set_param(r, g->f, i, t);
    return 1;
}

/* ---- what comes back */
struct result { int owned, null, from, other, text, e; };
static void came_from(struct reader *r, struct guess *g, int e, struct result *x, int deep)
{
    struct node n = snd(r, e);
    while (n.k == E_CAST && !null(r, e)) { e = n.a; n = snd(r, e); }
    if (null(r, e)) { x->null = 1; return; }
    if (deep > 4) { x->other = 1; return; }
    if (n.k == E_IF) { came_from(r, g, n.b, x, deep + 1); came_from(r, g, n.c, x, deep + 1); return; }
    if (n.k == E_BIN && n.s == W_ADD) { came_from(r, g, n.a, x, deep + 1); return; }
    if (n.k == E_UN && n.s == W_AND) { struct node a = snd(r, n.a); if (a.k == E_AT) came_from(r, g, a.a, x, deep + 1); else x->other = 1; return; }
    if (n.k == E_CALL) {
        int f = id_of(r, n.a), t = type_of_fn(r, f);
        if (body_of(r, f) || f != W_F_MALLOC && f != W_F_CALLOC && f != W_F_REALLOC) {
            int from = with_type(r, t, W_FROM); struct type y = ty(r, t);
            for (int i = 0; from > 0 && i < n.n && i * 2 < y.nparams; i++) if (r->kids.v[y.params + i * 2] == id_of(r, from)) { came_from(r, g, arg(r, n, i), x, deep + 1); x->null |= noted(r, t, W_OPT); return; }
            if (t && noted(r, t, W_OWNED)) { x->owned = 1; x->null |= noted(r, t, W_OPT); x->text |= noted(r, t, W_TEXT); } else x->other = 1;
            return;
        }
        x->owned = 1; x->null = 1;
        int size = arg(r, n, f == W_F_REALLOC ? 1 : 0); struct node m = snd(r, size);
        if (f == W_F_CALLOC) { x->e = size; return; }
        if (m.k == E_BIN && m.s == W_MUL) { int a = snd(r, m.a).k, b = snd(r, m.b).k; x->e = b == E_SIZET || b == E_SIZEE ? m.a : a == E_SIZET || a == E_SIZEE ? m.b : 0; }
        else if (m.k != E_SIZET && m.k != E_SIZEE) x->e = size;
        return;
    }
    if (n.k == E_MEM) {      /* list->first: something that the parameter leads to */
        struct node a = snd(r, n.a);
        while (a.k == E_MEM || a.k == E_AT) a = snd(r, a.a);
        if (a.k == E_ID && (param_of(r, g, a.s) || ints_has(&g->seen, a.s))) { came_from(r, g, n.a, x, deep + 1); return; }
    }
    if (n.k == E_AT) { came_from(r, g, n.a, x, deep + 1); return; }
    if (n.k != E_ID) { x->other = 1; return; }
    if (ints_has(&g->seen, n.s)) return;
    ints_add(&g->seen, n.s);
    if (param_of(r, g, n.s)) { if (x->from && x->from != n.s) x->other = 1; x->from = n.s; return; }
    struct ints all = {0}; int found = 0;
    walk(r, g->body, &all);
    for (size_t i = 0; i < all.n; i++) {
        struct node v = nd(r, all.v[i]); int in = v.k == S_VAR && v.s == n.s ? v.a : v.k == E_SET && v.s == W_SET && id_of(r, v.a) == n.s ? v.b : 0;
        if (!in || null(r, in)) continue;
        struct node self = snd(r, in);
        if (self.k == E_UN && self.s == W_AND && snd(r, self.a).k == E_AT && id_of(r, snd(r, self.a).a) == n.s) continue;      /* p++ */
        came_from(r, g, in, x, deep + 1); found = 1;
    }
    free(all.v);
    if (!found) x->other = 1;
}
static int guess_result(struct reader *r, struct guess *g, struct edits *out)
{
    struct fn f = r->fns.v[g->f]; struct type y = ty(r, f.t); struct result x = {0}; struct ints all = {0}; int some = 0;
    g->seen.n = 0;
    if (y.nnotes || real_kind(r, y.to) != Y_PTR) return 0;
    walk(r, g->body, &all);
    for (size_t i = 0; i < all.n; i++) { struct node n = nd(r, all.v[i]); if (n.k == S_RETURN && n.a) { g->seen.n = 0; came_from(r, g, n.a, &x, 0); some = 1; } }
    free(all.v);
    if (!some || x.other || !x.owned == !x.from) return 0;
    struct text w = {0}; int t = f.t, ch = is_char(r, to_of(r, y.to));
    if (x.owned) { put(&w, " OWNED"); t = with_note(r, t, W_OWNED, 0); }
    else { int from = leaf(r, E_ID, x.from); put(&w, " FROM("); put(&w, say(r, x.from)); put(&w, ")"); t = with_note(r, t, W_FROM, from); }
    if (x.null) { put(&w, " OPT"); t = with_note(r, t, W_OPT, 0); }
    struct limit l = x.e ? exactly(r, g, x.e, 0) : no_limit();
    if (!x.owned && !ch) for (int i = 0; i < y.nparams; i += 2) if (r->kids.v[y.params + i] == x.from) { int c = with_type(r, r->kids.v[y.params + i + 1], W_COUNT); if (c > 0) l = exactly(r, g, c, 0); }
    if (ch) { put(&w, " TEXT"); t = with_note(r, t, W_TEXT, 0); }
    else if (l.ok && (l.e || l.more > 1)) { put(&w, " COUNT("); put_limit(r, &w, l.e, l.more); put(&w, ")"); int c = limit_node(r, l.e, l.more); t = with_note(r, t, W_COUNT, c); }
    size_t at = list_of(r, f), end = at ? closing(r, at) : 0;
    say_so(r, out, end, &w);
    free(w.v);
    r->fns.v[g->f].t = t;
    return 1;
}
static void suggest(struct reader *r, struct edits *out)
{
    int more = 1;
    for (int round = 0; round < ROUNDS && (more || round < 3); round++) {
        more = 0;
        for (size_t f = 0; f < r->fns.n; f++) {
            struct fn x = r->fns.v[f];
            if (!x.body || r->t.v[x.tok].sys || x.name == W_MAIN || noted(r, x.t, W_K_UNSAFE)) continue;
            int s = body_code(r, (int)f);
            if (r->bad) { r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; continue; }
            struct guess g = {.f = (int)f, .body = s}; struct type y = ty(r, x.t);
            for (int i = 0; i < y.nparams; i += 2) more |= guess_param(r, &g, i, round > 1, out);
            more |= guess_result(r, &g, out);
            r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0;
            free(g.loops.v); free(g.seen.v);
        }
    }
}

/* crust --notes: which notes a program without them probably needs. These are guesses, from the loops around an index, from what is called and from what
 * is returned. A wrong one does no harm: crust checks it like any other. A guess counts at once, so that what calls the function can follow from it. */
struct limit { int ok, e; long long more; int weak; };      /* less than e + more; e is 0: only the number. weak: only that v[e] is used, no loop says how far it goes */
struct edit { int tok, words; };      /* words to put after a token */
LIST(edits, struct edit)
struct guess { int f, body, mem, shape, base, inner; struct ints loops, seen; };      /* mem: it is about this member of the struct number `shape`, and the last one was that of `base`. inner: about the pointers that it leads to */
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
static int shape_at(struct reader *r, int e)      /* the struct that e is, as far as its type is known; -1: none */
{
    if (r->bad) return -1;
    int t = typ(r, e);
    if (r->bad) { r->bad = 0; r->dead = 0; return -1; }
    struct type y = ty(r, real(r, t));
    return y.k == Y_STRUCT ? map_get(&r->structs, y.text) : -1;
}
static int is_number(struct reader *r, int shape, int name) { struct members m = r->shapes.v[shape]; int t = member(r, m, name); return t && real_kind(r, t) == Y_INT && !noted(r, t, W_BITS); }
static int member_for(struct reader *r, const struct guess *g, int e)      /* the member that is e: s->cap, or n after s->cap = n */
{
    struct node n = snd(r, e); int found = 0;
    if (n.k == E_MEM && is_number(r, g->shape, n.s) && same_expr(r, n.a, g->base, 0, 0)) return n.s;
    struct ints all = {0};
    walk(r, g->body, &all);
    for (size_t i = 0; i < all.n && !found; i++) {
        struct node s = nd(r, all.v[i]), to = snd(r, s.a);
        if (s.k == E_SET && s.s == W_SET && to.k == E_MEM && is_number(r, g->shape, to.s) && same_expr(r, to.a, g->base, 0, 0) && same_expr(r, strip(r, s.b), strip(r, e), 0, 0)) found = to.s;
    }
    free(all.v);
    return found;
}
static struct limit exactly(struct reader *r, const struct guess *g, int e, int deep)      /* e as something that a note can say: made of parameters, or for a member of the other members */
{
    struct node n = snd(r, e); struct num c = fold(r, e);
    if (g->mem) { int m = member_for(r, g, e); if (m) return (struct limit){1, leaf(r, E_ID, m), 0, 0}; }
    if (c.ok && !c.neg && c.v < 1000000000) return (struct limit){1, 0, (long long)c.v, 0};
    if (deep > 5) return no_limit();
    if (n.k == E_CAST && real_kind(r, n.t) == Y_INT) return exactly(r, g, n.a, deep + 1);
    if (!g->mem && n.k == E_ID && is_int_param(r, g, n.s)) return (struct limit){1, strip(r, e), 0, 0};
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
struct uses { int null, owned, text, index, steps, votes, best, weak, unknown, passed, written; long long more; };
static int zero_like(struct reader *r, int e) { struct num c = fold(r, e); struct node n = snd(r, e); return c.ok && !c.v || n.k == E_CHR && !strcmp(say(r, n.s), "'\\0'"); }
static int is_it(struct reader *r, struct guess *g, int e, int p)      /* the parameter p, or the member that it is about */
{
    struct node n = snd(r, e);
    if (g->inner) {
        if (n.k != E_AT && !(n.k == E_UN && n.s == W_MUL)) return 0;
        n = snd(r, n.a);
        while (n.k == E_POST) n = snd(r, n.a);
    }
    if (!g->mem) return n.k == E_ID && n.s == p;
    if (n.k != E_MEM || n.s != p || shape_at(r, n.a) != g->shape) return 0;
    g->base = n.a;
    return 1;
}
static int element_of(struct reader *r, struct guess *g, int e, int p)      /* *p, p[i] or *p++ */
{
    struct node n = snd(r, e);
    if (n.k == E_AT) return is_it(r, g, n.a, p);
    if (n.k != E_UN || n.s != W_MUL) return 0;
    struct node in = snd(r, n.a);
    return is_it(r, g, n.a, p) || in.k == E_POST && is_it(r, g, in.a, p);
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
static void truth(struct reader *r, struct guess *g, int e, int p, struct uses *u)      /* a condition: `while (*p)` says that a zero comes */
{
    struct node n = snd(r, e);
    if (!e) return;
    if (n.k == E_BIN && (n.s == W_LAND || n.s == W_LOR)) { truth(r, g, n.a, p, u); truth(r, g, n.b, p, u); return; }
    if (n.k == E_UN && n.s == W_NOT) { truth(r, g, n.a, p, u); return; }
    if (n.k == E_BIN && (n.s == W_NE || n.s == W_EQ) && (zero_like(r, n.b) || null(r, n.b))) e = n.a;
    if (element_of(r, g, e, p)) u->text = 1;
    if (is_it(r, g, e, p)) u->null = 1;
}
static void tested(struct reader *r, struct guess *g, int e, int p, struct uses *u)      /* p == NULL, !p, p && ... */
{
    struct node n = snd(r, e);
    if (n.k == E_UN || n.s == W_LAND || n.s == W_LOR) { if (is_it(r, g, n.a, p) || n.k == E_BIN && is_it(r, g, n.b, p)) u->null = 1; }
    else if (null(r, n.b) && is_it(r, g, n.a, p) || null(r, n.a) && is_it(r, g, n.b, p)) u->null = 1;
}
static int own_code(const struct reader *r, int f) { int k = map_get(&r->fn, f); return k >= 0 && r->fns.v[k].body && !r->t.v[r->fns.v[k].tok].sys; }
static void passed_on(struct reader *r, struct guess *g, struct node n, int p, struct uses *u)      /* a call */
{
    int f = id_of(r, n.a), t = type_of_fn(r, f), prints = flags_of(f) & FORMATF; struct type y = ty(r, t);
    for (int i = 0; i < n.n; i++) {
        int a = arg(r, n, i); struct node x = snd(r, a);
        while (x.k == E_CAST) { a = x.a; x = snd(r, a); }
        if (!is_it(r, g, a, p)) continue;
        if (i * 2 < y.nparams && noted(r, r->kids.v[y.params + i * 2 + 1], W_OWNED) || f == W_F_FREE) u->owned = 1;
        if (prints) { u->text = 1; continue; }
        if (i * 2 >= y.nparams) continue;
        int q = r->kids.v[y.params + i * 2 + 1], c = with_type(r, q, W_COUNT);
        if (g->mem && noted(r, q, W_OPT) && own_code(r, f)) u->null = 1;      /* find(t->next): the end of the list is NULL */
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
    if (n.k == E_AT && is_it(r, g, n.a, p)) { struct num c = fold(r, n.b); u->index |= !c.ok || c.v != 0; struct limit x = below(r, g, n.b, 0); vote(r, u, x); }
    if (n.k == E_SET && is_it(r, g, n.a, p)) {      /* p++ is p = &p[1] */
        struct node b = snd(r, n.b), at = b.k == E_UN && b.s == W_AND ? snd(r, b.a) : (struct node){0};
        int self = at.k == E_AT && is_it(r, g, at.a, p);
        u->steps |= self || n.s != W_SET || !g->mem && b.k == E_BIN;
        if (self) { uses_of(r, g, at.b, p, u); r->deep--; return; }
    }
    if (n.k == E_POST && is_it(r, g, n.a, p)) u->steps = 1;
    if (n.k == E_SET && element_of(r, g, n.a, p) || (n.k == E_POST || is_step(n)) && element_of(r, g, n.a, p)) u->written = 1;
    if (n.k == E_CALL) passed_on(r, g, n, p, u);
    if (n.k == E_IF) truth(r, g, n.a, p, u);
    if (n.k == E_BIN && (n.s == W_LAND || n.s == W_LOR || n.s == W_NE || n.s == W_EQ) || n.k == E_UN && n.s == W_NOT) tested(r, g, e, p, u);
    if (n.k == E_BIN && (n.s == W_NE || n.s == W_EQ) && zero_like(r, n.b) && element_of(r, g, n.a, p) && snd(r, n.b).k == E_CHR) u->text = 1;
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) uses_of(r, g, k, p, u);
    r->deep--;
}
static int gives_up(struct reader *r, struct node block)      /* { free(p); exit(1); }: whoever called this never sees p again */
{
    if (!block.n) return 0;
    struct node n = nd(r, r->kids.v[block.at + block.n - 1]), c = snd(r, n.a); int f = c.k == E_CALL ? id_of(r, c.a) : 0, i = f ? map_get(&r->fn, f) : -1;
    return n.k == S_EXPR && f && (f == W_F_EXIT || f == W_F_ABORT || i >= 0 && r->fns.v[i].stops);
}
static void uses_in(struct reader *r, struct guess *g, int s, int p, struct uses *u)
{
    if (!s) return;
    if (!deeper(r)) { r->deep--; return; }
    struct node n = nd(r, s); int loop = n.k == S_FOR || n.k == S_WHILE || n.k == S_DO;
    if (loop) { ints_add(&g->loops, s); truth(r, g, n.k == S_FOR ? n.b : n.a, p, u); }
    if (n.k == S_BLOCK) {
        int owned = u->owned;
        for (int i = 0; i < n.n; i++) uses_in(r, g, r->kids.v[n.at + i], p, u);
        if (gives_up(r, n)) u->owned = owned;
    }
    else if (n.k == S_DECL) for (int i = 0; i < n.n; i++) { struct node v = nd(r, r->kids.v[n.at + i]); uses_of(r, g, v.a, p, u); }
    else if (n.k == S_FOR) { uses_in(r, g, n.a, p, u); uses_of(r, g, n.b, p, u); uses_of(r, g, n.c, p, u); uses_in(r, g, n.d, p, u); }
    else if (n.k == S_IF || n.k == S_WHILE || n.k == S_DO || n.k == S_SWITCH) {
        if (n.k == S_IF) truth(r, g, n.a, p, u);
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
static size_t star_of(const struct reader *r, size_t i, int back) { return i > (size_t)back && r->t.v[i - (size_t)back].v == W_MUL && (back < 2 || r->t.v[i - 1].v == W_MUL) ? i - (size_t)back : 0; }      /* T **name: the star that a note about T * comes after */
static size_t closing(const struct reader *r, size_t i)      /* the token that closes the bracket at i */
{
    int n = 0;
    for (; i < r->t.n; i++) { int v = r->t.v[i].v; n += (v == W_LPAR || v == W_LBRA || v == W_LCUR) - (v == W_RPAR || v == W_RBRA || v == W_RCUR); if (!n) return i; }
    return 0;
}
static size_t list_of(const struct reader *r, int name, int from, int to)      /* the ( after the name of a function that is declared there */
{
    for (size_t i = (size_t)from; i + 1 < r->t.n && i < (size_t)to; i++) if (r->t.v[i].v == name && r->t.v[i + 1].v == W_LPAR) return i + 1;
    return 0;
}
static int ends_name(const struct reader *r, size_t i) { int v = i + 1 < r->t.n ? r->t.v[i + 1].v : 0; return v == W_COMMA || v == W_RPAR || v == W_LBRA || v == W_SEMI || v && flags_of(v) & NOTE; }
static size_t behind(const struct reader *r, size_t i, size_t end) { while (i + 1 < end && r->t.v[i + 1].v == W_LBRA) i = closing(r, i + 1); return i; }
static size_t spot_of(const struct reader *r, size_t list, int name, int back)      /* the token after which the notes of a parameter go; 0: not found */
{
    size_t end = list ? closing(r, list) : 0;
    for (size_t i = list; i < end; i++) if (r->t.v[i].v == name && ends_name(r, i)) return back ? star_of(r, i, back) : behind(r, i, end);
    return 0;
}
static size_t spot_in(const struct reader *r, int shape, int name, int back)      /* the same for a member */
{
    for (size_t k = 0; k + 1 < r->bodies.n; k += 2) {
        if (r->bodies.v[k] != shape) continue;
        size_t from = (size_t)r->bodies.v[k + 1], end = closing(r, from); int deep = 0;
        if (r->t.v[from].sys) return 0;
        for (size_t i = from + 1; i < end; i++) {
            int v = r->t.v[i].v;
            deep += (v == W_LCUR || v == W_LPAR) - (v == W_RCUR || v == W_RPAR);
            if (!deep && v == name && ends_name(r, i)) return back ? star_of(r, i, back) : behind(r, i, end);
        }
    }
    return 0;
}
static long long at_least(const struct reader *r, int e, long long more)      /* v[i] with i < n - 1: v still has n, if that is a length */
{
    int named = e ? id_of(r, e) : 0;
    return more < 0 && named && says_length(say(r, named)) ? 0 : more;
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
    for (size_t i = 0; i < out->n; i++) if (out->v[i].tok == (int)tok && out->v[i].words == w) return;
    edits_add(out, (struct edit){(int)tok, w});
}
static void renamed(const struct reader *r, struct type a, struct type b, const struct text *t, struct text *out, struct ints *nameless)      /* the notes t with the names of b for the parameters of a. nameless: which of them have no name there */
{
    for (size_t i = 0; i < t->n;) {
        struct text w = {0}; int to = 0, is = 0;
        while (i < t->n && (is_letter(t->v[i]) || w.n && is_digit(t->v[i]))) { text_add(&w, t->v[i]); i++; }
        if (!w.n) { text_add(out, t->v[i]); i++; continue; }
        text_add(&w, 0);
        for (int k = 0; k < a.nparams && k < b.nparams; k += 2) if (r->kids.v[a.params + k] && !strcmp(say(r, r->kids.v[a.params + k]), w.v)) { is = 1; to = r->kids.v[b.params + k]; if (!to) ints_add(nameless, k); }
        if (is && to) put(out, say(r, to)); else put(out, w.v);
        free(w.v);
    }
}
static size_t end_of(const struct reader *r, size_t list, int nr)      /* the last token of a parameter, by its place */
{
    size_t end = closing(r, list);
    for (size_t i = list + 1; i < end; i++) {
        if (r->t.v[i].v == W_LPAR || r->t.v[i].v == W_LBRA) i = closing(r, i);
        if (i + 1 >= end || r->t.v[i + 1].v == W_COMMA) { if (!nr) return i; nr--; i++; }
    }
    return 0;
}
static void note_at(struct reader *r, struct edits *out, int f, int name, int back, const struct text *t)      /* about a parameter, or the result: name is 0. In the header too: other files only see that */
{
    struct fn x = r->fns.v[f]; int any = 0; struct type y = ty(r, x.t);
    for (size_t i = 0; i + 4 < r->written.n; i += 5) { struct type q = ty(r, r->written.v[i + 3]); if (r->written.v[i] == x.name) any |= has_notes(r, q); }
    for (size_t i = 0; i + 4 < r->written.n; i += 5) {
        int a = r->written.v[i + 1], to = r->written.v[i + 2], body = r->written.v[i + 4]; struct type q = ty(r, r->written.v[i + 3]); struct tok k = r->t.v[a];
        if (r->written.v[i] != x.name || k.sys || (any ? !has_notes(r, q) : !body && k.file == x.file)) continue;
        struct text w = {0}; struct ints nameless = {0}; int nr = 0, fine = 1;
        while (name && nr < y.nparams && r->kids.v[y.params + nr] != name) nr += 2;
        if (q.nparams != y.nparams || name && nr >= y.nparams) { edits_add(out, (struct edit){a, W_NONE}); continue; }
        renamed(r, y, q, t, &w, &nameless);
        size_t l = list_of(r, x.name, a, to);
        for (size_t j = 0; j < nameless.n && fine; j++) {      /* f(int *, int): a note about the second needs its name there */
            int p = nameless.v[j], word = r->kids.v[y.params + p]; size_t e = l ? end_of(r, l, p / 2) : 0; struct text n = {0};
            for (int z = 0; z < q.nparams; z += 2) if (r->kids.v[q.params + z] == word) fine = 0;
            if (!e || r->t.v[e].v == W_RBRA || r->t.v[e].v == W_RPAR) fine = 0;
            if (fine) { put(&n, " "); put(&n, say(r, word)); say_so(r, out, e, &n); }
            free(n.v);
        }
        free(nameless.v);
        if (!fine) { edits_add(out, (struct edit){a, W_NONE}); free(w.v); continue; }
        int own = name ? r->kids.v[q.params + nr] : 0;
        size_t at = !l ? 0 : !name ? closing(r, l) : own ? spot_of(r, l, own, back) : back ? 0 : end_of(r, l, nr / 2);
        if (at) say_so(r, out, at, &w); else edits_add(out, (struct edit){a, W_NONE});
        free(w.v);
    }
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
        u.more = at_least(r, u.best, u.more);
        put(&w, " COUNT("); put_limit(r, &w, u.best, u.more); put(&w, ")");
        int c = limit_node(r, u.best, u.more);
        t = with_note(r, t, W_COUNT, c);
    }
    note_at(r, out, g->f, name, 0, &w);
    free(w.v);
    set_param(r, g->f, i, t);
    return 1;
}

/* ---- what comes back */
struct result { int owned, null, from, also, still, other, text, inside, e; };      /* from, also: the parameters that it may be from. still: a global, or written in the program. inside: not always the first element */
static void from_param(struct result *x, int name)
{
    if (!name || x->from == name || x->also == name) return;
    if (!x->from) x->from = name; else if (!x->also) x->also = name; else x->other = 1;
}
static int is_static(const struct reader *r, const struct guess *g, int name)      /* 1: always there. 0: it is gone when the function ends. -1: it is no variable of this function */
{
    struct ints all = {0}; int is = -1;
    walk(r, g->body, &all);
    for (size_t i = 0; i < all.n; i++) { struct node v = nd(r, all.v[i]); if (v.k == S_VAR && v.s == name) is = is != 0 && noted(r, v.t, W_STATIC); }
    free(all.v);
    return is;
}
static int global_of(const struct reader *r, const struct guess *g, int name) { return !param_of(r, g, name) && is_static(r, g, name) < 0 && map_has(&r->globals, name) ? map_get(&r->globals, name) : 0; }
static int still_there(const struct reader *r, const struct guess *g, int name) { return !param_of(r, g, name) && (is_static(r, g, name) == 1 || global_of(r, g, name)); }
static void came_from(struct reader *r, struct guess *g, int e, struct result *x, int deep);
static void part_of_it(struct reader *r, struct guess *g, int e, struct result *x, int deep)      /* a member, or an element: from where the whole thing is from */
{
    struct result y = {0};
    came_from(r, g, e, &y, deep);
    if (y.owned || y.other) { x->other = 1; return; }
    x->inside = 1;
    from_param(x, y.from); from_param(x, y.also); x->still |= y.still;
}
static void came_from(struct reader *r, struct guess *g, int e, struct result *x, int deep)
{
    struct node n = snd(r, e);
    while (n.k == E_CAST && !null(r, e)) { e = n.a; n = snd(r, e); }
    if (null(r, e)) { x->null = 1; return; }
    if (deep > 12) { x->other = 1; return; }
    if (n.k == E_IF) { came_from(r, g, n.b, x, deep + 1); came_from(r, g, n.c, x, deep + 1); return; }
    if (n.k == E_BIN && n.s == W_ADD) { x->inside = 1; came_from(r, g, n.a, x, deep + 1); return; }
    if (n.k == E_UN && n.s == W_AND) { struct node a = snd(r, n.a); if (a.k == E_AT) { x->inside = 1; came_from(r, g, a.a, x, deep + 1); } else if (a.k == E_MEM) part_of_it(r, g, a.a, x, deep + 1); else if (a.k == E_ID && still_there(r, g, a.s)) x->still = 1; else x->other = 1; return; }
    if (n.k == E_STR) { x->still = 1; return; }
    if (n.k == E_CALL) {
        int f = id_of(r, n.a), t = type_of_fn(r, f);
        if (f && f == r->fns.v[g->f].name) return;      /* itself: what the other ways out say */
        if (body_of(r, f) || f != W_F_MALLOC && f != W_F_CALLOC && f != W_F_REALLOC) {
            int from = with_type(r, t, W_FROM); struct type y = ty(r, t);
            if (from > 0) {
                struct map names = {0};
                names_only(r, from, &names);
                if (!names.p.n) x->still = 1;
                for (int i = 0; i < n.n && i * 2 < y.nparams; i++) if (map_has(&names, r->kids.v[y.params + i * 2])) came_from(r, g, arg(r, n, i), x, deep + 1);
                map_free(names);
                x->null |= noted(r, t, W_OPT);
                return;
            }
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
    if (n.k == E_MEM || n.k == E_AT) { part_of_it(r, g, n.a, x, deep + 1); return; }      /* list->first */
    if (n.k != E_ID) { x->other = 1; return; }
    if (ints_has(&g->seen, n.s)) return;
    ints_add(&g->seen, n.s);
    if (param_of(r, g, n.s)) { from_param(x, n.s); return; }
    if (still_there(r, g, n.s)) {
        int t = global_of(r, g, n.s); struct type y = ty(r, t);
        if (t && !deep && y.k == Y_ARR) x->e = y.size;
        x->still = 1;
        return;
    }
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
    if (x.from) for (int i = 0; i < y.nparams; i += 2) if (r->kids.v[y.params + i] == x.from && noted(r, r->kids.v[y.params + i + 1], W_OWNED)) { x.owned = 1; x.from = 0; x.null |= noted(r, r->kids.v[y.params + i + 1], W_OPT); break; }
    if (x.owned && x.from && !x.also && !x.still && !x.other) for (int i = 0; i < y.nparams; i += 2) {      /* insert(tree, k): a new one, or what was given. So that has to be owned too */
        int t = r->kids.v[y.params + i + 1]; struct text w = {0};
        if (r->kids.v[y.params + i] != x.from || !same(r, t, y.to) || ty(r, to_of(r, t)).fixed || noted(r, t, W_FROM) || noted(r, t, W_GUARDED)) continue;
        put(&w, " OWNED"); note_at(r, out, g->f, x.from, 0, &w); free(w.v);
        t = with_note(r, t, W_OWNED, 0); set_param(r, g->f, i, t);
        f = r->fns.v[g->f]; y = ty(r, f.t); x.from = 0; x.null |= noted(r, t, W_OPT);
        break;
    }
    if (x.null && !x.owned && !x.from) x.still = 1;      /* only ever NULL */
    if (!some || x.other || !x.owned == !(x.from || x.still) || x.owned && x.also) return 0;
    struct text w = {0}; int t = f.t, ch = is_char(r, to_of(r, y.to));
    if (x.owned) { put(&w, " OWNED"); t = with_note(r, t, W_OWNED, 0); }
    else {
        int from = x.from ? leaf(r, E_ID, x.from) : leaf(r, E_NUM, W_ZERO);
        put(&w, " FROM("); if (x.from) put(&w, say(r, x.from)); else put(&w, "0");
        if (x.also) { int b = leaf(r, E_ID, x.also); from = pairs_of(r, E_COMMA, W_COMMA, from, b); put(&w, ", "); put(&w, say(r, x.also)); }
        put(&w, ")"); t = with_note(r, t, W_FROM, from);
    }
    if (x.null) { put(&w, " OPT"); t = with_note(r, t, W_OPT, 0); }
    struct limit l = x.e ? exactly(r, g, x.e, 0) : no_limit();
    if (!x.owned && !ch && !x.also && !x.still && !x.inside) for (int i = 0; i < y.nparams; i += 2) if (r->kids.v[y.params + i] == x.from) { int c = with_type(r, r->kids.v[y.params + i + 1], W_COUNT); if (c > 0) l = exactly(r, g, c, 0); }
    if (ch) { put(&w, " TEXT"); t = with_note(r, t, W_TEXT, 0); }
    else if (l.ok && (l.e || l.more > 1)) { put(&w, " COUNT("); put_limit(r, &w, l.e, l.more); put(&w, ")"); int c = limit_node(r, l.e, l.more); t = with_note(r, t, W_COUNT, c); }
    note_at(r, out, g->f, 0, 0, &w);
    free(w.v);
    r->fns.v[g->f].t = t;
    return 1;
}
/* ---- who owns: a parameter that is freed or kept, and the members of structs */
static void keeps(struct reader *r, const struct guess *g, int p, struct uses *u)      /* the parameter p goes into a member that owns */
{
    struct ints all = {0};
    walk(r, g->body, &all);
    for (size_t i = 0; i < all.n; i++) {
        struct node n = nd(r, all.v[i]), to = snd(r, n.a);
        if (n.k != E_SET || n.s != W_SET || to.k != E_MEM || id_of(r, n.b) != p) continue;
        int k = shape_at(r, to.a);
        if (k < 0) continue;
        struct members m = r->shapes.v[k]; int t = member(r, m, to.s);
        if (t && noted(r, t, W_OWNED)) { u->owned = 1; u->null |= noted(r, t, W_OPT); }
    }
    free(all.v);
}
struct index { struct map nulls, uses; int fns; };      /* made once. nulls: f(NULL): which parameter of which function. uses: which function uses which member */
enum { MOST = 32 };
static struct index index_of(struct reader *r)
{
    struct index x = {.fns = (int)r->fns.n};
    for (int k = 0; k < x.fns; k++) {
        struct ints all = {0}; struct fn f = r->fns.v[k];
        if (!f.body || r->t.v[f.tok].sys) continue;
        int s = body_code(r, k);
        if (r->bad) { r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; continue; }
        walk(r, s, &all);
        for (size_t j = 0; j < all.n; j++) {
            struct node n = nd(r, all.v[j]); int g = n.k == E_CALL ? id_of(r, n.a) : 0;
            if (n.k == E_MEM) map_set(&x.uses, n.s * x.fns + k, 1);
            for (int i = 0; g && i < n.n && i < MOST; i++) if (null(r, arg(r, n, i))) map_set(&x.nulls, g * MOST + i, 1);
        }
        free(all.v);
    }
    return x;
}
static int guess_owner(struct reader *r, struct guess *g, int i, const struct index *x, struct edits *out)
{
    struct type y = ty(r, r->fns.v[g->f].t); int name = r->kids.v[y.params + i], t = r->kids.v[y.params + i + 1], some = 0;
    if (!name || real_kind(r, t) != Y_PTR || real_kind(r, to_of(r, t)) == Y_FN) return 0;
    struct uses u = {0}; struct text w = {0};
    uses_in(r, g, g->body, name, &u);
    keeps(r, g, name, &u);
    if (!u.null && !noted(r, t, W_OPT)) u.null = i / 2 < MOST && map_has(&x->nulls, r->fns.v[g->f].name * MOST + i / 2);
    if (!noted(r, t, W_OWNED) && !noted(r, t, W_GUARDED) && u.owned) { put(&w, " OWNED"); t = with_note(r, t, W_OWNED, 0); some = 1; }
    if (!noted(r, t, W_OPT) && u.null) { put(&w, " OPT"); t = with_note(r, t, W_OPT, 0); some = 1; }
    if (some) { note_at(r, out, g->f, name, 0, &w); set_param(r, g->f, i, t); }
    free(w.v);
    return some;
}
static void add_uses(struct reader *r, struct uses *a, struct uses b)
{
    a->null |= b.null; a->owned |= b.owned; a->text |= b.text; a->index |= b.index; a->steps |= b.steps; a->unknown |= b.unknown; a->passed |= b.passed; a->written |= b.written;
    if (b.votes > 0) vote(r, a, (struct limit){1, b.best, b.more, b.weak});
}
static int look_at(struct reader *r, int f, struct guess *g)      /* gets ready to look at the function number f: its names are known */
{
    struct fn x = r->fns.v[f];
    if (!x.body || r->t.v[x.tok].sys || noted(r, x.t, W_K_UNSAFE)) return 0;
    int s = body_code(r, f);
    if (r->bad) { r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; return 0; }
    struct ints all = {0}; struct type y = ty(r, r->fns.v[f].t);
    *g = (struct guess){.f = f, .body = s};
    scope_clear(r);
    for (int i = 0; i < y.nparams; i += 2) scope_add(r, r->kids.v[y.params + i], r->kids.v[y.params + i + 1]);
    walk(r, s, &all);
    for (size_t i = 0; i < all.n; i++) { struct node n = nd(r, all.v[i]); if (n.k == S_VAR) scope_add(r, n.s, n.t); }
    free(all.v);
    return 1;
}
static void looked(struct reader *r, struct guess g) { scope_clear(r); r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; free(g.loops.v); free(g.seen.v); }
static void put_in_member(struct reader *r, struct guess *g, int name, struct uses *u, struct uses *made)      /* s->v = malloc(n * sizeof *s->v) */
{
    struct ints all = {0};
    walk(r, g->body, &all);
    for (size_t i = 0; i < all.n; i++) {
        struct node n = nd(r, all.v[i]);
        if (n.k != E_SET || n.s != W_SET || !is_it(r, g, n.a, name)) continue;
        if (null(r, n.b)) { u->null = 1; continue; }
        struct result x = {0};
        g->seen.n = 0;
        came_from(r, g, n.b, &x, 0);
        if (x.owned && !x.from) { u->owned = 1; if (x.e) { struct limit l = exactly(r, g, x.e, 0); vote(r, made, l); } }
    }
    free(all.v);
}
static int by_length(struct reader *r, struct members m, int before)      /* struct { int *v; int n; } */
{
    int found = 0;
    for (int i = 0; i < m.n; i += 2) {
        int name = r->kids.v[m.at + i], t = r->kids.v[m.at + i + 1];
        if (real_kind(r, t) != Y_INT || noted(r, t, W_BITS)) continue;
        if (stands(say(r, name), strlen(say(r, name)), 0, "cap")) return name;
        if (says_length(say(r, name)) && (!found || i > before)) found = name;
    }
    return found;
}
static int guess_member(struct reader *r, int shape, int i, int last, const struct index *x, struct edits *out)
{
    struct members m = r->shapes.v[shape]; int name = r->kids.v[m.at + i], t = r->kids.v[m.at + i + 1], some = 0;
    if (!name || real_kind(r, t) != Y_PTR || noted(r, t, W_OWNED) && noted(r, t, W_COUNT) || noted(r, t, W_GUARDED)) return 0;
    int k = real_kind(r, to_of(r, t));
    size_t at = spot_in(r, shape, name, 0);
    if (k == Y_FN || k == Y_NONE || !at) return 0;
    struct uses u = {0}, made = {0}; struct text w = {0};
    for (size_t f = 0; f < r->fns.n; f++) {
        struct guess g = {0}; struct uses here = {0};
        if (!map_has(&x->uses, name * x->fns + (int)f) || !look_at(r, (int)f, &g)) continue;
        g.mem = name; g.shape = shape;
        uses_in(r, &g, g.body, name, &here);
        add_uses(r, &u, here);
        put_in_member(r, &g, name, &u, &made);
        looked(r, g);
    }
    if (u.owned && !noted(r, t, W_OWNED)) { put(&w, " OWNED"); t = with_note(r, t, W_OWNED, 0); some = 1; }
    if ((u.null || noted(r, t, W_OWNED)) && !noted(r, t, W_OPT)) { put(&w, " OPT"); t = with_note(r, t, W_OPT, 0); some = 1; }
    if (last && k != Y_VOID && !noted(r, t, W_COUNT) && !noted(r, t, W_TEXT)) {
        if (is_char(r, to_of(r, t)) && u.text) { if (ty(r, to_of(r, t)).fixed) { put(&w, " TEXT"); t = with_note(r, t, W_TEXT, 0); some = 1; } }
        else {
            struct uses b = made.votes > 0 && (made.best || made.more > 1) ? made : u; int length = u.index || u.steps ? by_length(r, m, i) : 0;
            if (b.votes <= 0 || !b.best && (b.unknown || b.more <= 1) || b.weak) { b.best = length; if (length) b.best = leaf(r, E_ID, length); b.more = 0; b.votes = length != 0; }
            if (b.votes > 0) {
                b.more = at_least(r, b.best, b.more);
                put(&w, " COUNT("); put_limit(r, &w, b.best, b.more); put(&w, ")"); some = 1;
                int c = limit_node(r, b.best, b.more);
                t = with_note(r, t, W_COUNT, c);
            }
        }
    }
    if (some) { say_so(r, out, at, &w); r->kids.v[m.at + i + 1] = t; }
    free(w.v);
    return some;
}
/* struct node **v, or *v[4]: what the pointers in it are. The type is not changed here: that is for the next time the file is read */
static int stars(struct reader *r, int t)      /* how far before the name the inner star is; 0: it is no list of pointers without notes */
{
    struct type y = ty(r, t);
    if (y.k != Y_PTR && y.k != Y_ARR || real_kind(r, y.to) != Y_PTR || ty(r, y.to).k != Y_PTR || ty(r, y.to).nnotes) return 0;
    int k = real_kind(r, to_of(r, y.to));
    return k == Y_PTR || k == Y_FN || k == Y_NONE ? 0 : y.k == Y_PTR ? 2 : 1;
}
static void put_inner(struct reader *r, struct text *w, int t, struct uses u, struct uses made)
{
    if (u.index || u.steps || u.unknown && !u.text) {      /* rows: as long as one number, or nobody knows */
        struct uses b = made.votes > 0 && (made.best || made.more > 1) ? made : u;
        long long more = at_least(r, b.best, b.more);
        if (b.votes <= 0 || b.weak || b.best && (nd(r, b.best).k != E_ID || more) || !b.best && (more <= 1 || made.votes <= 0)) return;      /* v[i][1] says too little */
        put(w, u.owned ? "OWNED OPT " : u.null ? "OPT " : ""); put(w, "COUNT("); put_limit(r, w, b.best, more); put(w, ") ");
        return;
    }
    int in = to_of(r, ty(r, t).to), text = u.text && is_char(r, in) && ty(r, in).fixed;
    put(w, u.owned ? "OWNED OPT " : u.null ? "OPT " : ""); put(w, text ? "TEXT " : "");      /* right after the star */
}
static void inner_uses(struct reader *r, struct guess *g, int name, struct uses *u, struct uses *made)
{
    struct uses here = {0};
    g->inner = 1;
    uses_in(r, g, g->body, name, &here);
    add_uses(r, u, here);
    put_in_member(r, g, name, u, made);
    u->index |= made->votes > 0;
    g->inner = 0;
}
static void guess_inner(struct reader *r, const struct index *x, struct edits *out)
{
    for (size_t f = 0; f < r->fns.n; f++) {
        struct guess g = {0};
        if (r->fns.v[f].name == W_MAIN || !look_at(r, (int)f, &g)) continue;
        struct type y = ty(r, r->fns.v[f].t);
        for (int i = 0; i < y.nparams; i += 2) {
            int name = r->kids.v[y.params + i], t = r->kids.v[y.params + i + 1], back = stars(r, t); struct uses u = {0}, made = {0}; struct text w = {0};
            if (name && back == 2) { inner_uses(r, &g, name, &u, &made); put_inner(r, &w, t, u, made); note_at(r, out, (int)f, name, back, &w); }
            free(w.v);
        }
        looked(r, g);
    }
    for (size_t k = 0; k + 1 < r->bodies.n; k += 2) {
        int shape = r->bodies.v[k]; struct members m = r->shapes.v[shape];
        for (int i = 0; i < m.n; i += 2) {
            int name = r->kids.v[m.at + i], t = r->kids.v[m.at + i + 1], back = stars(r, t); struct uses u = {0}, made = {0}; struct text w = {0};
            size_t at = back ? spot_in(r, shape, name, back) : 0;
            for (size_t f = 0; at && f < r->fns.n; f++) {
                struct guess g = {0};
                if (!map_has(&x->uses, name * x->fns + (int)f) || !look_at(r, (int)f, &g)) continue;
                g.mem = name; g.shape = shape;
                inner_uses(r, &g, name, &u, &made);
                looked(r, g);
            }
            if (at) { put_inner(r, &w, t, u, made); say_so(r, out, at, &w); }
            free(w.v);
        }
    }
}
/* ---- free(v[i]): the list still has it, so that has to be free(TAKE(v[i])) */
static int plain_place(const struct reader *r, size_t a, size_t b)      /* the tokens are s->v[i].w or *p, and it can be read twice */
{
    size_t i = r->t.v[a].v == W_MUL ? a + 1 : a; int in = 0;
    if (r->t.v[i].k != T_ID || i + 1 >= b) return i > a && r->t.v[i].k == T_ID;
    for (; i < b; i++) {
        int v = r->t.v[i].v;
        if (v == W_LBRA) in++; else if (v == W_RBRA) in--;
        else if (v == W_LPAR || flags_of(v) & SETS || v == W_INC || v == W_DEC || v == W_COMMA || !in && r->t.v[i].k != T_ID && v != W_DOT && v != W_ARROW) return 0;
    }
    return !in;
}
static int takes_it(struct reader *r, int f, int nr)      /* the function f frees or keeps its argument nr */
{
    if (f == W_F_FREE) return nr == 0;
    int own = map_get(&r->fn, f); struct type y = {0};
    if (own < 0) return 0;
    y = ty(r, r->fns.v[own].t);
    return nr * 2 < y.nparams && real_kind(r, r->kids.v[y.params + nr * 2 + 1]) == Y_PTR && noted(r, r->kids.v[y.params + nr * 2 + 1], W_OWNED);
}
static int left_so(struct reader *r, size_t call, size_t a, size_t b, size_t end)      /* s->v is freed, and nobody frees s or puts something else in s->v after that */
{
    int base = r->t.v[a].v, many = 0; size_t back = 0;
    while (r->t.v[call - 1].v == W_SET && back < b - a && call > b - a + 1 && r->t.v[call - 1 - (b - a) + back].v == r->t.v[a + back].v) back++;
    if (back == b - a) return 0;      /* t->left = drop(t->left) */
    for (size_t i = a; i < b; i++) many |= r->t.v[i].v == W_LBRA;
    if (many || base == W_MUL) return 1;
    if (scope_get(r, base) && r->t.v[a + 1].v == W_DOT) return 0;
    for (size_t i = b; i + 3 < end; i++) {
        if (r->t.v[i].k == T_ID && r->t.v[i + 1].v == W_LPAR && r->t.v[i + 2].v == base && r->t.v[i + 3].v == W_RPAR && takes_it(r, r->t.v[i].v, 0)) return 0;
        if (r->t.v[i].v == W_MUL && r->t.v[i + 1].v == base && r->t.v[i + 2].v == W_SET) return 0;
        size_t n = 0;
        while (n < b - a && i + n < end && r->t.v[i + n].v == r->t.v[a + n].v) n++;
        if (n == b - a && i + n < end && r->t.v[i + n].v == W_SET) return 0;
    }
    return 1;
}
static void guess_takes(struct reader *r, struct edits *out)
{
    int open = intern(r, "TAKE("), close = intern(r, ")");
    for (size_t f = 0; f < r->fns.n; f++) {
        struct guess g = {0};
        if (!look_at(r, (int)f, &g)) continue;
        size_t from = (size_t)r->fns.v[f].brace, end = closing(r, from);
        for (size_t i = from; i + 2 < end; i++) {
            int name = r->t.v[i].v, nr = 0;
            if (r->t.v[i].k != T_ID || r->t.v[i + 1].v != W_LPAR || r->t.v[i].sys) continue;
            size_t last = closing(r, i + 1);
            for (size_t a = i + 2, b = a; a < last; a = b + 1, b = a, nr++) {
                while (b < last && r->t.v[b].v != W_COMMA) { int v = r->t.v[b].v; b = v == W_LPAR || v == W_LBRA || v == W_LCUR ? closing(r, b) + 1 : b + 1; }
                if (b <= a || !takes_it(r, name, nr) || !plain_place(r, a, b) || !left_so(r, i, a, b, end)) continue;
                edits_add(out, (struct edit){(int)a - 1, open}); edits_add(out, (struct edit){(int)b - 1, close});
            }
        }
        looked(r, g);
    }
}
static void suggest(struct reader *r, struct edits *out)
{
    int more = 1; struct index x = index_of(r);
    for (int round = 0; round < ROUNDS && (more || round < 3); round++) {
        more = 0;
        for (size_t f = 0; f < r->fns.n; f++) {
            struct guess g = {0};
            if (r->fns.v[f].name == W_MAIN || !look_at(r, (int)f, &g)) continue;
            struct type y = ty(r, r->fns.v[f].t);
            for (int i = 0; i < y.nparams; i += 2) { more |= guess_param(r, &g, i, round > 1, out); more |= guess_owner(r, &g, i, &x, out); }
            more |= guess_result(r, &g, out);
            looked(r, g);
        }
        for (size_t k = 0; k + 1 < r->bodies.n; k += 2) {
            int shape = r->bodies.v[k]; struct members m = r->shapes.v[shape];
            for (int i = 0; i < m.n; i += 2) more |= guess_member(r, shape, i, round > 0, &x, out);
        }
    }
    guess_inner(r, &x, out);
    guess_takes(r, out);
    map_free(x.nulls); map_free(x.uses);
}

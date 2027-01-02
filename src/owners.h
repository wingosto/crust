/* Who may still use what: the rules of ownership and borrowing. One function at a time, statement by statement.
 * Places have names: x, x.m, x-> and x->.m. '^p' stands for the memory that the parameter p points into, '~p' for all that the
 * pointers in there lead to (never back into it: nothing may point into itself), '@' for all that globals own,
 * '!s->.m' for all that is GUARDED by the mutex s->m, '0' for null. */

/* ---- messages and names of places */
static int line_of(struct reader *r, const char *a TEXT, int x, const char *b TEXT, int y, const char *c TEXT)      /* a x b y c as one word; 0: nothing */
{
    struct text t = {0};
    put(&t, a); put(&t, say(r, x)); put(&t, b); put(&t, say(r, y)); put(&t, c);
    int id = name_of(&r->names, &t);
    free(t.v);
    return id;
}
static void oops(struct reader *r, int why)
{
    if (r->bad) return;
    struct node w = nd(r, r->o.w);
    at_line(r, w.file, w.line); put(&r->msg, word(&r->names, why)); stop(r);
}
static void oops_text(struct reader *r, const char *why TEXT) { if (r->bad) return; int id = intern(r, why); oops(r, id); }
static void oops3(struct reader *r, const char *a TEXT, int x, const char *b TEXT, int y, const char *c TEXT) { if (r->bad) return; int id = line_of(r, a, x, b, y, c); oops(r, id); }
static int begins(const struct reader *r, int q, int p, const char *end TEXT)      /* the name q starts with the name p and end */
{
    const char *a = say(r, q), *b = say(r, p); size_t n = strlen(b), m = strlen(end), len = strlen(a);
    if (len < n + m) return 0;
    for (size_t i = 0; i < n; i++) if (a[i] != b[i]) return 0;
    for (size_t i = 0; i < m; i++) if (a[n + i] != end[i]) return 0;
    return 1;
}
static int first_char(const struct reader *r, int p) { return say(r, p)[0]; }
static int ends_arrow(const struct reader *r, int p) { const char *s = say(r, p); size_t n = strlen(s); return n > 1 && s[n - 2] == '-' && s[n - 1] == '>'; }
static size_t arrow(const char *s TEXT, size_t i) { size_t n = strlen(s); while (i < n && !(s[i] == '-' && i + 1 < n && s[i + 1] == '>')) i++; return i; }      /* where the next -> is, or the end */
static int part_of(struct reader *r, int p, size_t from, size_t to) { struct text t = {0}; const char *s = say(r, p); size_t n = strlen(s); for (size_t i = from; i < to && i < n; i++) text_add(&t, s[i]); int id = name_of(&r->names, &t); free(t.v); return id; }
static int root_of(struct reader *r, int p)      /* the variable */
{
    const char *s = say(r, p); size_t i = 0, n = strlen(s), a = arrow(s, 0);
    while (i < n && i < a && s[i] != '.') i++;
    return part_of(r, p, 0, i);
}
static int base_of(struct reader *r, int p) { const char *s = say(r, p); size_t i = 0, n = strlen(s); while (i < n && (s[i] == '^' || s[i] == '~')) i++; return i ? part_of(r, p, i, n) : p; }
static int shown(struct reader *r, int p)      /* as in C: p->m and not p->.m */
{
    struct text t = {0}; const char *s = say(r, p);
    for (size_t i = 0, n = strlen(s); i < n; i++) { text_add(&t, s[i]); if (s[i] == '-' && i + 2 < n && s[i + 1] == '>' && s[i + 2] == '.') { text_add(&t, '>'); i += 2; } }
    int id = name_of(&r->names, &t);
    free(t.v);
    return id;
}

/* ---- sets of names, sorted by text */
static void sort_names(struct reader *r, size_t from)      /* the end of tmp, each name once */
{
    size_t n = from;
    for (size_t i = from; i < r->tmp.n; i++) {
        int x = r->tmp.v[i], same = 0; size_t j = n;
        while (j > from) { int c = strcmp(say(r, r->tmp.v[j - 1]), say(r, x)); if (c <= 0) { same = !c; break; } j--; }
        if (same) continue;
        for (size_t k = n; k > j; k--) r->tmp.v[k] = r->tmp.v[k - 1];
        r->tmp.v[j] = x; n++;
    }
    r->tmp.n = n;
}
static int set_keep(struct reader *r, size_t from)      /* the names at the end of tmp as a set */
{
    sort_names(r, from);
    int n = (int)(r->tmp.n - from);
    if (!n) return 0;
    for (size_t i = 0; i < r->o.sets.n; i++) {
        struct members s = r->o.sets.v[i]; int k = 0;
        if (s.n != n) continue;
        while (k < n && r->o.pool.v[s.at + k] == r->tmp.v[from + (size_t)k]) k++;
        if (k == n) { r->tmp.n = from; return (int)i + 1; }
    }
    struct members s = {(int)r->o.pool.n, n};
    for (size_t i = from; i < r->tmp.n; i++) ints_add(&r->o.pool, r->tmp.v[i]);
    r->tmp.n = from;
    return shapes_add(&r->o.sets, s) + 1;
}
static int set_size(const struct reader *r, int s) { return s > 0 ? r->o.sets.v[s - 1].n : 0; }
static int set_at(const struct reader *r, int s, int i) { return r->o.pool.v[r->o.sets.v[s - 1].at + i]; }
static int set_has(const struct reader *r, int s, int x) { for (int i = 0; i < set_size(r, s); i++) if (set_at(r, s, i) == x) return 1; return 0; }
static void set_push(struct reader *r, int s) { for (int i = 0; i < set_size(r, s); i++) { int x = set_at(r, s, i); ints_add(&r->tmp, x); } }
static int set_one(struct reader *r, int x) { size_t from = r->tmp.n; ints_add(&r->tmp, x); return set_keep(r, from); }
static int set_or(struct reader *r, int a, int b)
{
    size_t from = r->tmp.n;
    if (a == b || !b) return a;
    if (!a) return b;
    set_push(r, a); set_push(r, b);
    return set_keep(r, from);
}
static int set_add(struct reader *r, int s, int x) { if (set_has(r, s, x)) return s; size_t from = r->tmp.n; set_push(r, s); ints_add(&r->tmp, x); return set_keep(r, from); }
static int set_minus(struct reader *r, int a, int b)
{
    size_t from = r->tmp.n;
    if (!a || !b) return a;
    for (int i = 0; i < set_size(r, a); i++) { int x = set_at(r, a, i); if (!set_has(r, b, x)) ints_add(&r->tmp, x); }
    return set_keep(r, from);
}
static int set_less(struct reader *r, int s, int x) { if (!set_has(r, s, x)) return s; int one = set_one(r, x); return set_minus(r, s, one); }
static int real_part(struct reader *r, int s) { return set_less(r, s, W_ZERO); }      /* without null */
static int meet(const struct reader *r, int a, int b) { for (int i = 0; i < set_size(r, a); i++) if (set_has(r, b, set_at(r, a, i))) return 1; return 0; }

/* ---- states */
static struct map map_copy(const struct map *m)
{
    struct map to = {0};
    for (size_t i = 0; i < m->p.n; i++) if (m->p.v[i].k >= 0) map_set(&to, m->p.v[i].k, m->p.v[i].v);
    return to;
}
static struct state state_copy(const struct state *s) { struct map a = map_copy(&s->gone), b = map_copy(&s->into); return (struct state){.gone = a, .into = b, .dead = s->dead}; }
static void state_free(struct state s) { map_free(s.gone); map_free(s.into); }
static struct state state_take(struct state *s) { struct state x = {.gone = TAKE(s->gone), .into = TAKE(s->into), .dead = s->dead}; s->dead = 0; return x; }
static void state_put(struct state *s, struct state x) { struct state old = state_take(s); state_free(old); *s = x; }
static void state_clear(struct state *s) { struct state none = {0}; state_put(s, none); }
static void state_join(struct reader *r, struct state *a, struct state b)      /* what may be in either */
{
    if (b.dead) { state_free(b); return; }
    if (a->dead) { state_put(a, b); return; }
    for (size_t i = 0; i < b.gone.p.n; i++) if (b.gone.p.v[i].k >= 0) map_set(&a->gone, b.gone.p.v[i].k, b.gone.p.v[i].v);
    for (size_t i = 0; i < b.into.p.n; i++) if (b.into.p.v[i].k >= 0) { int k = b.into.p.v[i].k, old = map_get(&a->into, k), s = set_or(r, old < 0 ? 0 : old, b.into.p.v[i].v); map_set(&a->into, k, s); }
    state_free(b);
}
static size_t alive(const struct map *m) { size_t n = 0; for (size_t i = 0; i < m->p.n; i++) n += m->p.v[i].k >= 0; return n; }
static int state_same(const struct state *a, const struct state *b)
{
    if (a->dead || b->dead || alive(&a->gone) != alive(&b->gone)) return 0;
    for (size_t i = 0; i < a->gone.p.n; i++) if (a->gone.p.v[i].k >= 0 && !map_has(&b->gone, a->gone.p.v[i].k)) return 0;
    for (size_t i = 0; i < a->into.p.n; i++) if (a->into.p.v[i].k >= 0 && a->into.p.v[i].v && map_get(&b->into, a->into.p.v[i].k) != a->into.p.v[i].v) return 0;
    for (size_t i = 0; i < b->into.p.n; i++) if (b->into.p.v[i].k >= 0 && b->into.p.v[i].v && map_get(&a->into, b->into.p.v[i].k) != b->into.p.v[i].v) return 0;
    return 1;
}
static void states_cut(struct states *l, size_t n) { while (l->n > n) { l->n--; struct state x = TAKE(l->v[l->n]); state_free(x); } }
static void jumps_cut(struct jumps *l, size_t n) { while (l->n > n) { l->n--; struct jump x = TAKE(l->v[l->n]); state_free(x.st); free(x.vis.v); } }
static int into_of(const struct map *into, int v) { int s = map_get(into, v); return s < 0 ? 0 : s; }

/* ---- variables */
static int is_ptr_type(struct reader *r, int t) { return real_kind(r, t) == Y_PTR; }
static int target(struct reader *r, int t) { int q = real(r, t); return real(r, ty(r, q).to); }      /* what a pointer of this type points to */
static int var_type(const struct reader *r, int v) { int t = map_get(&r->o.types, v); return t < 0 ? 0 : t; }
static int glob(const struct reader *r, int v) { return map_has(&r->o.fixed, v) || !map_has(&r->o.types, v); }
static int owns(const struct reader *r, int v) { return map_has(&r->o.own, v); }
static int is_var(struct reader *r, int v)
{
    int t = var_type(r, v);
    if (!t) return 0;
    if (owns(r, v)) return 1;
    int k = real_kind(r, t);
    return k == Y_STRUCT || k == Y_ARR || k == Y_UNION || k == Y_INT || k == Y_FUNC;
}
static int all_globals(struct reader *r) { int x = intern(r, "@"); return set_one(r, x); }
static int shared(struct reader *r, int v)
{
    int t = var_type(r, v);
    if (!t) { int g = map_get(&r->globals, v); t = g < 0 ? 0 : g; }
    if (!t) t = scope_get(r, v);
    return t && holds(r, t, H_MINE) ? all_globals(r) : 0;
}
static int place(struct reader *r, int e)      /* its name; 0: it has none */
{
    struct node n = snd(r, e); int b = 0;
    if (n.k == E_ID) return n.s;
    if (n.k == E_UN && n.s == W_MUL || n.k == E_AT && is_zero(r, n.b)) { b = place(r, n.a); return b ? line_of(r, "", b, "->", 0, "") : 0; }
    if (n.k == E_MEM) { b = place(r, n.a); return b ? line_of(r, "", b, ".", n.s, "") : 0; }
    return 0;
}
static int touches(struct reader *r, int e)      /* the function that is called may reach a global that owns */
{
    int n = direct(r, e);
    if (n == W_N_TAKE) return 0;
    int f = n ? map_get(&r->fn, n) : -1;
    if (n == W_F_QSORT && !body_of(r, n)) { struct node g = snd(r, arg(r, nd(r, e), 3)); if (g.k == E_UN) g = snd(r, g.a); return map_has(&r->o.touch, g.s); }      /* what the comparison reaches */
    if (n == W_F_MEMCHR && !body_of(r, n)) return 0;
    if (n && (map_has(&r->lib, n) || map_has(&r->known, n) || flags_of(n) & FORMATF) && !(f >= 0 && r->fns.v[f].body && !r->t.v[r->fns.v[f].brace].sys)) return 0;
    if (f < 0) { int me = r->fns.v[r->o.fn].name; map_set(&r->o.loose, me, 1); return alive(&r->o.touch) > 0; }      /* through a pointer: any of them */
    return map_has(&r->o.touch, n);
}
static int has_zero(const struct reader *r, int e) { struct ints all = {0}; int yes = 0; walk(r, e, &all); for (size_t i = 0; i < all.n; i++) { struct node n = nd(r, all.v[i]); yes |= n.k == E_NUM && n.s == W_ZERO; } free(all.v); return yes; }
static int ids_in(struct reader *r, int e)      /* the variables in it, as a set */
{
    struct ints all = {0}; size_t from = r->tmp.n;
    walk(r, e, &all);
    for (size_t i = 0; i < all.n; i++) { struct node n = nd(r, all.v[i]); if (n.k == E_ID) ints_add(&r->tmp, n.s); }
    free(all.v);
    return set_keep(r, from);
}
static int note_of(struct reader *r, int e, int note) { int t = typ(r, e); return !r->bad && noted(r, t, note); }      /* the type of e has this note */
static int own_memory(struct reader *r, int e)      /* memory of its own, that the struct only points to: a member with STAYS or FROM. Its place, or 0 */
{
    if (nd(r, e).k != E_MEM) return 0;
    int t = typ(r, e);
    return !r->bad && is_ptr_type(r, t) && (noted(r, t, W_STAYS) || noted(r, t, W_FROM)) ? place(r, e) : 0;
}

/* ---- what a pointer needs to stay valid. into: what the variables point into. */
static int gate(struct reader *r, int e)      /* what is GUARDED: a set with one name, or 0 */
{
    struct node n = nd(r, e); int t = 0, b = 0, g = -1;
    if (!r->threaded || r->bad) return 0;
    if (n.k == E_ID) {
        if (!glob(r, n.s) || scope_get(r, n.s)) return 0;
        t = map_get(&r->globals, n.s);
        if (t < 0) return 0;
    } else if (n.k == E_MEM) {
        int q = typ(r, n.a); struct members m = members(r, q);
        if (r->bad) return 0;
        t = member(r, m, n.s);
        if (!t) { no_name(r, "no member ", n.s); return 0; }
    } else return 0;
    while ((g = with_type(r, t, W_GUARDED)) < 0) { if (ty(r, t).k != Y_NAMED) return 0; t = map_get(&r->typedefs, ty(r, t).text); if (t < 0) return 0; }
    if (n.k == E_MEM) {
        b = place(r, n.a);
        if (!b) { oops3(r, "", n.s, " is GUARDED: use it through a pointer variable that stays the same, as in  struct shared *s = j->s;", 0, ""); return 0; }
    }
    int x = line_of(r, "!", b, b ? "." : "", snd(r, g).s, "");
    return set_one(r, x);
}
static int roots(struct reader *r, int e, const struct map *into);
static int inside(struct reader *r, int e, const struct map *into);
static int led(struct reader *r, int q, const struct map *into)      /* what the pointers in this memory lead to */
{
    size_t from = r->tmp.n;
    for (int i = 0; i < set_size(r, q); i++) {
        int x = set_at(r, q, i); const char *s = say(r, x); size_t n = strlen(s), k = 0;
        if (map_has(&r->o.types, x)) { int in = into_of(into, x); set_push(r, in); continue; }
        while (k < n && s[k] != '.') k++;
        if (s[0] == '^' && k == n && arrow(s, 0) == n) { int bare_x = part_of(r, x, 1, n); x = line_of(r, "~", bare_x, "", 0, ""); }
        ints_add(&r->tmp, x);
    }
    int all = set_keep(r, from);
    return real_part(r, all);
}
static int held(struct reader *r, int e, const struct map *into)      /* what the pointers inside the value e need. Not the place it is read from, unless they can point into that */
{
    if (r->bad) return 0;
    e = strip(r, e);
    int g = gate(r, e); struct node n = nd(r, e);
    if (g || r->bad) return g;
    if (n.k == E_IF) { int a = held(r, n.b, into), b = held(r, n.c, into); return set_or(r, a, b); }
    if (n.k == E_CALL) return roots(r, e, into);
    if (n.k == E_COMMA || n.k == E_SET) return held(r, n.b, into);
    if (n.k == E_LIT || n.k == E_INIT) return 0;
    int star = n.k == E_UN && n.s == W_MUL, addr = n.k == E_UN && n.s == W_AND;
    if (n.k == E_CAST || n.k == E_POST || n.k == E_BIN || n.k == E_UN && !star && !addr) return held(r, n.a, into);
    if (addr || n.k == E_ID && is_ptr(r, e) || n.k != E_ID && n.k != E_MEM && n.k != E_AT && !star || own_memory(r, e)) return roots(r, e, into);
    int q = roots(r, n.k == E_ID ? e : n.a, into);
    return r->bad ? 0 : led(r, q, into);
}
static int roots_call(struct reader *r, int e, const struct map *into)
{
    struct node n = nd(r, e);
    if (direct(r, e) == W_N_TAKE && !body_of(r, W_N_TAKE)) return held(r, arg(r, n, 0), into);
    int f = callee(r, e), q = 0;
    if (r->bad) return 0;
    int from = with_type(r, f, W_FROM); struct type y = ty(r, f);
    if (from >= 0) {
        struct map m = {0};
        if (touches(r, e)) q = all_globals(r);
        for (int i = 0; i * 2 < y.nparams && i < n.n; i++) map_set(&m, r->kids.v[y.params + i * 2], r->kids.v[n.at + i]);
        if (from && snd(r, from).k == E_MEM) {
            int s = strip(r, subst(r, from, &m));
            if (own_memory(r, s) || r->bad) { map_free(m); return r->bad ? 0 : roots(r, s, into); }
        }
        int w = from ? ids_in(r, from) : 0;
        for (int i = 0; !r->bad && i < set_size(r, w); i++) {
            int p = set_at(r, w, i), a = map_get(&m, p), at = place_in(r, f, p);
            if (a < 0) continue;
            int x = real_kind(r, r->kids.v[y.params + at + 1]) == Y_STRUCT ? held(r, a, into) : roots(r, a, into);
            x = real_part(r, x); q = set_or(r, q, x);
        }
        map_free(m);
        return q;
    }
    if (noted(r, f, W_OWNED) && is_ptr_type(r, y.to) && holds(r, target(r, y.to), H_LENT))      /* it may be what went in, with what that borrows */
        for (int i = 0; !r->bad && i * 2 < y.nparams && i < n.n; i++) {
            int t = r->kids.v[y.params + i * 2 + 1], k = real_kind(r, t);
            if (holds(r, t, H_OWNED) && (k == Y_PTR && noted(r, t, W_OWNED) || k == Y_STRUCT)) { int x = inside(r, r->kids.v[n.at + i], into); q = set_or(r, q, x); }
        }
    return real_part(r, q);
}
static int roots_(struct reader *r, int e, const struct map *into)
{
    int g = gate(r, e); struct node n = nd(r, e);
    if (g || r->bad) return g;
    if (null(r, e)) return set_one(r, W_ZERO);
    switch (n.k) {
    case E_ID:
        if (glob(r, n.s)) return shared(r, n.s);
        if (!is_var(r, n.s)) return into_of(into, n.s);
        g = real_part(r, into_of(into, n.s));
        return set_add(r, g, n.s);
    case E_CALL: return roots_call(r, e, into);
    case E_NUM: case E_CHR: case E_STR: case E_SIZET: case E_SIZEE: return 0;
    case E_AT: return roots(r, n.a, into);
    case E_IF: { int a = roots(r, n.b, into), b = roots(r, n.c, into); return set_or(r, a, b); }
    case E_SET: { int a = roots(r, n.a, into), b = roots(r, n.b, into); return set_or(r, a, b); }
    case E_COMMA: return roots(r, n.b, into);
    case E_MEM: {
        int p = own_memory(r, e);
        if (p) { int a = roots(r, n.a, into), x = line_of(r, "^", p, "", 0, ""); return set_add(r, a, x); }
        int t = typ(r, e);
        if (r->bad) return 0;
        return is_ptr_type(r, t) && !noted(r, t, W_OWNED) ? held(r, e, into) : roots(r, n.a, into);
    }
    case E_CAST: case E_UN: case E_POST: case E_BIN: return roots(r, n.a, into);
    case E_LIT: {      /* it lives as long as the block it is in, as a variable without a name */
        int q = 0, deep = digits(r, num_of(r->blocks.n, 0)), v = line_of(r, "the (...){...} of block ", deep, "", 0, ""), in = 0;
        for (int i = 0, k; !r->bad && (k = kid(r, e, i)) >= 0; i++) { int x = roots(r, k, into); q = set_or(r, q, x); }
        for (size_t i = 0; i < r->o.vis.n; i++) in |= r->o.vis.v[i] == v;
        if (!in) ints_add(&r->o.vis, v);
        map_set(&r->o.types, v, n.t);
        return set_add(r, q, v);
    }
    default: { int q = 0; for (int i = 0, k; !r->bad && (k = kid(r, e, i)) >= 0; i++) { int x = roots(r, k, into); q = set_or(r, q, x); } return q; }
    }
}
static int roots(struct reader *r, int e, const struct map *into) { int q = 0; if (deeper(r)) q = roots_(r, strip(r, e), into); r->deep--; return r->bad ? 0 : q; }
static int inside(struct reader *r, int e, const struct map *into)      /* what the borrowed pointers in the memory that e owns need */
{
    if (r->bad) return 0;
    e = strip(r, e);
    while (nd(r, e).k == E_CAST) e = strip(r, nd(r, e).a);
    struct node n = nd(r, e);
    if (n.k == E_IF) { int a = inside(r, n.b, into), b = inside(r, n.c, into); return set_or(r, a, b); }
    if (knows(r, e, W_N_TAKE))      /* what is GUARDED holds nothing borrowed */
        for (int z = strip(r, arg(r, n, 0));; z = strip(r, nd(r, z).a)) {
            if (gate(r, z) || r->bad) return 0;
            if (nd(r, z).k != E_MEM && nd(r, z).k != E_AT) break;
        }
    int q = roots(r, e, into);
    if (n.k == E_ID) q = set_less(r, q, n.s);
    if ((n.k == E_MEM || n.k == E_AT) && !gate(r, e)) q = led(r, q, into);
    return real_part(r, q);
}
static int up_of(struct reader *r, int p) { int x = line_of(r, "^", p, "", 0, ""); return set_one(r, x); }
static int spot(struct reader *r, int e, const struct map *into)      /* the things that are changed by writing to the place e */
{
    if (r->bad) return 0;
    e = strip(r, e);
    int g = gate(r, e); struct node n = nd(r, e);
    if (g || r->bad) return g;
    if (n.k == E_ID) return glob(r, n.s) ? shared(r, n.s) : is_var(r, n.s) ? set_one(r, n.s) : map_has(&r->o.firm, n.s) ? up_of(r, n.s) : into_of(into, n.s);
    if (n.k == E_MEM || n.k == E_AT) {
        int t = typ(r, n.a);
        if (r->bad) return 0;
        return is_ptr_type(r, t) && snd(r, n.a).k == E_MEM && !noted(r, t, W_OWNED) ? held(r, n.a, into) : spot(r, n.a, into);
    }
    return n.k == E_UN || n.k == E_CAST ? spot(r, n.a, into) : roots(r, e, into);
}
static int reach(struct reader *r, int e, const struct map *into)
{
    if (r->bad) return 0;
    e = strip(r, e);
    int p = own_memory(r, e);
    if (p) { int x = line_of(r, "^", p, "", 0, ""); return set_one(r, x); }
    return roots(r, e, into);
}
#define ITSELF " would point into itself, and nobody could follow that when it is moved, copied or freed: keep an index in place of the pointer"
static void itself(struct reader *r, int x) { if (r->bad) return; int b = base_of(r, x); oops3(r, "", b, ITSELF, 0, ""); }
static void grow(struct reader *r, struct state *st, int spots, int more)      /* pointers to more are now stored in these places: whoever sees them has to know */
{
    int at = intern(r, "@");
    more = real_part(r, more); spots = real_part(r, spots);
    if (!more || r->bad) return;
    if (!spots) { oops_text(r, "something borrowed is stored where nobody can follow it"); return; }
    if (set_has(r, spots, at)) { oops_text(r, "something borrowed is stored in a global"); return; }
    for (int i = 0; i < set_size(r, spots); i++) if (first_char(r, set_at(r, spots, i)) == '!') { oops_text(r, "something borrowed is stored in what is GUARDED"); return; }
    for (int i = 0; i < set_size(r, spots); i++) {
        int x = set_at(r, spots, i);
        if (first_char(r, x) == '~') { int b = base_of(r, x); oops3(r, "something borrowed is stored in what a pointer in ", b, " leads to: nobody else can know that", 0, ""); return; }
        if (set_has(r, more, x)) { itself(r, x); return; }
        if (first_char(r, x) != '^') continue;
        int bare_x = part_of(r, x, 1, strlen(say(r, x))), top = root_of(r, bare_x);
        for (int j = 0; j < set_size(r, more); j++) {
            int y = set_at(r, more, j), c = first_char(r, y);
            if (c == '~' && base_of(r, y) == bare_x) continue;
            if (c == '^' || c == '~') { int p = part_of(r, y, 1, strlen(say(r, y))), in = into_of(&r->o.into, p); if (set_has(r, in, top)) continue; int b = base_of(r, y), t = line_of(r, "", b, " is stored in ", bare_x, ": that needs INTO("), u = line_of(r, "", bare_x, ") at ", b, ""); oops3(r, "", t, "", u, ""); return; }
            if (c == '!') oops3(r, "a pointer to what is GUARDED is stored in ", bare_x, ", where it stays after the mutex is unlocked", 0, "");
            else if (y == at) oops3(r, "what a global owns is stored in ", bare_x, "", 0, "");
            else oops3(r, "", y, " is stored in ", bare_x, ", which lives longer");
            return;
        }
    }
    struct ints who = {0};
    for (size_t i = 0; i < st->into.p.n; i++) if (st->into.p.v[i].k >= 0) ints_add(&who, st->into.p.v[i].k);
    for (int i = 0; i < set_size(r, spots); i++) { int x = set_at(r, spots, i); if (first_char(r, x) != '^' && !map_has(&st->into, x)) ints_add(&who, x); }
    for (size_t i = 0; i < who.n; i++) {
        int v = who.v[i], old = into_of(&st->into, v);
        if (!set_has(r, spots, v) && !meet(r, old, spots)) continue;
        if (set_has(r, more, v)) { itself(r, v); break; }
        int now = set_or(r, old, more);
        map_set(&st->into, v, now);
    }
    free(who.v);
}

/* ---- two members of one struct are two things, if each owns all that it leads to */
static int tree_(struct reader *r, int t, const struct seen *up OPT)      /* no other pointer goes out of it, or into another part of the same struct */
{
    int q = real(r, t); struct type y = ty(r, q);
    if (r->deep > DEEP) { give_up(r, "a type that is too deep"); return 0; }
    if (y.k == Y_INT || y.k == Y_FUNC) return 1;
    int yes = 0; struct seen s = {y.text, up};
    r->deep++;
    if (y.k == Y_PTR) yes = (noted(r, q, W_OWNED) || noted(r, q, W_TEXT) || noted(r, t, W_OWNED) || noted(r, t, W_TEXT)) && !(noted(r, q, W_STAYS) || noted(r, q, W_FROM) || noted(r, t, W_STAYS) || noted(r, t, W_FROM)) && tree_(r, y.to, up);
    else if (y.k == Y_ARR) yes = tree_(r, y.to, up);
    else if (y.k == Y_STRUCT && shape_of(r, y.text) >= 0) {
        yes = 1;
        if (!was_seen(up, y.text)) { struct members m = inside_of(r, y.text); for (int i = 1; yes && i < m.n; i += 2) yes = tree_(r, r->kids.v[m.at + i], &s); }
    }
    r->deep--;
    return yes;
}
/* The way to what the pointer e (or the place e) leads to, from a variable through what it owns: the variable, 0, then a member and its type... 0: there is none */
static int lane(struct reader *r, int e, int at, struct ints *out)
{
    if (r->bad) return 0;
    e = strip(r, e);
    struct node n = nd(r, e); int arr = 0, w_arrow = intern(r, "->"), w_all = intern(r, "[]");
    if (n.k == E_ID) {
        if (glob(r, n.s)) return 0;
        int t = typ(r, e);
        if (r->bad) return 0;
        ints_add(out, n.s); ints_add(out, 0);
        if (!at && real_kind(r, t) != Y_ARR) { ints_add(out, w_arrow); ints_add(out, 0); }
        return 1;
    }
    if (n.k == E_UN && n.s == (at ? W_MUL : W_AND)) {
        if (!lane(r, n.a, !at, out)) return 0;
        if (at) { ints_add(out, w_all); ints_add(out, 0); }
        return 1;
    }
    if (n.k == E_CALL && !at) {
        int f = callee(r, e);
        if (r->bad) return 0;
        int w = with_type(r, f, W_FROM); struct type y = ty(r, f);
        if (w <= 0 || snd(r, w).k != E_ID || touches(r, e)) return 0;
        for (int i = 1; i < y.nparams; i += 2) if (muts(r, r->kids.v[y.params + i])) return 0;
        for (int i = 0; i * 2 < y.nparams && i < n.n; i++) if (r->kids.v[y.params + i * 2] == snd(r, w).s) return lane(r, r->kids.v[n.at + i], 0, out);
        return 0;
    }
    if (n.k != E_AT && n.k != E_MEM) return 0;
    int t = typ(r, e);
    if (r->bad) return 0;
    arr = real_kind(r, t) == Y_ARR;
    if (n.k == E_AT) {
        if (!at && !arr || !lane(r, n.a, 0, out)) return 0;
        ints_add(out, w_all); ints_add(out, 0);
        return 1;
    }
    if (!lane(r, n.a, 1, out)) return 0;
    int s = typ(r, n.a);
    if (r->bad || real_kind(r, s) != Y_STRUCT || gate(r, e) || r->bad) return 0;
    ints_add(out, n.s); ints_add(out, t);
    if (at || arr) return 1;
    if (!is_ptr_type(r, t) || !(noted(r, real(r, t), W_OWNED) || noted(r, t, W_OWNED))) return 0;
    ints_add(out, w_arrow); ints_add(out, 0);
    return 1;
}
static int quiet(struct reader *r, int e)      /* changes nothing that has an owner */
{
    struct node n = nd(r, e);
    if (r->bad || n.k == E_SET || n.k == E_POST || n.k == E_LIT || n.k == E_INIT || is_step(n)) return 0;
    if (n.k == E_CALL) {
        int d = direct(r, e);
        if (!d || d == W_N_TAKE || touches(r, e)) return 0;
        int f = callee(r, e);
        if (r->bad) return 0;
        struct type y = ty(r, f);
        for (int i = 1; i < y.nparams; i += 2) { int t = r->kids.v[y.params + i]; if (muts(r, t) || noted(r, t, W_OWNED)) return 0; }
    }
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) if (!quiet(r, k)) return 0;
    return 1;
}
static int separate(struct reader *r, int a, int b, const struct map *into)      /* two pointers into one variable, but into two members that each own what they lead to */
{
    struct ints x = {0}, y = {0}; int yes = 0;
    if (!quiet(r, a) || !quiet(r, b)) return 0;
    int p = lane(r, a, 0, &x), q = lane(r, b, 0, &y);
    if (p && q && x.v[0] == y.v[0]) {
        int m = reach(r, a, into), n = roots(r, b, into); struct ints both = {0};
        for (int i = 0; i < set_size(r, m); i++) { int k = set_at(r, m, i); if (set_has(r, n, k)) ints_add(&both, k); }
        yes = 1;
        for (size_t i = 0; i < both.n; i++) yes &= both.v[i] == W_ZERO || both.v[i] == x.v[0] || set_has(r, into_of(into, x.v[0]), both.v[i]);
        free(both.v);
        if (yes) {
            yes = 0;
            for (size_t i = 2; i + 1 < x.n && i + 1 < y.n; i += 2) if (x.v[i] != y.v[i]) { yes = x.v[i + 1] && y.v[i + 1] && tree_(r, x.v[i + 1], 0) && tree_(r, y.v[i + 1], 0); break; }
        }
    }
    free(x.v); free(y.v);
    return yes && !r->bad;
}

/* ---- the end of what something points into */
static int kinds(struct reader *r, int t)      /* the structs in all memory that can be reached from t: a set, or -1 if that is not known */
{
    struct ints todo = {0}, seen = {0}; int ok = 1;
    ints_add(&todo, t);
    while (ok && todo.n && !r->bad) {
        todo.n--;
        int q = real(r, todo.v[todo.n]); struct type y = ty(r, q); struct members m = inside_of(r, y.text);
        int empty = !m.n && !begins(r, y.text, 0, "system type");
        if (y.k == Y_VOID || y.k == Y_FUNC || y.k == Y_FN || (y.k == Y_UNION || y.k == Y_STRUCT) && empty) { int was = 0; for (size_t i = 0; i < seen.n; i++) was |= seen.v[i] == y.text; if (!was || y.k != Y_STRUCT) ok = 0; }
        if (y.k == Y_PTR || y.k == Y_ARR) ints_add(&todo, y.to);
        else if (ok && (y.k == Y_STRUCT || y.k == Y_UNION)) {
            int was = 0;
            for (size_t i = 0; i < seen.n; i++) was |= seen.v[i] == y.text;
            if (was) continue;
            ints_add(&seen, y.text);
            for (int i = 1; i < m.n; i += 2) ints_add(&todo, r->kids.v[m.at + i]);
        }
    }
    size_t from = r->tmp.n;
    for (size_t i = 0; i < seen.n; i++) ints_add(&r->tmp, seen.v[i]);
    free(todo.v); free(seen.v);
    int s = set_keep(r, from);
    return ok ? s : -1;
}
static int other_kind(struct reader *r, int t, int ks)      /* a struct of a kind that is not in there, with nothing borrowed in it: so it is not among what was freed */
{
    int q = real(r, t); struct type y = ty(r, q);
    return y.k == Y_STRUCT && inside_of(r, y.text).n && first_char(r, y.text) != '<' && !set_has(r, ks, y.text) && !holds(r, q, H_LENT);
}
struct done { int root; const struct done *up OPT; };
static void kill_(struct reader *r, struct state *st, int root, int why, const struct done *up OPT, int spare, int ks)      /* spare: a variable that stays, or 0 */
{
    if (root == W_ZERO || r->bad) return;
    if (r->deep > DEEP) { give_up(r, "too much is GUARDED"); return; }
    struct end x = {root, ks, why}; struct ints gone = {0}; int base = base_of(r, root), in = line_of(r, "^", root, "", 0, "");
    ends_add(&r->o.ends, x); ints_add(&gone, base);
    for (size_t i = 0; i < st->into.p.n; i++) {
        int v = st->into.p.v[i].k, s = st->into.p.v[i].v;
        if (v < 0 || !set_has(r, s, root) && !set_has(r, s, in) || v == base && (map_has(&r->o.firm, v) || owns(r, v)) || v == spare) continue;
        if (ks >= 0 && !owns(r, v)) { int t = var_type(r, v); if (t && is_ptr_type(r, t) && other_kind(r, target(r, t), ks)) continue; }
        map_set(&st->gone, v, why); ints_add(&gone, v);
    }
    if (r->threaded) {      /* and what is GUARDED in there */
        size_t from = r->tmp.n;
        for (size_t i = 0; i < st->into.p.n; i++) {
            if (st->into.p.v[i].k < 0) continue;
            int s = st->into.p.v[i].v;
            for (int j = 0; j < set_size(r, s); j++) {
                int q = set_at(r, s, j), old = 0, hit = 0;
                if (first_char(r, q) != '!' || q == root) continue;
                for (const struct done *d = up; d; d = d->up) old |= d->root == q;
                if (old) continue;
                int bare_q = part_of(r, q, 1, strlen(say(r, q))), top = root_of(r, bare_q);
                for (size_t k = 0; k < gone.n; k++) hit |= gone.v[k] == top;
                if (hit) ints_add(&r->tmp, q);
            }
        }
        int more = set_keep(r, from); struct done d = {root, up};
        r->deep++;
        for (int i = 0; i < set_size(r, more); i++) kill_(r, st, set_at(r, more, i), why, &d, 0, -1);
        r->deep--;
    }
    free(gone.v);
}
static void kill(struct reader *r, struct state *st, int root, int why) { kill_(r, st, root, why, 0, 0, -1); }
static int gone(const struct state *st, int p) { return map_get(&st->gone, p); }      /* why it is gone, or -1 */
static void back_again(struct reader *r, struct state *st, int p, int deep)      /* p and all in it is there again. deep: p itself may end with -> */
{
    for (size_t i = 0; i < st->gone.p.n; i++) {
        int q = st->gone.p.v[i].k;
        if (q >= 0 && (q == p || begins(r, q, p, "->") || deep && (begins(r, q, p, ".") || ends_arrow(r, p) && begins(r, q, p, "")))) map_drop(&st->gone, q);
    }
}
static void whole(struct reader *r, int e, const struct state *st)      /* nothing may be missing from what is handed on */
{
    if (r->bad) return;
    struct node n = snd(r, e); int p = place(r, n.k == E_UN && n.s == W_AND ? n.a : e), s = p ? 0 : roots(r, e, &st->into);
    for (size_t i = 0; i < st->gone.p.n && !r->bad; i++) {
        int q = st->gone.p.v[i].k;
        if (q < 0) continue;
        for (int j = 0; j < (p ? 1 : set_size(r, s)); j++) {
            int b = p ? p : base_of(r, set_at(r, s, j));
            if (begins(r, q, b, "->") || begins(r, q, b, ".")) { oops3(r, "", b, " is handed on, but ", st->gone.p.v[i].v, ""); return; }
        }
    }
}

/* ---- the parts of an expression. C may work them out in any order, or a bit of each in turn. */
static void looks(struct reader *r, int e, struct ints *out)      /* the places it reads */
{
    struct node n = nd(r, e);
    if (n.k == E_ID || n.k == E_MEM) { int p = place(r, e); if (p) ints_add(out, p); }
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) looks(r, k, out);
}
static int busy(const struct reader *r, int e) { struct ints all = {0}; int yes = 0; walk(r, e, &all); for (size_t i = 0; i < all.n; i++) { int k = nd(r, all.v[i]).k; yes |= k == E_CALL || k == E_SET || k == E_POST; } free(all.v); return yes; }
static void hot(struct reader *r, int e, int at, struct ints *out)      /* the pointers that e reads from memory, or gets from a call. at: only the place of e is needed */
{
    if (r->bad) return;
    e = strip(r, e);
    struct node n = nd(r, e); int taken = 0;
    if (n.k == E_UN && n.s == W_AND) { hot(r, n.a, 1, out); return; }
    if ((n.k == E_MEM || n.k == E_AT || n.k == E_UN && n.s == W_MUL) && !at) { int t = typ(r, e); if (r->bad) return; if (is_ptr_type(r, t)) ints_add(out, e); }
    if (n.k == E_CALL) {
        taken = knows(r, e, W_N_TAKE);
        if (!taken) {
            int f = callee(r, e);
            if (r->bad) return;
            int t = ty(r, f).to, k = real_kind(r, t);
            if (!noted(r, f, W_OWNED) && (k == Y_PTR || k == Y_STRUCT && holds(r, t, H_LENT))) ints_add(out, e);
        }
    }
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) hot(r, k, n.k == E_MEM || taken, out);
}
static void clash(struct reader *r, const struct parts *log, size_t l0, const struct map *was)      /* none may end what another one uses. was: what the variables pointed into before */
{
    for (size_t i = l0; i < log->n && !r->bad; i++) {
        int any = 0; struct ints ps = {0};
        for (size_t j = l0; j < log->n; j++) any |= j != i && log->v[j].to > log->v[j].from;
        if (any) hot(r, log->v[i].e, 0, &ps);
        for (size_t a = 0; a < ps.n && !r->bad; a++) {
            int p = ps.v[a], s = roots(r, p, was), t = typ(r, p); struct node n = nd(r, p);
            for (size_t j = l0; j < log->n && !r->bad; j++)
                for (int k = log->v[j].from; j != i && k < log->v[j].to && !r->bad; k++) {
                    struct end x = r->o.ends.v[k]; int in = line_of(r, "^", x.root, "", 0, "");
                    if (!set_has(r, s, x.root) && !set_has(r, s, in) || x.kinds >= 0 && is_ptr_type(r, t) && other_kind(r, target(r, t), x.kinds)) continue;
                    oops3(r, n.k == E_CALL ? "a pointer from a call" : n.k == E_MEM ? "a pointer in " : "a pointer in an array", n.k == E_MEM ? n.s : 0, " is used, and in the same expression ", x.why, ": do that first, in a statement of its own");
                }
        }
        free(ps.v);
    }
}
struct args { struct ints e, t, v; };      /* expressions; their parameter's type, 0: none, -1: only the place is used; and what the value of a struct needs */
static void args_add(struct args *a, int e, int t) { ints_add(&a->e, e); ints_add(&a->t, t); ints_add(&a->v, 0); }
static void args_free(struct args a) { free(a.e.v); free(a.t.v); free(a.v.v); }
static void use(struct reader *r, int e, struct state *st);
static int value(struct reader *r, int e, struct state *st);
/* v[i] + i++: C does not say which comes first, and a check could be done with another value than the use. bulk: a struct with pointers is put somewhere */
static void assigned(struct reader *r, int e, struct ints *out, int *bulk)
{
    struct node n = nd(r, e);
    if (n.k == E_SET || n.k == E_POST || is_step(n)) {
        struct node x = snd(r, n.a);
        if (x.k == E_ID) ints_add(out, x.s);
        else if (n.k == E_SET) { int t = typ(r, n.a); if (!r->bad && holds(r, t, H_PTR)) *bulk = 1; }
    }
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) assigned(r, k, out, bulk);
}
static int uses(struct reader *r, int e, const struct ints *which, int bulk)      /* the first of them in e; -1: a pointer in memory */
{
    struct node n = nd(r, e);
    if (n.k == E_ID) for (size_t i = 0; i < which->n; i++) if (which->v[i] == n.s) return n.s;
    if (bulk && n.k == E_MEM) { int t = typ(r, e); if (r->bad || holds(r, t, H_PTR)) return -1; }
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) { int x = uses(r, k, which, bulk); if (x) return x; }
    return 0;
}
static void tangled(struct reader *r, const struct args *a)      /* the parts of one expression, in no order */
{
    for (size_t i = 0; i < a->e.n && !r->bad; i++) {
        struct ints set = {0}; int bulk = 0;
        assigned(r, a->e.v[i], &set, &bulk);
        for (size_t j = 0; j < a->e.n && (set.n || bulk) && !r->bad; j++) {
            int x = j == i ? 0 : uses(r, a->e.v[j], &set, bulk);
            if (x > 0) oops3(r, "", x, " changes, and another part of the same expression uses it: C does not say which comes first", 0, "");
            else if (x) oops3(r, "a struct with pointers changes, and another part of the same expression uses one: C does not say which comes first", 0, "", 0, "");
        }
        free(set.v);
    }
}
static void each(struct reader *r, struct args *a, struct state *st, int ordered, struct parts *log)
{
    if (!ordered && a->e.n > 1) tangled(r, a);
    size_t l0 = log->n; struct ints seen = {0}; struct map was = {0}; int many = a->e.n > 1;
    if (many) was = map_copy(&st->into);
    for (size_t i = 0; i < a->e.n && !r->bad; i++) {
        int x = a->e.v[i], t = a->t.v[i], from = (int)r->o.ends.n; struct map old = {0};
        if (many) old = map_copy(&st->gone);
        if (t > 0 && real_kind(r, t) == Y_STRUCT && holds(r, t, H_RAW)) { int s = value(r, x, st); a->v.v[i] = s; }
        else use(r, t < 0 ? snd(r, x).a : x, st);
        struct part p = {x, from, (int)r->o.ends.n};
        parts_add(log, p);
        if (many && !r->bad) {
            size_t at = r->tmp.n;
            for (size_t j = 0; j < st->gone.p.n; j++) { int q = st->gone.p.v[j].k; if (q >= 0 && !map_has(&old, q)) ints_add(&r->tmp, q); }
            sort_names(r, at);
            for (size_t j = at; j < r->tmp.n && !ordered && !r->bad; j++) {
                int q = r->tmp.v[j], hit = 0;
                for (size_t k = 0; k < seen.n; k++) hit |= seen.v[k] == q;
                if (hit) oops3(r, "", q, " is used, and in the same expression ", gone(st, q), "");
            }
            r->tmp.n = at;
            looks(r, x, &seen);
        }
        map_free(old);
    }
    if (!ordered) clash(r, log, l0, &was);
    free(seen.v); map_free(was);
}
static void use_all(struct reader *r, struct args a, struct state *st, int ordered) { struct parts log = {0}; each(r, &a, st, ordered, &log); free(log.v); args_free(a); }
static void call(struct reader *r, int e, struct state *st);
static void set(struct reader *r, int e, struct state *st);
static void use(struct reader *r, int e, struct state *st)      /* reads e; everything it names has to be there still */
{
    if (r->bad) return;
    e = strip(r, e);
    struct node n = nd(r, e); int why = -1;
    if (n.k == E_ID && (why = gone(st, n.s)) >= 0) { oops3(r, "", n.s, " is used, but ", why, ""); return; }
    if (n.k == E_MEM) { int p = place(r, e); if (p && (why = gone(st, p)) >= 0) { int s = shown(r, p); oops3(r, "", s, " is used, but ", why, ""); return; } }
    if (n.k == E_MEM || n.k == E_AT || n.k == E_UN && n.s == W_MUL) {      /* all of *p was moved, so every part of it */
        int b = place(r, n.a);
        if (b) {
            int all = line_of(r, "", b, "->", 0, "");
            why = gone(st, all);
            if (why >= 0 && is_ptr(r, n.a)) { int s = shown(r, b); oops3(r, "", s, " is used, but ", why, ""); return; }
            if (n.k == E_AT && !is_zero(r, n.b)) for (size_t i = 0; i < st->gone.p.n; i++) if (st->gone.p.v[i].k >= 0 && begins(r, st->gone.p.v[i].k, b, "->")) { oops3(r, "an element is used, but ", st->gone.p.v[i].v, "", 0, ""); return; }
        }
    }
    if ((n.k == E_POST || is_step(n)) && is_ptr(r, n.a) && owns(r, id_of(r, n.a))) { oops3(r, "", id_of(r, n.a), " owns, so it cannot be moved along", 0, ""); return; }
    if (n.k == E_CALL) { call(r, e, st); return; }
    if (n.k == E_SET) { set(r, e, st); return; }
    if (n.k == E_LIT && holds(r, n.t, H_RAW)) { value(r, e, st); return; }
    if (n.k == E_IF) {
        use(r, n.a, st);
        struct state a = state_copy(st), b = state_copy(st);
        use(r, n.b, &a); use(r, n.c, &b); state_join(r, &a, b); state_put(st, a);
        return;
    }
    if (n.k == E_BIN && (n.s == W_LAND || n.s == W_LOR)) { use(r, n.a, st); struct state a = state_copy(st); use(r, n.b, &a); state_join(r, st, a); return; }
    struct args a = {0};
    for (int i = 0, k; (k = kid(r, e, i)) >= 0; i++) args_add(&a, k, 0);
    use_all(r, a, st, n.k == E_COMMA);
}
static void consume(struct reader *r, int e, struct state *st, const char *how TEXT, int name, const char *end TEXT, int all)      /* the owner loses it: how name end. all: nothing may be missing from it */
{
    if (r->bad) return;
    e = strip(r, e);
    struct node n = nd(r, e);
    if (null(r, e)) return;
    if (n.k == E_IF) {
        use(r, n.a, st);
        struct state a = state_copy(st), b = state_copy(st);
        consume(r, n.b, &a, how, name, end, all); consume(r, n.c, &b, how, name, end, all); state_join(r, &a, b); state_put(st, a);
        return;
    }
    if (n.k == E_CALL) {
        call(r, e, st);
        if (r->bad) return;
        int f = callee(r, e);
        if (!r->bad && !noted(r, f, W_OWNED)) oops_text(r, "only borrowed, so it cannot be freed or given away");
        return;
    }
    if (n.k == E_CAST) { consume(r, n.a, st, how, name, end, all); return; }
    int p = place(r, e);
    if (!p) { oops_text(r, "gives away something that is not a plain owner"); return; }
    int root = root_of(r, p), s = shown(r, p);
    use(r, e, st);
    if (r->bad) return;
    if (n.k == E_ID) {
        if (!owns(r, p)) {
            int in = into_of(&st->into, p);
            if (set_size(r, in) == 1 && set_has(r, in, W_ZERO)) return;
            oops3(r, "", p, " is only borrowed here, so it cannot be freed or given away", 0, ""); return;
        }
        if (all) for (size_t i = 0; i < st->gone.p.n; i++) if (st->gone.p.v[i].k >= 0 && begins(r, st->gone.p.v[i].k, p, "->")) { oops3(r, "", p, " is given away, but ", st->gone.p.v[i].v, ""); return; }
    } else {
        if (!note_of(r, e, W_OWNED)) { oops3(r, "", s, " is not an owner", 0, ""); return; }
        if (glob(r, root)) { oops3(r, "", s, " belongs to a global, so it can only be taken out with TAKE", 0, ""); return; }
        const char *t = say(r, p); size_t from = strlen(say(r, root)) + 2, len = strlen(t);
        int direct_member = map_has(&r->o.lend, root) && begins(r, p, root, "->.") && arrow(t, from) == len;
        if (!owns(r, root) && real_kind(r, var_type(r, root)) != Y_STRUCT && !direct_member) { oops3(r, "", root, " is only borrowed here, so what it owns cannot be freed", 0, ""); return; }
    }
    int done = line_of(r, how, name, end, 0, ""), why = line_of(r, "", s, " was ", done, "");
    map_set(&st->gone, p, why);
    why = line_of(r, "what it points into, ", s, ", was ", done, "");
    kill(r, st, root, why);
}

/* ---- structs with pointers, by value */
struct leaf { int t, e, p, at; };      /* the type of a member, and what goes in. p: the member itself, at: the struct or array it is in */
LIST(leafs, struct leaf)
static void leaves(struct reader *r, int t, struct node v, int at, struct leafs *out, struct ints *tags OPT);
static void one_leaf(struct reader *r, int t, int x, int p, int at, struct leafs *out, struct ints *tags OPT)
{
    if (r->bad) return;
    int k = real_kind(r, t); struct leaf l = {t, x, p, at}; struct node n = nd(r, x);
    if (n.k == E_INIT) {
        if (k == Y_PTR || k == Y_INT || k == Y_FUNC) { no(r, "{ } around one value"); return; }
        if (holds(r, t, H_RAW)) leaves(r, t, n, p, out, tags);
    } else if (k == Y_FUNC) match(r, t, x);
    else if (k == Y_PTR) leafs_add(out, l);
    else if (holds(r, t, H_RAW)) {
        int q = 0;
        if (k == Y_STRUCT) { q = typ(r, x); if (r->bad) return; }
        if (k != Y_STRUCT || real_kind(r, q) != Y_STRUCT) { no(r, "a struct with pointers from an expression"); return; }
        if (!same(r, t, q)) { no(r, "another kind of struct"); return; }
        leafs_add(out, l);
    } else match(r, t, x);
}
static void leaves(struct reader *r, int t, struct node v, int at, struct leafs *out, struct ints *tags)      /* every pointer in an initializer, and every struct with pointers. tags: members of unions that are set */
{
    int q = real(r, t), i = 0; struct type y = ty(r, q);
    if (r->bad) return;
    if (v.n == 1) { struct node x = nd(r, r->kids.v[v.at]), z = nd(r, x.a); if (!x.n && z.k == E_NUM && z.s == W_ZERO) v.n = 0; }
    if (y.k == Y_ARR) {
        for (i = 0; i < v.n && !r->bad; i++) { struct node x = nd(r, r->kids.v[v.at + i]); if (x.n) { no(r, "a name in an array"); return; } int k = number(r, i), p = pairs_of(r, E_AT, 0, at, k); one_leaf(r, y.to, x.a, p, at, out, tags); }
        return;
    }
    if (y.k == Y_UNION && inside_of(r, y.text).n && v.n > 1) { no(r, "two members of a union"); return; }
    struct members m = members(r, t);
    for (int j = 0; j < v.n && !r->bad; j++) {
        struct node x = nd(r, r->kids.v[v.at + j]);
        if (x.n) { int d = r->kids.v[x.at]; for (i = 0; i * 2 < m.n && r->kids.v[m.at + i * 2] != d;) i++; if (i * 2 >= m.n) { no_name(r, "no member ", d); return; } }
        if (x.n > 1) { no(r, ".a.b = in an initializer"); return; }
        if (i * 2 >= m.n) { no(r, "too many values"); return; }
        int p = pairs_of(r, E_MEM, r->kids.v[m.at + i * 2], at, 0);
        if (y.k == Y_UNION && tags) ints_add(tags, p);
        one_leaf(r, r->kids.v[m.at + i * 2 + 1], x.a, p, at, out, tags);
        i++;
    }
}
static void scalars(struct reader *r, struct node v, struct ints *out)      /* the values in an initializer that are no pointers */
{
    for (int i = 0; i < v.n && !r->bad; i++) {
        int x = nd(r, r->kids.v[v.at + i]).a; struct node n = nd(r, x);
        if (n.k == E_INIT) scalars(r, n, out);
        else if (!is_ptr(r, x) && !r->bad) ints_add(out, x);
    }
}
enum source { S_NONE, S_OWN, S_LENT };
static int source(struct reader *r, int e, struct state *st, int all);
static int value_of_list(struct reader *r, struct node x, struct state *st)
{
    struct leafs ls = {0}; struct ints moved = {0}, sc = {0}; struct parts log = {0}; struct map was = map_copy(&st->into); struct args a = {0}; struct ints ended = {0}; int need = 0;
    leaves(r, x.t, x, 0, &ls, 0);
    for (size_t i = 0; i < ls.n && !r->bad; i++) {
        struct leaf l = ls.v[i];
        if (real_kind(r, l.t) == Y_STRUCT || null(r, l.e)) continue;
        if (noted(r, l.t, W_OWNED)) { struct node z = snd(r, l.e); while (z.k == E_CAST) z = snd(r, z.a); if (z.k == E_ID) ints_add(&moved, z.s); continue; }
        struct part p = {l.e, (int)r->o.ends.n, 0};
        use(r, l.e, st); whole(r, l.e, st);
        int s = roots(r, l.e, &st->into);
        need = set_or(r, need, s); p.to = (int)r->o.ends.n; parts_add(&log, p);
    }
    if (!r->bad) scalars(r, x, &sc);
    for (size_t i = 0; i < sc.n; i++) {
        int in = 0;
        for (size_t j = 0; j < ls.n; j++) in |= ls.v[j].e == sc.v[i] && real_kind(r, ls.v[j].t) == Y_STRUCT;
        if (!in) args_add(&a, sc.v[i], 0);
    }
    if (!r->bad) each(r, &a, st, 0, &log);
    for (size_t i = 0; i < ls.n && !r->bad; i++) {
        struct leaf l = ls.v[i]; struct part p = {l.e, (int)r->o.ends.n, 0};
        if (real_kind(r, l.t) != Y_STRUCT) continue;
        int s = value(r, l.e, st);
        need = set_or(r, need, s); p.to = busy(r, l.e) ? (int)r->o.ends.n : p.from; parts_add(&log, p);
        for (size_t k = (size_t)p.from; p.to == p.from && k < r->o.ends.n; k++) ints_add(&ended, r->o.ends.v[k].root);
    }
    for (size_t i = 0; i < ls.n && !r->bad; i++) {
        struct leaf l = ls.v[i]; struct part p = {l.e, (int)r->o.ends.n, 0};
        if (!is_ptr_type(r, l.t) || !noted(r, l.t, W_OWNED) || null(r, l.e)) continue;
        int in = inside(r, l.e, &st->into);
        p.from = (int)r->o.ends.n;
        int w = source(r, l.e, st, 1);
        p.to = busy(r, l.e) ? (int)r->o.ends.n : p.from; parts_add(&log, p);
        for (size_t k = (size_t)p.from; p.to == p.from && k < r->o.ends.n; k++) ints_add(&ended, r->o.ends.v[k].root);
        if (w == S_LENT) { oops_text(r, "this member owns, and the pointer is only borrowed"); break; }
        if (holds(r, l.t, H_LENT)) need = set_or(r, need, in);
    }
    for (size_t i = 0; i < ended.n && !r->bad; i++) { int in = line_of(r, "^", ended.v[i], "", 0, ""); if (set_has(r, need, ended.v[i]) || set_has(r, need, in)) oops_text(r, "a struct that" ITSELF); }
    free(ended.v);
    size_t from = r->tmp.n;
    for (size_t i = 0; i < moved.n; i++) ints_add(&r->tmp, moved.v[i]);
    int gone_in = set_keep(r, from);
    for (size_t i = 0; i < ls.n && !r->bad; i++) {
        struct leaf l = ls.v[i]; struct ints z = {0};
        if (!is_ptr_type(r, l.t) || noted(r, l.t, W_OWNED) || null(r, l.e)) continue;
        looks(r, l.e, &z);
        for (size_t j = 0; j < z.n && !r->bad; j++) {
            int q = z.v[j], why = gone(st, q), given = 0;
            if (why < 0 || set_has(r, gone_in, q)) continue;
            for (size_t k = 0; k < ls.n; k++) if (noted(r, ls.v[k].t, W_OWNED)) given |= place(r, ls.v[k].e) == q;
            if (given) continue;
            oops3(r, "", q, " is stored, but ", why, "");
        }
        free(z.v);
    }
    clash(r, &log, 0, &was);
    need = real_part(r, need);
    free(ls.v); free(moved.v); free(sc.v); free(log.v); map_free(was); args_free(a);
    return r->bad ? 0 : need;
}
static int is_const(const struct reader *r, int t) { return ty(r, t).fixed; }
static int value(struct reader *r, int e, struct state *st)      /* a struct with pointers is copied, or moved if it owns. Gives what its borrowed pointers need */
{
    if (r->bad) return 0;
    int x = strip(r, e); struct node n = nd(r, x);
    if (n.k == E_UN && n.s == W_MUL) { x = pairs_of(r, E_AT, 0, n.a, leaf(r, E_NUM, W_ZERO)); n = nd(r, x); }
    if (n.k == E_IF) {
        use(r, n.a, st);
        struct state a = state_copy(st), b = state_copy(st);
        int p = value(r, n.b, &a), q = value(r, n.c, &b);
        state_join(r, &a, b); state_put(st, a);
        return set_or(r, p, q);
    }
    if (n.k == E_LIT || n.k == E_INIT) return value_of_list(r, n, st);
    int t = typ(r, x);
    if (r->bad) return 0;
    int need = holds(r, t, H_LENT) ? held(r, x, &st->into) : 0;
    need = real_part(r, need);
    use(r, x, st);
    if (r->bad || n.k == E_CALL) return need;
    if (n.k == E_SET || n.k == E_COMMA) { oops_text(r, "a struct with pointers from an expression"); return 0; }
    if (!holds(r, t, H_OWNED)) { whole(r, x, st); return need; }
    int p = place(r, x);
    if (!p) { oops_text(r, "moves something that owns memory out of an array: use TAKE"); return 0; }
    int root = root_of(r, p), s = shown(r, p);
    whole(r, x, st);
    if (r->bad) return 0;
    const char *w = say(r, p); size_t from = strlen(say(r, root)) + 2, len = strlen(w);
    int lent = map_has(&r->o.lend, root) && begins(r, p, root, "->") && arrow(w, from) == len;
    if (glob(r, root) || !(owns(r, root) || real_kind(r, var_type(r, root)) == Y_STRUCT || lent)) { oops3(r, "", s, " is only borrowed here, so it cannot be moved: use TAKE", 0, ""); return 0; }
    for (struct node z = n; z.k == E_MEM || z.k == E_AT;) {
        int q = typ(r, z.a);
        if (r->bad) return 0;
        q = real(r, q);
        if (is_const(r, q) || ty(r, q).k == Y_PTR && is_const(r, ty(r, q).to)) { oops_text(r, "moves something const"); return 0; }
        z = snd(r, z.a);
    }
    int why = line_of(r, "", s, " was moved", 0, "");
    map_set(&st->gone, p, why);
    why = line_of(r, "what it points into, ", s, ", was moved", 0, "");
    kill(r, st, root, why);
    return need;
}

/* ---- calls */
static int no_lines(struct reader *r, int name) { const char *s = say(r, name); size_t i = 0, n = strlen(s); while (i < n && s[i] == '_') i++; while (n > i && s[n - 1] == '_') n--; return part_of(r, name, i, n); }      /* __lock__: lock */
static void call_thread(struct reader *r, int e, struct state *st, int name)
{
    struct node n = nd(r, e);
    if (name == W_TIME_MS) return;
    if (name == W_PARALLEL) {
        if (n.n != 3) { oops_text(r, "wrong number of arguments"); return; }
        int w = arg(r, n, 0), j = arg(r, n, 1), i = arg(r, n, 2); size_t from = r->tmp.n;
        use(r, i, st);
        int at = pairs_of(r, E_AT, 0, j, i), a = pairs_of(r, E_UN, W_AND, at, 0);
        ints_add(&r->tmp, a);
        struct node c = {.k = E_CALL, .a = w, .n = 1};
        c.at = keep(r, from);
        int x = make(r, c);
        call(r, x, st);
        return;
    }
    struct node a = snd(r, arg(r, n, 0)); struct args as = {0}; int wait = name == W_WAIT_ON ? 2 : name == W_WAIT_UNTIL ? 3 : 0;
    if (a.k != E_UN || a.s != W_AND) { int id = no_lines(r, name); oops3(r, "", id, "() needs the address of something", 0, ""); return; }
    for (int i = 0; i < n.n; i++) args_add(&as, arg(r, n, i), i ? 0 : -1);
    use_all(r, as, st, 0);
    if (r->bad || name != W_UNLOCK && !wait) return;
    if (wait && n.n != wait) { oops_text(r, "wrong number of arguments"); return; }      /* who sleeps has it unlocked */
    struct node z = snd(r, arg(r, n, wait ? 1 : 0)); int p = z.k == E_UN && z.s == W_AND ? place(r, z.a) : 0;
    if (!p) { oops_text(r, "unlock through a pointer variable that stays the same, as in  struct shared *s = j->s; unlock(&s->m);"); return; }
    int v = root_of(r, p), id = no_lines(r, name);
    for (size_t i = 0; i < st->gone.p.n; i++) {
        int q = st->gone.p.v[i].k;
        if (q >= 0 && (begins(r, q, v, "->") || begins(r, q, v, "."))) { oops3(r, "", st->gone.p.v[i].v, " and not put back before ", id, "(): use TAKE, or put something back"); return; }
    }
    int s = shown(r, p), why = line_of(r, "what it points into is GUARDED by ", s, ", which was unlocked", 0, wait ? " while it slept" : ""), root = line_of(r, "!", p, "", 0, "");
    kill(r, st, root, why);
}
static void call(struct reader *r, int e, struct state *st)
{
    if (r->bad) return;
    e = strip(r, e);
    int f = callee(r, e), d = direct(r, e), name = d; struct node n = nd(r, e);
    if (r->bad) return;
    if (d && thread_word(d)) { call_thread(r, e, st, d); return; }
    if (!name) name = intern(r, "the function");
    struct map was = map_copy(&st->into); struct parts log = {0};
    if (!d) { int end = (int)r->o.ends.n; use(r, n.a, st); struct part p = {n.a, end, end}; parts_add(&log, p); }
    if (knows(r, e, W_N_TAKE)) {
        int x = strip(r, arg(r, n, 0));
        use(r, x, st); whole(r, x, st);
        int to = spot(r, x, &st->into), t = r->bad ? 0 : typ(r, x), why = intern(r, "what it points into was taken out");
        if (!r->bad && !to) oops_text(r, "TAKE from something that is not followed");
        int ks = r->bad ? -1 : kinds(r, t), stays = 0; struct node b = snd(r, x);      /* p in TAKE(p->next) stays: what *p owns does not hold *p, as when a function gets p and does it */
        while (b.k == E_MEM || b.k == E_AT) b = snd(r, b.a);
        if (b.k == E_ID && !glob(r, b.s) && !owns(r, b.s)) { int v = var_type(r, b.s); if (v && is_ptr_type(r, v)) stays = b.s; }
        for (int i = 0; i < set_size(r, to) && !r->bad; i++) kill_(r, st, set_at(r, to, i), why, 0, stays, ks);
        map_free(was); free(log.v);
        return;
    }
    struct type y = ty(r, f); int count = y.nparams / 2 < n.n ? y.nparams / 2 : n.n, any_owned = 0, freeing = 0;
    struct ints as = {0}, ts = {0}, ns = {0}, rs = {0}, vals = {0}; struct args lent = {0};
    for (int i = 0; i < y.nparams; i += 2) { int t = r->kids.v[y.params + i + 1]; any_owned |= noted(r, t, W_OWNED); if (noted(r, t, W_K_ENDS)) oops_text(r, "the arena ends here, which this version does not follow"); }
    for (int i = 0; i < count; i++) {
        int a = r->kids.v[n.at + i], p = r->kids.v[y.params + i * 2], t = r->kids.v[y.params + i * 2 + 1];
        ints_add(&as, a); ints_add(&ns, p); ints_add(&ts, t); ints_add(&vals, 0);
        if (!noted(r, t, W_OWNED)) args_add(&lent, a, t);
    }
    if (!r->bad) each(r, &lent, st, 0, &log);
    for (int i = 0, j = 0; i < count; i++) if (!noted(r, ts.v[i], W_OWNED)) { vals.v[i] = lent.v.v[j]; j++; }
    for (int i = 0; i < count; i++) { int s = is_ptr_type(r, ts.v[i]) ? roots(r, as.v[i], &st->into) : vals.v[i]; ints_add(&rs, s); }
    for (int i = 0; i < count && !r->bad; i++)      /* by value, but it can free through it */
        if (real_kind(r, ts.v[i]) == Y_STRUCT && muts(r, ts.v[i]))
            for (int j = 0; j < count && !r->bad; j++) if (i != j && meet(r, rs.v[i], real_part(r, rs.v[j]))) { int s = line_of(r, "", name, "() may change what ", ns.v[i], " points to, and "); oops3(r, "", s, "", ns.v[j], " points into the same"); }
    for (int i = 0; i < count && !r->bad; i++) {
        int t = ts.v[i], a = as.v[i];
        if (!is_ptr_type(r, t) || noted(r, t, W_OWNED) || null(r, a)) continue;
        whole(r, a, st);
        if (r->bad || !muts(r, target(r, t))) continue;      /* nobody else may look at it meanwhile */
        for (int j = 0; j < count && !r->bad; j++) {
            int b = as.v[j], k = real_kind(r, ts.v[j]);
            if (ns.v[j] == ns.v[i] || k != Y_PTR && k != Y_STRUCT) continue;
            int to = reach(r, a, &st->into), hits = 0;
            if (k == Y_PTR) { int q = roots(r, b, &st->into); q = real_part(r, q); hits = meet(r, to, q) && !separate(r, a, b, &st->into); }
            else hits = meet(r, to, vals.v[j]);
            if (hits) { int s = line_of(r, "", name, "() may change what ", ns.v[i], " owns, and "); oops3(r, "", s, "", ns.v[j], " points into the same"); }
        }
    }
    freeing = strstr(say(r, name), "free") != 0;
    for (int i = 0; i < count && !r->bad; i++) {
        int t = ts.v[i], a = as.v[i];
        if (noted(r, t, W_OWNED)) {
            struct part p = {a, (int)r->o.ends.n, 0};
            if (freeing) consume(r, a, st, "freed", 0, "", name != W_F_FREE); else consume(r, a, st, "given to ", name, "()", 1);
            p.to = busy(r, a) ? (int)r->o.ends.n : p.from; parts_add(&log, p);
        } else if (real_kind(r, t) == Y_STRUCT && muts(r, t)) {
            int why = line_of(r, "", name, "() may have freed what it points into", 0, "");
            for (int j = 0; j < set_size(r, vals.v[i]); j++) kill(r, st, set_at(r, vals.v[i], j), why);
        } else if (is_ptr_type(r, t) && muts(r, target(r, t))) {
            int x = id_of(r, a), spare = x && !glob(r, x) && !owns(r, x) ? x : 0;      /* it frees what *l owns, and not *l */
            int to = reach(r, a, &st->into), why = line_of(r, "", name, "() may have freed what it points into", 0, ""), ks = kinds(r, target(r, t));
            for (int j = 0; j < set_size(r, to); j++) kill_(r, st, set_at(r, to, j), why, 0, spare, ks);
        }
    }
    clash(r, &log, 0, &was);
    if (!r->bad && touches(r, e)) {      /* it can reach the globals: it must not get what they own by another way too */
        int at = intern(r, "@");
        for (int i = 0; i < count && !r->bad; i++) {
            int bad = set_has(r, rs.v[i], at);
            if (!bad && is_ptr_type(r, ts.v[i]) && !null(r, as.v[i])) bad = set_has(r, reach(r, as.v[i], &st->into), at);
            if (bad) oops3(r, "", name, "() uses globals that own memory, and ", ns.v[i], " already points to what they own");
        }
        int why = line_of(r, "", name, "() may have changed the global that owns what it points into", 0, "");
        kill(r, st, at, why);
    }
    for (int i = 0; any_owned && i < count && !r->bad; i++) {
        struct ints z = {0};
        if (noted(r, ts.v[i], W_OWNED) || !is_ptr_type(r, ts.v[i])) continue;
        looks(r, as.v[i], &z);
        for (size_t j = 0; j < z.n && !r->bad; j++) if (gone(st, z.v[j]) >= 0) { int s = line_of(r, "", z.v[j], " is handed to ", name, "(), but "); oops3(r, "", s, "", gone(st, z.v[j]), ""); }
        free(z.v);
    }
    for (int i = 0; i < count && !r->bad; i++) {
        int in = with_type(r, ts.v[i], W_K_INTO), names = in > 0 ? ids_in(r, in) : 0;
        for (int k = 0; k < set_size(r, names) && !r->bad; k++) {
            int m = set_at(r, names, k), j = 0;
            while (j * 2 < y.nparams && r->kids.v[y.params + j * 2] != m) j++;
            if (j * 2 >= y.nparams) { oops3(r, "INTO(", m, "), but there is no ", m, ""); break; }
            if (j >= n.n) { oops_text(r, "wrong number of arguments"); break; }
            int zero = leaf(r, E_NUM, W_ZERO), at = pairs_of(r, E_AT, 0, r->kids.v[n.at + j], zero), to = spot(r, at, &st->into);
            grow(r, st, to, rs.v[i]);
        }
    }
    map_free(was); free(log.v); free(as.v); free(ts.v); free(ns.v); free(rs.v); free(vals.v); args_free(lent);
}

/* ---- pointers that are stored */
static int source(struct reader *r, int e, struct state *st, int all)      /* own, none, or borrowed; the owner loses it */
{
    if (r->bad) return S_LENT;
    int x = strip(r, e); struct node n = nd(r, x);
    if (null(r, x)) return S_NONE;
    if (n.k == E_CALL) { call(r, x, st); int f = r->bad ? 0 : callee(r, x); return !r->bad && noted(r, f, W_OWNED) ? S_OWN : S_LENT; }
    if (n.k == E_IF) {
        use(r, n.a, st);
        struct state a = state_copy(st), b = state_copy(st);
        int p = source(r, n.b, &a, 0), q = source(r, n.c, &b, 0);
        state_join(r, &a, b); state_put(st, a);
        if (p != S_NONE && q != S_NONE && p != q) oops_text(r, "owned in one case and borrowed in the other");
        return p == S_NONE ? q : p;
    }
    if (n.k == E_ID && owns(r, n.s)) { consume(r, x, st, "moved", 0, "", 1); return S_OWN; }
    if (n.k == E_ID) { int s = into_of(&st->into, n.s); if (set_size(r, s) == 1 && set_has(r, s, W_ZERO)) { use(r, x, st); return S_NONE; } }
    if (all && n.k == E_MEM && note_of(r, x, W_OWNED)) { consume(r, x, st, "moved", 0, "", 1); return S_OWN; }
    if (n.k == E_CAST) return source(r, n.a, st, all);
    use(r, x, st); whole(r, x, st);
    return S_LENT;
}
static void fresh(struct reader *r, struct state *st, int v)
{
    for (size_t i = 0; i < st->gone.p.n; i++) { int q = st->gone.p.v[i].k; if (q >= 0 && (q == v || begins(r, q, v, "->") || begins(r, q, v, "."))) map_drop(&st->gone, q); }
    map_drop(&st->into, v);
}
static void to_local(struct reader *r, int v, int e, struct state *st)
{
    int s = roots(r, e, &st->into), x = strip(r, e), in = r->bad ? 0 : inside(r, e, &st->into), y = x, t = var_type(r, v), k = 0; struct node n = nd(r, x);
    if (r->bad) return;
    while (nd(r, y).k == E_CAST) y = strip(r, nd(r, y).a);
    if (knows(r, y, W_F_REALLOC) && !null(r, arg(r, nd(r, y), 0))) {
        int p = arg(r, nd(r, y), 0), zero = leaf(r, E_NUM, W_ZERO), at = pairs_of(r, E_AT, 0, p, zero);
        s = held(r, at, &st->into);
        if (id_of(r, p)) s = set_less(r, s, id_of(r, p));
        in = s;
    }
    if (n.k == E_MEM && noted(r, t, W_OWNED) && note_of(r, x, W_OWNED)) { consume(r, x, st, "moved", 0, "", 1); k = S_OWN; }      /* T *p OWNED = q->next takes it out */
    else if (n.k == E_ID && owns(r, n.s) && is_const(r, ty(r, real(r, t)).to)) { use(r, x, st); whole(r, x, st); k = S_LENT; }      /* a const pointer only looks */
    else k = source(r, e, st, 0);
    if (r->bad) return;
    fresh(r, st, v);
    if (k == S_OWN) {
        map_set(&r->o.own, v, 1);
        in = real_part(r, in); in = set_less(r, in, v);
        if (in && holds(r, target(r, t), H_LENT)) map_set(&st->into, v, in);
    } else if (k == S_NONE) { s = set_one(r, W_ZERO); map_set(&st->into, v, s); }
    else {
        if (owns(r, v)) { oops3(r, "", v, " owns in one place and borrows in another", 0, ""); return; }
        int q = set_size(r, s) < 2 ? s : real_part(r, s);
        map_set(&st->into, v, q);
    }
}
static void set(struct reader *r, int e, struct state *st)
{
    struct node n = nd(r, e); int a = strip(r, n.a), b = strip(r, n.b), t = typ(r, a); struct node x = nd(r, a);
    if (r->bad) return;
    int k = real_kind(r, t);
    if (x.k == E_UN && x.s == W_MUL) { int zero = leaf(r, E_NUM, W_ZERO); a = pairs_of(r, E_AT, 0, x.a, zero); x = nd(r, a); }
    if (k == Y_PTR && x.k == E_MEM) {
        if (noted(r, t, W_OWNED)) {
            int s = inside(r, b, &st->into);
            if (source(r, b, st, 1) == S_LENT) { oops3(r, "", x.s, " owns, and this is only borrowed", 0, ""); return; }
            if (holds(r, t, H_LENT)) { int to = spot(r, a, &st->into); grow(r, st, to, s); }
            use(r, x.a, st);
            int p = place(r, a);
            if (p && !r->bad) back_again(r, st, p, 0);
            return;
        }
        if (!noted(r, t, W_TEXT) && !noted(r, t, W_FROM) && !noted(r, t, W_STAYS)) {
            struct args as = {0};
            args_add(&as, x.a, 0); args_add(&as, b, 0); use_all(r, as, st, 0);
            whole(r, b, st);
            int to = spot(r, a, &st->into), s = roots(r, b, &st->into);
            grow(r, st, to, s);
            return;
        }
        use(r, x.a, st); use(r, b, st);
        return;
    }
    if (k == Y_PTR) {
        if (x.k != E_ID || glob(r, x.s)) oops_text(r, "a pointer in a global");
        else to_local(r, x.s, b, st);
        return;
    }
    if (k == Y_STRUCT && holds(r, t, H_RAW)) {
        int p = place(r, a), need = value(r, b, st), root = p ? root_of(r, p) : 0;
        if (!(p && root == p)) { use(r, x.a, st); if (x.k == E_AT) use(r, x.b, st); }
        int to = spot(r, a, &st->into);
        if (r->bad) return;
        if (!to && holds(r, t, H_PTR)) { oops_text(r, "changes a global with pointers"); return; }
        int s = p ? shown(r, p) : intern(r, "an element"), why = line_of(r, "", s, " was overwritten", 0, "");
        for (int i = 0; i < set_size(r, to); i++) kill(r, st, set_at(r, to, i), why);
        if (p) back_again(r, st, p, 1);
        if (p && root == p && !glob(r, root)) { if (set_has(r, need, p)) itself(r, p); map_set(&st->into, p, need); }
        else grow(r, st, to, need);
        return;
    }
    struct args as = {0};
    args_add(&as, a, 0); args_add(&as, b, 0); use_all(r, as, st, 0);
}

/* ---- statements */
static void outer(const struct reader *r, int x, struct ints *out)      /* as walk, but not what is in a switch */
{
    struct node n = nd(r, x);
    if (!x || n.k == S_SWITCH) return;
    ints_add(out, x);
    outer(r, n.a, out); outer(r, n.b, out); outer(r, n.c, out); outer(r, n.d, out);
    for (int i = 0; n.k != E_ITEM && i < n.n; i++) outer(r, r->kids.v[n.at + i], out);
}
static void same_arena(struct reader *r, int e, const struct seen *up OPT)      /* what is returned as FROM(x) is from x, wherever the variable got it */
{
    if (r->bad) return;
    e = strip(r, e);
    int f = r->fns.v[r->o.fn].t, want = with_type(r, f, W_FROM); struct node n = nd(r, e);
    struct map used = {0};
    names_only(r, want, &used);
    for (size_t i = 0; i < used.p.n; i++) if (map_has(&r->o.set_ids, used.p.v[i].k)) { oops_text(r, "the arena changes"); break; }
    map_free(used);
    if (r->bad) return;
    if (n.k == E_CAST) { same_arena(r, n.a, up); return; }
    if (n.k == E_IF) { same_arena(r, n.b, up); same_arena(r, n.c, up); return; }
    if (n.k == E_CALL) {
        int g = callee(r, e), have = r->bad ? -1 : with_type(r, g, W_FROM);
        if (r->bad) return;
        if (have > 0) {
            struct map m = {0}; struct type y = ty(r, g);
            for (int i = 0; i * 2 < y.nparams && i < n.n; i++) map_set(&m, r->kids.v[y.params + i * 2], r->kids.v[n.at + i]);
            have = subst(r, have, &m); map_free(m);
            if (same_expr(r, have, want, 0, 0)) return;
        }
        oops_text(r, "returns memory from another arena");
        return;
    }
    if (n.k != E_ID || !map_has(&r->o.types, n.s) || !is_ptr_type(r, var_type(r, n.s))) { oops_text(r, "returns memory from an unknown arena"); return; }
    if (was_seen(up, n.s)) return;
    int at = place_in(r, f, n.s);
    if (at >= 0) { int q = with_type(r, r->kids.v[ty(r, f).params + at + 1], W_FROM); if (q <= 0 || !same_expr(r, q, want, 0, 0)) { oops_text(r, "returns memory from an unknown arena"); return; } }
    struct ints all = {0}; struct seen s = {n.s, up};
    walk(r, r->fns.v[r->o.fn].body, &all);
    for (size_t i = 0; i < all.n && !r->bad; i++) { struct node y = nd(r, all.v[i]); if (y.k == E_SET && id_of(r, y.a) == n.s) same_arena(r, y.b, &s); else if (y.k == S_VAR && y.s == n.s && y.a) same_arena(r, y.a, &s); }
    free(all.v);
}
static int nameless(const struct reader *r, int v) { return !strncmp(say(r, v), "the (", 5); }      /* memory of a (type){...} */
static void leave(struct reader *r, size_t vis, size_t brk, size_t cont, struct state *st)      /* the end of a block: what points into its variables is dead, also where a break or goto left it */
{
    struct ints ended = {0}, why = {0};
    for (size_t i = vis; i < r->o.vis.n; i++) {
        int v = r->o.vis.v[i];
        if (map_has(&r->o.fixed, v) || is_ptr_type(r, var_type(r, v))) continue;
        int w = nameless(r, v) ? intern(r, "what it points into, a (type){...}, ended with its block") : line_of(r, "what it points into, ", v, ", ended with its block", 0, "");
        ints_add(&ended, v); ints_add(&why, w);
    }
    r->o.vis.n = vis;
    for (size_t k = 0; k < ended.n; k++) kill(r, st, ended.v[k], why.v[k]);
#define EACH_OF(list, from, field) \
    for (size_t i = from; ended.n && i < r->o.list.n; i++) { struct state x = TAKE(r->o.list.v[i] field); for (size_t k = 0; k < ended.n; k++) kill(r, &x, ended.v[k], why.v[k]); r->o.list.v[i] field = x; }
    EACH_OF(brk, brk, ) EACH_OF(cont, cont, ) EACH_OF(jumps, 0, .st)
    for (size_t k = 0; k < ended.n; k++) if (nameless(r, ended.v[k])) map_drop(&st->gone, ended.v[k]);      /* the next one is another one */
    free(ended.v); free(why.v);
}
static struct jump jump_now(struct reader *r, const struct state *st, int label) { struct jump j = {.st = state_copy(st), .label = label}; for (size_t i = 0; i < r->o.vis.n; i++) { int v = r->o.vis.v[i]; ints_add(&j.vis, v); } return j; }
static struct jump jump_copy(const struct jump *j) { struct jump x = {.st = state_copy(&j->st), .label = j->label}; for (size_t i = 0; i < j->vis.n; i++) ints_add(&x.vis, j->vis.v[i]); return x; }
static struct state arrives(struct reader *r, struct jump at)      /* a jump to here. What was declared on the way was never set there */
{
    int why = intern(r, "a jump can skip its declaration");
    for (size_t i = 0; i < r->o.vis.n; i++) { int v = r->o.vis.v[i], in = 0; for (size_t j = 0; j < at.vis.n; j++) in |= at.vis.v[j] == v; if (!in && !nameless(r, v)) map_set(&at.st.gone, v, why); }
    free(at.vis.v);
    return at.st;
}
static void returns(struct reader *r, int e, struct state *st)
{
    int f = r->fns.v[r->o.fn].t, to = ty(r, f).to, from = with_type(r, f, W_FROM), at = intern(r, "@"), ok = 0;
    if (from > 0) {
        int w = ids_in(r, from); size_t n = r->tmp.n;
        for (int i = 0; i < set_size(r, w); i++) { int x = line_of(r, "^", set_at(r, w, i), "", 0, ""), y = line_of(r, "~", set_at(r, w, i), "", 0, ""); ints_add(&r->tmp, x); ints_add(&r->tmp, y); }
        if (has_zero(r, from)) ints_add(&r->tmp, at);
        ok = set_keep(r, n);
    }
    if (real_kind(r, to) == Y_STRUCT && holds(r, to, H_RAW)) {
        int q = value(r, e, st);
        q = set_minus(r, q, ok);
        if (!q || r->bad) return;
        int m = set_at(r, q, 0), c = first_char(r, m), b = base_of(r, m);
        if (m == at) oops_text(r, "returns what a global owns: say so with FROM(0)");
        else if (c == '^' || c == '~') oops3(r, "returns something that needs ", b, ": say so with FROM", 0, "");
        else if (c == '!') oops_text(r, "returns a pointer to what is GUARDED");
        else oops3(r, "returns something that points into ", m, ", which ends here", 0, "");
        return;
    }
    if (is_ptr_type(r, to) && from >= 0) {
        use(r, e, st);
        if (r->bad) return;
        int i = r->i, dead = r->dead;
        same_arena(r, e, 0);
        if (!r->bad) return;
        int why = r->why, member = snd(r, from).k == E_MEM;
        r->bad = 0; r->dead = dead; r->i = i;
        if (!member) { int s = roots(r, e, &st->into); if (r->bad) return; s = set_minus(r, s, ok); if (real_part(r, s)) member = 1; }
        if (member) { r->bad = 1; r->why = why; r->i = (int)r->t.n - 1; return; }
        whole(r, e, st);
        if (!r->bad) { int me = r->fns.v[r->o.fn].name; map_set(&r->o.borrows, me, 1); }
        return;
    }
    if (is_ptr_type(r, to)) {
        if (holds(r, target(r, to), H_LENT) && !null(r, e)) {      /* of what came in owned the caller knows it */
            int q = inside(r, e, &st->into); struct type y = ty(r, f);
            for (int i = 0; i < y.nparams; i += 2) { int t = r->kids.v[y.params + i + 1]; if (noted(r, t, W_OWNED) || real_kind(r, t) == Y_STRUCT && holds(r, t, H_OWNED)) { int x = line_of(r, "~", r->kids.v[y.params + i], "", 0, ""); q = set_less(r, q, x); } }
            if (q) { oops_text(r, "returns memory that holds something borrowed"); return; }
        }
        consume(r, e, st, "returned", 0, "", 1);
        return;
    }
    use(r, e, st);
}
static void put_back(struct reader *r, const struct state *st)      /* what was taken out of a parameter has to be there again */
{
    for (size_t i = 0; i < st->gone.p.n && !r->bad; i++) {
        int q = st->gone.p.v[i].k;
        if (q < 0) continue;
        const char *s = say(r, q); size_t a = arrow(s, 0), n = strlen(s);
        if (a == n) continue;
        int top = part_of(r, q, 0, a);
        if (map_has(&r->o.lend, top)) oops3(r, "", st->gone.p.v[i].v, " and not put back", 0, "");
    }
}
static int is_empty_list(const struct reader *r, int e) { struct node n = nd(r, e); if (n.k != E_INIT || n.n != 1) return 0; struct node x = nd(r, r->kids.v[n.at]), z = nd(r, x.a); return !x.n && z.k == E_NUM && z.s == W_ZERO; }
static void declares(struct reader *r, struct node v, struct state *st)
{
    int k = real_kind(r, v.t), fixed = noted(r, v.t, W_STATIC), init = v.a; struct node i = nd(r, init);
    map_set(&r->o.types, v.s, v.t); map_drop(&r->o.fixed, v.s);
    if (fixed || k == Y_ARR && holds(r, v.t, H_PTR) && init && !is_empty_list(r, init)) {
        if (fixed) map_set(&r->o.fixed, v.s, 1);
        fresh(r, st, v.s); scope_add(r, v.s, v.t); ints_add(&r->o.vis, v.s);
        return;
    }
    if (k == Y_STRUCT && holds(r, v.t, H_RAW)) {
        scope_add(r, v.s, v.t);
        int need = 0;
        if (init && !is_empty_list(r, init)) { if (i.k == E_INIT) { i.k = E_LIT; i.t = v.t; init = make(r, i); } need = value(r, init, st); }
        if (r->bad) return;
        fresh(r, st, v.s); need = set_less(r, need, v.s); map_set(&st->into, v.s, need); ints_add(&r->o.vis, v.s);
        return;
    }
    if (init) {
        if (k == Y_PTR) to_local(r, v.s, init, st);
        else if (i.k == E_INIT) { struct ints sc = {0}; struct args a = {0}; scalars(r, i, &sc); for (size_t j = 0; j < sc.n; j++) args_add(&a, sc.v[j], 0); free(sc.v); use_all(r, a, st, 0); }
        else use(r, init, st);
    }
    scope_add(r, v.s, v.t); ints_add(&r->o.vis, v.s);
    if (!init || k != Y_PTR) fresh(r, st, v.s);
}
static void check(struct reader *r, int s, struct state *st);
static void show_state(const struct reader *r, const struct state *st)
{
    printf("S %d", nd(r, r->o.w).line);
    if (st->dead) { printf(" never\n"); return; }
    for (size_t i = 0; i < st->gone.p.n; i++) if (st->gone.p.v[i].k >= 0) printf(" [%s %s]", say(r, st->gone.p.v[i].k), say(r, st->gone.p.v[i].v));
    for (size_t i = 0; i < st->into.p.n; i++) if (st->into.p.v[i].k >= 0 && st->into.p.v[i].v) { printf(" %s:", say(r, st->into.p.v[i].k)); for (int j = 0; j < set_size(r, st->into.p.v[i].v); j++) printf("%s,", say(r, set_at(r, st->into.p.v[i].v, j))); }
    putchar('\n');
}
static void check_(struct reader *r, int s, struct state *st);
/* For C this is a block, with or without { }: a (type){...} in it ends here. itself: s is the statement that is one */
static void check_block(struct reader *r, int s, struct state *st, int itself)
{
    size_t vis = r->o.vis.n, brk = r->o.brk.n, cont = r->o.cont.n;
    if (r->bad) return;
    scope_open(r);
    if (itself) { if (deeper(r)) check_(r, s, st); r->deep--; } else check(r, s, st);
    int dead = st->dead;
    if (dead) state_clear(st);
    leave(r, vis, brk, cont, st); scope_close(r);
    st->dead = dead;
}
static void check_loop(struct reader *r, int at, struct state *st)      /* round and round, until nothing new comes out of it */
{
    struct node n = nd(r, at); int body = n.k == S_FOR ? n.d : n.b, cond = n.k == S_FOR ? n.b : n.a, step = n.k == S_FOR ? n.c : 0, ok = 0;
    size_t vis = r->o.vis.n, brk = r->o.brk.n, cont = r->o.cont.n, brk0 = r->o.brk0, cont0 = r->o.cont0;
    if (n.k != S_DO) scope_open(r);
    if (n.k == S_FOR) { check(r, n.a, st); if (st->dead) state_clear(st); }
    r->o.brk0 = brk; r->o.cont0 = cont;
    struct state now = state_copy(st), out = {.dead = 1};
    for (int k = 0; k < 200 && !ok && !r->bad; k++) {
        states_cut(&r->o.brk, brk); states_cut(&r->o.cont, cont);
        struct state b = state_copy(&now);
        if (n.k != S_DO) {
            if (cond && snd(r, cond).k == E_NUM) { struct num x = fold(r, cond); if (x.ok && x.v) cond = 0; }
            if (cond) use(r, cond, &b);
        }
        struct state a = state_copy(&b);
        check_block(r, body, &a, 0);
        for (size_t i = cont; i < r->o.cont.n; i++) { struct state c = state_copy(&r->o.cont.v[i]); state_join(r, &a, c); }
        if (!a.dead && n.k == S_DO) { r->o.w = at; use(r, cond, &a); }
        if (!a.dead && step) { r->o.w = at; use(r, step, &a); }
        struct state next = state_copy(st), more = state_copy(&a);
        state_join(r, &next, more);
        ok = state_same(&next, &now);
        state_put(&now, next);
        if (n.k == S_DO) { state_put(&out, a); state_free(b); }
        else { state_free(a); if (!cond) { b.dead = 1; } state_put(&out, b); }
    }
    if (!ok) oops_text(r, "a loop that does not settle");
    for (size_t i = brk; i < r->o.brk.n; i++) { struct state c = state_copy(&r->o.brk.v[i]); state_join(r, &out, c); }
    states_cut(&r->o.brk, brk); states_cut(&r->o.cont, cont);
    r->o.brk0 = brk0; r->o.cont0 = cont0;
    state_free(now); state_put(st, out);
    if (n.k != S_DO) { leave(r, vis, brk, cont, st); scope_close(r); }
}
static void check_(struct reader *r, int s, struct state *st)      /* one statement. st: the state before, and then after it */
{
    struct node n = nd(r, s);
    switch (n.k) {
    case S_BLOCK: {
        size_t vis = r->o.vis.n, brk = r->o.brk.n, cont = r->o.cont.n;
        scope_open(r);
        for (int i = 0; i < n.n && !r->bad; i++) check(r, r->kids.v[n.at + i], st);
        int dead = st->dead;
        if (dead) state_clear(st);
        leave(r, vis, brk, cont, st); scope_close(r);
        st->dead = dead;
        return;
    }
    case S_DECL: for (int i = 0; i < n.n && !r->bad; i++) declares(r, nd(r, r->kids.v[n.at + i]), st); return;
    case S_EXPR: {
        use(r, n.a, st);
        int e = strip(r, n.a);
        if (r->bad || nd(r, e).k != E_CALL) return;
        int d = direct(r, e), f = d ? map_get(&r->fn, d) : -1;
        if (knows(r, e, W_F_EXIT) || knows(r, e, W_F_ABORT) || f >= 0 && r->fns.v[f].stops) st->dead = 1;
        return;
    }
    case S_IF: {
        use(r, n.a, st);
        struct state a = state_copy(st);
        check_block(r, n.b, &a, 0);
        if (n.c) check_block(r, n.c, st, 0);
        struct state b = state_take(st);
        state_join(r, &a, b); state_put(st, a);
        return;
    }
    case S_WHILE: case S_DO: case S_FOR: check_loop(r, s, st); return;
    case S_SWITCH: {
        use(r, n.a, st);
        struct node b = nd(r, n.b); struct ints all = {0}; int other = 0, bad = b.k != S_BLOCK;
        for (int i = 0; !bad && i < b.n; i++) { struct node x = nd(r, r->kids.v[b.at + i]); if (x.k == S_CASE) other |= !x.a; else outer(r, r->kids.v[b.at + i], &all); }
        for (size_t i = 0; i < all.n; i++) bad |= nd(r, all.v[i]).k == S_CASE;
        free(all.v);
        if (bad) { oops_text(r, "a case inside a block"); return; }
        size_t brk = r->o.brk.n, brk0 = r->o.brk0; struct jump j = jump_now(r, st, 0); struct state a = {0};
        r->o.brk0 = brk;
        jumps_add(&r->o.entries, j);
        check(r, n.b, &a);
        if (other) st->dead = 1;
        state_join(r, st, a);
        for (size_t i = brk; i < r->o.brk.n; i++) { struct state c = state_copy(&r->o.brk.v[i]); state_join(r, st, c); }
        states_cut(&r->o.brk, brk); jumps_cut(&r->o.entries, r->o.entries.n - 1); r->o.brk0 = brk0;
        return;
    }
    case S_CASE: {
        if (!r->o.entries.n) { oops_text(r, "a case outside a switch"); return; }
        size_t last = r->o.entries.n - 1; struct jump j = jump_copy(&r->o.entries.v[last]); struct state q = arrives(r, j);
        state_join(r, st, q);
        return;
    }
    case S_BREAK: { struct state c = state_copy(st); states_add(&r->o.brk, c); st->dead = 1; return; }
    case S_CONTINUE: { struct state c = state_copy(st); states_add(&r->o.cont, c); st->dead = 1; return; }
    case S_GOTO: { struct jump j = jump_now(r, st, n.s); jumps_add(&r->o.jumps, j); st->dead = 1; return; }
    case S_LABEL:
        for (size_t i = 0; i < r->o.jumps.n; i++) if (r->o.jumps.v[i].label == n.s) { struct jump j = jump_copy(&r->o.jumps.v[i]); struct state q = arrives(r, j); state_join(r, st, q); }
        return;
    case S_RETURN: if (n.a) returns(r, n.a, st); if (!r->bad) put_back(r, st); st->dead = 1; return;
    default: return;
    }
}
static void check(struct reader *r, int s, struct state *st)
{
    if (r->bad) return;
    r->o.w = s;
    if (st->dead) state_clear(st);
    int k = nd(r, s).k;
    if (k == S_IF || k == S_DO || k == S_SWITCH) check_block(r, s, st, 1);
    else { if (deeper(r)) check_(r, s, st); r->deep--; }
    if (r->o.trace && !r->bad) show_state(r, st);
}
static void owners_clear(struct reader *r)
{
    map_clear(&r->o.own); map_clear(&r->o.types); map_clear(&r->o.fixed); map_clear(&r->o.lend); map_clear(&r->o.firm); map_clear(&r->o.into); map_clear(&r->o.set_ids); map_clear(&r->o.aimed);
    r->o.sets.n = 0; r->o.pool.n = 0; r->o.vis.n = 0; r->o.ends.n = 0; r->o.brk0 = 0; r->o.cont0 = 0;
    states_cut(&r->o.brk, 0); states_cut(&r->o.cont, 0); jumps_cut(&r->o.jumps, 0); jumps_cut(&r->o.entries, 0);
}
static void owners_free(struct owner o)      /* after owners_clear */
{
    map_free(o.own); map_free(o.types); map_free(o.fixed); map_free(o.lend); map_free(o.firm); map_free(o.into); map_free(o.set_ids); map_free(o.aimed); map_free(o.touch); map_free(o.loose); map_free(o.borrows);
    free(o.sets.v); free(o.pool.v); free(o.vis.v); free(o.ends.v); free(o.brk.v); free(o.cont.v); free(o.jumps.v); free(o.entries.v);
}
static void aim(struct reader *r, int e) { struct node n = snd(r, e); while (n.k == E_MEM) n = snd(r, n.a); if (n.k == E_ID) map_set(&r->o.aimed, n.s, 1); }
/* What the function number f assigns, and main() with the length of argv. Its body has to be there: fns.v[f].body. */
static void begin_fn(struct reader *r, int f)
{
    struct ints all = {0}; struct fn x = r->fns.v[f]; struct type y = ty(r, x.t);
    owners_clear(r); r->o.fn = f;
    walk(r, x.body, &all);
    for (size_t i = 0; i < all.n; i++) { struct node n = nd(r, all.v[i]); int v = n.k == E_SET || n.k == E_POST || is_step(n) ? id_of(r, n.a) : 0; if (v) map_set(&r->o.set_ids, v, 1); }
    for (size_t i = 0; i < all.n; i++) {
        struct node n = nd(r, all.v[i]);
        if (n.k == E_UN && n.s == W_AND) aim(r, n.a);
        if (n.k == E_CALL && id_of(r, n.a) == W_N_TAKE) for (int j = 0; j < n.n; j++) aim(r, r->kids.v[n.at + j]);
    }
    free(all.v);
    if (x.name == W_MAIN && y.nparams == 4 && real_kind(r, r->kids.v[y.params + 3]) == Y_PTR && !map_has(&r->o.set_ids, r->kids.v[y.params])) {
        struct type q = ty(r, r->kids.v[y.params + 3]); size_t from = r->tmp.n; int count = leaf(r, E_ID, r->kids.v[y.params]);
        ints_add(&r->tmp, W_COUNT); ints_add(&r->tmp, count);
        q.notes = keep(r, from); q.nnotes = 2; q.twin = 0;
        int t = type_new(r, q);
        r->kids.v[y.params + 3] = t;
    }
}
static int given_by_system(struct reader *r, struct type y)      /* the system calls main(), and nobody checks that: only what it really gives. begin_fn has added COUNT(argc) */
{
    if (y.nparams != 0 && y.nparams != 4 && y.nparams != 6) return 0;
    for (int i = 0; i < y.nparams; i += 2) {
        int t = r->kids.v[y.params + i + 1]; struct type q = ty(r, t), in = ty(r, real(r, t));
        if (!i) { if (q.nnotes || in.nnotes || in.k != Y_INT || real_text(r, t) != W_INT) return 0; continue; }
        if (in.k != Y_PTR || real_kind(r, in.to) != Y_PTR || !is_char(r, ty(r, real(r, in.to)).to)) return 0;
        struct type each = ty(r, in.to);
        for (int j = 0; j < each.nnotes; j += 2) if (r->kids.v[each.notes + j] != W_TEXT) return 0;
        for (int j = 0; j < q.nnotes; j += 2) {
            if (i != 2 || r->kids.v[q.notes + j] != W_COUNT) return 0;
            struct node c = snd(r, r->kids.v[q.notes + j + 1]);
            if (c.k != E_ID || c.s != r->kids.v[y.params]) return 0;
        }
    }
    return 1;
}
static void owners(struct reader *r, int f)      /* checks the function number f; r->bad says what is wrong */
{
    struct fn x = r->fns.v[f]; struct type y = ty(r, x.t); struct ints all = {0}; struct state st = {0}; struct map labels = {0};
    r->o.w = x.body;
    if (x.name == W_MAIN && !given_by_system(r, y)) oops_text(r, "main() has to be  int main(void)  or  int main(int argc, char **argv)  without other notes");
    walk(r, x.body, &all);
    for (size_t i = 0; i < all.n && !r->bad; i++) {
        struct node n = nd(r, all.v[i]);
        if (n.k == S_LABEL) map_set(&labels, n.s, 1);
        if (n.k == S_GOTO && map_has(&labels, n.s)) { r->o.w = all.v[i]; oops_text(r, "a goto backwards"); }
    }
    free(all.v); map_free(labels);
    scope_clear(r); scope_open(r);
    for (int i = 0; i < y.nparams; i += 2) {
        int p = r->kids.v[y.params + i], t = r->kids.v[y.params + i + 1], own = noted(r, t, W_OWNED), k = real_kind(r, t), in = with_type(r, t, W_K_INTO);
        scope_add(r, p, t); map_set(&r->o.types, p, t);
        if (own) map_set(&r->o.own, p, 1);
        if (k == Y_PTR && !own && !map_has(&r->o.set_ids, p)) { map_set(&r->o.firm, p, 1); if (!is_const(r, ty(r, real(r, t)).to) && !noted(r, t, W_COUNT)) map_set(&r->o.lend, p, 1); }
        if (in > 0) { int s = ids_in(r, in); map_set(&r->o.into, p, s); }
        if (k == Y_PTR && (!own || holds(r, target(r, t), H_LENT)) || k == Y_STRUCT && holds(r, t, H_LENT)) { int up = k == Y_PTR && !own ? up_of(r, p) : 0, in_it = line_of(r, "~", p, "", 0, ""), s = set_add(r, up, in_it); map_set(&st.into, p, s); }
    }
    check(r, x.body, &st);
    if (!st.dead && !r->bad) {
        put_back(r, &st);
        if (real_kind(r, y.to) != Y_VOID && x.name != W_MAIN && !x.stops && holds(r, y.to, H_RAW)) oops_text(r, "the function can end without return");
    }
    state_free(st);
}

/* The functions that may reach a global or static that owns memory, themselves or through others: r->o.touch, which may have some already */
static void touching(struct reader *r)
{
    struct map heavy = {0}; struct ints words = {0}, at = {0};      /* the words of function i: from at[i] to at[i + 1] */
    for (size_t i = 0; i < r->globals.p.n; i++) if (r->globals.p.v[i].k >= 0 && holds(r, r->globals.p.v[i].v, H_MINE)) map_set(&heavy, r->globals.p.v[i].k, 1);
    int w_struct = intern(r, "struct "), w_union = intern(r, "union ");
    for (size_t f = 0; f < r->fns.n; f++) {
        struct fn x = r->fns.v[f]; int from = (int)words.n;
        ints_add(&at, from);
        if (!x.body || map_get(&r->fn, x.name) != (int)f || map_has(&r->lib, x.name) && r->t.v[x.brace].sys) continue;
        for (int i = x.brace, d = 0;; i++) {
            struct tok k = r->t.v[i];
            if (k.k == T_ID) { ints_add(&words, k.v); if (map_has(&heavy, k.v)) map_set(&r->o.touch, x.name, 1); }
            if (k.v == W_STATIC && k.k == T_ID)      /* a static local: is it of a kind that owns? */
                for (int j = i; r->t.v[j].v != W_SEMI && r->t.v[j].v != W_SET && r->t.v[j].k != T_END; j++) {
                    int w = r->t.v[j].v, a = line_of(r, "", w_struct, "", w, ""), b = line_of(r, "", w_union, "", w, ""), t = map_get(&r->typedefs, w), yes = w == W_N_OWNED;
                    if (!yes && shape_of(r, a) >= 0) yes = holds(r, plain(r, Y_STRUCT, a), H_MINE);
                    if (!yes && shape_of(r, b) >= 0) yes = holds(r, plain(r, Y_UNION, b), H_MINE);
                    if (!yes && t >= 0) yes = holds(r, t, H_MINE);
                    if (yes) map_set(&r->o.touch, x.name, 1);
                }
            d += (k.v == W_LCUR && k.k != T_STR) - (k.v == W_RCUR && k.k != T_STR);
            if (!d || k.k == T_END) break;
        }
    }
    int end = (int)words.n, more = 1;
    ints_add(&at, end);
    while (more) {
        more = 0;
        for (size_t f = 0; f < r->fns.n; f++) {
            int name = r->fns.v[f].name;
            if (map_has(&r->o.touch, name)) continue;
            for (int i = at.v[f]; i < at.v[f + 1]; i++) if (map_has(&r->o.touch, words.v[i])) { map_set(&r->o.touch, name, 1); more = 1; break; }
        }
    }
    map_free(heavy); free(words.v); free(at.v);
}

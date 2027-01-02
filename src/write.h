/* Writes a function out again as plain C, with a check wherever something may go wrong. GCC then drops the checks that can never fail.
 * All text here is a word: its number. CK_(i, n, k), NEED_(c, k) and the like are the checks; k is the place in the log, which says what it was. */

/* ---- text */
struct ids { int v[8]; };
static int fill(struct reader *r, const char *f TEXT, struct ids x)      /* f with the words in the place of each $ */
{
    if (r->bad) return 0;
    struct text t = {0}; int k = 0; size_t n = strlen(f);
    for (size_t i = 0; i < n; i++) if (f[i] == '$') { put(&t, say(r, x.v[k])); k++; } else text_add(&t, f[i]);
    int id = name_of(&r->names, &t);
    free(t.v);
    return id;
}
#define FILL(f, ...) fill(r, f, (struct ids){{__VA_ARGS__}})
static int join(struct reader *r, size_t from, const char *sep TEXT)      /* the words at the end of tmp as one */
{
    struct text t = {0};
    for (size_t i = from; i < r->tmp.n; i++) { if (i > from) put(&t, sep); put(&t, say(r, r->tmp.v[i])); }
    r->tmp.n = from;
    int id = name_of(&r->names, &t);
    free(t.v);
    return id;
}
static void wrong(struct reader *r, const char *a TEXT, int x, const char *b TEXT, int y, const char *c TEXT) { if (r->bad) return; int id = line_of(r, a, x, b, y, c); no_name(r, "", id); }
static int plus(struct reader *r, int name, const char *end TEXT) { return line_of(r, "", name, end, 0, ""); }

/* ---- types */
static int code(struct reader *r, int e);
static int code_plain(struct reader *r, int e) { int old = r->w.bare; r->w.bare = 1; int x = code(r, e); r->w.bare = old; return x; }      /* without checks */
static int spelled(struct reader *r, int t, int name)      /* a declaration of name */
{
    struct type y = ty(r, t);
    if (r->bad) return 0;
    if (y.k == Y_PTR) { int in = FILL(y.fixed ? "*const $" : "*$", name); return spelled(r, y.to, in); }
    if (y.k == Y_STRUCT && map_has(&r->entries, y.text)) { struct type p = ty(r, map_get(&r->entries, y.text)); int in = FILL(y.fixed ? "*const $" : "*$", name); return spelled(r, p.to, in); }
    if (y.k == Y_FUNC && !y.text) {
        struct type f = ty(r, y.to); size_t from = r->tmp.n; int left = FILL(y.fixed ? "(*const $)(" : "(*$)(", name);
        for (int i = 1; i < f.nparams; i += 2) { int q = spelled(r, r->kids.v[f.params + i], W_NONE); ints_add(&r->tmp, q); }
        int in = f.nparams ? join(r, from, ", ") : W_VOID;
        in = FILL("$$)", left, in);
        return spelled(r, f.to, in);
    }
    if (y.k == Y_ARR) {
        int in = first_char(r, name) == '*' ? FILL("($)", name) : name, n = y.size ? code_plain(r, y.size) : W_NONE;
        in = FILL("$[$]", in, n);
        return spelled(r, y.to, in);
    }
    if (first_char(r, y.text) == '<' || y.k == Y_FN) { no(r, "a type without a name"); return 0; }
    return FILL(y.fixed ? "const $ $" : "$ $", y.text, name);
}
static int spelled_as(struct reader *r, int t, const char *name TEXT) { int id = intern(r, name); return spelled(r, t, id); }
static int pointer(struct reader *r, int t) { return ptr_to(r, ty(r, real(r, t)).to); }      /* the same pointer without its notes */
static int simple_type(struct reader *r, int t, int fixed) { struct type y = ty(r, t); return type_new(r, (struct type){.k = y.k, .to = y.to, .text = y.text, .fixed = fixed}); }
static int struct_type(struct reader *r, int t) { struct type y = ty(r, t); int k = y.k == Y_NAMED ? Y_NAMED : real_kind(r, t); return type_new(r, (struct type){.k = k, .text = y.text}); }
static int kind_at(struct reader *r, int e) { int t = typ(r, e); return r->bad ? 0 : real_kind(r, t); }
static int to_of(struct reader *r, int t) { return ty(r, real(r, t)).to; }
static int is_system(struct reader *r, int t) { int n = real_text(r, t), s = intern(r, "system type"); return begins(r, n, s, ""); }
static int shares_(struct reader *r, int t, const struct seen *up OPT)      /* has a mutex, an _Atomic or something GUARDED in it */
{
    if (r->deep > DEEP) { give_up(r, "a type that is too deep"); return 1; }
    if (is_mutex(r, t) || noted_any(r, t, W_ATOM) || noted_any(r, t, W_GUARDED)) return 1;
    struct type y = ty(r, real(r, t)); struct seen s = {y.text, up}; int yes = 0;
    r->deep++;
    if (y.k == Y_ARR) yes = shares_(r, y.to, up);
    else if ((y.k == Y_STRUCT || y.k == Y_UNION) && !was_seen(up, y.text)) {
        struct members m = inside_of(r, y.text);
        for (int i = 1; !yes && i < m.n; i += 2) yes = shares_(r, r->kids.v[m.at + i], &s);
    }
    r->deep--;
    return yes;
}
static int shares(struct reader *r, int t) { return shares_(r, t, 0); }
static int not_guarded(struct reader *r, int t)
{
    struct type y = ty(r, t); size_t from = r->tmp.n;
    for (int i = 0; i < y.nnotes; i += 2) { int k = r->kids.v[y.notes + i], v = r->kids.v[y.notes + i + 1]; if (k != W_GUARDED) tmp_pair(r, from, k, v); }
    y.nnotes = (int)(r->tmp.n - from); y.notes = keep(r, from); y.twin = 0;
    return type_new(r, y);
}
static int shrinks(struct reader *r, int t)      /* a struct with something that STAYS */
{
    struct type y = ty(r, real(r, t));
    if (y.k != Y_STRUCT) return 0;
    struct members m = inside_of(r, y.text); int yes = 0;
    if (!deeper(r)) { r->deep--; return 0; }
    for (int i = 1; !yes && i < m.n; i += 2) { int q = r->kids.v[m.at + i]; yes = noted(r, q, W_STAYS) || shrinks(r, q); }
    r->deep--;
    return yes;
}

/* ---- the notes of members */
static int in_union(struct reader *r, int e) { struct node n = nd(r, e); return n.k == E_MEM && kind_at(r, n.a) == Y_UNION; }
/* ---- rows. In int *COUNT(m) *a the pointer a says K_ROWS(m), and each entry COUNT(ROW): NULL, or at least that long. Where the length of a row is not known here, that is an error. */
static int long_rows(struct reader *r, int t)      /* t is an entry with such a COUNT */
{
    struct type y = ty(r, real(r, t)); int in = y.k == Y_STRUCT ? map_get(&r->entries, y.text) : -1, c = in > 0 ? with_type(r, in, W_COUNT) : -1;
    return c > 0 && snd(r, c).k == E_ID && snd(r, c).s == W_ROW;
}
static int about(struct reader *r, int c, int e);
static int rows_of(struct reader *r, int e)      /* how long the rows are where e points. -1: all of them are NULL. 0: not known */
{
    if (r->bad) return 0;
    e = strip(r, e); struct node n = nd(r, e);
    if (null(r, e)) return -1;
    if (n.k == E_ID && map_has(&r->w.temps, n.s)) return rows_of(r, map_get(&r->w.temps, n.s));
    if (n.k == E_ID && map_has(&r->w.rows, n.s)) return map_get(&r->w.rows, n.s);
    if (n.k == E_ID) { int t = scope_get(r, n.s), c = t ? with_type(r, t, W_K_ROWS) : 0; return c > 0 ? c : 0; }
    if (n.k == E_MEM) { int t = typ(r, e), c = r->bad || in_union(r, e) ? 0 : with_type(r, t, W_K_ROWS); return c > 0 ? about(r, c, e) : 0; }
    if (n.k == E_CAST || n.k == E_BIN && n.s == W_ADD) return rows_of(r, n.a);
    if (n.k == E_UN && n.s == W_AND) { struct node x = snd(r, n.a); return x.k == E_AT ? rows_of(r, x.a) : 0; }
    if (n.k == E_IF) {
        int a = rows_of(r, n.b), b = rows_of(r, n.c);
        if (!a || !b) return 0;
        return a < 0 ? b : b < 0 || same_expr(r, a, b, 0, 0) ? a : make(r, (struct node){.k = E_IF, .a = n.a, .b = a, .c = b});
    }
    if (n.k != E_CALL) return 0;
    if (knows(r, e, W_F_MALLOC) || knows(r, e, W_F_CALLOC)) return -1;
    if (knows(r, e, W_F_REALLOC) || knows(r, e, W_N_TAKE)) return rows_of(r, arg(r, n, 0));
    int f = callee(r, e), c = r->bad ? 0 : with_type(r, f, W_K_ROWS); struct type y = ty(r, f); struct map m = {0};
    if (c <= 0) return 0;
    for (int i = 0; i * 2 < y.nparams && i < n.n; i++) map_set(&m, r->kids.v[y.params + i * 2], r->kids.v[n.at + i]);
    c = subst(r, c, &m);
    map_free(m);
    return c;
}
static int steady_row(struct reader *r, int c)      /* nothing in this function can change the number c */
{
    struct ints all = {0}; int ok = 1;
    walk(r, c, &all);
    for (size_t i = 0; i < all.n && ok; i++) {
        struct node n = nd(r, all.v[i]); int t = n.k == E_ID ? scope_get(r, n.s) : 0, g = n.k == E_ID && !t ? map_get(&r->globals, n.s) : -1;
        if (n.k == E_ID) ok = t ? real_kind(r, t) == Y_INT && !map_has(&r->o.set_ids, n.s) && !map_has(&r->o.aimed, n.s) : map_has(&r->enums, n.s) || g >= 0 && ty(r, real(r, g)).fixed && real_kind(r, g) == Y_INT;
        else ok = n.k == E_NUM || n.k == E_CHR || n.k == E_PAR || n.k == E_BIN || n.k == E_SIZET || n.k == E_CAST;
    }
    free(all.v);
    return ok;
}
static void same_row(struct reader *r, int c) { if (c > 0 && !r->bad && !steady_row(r, c)) no(r, "the length of a row may only name numbers that do not change in the function: copy it to a const int first"); }
static int need(struct reader *r, int c, const char *key TEXT, int name, int node); static int code(struct reader *r, int e);
static int row_fit(struct reader *r, int want, int e, int exact)      /* what has to be true for the rows of e to go where they are `want` long. 0: nothing */
{
    if (r->bad || want <= 0) return 0;
    int x = strip(r, e), k = rows_of(r, x);
    if (r->bad || k < 0) return 0;
    if (!k) { no(r, "how long the rows are is not known here: it takes a list from malloc, or one whose entries have a COUNT too"); return 0; }
    while (nd(r, x).k == E_CAST || nd(r, x).k == E_ID && map_has(&r->w.temps, nd(r, x).s)) { int in = nd(r, x).k == E_CAST ? nd(r, x).a : map_get(&r->w.temps, nd(r, x).s); x = strip(r, in); }
    if (nd(r, x).k == E_CALL && !knows(r, x, W_F_REALLOC) && !knows(r, x, W_N_TAKE) && !steady_row(r, k)) { no(r, "the length of a row goes to a function that makes the list: it may only name numbers that do not change here. Copy it to a const int first"); return 0; }
    if (same_expr(r, k, want, 0, 0)) return 0;
    int a = code(r, k), b = code(r, want), q = FILL(exact ? "(size_t)($) == (size_t)($)" : "(size_t)($) >= (size_t)($)", a, b);
    return need(r, q, "rows", 0, e);
}
static int is_row(struct reader *r, int x)      /* the list that x says the length of the rows of */
{
    struct node n = nd(r, x);
    if (r->bad || n.k != E_MEM) return 0;
    int t = typ(r, n.a); struct members m = members(r, t);
    for (int i = 0; i < m.n && !r->bad; i += 2) { int c = with_type(r, r->kids.v[m.at + i + 1], W_K_ROWS); if (c > 0 && snd(r, c).s == n.s) return r->kids.v[m.at + i]; }
    return 0;
}
static int length(struct reader *r, int e);
static int row_change(struct reader *r, int x)      /* x becomes w_: it gets smaller, or all rows are NULL */
{
    struct node n = nd(r, x); size_t from = r->tmp.n;
    if (r->bad || n.k != E_MEM) return 0;
    int t = typ(r, n.a); struct members m = members(r, t);
    for (int i = 0; i < m.n && !r->bad; i += 2) {
        int c = with_type(r, r->kids.v[m.at + i + 1], W_K_ROWS);
        if (c <= 0 || snd(r, c).s != n.s) continue;
        int p = pairs_of(r, E_MEM, r->kids.v[m.at + i], n.a, 0), l = length(r, p), g = code(r, p), old = code(r, x), q = FILL("(size_t)w_ <= (size_t)($) || BARE_($, $)", old, g, l);
        q = need(r, q, "rowlen", 0, x); q = FILL("$;", q);
        ints_add(&r->tmp, q);
    }
    if (r->tmp.n == from || r->bad) { r->tmp.n = from; return 0; }
    return join(r, from, " ");
}
static void member_map(struct reader *r, int own, struct map *out)      /* what the names in a note stand for: members of this struct */
{
    int t = typ(r, own); struct members m = members(r, t);
    if (r->bad) return;
    if (long_rows(r, t)) {
        struct node p = snd(r, own); int k = p.k == E_AT || p.k == E_UN && p.s == W_MUL ? rows_of(r, p.a) : p.k == E_ID ? r->w.row : 0;
        if (k > 0) map_set(out, W_ROW, k); else if (!r->bad) no(r, "how long this row is is not known here");
    }
    for (int i = 0; i < m.n; i += 2) { int name = r->kids.v[m.at + i], e = pairs_of(r, E_MEM, name, own, 0); map_set(out, name, e); }
}
static int about(struct reader *r, int c, int e)      /* the note c of the member e, about this very struct, or about the one that the union is in */
{
    int own = in_union(r, e) ? strip(r, nd(r, e).a) : e; struct node n = nd(r, own); struct map m = {0};
    if (n.k != E_MEM) no(r, "a union by itself");
    if (!r->bad) member_map(r, n.a, &m);
    int x = r->bad ? 0 : subst(r, c, &m);
    map_free(m);
    return x;
}
static int parted(const struct reader *r, int a, int b)      /* a and b never hold both: k == 1 and k == 2, or x and !x */
{
    struct node x = snd(r, a), y = snd(r, b);
    if (x.k == E_BIN && x.s == W_LAND) return parted(r, x.a, b) || parted(r, x.b, b);
    if (y.k == E_BIN && y.s == W_LAND) return parted(r, a, y.a) || parted(r, a, y.b);
    if (x.k == E_UN && x.s == W_NOT && same_expr(r, x.a, b, 0, 0) || y.k == E_UN && y.s == W_NOT && same_expr(r, a, y.a, 0, 0)) return 1;
    if (x.k != E_BIN || y.k != E_BIN || !same_expr(r, x.a, y.a, 0, 0)) return 0;
    if (x.s == W_EQ && y.s == W_NE || x.s == W_NE && y.s == W_EQ) return same_expr(r, x.b, y.b, 0, 0);
    struct num p = fold(r, x.b), q = fold(r, y.b);
    return x.s == W_EQ && y.s == W_EQ && p.ok && q.ok && !p.neg && !q.neg && p.v >> 31 == 0 && q.v >> 31 == 0 && p.v != q.v;
}
static int when_of(struct reader *r, int e)      /* when the member e of a union is what is in it, and no other member with pointers or beside pointers is */
{
    int t = typ(r, e), c = r->bad ? 0 : with_type(r, t, W_WHEN); struct node n = nd(r, e);
    int u = r->bad ? 0 : typ(r, n.a); struct members m = members(r, u);
    if (r->bad) return 0;
    int all = c, raw = holds(r, t, H_RAW);
    for (int i = 0; i < m.n; i += 2) {
        int q = r->kids.v[m.at + i + 1], d = with_type(r, q, W_WHEN);
        if (r->kids.v[m.at + i] == n.s || !raw && !holds(r, q, H_RAW) || parted(r, c, d)) continue;
        int in = make(r, (struct node){.k = E_PAR, .a = d}), not = make(r, (struct node){.k = E_UN, .s = W_NOT, .a = in}), had = make(r, (struct node){.k = E_PAR, .a = all});
        all = make(r, (struct node){.k = E_BIN, .s = W_LAND, .a = had, .b = not});
    }
    return about(r, all, e);
}
static int has_name(const struct reader *r, int e, int name) { struct map m = {0}; names_only(r, e, &m); int yes = map_has(&m, name); map_free(m); return yes; }
static void counted(struct reader *r, int e, struct ints *out)      /* the pointers that e is the length of */
{
    struct node x = snd(r, e);
    if (x.k != E_MEM) return;
    int t = typ(r, x.a); struct members m = members(r, t);
    if (r->bad) return;
    for (int i = 0; i < m.n; i += 2) { int name = r->kids.v[m.at + i], c = with_type(r, r->kids.v[m.at + i + 1], W_COUNT); if (c > 0 && has_name(r, c, x.s)) ints_add(out, name);
        struct type u = ty(r, real(r, r->kids.v[m.at + i + 1])); struct members z = {0};
        if (u.k == Y_UNION) z = inside_of(r, u.text);
        for (int j = 1; j < z.n; j += 2) { int d = with_type(r, r->kids.v[z.at + j], W_COUNT); if (d > 0 && has_name(r, d, x.s)) { ints_add(out, name); break; } }      /* the union, for a pointer in it */
    }
}
static int limits_some(struct reader *r, int e)      /* the member with an ATMOST that e is in, or 0 */
{
    struct node x = snd(r, e);
    if (x.k != E_MEM || in_union(r, e)) return 0;
    int t = typ(r, x.a); struct members m = members(r, t);
    for (int i = 0; i < m.n && !r->bad; i += 2) { int c = with_type(r, r->kids.v[m.at + i + 1], W_K_ATMOST); if (c > 0 && has_name(r, c, x.s)) return r->kids.v[m.at + i]; }
    return 0;
}
static int in_flux(const struct reader *r, int e)      /* a member of the struct that is changing: what goes together is looked at when all of it has changed */
{
    struct node x = snd(r, e);
    return r->w.flux && x.k == E_MEM && same_expr(r, strip(r, x.a), r->w.flux, 0, 0);
}
static int is_count(struct reader *r, int e) { struct ints l = {0}; counted(r, e, &l); int x = l.n ? l.v[0] : 0; free(l.v); return x; }      /* the first of them, or 0 */
static void apart(struct reader *r, int a, int b)
{
    struct map c = {0}, n = {0}; int clash = 0;
    if (!r->bad) changed(r, b, &c);
    if (c.p.n) names(r, a, &n);
    clash = map_has(&c, W_MUL);
    for (size_t i = 0; i < n.p.n; i++) clash |= map_has(&c, n.p.v[i].k);
    map_free(c); map_free(n);
    if (clash) no(r, "a length changes in the expression that uses it");
}
static int tag_of(struct reader *r, int e)      /* the union that this member says something about */
{
    int x = strip(r, e); struct node n = nd(r, x);
    if (n.k != E_MEM || in_union(r, x) || r->bad) return 0;
    int t = typ(r, n.a); struct members m = members(r, t);
    if (r->bad) return 0;
    for (int i = 0; i < m.n; i += 2) {
        struct type u = ty(r, real(r, r->kids.v[m.at + i + 1]));
        if (u.k != Y_UNION) continue;
        struct members z = inside_of(r, u.text);
        for (int j = 1; j < z.n; j += 2) { int c = with_type(r, r->kids.v[z.at + j], W_WHEN); if (c > 0 && has_name(r, c, n.s)) return r->kids.v[m.at + i]; }
    }
    return 0;
}

/* ---- checks */
enum { K_NEEDS, K_INDEX, K_PAST };
static int check_add(struct reader *r, struct check c, const char *key TEXT)
{
    if (r->bad) return 0;
    c.fn = r->w.whose ? r->w.whose : r->fns.v[r->o.fn].name; c.file = r->w.file; c.line = r->w.line; c.key = intern(r, key);
    return checks_add(&r->w.log, c) + 1;
}
static int number_of(struct reader *r, int k) { struct num x = {.ok = 1, .v = (unsigned long long)(k < 0 ? 0 : k)}; return digits(r, x); }
static int ck(struct reader *r, int i, int n, int past, const char *key TEXT, int name, int node)
{
    int k = check_add(r, (struct check){.kind = past ? K_PAST : K_INDEX, .i = i, .n = n, .name = name, .node = node}, key), id = number_of(r, k);
    return FILL(past ? "CE_($, $, $)" : "CK_($, $, $)", i, n, id);
}
static int need(struct reader *r, int c, const char *key TEXT, int name, int node)
{
    int k = check_add(r, (struct check){.kind = K_NEEDS, .i = c, .name = name, .node = node}, key), id = number_of(r, k);
    return FILL("NEED_($, $)", c, id);
}

/* ---- lengths and pointers in a struct that nothing changes: read once, before everything else */
static int scope_first(const struct reader *r, int name)      /* a parameter */
{
    size_t n = r->blocks.n > 1 ? (size_t)r->blocks.v[1] : r->scope.n;
    for (size_t i = n; i >= 2; i -= 2) if (r->scope.v[i - 2] == name) return r->scope.v[i - 1];
    return 0;
}
static int is_addr(const struct reader *r, int e) { struct node n = snd(r, e); return n.k == E_UN && n.s == W_AND; }
struct way { int var, n, first, name, path; };      /* s->a.b: s, 2, a, s___a___b, s->a.b */
static struct way way(struct reader *r, int e)
{
    struct way w = {0}; struct ints ms = {0}; struct node n = snd(r, e); int guarded = 0;
    while (!r->bad) {
        if (n.k == E_MEM) {
            if (r->threaded) { int m = make(r, n), t = typ(r, m); if (r->bad) break; if (noted_any(r, t, W_GUARDED)) { guarded = 1; break; } }      /* not to be read before the mutex is locked */
            ints_add(&ms, n.s); n = snd(r, n.a);
        } else if (n.k == E_AT && is_zero(r, n.b) && is_addr(r, n.a)) n = snd(r, snd(r, n.a).a);
        else break;
    }
    int v = n.k == E_UN && n.s == W_MUL || n.k == E_AT && is_zero(r, n.b) ? id_of(r, n.a) : 0;
    if (!r->bad && !guarded && v && map_has(&r->w.steady, v) && scope_first(r, v)) {
        struct text a = {0}, b = {0};
        put(&a, say(r, v)); put(&b, say(r, v)); put(&b, "->");
        for (size_t i = ms.n; i > 0; i--) { put(&a, "___"); put(&a, say(r, ms.v[i - 1])); if (i < ms.n) put(&b, "."); put(&b, say(r, ms.v[i - 1])); }
        w.var = v; w.n = (int)ms.n; w.first = ms.n ? ms.v[ms.n - 1] : 0; w.name = name_of(&r->names, &a); w.path = name_of(&r->names, &b);
        free(a.v); free(b.v);
    }
    free(ms.v);
    return w;
}
static int cached(struct reader *r, int e)      /* its name, or 0 */
{
    if (!r->w.on || !r->w.stable || r->bad) return 0;
    for (int z = strip(r, e); nd(r, z).k == E_MEM || nd(r, z).k == E_AT; z = strip(r, nd(r, z).a)) if (in_union(r, z)) return 0;      /* only there while its WHEN holds */
    struct way p = way(r, e);
    if (r->bad || !p.n) return 0;
    int t = typ(r, e), k = r->bad ? 0 : real_kind(r, t);
    if (k != Y_PTR && k != Y_INT) return 0;
    if (!(k == Y_PTR && ty(r, t).nnotes) && !is_count(r, e)) return 0;
    for (size_t i = 0; i < r->w.cache.n; i++) if (r->w.cache.v[i].path == p.path) { r->w.cache.v[i].t = t; return p.name; }
    onces_add(&r->w.cache, (struct once){p.path, p.name, t});
    return p.name;
}
static int length(struct reader *r, int e);

/* ---- places that are written to */
static int limit(struct reader *r, int e)      /* ATMOST of a member; 0: it has none */
{
    struct node x = snd(r, e);
    if (x.k != E_MEM) return 0;
    int t = typ(r, x.a); struct members m = members(r, t); int c = r->bad ? 0 : with_type(r, member(r, m, x.s), W_K_ATMOST);
    if (c <= 0 || r->bad) return 0;
    struct map z = {0};
    member_map(r, x.a, &z);
    int q = subst(r, c, &z);
    map_free(z);
    return code(r, q);
}
static int guards(struct reader *r, int e)      /* a place in a union may only be written while that is what is in it */
{
    size_t from = r->tmp.n;
    for (int z = strip(r, e); !r->bad && (nd(r, z).k == E_MEM || nd(r, z).k == E_AT); z = strip(r, nd(r, z).a)) if (in_union(r, z)) {
        int c = when_of(r, z), q = code(r, c);
        q = need(r, q, "when", 0, z); q = FILL("$;", q);
        ints_add(&r->tmp, q);
    }
    return r->bad ? 0 : join(r, from, " ");
}
static int place_plain(struct reader *r, int e) { int x = strip(r, e); struct node n = nd(r, x); if (n.k != E_MEM) return code(r, x); int a = code(r, n.a); if (n.s == W_ENTRY) return a; return FILL("$.$", a, n.s); }
static int place_code(struct reader *r, int e)
{
    int x = strip(r, e);
    for (int z = x; !r->bad && (nd(r, z).k == E_MEM || nd(r, z).k == E_AT); z = strip(r, nd(r, z).a)) {
        if (in_union(r, z) && !pure(r, x)) no(r, "writes into a union");
        if (nd(r, z).k != E_MEM || r->bad) continue;
        int t = typ(r, z);
        if (noted(r, t, W_STAYS)) wrong(r, "changes ", nd(r, z).s, ", which STAYS", 0, "");
    }
    int q = guards(r, x);
    if (!q) return place_plain(r, x);
    int old = r->w.inside;
    r->w.inside = 1;
    int p = place_plain(r, x);
    r->w.inside = old;
    return FILL("(*({ $ &$; }))", q, p);
}
static void plainset(struct reader *r, int e)
{
    int k = kind_at(r, e); struct node x = snd(r, e);
    if (r->bad) return;
    int whole = typ(r, e);
    if (!r->bad && ty(r, real(r, whole)).fixed) no(r, "changes something const");
    if (r->bad) return;
    if (k == Y_PTR || k == Y_ARR || k == Y_FUNC) { no(r, k == Y_FUNC ? "arithmetic on a function" : "steps a pointer"); return; }
    int tag = k == Y_INT ? tag_of(r, e) : 0;
    if (tag) wrong(r, "", x.s, " says what is in ", tag, ": they can only change together, in one assignment of the struct");
    if (r->bad || in_flux(r, e)) return;
    int c = is_count(r, e), l = limits_some(r, e);
    if (c) wrong(r, "", x.s, " is the length of ", c, ": they can only change together, in statements right after each other or in one assignment of the struct");
    else if (l) wrong(r, "", x.s, " limits ", l, ": it can only change in a statement of its own, or in one assignment of the struct");
}

/* ---- a loop twice: without checks when the first and the last index fit, which is asked once before it starts */
static int same_each(struct reader *r, int e)      /* the same each time round: numbers, and locals that nothing in the loop changes and nobody has the address of */
{
    struct node n = snd(r, e);
    if (n.k == E_NUM) return 1;
    if (n.k == E_ID) {
        int t = scope_get(r, n.s), k = t ? real_kind(r, t) : 0;
        return r->w.loop && t && n.s != r->w.loop && !map_has(&r->w.moved, n.s) && !noted(r, t, W_STATIC) && (k == Y_INT || k == Y_PTR);
    }
    if (n.k == E_CAST) return real_kind(r, n.t) == Y_INT && kind_at(r, n.a) == Y_INT && same_each(r, n.a);
    return n.k == E_BIN && (n.s == W_ADD || n.s == W_SUB || n.s == W_MUL) && same_each(r, n.a) && same_each(r, n.b);
}
static int is_wide(struct reader *r, int t)      /* a whole number of at least the size of int */
{
    struct type y = ty(r, real(r, t)); struct text w = {0}; int ok = y.k == Y_INT && y.text;
    const char *s = say(r, y.text); size_t n = strlen(s);
    for (size_t i = 0; i < n; i++) if (s[i] == ' ') text_add(&w, 0); else text_add(&w, s[i]);
    text_add(&w, 0);
    for (size_t i = 0; ok && i < w.n; i++) if (w.v[i] && (!i || !w.v[i - 1])) {
        size_t end = i;
        while (end < w.n && w.v[end]) end++;
        int k = name(&r->names, &w.v[i], end - i);
        ok = k == W_INT || k == W_LONG || k == W_SIGNED || k == W_UNSIGNED || k == W_SIZE_T;
    }
    free(w.v);
    return ok;
}
static int climbs(struct reader *r, int e)      /* goes up by one each time round, or stays the same */
{
    struct node n = snd(r, e);
    if (same_each(r, e) || n.k == E_ID && n.s == r->w.loop) return 1;
    if (n.k == E_CAST) return id_of(r, n.a) == r->w.loop && is_wide(r, n.t);
    if (n.k != E_BIN) return 0;
    if (n.s == W_ADD) return climbs(r, n.a) && same_each(r, n.b) || same_each(r, n.a) && climbs(r, n.b);
    return n.s == W_SUB && climbs(r, n.a) && same_each(r, n.b);
}
static int with_loop(struct reader *r, int e, const char *name TEXT)      /* e with another variable in the place of the one of the loop */
{
    int id = intern(r, name), v = leaf(r, E_ID, id); struct map m = {0};
    map_set(&m, r->w.loop, v);
    int x = subst(r, e, &m);
    map_free(m);
    return code(r, x);
}
/* The index i needs no check in this copy of the loop: the question is asked before it. Both fit and the last is as much above the first
 * as the loop variable climbs: so it goes round fewer than n times, and no number wrapped on the way. */
static int ahead(struct reader *r, int i, int n)
{
    if (r->bad || !r->w.loop) return 0;
    int t = typ(r, i);
    if (r->bad || !is_wide(r, t) || !climbs(r, i)) return 0;
    int a = with_loop(r, i, "jf_"), b = with_loop(r, i, "jl_"), q = FILL("(unsigned long long)($) < ($)", a, n);
    if (!same_each(r, i)) q = FILL("$ && (unsigned long long)($) < ($) && (unsigned long long)($) <= (unsigned long long)($) && (unsigned long long)($) - (unsigned long long)($) == (unsigned long long)jl_ - (unsigned long long)jf_", q, b, n, a, b, b, a);
    for (size_t k = 0; k < r->w.asked.n; k++) if (r->w.asked.v[k] == q) return 1;
    ints_add(&r->w.asked, q);
    return 1;
}
static int block_code(struct reader *r, int s);
static int moves_in(struct reader *r, int body)      /* gathers what changes in the loop. 0: it is not a simple loop */
{
    struct ints all = {0}; int ok = 1;
    walk(r, body, &all);
    for (size_t i = 0; i < all.n; i++) {
        struct node x = nd(r, all.v[i]);
        if (x.k == S_FOR || x.k == S_WHILE || x.k == S_DO || x.k == S_LABEL || x.k == S_VAR && noted(r, x.t, W_STATIC)) ok = 0;
        int v = x.k == E_SET || x.k == E_POST || is_step(x) ? id_of(r, x.a) : x.k == S_VAR ? x.s : 0;
        if (v) map_set(&r->w.moved, v, 1);
    }
    all.n = 0;
    walk(r, r->fns.v[r->o.fn].body, &all);
    for (size_t i = 0; i < all.n; i++) {      /* whose address was taken may change behind our back */
        struct node x = nd(r, all.v[i]);
        if (x.k != E_UN || x.s != W_AND) continue;
        struct node y = snd(r, x.a); int at = y.k == E_AT;
        while (y.k == E_MEM || y.k == E_AT) y = snd(r, y.a);
        if (y.k == E_ID && !at) map_set(&r->w.moved, y.s, 1);
    }
    free(all.v);
    return ok;
}
struct twice { int head, body; };      /* the question, and the body without its checks. 0: only the plain one */
static struct twice twice(struct reader *r, struct node st)
{
    struct twice none = {0}; struct node c = snd(r, st.b), p = snd(r, st.c); int j = 0;
    if (r->bad || r->w.loop || !st.b || !st.c) return none;
    if ((p.k == E_UN || p.k == E_POST) && p.s == W_INC) j = id_of(r, p.a);
    else if (p.k == E_SET && p.s == W_SETADD) { struct node one = snd(r, p.b); if (one.k == E_NUM && one.s == W_ONE) j = id_of(r, p.a); }
    int t = j ? scope_get(r, j) : 0;
    if (!t || !is_wide(r, t) || ty(r, t).nnotes || ty(r, t).fixed || c.k != E_BIN || c.s != W_LT && c.s != W_LE) return none;
    struct node left = snd(r, c.a); int more = W_ZERO;
    if (left.k == E_BIN && left.s == W_ADD) { struct node b = snd(r, left.b); if (b.k == E_NUM) { more = b.s; left = snd(r, left.a); } }
    if (left.k != E_ID || left.s != j) return none;
    map_clear(&r->w.moved);
    if (!moves_in(r, st.d) || map_has(&r->w.moved, j)) return none;
    size_t from = r->w.log.n; int body = 0, q = 0, end = 0, s = 0;
    r->w.loop = j; r->w.asked.n = 0;
    if (same_each(r, c.b)) {
        int nj = type_new(r, (struct type){.k = Y_INT, .text = real_text(r, t)}), jf = intern(r, "jf_"), jl = intern(r, "jl_");
        scope_open(r); scope_add(r, jf, nj); scope_add(r, jl, nj);
        body = block_code(r, st.d);
        int last = pairs_of(r, E_BIN, W_ADD, leaf(r, E_ID, jl), leaf(r, E_NUM, W_ONE)); struct map m = {0};
        last = make(r, (struct node){.k = E_CAST, .t = nj, .a = last}); map_set(&m, j, last);
        int over = subst(r, st.b, &m);
        map_free(m);
        over = strip(r, over); over = code(r, over); s = spelled(r, nj, W_NONE);
        if (r->w.asked.n && !r->bad) {
            size_t at = r->tmp.n;
            for (size_t i = 0; i < r->w.asked.n; i++) { int x = r->w.asked.v[i]; ints_add(&r->tmp, x); }
            q = join(r, at, " && "); end = code(r, c.b);
            q = FILL("!($) && $) ", over, q);
        } else r->w.log.n = r->bad ? r->w.log.n : from;
        scope_close(r);
    }
    r->w.loop = 0; r->w.asked.n = 0;
    if (!q || r->bad) return none;
    int head = FILL(c.s == W_LT ? "$ jf_ = $, jl_ = ($)(($) - ($) - 1); if (jl_ >= jf_ && " : "$ jf_ = $, jl_ = ($)(($) - ($)); if (jl_ >= jf_ && ", s, j, s, end, more);
    head = FILL("$($)(jl_ + 1) > jl_ && $", head, s, q);
    return (struct twice){head, body};
}

/* ---- how many elements there are from where e points */
static int length_as(struct reader *r, int to, int e, int inner);
static int is_global(const struct reader *r, int v) { return !scope_get(r, v) && map_has(&r->globals, v); }
static int is_table(struct reader *r, int e) { struct node n = nd(r, e); if (n.k != E_ID || !is_global(r, n.s)) return 0; int t = map_get(&r->globals, n.s); return ty(r, t).k == Y_ARR && noted(r, t, W_COUNT); }
static int text_length(struct reader *r, int e) { int a = code(r, e), b = code(r, e); return FILL("($ ? (size_t)__builtin_strlen($) + 1 : 0)", a, b); }
static int length_(struct reader *r, int e)
{
    if (null(r, e)) return intern(r, "(size_t)0");
    struct node n = nd(r, e); int raw = typ(r, e);
    if (r->bad) return 0;
    struct type y = ty(r, real(r, raw));
    if (y.k == Y_ARR && !is_table(r, e)) {
        if (n.k == E_ID && !y.size && !scope_get(r, n.s) && map_has(&r->outside, n.s) && !map_has(&r->inside, n.s)) { no_name(r, "this file does not say how long it is, write its size between the [ ]: ", n.s); return 0; }
        if (n.k == E_ID && (!y.size || is_fixed(r, y.size) && !fold(r, y.size).ok)) return FILL("(sizeof($) / sizeof($[0]))", n.s, n.s);
        if (!y.size) { no(r, "an array of unknown size"); return 0; }
        int x = code(r, y.size);
        return FILL("(size_t)($)", x);
    }
    if (is_table(r, e)) { int x = code(r, with_type(r, map_get(&r->globals, n.s), W_COUNT)); return FILL("(size_t)($)", x); }
    int t = ty(r, raw).nnotes ? raw : real(r, raw), some = ty(r, t).nnotes, text = noted(r, t, W_TEXT);
    if ((n.k == E_AT || n.k == E_MEM) && text) return text_length(r, e);
    if (n.k == E_AT && some) { no(r, "the length of this pointer is not known"); return 0; }
    if (n.k == E_AT) {
        struct fn f = r->fns.v[r->o.fn]; struct type p = ty(r, f.t); int b = id_of(r, n.a);
        if (f.name == W_MAIN && p.nparams > 2 && b == r->kids.v[p.params + 2] && !map_has(&r->o.set_ids, b)) return text_length(r, e);
        int x = code(r, e);
        return FILL("($ ? (size_t)1 : 0)", x);
    }
    if (n.k == E_CALL && knows(r, e, W_N_TAKE)) return length(r, arg(r, n, 0));
    if (n.k == E_ID && is_global(r, n.s) && text) return FILL("($ ? (size_t)__builtin_strlen($) + 1 : 0)", n.s, n.s);
    if (n.k == E_ID) { if (!scope_get(r, n.s)) no(r, "a global pointer"); return FILL("$__n", n.s); }
    if (n.k == E_MEM && in_flux(r, e) && map_has(&r->w.have, n.s)) { int x = code(r, e); return FILL("($ ? $ : 0)", x, map_get(&r->w.have, n.s)); }
    if (n.k == E_MEM) {
        int c = with_type(r, t, W_COUNT), q = intern(r, "(size_t)1");
        if (c > 0) { int x = about(r, c, e); x = code(r, x); q = FILL("(size_t)($)", x); }
        int x = code(r, e);
        return FILL("($ ? $ : 0)", x, q);
    }
    if (n.k == E_BIN && n.s == W_ADD) { int a = length(r, n.a), b = code(r, n.b); return FILL("($ - (size_t)($))", a, b); }
    if (n.k == E_UN && n.s == W_AND) {
        struct node x = snd(r, n.a);
        if (x.k != E_AT) return intern(r, "(size_t)1");
        int a = length(r, x.a), b = code(r, x.b);
        return FILL("($ - (size_t)($))", a, b);
    }
    if (n.k == E_IF) { int c = code(r, n.a), a = length_as(r, t, n.b, 0), b = length_as(r, t, n.c, 0); return FILL("($ ? $ : $)", c, a, b); }
    if (n.k == E_CAST) return length_as(r, n.t, n.a, 0);
    no(r, "the length of this pointer is not known");
    return 0;
}
static int length(struct reader *r, int e) { int x = 0; if (deeper(r)) x = length_(r, strip(r, e)); r->deep--; return r->bad ? 0 : x; }
static int measured(struct reader *r, int e)      /* length() of it is what strlen() just said: then there is a zero, unless it is null */
{
    e = strip(r, e);
    if (null(r, e)) return 1;
    struct node n = nd(r, e);
    if (n.k == E_STR) return 1;
    if (n.k == E_CAST) return measured(r, n.a);
    if (n.k == E_IF) return measured(r, n.b) && measured(r, n.c);
    if (n.k != E_AT && n.k != E_MEM) return 0;
    int t = typ(r, e);
    return !r->bad && !is_table(r, e) && real_kind(r, t) == Y_PTR && noted(r, ty(r, t).nnotes ? t : real(r, t), W_TEXT);
}
static int text_from(struct reader *r, int e)      /* the same, or a function gives it and says that it is TEXT */
{
    int x = strip(r, e);
    while (nd(r, x).k == E_CAST) x = strip(r, nd(r, x).a);
    if (nd(r, x).k != E_CALL || knows(r, x, W_N_TAKE)) return measured(r, e);
    int f = callee(r, x);
    return !r->bad && noted(r, f, W_TEXT) && !noted(r, f, W_COUNT);
}
static int reborn(struct reader *r, int a, int e)      /* memory that is zero, or was the same kind before: it may hold pointers */
{
    int x = strip(r, e);
    while (nd(r, x).k == E_CAST) x = strip(r, nd(r, x).a);
    if (nd(r, x).k == E_ID) { int c = map_get(&r->w.temps, nd(r, x).s); if (c > 0) x = c; }
    if (is_system(r, a)) return 0;
    if (knows(r, x, W_F_MALLOC) || knows(r, x, W_F_CALLOC)) return 1;
    if (!knows(r, x, W_F_REALLOC)) return 0;
    int p = arg(r, nd(r, x), 0);
    if (null(r, p)) return 1;
    int t = typ(r, p);
    return !r->bad && same(r, a, to_of(r, t));
}
static int says_text(struct reader *r, int e)      /* it can be text written in the program */
{
    struct node n = snd(r, e);
    return n.k == E_STR || n.k == E_IF && (says_text(r, n.b) || says_text(r, n.c)) || (n.k == E_CAST || n.k == E_BIN) && says_text(r, n.a);
}
static void lost(struct reader *r, int e) { if (says_text(r, e)) no(r, "\"...\" may not be written to: this has to be a const char *"); else no(r, "takes const away"); }
static int length_as(struct reader *r, int to, int e, int inner)      /* the same after converting it to another type, with whether that is allowed at all */
{
    if (r->bad) return 0;
    if (null(r, e)) return intern(r, "(size_t)0");
    int from = typ(r, e);
    if (r->bad) return 0;
    struct type t = ty(r, real(r, to)), f = ty(r, real(r, from));
    if (f.k != Y_PTR && f.k != Y_ARR) { no(r, "a number becomes a pointer"); return 0; }
    int fixed = ty(r, real(r, t.to)).fixed;
    if (ty(r, real(r, f.to)).fixed && !fixed) { lost(r, e); return 0; }
    int n = inner ? inner : length(r, e), a = real(r, t.to), b = real(r, f.to), ka = ty(r, a).k, kb = ty(r, b).k;
    if ((ka == Y_VOID || ka == Y_INT) && !inner && holds(r, b, H_RAW) && !ty(r, t.to).fixed) no(r, "memory with pointers in it becomes plain memory");
    if (r->threaded && !(ka == kb && ty(r, a).text == ty(r, b).text) && (shares(r, not_guarded(r, f.to)) || kb != Y_VOID && shares(r, t.to))) no(r, "memory that threads share becomes another kind of memory");
    if (r->bad || ka == Y_VOID && kb == Y_VOID) return n;
    if (ka == Y_VOID) { int s = spelled(r, f.to, W_NONE); return FILL("($ * sizeof($))", n, s); }
    if (kb == Y_VOID) {
        if (holds(r, a, H_RAW) && !reborn(r, a, e)) no(r, "memory that is not cleared becomes something with pointers in it");
        int s = spelled(r, t.to, W_NONE);
        return FILL("($ / sizeof($))", n, s);
    }
    if (!same(r, a, b) && !(is_char(r, a) && is_char(r, b))) no(r, "one kind of pointer becomes another");
    return n;
}
static int static_text(struct reader *r, int e)
{
    struct node n = snd(r, e);
    if (n.k == E_STR || null(r, e)) return 1;
    if (n.k == E_IF) return static_text(r, n.b) && static_text(r, n.c);
    if (n.k != E_MEM && n.k != E_AT && n.k != E_ID) return 0;
    int t = typ(r, e);
    return !r->bad && noted(r, t, W_TEXT) && !noted(r, t, W_OWNED) && !noted(r, t, W_FROM) && !(n.k == E_ID && scope_get(r, n.s));
}
static void only_read(struct reader *r, int t, int e)      /* a place of the type t takes text that is written in the program */
{
    if (!r->bad && !null(r, e) && !ty(r, real(r, to_of(r, t))).fixed) no(r, "\"...\" may not be written to: this has to be a const char *");
}
static int zeroed(struct reader *r, int q, int p, int n, int where, int e)      /* the word p, just stored in a member that owns text, has to have its zero; const, so nobody can take it away later */
{
    int t = real(r, to_of(r, q));
    if (!is_char(r, t)) no(r, "text that is not char");
    if (!ty(r, t).fixed) no(r, "OWNED TEXT in a struct has to be const char *: a change could remove the zero at its end");
    int sure = text_from(r, e), opt = noted(r, q, W_OPT);
    if (sure && opt) return p;
    int c = FILL("$ has a zero at its end", p), k = check_add(r, (struct check){.kind = K_NEEDS, .i = c, .node = where}, "str");
    k = number_of(r, k);
    if (sure) return FILL("TXT_($, $)", p, k);
    return opt ? FILL("!$ || STR_($, $, $)", p, p, n, k) : FILL("STR_($, $, $)", p, n, k);
}

/* ---- numbers with side effects get a name first, so that a check can look at them again */
static int store(struct reader *r, int var, int vt, int e);
static int temp(struct reader *r) { struct num x = {.ok = 1, .v = (unsigned long long)(unsigned)++r->w.h}; int d = digits(r, x); return FILL("h$_", d); }
static int hoist_(struct reader *r, int e)      /* what has to come first goes to the end of tmp */
{
    if (r->bad || pure(r, e)) return e;
    struct node x = nd(r, e);
    if (x.k == E_CAST && real_kind(r, x.t) == Y_PTR && snd(r, x.a).k == E_CALL) {
        int t = typ(r, x.a);
        if (r->bad) return e;
        if (real_kind(r, to_of(r, t)) == Y_VOID || same(r, t, x.t)) { e = strip(r, x.a); x = nd(r, e); }
    }
    if (x.k == E_CALL || x.k == E_POST || x.k == E_SET || is_step(x)) {
        int t = typ(r, e), k = r->bad ? 0 : real_kind(r, t);
        if (k == Y_PTR && (x.k == E_CALL || x.k == E_SET)) {
            int n = temp(r), p = pointer(r, t), v = id_of(r, x.a), c = 0;
            if (x.k == E_CALL) c = store(r, n, real(r, t), e);
            else if (v) { c = code(r, e); c = FILL("$; $ = $; $__n = $__n;", c, n, v, n, v); }
            else return e;
            if (x.k == E_CALL) map_set(&r->w.temps, n, e);
            scope_add(r, n, p);
            int s = spelled(r, p, n);
            c = FILL("$ = 0; __attribute__((unused)) size_t $__n = 0; $", s, n, c);
            ints_add(&r->tmp, c);
            return leaf(r, E_ID, n);
        }
        if (k != Y_FUNC && k != Y_INT) return e;
        int n = temp(r), c = code(r, e), q = 0, s = 0;
        if (k == Y_FUNC) { q = type_new(r, (struct type){.k = Y_FUNC, .to = ty(r, real(r, t)).to}); s = spelled(r, q, n); }
        else { q = plain(r, Y_INT, real_text(r, t)); s = FILL("$ $", real_text(r, t), n); }
        scope_add(r, n, q);
        c = FILL("$ = $;", s, c);
        ints_add(&r->tmp, c);
        return leaf(r, E_ID, n);
    }
    if (x.k == E_PAR || x.k == E_CAST || x.k == E_AT || x.k == E_UN || x.k == E_MEM || x.k == E_BIN && x.s != W_LAND && x.s != W_LOR) {
        x.a = hoist_(r, x.a);
        if (x.b) x.b = hoist_(r, x.b);
        return make(r, x);
    }
    return e;
}
struct hoisted { int pre, e; };      /* pre: 0 if there is nothing to do first */
static struct hoisted hoist(struct reader *r, int e)
{
    size_t from = r->tmp.n; struct hoisted h = {0};
    h.e = hoist_(r, e);
    if (!r->bad) h.pre = join(r, from, " ");
    return h;
}
static int hoist_args(struct reader *r, int call, struct hoisted *out)      /* 0: nothing has to be done first */
{
    struct node n = nd(r, call); struct ints pre = {0}, args = {0};
    for (int i = 0; i < n.n && !r->bad; i++) { struct hoisted h = hoist(r, arg(r, n, i)); if (h.pre) ints_add(&pre, h.pre); ints_add(&args, h.e); }
    size_t from = r->tmp.n;
    for (size_t i = 0; i < args.n; i++) { int x = args.v[i]; ints_add(&r->tmp, x); }
    n.at = keep(r, from);
    for (size_t i = 0; i < pre.n; i++) { int x = pre.v[i]; ints_add(&r->tmp, x); }
    out->pre = join(r, from, " ");
    out->e = make(r, n);
    free(pre.v); free(args.v);
    return !r->bad && out->pre;
}
static int all_pure(struct reader *r, int call) { struct node n = nd(r, call); for (int i = 0; i < n.n; i++) if (!pure(r, arg(r, n, i))) return 0; return 1; }
/* What the parameters are, in the words of the caller. A number is what is left of it in the type of the parameter. */
static int sent(struct reader *r, int t, int a)
{
    if (r->bad || real_kind(r, t) != Y_INT) return a;
    int to = real_text(r, t), k = snd(r, a).k;
    if (k == E_NUM && to == W_INT) {
        const char *s = word(&r->names, snd(r, a).s); int n = 0;
        while (n < 4 && s[n] >= '0' && s[n] <= '9') n++;
        if (n < 4 && !s[n]) return a;
    }
    if (k == E_ID || k == E_MEM || k == E_AT || k == E_CALL || k == E_CAST) { int q = typ(r, a); if (r->bad || real_text(r, q) == to) return a; }
    return make(r, (struct node){.k = E_CAST, .t = plain(r, Y_INT, to), .a = a});
}
static void arg_map(struct reader *r, int f, struct node call, struct map *m)
{
    struct type y = ty(r, f);
    for (int i = 0; i < y.nparams; i += 2) { int a = arg(r, call, i / 2); if (a) { a = sent(r, r->kids.v[y.params + i + 1], a); map_set(m, r->kids.v[y.params + i], a); } }
}
static int still(struct reader *r, int e);
static int temp_of(struct reader *r, int t, int e, int *pre)      /* e in a temporary, for a pointer */
{
    int h = temp(r), c = pointer(r, t), p = store(r, h, c, strip(r, e));
    scope_add(r, h, c); map_set(&r->w.temps, h, strip(r, e));
    *pre = p;
    return h;
}
static int late(struct reader *r, int f, int c)      /* whether the length c of a result can only be worked out after the call: *cap */
{
    struct ints all = {0}; int yes = real_kind(r, to_of(r, ty(r, f).to)) != Y_VOID;
    walk(r, c, &all);
    for (size_t i = 0; i < all.n; i++) { struct node y = nd(r, all.v[i]); yes |= y.k == E_UN && y.s == W_MUL; }
    free(all.v);
    return yes;
}
static int own_local(const struct reader *r, int n) { int t = scope_get(r, n); return t && !noted(r, t, W_STATIC) && !map_has(&r->o.aimed, n); }
static int place_stands(struct reader *r, int e);
static int still_(struct reader *r, int e)
{
    int x = strip(r, e); struct node n = nd(r, x);
    if (r->bad) return 0;
    if (n.k == E_NUM || n.k == E_CHR || n.k == E_STR || n.k == E_SIZET || n.k == E_SIZEE) return 1;
    if (n.k == E_UN && n.s == W_AND) return place_stands(r, n.a);
    if ((n.k == E_ID || n.k == E_MEM || n.k == E_AT) && kind_at(r, x) == Y_ARR) return place_stands(r, x);
    if (n.k == E_ID) {
        if (scope_get(r, n.s)) return own_local(r, n.s);
        int g = map_get(&r->globals, n.s); struct type t = ty(r, g < 0 ? 0 : real(r, g));
        return g < 0 || t.k == Y_INT && t.fixed;
    }
    if (n.k == E_MEM) { while (n.k == E_MEM) n = snd(r, n.a); return n.k == E_ID && own_local(r, n.s); }
    if (n.k != E_BIN && n.k != E_CAST && n.k != E_IF && !(n.k == E_UN && (n.s == W_SUB || n.s == W_ADD || n.s == W_INV || n.s == W_NOT))) return 0;
    int yes = 1;
    for (int i = 0, k; yes && (k = kid(r, x, i)) >= 0; i++) yes = still(r, k);
    return yes;
}
/* The same after a call, whatever the call does: nobody else has a pointer to what is read here. */
static int still(struct reader *r, int e) { int yes = 0; if (deeper(r)) yes = still_(r, e); r->deep--; return yes && !r->bad; }
static int place_stands(struct reader *r, int e)      /* a place that is the same one after a call */
{
    struct node n = snd(r, e);
    while (n.k == E_MEM) n = snd(r, n.a);
    if (n.k == E_ID) return 1;
    if (n.k == E_AT) return (kind_at(r, n.a) == Y_ARR ? place_stands(r, n.a) : still(r, n.a)) && still(r, n.b);
    return n.k == E_UN && n.s == W_MUL && still(r, n.a);
}
/* The length of a result is worked out after the call. What it depends on gets a name before, if the call could change it. */
static struct hoisted hold(struct reader *r, int f, struct node call)
{
    struct hoisted h = {0}; int c = with_type(r, f, W_COUNT); struct map ns = {0}; struct ints pre = {0}, args = {0}; struct type y = ty(r, f);
    if (r->bad || c <= 0 || !late(r, f, c)) return h;
    names_only(r, c, &ns);
    for (int i = 0; i < call.n && !r->bad; i++) {
        int name = r->kids.v[y.params + 2 * i], to = r->kids.v[y.params + 2 * i + 1], a = arg(r, call, i);
        if (map_has(&ns, name) && !still(r, a) && !r->bad) {
            int t = typ(r, a), k = r->bad ? 0 : real_kind(r, t), v = 0, q = 0;
            if (k != 0 && real_kind(r, to) != k) k = 0;
            if (k == Y_INT) { v = temp(r); q = code(r, a); q = FILL("$ $ = $;", real_text(r, to), v, q); int z = plain(r, Y_INT, real_text(r, to)); scope_add(r, v, z); }
            else if (k == Y_PTR) { v = temp_of(r, t, a, &q); int s = spelled(r, pointer(r, t), v); q = FILL("$ = 0; __attribute__((unused)) size_t $__n = 0; $", s, v, q); }
            else { wrong(r, "the length of the result depends on ", name, ", which the call may change: put it in a variable first", 0, ""); break; }
            ints_add(&pre, q);
            a = leaf(r, E_ID, v);
        }
        ints_add(&args, a);
    }
    size_t from = r->tmp.n;
    if (!r->bad && pre.n) {
        for (size_t i = 0; i < args.n; i++) { int a = args.v[i]; ints_add(&r->tmp, a); }
        call.at = keep(r, from); h.e = make(r, call);
        for (size_t i = 0; i < pre.n; i++) { int a = pre.v[i]; ints_add(&r->tmp, a); }
        h.pre = join(r, from, " ");
    }
    free(pre.v); free(args.v); map_free(ns);
    return h;
}
static int gives_still(struct reader *r, int f, struct node call, int gives)      /* what GIVES depends on, is the same after the call */
{
    struct map ns = {0}; struct type y = ty(r, f); int yes = 1;
    names_only(r, gives, &ns);
    for (int i = 0; yes && i < call.n; i++) if (map_has(&ns, r->kids.v[y.params + 2 * i])) yes = still(r, arg(r, call, i));
    map_free(ns);
    return yes;
}
static void kept_one(struct reader *r, int f, int note, const char *why TEXT)
{
    struct map m = {0}; int e = with_type(r, f, note), moves = 0;
    if (e <= 0) return;
    names_only(r, e, &m);
    for (size_t i = 0; i < m.p.n; i++) moves |= map_has(&r->o.set_ids, m.p.v[i].k) || map_has(&r->o.aimed, m.p.v[i].k);
    map_free(m);
    if (moves) no(r, why);
}
static void kept(struct reader *r, int f)      /* what the caller goes by has to mean the same to both */
{
    kept_one(r, f, W_COUNT, "the length of the result depends on something that changes");
    kept_one(r, f, W_K_GIVES, "GIVES depends on something that changes");
}
static int store_call(struct reader *r, int var, int vt, int x)
{
    struct node n = nd(r, x); int f = callee(r, x), last = 0;
    if (r->bad) return 0;
    last = intern(r, "l_");
    if (real_kind(r, ty(r, f).to) != Y_PTR) { no(r, "a number becomes a pointer"); return 0; }
    struct hoisted h = hold(r, f, n);
    if (h.pre) { int s = store(r, var, vt, h.e); return FILL("{ $ $ }", h.pre, s); }
    if (r->bad) return 0;
    if (noted(r, f, W_TEXT) && !noted(r, f, W_COUNT)) { length_as(r, vt, x, last); int g = code(r, x); return FILL("{ $ = $; $__n = $ ? __builtin_strlen($) + 1 : 0; }", var, g, var, var, var); }
    if (!noted(r, f, W_OWNED) && !noted(r, f, W_FROM)) { no(r, "a function that returns a borrowed pointer"); return 0; }
    if (knows(r, x, W_F_MEMCHR)) {      /* what is left from there on: of all that it looks in, not only of the part */
        int from = arg(r, n, 0);
        if (!pure(r, from)) { no(r, "memchr() with side effects in it: put the pointer in a variable first"); return 0; }
        int s = code(r, from), many = length(r, from), g = code(r, x);
        length_as(r, vt, x, last);
        return FILL("{ const char *from_ = (const char *)($); size_t many_ = (size_t)($); $ = $; $__n = $ ? many_ - (size_t)((const char *)$ - from_) : 0; }", s, many, var, g, var, var, var);
    }
    int c = with_type(r, f, W_COUNT); struct map m = {0};
    if (c <= 0) c = leaf(r, E_NUM, W_ONE);
    arg_map(r, f, n, &m);
    c = subst(r, c, &m);
    map_free(m);
    if (!pure(r, c)) no(r, "the length of the result depends on something with side effects");
    int after = late(r, f, c);
    int q = code(r, c), l = length_as(r, vt, x, last), g = code(r, x);
    if (after) return FILL("{ size_t l_; $ = $; l_ = $ ? (size_t)($) : 0; $__n = $ ? $ : 0; }", var, g, var, q, var, var, l);
    return FILL("{ size_t l_; l_ = (size_t)($); $ = $; $__n = $ ? $ : 0; }", q, var, g, var, var, l);
}
static int store_(struct reader *r, int var, int vt, int e)
{
    int x = strip(r, e); struct node n = nd(r, x);
    if (n.k != E_IF && n.k != E_CALL && !pure(r, e)) {
        struct hoisted h = hoist(r, e);
        if (h.pre) { int s = store(r, var, vt, h.e); return FILL("{ $ $ }", h.pre, s); }
        e = h.e; x = strip(r, e); n = nd(r, x);
    }
    if (n.k == E_IF && (snd(r, n.b).k == E_CALL || snd(r, n.c).k == E_CALL)) { int c = code(r, n.a), a = store(r, var, vt, n.b), b = store(r, var, vt, n.c); return FILL("if ($) { $ } else { $ }", c, a, b); }
    if (n.k == E_CAST && snd(r, n.a).k == E_CALL) {
        if (!same(r, n.t, vt)) no(r, "one kind of pointer becomes another");
        x = strip(r, n.a); n = nd(r, x);
    }
    if (r->bad) return 0;
    if (knows(r, x, W_N_TAKE)) { int l = length_as(r, vt, arg(r, n, 0), 0), g = code(r, x); return FILL("{ size_t l_ = $; $ = $; $__n = l_; }", l, var, g, var); }
    if (n.k == E_CALL) {
        struct hoisted h = {0};
        if (!all_pure(r, x) && hoist_args(r, x, &h) && all_pure(r, h.e)) { int s = store(r, var, vt, h.e); return FILL("{ $ $ }", h.pre, s); }
        return store_call(r, var, vt, x);
    }
    if (!pure(r, x)) no(r, "a pointer from an expression with side effects");
    int l = length_as(r, vt, e, 0), g = code(r, e);
    return FILL("{ size_t l_ = $; $ = $; $__n = l_; }", l, var, g, var);
}
static int store(struct reader *r, int var, int vt, int e) { int x = 0; if (deeper(r)) x = store_(r, var, vt, e); r->deep--; return r->bad ? 0 : x; }      /* var = e, for a pointer, with its length */

/* ---- { } */
static int list_code(struct reader *r, struct node v)
{
    size_t from = r->tmp.n;
    for (int i = 0; i < v.n && !r->bad; i++) {
        struct node x = nd(r, r->kids.v[v.at + i]), in = nd(r, x.a); size_t at = r->tmp.n;
        for (int j = 0; j < x.n; j++) { int d = r->kids.v[x.at + j]; d = FILL(".$", d); ints_add(&r->tmp, d); }
        int left = x.n ? join(r, at, "") : 0, q = in.k == E_INIT ? list_code(r, in) : code(r, x.a);
        if (left) q = FILL("$ = $", left, q);
        ints_add(&r->tmp, q);
    }
    if (r->bad) return 0;
    int all = join(r, from, ", ");
    return FILL("{$}", all);
}
static struct hoisted lift(struct reader *r, struct node v)      /* the pointers in { } that come from calls get a name first */
{
    struct ints pre = {0}, out = {0}; struct hoisted all = {0};
    for (int i = 0; i < v.n && !r->bad; i++) {
        struct node x = nd(r, r->kids.v[v.at + i]), in = nd(r, x.a); struct hoisted h = {0, x.a};
        if (in.k == E_INIT) h = lift(r, in);
        else if (!pure(r, x.a) && kind_at(r, x.a) != Y_STRUCT) h = hoist(r, x.a);
        if (h.pre) ints_add(&pre, h.pre);
        x.a = h.e;
        int q = make(r, x);
        ints_add(&out, q);
    }
    size_t from = r->tmp.n;
    for (size_t i = 0; i < out.n; i++) { int x = out.v[i]; ints_add(&r->tmp, x); }
    v.k = E_INIT; v.at = keep(r, from); all.e = make(r, v);
    for (size_t i = 0; i < pre.n; i++) { int x = pre.v[i]; ints_add(&r->tmp, x); }
    all.pre = join(r, from, " ");
    free(pre.v); free(out.v);
    return all;
}
static void limits(struct reader *r, int t, int at, struct ints *out)      /* the members that have an ATMOST */
{
    struct members m = members(r, t);
    for (int i = 0; i < m.n && !r->bad; i += 2) {
        int name = r->kids.v[m.at + i], q = r->kids.v[m.at + i + 1], p = pairs_of(r, E_MEM, name, at, 0);
        if (noted(r, q, W_K_ATMOST)) ints_add(out, p);
        else if (real_kind(r, q) == Y_STRUCT && deeper(r)) { limits(r, q, p, out); r->deep--; }
    }
}
static int fits(struct reader *r, int t, struct node v, int at)      /* the checks that a struct needs once it is made. at: where it is, or 0: v_ */
{
    struct leafs ls = {0}; struct ints tags = {0}, lim = {0}; size_t from = r->tmp.n; int name = intern(r, "v_");
    if (!at) at = leaf(r, E_ID, name);
    scope_open(r); scope_add(r, name, t);
    leaves(r, t, v, at, &ls, &tags);
    for (size_t i = 0; i < ls.n && !r->bad; i++) {
        struct leaf l = ls.v[i]; int text = noted(r, l.t, W_TEXT), opt = noted(r, l.t, W_OPT), c = with_type(r, l.t, W_COUNT); struct node p = nd(r, l.p);
        if (real_kind(r, l.t) == Y_STRUCT) continue;
        if (null(r, l.e)) { if (opt || text) continue; }
        else if (!pure(r, l.e)) { no(r, "a pointer from an expression with side effects"); break; }
        if (text && noted(r, l.t, W_OWNED)) {
            if (c >= 0) no(r, "OWNED TEXT with a COUNT");
            int q = code_plain(r, l.p), n = length_as(r, l.t, l.e, 0);
            q = zeroed(r, l.t, q, n, l.p, l.e); q = FILL("(void)($);", q);
            ints_add(&r->tmp, q); continue;
        }
        if (text) {
            if (static_text(r, l.e)) { only_read(r, l.t, l.e); continue; }
            if (p.k == E_MEM) wrong(r, "", p.s, " is TEXT, so it may only point to \"...\" written in the program", 0, "");
            else no(r, "only \"...\" written in the program");
            break;
        }
        int n = W_ONE;
        if (c > 0) {
            if (p.k == E_MEM) c = about(r, c, l.p);
            else { struct map m = {0}; member_map(r, l.at, &m); c = subst(r, c, &m); map_free(m); }
            n = code(r, c);
        }
        int q = opt ? code_plain(r, l.p) : 0, h = length_as(r, l.t, l.e, 0);
        q = opt ? FILL("!$ || $ >= (size_t)($)", q, h, n) : FILL("$ >= (size_t)($)", h, n);
        q = need(r, q, "fit", 0, l.p); q = FILL("$;", q);
        ints_add(&r->tmp, q);
        int row = with_type(r, l.t, W_K_ROWS);
        if (row > 0) { row = about(r, row, l.p); row = row_fit(r, row, l.e, 0); }
        if (row > 0) { row = FILL("$;", row); ints_add(&r->tmp, row); }
    }
    for (size_t i = 0; i < tags.n && !r->bad; i++) {
        int p = tags.v[i], c = when_of(r, p);
        c = code(r, c); c = need(r, c, "when", 0, p); c = FILL("$;", c);
        ints_add(&r->tmp, c);
    }
    if (real_kind(r, t) == Y_STRUCT) limits(r, t, at, &lim);
    for (size_t i = 0; i < lim.n && !r->bad; i++) {
        int p = lim.v[i], a = place_code(r, p), n = limit(r, p), q = FILL("$ <= $", a, n);
        q = need(r, q, "fitmax", 0, p); q = FILL("$;", q);
        ints_add(&r->tmp, q);
    }
    scope_close(r);
    free(ls.v); free(tags.v); free(lim.v);
    return r->bad ? 0 : join(r, from, " ");
}

/* ---- globals with pointers, all of them to things that are always there. Checked before main() starts. The list of a local array with pointers too */
enum { FOREVER, LOCAL_LIST, LOCAL_STRUCTS };      /* whose list it is: a global or static, a local array, a local array of structs. Only for what is said */
static void lasting(struct reader *r, int t, int e, int whose)
{
    struct node v = nd(r, e); struct leafs ls = {0}; int q = real(r, t), k = ty(r, q).k;
    if (v.k != E_INIT) {
        if (k != Y_PTR) { no(r, "a struct with pointers as one value: write its members out, { {...} }, or put it in afterwards"); return; }      /* nobody would look at what its pointers lead to */
        if (noted(r, q, W_OWNED) || noted(r, t, W_OWNED)) { if (!null(r, e)) no(r, "OWNED starts as NULL here: only malloc and the like give memory that may be freed"); return; }
        if (noted(r, q, W_TEXT) && static_text(r, e)) { only_read(r, q, e); return; }
        struct node x = snd(r, e), b = x.k == E_UN && x.s == W_AND ? snd(r, x.a) : x;
        while (!r->bad && (b.k == E_AT || b.k == E_MEM) && kind_at(r, b.a) != Y_PTR) b = snd(r, b.a);
        if (r->bad || null(r, e) || x.k == E_STR || b.k == E_ID && map_has(&r->globals, b.s) && real_kind(r, map_get(&r->globals, b.s)) != Y_PTR) return;
        if (whose == FOREVER) no(r, "a global or static that points to something that may end");
        else if (whose == LOCAL_LIST) no(r, "a pointer in the list of a local array, to something that may end: only globals and \"...\" can be in there");
        else no(r, "a pointer in the list of a local array, to something that may end: start with {0}, and put each struct in afterwards");
        return;
    }
    if (!deeper(r)) { r->deep--; return; }
    while (ty(r, q).k == Y_ARR) { int in = ty(r, q).to; q = real_kind(r, in) == Y_ARR ? real(r, in) : in; }
    struct type y = ty(r, q); int at = leaf(r, E_ID, intern(r, "v_"));
    if (k == Y_ARR && y.k == Y_PTR && !y.nnotes && is_char(r, y.to)) {      /* a table of "..." */
        int all = 1;
        leaves(r, t, v, at, &ls, 0);
        for (size_t i = 0; i < ls.n && all && !r->bad; i++) all = static_text(r, ls.v[i].e);
        if (all && !r->bad) { size_t from = r->tmp.n; ints_add(&r->tmp, W_TEXT); ints_add(&r->tmp, 0); int n = keep(r, from); r->types.v[q].notes = n; r->types.v[q].nnotes = 2; r->types.v[q].twin = 0; }
        ls.n = 0;
    }
    leaves(r, t, v, at, &ls, 0);
    for (size_t i = 0; i < ls.n && !r->bad; i++) lasting(r, ls.v[i].t, ls.v[i].e, whose == LOCAL_LIST && y.k == Y_STRUCT ? LOCAL_STRUCTS : whose);
    free(ls.v);
    r->deep--;
}
static int is_blank(const struct reader *r, int id) { const char *s = say(r, id); size_t n = strlen(s); return spaces(s, n, 0) == n; }
static int zero_list(struct reader *r)      /* { 0 } */
{
    int x = make(r, (struct node){.k = E_ITEM, .a = leaf(r, E_NUM, W_ZERO)}); size_t from = r->tmp.n;
    ints_add(&r->tmp, x);
    int at = keep(r, from);
    return make(r, (struct node){.k = E_INIT, .at = at, .n = 1});
}
static int tabled(struct reader *r, int name)
{
    int known = map_get(&r->w.tables, name);
    if (known >= 0) return known;
    map_set(&r->w.tables, name, 0);
    int t = map_get(&r->globals, name), v = map_get(&r->values, name), file = r->w.file, line = r->w.line;
    struct ints scope = TAKE(r->scope), blocks = TAKE(r->blocks);
    scope_open(r);
    if (v < 0 && map_has(&r->hasinit, name)) no(r, "what it starts as is not understood");
    if (v < 0) v = zero_list(r);
    lasting(r, t, v, FOREVER);
    if (!r->bad) {
        map_set(&r->w.tables, name, 1);
        struct node n = nd(r, v);
        if (n.k == E_INIT && n.n) { int q = fits(r, t, n, leaf(r, E_ID, name)); if (!r->bad && !is_blank(r, q)) ints_add(&r->w.starts, q); }
    }
    struct ints s = TAKE(r->scope), b = TAKE(r->blocks);
    free(s.v); free(b.v);
    r->scope = scope; r->blocks = blocks; r->w.file = file; r->w.line = line;
    return !r->bad;
}

/* ---- expressions */
static int is_float(struct reader *r, int e)
{
    struct node n = snd(r, e);
    if (n.k == E_NUM) { const char *s = say(r, n.s); return !(s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) && (strchr(s, '.') || strchr(s, 'e') || strchr(s, 'E')); }
    if (n.k == E_BIN) return (n.s == W_ADD || n.s == W_SUB || n.s == W_MUL || n.s == W_DIV) && (is_float(r, n.a) || is_float(r, n.b));
    if (n.k == E_UN) return (n.s == W_ADD || n.s == W_SUB) && is_float(r, n.a);
    if (n.k == E_IF) return is_float(r, n.b) || is_float(r, n.c);
    if (n.k == E_CHR || n.k == E_SIZET || n.k == E_SIZEE) return 0;
    int t = typ(r, e);
    if (r->bad) return 0;
    struct type y = ty(r, real(r, t)); const char *s = say(r, y.text);
    return y.k == Y_INT && (strstr(s, "float") || strstr(s, "double"));
}
/* A written number that is no 0, and not above most (0: any). What else is constant GCC sees by itself, and drops the check. */
static int constant(const struct reader *r, int e, unsigned long long most) { if (snd(r, e).k != E_NUM) return 0; struct num v = fold(r, e); return v.ok && !v.neg && v.v && (!most || v.v <= most); }
static int chopped(struct reader *r, int op) { const char *s = say(r, op); size_t n = strlen(s); return part_of(r, op, 0, n ? n - 1 : 0); }      /* += without its = */
static int no_lock(struct reader *r, int e) { struct node n = snd(r, e); if (n.k != E_UN || n.s != W_AND) return 1; int t = typ(r, n.a); return r->bad || real_kind(r, t) != Y_STRUCT || real_text(r, t) != W_MUTEX; }
static int addr_code(struct reader *r, int e) { return place_code(r, snd(r, e).a); }      /* e is &x: x */
static int parallel_code(struct reader *r, int e);
static int thread_code(struct reader *r, int f, int e)
{
    struct node n = nd(r, e);
    if (f == W_TIME_MS) { if (n.n) no(r, "time_ms() takes nothing"); return intern(r, "par_time_()"); }
    if (!n.n) { no(r, "wrong number of arguments"); return 0; }
    if (f == W_PARALLEL) return parallel_code(r, e);
    struct node a = snd(r, arg(r, n, 0)); int says = no_lines(r, f);
    if (a.k != E_UN || a.s != W_AND) { wrong(r, "", says, "() needs the address of something", 0, ""); return 0; }
    int x = strip(r, a.a), t = 0, p = 0;
    if (f == W_WAIT_ON || f == W_WAIT_UNTIL || f == W_WAKE_ONE || f == W_WAKE_ALL) {
        int count = f == W_WAIT_ON ? 2 : f == W_WAIT_UNTIL ? 3 : 1, m = count > 1 && n.n == count ? arg(r, n, 1) : 0;
        if (n.n == count) t = typ(r, x);
        if (r->bad) return 0;
        if (n.n != count || real_text(r, t) != W_CONDITION || m && no_lock(r, m)) no(r, "wait_on() needs &s->c and &s->m, where c is a condition and m a mutex; wake_one() and wake_all() need &s->c");
        if (!pure(r, x) || m && !pure(r, m)) wrong(r, "", says, "() with side effects", 0, "");
        if (count == 3 && !r->bad && (kind_at(r, arg(r, n, 2)) != Y_INT || is_float(r, arg(r, n, 2)))) no(r, "wait_until() needs a whole number, as in time_ms() + 100");
        p = place_code(r, x);
        if (count == 1) return FILL(f == W_WAKE_ALL ? "par_wake_(&$, 1)" : "par_wake_(&$, 0)", p);
        int q = addr_code(r, m);
        if (count == 2) return FILL("par_wait_on_(&$, &$)", p, q);
        int until = code(r, arg(r, n, 2));
        return FILL("par_wait_until_(&$, &$, $)", p, q, until);
    }
    if (f == W_LOCK || f == W_UNLOCK) {
        if (no_lock(r, arg(r, n, 0))) no(r, "lock() and unlock() need &s->m, where m is a mutex");
        p = place_code(r, x);
        return FILL("par_$_(&$)", says, p);
    }
    t = typ(r, x);
    if (r->bad) return 0;
    if (ty(r, real(r, t)).fixed) no(r, "changes something const");
    if (!noted_any(r, t, W_ATOM)) wrong(r, "", f, "() needs the address of an _Atomic number", 0, "");
    int want = f == W_AT_CAS ? 5 : 2, ok = n.n - 1 == want;
    for (int i = want == 5 ? 3 : 2; ok && i < n.n; i++) ok = fold(r, arg(r, n, i)).ok;
    if (!ok) { wrong(r, "", f, "() with other arguments than expected", 0, ""); return 0; }
    if (want == 5) {
        struct node o = snd(r, arg(r, n, 1)); int u = o.k == E_UN && o.s == W_AND ? strip(r, o.a) : 0, v = u ? id_of(r, u) : 0, q = v ? typ(r, u) : 0;
        if (r->bad) return 0;
        if (!v || real_kind(r, q) != Y_INT || ty(r, real(r, q)).fixed || !same(r, q, t) || !scope_get(r, v)) no(r, "the expected value has to be the address of a local number of the same type");
        if (is_ptr(r, arg(r, n, 2))) no(r, "a pointer becomes a number");
        p = place_code(r, x);
        int w = code(r, arg(r, n, 2));
        return FILL("$(&$, &$, $, 0, 5, 5)", f, p, v, w);
    }
    if (is_ptr(r, arg(r, n, 1))) no(r, "a pointer becomes a number");
    p = place_code(r, x);
    int w = code(r, arg(r, n, 1));
    return FILL("$(&$, $, 5)", f, p, w);
}
static int take_code(struct reader *r, struct node n)
{
    int x = strip(r, arg(r, n, 0)), t = typ(r, x), k = nd(r, x).k;
    if (r->bad) return 0;
    if (n.n != 1 || k != E_MEM && k != E_AT || !pure(r, x)) { no(r, "TAKE needs a member or an element"); return 0; }
    int kind = real_kind(r, t), up = typ(r, nd(r, x).a);
    if (r->bad) return 0;
    if (kind == Y_PTR && !(noted(r, t, W_OWNED) && noted(r, t, W_OPT))) no(r, "TAKE needs an OWNED OPT pointer");
    if (kind != Y_PTR && kind != Y_STRUCT || !holds(r, t, H_OWNED) || shrinks(r, t)) no(r, "TAKE needs something that owns memory");
    if (ty(r, real(r, t)).fixed || ty(r, real(r, up)).fixed || real_kind(r, up) == Y_PTR && ty(r, to_of(r, up)).fixed) no(r, "changes something const");
    int c = kind == Y_PTR ? pointer(r, t) : type_new(r, (struct type){.k = kind, .text = real_text(r, t)});
    int a = spelled_as(r, c, "t_"), b = place_code(r, x), d = place_code(r, x), s = spelled(r, c, W_NONE);
    return FILL("({ $ = $; $ = ($){0}; t_; })", a, b, d, s);
}
static int is_known(const struct reader *r, int f, int name) { return f == map_get(&r->known, name); }
static int code_(struct reader *r, int e, int with);
/* The argument a for the parameter name: its text, and what has to be true of it first at the end of pre. e: the call. */
static int single(struct reader *r, int e);
static int arg_code(struct reader *r, int e, int f, int i, const struct map *m, struct ints *pre)
{
    struct node call = nd(r, e); struct type y = ty(r, f); int name = r->kids.v[y.params + i * 2], t = r->kids.v[y.params + i * 2 + 1], a = arg(r, call, i), fname = direct(r, e), rt = real(r, t), k = ty(r, rt).k;
    if (!fname) fname = intern(r, "None");
    for (int j = 0; j < 2; j++) {
        int c = with_type(r, t, j ? W_K_WITH : W_K_BELOW);
        if (c <= 0) continue;
        c = subst(r, c, m);
        int fine = pure(r, c);
        if (!fine || !pure(r, a)) if (j || !fine) wrong(r, "what ", name, " needs depends on something with side effects", 0, "");
        for (int b = 0; b < call.n; b++) apart(r, c, arg(r, call, b));
        if (j) { int q = code(r, c); if (map_has(&r->lib, fname) || fname == W_F_QSORT) q = need(r, q, "value", name, e); else q = need(r, q, "with", name, e); ints_add(pre, q); }
    }
    if (r->bad) return 0;
    int below = with_type(r, t, W_K_BELOW);
    if (below > 0) {      /* the second check is word for word what the function counts on. Without it -1 would be a large number here and a small one there, and so would a number that does not fit in the parameter */
        int x = code(r, a), n = subst(r, below, m), v = intern(r, "v_"), id = leaf(r, E_ID, v), same = pairs_of(r, E_BIN, W_LT, id, n);
        n = code(r, n); id = check_add(r, (struct check){.kind = K_INDEX, .i = x, .n = n, .name = name, .node = e}, "below"); id = number_of(r, id);
        scope_open(r); scope_add(r, v, rt); same = code(r, same); int s = spelled(r, rt, v); scope_close(r);
        return FILL("({ $ = CK_($, $, $); NEED_($, $); v_; })", s, x, n, id, same, id);
    }
    if (k != Y_PTR) { if (is_ptr(r, a)) no(r, "a pointer where something else belongs"); return code(r, a); }
    int nothing = null(r, a), opt = noted(r, t, W_OPT), text = noted(r, t, W_TEXT), count = with_type(r, t, W_COUNT), own = noted(r, t, W_OWNED);
    if (noted(r, t, W_K_FIXED) && map_has(&r->lib, fname)) { if (!nothing) wrong(r, "", fname, "() needs NULL for ", name, ", or & and a pointer"); return W_ZERO; }
    if (text && count < 0 && snd(r, a).k == E_STR) {
        if (!ty(r, real(r, ty(r, rt).to)).fixed) wrong(r, "\"...\" may not be written to: ", name, " has to be a const char *", 0, "");
        return code(r, a);
    }
    if (nothing) { if (!opt) wrong(r, "null for ", name, ", which has no OPT", 0, ""); return code(r, a); }
    if (!is_ptr(r, a)) { no(r, "a number where a pointer belongs"); return 0; }
    if (!pure(r, a)) no(r, "a pointer argument with side effects");
    int x = strip(r, a), with = 0, addr = is_addr(r, x), from = typ(r, a);
    if (addr) {      /* &s.cap together with s.ptr, which it goes with */
        int z = strip(r, nd(r, x).a); struct ints dep = {0};
        counted(r, z, &dep);
        with = dep.n > 0;
        for (size_t d = 0; d < dep.n && with; d++) {
            int want = pairs_of(r, E_MEM, dep.v[d], nd(r, z).a, 0), found = 0;
            for (int b = 0; b < call.n; b++) found |= same_expr(r, arg(r, call, b), want, 0, 0) && noted(r, r->kids.v[y.params + b * 2 + 1], W_OWNED);
            with = found;
        }
        free(dep.v);
    }
    if (r->bad) return 0;
    int to = ty(r, rt).to, fixed = ty(r, to).fixed, have_fixed = ty(r, to_of(r, from)).fixed;
    if (have_fixed && !fixed && !own) wrong(r, "const memory for ", name, ", which may be written", 0, "");
    if ((is_known(r, f, W_F_MEMSET) || is_known(r, f, W_F_MEMCPY) || is_known(r, f, W_F_MEMMOVE)) && !fixed && holds(r, to_of(r, from), H_RAW)) no(r, "memset over pointers");
    if (text) {
        if (!is_char(r, to_of(r, from))) no(r, "text that is not char");
        int bare = single(r, a);
        if (bare) { wrong(r, "", bare, " is used as text, and without a note it points to one char: write TEXT after it", 0, ""); return 0; }
        if (have_fixed && !fixed) wrong(r, "const memory for ", name, ", which may be written", 0, "");
        int p = code(r, a), l = length(r, a), c = FILL("$ has a zero at its end", p), spot = check_add(r, (struct check){.kind = K_NEEDS, .i = c, .name = name, .node = e}, "str");
        spot = number_of(r, spot);
        int sure = measured(r, a), q = sure ? opt ? p : FILL("TXT_($, $)", p, spot) : opt ? FILL("($ ? STR_($, $, $) : 0)", p, p, l, spot) : FILL("STR_($, $, $)", p, l, spot);
        if (!fixed) { int s = spelled(r, ptr_to(r, to), W_NONE); q = FILL("($)$", s, q); }
        if (fname == W_F_SNPRINTF || fname == W_F_SPRINTF) {
            int d0 = code(r, arg(r, call, 0)), n0 = fname == W_F_SPRINTF ? length(r, arg(r, call, 0)) : code(r, arg(r, call, 1)), d1 = code(r, arg(r, call, 0));
            int w = FILL("(__UINTPTR_TYPE__)($) >= (__UINTPTR_TYPE__)($) + ($) || (__UINTPTR_TYPE__)($) + $ <= (__UINTPTR_TYPE__)($)", p, d0, n0, p, l, d1);
            w = need(r, w, "over", name, e); ints_add(pre, w);
        }
        if (count < 0) return q;
    }
    int out = with ? code_(r, a, 1) : code(r, a), c = count > 0 ? subst(r, count, m) : leaf(r, E_NUM, W_ONE);
    if (is_known(r, f, W_F_FREE) || own && ty(r, to).k == Y_VOID) return out;
    if (own && !same(r, t, from)) no(r, "one kind of pointer becomes another");
    if (!pure(r, c)) wrong(r, "the length of ", name, " depends on an argument with side effects", 0, "");
    int both = pairs_of(r, E_COMMA, 0, a, c);
    for (int b = 0; b < call.n; b++) apart(r, both, arg(r, call, b));
    if (with) return out;
    struct node many = snd(r, c); int bare = many.k == E_NUM && (many.s == W_ONE || many.s == W_ZERO) || ty(r, to).k == Y_VOID ? 0 : single(r, a);
    if (bare) { wrong(r, "", bare, " is given to a function that needs more than one element: write COUNT(...) after it here too", 0, ""); return 0; }
    int have = length_as(r, t, a, 0), g = opt ? code(r, a) : 0, n = code(r, c);
    n = opt ? FILL("!($) || $ >= (size_t)($)", g, have, n) : FILL("$ >= (size_t)($)", have, n);
    n = need(r, n, "arg", name, e); ints_add(pre, n);
    int row = with_type(r, t, W_K_ROWS);
    if (row > 0) { row = subst(r, row, m); row = row_fit(r, row, a, !fixed && !own); }
    if (row > 0) ints_add(pre, row);
    return out;
}
static int call_code(struct reader *r, int e)
{
    struct node n = nd(r, e); int f = callee(r, e), name = direct(r, e);
    if (r->bad) return 0;
    struct type y = ty(r, f);
    if (name && thread_word(name)) return thread_code(r, name, e);
    if (name == W_N_TAKE) return take_code(r, n);
    if (n.n * 2 != y.nparams) { no(r, "wrong number of arguments"); return 0; }
    int busy_arg = 0;
    if (!all_pure(r, e)) for (int i = 0; i < n.n && !busy_arg; i++) busy_arg = !pure(r, arg(r, n, i)) && kind_at(r, arg(r, n, i)) != Y_STRUCT;
    if (busy_arg) { struct hoisted h = {0}; if (hoist_args(r, e, &h)) { int x = code(r, h.e); return FILL("({ $ $; })", h.pre, x); } }
    for (int i = 0; i < n.n; i++) match(r, r->kids.v[y.params + i * 2 + 1], arg(r, n, i));
    if (r->bad) return 0;
    if ((knows(r, e, W_F_FREE) || knows(r, e, W_F_REALLOC)) && !null(r, arg(r, n, 0)) && is_ptr(r, arg(r, n, 0))) { int t = typ(r, arg(r, n, 0)); if (is_system(r, to_of(r, t))) wrong(r, "", name, "() of something that has its own way to end", 0, ""); }
    struct map m = {0}; struct ints pre = {0}, out = {0};
    arg_map(r, f, n, &m);
    for (int i = 0; i < n.n && !r->bad; i++) { int x = arg_code(r, e, f, i, &m, &pre); ints_add(&out, x); }
    int x = 0, a0 = out.n ? out.v[0] : 0, a1 = out.n > 1 ? out.v[1] : 0;
    if (!r->bad) {
        size_t from = r->tmp.n;
        for (size_t i = 0; i < out.n; i++) { int o = out.v[i]; ints_add(&r->tmp, o); }
        int all = join(r, from, ", ");
        if (name) x = FILL("$($)", name, all);
        else { int g = code(r, n.a), q = need(r, intern(r, "f_ != 0"), "call", 0, e); x = FILL("({ __auto_type f_ = $; $; f_; })($)", g, q, all); }
        if (knows(r, e, intern(r, "strcpy"))) x = FILL("({ char *d_ = $; const char *q_ = $; __builtin_memmove(d_, q_, __builtin_strlen(q_) + 1); d_; })", a0, a1);
        if (knows(r, e, intern(r, "strcat"))) x = FILL("({ char *d_ = $; const char *q_ = $; __builtin_memmove(d_ + __builtin_strlen(d_), q_, __builtin_strlen(q_) + 1); d_; })", a0, a1);
        if (knows(r, e, W_F_MEMCHR)) { int s = spelled(r, y.to, W_NONE); x = FILL("(($)$)", s, x); }
        if (knows(r, e, W_F_QSORT)) {
            int s = spelled(r, to_of(r, r->kids.v[y.params + 1]), W_NONE), n1 = out.v[1], g = id_of(r, arg(r, n, 3));
            if (!g) g = id_of(r, snd(r, arg(r, n, 3)).a);
            map_set(&r->w.helps, W_F_QSORT, 1);
            x = FILL("crust_sort_($, $, sizeof($), (int (*)(const void *, const void *))$)", a0, n1, s, g);
        }
        if (knows(r, e, W_F_SPRINTF)) {      /* no more than there is room for, and then it has to have been all */
            int d = arg(r, n, 0), few = single(r, d);
            if (few) wrong(r, "", few, " is used as an array, and without a note it points to one char: write COUNT(...) after it", 0, "");
            size_t at = r->tmp.n;
            for (size_t i = 1; i < out.n; i++) { int o = out.v[i]; ints_add(&r->tmp, o); }
            int rest = join(r, at, ", "), l = length(r, d), q = need(r, intern(r, "k_ < 0 || (size_t)k_ < n_"), "fits", name, e);
            x = FILL("({ size_t n_ = $; int k_ = snprintf($, n_, $); $; k_; })", l, a0, rest, q);
        }
        if (knows(r, e, W_F_MALLOC)) x = FILL("calloc(1, $)", a0);
        if (knows(r, e, W_F_REALLOC)) {
            int p = arg(r, n, 0), old = null(r, p) ? 0 : length(r, p), t = r->kids.v[ty(r, map_get(&r->known, W_F_FREE)).params + 1];
            old = length_as(r, t, p, old);
            x = FILL("REALLOC_($, $, $)", a0, old, a1);
        }
        int gives = with_type(r, f, W_K_GIVES);
        if (gives > 0) {
            int v = intern(r, "v_"), it = intern(r, "it"), id = leaf(r, E_ID, v);
            map_set(&m, it, id);
            int c = subst(r, gives, &m);
            if (pure(r, c) && real_kind(r, y.to) != Y_PTR && gives_still(r, f, n, gives)) { scope_open(r); scope_add(r, v, y.to); int s = spelled(r, y.to, v), g = code(r, c); x = FILL("({ $ = $; ASSUME_($); v_; })", s, x, g); scope_close(r); }
        }
        for (size_t i = 0; i < pre.n; i++) { int p = pre.v[i]; ints_add(&r->tmp, p); }
        ints_add(&r->tmp, x);
        x = join(r, from, ", "); x = FILL("($)", x);
    }
    map_free(m); free(pre.v); free(out.v);
    return x;
}
static int single(struct reader *r, int e)      /* a parameter without COUNT or TEXT that keeps its value: it leads to one element, whatever the caller has. Its name, or 0 */
{
    struct node n = snd(r, e); struct fn f = r->fns.v[r->o.fn];
    if (r->bad || n.k != E_ID || map_has(&r->o.set_ids, n.s)) return 0;
    struct type p = ty(r, f.t); int t = scope_get(r, n.s), is = 0;
    for (int i = 0; i < p.nparams; i += 2) is |= r->kids.v[p.params + i] == n.s;
    if (!is || !t || f.name == W_MAIN || real_kind(r, t) != Y_PTR || real_kind(r, to_of(r, t)) == Y_VOID) return 0;
    return noted(r, t, W_COUNT) || noted(r, t, W_TEXT) ? 0 : n.s;
}
static void indexed(struct reader *r, struct node n)      /* n is a[b]: without this the program would always stop there */
{
    int name = single(r, n.a); struct node b = snd(r, n.b);
    if (!name || b.k == E_NUM && b.s == W_ZERO) return;
    if (is_char(r, to_of(r, scope_get(r, name)))) wrong(r, "", name, " is used as an array, and without a note it points to one char: write TEXT or COUNT(...) after it", 0, "");
    else wrong(r, "", name, " is used as an array, and without a note it points to one element: write COUNT(...) after it", 0, "");
}
static int at_code(struct reader *r, int e)
{
    struct node n = nd(r, e), c = snd(r, n.a);
    if (r->w.bare) { int a = code(r, n.a), b = code(r, n.b); return FILL("$[$]", a, b); }
    indexed(r, n);
    int t = typ(r, n.a);
    if (r->bad) return 0;
    struct type a = ty(r, real(r, t));
    if (c.k == E_CALL && a.k == Y_PTR) {
        int f = callee(r, strip(r, n.a));
        if (r->bad) return 0;
        if (!noted(r, f, W_OWNED)) {
            if (!pure(r, n.b)) no(r, "indexes the result of something with side effects");
            int s = spelled_as(r, ptr_to(r, a.to), "t_"), st = store(r, intern(r, "t_"), real(r, t), strip(r, n.a)), i = code(r, n.b), q = ck(r, i, intern(r, "t___n"), 0, "at", 0, e);
            return FILL("(*({ $ = 0; size_t t___n = 0; $ t_ + $; }))", s, st, q);
        }
    }
    struct num size = {0};
    if (a.k == Y_ARR && a.size) size = fold(r, a.size);
    if (c.k == E_AT && size.ok) {
        int d = digits(r, size), unchecked = ahead(r, n.b, d), x = code(r, n.a), i = code(r, n.b);
        if (unchecked) return FILL("($)[(unsigned long long)($)]", x, i);
        int q = ck(r, i, d, 0, "at", 0, e);
        return FILL("($)[$]", x, q);
    }
    if (!pure(r, n.a)) no(r, "indexes the result of something with side effects");
    apart(r, n.a, n.b);
    if (c.k == E_ID && (a.k == Y_ARR && (size.ok || !is_fixed(r, a.size) && same_each(r, a.size)) && !is_table(r, strip(r, n.a)) || a.k == Y_PTR && same_each(r, n.a))) {
        int l = length(r, n.a);
        if (ahead(r, n.b, l)) { int x = code(r, n.a), i = code(r, n.b); return FILL("($)[(unsigned long long)($)]", x, i); }
    }
    int x = code(r, n.a), i = code(r, n.b), l = length(r, n.a);
    int q = ck(r, i, l, 0, "at", 0, e);
    return FILL("($)[$]", x, q);
}
static int member_code(struct reader *r, int e)
{
    struct node n = nd(r, e);
    if (!r->w.bare && !r->w.inside && in_union(r, e)) {
        if (!pure(r, e)) no(r, "a union in something with side effects");
        int c = r->bad ? 0 : when_of(r, e);
        c = code(r, c); c = need(r, c, "when", 0, e);
        int a = code(r, n.a);
        return FILL("($, $.$)", c, a, n.s);
    }
    typ(r, e);      /* says what is wrong with it */
    int q = r->bad || r->w.bare ? 0 : cached(r, e);
    if (q) return q;
    int a = code(r, n.a);
    if (n.s == W_ENTRY) return a;
    return FILL("$.$", a, n.s);
}
static int address(struct reader *r, int x, int with)
{
    struct node n = nd(r, x);
    if (n.k == E_AT) { indexed(r, n); apart(r, n.a, n.b); int a = code(r, n.a), i = code(r, n.b), l = length(r, n.a), q = ck(r, i, l, 1, "amp", 0, x); return FILL("(($) + $)", a, q); }
    struct node b = n;
    while (b.k == E_MEM) b = snd(r, b.a);
    if (b.k != E_ID && b.k != E_AT) no(r, "the address of something temporary");
    int again = r->w.regrows && same_expr(r, x, r->w.regrows, 0, 0);
    if (!again && is_row(r, x)) wrong(r, "the address of the length of rows, ", n.s, "", 0, "");
    if (is_count(r, x) && !with && !again) wrong(r, "the address of a length, ", n.s, "", 0, "");
    int t = typ(r, x);
    if (r->bad) return 0;
    if (n.k == E_MEM && noted(r, t, W_K_ATMOST) && !again) wrong(r, "the address of a limited number, ", n.s, "", 0, "");
    if (n.k == E_MEM && noted(r, t, W_STAYS)) wrong(r, "the address of ", n.s, ", which STAYS", 0, "");
    int k = real_kind(r, t);
    if (k == Y_PTR && n.k == E_ID) no(r, "the address of a pointer: what it is given to has to say what it leads to, after its own star, as in void make(const char *OWNED TEXT *out)");
    if (k == Y_PTR || k == Y_ARR) no(r, "the address of a pointer or array");
    if (tag_of(r, x)) wrong(r, "the address of ", n.s, ", which says what is in a union", 0, "");
    int p = place_code(r, x);
    return FILL("(&$)", p);
}
static int step_code(struct reader *r, int e)      /* x++ and the like */
{
    struct node n = nd(r, e); int up = n.s == W_INC, x = strip(r, n.a);
    plainset(r, x);
    if (is_row(r, x)) wrong(r, "", nd(r, x).s, " is the length of rows: write x = x + 1", 0, "");
    int m = in_flux(r, x) ? 0 : limit(r, x);
    if (m && n.k == E_POST && !pure(r, x)) no(r, "changes a limited number in a place with side effects");
    int p = place_code(r, x), q = n.k == E_POST ? FILL("($$)", p, n.s) : FILL("($$)", n.s, p);
    if (!m) return q;
    p = place_code(r, x); p = up ? FILL("$ < $", p, m) : FILL("$ > 0", p);
    p = need(r, p, "post", 0, e);
    return FILL("($, $)", p, q);
}
static int unary_code(struct reader *r, int e, int with)
{
    struct node n = nd(r, e); int x = strip(r, n.a); struct node z = nd(r, x);
    if (is_func(r, x)) { int g = 0; if (n.s != W_MUL && n.s != W_AND && n.s != W_NOT) no(r, "arithmetic on a function"); g = code(r, x); return n.s == W_NOT ? FILL("(!$)", g) : g; }
    if (r->bad) return 0;
    if (n.s == W_MUL && z.k == E_POST && z.s == W_INC && is_ptr(r, z.a)) {
        int p = id_of(r, z.a), l = plus(r, p, "__n");
        if (!p || !scope_get(r, p)) { no(r, "steps a pointer"); return 0; }
        int t = typ(r, z.a), s = spelled_as(r, pointer(r, t), "o_"), q = ck(r, W_ZERO, l, 0, "at", 0, e);
        return FILL("(*({ $ = $; $; $ = $ + 1; $ -= 1; o_; }))", s, p, q, p, p, l);
    }
    if (n.s == W_MUL) { if (z.k == E_UN && z.s == W_AND) return code(r, z.a); int a = pairs_of(r, E_AT, 0, n.a, leaf(r, E_NUM, W_ZERO)); return code(r, a); }
    if (n.s == W_AND) return address(r, x, with);
    if (is_step(n)) return step_code(r, e);
    if (is_ptr(r, x) && n.s != W_NOT) no(r, "arithmetic on a pointer");
    int g = code(r, n.a);
    return FILL("($$)", n.s, g);
}
static int binary_code(struct reader *r, int e)
{
    struct node n = nd(r, e); int p = is_ptr(r, n.a), sum = n.s == W_ADD || n.s == W_SUB, by = n.s == W_DIV || n.s == W_MOD, shift = n.s == W_SHL || n.s == W_SHR;
    if (p && sum && !is_ptr(r, n.b)) {
        if (n.s == W_SUB) no(r, "goes backwards from a pointer");
        apart(r, n.a, n.b);
        int a = code(r, n.a), i = code(r, n.b), l = length(r, n.a), q = ck(r, i, l, 1, "add", 0, e);
        return FILL("(($) + $)", a, q);
    }
    if ((is_func(r, n.a) || is_func(r, n.b)) && n.s != W_EQ && n.s != W_NE && n.s != W_LAND && n.s != W_LOR) no(r, "arithmetic on a function");
    if (n.s == W_SUB && !p && is_ptr(r, n.b)) no(r, "arithmetic on a pointer");
    if (r->bad) return 0;
    if ((by || shift) && !(by && (is_float(r, n.a) || is_float(r, n.b))) && !r->w.bare && !constant(r, n.b, by ? 0 : 31)) {
        if (!pure(r, n.b)) {
            int c = intern(r, "d_ != 0");
            if (shift) { int w = pure(r, n.a) ? code_plain(r, n.a) : W_ZERO; c = FILL("(unsigned long long)d_ < 8 * sizeof(+($))", w); }
            int d = code(r, n.b);
            c = need(r, c, "div", 0, e);
            int a = code(r, n.a);
            return FILL("({ __auto_type d_ = $; $; $ $ d_; })", d, c, a, n.s);
        }
        int a = code(r, n.a), d = code(r, n.b), c = 0;
        if (by) c = FILL("$ != 0", d); else { int w = code(r, n.a); c = FILL("(unsigned long long)($) < 8 * sizeof(+($))", d, w); }
        c = need(r, c, "div", 0, e); d = code(r, n.b);
        return FILL("($ $ ($, $))", a, n.s, c, d);
    }
    int a = code(r, n.a), b = code(r, n.b);
    return FILL("($ $ $)", a, n.s, b);
}
static int cast_code(struct reader *r, int e)
{
    struct node n = nd(r, e); struct type t = ty(r, real(r, n.t));
    if (t.k != Y_VOID && (t.k == Y_FUNC || is_func(r, n.a))) no(r, "a cast of a function");
    if (r->bad) return 0;
    if (t.k == Y_VOID) { int x = code(r, n.a); return FILL("((void)($))", x); }
    if (t.k == Y_PTR) {
        if (!null(r, n.a)) {
            if (!is_ptr(r, n.a)) no(r, "a number becomes a pointer");
            length_as(r, n.t, n.a, 0);
            int f = typ(r, n.a);
            if (!r->bad && ty(r, to_of(r, f)).fixed && !ty(r, t.to).fixed) lost(r, n.a);
        }
    } else if (t.k != Y_INT) no(r, "a strange cast");
    int s = spelled(r, n.t, W_NONE), x = code(r, n.a);
    return FILL("(($)($))", s, x);
}
static int literal_code(struct reader *r, struct node n)
{
    int raw = holds(r, n.t, H_RAW);
    if (raw && real_kind(r, n.t) == Y_ARR) { no(r, "an array of pointers made in an expression"); return 0; }
    if (!raw) { int s = spelled(r, n.t, W_NONE), l = list_code(r, n); return FILL("(($)$)", s, l); }
    if (real_kind(r, n.t) != Y_STRUCT && real_kind(r, n.t) != Y_UNION) { no(r, "{ } around one value"); return 0; }
    struct hoisted h = lift(r, n); int c = struct_type(r, n.t), s = spelled_as(r, c, "v_"); struct node v = nd(r, h.e); int l = list_code(r, v), f = fits(r, c, v, 0);
    return FILL("({ $ $ = $; $ v_; })", h.pre, s, l, f);
}
static int regrow(struct reader *r, int x, int b, int op)      /* s->p = ... */
{
    struct node n = nd(r, x); int o = typ(r, n.a); struct members m = members(r, o); int q = member(r, m, n.s), plain_set = op == W_SET, text = noted(r, q, W_TEXT), count = with_type(r, q, W_COUNT), opt = noted(r, q, W_OPT);
    if (r->bad) return 0;
    if (plain_set && in_flux(r, x) && map_has(&r->w.have, n.s)) {
        int opening = r->w.opening, flux = r->w.flux, word = intern(r, "t_"), s = spelled(r, pointer(r, q), word);
        if (opening) r->w.flux = 0;      /* worked out before anything changes */
        r->w.opening = 0;
        int st = store(r, word, real(r, q), b), row = with_type(r, q, W_K_ROWS);
        if (row > 0) { row = about(r, row, x); row = row_fit(r, row, b, 0); }
        if (row > 0) st = FILL("$ $;", st, row);
        r->w.flux = flux;
        int p = place_code(r, x);
        return FILL("({ $ = 0; size_t t___n = 0; $ $ $ = t___n; $ = t_; })", s, st, opening ? opening : W_NONE, map_get(&r->w.have, n.s), p);
    }
    if (plain_set && text && noted(r, q, W_OWNED)) {
        if (count >= 0 || !pure(r, x)) no(r, "OWNED TEXT with a COUNT, or in a place with side effects");
        int temp_word = intern(r, "t_"), s = spelled(r, pointer(r, q), temp_word), st = store(r, temp_word, real(r, q), b), z = zeroed(r, q, temp_word, intern(r, "t___n"), x, b), p = place_code(r, x);
        return FILL("({ $ = 0; size_t t___n = 0; $ (void)($); $ = t_; })", s, st, z, p);
    }
    if (plain_set && text) {
        if (count >= 0 || !static_text(r, b)) wrong(r, "", n.s, " is TEXT, so it may only point to \"...\" written in the program", 0, "");
        only_read(r, q, b);
        if (null(r, b) && !opt) wrong(r, "null for ", n.s, ", which has no OPT", 0, "");
        int p = place_code(r, x), v = code(r, b);
        return FILL("($ = $)", p, v);
    }
    if (plain_set && count < 0 && !noted(r, q, W_FROM) && !noted(r, q, W_STAYS) && !is_count(r, x)) {
        if (!pure(r, x)) no(r, "changes a pointer in a place with side effects");
        int temp_word = intern(r, "t_"), s = spelled(r, pointer(r, q), temp_word), st = store(r, temp_word, real(r, q), b), z = need(r, intern(r, opt ? "!t_ || t___n >= 1" : "t___n >= 1"), "fit", 0, x), p = place_code(r, x), row = with_type(r, q, W_K_ROWS);
        if (row > 0) { row = about(r, row, x); row = row_fit(r, row, b, 0); }
        if (row > 0) z = FILL("$; $", z, row);
        return FILL("({ $ = 0; size_t t___n = 0; $ $; $ = t_; })", s, st, z, p);
    }
    static const char old[] = "a pointer in memory can only change together with its length, in statements right after each other or in one assignment of the struct";
    int y = strip(r, b), from = with_type(r, q, W_FROM); struct node c = nd(r, y), len = {0};
    if (count > 0) len = snd(r, count);
    if (!plain_set || c.k != E_CALL || from < 0 || len.k != E_ID || in_union(r, x) || opt || noted(r, q, W_OWNED)) { no(r, old); return 0; }
    int called = id_of(r, c.a), f = callee(r, y);
    if (called) map_set(&r->w.regrown, called, 1);
    if (r->bad) return 0;
    int gives = with_type(r, f, W_FROM), cap = pairs_of(r, E_MEM, len.s, n.a, 0), amp = pairs_of(r, E_UN, W_AND, cap, 0), times = 0;
    if (gives < 0 || noted(r, f, W_OPT) || !pure(r, x)) { no(r, old); return 0; }
    if (id_of(r, from) != intern(r, "any")) {
        struct map z = {0};
        arg_map(r, f, c, &z);
        int a = subst(r, gives, &z), w = about(r, from, x);
        map_free(z);
        if (!same_expr(r, a, w, 0, 0)) no(r, "memory from another arena than FROM says");
    }
    struct ints dep = {0};
    counted(r, cap, &dep);
    for (int i = 0; i < c.n; i++) times += same_expr(r, arg(r, c, i), amp, 0, 0);
    if (dep.n != 1 || dep.v[0] != n.s || times != 1) no(r, old);
    free(dep.v);
    if (!r->bad && holds(r, to_of(r, q), H_PTR)) no(r, "memory that is not cleared becomes something with pointers in it");
    r->w.regrows = cap;
    int word = intern(r, "t_"), s = spelled(r, pointer(r, q), word), st = store(r, word, pointer(r, q), y);
    r->w.regrows = 0;
    int l = code(r, cap), fits_in = FILL("t___n >= (size_t)($)", l); size_t from_here = r->tmp.n;
    fits_in = need(r, fits_in, "fit", 0, x);
    for (int i = 0; i < m.n && !r->bad; i += 2) {      /* what may be at most as much as the length still is */
        int k = r->kids.v[m.at + i], most = with_type(r, r->kids.v[m.at + i + 1], W_K_ATMOST);
        if (most <= 0 || k != len.s && !has_name(r, most, len.s)) continue;
        int p = pairs_of(r, E_MEM, k, n.a, 0), a = place_code(r, p), most_code = limit(r, p), ok = FILL("$ <= $", a, most_code);
        ok = need(r, ok, "fitmax", 0, p); ok = FILL(" $;", ok);
        ints_add(&r->tmp, ok);
    }
    if (r->bad) { r->tmp.n = from_here; return 0; }
    int rest = join(r, from_here, ""), p = place_code(r, x);
    return FILL("({ $ = 0; size_t t___n = 0; $ $;$ $ = t_; })", s, st, fits_in, rest, p);
}
static int set_code(struct reader *r, int e)
{
    struct node n = nd(r, e); int x = strip(r, n.a), t = typ(r, x), b = n.b; struct node z = nd(r, x);
    if (r->bad) return 0;
    struct type y = ty(r, real(r, t));
    match(r, real(r, t), b);
    if (z.k == E_MEM && y.k == Y_PTR) { int up = typ(r, z.a); if (!r->bad && ty(r, real(r, up)).fixed) no(r, "changes something const"); }
    if (y.fixed && (y.k == Y_PTR && z.k != E_ID || y.k == Y_STRUCT || y.k == Y_FUNC || y.k == Y_ARR)) no(r, "changes something const");
    if (r->bad) return 0;
    if (y.k == Y_FUNC) { if (n.s != W_SET) no(r, "arithmetic on a function"); int p = place_code(r, n.a), v = code(r, b); return FILL("($ = $)", p, v); }
    if (y.k == Y_STRUCT && holds(r, t, H_RAW) && !shrinks(r, t)) {
        if (n.s != W_SET) no(r, "arithmetic on a struct");
        int row = r->w.row;
        if (long_rows(r, t)) { int k = z.k == E_AT || z.k == E_UN && z.s == W_MUL ? rows_of(r, z.a) : 0; r->w.row = k > 0 ? k : 0; }
        int s = spelled_as(r, simple_type(r, real(r, t), 0), "w_"), v = code(r, b), p = place_code(r, n.a);
        r->w.row = row;
        return FILL("({ $ = $; $ = w_; })", s, v, p);
    }
    if (y.k == Y_PTR) {
        if (z.k == E_MEM) return regrow(r, x, b, n.s);
        if (z.k == E_ID && !scope_get(r, z.s)) no(r, "a pointer in a global");
        if (z.k == E_AT || z.k == E_UN) no(r, "a pointer in a list needs a note that says what it is, after its own star: const char *OWNED TEXT *v");
        else if (z.k != E_ID) no(r, "a pointer in memory can only change together with its length, in statements right after each other or in one assignment of the struct");
        if (n.s != W_SET) no(r, "steps a pointer");
        int s = store(r, z.s, real(r, t), b), row = rows_of(r, x);
        if (row <= 0 && !r->bad && long_rows(r, y.to)) no(r, "how long the rows are is not known here");
        row = row_fit(r, row, b, 0);
        if (row > 0) s = FILL("$ $;", s, row);
        return FILL("({ $ $; })", s, z.s);
    }
    if (y.k == Y_ARR) no(r, "assigns an array");
    if (y.k == Y_STRUCT && shrinks(r, t)) no(r, "overwrites something that STAYS");
    if ((y.k == Y_STRUCT || y.k == Y_UNION) && holds(r, t, H_PTR)) {
        struct node l = snd(r, b);
        if (l.k == E_LIT) { int s = spelled(r, l.t, W_NONE), v = list_code(r, l), f = fits(r, l.t, l, 0), p = code(r, n.a); return FILL("({ $ v_ = $; $ $ = v_; })", s, v, f, p); }
        no(r, l.k != E_AT && l.k != E_MEM && l.k != E_ID ? "a struct with pointers from an expression" : "copies a struct with pointers");
    }
    plainset(r, x);
    int m = in_flux(r, x) ? 0 : limit(r, x), opening = in_flux(r, x) ? r->w.opening : 0;
    if (is_ptr(r, b)) no(r, "a pointer becomes a number");
    struct node w = z;
    while (w.k == E_MEM) w = snd(r, w.a);
    if (w.k == E_AT) { apart(r, w.a, b); apart(r, w.b, b); }
    if (m && n.s != W_SET) { if (!pure(r, x)) no(r, "changes a limited number in a place with side effects"); int op = chopped(r, n.s); b = pairs_of(r, E_BIN, op, x, b); }
    if (r->bad) return 0;
    if (is_row(r, x)) {      /* before anything changes */
        int flux = r->w.flux;
        if (n.s != W_SET && !m) { if (!pure(r, x)) no(r, "changes the length of rows in a place with side effects"); int op = chopped(r, n.s); b = pairs_of(r, E_BIN, op, x, b); }
        if (opening) { r->w.flux = 0; r->w.opening = 0; }
        int row = row_change(r, x), s = spelled_as(r, simple_type(r, real(r, t), 0), "w_"), v = code(r, b);
        r->w.flux = flux;
        int p = place_code(r, n.a), most = W_NONE;
        if (m) { most = FILL("w_ <= $", m); most = need(r, most, "setmax", 0, e); most = FILL("$;", most); }
        return FILL("({ $ = $; $ $ $ $ = w_; })", s, v, row, most, opening ? opening : W_NONE, p);
    }
    if (opening) {      /* what it becomes is worked out before anything changes */
        int flux = r->w.flux;
        r->w.flux = 0; r->w.opening = 0;
        int s = spelled_as(r, simple_type(r, real(r, t), 0), "w_"), v = code(r, b);
        r->w.flux = flux;
        int p = place_code(r, n.a);
        return FILL("({ $ = $; $ $ = w_; })", s, v, opening, p);
    }
    int p = place_code(r, n.a);
    if (!m) { int v = code(r, b); return FILL("($ $ $)", p, n.s, v); }
    int s = spelled_as(r, simple_type(r, real(r, t), 0), "w_"), v = code(r, b), q = FILL("w_ <= $", m);
    q = need(r, q, "setmax", 0, e);
    return FILL("($ = ({ $ = $; $; w_; }))", p, s, v, q);
}
static int code_(struct reader *r, int e, int with)
{
    struct node n = nd(r, e);
    switch (n.k) {
    case E_PAR: { int x = code(r, n.a); return FILL("($)", x); }
    case E_NUM: case E_CHR: case E_STR: return n.s;
    case E_ID: { typ(r, e); if (is_global(r, n.s) && holds(r, map_get(&r->globals, n.s), H_RAW) && !r->bad && !tabled(r, n.s)) no(r, "a global with pointers"); return n.s; }
    case E_SIZET: { int s = spelled(r, n.t, W_NONE); return FILL("sizeof($)", s); }
    case E_SIZEE: {
        struct node x = snd(r, n.a);
        if (x.k != E_ID && x.k != E_MEM && x.k != E_AT && x.k != E_STR && !(x.k == E_UN && x.s == W_MUL)) no(r, "sizeof of a calculation");
        int s = code_plain(r, n.a);
        return FILL("sizeof($)", s);
    }
    case E_AT: return at_code(r, e);
    case E_MEM: return member_code(r, e);
    case E_UN: return unary_code(r, e, with);
    case E_POST: return step_code(r, e);
    case E_BIN: return binary_code(r, e);
    case E_IF: { int a = code(r, n.a), b = code(r, n.b), c = code(r, n.c); return FILL("($ ? $ : $)", a, b, c); }
    case E_COMMA: { int a = code(r, n.a), b = code(r, n.b); return FILL("($, $)", a, b); }
    case E_CAST: return cast_code(r, e);
    case E_LIT: return literal_code(r, n);
    case E_SET: return set_code(r, e);
    case E_CALL: return call_code(r, e);
    default: no(r, "init"); return 0;
    }
}
static int code(struct reader *r, int e) { int x = 0; if (r->bad) return 0; if (deeper(r)) x = code_(r, e, 0); r->deep--; return r->bad ? 0 : x; }

/* ---- statements */
static int stmt_code(struct reader *r, int s);
static int window(struct reader *r, int at, int n, int *used);
static int lone(struct reader *r, int s)      /* a statement without { } */
{
    size_t from = r->tmp.n; int used = 0;
    ints_add(&r->tmp, s);
    int at = keep(r, from), x = window(r, at, 1, &used);
    return used || r->bad ? x : stmt_code(r, s);
}
static int block_code(struct reader *r, int s) { int x = lone(r, s); return nd(r, s).k == S_BLOCK ? x : FILL("{ $ }", x); }
static int return_pointer(struct reader *r, int e, int t, int f)      /* t: what the function f returns */
{
    int text = noted(r, f, W_TEXT), opt = noted(r, f, W_OPT), count = with_type(r, f, W_COUNT), gives = with_type(r, f, W_K_GIVES), nothing = null(r, e);
    if (!noted(r, f, W_OWNED) && !noted(r, f, W_FROM)) no(r, "returns a pointer without OWNED");
    if (nothing && !opt) no(r, "returns null without OPT");
    kept(r, f);
    int row = with_type(r, f, W_K_ROWS);
    if (row > 0 && !noted(r, f, W_OWNED)) no(r, "returns rows of a list that it does not own");
    if (row <= 0 && !r->bad && long_rows(r, to_of(r, t))) no(r, "returns rows without saying how long they are");
    row = row_fit(r, row, e, 0);
    if (r->bad) return 0;
    if (gives > 0 || (!pure(r, e) || text) && !nothing) {
        int pre = 0, h = temp_of(r, t, e, &pre), q = 0;
        if (text) {
            if (!is_char(r, to_of(r, t))) no(r, "text that is not char");
            int sure = text_from(r, e);
            q = sure ? opt ? W_ONE : h : opt ? FILL("!$ || ZERO_($, $__n)", h, h, h) : FILL("($ && ZERO_($, $__n))", h, h, h);
            q = need(r, q, "str", 0, strip(r, e));
        } else {
            int n = W_ONE;
            if (count > 0) { n = code(r, count); n = FILL("(size_t)($)", n); }
            q = opt ? FILL("!$ || $__n >= $", h, h, n) : FILL("$__n >= $", h, n);
            q = need(r, q, "retlen", 0, strip(r, e));
            if (row > 0) q = FILL("$; $", q, row);
        }
        if (gives > 0 && !r->bad) {
            int it = intern(r, "it"), id = leaf(r, E_ID, h); struct map m = {0};
            map_set(&m, it, id);
            int c = subst(r, gives, &m);
            map_free(m);
            c = code(r, c); c = need(r, c, "gives", 0, strip(r, e)); q = FILL("$; $", q, c);
        }
        int s = spelled(r, pointer(r, t), h);
        return FILL("{ $ = 0; size_t $__n = 0; $ $; return $; }", s, h, pre, q, h);
    }
    if (nothing) return intern(r, "return 0;");
    int l = length_as(r, t, e, 0), g = opt ? code(r, e) : 0, n = W_ONE;
    if (count > 0) { n = code(r, count); n = FILL("(size_t)($)", n); }
    int q = opt ? FILL("!$ || $ >= $", g, l, n) : FILL("$ >= $", l, n);
    q = need(r, q, "retlen", 0, e); g = code(r, e);
    if (row > 0) q = FILL("$; $", q, row);
    return FILL("{ $; return $; }", q, g);
}
static int return_code(struct reader *r, int e)
{
    int f = r->fns.v[r->o.fn].t, t = ty(r, f).to, k = real_kind(r, t);
    if (!e) { if (k != Y_VOID) no(r, "return without a value"); return intern(r, "return;"); }
    if (k == Y_PTR) return return_pointer(r, e, t, f);
    if (is_ptr(r, e)) no(r, "returns a pointer as a number");
    match(r, t, e);
    int gives = with_type(r, f, W_K_GIVES);
    if (gives <= 0 || r->bad) { int x = code(r, e); return FILL("return $;", x); }
    kept(r, f);
    int v = intern(r, "v_"), it = intern(r, "it"), id = leaf(r, E_ID, v); struct map m = {0};
    map_set(&m, it, id);
    int c = subst(r, gives, &m);
    map_free(m);
    scope_open(r); scope_add(r, v, t); c = code(r, c); scope_close(r);
    int s = spelled(r, t, v), x = code(r, e);
    c = need(r, c, "gives", 0, e);
    return FILL("{ $ = $; $; return v_; }", s, x, c);
}
static int is_literal_zero(const struct reader *r, int e) { return e && is_empty_list(r, e); }
static int var_code_(struct reader *r, struct node v);
static int var_code(struct reader *r, struct node v)      /* first: the sizes that sized_once() made are not below zero, and all of it together fits in memory */
{
    size_t from = r->tmp.n; struct type first = ty(r, v.t); int on_stack = first.k == Y_ARR, t = v.t, pre = 0;
    if (varies(r, t)) {
        int all = intern(r, "1.0"), rest = intern(r, "1"), size = 0;
        for (struct type y = first; y.k == Y_ARR || y.k == Y_PTR; y = ty(r, t)) {
            t = y.to;
            if (y.k == Y_PTR || !y.size) continue;
            int d = code(r, y.size);
            all = FILL("$ * (double)($ ? $ : 1)", all, d, d);
            if (is_fixed(r, y.size)) continue;
            if (!on_stack || y.size != first.size) rest = FILL("$ && $", rest, d);      /* only the outer one can be 0 */
            size = y.size;
        }
        int one = spelled(r, t, W_NONE), q = FILL(on_stack ? "$ && $ * (double)sizeof($) <= 0x1p30" : "$ && $ * (double)sizeof($) <= 0x1p46", rest, all, one);
        pre = need(r, q, "size", 0, size);
    }
    r->tmp.n = from;
    int x = r->bad ? 0 : var_code_(r, v);
    return pre && !r->bad ? FILL("$; $", pre, x) : x;
}
static int var_code_(struct reader *r, struct node v)
{
    int t = v.t, name = v.s, rt = real(r, t), init = v.a, fixed = noted(r, t, W_STATIC); struct type y = ty(r, rt); struct node in = nd(r, init);
    if (y.k == Y_ARR) for (struct type z = y; z.k == Y_ARR && !r->bad; z = ty(r, real(r, z.to))) if (!is_fixed(r, z.size) && !tool_name(r, id_of(r, z.size))) no(r, "an array whose size is not constant");
    if (r->bad) return 0;
    if ((fixed || y.k == Y_ARR) && holds(r, rt, H_PTR) && (fixed || init && !is_literal_zero(r, init))) {
        if (y.k == Y_PTR) no(r, "a static pointer");
        if (!r->bad) lasting(r, t, init ? init : make(r, (struct node){.k = E_INIT}), fixed ? FOREVER : LOCAL_LIST);
        if (scope_get(r, name)) wrong(r, "", name, " hides another variable", 0, "");
        if (tool_name(r, name) && !v.c) no(r, "a name that the tool uses itself");
        if (r->bad) return 0;
        scope_add(r, name, t);
        int s = spelled(r, t, name);
        if (!init) return FILL(fixed ? "static $;" : "$;", s);
        int l = list_code(r, in), q = fits(r, t, in, leaf(r, E_ID, name));
        return FILL(fixed ? "static $ = $; $" : "$ = $; $", s, l, q);
    }
    if (tool_name(r, name) && !v.c) no(r, "a name that the tool uses itself");
    if (scope_get(r, name)) wrong(r, "", name, " hides another variable", 0, "");
    if (y.k == Y_PTR && fixed) no(r, "a static pointer");
    if (r->bad) return 0;
    if (y.k == Y_PTR) {
        int alone = pointer(r, t), s = spelled(r, alone, name), q = FILL("$ = 0; __attribute__((unused)) size_t $__n = 0;", s, name);
        scope_add(r, name, alone);
        int row = with_type(r, ty(r, t).nnotes ? t : rt, W_K_ROWS);
        if (row > 0) { if (!noted(r, rt, W_OWNED)) no(r, "rows of another list: a variable for them has to be OWNED. Use the list itself, or give it to a function"); same_row(r, row); map_set(&r->w.rows, name, row); }
        else map_drop(&r->w.rows, name);
        if (!init) return q;
        int st = store(r, name, alone, init);
        row = row_fit(r, row, init, 0);
        if (row > 0) st = FILL("$ $;", st, row);
        q = FILL("$ $", q, st);
        return q;
    }
    if (y.k == Y_STRUCT && holds(r, rt, H_PTR)) {
        int c = simple_type(r, rt, 0), s = spelled(r, c, name), q = FILL("$ = {0};", s);
        scope_add(r, name, ty(r, t).fixed ? t : c);
        if (!init || is_literal_zero(r, init)) return q;
        int e = init;
        if (in.k == E_INIT) e = make(r, (struct node){.k = E_LIT, .t = c, .at = in.at, .n = in.n});
        int x = code(r, e), from = in.k == E_INIT ? c : typ(r, init);
        if (!r->bad && !same(r, c, from)) no(r, "another kind of struct");
        return FILL("$ $ = $;", q, name, x);
    }
    if (init && in.k != E_INIT) match(r, rt, init);
    else if (init && holds(r, rt, H_RAW)) { struct leafs ls = {0}; leaves(r, t, in, leaf(r, E_ID, name), &ls, 0); free(ls.v); }
    if (init && in.k != E_INIT && is_ptr(r, init) && !(y.k == Y_ARR && is_char(r, y.to) && snd(r, init).k == E_STR)) no(r, "a pointer becomes a number");
    int s = spelled(r, t, name), x = !init ? 0 : in.k == E_INIT ? list_code(r, in) : code(r, init);
    scope_add(r, name, t);
    if (!init) return FILL(fixed ? "static $;" : "$;", s);
    return FILL(fixed ? "static $ = $;" : "$ = $;", s, x);
}
static int head_code(struct reader *r, struct node n) { int a = n.b ? code(r, n.b) : W_NONE, b = n.c ? code(r, n.c) : W_NONE; return FILL(" for (; $; $) ", a, b); }
static int stmt_code_(struct reader *r, struct node n)
{
    size_t from = r->tmp.n;
    switch (n.k) {
    case S_BLOCK: {
        scope_open(r);
        for (int i = 0; i < n.n && !r->bad; i++) {
            int used = 0, x = window(r, n.at + i, n.n - i, &used);
            if (used) i += used - 1; else if (!r->bad) x = stmt_code(r, r->kids.v[n.at + i]);
            ints_add(&r->tmp, x);
        }
        scope_close(r);
        int x = r->bad ? 0 : join(r, from, "\n");
        return FILL("{\n$\n}", x);
    }
    case S_EMPTY: return n.s ? n.s : W_SEMI;
    case S_EXPR: { int x = code(r, n.a); return FILL("$;", x); }
    case S_IF: { int c = code(r, n.a), a = block_code(r, n.b), b = n.c ? block_code(r, n.c) : 0; return n.c ? FILL("if ($) $ else $", c, a, b) : FILL("if ($) $", c, a); }
    case S_WHILE: { int c = code(r, n.a), b = block_code(r, n.b); return FILL("while ($) $", c, b); }
    case S_SWITCH: { int c = code(r, n.a), b = block_code(r, n.b); return FILL("switch ($) $", c, b); }
    case S_DO: { int b = block_code(r, n.b), c = code(r, n.a); return FILL("do $ while ($);", b, c); }
    case S_FOR: {
        scope_open(r);
        int a = stmt_code(r, n.a), h = 0; struct twice two = twice(r, n);
        if (two.head) h = head_code(r, n);
        int g = head_code(r, n), b = block_code(r, n.d);
        scope_close(r);
        return two.head ? FILL("{ $ $ {$$ } else {$$ } }", a, two.head, h, two.body, g, b) : FILL("{ $$$ }", a, g, b);
    }
    case S_CASE: { if (!n.a) return intern(r, "default: ;"); int x = code_plain(r, n.a); return FILL("case $: ;", x); }      /* GCC works it out, and refuses what is not constant */
    case S_BREAK: return intern(r, "break;");
    case S_CONTINUE: return intern(r, "continue;");
    case S_GOTO: return FILL("goto $;", n.s);
    case S_LABEL: return FILL("$: ;", n.s);
    case S_RETURN: return return_code(r, n.a);
    case S_DECL: for (int i = 0; i < n.n && !r->bad; i++) { int x = var_code(r, nd(r, r->kids.v[n.at + i])); ints_add(&r->tmp, x); } return r->bad ? 0 : join(r, from, " ");
    default: no(r, "not a statement"); return 0;
    }
}
static void placed(struct reader *r, struct node n)      /* the error is about this statement */
{
    if (r->w.fixed) return;
    struct text t = {0};
    put(&t, say(r, r->why));
    size_t i = 0;
    while (i + 1 < t.n && !(t.v[i] == ':' && t.v[i + 1] == ' ')) i++;
    i = i + 1 < t.n ? i + 2 : 0;
    at_line(r, n.file, n.line);
    for (; i < t.n; i++) text_add(&r->msg, t.v[i]);
    r->why = name_of(&r->names, &r->msg); r->w.fixed = 1;
    free(t.v);
}
static int stmt_code(struct reader *r, int s)
{
    if (r->bad) return 0;
    struct node n = nd(r, s); int x = 0;
    r->w.file = n.file; r->w.line = n.line;
    if (deeper(r)) x = stmt_code_(r, n);
    r->deep--;
    r->w.file = n.file; r->w.line = n.line;
    if (r->bad) placed(r, n);
    return r->bad ? 0 : x;
}

/* ---- members of a struct that change one after the other: l->v = malloc(n * sizeof *l->v); if (!l->v) return 0; l->n = n;
 * How much the pointers really lead to is noted before the first change, and kept up to date. After the last one, and before leaving halfway, all has to fit again.
 * In between nobody else may look at the struct: so only the first may call anything but malloc() and the like. */
static int same_kind(struct reader *r, int a, int b) { int t = typ(r, a), u = typ(r, b); return r->bad || ty(r, real(r, t)).text == ty(r, real(r, u)).text; }
static int untouched(struct reader *r, int e)      /* changes nothing, and does not go by a length that may be wrong now */
{
    struct ints all = {0}; int ok = 1;
    walk(r, e, &all);
    for (size_t i = 0; i < all.n && ok && !r->bad; i++) {
        int z = all.v[i]; struct node x = nd(r, z);
        if (x.k == E_SET || x.k == E_POST || x.k == E_LIT || is_step(x)) ok = 0;
        else if (x.k == E_CALL && direct(r, z) == W_N_TAKE) ok = x.n == 1 && in_flux(r, arg(r, x, 0));
        else if (x.k == E_CALL) ok = knows(r, z, W_F_MALLOC) || knows(r, z, W_F_CALLOC) || knows(r, z, W_F_REALLOC) || knows(r, z, intern(r, "strlen"));
        else if (x.k == E_MEM) {
            if (in_union(r, z)) { ok = 0; continue; }
            int t = typ(r, z);
            if (!r->bad && real_kind(r, t) == Y_PTR && noted(r, t, W_COUNT) && !in_flux(r, z)) ok = !same_kind(r, x.a, r->w.flux);
        }
    }
    free(all.v);
    return ok && !r->bad;
}
static int stays_put(struct reader *r, int base)      /* where the struct is does not depend on what changes in it, or in another one of its kind */
{
    struct ints all = {0}; int ok = pure(r, base);
    walk(r, base, &all);
    for (size_t i = 0; i < all.n && ok && !r->bad; i++) {
        int z = all.v[i]; struct node x = nd(r, z);
        if (x.k == E_CALL || x.k == E_IF || x.k == E_CAST) ok = 0;
        if (x.k != E_MEM) continue;
        if (in_union(r, z)) { ok = 0; continue; }
        int t = typ(r, z), k = r->bad ? 0 : real_kind(r, t);
        if (k == Y_INT || k == Y_PTR && noted(r, t, W_COUNT)) ok = !same_kind(r, x.a, base);
    }
    free(all.v);
    return ok && !r->bad;
}
static int goes(struct reader *r, int s)      /* what comes after it is not reached from here */
{
    struct node n = nd(r, s);
    if (n.k == S_BLOCK) return n.n > 0 && goes(r, r->kids.v[n.at + n.n - 1]);
    if (n.k == S_EXPR) { int e = strip(r, n.a), d = nd(r, e).k == E_CALL ? direct(r, e) : 0, f = d ? map_get(&r->fn, d) : -1; return d && (knows(r, e, W_F_EXIT) || knows(r, e, W_F_ABORT) || f >= 0 && r->fns.v[f].stops); }
    return n.k == S_RETURN || n.k == S_BREAK || n.k == S_CONTINUE || n.k == S_GOTO;
}
static int part(struct reader *r, struct node s, int *matters)      /* the member that this statement changes, or 0. matters: something goes together with it */
{
    if (s.k != S_EXPR) return 0;
    struct node e = snd(r, s.a);
    if (e.k != E_SET && e.k != E_POST && !is_step(e)) return 0;
    int x = strip(r, e.a);
    if (nd(r, x).k != E_MEM || in_union(r, x)) return 0;
    int t = typ(r, x), k = r->bad ? 0 : real_kind(r, t);
    if (k == Y_PTR) { *matters = 1; return e.k == E_SET && e.s == W_SET && with_type(r, t, W_COUNT) > 0 && !noted(r, t, W_TEXT) && !noted(r, t, W_FROM) && !noted(r, t, W_STAYS) ? x : 0; }
    if (k != Y_INT || tag_of(r, x)) return 0;
    *matters = is_count(r, x) || limits_some(r, x);
    return r->bad ? 0 : x;
}
static int affected(struct reader *r, int x, struct ints *out)      /* the pointers whose length has to be right after x has changed. 0: it can not be done this way */
{
    struct node n = nd(r, x); struct ints dep = {0}; int t = typ(r, n.a), ok = !r->bad; struct members m = members(r, t);
    if (kind_at(r, x) == Y_PTR) ints_add(&dep, n.s); else counted(r, x, &dep);
    for (size_t i = 0; i < dep.n && ok && !r->bad; i++) {
        int name = dep.v[i], q = member(r, m, name), have = 0;
        ok = real_kind(r, q) == Y_PTR && !noted(r, q, W_TEXT);
        for (size_t j = 0; j < out->n; j++) have |= out->v[j] == name;
        if (!have) ints_add(out, name);
    }
    free(dep.v);
    return ok && !r->bad;
}
static int all_fits(struct reader *r, const struct ints *names)      /* everything goes together again */
{
    size_t from = r->tmp.n; int flux = r->w.flux; struct ints lim = {0};
    for (size_t i = 0; i < names->n && !r->bad; i++) {
        int p = pairs_of(r, E_MEM, names->v[i], flux, 0), t = typ(r, p);
        if (r->bad) break;
        int c = about(r, with_type(r, t, W_COUNT), p), l = length(r, p), g = code(r, p);
        c = code(r, c);
        int q = noted(r, t, W_OPT) ? FILL("!$ || $ >= (size_t)($)", g, l, c) : FILL("$ >= (size_t)($)", l, c);
        q = need(r, q, "fit", 0, p); q = FILL("$;", q);
        ints_add(&r->tmp, q);
    }
    int t = r->bad ? 0 : typ(r, flux);
    r->w.flux = 0;
    if (!r->bad) limits(r, t, flux, &lim);
    for (size_t i = 0; i < lim.n && !r->bad; i++) {
        int p = lim.v[i], a = place_code(r, p), n = limit(r, p), q = FILL("$ <= $", a, n);
        q = need(r, q, "fitmax", 0, p); q = FILL("$;", q);
        ints_add(&r->tmp, q);
    }
    r->w.flux = flux;
    free(lim.v);
    if (r->bad) { r->tmp.n = from; return 0; }
    return join(r, from, " ");
}
static int run_of(struct reader *r, int at, int n, struct ints *names)      /* how many statements from here on change one struct, and the pointers in it that this is about */
{
    int last = 0;
    for (int j = 0; j < n && !r->bad; j++) {
        struct node s = nd(r, r->kids.v[at + j]); int matters = 0;
        if (j && s.k == S_IF && !s.c && goes(r, s.b) && untouched(r, s.a)) continue;
        int x = part(r, s, &matters);
        if (!x || r->bad) break;
        struct node e = snd(r, s.a); int base = strip(r, nd(r, x).a), t = typ(r, base);
        if (j ? !in_flux(r, x) : shrinks(r, t) || !stays_put(r, base)) break;
        if (!j) r->w.flux = base;
        if (e.k == E_SET && !untouched(r, e.b) && (j || e.s != W_SET)) break;
        size_t before = names->n;
        if (!affected(r, x, names)) { names->n = before; break; }
        if (matters) last = j + 1;
    }
    return r->bad ? 0 : last;
}
static int window(struct reader *r, int at, int n, int *used)      /* used: how many statements it took. 0: these are ordinary ones */
{
    if (r->bad || r->w.flux || r->w.bare) return 0;
    struct node one = nd(r, r->kids.v[at]);
    if (one.k != S_EXPR) return 0;
    struct ints names = {0}; struct map have = {0}; int count = run_of(r, at, n, &names), flux = r->w.flux; size_t from = r->tmp.n;
    r->w.flux = 0;
    if (r->bad) { r->w.file = one.file; r->w.line = one.line; placed(r, one); }
    if (!count || r->bad) { free(names.v); return 0; }
    r->w.file = one.file; r->w.line = one.line;
    int decl = W_NONE, opening = W_NONE;
    for (size_t i = 0; i < names.n && !r->bad; i++) {
        struct num id = {.ok = 1, .v = (unsigned long long)(unsigned)++r->w.h};
        int d = digits(r, id), g = FILL("g$_", d), p = pairs_of(r, E_MEM, names.v[i], flux, 0), l = length(r, p);
        decl = FILL("$size_t $ = 0; ", decl, g); opening = FILL("$$ = $; ", opening, g, l);
        map_set(&have, names.v[i], g);
    }
    struct node e = snd(r, one.a);
    int early = kind_at(r, e.a) != Y_PTR;
    if (r->bad) placed(r, one);
    r->w.flux = flux;
    if (early && e.k == E_SET) early = untouched(r, e.b);
    if (early) decl = FILL("$$", decl, opening);
    r->w.opening = early ? 0 : opening;
    struct map was = TAKE(r->w.have);
    map_free(was);
    r->w.have = have;
    ints_add(&r->tmp, decl);
    for (int j = 0; j < count && !r->bad; j++) {
        int k = r->kids.v[at + j], x = 0; struct node s = nd(r, k);
        if (s.k == S_IF) {
            r->w.file = s.file; r->w.line = s.line;
            int c = code(r, s.a), f = all_fits(r, &names); struct map keeps = TAKE(r->w.have);
            if (r->bad) placed(r, s);
            r->w.flux = 0;
            int b = block_code(r, s.b);
            struct map inner = TAKE(r->w.have);
            map_free(inner);
            r->w.have = keeps; r->w.flux = flux;
            x = FILL("if ($) { $ $ }", c, f, b);
        } else x = stmt_code(r, k);
        ints_add(&r->tmp, x);
    }
    int f = r->bad ? 0 : all_fits(r, &names);
    if (r->bad) placed(r, one);
    r->w.flux = 0; r->w.opening = 0;
    free(names.v);
    ints_add(&r->tmp, f);
    *used = count;
    if (r->bad) { r->tmp.n = from; return 0; }
    int all = join(r, from, "\n");
    return FILL("{ $ }", all);
}

/* ---- functions */
static void plain_free(struct reader *r, int s)      /* free((char *)p) of a const char *p: the cast is only there for C. What is freed is p, by all rules for it */
{
    struct ints all = {0};
    if (body_of(r, W_F_FREE)) return;
    walk(r, s, &all);
    for (size_t i = 0; i < all.n; i++) {
        struct node n = nd(r, all.v[i]);
        if (n.k != E_CALL || n.n != 1 || id_of(r, n.a) != W_F_FREE) continue;
        struct node c = snd(r, arg(r, n, 0));
        while (c.k == E_CAST && real_kind(r, c.t) == Y_PTR && (snd(r, c.a).k == E_ID || snd(r, c.a).k == E_MEM || snd(r, c.a).k == E_AT || snd(r, c.a).k == E_CAST)) { int in = c.a; r->kids.v[n.at] = in; c = snd(r, in); }
    }
    free(all.v);
}
static int body_code(struct reader *r, int f)      /* what is in the function number f. Read once */
{
    if (r->fns.v[f].body > 1) return r->fns.v[f].body;
    int s = ast(r, f);
    if (!r->bad) plain_free(r, s);
    if (!r->bad) s = special(r, f, s);
    if (!r->bad && r->entries.p.n) entries(r, f, s);
    if (!r->bad) r->fns.v[f].body = s;
    return s;
}
static void comparisons(struct reader *r)      /* the functions that can be for qsort */
{
    for (size_t i = 0; i < r->fn.p.n; i++) {
        int f = r->fn.p.v[i].v;
        if (r->fn.p.v[i].k < 0 || !may_compare(r, r->fns.v[f])) continue;
        int s = body_code(r, f);
        if (!r->bad) compares(r, f, s);
        r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0;      /* what is wrong with it is said later */
    }
}
struct var { int name, t; };
LIST(vars, struct var)
static int moves_(struct reader *r, int s)
{
    struct ints all = {0}; int yes = 0;
    walk(r, s, &all);
    for (size_t i = 0; i < all.n && !yes && !r->bad; i++) {
        struct node x = nd(r, all.v[i]); int step = x.k == E_SET || x.k == E_POST || is_step(x), z = strip(r, x.a), k = nd(r, z).k;
        if (step && k != E_ID) { int t = typ(r, z); yes = r->bad || holds(r, t, H_PTR) || is_count(r, z); }
        if (x.k == E_UN && x.s == W_AND && k == E_MEM) { int t = typ(r, z); yes = r->bad || real_kind(r, t) == Y_PTR || is_count(r, z); }
    }
    free(all.v);
    return yes || r->bad;
}
static int moves(struct reader *r, int f, int s)      /* whether it changes a pointer or a length in a struct by itself: in an assignment, or by giving its address away */
{
    struct vars vs = {0}; struct ints all = {0}; struct type y = ty(r, r->fns.v[f].t); int yes = 0;
    walk(r, s, &all);
    for (int i = 0; i < y.nparams; i += 2) vars_add(&vs, (struct var){r->kids.v[y.params + i], r->kids.v[y.params + i + 1]});
    for (size_t i = 0; i < all.n; i++) { struct node x = nd(r, all.v[i]); if (x.k == S_VAR) vars_add(&vs, (struct var){x.s, x.t}); }
    free(all.v);
    struct map first = {0};
    for (size_t i = 0; i < vs.n; i++) {      /* two types under one name: not worth telling apart */
        struct var v = vs.v[i]; int w = map_get(&first, v.name);
        if (w < 0) { map_set(&first, v.name, v.t); continue; }
        if ((!looks_same(r, real(r, v.t), real(r, w)) || ty(r, v.t).text != ty(r, w).text) && (real_kind(r, v.t) != Y_INT || real_kind(r, w) != Y_INT)) yes = 1;
    }
    free(vs.v);
    if (!yes) {
        struct ints scope = TAKE(r->scope), blocks = TAKE(r->blocks); size_t from = r->tmp.n; int i = r->i, deep = r->deep;
        scope_open(r);
        for (size_t k = 0; k < first.p.n; k++) scope_add(r, first.p.v[k].k, first.p.v[k].v);
        yes = moves_(r, s);
        if (r->bad && !r->dead) { r->bad = 0; r->i = i; r->deep = deep; r->tmp.n = from; }
        struct ints a = TAKE(r->scope), b = TAKE(r->blocks);
        free(a.v); free(b.v);
        r->scope = scope; r->blocks = blocks;
    }
    map_free(first);
    return yes;
}
static int is_quiet(struct reader *r, int f)      /* what it is given it does not change */
{
    struct type y = ty(r, f);
    for (int i = 1; i < y.nparams; i += 2) { int q = real(r, r->kids.v[y.params + i]); struct type p = ty(r, q); if (p.k == Y_PTR && (noted(r, q, W_OWNED) || !ty(r, p.to).fixed && holds(r, p.to, H_PTR))) return 0; }
    return 1;
}
static int stable(struct reader *r, int f, struct map *seen);
static int stable_call(struct reader *r, struct node x, struct map *seen)
{
    int c = id_of(r, x.a), lib = map_get(&r->lib, c), own = map_get(&r->fn, c), fl = flags_of(c);
    if (!c) return 0;
    if ((lib >= 0 || fl & FORMATF) && own < 0 && (lib < 0 || is_quiet(r, lib))) return 1;
    if (c == W_N_TAKE) return 0;
    if (fl & KNOWNF && c != W_F_FREE && c != W_F_MALLOC && c != W_F_CALLOC && c != W_F_REALLOC || c == W_PRINTF) return 1;
    if (own < 0) return 0;
    struct type y = ty(r, r->fns.v[own].t);
    if (r->fns.v[own].body && !noted(r, r->fns.v[own].t, W_K_UNSAFE)) return stable(r, own, seen);
    for (int i = 1; i < y.nparams; i += 2) {
        int t = r->kids.v[y.params + i], to = to_of(r, t);
        if (noted(r, t, W_OWNED) || real_kind(r, t) == Y_PTR && !ty(r, to).fixed && holds(r, to, H_PTR)) return 0;
    }
    return 1;
}
static int stable(struct reader *r, int f, struct map *seen)      /* no struct with pointers changes in it, so lengths and such pointers can be read once */
{
    if (map_has(seen, f)) return 1;
    map_set(seen, f, 1);
    int s = body_code(r, f), ok = 1;
    if (r->bad || moves(r, f, s) || !deeper(r)) return 0;
    struct ints all = {0};
    walk(r, s, &all);
    for (size_t i = 0; i < all.n && ok && !r->bad; i++) {
        struct node x = nd(r, all.v[i]);
        if (x.k == E_LIT && holds(r, x.t, H_PTR) || x.k == S_VAR && real_kind(r, x.t) == Y_STRUCT && holds(r, x.t, H_PTR)) ok = 0;
        else if (x.k == E_CALL) ok = stable_call(r, x, seen);
    }
    free(all.v);
    r->deep--;
    return ok && !r->bad;
}
static void write_begin(struct reader *r, int f)      /* after begin_fn */
{
    struct writer *w = &r->w; struct ints all = {0}; struct map seen = {0}, before = {0}; struct type y = ty(r, r->fns.v[f].t);
    w->cache.n = 0; w->on = 1; w->bare = 0; w->inside = 0; w->regrows = 0; w->loop = 0; w->fixed = 0; w->asked.n = 0;
    map_clear(&w->steady); map_clear(&w->rows);
    walk(r, r->fns.v[f].body, &all);
    for (size_t i = 0; i < all.n; i++) { struct node x = nd(r, all.v[i]); if (x.k == S_VAR) map_set(&before, x.s, 1); }
    for (int i = 0; i < y.nparams; i += 2) {
        int n = r->kids.v[y.params + i], t = r->kids.v[y.params + i + 1];
        if (real_kind(r, t) == Y_PTR && !noted(r, t, W_OPT) && !noted(r, t, W_COUNT) && !noted(r, t, W_OWNED) && !map_has(&r->o.set_ids, n) && !map_has(&before, n)) map_set(&r->w.steady, n, 1);
    }
    free(all.v); map_free(before);
    r->w.stable = stable(r, f, &seen);
    map_free(seen);
}
static void at_fn(struct reader *r, struct fn f) { at_line(r, f.file, r->t.v[f.tok].line); }
static int used_in(const struct reader *r, int body, int g, int f)
{
    const char *s = say(r, body);
    if (g == W_F_QSORT) return strstr(s, "crust_sort_(") != 0;
    return map_has(&r->lib, f) ? strstr(s, say(r, g)) != 0 : strstr(s, "crust_tok") != 0;
}
static void help(struct reader *r, struct text *t, int body)      /* the functions of special.h that the body needs, once in a file */
{
    for (size_t i = 0; i < r->w.helps.p.n; i++) {
        int g = r->w.helps.p.v[i].k, f = r->w.helps.p.v[i].v;
        if (g < 0 || !used_in(r, body, g, f)) continue;
        put(t, "\n#ifndef CRUST_HELP_"); put(t, say(r, g)); put(t, "\n#define CRUST_HELP_"); put(t, say(r, g)); put(t, "\n");
        if (g == W_F_QSORT) put(t, SORT_HELP);
        else if (!map_has(&r->lib, f)) put(t, TOKEN_HELP);
        else {
            int base = ty(r, map_get(&r->lib, g)).nparams > 4, to = spelled(r, ty(r, map_get(&r->lib, g)).to, W_NONE), b = intern(r, base ? ", int base" : ""), c = intern(r, base ? ", base" : "");
            int text = FILL("static __attribute__((unused)) $ $(const char *s, size_t *used$) { char *e = 0; $ v = $(s, &e$); *used = (size_t)(e - s); return v; }\n", to, g, b, to, f, c);
            put(t, say(r, text));
        }
        put(t, "#endif\n");
    }
}
/* The function number f as plain C with checks, as a word. Its body has to be read, and begin_fn done. */
static int function_code(struct reader *r, int f)
{
    struct fn x = r->fns.v[f]; struct ints first = {0}, later = {0}, all = {0};
    write_begin(r, f);
    struct type y = ty(r, r->fns.v[f].t);
    r->i = x.brace; r->w.file = x.file; r->w.line = r->t.v[x.tok].line;
    scope_clear(r); scope_open(r);
    for (int i = 0; i < y.nparams && !r->bad; i += 2) {
        int n = r->kids.v[y.params + i];
        if (tool_name(r, n)) { at_fn(r, x); put(&r->msg, word(&r->names, n)); put(&r->msg, ": a name that the tool uses itself"); stop(r); }
        scope_add(r, n, r->kids.v[y.params + i + 1]);
    }
    same_row(r, with_type(r, r->fns.v[f].t, W_K_ROWS));
    for (int i = 0; i < y.nparams; i += 2) if (real_kind(r, r->kids.v[y.params + i + 1]) == Y_PTR) same_row(r, with_type(r, r->kids.v[y.params + i + 1], W_K_ROWS));
    int size = intern(r, "__attribute__((unused)) size_t ");
    for (int i = 0; i < y.nparams && !r->bad; i += 2) {
        int n = r->kids.v[y.params + i], t = r->kids.v[y.params + i + 1], c = with_type(r, t, W_COUNT), opt = noted(r, t, W_OPT);
        if (real_kind(r, t) != Y_PTR) continue;
        if (c > 0) { int g = code(r, c); g = opt ? FILL("$$__n = !$ ? 0 : (size_t)($);", size, n, n, g) : FILL("$$__n = (size_t)($);", size, n, g); ints_add(&later, g); continue; }
        int q = noted(r, t, W_TEXT) ? FILL("$$__n = $ ? __builtin_strlen($) + 1 : 0;", size, n, n, n) : opt ? FILL("$$__n = $ ? 1 : 0;", size, n, n) : FILL("$$__n = 1;", size, n);
        ints_add(&first, q);
    }
    for (int i = 0; i < y.nparams && !r->bad; i += 2) {
        int n = r->kids.v[y.params + i], t = r->kids.v[y.params + i + 1]; struct type q = ty(r, t);
        for (int j = 0; j < q.nnotes; j += 2) {
            int k = r->kids.v[q.notes + j], c = r->kids.v[q.notes + j + 1];
            if (k != W_K_BELOW && k != W_K_WITH) continue;
            if (k == W_K_BELOW) c = pairs_of(r, E_BIN, W_LT, leaf(r, E_ID, n), c);
            c = code(r, c); c = FILL("ASSUME_($);", c);
            ints_add(&later, c);
        }
    }
    int body = stmt_code(r, x.body), end = W_NONE;
    if (x.stops && !r->bad) {      /* callers count on it */
        int ends = 1;
        walk(r, x.body, &all);
        for (size_t i = 0; i < all.n; i++) ends &= nd(r, all.v[i]).k != S_RETURN;
        if (!ends) no(r, "returns from a _Noreturn function");
        end = need(r, W_ZERO, "", 0, 0); end = FILL("\n$;", end);
    }
    for (size_t i = 0; i < r->w.cache.n && !r->bad; i++) {
        struct once o = r->w.cache.v[i]; int k = real_kind(r, o.t), c = 0;
        if (k == Y_PTR) { struct type q = ty(r, real(r, o.t)); c = type_new(r, (struct type){.k = Y_PTR, .to = q.to, .text = ty(r, o.t).text, .fixed = 1}); } else c = simple_type(r, o.t, 1);
        int s = spelled(r, c, o.name);
        s = FILL("__attribute__((unused)) $ = $;", s, o.path);
        ints_add(&first, s);
    }
    r->w.on = 0;
    int out = 0, casts = 0;
    if (x.cast && !r->bad) {      /* const void *a: from here on it is what it is taken for */
        int a = r->kids.v[y.params], b = r->kids.v[y.params + 2], t = r->kids.v[y.params + 1], p = spelled_as(r, t, "first_"), q = spelled_as(r, t, "second_"), s = spelled(r, t, a), u = spelled(r, t, b);
        casts = FILL("$ = $; $ = $; { $ = first_; $ = second_; (void)$; (void)$; ", p, a, q, b, s, u, a, b);
    }
    if (!r->bad) {
        struct text t = {0}; int to = r->t.v[x.brace].at;
        for (size_t i = (size_t)r->w.sent; i < r->w.parallels.n; i++) put(&t, say(r, r->w.parallels.v[i]));
        help(r, &t, body);
        for (int i = x.start; i < to; i++) text_add(&t, r->text.v[i]);
        put(&t, "{ "); put(&t, say(r, casts));
        for (size_t i = 0; i < later.n; i++) { int q = later.v[i]; ints_add(&first, q); }
        for (size_t i = 0; i < first.n; i++) { if (i) put(&t, " "); put(&t, say(r, first.v[i])); }
        put(&t, "\n"); put(&t, say(r, body)); put(&t, say(r, end)); put(&t, casts ? "\n}}\n" : "\n}\n");
        out = name_of(&r->names, &t);
        free(t.v);
    }
    free(first.v); free(later.v); free(all.v);
    return out;
}
static void writer_free(struct writer w)
{
    map_free(w.steady); map_free(w.tables); map_free(w.temps); map_free(w.moved); map_free(w.regrown); map_free(w.have); map_free(w.rows);
    free(w.log.v); free(w.cache.v); free(w.starts.v); free(w.asked.v);
    map_free(w.race); map_free(w.workers); map_free(w.helps); free(w.calls.v); free(w.parallels.v);
}

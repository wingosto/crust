/* ---- small helpers. After an error `bad` is set and only the end is left to read, so that everything returns by itself. */
#define DEEP 600
static int cur(const struct reader *r) { return r->t.v[r->i].v; }
static int cur_kind(const struct reader *r) { return r->t.v[r->i].k; }
static int next(const struct reader *r) { int last = (int)r->t.n - 1; return r->t.v[r->i < last ? r->i + 1 : last].v; }
static void stop(struct reader *r)      /* the message in msg is why */
{
    if (!r->bad) { r->why = name_of(&r->names, &r->msg); r->bad = 1; }
    r->i = (int)r->t.n - 1;
}
static void here(struct reader *r) { struct tok k = r->t.v[r->i]; at_line(r, k.file, k.line); }
static void no(struct reader *r, const char *why TEXT) { if (r->bad) return; here(r); put(&r->msg, why); stop(r); }
static void give_up(struct reader *r, const char *why TEXT) { no(r, why); r->dead = 1; }
static void put_quoted(struct reader *r, int id)      /* as repr() of Python */
{
    struct text t = {0};
    put(&t, word(&r->names, id));
    int one = 0, two = 0;
    for (size_t i = 0; i < t.n; i++) { one |= t.v[i] == '\''; two |= t.v[i] == '"'; }
    char q = one && !two ? '"' : '\'';
    text_add(&r->msg, q);
    for (size_t i = 0; i < t.n; i++) {
        unsigned char c = (unsigned char)t.v[i];
        if (c == '\\' || c == q) { text_add(&r->msg, '\\'); text_add(&r->msg, (char)c); }
        else if (c == '\n') put(&r->msg, "\\n");
        else if (c == '\r') put(&r->msg, "\\r");
        else if (c == '\t') put(&r->msg, "\\t");
        else if (c < 32 || c == 127) { char b[8]; snprintf(b, sizeof b, "\\x%02x", c); put(&r->msg, b); }
        else text_add(&r->msg, (char)c);
    }
    text_add(&r->msg, q);
    free(t.v);
}
static void no_word(struct reader *r, const char *why TEXT, int id) { if (r->bad) return; here(r); put(&r->msg, why); put_quoted(r, id); stop(r); }
static int take(struct reader *r)
{
    int v = cur(r);
    if (r->bad) return v;
    if (cur_kind(r) == T_END) { give_up(r, "the file ends in the middle of something"); return v; }
    r->i++;
    return v;
}
static void want(struct reader *r, int v)
{
    if (r->bad) return;
    if (cur(r) == v && cur_kind(r) != T_END) { r->i++; return; }
    here(r); put(&r->msg, "expected "); put_quoted(r, v); put(&r->msg, ", found "); put_quoted(r, cur(r)); stop(r);
}
static int got(struct reader *r, int v)
{
    if (r->bad || cur(r) != v || cur_kind(r) == T_END) return 0;
    r->i++;
    return 1;
}
static void skip(struct reader *r)      /* a balanced ( [ { */
{
    int n = 0;
    while (!r->bad) {
        int v = take(r);
        n += (v == W_LPAR || v == W_LBRA || v == W_LCUR) - (v == W_RPAR || v == W_RBRA || v == W_RCUR);
        if (!n) return;
        if (cur_kind(r) == T_END) { no(r, "unbalanced"); return; }
    }
}
static void attributes(struct reader *r)
{
    while (!r->bad && (cur(r) == W_ATTRIBUTE || cur(r) == W_DECLSPEC || cur(r) == W_ASM2)) {
        if (cur(r) == W_ASM2) { no(r, "inline assembly"); return; }
        take(r); skip(r);
    }
}
static int make(struct reader *r, struct node n) { return nodes_add(&r->nodes, n); }
static int leaf(struct reader *r, int k, int s) { return make(r, (struct node){.k = k, .s = s}); }
static int pairs_of(struct reader *r, int k, int s, int a, int b) { return make(r, (struct node){.k = k, .s = s, .a = a, .b = b}); }
static int type_new(struct reader *r, struct type t) { return types_add(&r->types, t); }
static int plain(struct reader *r, int k, int text) { return type_new(r, (struct type){.k = k, .text = text}); }
/* A list is gathered at the end of tmp, because lists are read inside lists, and then moved to kids */
static int keep(struct reader *r, size_t from)
{
    int at = (int)r->kids.n;
    for (size_t i = from; i < r->tmp.n; i++) ints_add(&r->kids, r->tmp.v[i]);
    r->tmp.n = from;
    return at;
}
static void tmp_pair(struct reader *r, size_t from, int k, int v)      /* a later one with the same name takes the place of the first */
{
    for (size_t i = from; i + 1 < r->tmp.n; i += 2) if (r->tmp.v[i] == k) { r->tmp.v[i + 1] = v; return; }
    ints_add(&r->tmp, k); ints_add(&r->tmp, v);
}
static void tmp_notes(struct reader *r, struct type t) { for (int i = 0; i < t.nnotes; i++) { int x = r->kids.v[t.notes + i]; ints_add(&r->tmp, x); } }
static int with_note(struct reader *r, int t, int note, int value)      /* the same type with one more note */
{
    struct type y = r->types.v[t]; size_t from = r->tmp.n;
    tmp_notes(r, y); tmp_pair(r, from, note, value);
    y.nnotes = (int)(r->tmp.n - from); y.notes = keep(r, from); y.twin = 0;
    return type_new(r, y);
}
static int noted(const struct reader *r, int t, int note)
{
    struct type y = r->types.v[t];
    for (int i = 0; i < y.nnotes; i += 2) if (r->kids.v[y.notes + i] == note) return 1;
    return 0;
}
static int real(struct reader *r, int t)
{
    int fixed = r->types.v[t].fixed;
    while (r->types.v[t].k == Y_NAMED) { int q = map_get(&r->typedefs, r->types.v[t].text); if (q < 0) { give_up(r, "a type that is not known"); return t; } t = q; fixed |= r->types.v[t].fixed; }
    if (!fixed || r->types.v[t].fixed) return t;
    if (!r->types.v[t].twin) { struct type y = r->types.v[t]; y.fixed = 1; y.twin = 0; int q = type_new(r, y); r->types.v[t].twin = q; }
    return r->types.v[t].twin;
}
static int real_text(struct reader *r, int t) { int q = real(r, t); return r->types.v[q].text; }
static int real_kind(struct reader *r, int t) { int q = real(r, t); return r->types.v[q].k; }

/* ---- whole numbers, exact as long as they fit in 64 bits */
static struct num num_of(unsigned long long v, int neg) { struct num x = {1, neg && v, v}; return x; }
static struct num num_add(struct num a, struct num b)
{
    struct num none = {0};
    if (a.neg == b.neg) return a.v + b.v < a.v ? none : num_of(a.v + b.v, a.neg);
    return a.v >= b.v ? num_of(a.v - b.v, a.neg) : num_of(b.v - a.v, b.neg);
}
static struct num num_mul(struct num a, struct num b)
{
    struct num none = {0};
    if (a.v && b.v > ~0ull / a.v) return none;
    return num_of(a.v * b.v, a.neg != b.neg);
}
static int num_less(struct num a, struct num b) { return a.neg != b.neg ? a.neg : a.neg ? a.v > b.v : a.v < b.v; }
static struct num num_read(const char *s TEXT)      /* as int(s, 0) of Python, without u and l at the end */
{
    size_t n = strlen(s), i = 0; struct num none = {0}; unsigned long long v = 0, base = 10;
    while (n && (s[n - 1] == 'u' || s[n - 1] == 'U' || s[n - 1] == 'l' || s[n - 1] == 'L')) n--;
    if (n > 2 && s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) { base = 16; i = 2; }
    else if (n > 2 && s[0] == '0' && (s[1] == 'b' || s[1] == 'B')) { base = 2; i = 2; }
    if (i == n) return none;
    int zero = base == 10 && s[0] == '0';
    for (; i < n; i++) {
        char c = s[i];
        unsigned d = is_digit(c) ? (unsigned)(c - '0') : c >= 'a' && c <= 'f' ? (unsigned)(c - 'a') + 10 : c >= 'A' && c <= 'F' ? (unsigned)(c - 'A') + 10 : 99;
        if (d >= base || zero && d || v > (~0ull - d) / base) return none;
        v = v * base + d;
    }
    return num_of(v, 0);
}
static int strip(const struct reader *r, int e) { while (r->nodes.v[e].k == E_PAR) e = r->nodes.v[e].a; return e; }
static struct num fold(const struct reader *r, int e)
{
    struct num none = {0}; struct node n = r->nodes.v[strip(r, e)];
    if (n.k == E_NUM) return num_read(word(&r->names, n.s));
    if (n.k == E_ID) { int i = map_get(&r->enums, n.s); return i < 0 ? none : r->nums.v[i]; }
    if (n.k == E_UN && n.s == W_SUB) { struct num x = fold(r, n.a); return x.ok ? num_of(x.v, !x.neg) : none; }
    if (n.k != E_BIN) return none;
    struct num a = fold(r, n.a), b = fold(r, n.b);
    if (!a.ok || !b.ok) return none;
    if (n.s == W_ADD) return num_add(a, b);
    if (n.s == W_SUB) return num_add(a, num_of(b.v, !b.neg));
    if (n.s == W_MUL) return num_mul(a, b);
    if (n.s == W_SHL) return b.neg || b.v > 63 ? none : num_mul(a, num_of(1ull << b.v, 0));
    if (n.s == W_OR) {
        if (!a.neg && !b.neg) return num_of(a.v | b.v, 0);
        if (a.v >> 63 || b.v >> 63) return none;
        unsigned long long z = (a.neg ? 0 - a.v : a.v) | (b.neg ? 0 - b.v : b.v);
        return num_of(0 - z, 1);
    }
    return none;
}

/* ---- types */
static int expr(struct reader *r); static int assign(struct reader *r); static int cond(struct reader *r);
struct decl { int name, t; };
static struct decl declarator(struct reader *r, int base, int need);
static int struct_(struct reader *r);
static int typename_(struct reader *r);
struct specs { int store, t; };      /* store: a bit for each of them */
#define IS_STATIC 1
#define IS_EXTERN 2
#define IS_TYPEDEF 4
#define IS_NORETURN 8
#define IS_OTHER 16

static int is_type(const struct reader *r, int v) { return flags_of(v) & (BASE | QUAL | STORE | SPEC) || v == W_ATOMIC || map_has(&r->typedefs, v); }
static int deeper(struct reader *r) { if (++r->deep > DEEP) give_up(r, "nested too deep"); return !r->bad; }
static int enum_(struct reader *r)
{
    take(r);
    int tag = cur_kind(r) == T_ID ? take(r) : W_NONE;
    if (cur(r) != W_LCUR || r->bad) { int k = map_get(&r->enumt, tag); return plain(r, Y_INT, k < 0 ? W_UINT : k); }
    take(r);
    struct num at = num_of(1, 1), low = num_of(0, 0), one = num_of(1, 0);
    while (!r->bad && !got(r, W_RCUR)) {
        int c = take(r);
        if (r->bad) break;
        map_set(&r->consts, c, 1);
        const char *w = say(r, c); size_t len = strlen(w);
        if (len && w[len - 1] == '_' && !r->t.v[r->i - 1].sys) { here(r); put(&r->msg, word(&r->names, c)); put(&r->msg, ": a name that the tool uses itself"); odd(r); }
        if (at.ok) at = num_add(at, one);
        if (got(r, W_SET)) { int e = cond(r); at = fold(r, e); }
        if (r->bad) break;
        if (at.ok) { int k = nums_add(&r->nums, at); map_set(&r->enums, c, k); if (num_less(at, low)) low = at; }
        got(r, W_COMMA);
    }
    if (r->bad) return 0;
    int k = low.neg ? W_INT : W_UINT;
    if (tag) map_set(&r->enumt, tag, k);
    return plain(r, Y_INT, k);
}
static struct specs specs(struct reader *r)
{
    struct specs s = {0}; int fixed = 0, base = 0, atom = 0, count = 0, first = 0; struct text words = {0};
    while (!r->bad) {
        int v = cur(r), f = flags_of(v);
        if (v == W_ATTRIBUTE || v == W_DECLSPEC) attributes(r);
        else if (f & STORE) { s.store |= v == W_STATIC ? IS_STATIC : v == W_EXTERN ? IS_EXTERN : v == W_TYPEDEF ? IS_TYPEDEF : v == W_NORETURN ? IS_NORETURN : IS_OTHER; take(r); }
        else if (v == W_ATOMIC) { take(r); atom = 1; if (got(r, W_LPAR)) { base = typename_(r); want(r, W_RPAR); } }
        else if (f & QUAL) fixed |= take(r) == W_CONST;
        else if (f & BASE) { if (count++) put(&words, " "); else first = v; put(&words, word(&r->names, v)); take(r); }
        else if (v == W_STRUCT || v == W_UNION) base = struct_(r);
        else if (v == W_ENUM) base = enum_(r);
        else if (!count && !base && map_has(&r->typedefs, v)) base = plain(r, Y_NAMED, take(r));
        else break;
    }
    if (count) base = plain(r, count == 1 && first == W_VOID ? Y_VOID : Y_INT, name_of(&r->names, &words));
    free(words.v);
    if (r->bad) return s;
    if (!base) { no_word(r, "expected a type, found ", cur(r)); return s; }
    struct type b = r->types.v[base], t = {.k = b.k, .to = b.to, .text = b.text, .fixed = fixed, .size = b.size};
    if (atom) {
        if (real_kind(r, base) != Y_INT) { no(r, "_Atomic works for numbers only"); return s; }
        r->threaded = 1; s.t = with_note(r, type_new(r, t), W_ATOM, 0); return s;
    }
    s.t = type_new(r, t);
    return s;
}
static int struct_(struct reader *r)
{
    int v = take(r), kind = v == W_UNION ? Y_UNION : Y_STRUCT, text;
    attributes(r);
    if (r->bad) return 0;
    struct text s = {0};
    if (cur_kind(r) == T_ID) { put(&s, word(&r->names, v)); put(&s, " "); put(&s, word(&r->names, take(r))); }
    else { r->anon++; put(&s, "<"); put_int(&s, r->anon); put(&s, ">"); }
    text = name_of(&r->names, &s);
    free(s.v);
    if (cur(r) == W_LCUR && deeper(r)) {
        size_t from = r->tmp.n; int open = r->i;
        take(r);
        while (!r->bad && !got(r, W_RCUR)) {
            struct specs b = specs(r);
            if (got(r, W_SEMI)) { int u = plain(r, Y_UNION, W_ANONYMOUS); tmp_pair(r, from, W_INNER, u); continue; }
            while (!r->bad) {
                struct decl d = declarator(r, b.t, 1);
                if (got(r, W_COLON)) {
                    cond(r);
                    if (r->bad) break;
                    struct type y = r->types.v[d.t]; y.params = 0; y.nparams = 0; y.twin = 0;
                    d.t = with_note(r, type_new(r, y), W_BITS, 0);
                }
                if (r->bad) break;
                tmp_pair(r, from, d.name, d.t);
                if (!got(r, W_COMMA)) break;
            }
            want(r, W_SEMI);
        }
        r->deep--;
        if (r->bad) { r->tmp.n = from; return 0; }
        struct members m = {0};
        m.n = (int)(r->tmp.n - from); m.at = keep(r, from);
        int k = shapes_add(&r->shapes, m);
        ints_add(&r->bodies, k); ints_add(&r->bodies, open);
        map_set(&r->structs, text, k);
        r->threaded |= text == W_MUTEX;
    }
    attributes(r);
    return plain(r, kind, text);
}
struct piece_of { int at, n; };      /* of kids */
static void solver_gone(struct reader *r) { want(r, W_LPAR); if (r->bad) return; here(r); put(&r->msg, word(&r->names, cur(r))); put(&r->msg, " needed the solver, which crust no longer has"); stop(r); }
static struct piece_of notes(struct reader *r)
{
    struct piece_of p = {0}; size_t from = r->tmp.n;
    while (!r->bad && flags_of(cur(r)) & NOTE) {
        int v = take(r), e = 0;
        if (v == W_N_GONE) solver_gone(r);
        if (flags_of(v) & WITHARG && !r->bad) { want(r, W_LPAR); e = expr(r); want(r, W_RPAR); }
        if (r->bad) break;
        tmp_pair(r, from, bare(r, v), e);
    }
    if (r->bad) { r->tmp.n = from; return p; }
    p.n = (int)(r->tmp.n - from); p.at = keep(r, from);
    return p;
}
static int named(struct reader *r)
{
    struct tok k = r->t.v[r->i];
#ifndef _WIN32
    if (!k.sys && (k.v == W_STDIN || k.v == W_STDOUT || k.v == W_STDERR || k.v == W_STDINP || k.v == W_STDOUTP || k.v == W_STDERRP) && !r->bad) {
        here(r); put(&r->msg, word(&r->names, k.v)); put(&r->msg, " is a name of the C library"); stop(r); return 0;
    }
#endif
    (void)k;
    return take(r);
}
static int whole_number(const struct reader *r, int e)
{
    struct node n = r->nodes.v[strip(r, e)];
    if (n.k == E_NUM || n.k == E_CHR || n.k == E_SIZET || n.k == E_SIZEE) return 1;
    if (n.k == E_ID) return map_has(&r->enums, n.s);
    return n.k == E_BIN ? whole_number(r, n.a) && whole_number(r, n.b) : (n.k == E_UN || n.k == E_CAST) && whole_number(r, n.a);
}
static int is_fixed(const struct reader *r, int size) { return !size || fold(r, size).ok || whole_number(r, size); }
static int varies(const struct reader *r, int t)      /* an array in it has a size that is worked out when it runs */
{
    for (struct type y = r->types.v[t]; y.k == Y_ARR || y.k == Y_PTR; y = r->types.v[y.to]) if (y.k == Y_ARR && !is_fixed(r, y.size)) return 1;
    return 0;
}
static struct piece_of params(struct reader *r)
{
    struct piece_of p = {0}; size_t from = r->tmp.n;
    want(r, W_LPAR);
    if (cur(r) == W_VOID && next(r) == W_RPAR) take(r);
    while (!r->bad && !got(r, W_RPAR)) {
        if (got(r, W_DOTS)) { int v = plain(r, Y_VOID, W_NONE); ints_add(&r->tmp, W_DOTS); ints_add(&r->tmp, v); continue; }
        struct specs b = specs(r); struct decl d = declarator(r, b.t, 0);
        if (r->bad) break;
        struct type y = r->types.v[d.t];
        if (y.k == Y_ARR) { struct type q = {.k = Y_PTR, .to = y.to, .notes = y.notes, .nnotes = y.nnotes}; d.t = type_new(r, q); if (y.size) d.t = with_note(r, d.t, W_COUNT, y.size); }
        if (!r->t.v[r->i - 1].sys && varies(r, d.t)) no(r, "a parameter that is an array of arrays with a variable size: give each row its own pointer, or use one array and v[i * n + k]");
        y = r->types.v[d.t];
        if (y.k == Y_PTR && r->types.v[y.to].k == Y_NAMED && real_kind(r, y.to) == Y_FN) { struct type q = {.k = Y_FUNC, .to = real(r, y.to)}; d.t = type_new(r, q); }
        ints_add(&r->tmp, d.name); ints_add(&r->tmp, d.t);
        got(r, W_COMMA);
    }
    if (r->bad) { r->tmp.n = from; return p; }
    p.n = (int)(r->tmp.n - from); p.at = keep(r, from);
    return p;
}
/* const char *OWNED TEXT *v: v leads to pointers with notes of their own. To all rules such a pointer in an array is a struct with one
 * member, W_ENTRY, and it follows what is true of those. Only when the C is written out is it a pointer again. The struct is named after what is in it. */
static void entry_name(struct reader *r, struct text *t, int x)
{
    int q = real(r, x);
    struct type y = r->types.v[q];
    if (r->bad) return;
    if (y.k == Y_PTR) { entry_name(r, t, y.to); put(t, y.fixed ? " *const" : " *"); return; }
    if (y.k == Y_FUNC || y.k == Y_FN || y.k == Y_ARR || !y.text) { no(r, "a list of this kind of pointer"); return; }
    if (y.fixed) put(t, "const ");
    if (word(&r->names, y.text)[0] == '<') put(t, "struct ");
    put(t, word(&r->names, y.text));
}
static int entry_type(struct reader *r, int t)      /* what lies in an array of t */
{
    int q = r->bad ? t : real(r, t);
    if (r->bad || r->types.v[q].k != Y_PTR || !r->types.v[q].nnotes) return t;
    struct type y = r->types.v[q]; struct text s = {0}; int fixed = y.fixed, known = 0;
    entry_name(r, &s, y.to); put(&s, " *");
    if (noted(r, q, W_OWNED)) { put(&s, " OWNED"); known++; }
    if (noted(r, q, W_OPT)) { put(&s, " OPT"); known++; }
    if (noted(r, q, W_TEXT)) { put(&s, " TEXT"); known++; }
    for (int i = 0; i < y.nnotes && !r->bad; i += 2) {
        if (r->kids.v[y.notes + i] != W_COUNT) continue;
        struct num n = fold(r, r->kids.v[y.notes + i + 1]);
        if (!n.ok && !r->row) { r->row = r->kids.v[y.notes + i + 1]; put(&s, " COUNT(its row)"); known++; continue; }      /* the pointer to the list says how long: K_ROWS */
        if (!n.ok || n.neg) { no(r, "COUNT for a pointer in a list has to be a fixed number: put the pointer in a struct with its length, and make a list of those"); break; }
        char b[32]; snprintf(b, sizeof b, " COUNT(%llu)", n.v); put(&s, b); known++;
    }
    if (known * 2 != y.nnotes) no(r, "a pointer in a list can be OWNED, OPT, TEXT and COUNT");
    int text = name_of(&r->names, &s);
    free(s.v);
    if (r->bad) return t;
    if (!map_has(&r->entries, text)) {
        struct type in = y; size_t from = r->tmp.n;
        in.fixed = 0; in.twin = 0;
        if (r->row) {
            for (int i = 0; i < y.nnotes; i += 2) { int k = r->kids.v[y.notes + i], v = k == W_COUNT ? leaf(r, E_ID, W_ROW) : r->kids.v[y.notes + i + 1]; ints_add(&r->tmp, k); ints_add(&r->tmp, v); }
            in.notes = keep(r, from);
        }
        int m = type_new(r, in);
        ints_add(&r->tmp, W_ENTRY); ints_add(&r->tmp, m);
        struct members one = {0};
        one.n = 2; one.at = keep(r, from);
        int k = shapes_add(&r->shapes, one);
        map_set(&r->structs, text, k); map_set(&r->entries, text, m);
    }
    return type_new(r, (struct type){.k = Y_STRUCT, .text = text, .fixed = fixed});
}
/* [n][m]... around the type base. The sizes are read into tmp first: the last one is the innermost. */
static void sizes(struct reader *r, int open)
{
    while (got(r, W_LBRA)) { int e = open && cur(r) == W_RBRA ? 0 : cond(r); ints_add(&r->tmp, e); want(r, W_RBRA); }
}
static int arrays(struct reader *r, int base, size_t from)
{
    if (r->tmp.n > from) {
        r->row = 0; base = entry_type(r, base);
        if (r->row) no(r, "COUNT for a pointer in an array has to be a fixed number: put the pointer in a struct with its length, and make an array of those");
        r->row = 0;
    }
    while (r->tmp.n > from) { r->tmp.n--; struct type y = {.k = Y_ARR, .to = base, .size = r->tmp.v[r->tmp.n]}; base = type_new(r, y); }
    return base;
}
static struct decl pointer_to(struct reader *r, int base, int need)      /* (*name[n])(params) or (*name)[n] */
{
    struct decl d = {0}; int fixed = 0; size_t from = r->tmp.n;
    take(r); attributes(r); want(r, W_MUL); attributes(r);
    while (!r->bad && flags_of(cur(r)) & QUAL) fixed |= take(r) == W_CONST;
    d.name = cur_kind(r) == T_ID ? named(r) : W_NONE;
    if (!d.name && need) no(r, "expected a name");
    sizes(r, 1); want(r, W_RPAR);
    if (cur(r) == W_LPAR) {
        struct type f = {.k = Y_FN, .to = base}; struct piece_of p = params(r), n = notes(r);
        f.params = p.at; f.nparams = p.n; f.notes = n.at; f.nnotes = n.n;
        struct type y = {.k = Y_FUNC, .to = type_new(r, f), .fixed = fixed};
        d.t = type_new(r, y);
    } else if (cur(r) == W_LBRA && r->tmp.n == from) {
        sizes(r, 0);
        struct type y = {.k = Y_PTR, .to = arrays(r, base, from)}; struct piece_of n = notes(r);
        y.notes = n.at; y.nnotes = n.n; d.t = type_new(r, y);
    } else no(r, "a declaration that is not understood");
    if (r->bad) { r->tmp.n = from; return d; }
    d.t = arrays(r, d.t, from);
    return d;
}
static struct decl declarator_(struct reader *r, int base, int need)
{
    struct decl d = {0}; size_t from = r->tmp.n; int inner = 0;
    while (!r->bad && cur(r) == W_MUL) {
        take(r); r->row = 0;
        base = entry_type(r, base);
        int row = r->row; r->row = 0;
        if (r->bad) return d;
        struct type y = {.k = Y_PTR, .to = base};
        if (r->types.v[base].k == Y_NAMED) { int q = real(r, base); if (r->types.v[q].k == Y_FN) { y.k = Y_FUNC; y.to = q; } }
        while (!r->bad && (flags_of(cur(r)) & QUAL || cur(r) == W_VOLATILE)) y.fixed |= take(r) == W_CONST;
        if (flags_of(cur(r)) & NOTE) {      /* *OWNED: of this pointer, as in *const */
            struct piece_of n = notes(r);
            while (!r->bad && flags_of(cur(r)) & QUAL) y.fixed |= take(r) == W_CONST;
            if (y.k != Y_PTR) no(r, "a note in the middle of this type");
            y.notes = n.at; y.nnotes = n.n; inner = n.n;
        } else inner = 0;
        if (row) {
            size_t old = r->tmp.n;
            tmp_notes(r, y); tmp_pair(r, old, W_K_ROWS, row);
            y.nnotes = (int)(r->tmp.n - old); y.notes = keep(r, old);
        }
        base = type_new(r, y);
    }
    attributes(r);
    if (r->bad) return d;
    if (inner && cur(r) == W_LPAR) { no(r, "a note in the middle of this type"); return d; }
    if (cur(r) == W_LPAR && (next(r) == W_MUL || next(r) == W_LPAR || next(r) == W_ATTRIBUTE)) return pointer_to(r, base, need);
    d.name = cur_kind(r) == T_ID && !(flags_of(cur(r)) & NOTE) && cur(r) != W_ATTRIBUTE ? named(r) : W_NONE;
    if (!d.name && need) no(r, "expected a name");
    if (inner && cur(r) == W_LPAR) { no(r, "notes about the result of a function come after its parameters"); return d; }
    if (cur(r) == W_LPAR && !r->bad) {
        struct type y = {.k = Y_FN, .to = base}; struct piece_of p = params(r);
        attributes(r);
        struct piece_of n = notes(r);
        y.params = p.at; y.nparams = p.n; y.notes = n.at; y.nnotes = n.n;
        struct type out = r->types.v[base];
        if (!r->bad && out.k == Y_PTR && noted(r, base, W_K_ROWS)) {      /* the function says it, as all else about its result */
            size_t old = r->tmp.n; int row = r->kids.v[out.notes + 1];
            tmp_notes(r, y); tmp_pair(r, old, W_K_ROWS, row);
            y.nnotes = (int)(r->tmp.n - old); y.notes = keep(r, old);
            out.notes = 0; out.nnotes = 0; out.twin = 0; y.to = type_new(r, out);
        }
        d.t = type_new(r, y);
        return d;
    }
    sizes(r, 1);
    if (r->bad) { r->tmp.n = from; return d; }
    base = arrays(r, base, from);
    struct piece_of n = notes(r);
    attributes(r);
    if (r->bad) return d;
    if (n.n && inner && r->types.v[base].k == Y_PTR) { no(r, "notes in two places"); return d; }
    if (n.n) {
        for (int i = 0; i < n.n; i += 2) r->threaded |= r->kids.v[n.at + i] == W_GUARDED;
        struct type y = r->types.v[base]; y.twin = 0;
        if (noted(r, base, W_ATOM) || noted(r, base, W_K_ROWS)) {
            tmp_notes(r, y);
            for (int i = 0; i < n.n; i += 2) { int k = r->kids.v[n.at + i], v = r->kids.v[n.at + i + 1]; tmp_pair(r, from, k, v); }
            n.n = (int)(r->tmp.n - from); n.at = keep(r, from);
        }
        y.notes = n.at; y.nnotes = n.n; base = type_new(r, y);
    }
    d.t = base;
    return d;
}
static struct decl declarator(struct reader *r, int base, int need)
{
    struct decl d = {0};
    if (deeper(r)) d = declarator_(r, base, need);
    r->deep--;
    return d;
}
static int typename_(struct reader *r)
{
    struct specs b = specs(r); struct decl d = declarator(r, b.t, 0);
    if (!r->bad && !r->t.v[r->i - 1].sys && varies(r, d.t)) no(r, "an array with a variable size can only be declared, or allocated as n * sizeof(...)");
    return d.t;
}

/* ---- expressions */
static int inits(struct reader *r, int kind, int t);
static int expr(struct reader *r)
{
    int e = assign(r);
    while (got(r, W_COMMA)) { int b = assign(r); e = pairs_of(r, E_COMMA, 0, e, b); }
    return e;
}
static int bare_of(const struct reader *r, int e) { while (r->nodes.v[e].k == E_PAR) e = r->nodes.v[e].a; return e; }
static int nothing_of(const struct reader *r, int e)      /* a = b = 0: the 0, or 0 when it is something else */
{
    int z = bare_of(r, e); struct node n = r->nodes.v[z];
    while (n.k == E_SET && n.s == W_SET) { z = bare_of(r, n.b); n = r->nodes.v[z]; }
    int v = z;
    while (n.k == E_CAST) n = r->nodes.v[bare_of(r, n.a)];
    return n.k == E_NUM && n.s == W_ZERO ? v : 0;
}
static int assign(struct reader *r)
{
    int a = 0;
    if (deeper(r)) {
        a = cond(r);
        if (!r->bad && flags_of(cur(r)) & SETS) { int op = take(r), b = assign(r); a = pairs_of(r, E_SET, op, a, b); }
    }
    r->deep--;
    return a;
}
static int unary(struct reader *r);
static int binary(struct reader *r, int low)
{
    int a = unary(r);
    while (!r->bad && cur_kind(r) == T_OP) {
        int op = cur(r), level = flags_of(op) >> 16;
        if (!level || level < low) break;
        take(r);
        int b = binary(r, level + 1);
        a = pairs_of(r, E_BIN, op, a, b);
    }
    return a;
}
static int cond(struct reader *r)
{
    int c = 0;
    if (deeper(r)) {
        c = binary(r, 1);
        if (got(r, W_ASK)) { int a = expr(r); want(r, W_COLON); int b = cond(r); c = make(r, (struct node){.k = E_IF, .a = c, .b = a, .c = b}); }
    }
    r->deep--;
    return c;
}
static int primary(struct reader *r)
{
    struct tok k = r->t.v[r->i];
    if (r->bad) return 0;
    if (got(r, W_LPAR)) {
        if (cur(r) == W_LCUR) { no(r, "a statement inside an expression"); return 0; }
        int e = expr(r);
        want(r, W_RPAR); return pairs_of(r, E_PAR, 0, e, 0);
    }
    if (k.k == T_STR) {
        struct text t = {0};
        put(&t, word(&r->names, take(r)));
        while (cur_kind(r) == T_STR) { put(&t, " "); put(&t, word(&r->names, take(r))); }
        int s = name_of(&r->names, &t);
        free(t.v);
        return leaf(r, E_STR, s);
    }
    if (k.k == T_NUM || k.k == T_CHR) return leaf(r, k.k == T_NUM ? E_NUM : E_CHR, take(r));
#ifndef _WIN32
    int s = k.v == W_STDIN || k.v == W_STDINP ? W_C_STDIN : k.v == W_STDOUT || k.v == W_STDOUTP ? W_C_STDOUT : k.v == W_STDERR || k.v == W_STDERRP ? W_C_STDERR : 0;
    if (s) { take(r); return pairs_of(r, E_CALL, 0, leaf(r, E_ID, s), 0); }
#endif
    if (k.k == T_ID && !is_type(r, k.v)) return leaf(r, E_ID, take(r));
    no_word(r, "not understood: ", k.v);
    return 0;
}
static int post(struct reader *r, int e)
{
    while (!r->bad) {
        if (got(r, W_LBRA)) { int i = expr(r); e = pairs_of(r, E_AT, 0, e, i); want(r, W_RBRA); }
        else if (got(r, W_DOT)) e = pairs_of(r, E_MEM, take(r), e, 0);
        else if (got(r, W_ARROW)) { int z = leaf(r, E_NUM, W_ZERO), a = pairs_of(r, E_AT, 0, e, z); e = pairs_of(r, E_MEM, take(r), a, 0); }
        else if (got(r, W_LPAR)) {
            struct node n = {.k = E_CALL, .a = e}; size_t from = r->tmp.n;
            while (!r->bad && !got(r, W_RPAR)) { int a = assign(r); ints_add(&r->tmp, a); got(r, W_COMMA); }
            n.n = (int)(r->tmp.n - from); n.at = keep(r, from); e = make(r, n);
        }
        else if (cur(r) == W_INC || cur(r) == W_DEC) e = pairs_of(r, E_POST, take(r), e, 0);
        else break;
    }
    return e;
}
static int unary_(struct reader *r)
{
    struct tok k = r->t.v[r->i];
    if (r->bad) return 0;
    if (k.k == T_OP && flags_of(k.v) & SIGN) { take(r); int a = unary(r); return pairs_of(r, E_UN, k.v, a, 0); }
    if (k.v == W_SIZEOF) {
        take(r);
        if (cur(r) == W_LPAR && is_type(r, next(r))) { take(r); int t = typename_(r); want(r, W_RPAR); return make(r, (struct node){.k = E_SIZET, .t = t}); }
        int a = unary(r);
        return pairs_of(r, E_SIZEE, 0, a, 0);
    }
    if (k.v == W_LPAR && is_type(r, next(r))) {
        take(r);
        int t = typename_(r);
        want(r, W_RPAR);
        if (cur(r) == W_LCUR) { int e = inits(r, E_LIT, t); return post(r, e); }
        int a = unary(r);
        return make(r, (struct node){.k = E_CAST, .t = t, .a = a});
    }
    int e = primary(r);
    return post(r, e);
}
static int unary(struct reader *r) { int e = 0; if (deeper(r)) e = unary_(r); r->deep--; return e; }
static int inits(struct reader *r, int kind, int t)
{
    struct node l = {.k = kind, .t = t}; size_t from = r->tmp.n;
    if (deeper(r)) want(r, W_LCUR);
    while (!r->bad && !got(r, W_RCUR)) {
        struct node x = {.k = E_ITEM}; size_t in = r->tmp.n;
        while (!r->bad && (cur(r) == W_DOT || cur(r) == W_LBRA)) {
            if (take(r) == W_LBRA) { no(r, "[n] = in an initializer"); break; }
            int m = take(r);
            ints_add(&r->tmp, m);
        }
        x.n = (int)(r->tmp.n - in); x.at = keep(r, in);
        if (x.n) want(r, W_SET);
        x.a = cur(r) == W_LCUR ? inits(r, E_INIT, 0) : assign(r);
        int e = make(r, x);
        ints_add(&r->tmp, e); got(r, W_COMMA);
    }
    r->deep--;
    l.n = (int)(r->tmp.n - from); l.at = keep(r, from);
    return make(r, l);
}

/* ---- statements */
static int sized_once(struct reader *r, int t, int name, int nr)      /* int v[n]: size_t v_n_ = n; int v[v_n_]. So its size stays what it was when n changes. Not const: GCC 16.2 would work out n again for the array, and n may be a call that gives something else */
{
    struct type y = r->types.v[t];
    if (y.k != Y_ARR && y.k != Y_PTR || !varies(r, t)) return t;
    if (y.k == Y_ARR && !is_fixed(r, y.size)) {
        struct text w = {0}; struct type z = {.k = Y_INT, .text = W_SIZE_T};
        put(&w, say(r, name)); put(&w, "_n"); if (nr) put_int(&w, nr); put(&w, "_");
        int size = name_of(&r->names, &w), c = type_new(r, z), v = make(r, (struct node){.k = S_VAR, .s = size, .t = c, .a = y.size, .c = 1});
        free(w.v);
        ints_add(&r->tmp, v);
        y.size = leaf(r, E_ID, size);
    }
    y.to = sized_once(r, y.to, name, nr + 1); y.twin = 0;
    return type_new(r, y);
}
static int decl(struct reader *r, struct node w)
{
    int at = r->i; struct specs s = specs(r); size_t from = r->tmp.n;
    if (!s.store && got(r, W_SEMI)) {
        int a = r->t.v[at].at, b = r->t.v[r->i - 1].end; struct text t = {0};
        for (int i = a; i < b; i++) text_add(&t, r->text.v[i]);
        w.k = S_EMPTY; w.s = name_of(&r->names, &t); free(t.v); return make(r, w);
    }
    if (s.store & ~IS_STATIC) no(r, "storage class inside a function");
    while (!r->bad) {
        struct decl d = declarator(r, s.t, 1);
        if (r->bad) break;
        if (varies(r, d.t)) {
            if (s.store) no(r, "a static array whose size is not constant"); else d.t = sized_once(r, d.t, d.name, 0);
            if (r->bad) break;
            if (cur(r) == W_SET && r->types.v[d.t].k == Y_ARR) no(r, "an array with a variable size cannot start with a list: use memset, or a loop");
        }
        if (s.store) d.t = with_note(r, d.t, W_STATIC, 0);
        struct node v = {.k = S_VAR, .s = d.name, .t = d.t};
        if (got(r, W_SET)) v.a = cur(r) == W_LCUR ? inits(r, E_INIT, 0) : assign(r);
        int e = make(r, v);
        ints_add(&r->tmp, e);
        if (!got(r, W_COMMA)) break;
    }
    want(r, W_SEMI);
    w.k = S_DECL; w.n = (int)(r->tmp.n - from); w.at = keep(r, from);
    return make(r, w);
}
static int simple(struct reader *r, struct node w)
{
    if (got(r, W_SEMI)) w.k = S_EMPTY;
    else { w.k = S_EXPR; w.a = expr(r); want(r, W_SEMI);
        int v = r->bad ? 0 : nothing_of(r, w.a); struct node n = r->nodes.v[w.a];
        if (v && n.k == E_SET && bare_of(r, n.b) != v) {      /* a = b = 0; is b = 0; a = 0; */
            size_t from = r->tmp.n; struct node all = w;
            while (!r->bad && n.k == E_SET) { struct node one = w; one.a = pairs_of(r, E_SET, W_SET, n.a, v); int s = make(r, one); ints_add(&r->tmp, s); n = r->nodes.v[bare_of(r, n.b)]; }
            for (size_t i = from, j = r->tmp.n; i + 1 < j; i++) { j--; int s = r->tmp.v[i]; r->tmp.v[i] = r->tmp.v[j]; r->tmp.v[j] = s; }
            all.k = S_BLOCK; all.n = (int)(r->tmp.n - from); all.at = keep(r, from); return make(r, all);
        }
    }
    return make(r, w);
}
static int stmt(struct reader *r);
static int test(struct reader *r) { take(r); want(r, W_LPAR); int c = expr(r); want(r, W_RPAR); return c; }      /* if ( c ) */
static int stmt_(struct reader *r)
{
    struct tok k = r->t.v[r->i]; struct node w = {.file = k.file, .line = k.line};
    if (r->bad) return 0;
    switch (k.v) {
    case W_ASSERT: take(r); skip(r); w.k = S_EMPTY; want(r, W_SEMI); return make(r, w);
    case W_LCUR: {
        size_t from = r->tmp.n;
        take(r);
        while (!r->bad && !got(r, W_RCUR)) { int s = stmt(r); ints_add(&r->tmp, s); }
        w.k = S_BLOCK; w.n = (int)(r->tmp.n - from); w.at = keep(r, from); return make(r, w);
    }
    case W_SEMI: return simple(r, w);
    case W_IF: w.k = S_IF; w.a = test(r); w.b = stmt(r); if (got(r, W_ELSE)) w.c = stmt(r); return make(r, w);
    case W_WHILE: w.k = S_WHILE; w.a = test(r); w.b = stmt(r); return make(r, w);
    case W_FOR:
        take(r); want(r, W_LPAR);
        w.a = is_type(r, cur(r)) ? decl(r, w) : simple(r, w);
        if (cur(r) != W_SEMI) w.b = expr(r);
        want(r, W_SEMI);
        if (cur(r) != W_RPAR) w.c = expr(r);
        want(r, W_RPAR);
        w.d = stmt(r); w.k = S_FOR; return make(r, w);
    case W_SWITCH: w.k = S_SWITCH; w.a = test(r); w.b = stmt(r); return make(r, w);
    case W_CASE: take(r); w.k = S_CASE; w.a = cond(r); want(r, W_COLON); return make(r, w);
    case W_DEFAULT: take(r); w.k = S_CASE; want(r, W_COLON); return make(r, w);
    case W_BREAK: case W_CONTINUE: take(r); w.k = k.v == W_BREAK ? S_BREAK : S_CONTINUE; want(r, W_SEMI); return make(r, w);
    case W_GOTO: take(r); w.k = S_GOTO; w.s = take(r); want(r, W_SEMI); return make(r, w);
    case W_RETURN: take(r); w.k = S_RETURN; if (cur(r) != W_SEMI) w.a = expr(r); want(r, W_SEMI); return make(r, w);
    default: break;
    }
    if (k.k == T_ID && next(r) == W_COLON) { take(r); take(r); w.k = S_LABEL; w.s = k.v; return make(r, w); }
    if (k.v == W_DO) {
        take(r); w.k = S_DO; w.b = stmt(r);
        if (cur(r) != W_WHILE) { want(r, W_WHILE); return 0; }
        w.a = test(r); want(r, W_SEMI); return make(r, w);
    }
    if (k.v == W_ASM || k.v == W_ASM2) { here(r); put(&r->msg, word(&r->names, k.v)); put(&r->msg, " is not supported"); stop(r); return 0; }
    return is_type(r, k.v) ? decl(r, w) : simple(r, w);
}
static int stmt(struct reader *r) { int s = 0; if (deeper(r)) s = stmt_(r); r->deep--; return s; }

/* ---- the file */
static void system_(struct reader *r)      /* skips one thing of a system header, but looks at what a typedef names */
{
    int a = r->i, call = 0;
    while (!r->bad) {
        int v = cur(r);
        if (v == W_LPAR || v == W_LBRA) { skip(r); call |= v == W_LPAR; }
        else if (v == W_LCUR) { skip(r); if (call && r->t.v[a].v != W_TYPEDEF && cur(r) != W_SEMI) return; }
        else if (v == W_SEMI) break;
        else if (cur_kind(r) == T_END) return;
        else take(r);
    }
    if (r->bad) return;
    int first = r->t.v[a].v;
    if (first == W_TYPEDEF || first == W_EXTENSION) {
        struct ints w = {0}; int id = 0, base = 1, known = 1;
        for (int i = a; i < r->i; i++) { struct tok k = r->t.v[i]; if (k.k == T_ID) id = k.v; if (k.v != W_TYPEDEF && k.v != W_EXTENSION) ints_add(&w, k.v); }
        if (!w.n) { free(w.v); give_up(r, "a typedef of nothing"); return; }
        int last = w.v[w.n - 1]; struct text t = {0};
        for (size_t i = 0; i + 1 < w.n; i++) { base &= flags_of(w.v[i]) & BASE; if (i) put(&t, " "); put(&t, word(&r->names, w.v[i])); }
        for (size_t i = 1; i + 1 < w.n; i++) if (!(flags_of(w.v[i]) & BASE)) { int q = map_get(&r->typedefs, w.v[i]); known &= q >= 0 && real_kind(r, q) == Y_INT; }
        if (w.v[0] == W_ATOMIC && w.n > 2 && known) {
            int text;
            if (flags_of(w.v[1]) & BASE) { t.n = 0; for (size_t i = 1; i + 1 < w.n; i++) { if (i > 1) put(&t, " "); put(&t, word(&r->names, w.v[i])); } text = name_of(&r->names, &t); }
            else text = real_text(r, map_get(&r->typedefs, w.v[1]));
            map_set(&r->typedefs, last, with_note(r, plain(r, Y_INT, text), W_ATOM, 0));
        } else if (base) map_set(&r->typedefs, last, plain(r, Y_INT, name_of(&r->names, &t)));
        else if (w.n == 2 && map_has(&r->typedefs, w.v[0])) map_set(&r->typedefs, last, map_get(&r->typedefs, w.v[0]));
        else if (id && !map_has(&r->typedefs, id) && map_has(&r->structs, id)) map_set(&r->typedefs, id, plain(r, Y_STRUCT, id));      /* div_t */
        else if (id && !(flags_of(id) & BASE) && !map_has(&r->typedefs, id)) { t.n = 0; put(&t, "system type "); put(&t, word(&r->names, id)); map_set(&r->typedefs, id, plain(r, Y_UNION, name_of(&r->names, &t))); }
        free(w.v); free(t.v);
    }
    want(r, W_SEMI);
}
static int has_notes(const struct reader *r, struct type f)      /* a function with notes somewhere */
{
    if (f.nnotes) return 1;
    for (int i = 1; i < f.nparams; i += 2) if (r->types.v[r->kids.v[f.params + i]].nnotes) return 1;
    return 0;
}
static int same_fn(struct reader *r, int f, int g);
static int merged(struct reader *r, int name, int was, int now)      /* the notes in the header count for the function too */
{
    struct type a = r->types.v[was], b = r->types.v[now];
    if (!has_notes(r, a)) return now;
    if (has_notes(r, b)) {      /* twice is fine if they say the same */
        int again = same_fn(r, was, now);
        if (!again && !r->bad) { here(r); put(&r->msg, "the notes of "); put(&r->msg, word(&r->names, name)); put(&r->msg, " are not the same as where it was declared before"); stop(r); }
        return now;
    }
    int same = a.nparams == b.nparams;
    for (int i = 0; same && i < a.nparams; i += 2) same = r->kids.v[a.params + i] == r->kids.v[b.params + i];
    if (!same) { here(r); put(&r->msg, word(&r->names, name)); put(&r->msg, " names its parameters differently in the header"); stop(r); return now; }
    size_t from = r->tmp.n;
    for (int i = 0; i < b.nparams; i += 2) {
        struct type q = r->types.v[r->kids.v[b.params + i + 1]], p = r->types.v[r->kids.v[a.params + i + 1]]; int n = r->kids.v[b.params + i];
        q.params = 0; q.nparams = 0; q.notes = p.notes; q.nnotes = p.nnotes; q.twin = 0;
        int t = type_new(r, q);
        ints_add(&r->tmp, n); ints_add(&r->tmp, t);
    }
    struct type y = {.k = Y_FN, .to = b.to, .notes = a.notes, .nnotes = a.nnotes, .nparams = b.nparams};
    y.params = keep(r, from);
    return type_new(r, y);
}
static int function(struct reader *r, int a, int store, struct decl d)      /* whether it has a body */
{
    int old = map_get(&r->fn, d.name), at = r->i; struct tok k = r->t.v[a];
    ints_add(&r->written, d.name); ints_add(&r->written, a); ints_add(&r->written, at); ints_add(&r->written, d.t); ints_add(&r->written, cur(r) == W_LCUR);
    struct fn f = {.stops = !!(store & IS_NORETURN), .hidden = !!(store & IS_STATIC), .name = d.name, .t = d.t, .tok = a, .file = k.file, .start = k.at};
    if (old >= 0) {
        f.stops |= r->fns.v[old].stops; f.hidden |= r->fns.v[old].hidden; f.t = merged(r, d.name, r->fns.v[old].t, d.t);
        if (r->bad) return 0;
    }
    if (cur(r) == W_LCUR) { f.brace = r->i; skip(r); if (r->bad) return 0; f.end = r->t.v[r->i - 1].end; f.body = 1; }
    if (old < 0) { int n = fns_add(&r->fns, f); map_set(&r->fn, d.name, n); }
    else if (!r->fns.v[old].body || f.body) r->fns.v[old] = f;
    return f.body;
}
static int within(const struct reader *r, int t, int name, struct map *seen)      /* whether the type t is made with the typedef `name` */
{
    if (!t) return 0;
    struct type y = r->types.v[t];
    if (y.k == Y_NAMED) {
        if (y.text == name) return 1;
        int q = map_get(&r->typedefs, y.text);
        if (q < 0 || map_has(seen, y.text)) return 0;
        map_set(seen, y.text, 1);
        return within(r, q, name, seen);
    }
    if (within(r, y.to, name, seen)) return 1;
    for (int i = 1; i < y.nparams; i += 2) if (within(r, r->kids.v[y.params + i], name, seen)) return 1;
    return 0;
}
static void typedef_(struct reader *r, struct decl d)
{
    struct type t = r->types.v[d.t];
    if ((t.k == Y_STRUCT || t.k == Y_UNION) && *say(r, t.text) == '<') {
        int m = map_get(&r->structs, t.text);
        if (m < 0) { struct members none = {0}; m = shapes_add(&r->shapes, none); }
        map_drop(&r->structs, t.text); map_set(&r->structs, d.name, m); d.t = plain(r, t.k, d.name);
    }
    struct map seen = {0};
    if (!map_has(&r->typedefs, d.name) || !within(r, d.t, d.name, &seen)) map_set(&r->typedefs, d.name, d.t);      /* typedef T T; says nothing new */
    map_free(seen);
}
static void global(struct reader *r, int store, struct decl d)
{
    map_set(&r->globals, d.name, d.t);
    if (store & IS_EXTERN && cur(r) != W_SET) map_set(&r->outside, d.name, 1);
    else if (store & IS_STATIC) map_set(&r->mine_static, d.name, 1);
    else map_set(&r->inside, d.name, 1);
    if (!got(r, W_SET)) return;
    map_set(&r->hasinit, d.name, 1); map_set(&r->starts_at, d.name, r->i);
    int i = r->i, deep = r->deep, e = cur(r) == W_LCUR ? inits(r, E_INIT, 0) : assign(r);
    if (!r->bad) { map_set(&r->values, d.name, e); return; }
    if (r->dead) return;
    r->bad = 0; r->i = i; r->deep = deep;      /* what it starts as is not understood: go to its end */
    while (!r->bad && cur(r) != W_COMMA && cur(r) != W_SEMI) {
        if (cur_kind(r) == T_END) no(r, "unbalanced");
        else if (cur(r) == W_LPAR || cur(r) == W_LBRA || cur(r) == W_LCUR) skip(r);
        else take(r);
    }
}
static int tool_name(const struct reader *r, int id) { const char *s = say(r, id); size_t n = strlen(s); return n && s[n - 1] == '_' || strstr(s, "__") != 0; }
static void one(struct reader *r, int a)      /* one declaration at the top of the file */
{
    if (got(r, W_SEMI)) return;
    if (got(r, W_N_GONE)) { solver_gone(r); return; }
    if (got(r, W_ASSERT)) { skip(r); want(r, W_SEMI); return; }      /* GCC looks at it */
    struct specs s = specs(r);
    if (r->bad || got(r, W_SEMI)) return;
    while (!r->bad) {
        struct decl d = declarator(r, s.t, 1);
        attributes(r);
        if (r->bad) return;
        int is_fn = r->types.v[d.t].k == Y_FN, is_typedef = s.store & IS_TYPEDEF;
        if (!is_fn && !is_typedef && tool_name(r, d.name)) { struct tok k = r->t.v[a]; at_line(r, k.file, k.line); put(&r->msg, word(&r->names, d.name)); put(&r->msg, ": a name that the tool uses itself"); odd(r); }
        if (is_typedef) typedef_(r, d);
        else if (is_fn) { if (function(r, a, s.store, d)) return; }
        else global(r, s.store, d);
        if (r->bad) return;
        if (!got(r, W_COMMA)) { want(r, W_SEMI); return; }
    }
}
static void top(struct reader *r)      /* bad at the end: the file is given up, and why says why */
{
    while (!r->bad && cur_kind(r) != T_END) {
        int a = r->i;
        if (r->t.v[a].sys) { system_(r); continue; }
        one(r, a);
        if (!r->bad || r->dead) continue;
        int why = r->why, file = r->t.v[a].file;
        ints_add(&r->skipped, file); ints_add(&r->skipped, why);
        r->bad = 0; r->i = a; r->deep = 0; r->tmp.n = 0;
        system_(r);
    }
}
static void node_none(struct reader *r) { nodes_add(&r->nodes, (struct node){0}); types_add(&r->types, (struct type){0}); }
static void words_first(struct reader *r)      /* gives the words that the tool knows their numbers */
{
#define X(name, text, flags) intern(r, text);
    WORDS(X)
#undef X
}
static void owners_free(struct owner o); static void writer_free(struct writer w);
static void reader_free(struct reader r)      /* after owners_clear */
{
    owners_free(r.o); writer_free(r.w);
    names_free(r.names); free(r.text.v); free(r.t.v); free(r.nodes.v); free(r.types.v); free(r.kids.v); free(r.tmp.v); free(r.msg.v);
    map_free(r.entries); map_free(r.typedefs); map_free(r.structs); map_free(r.sound); map_free(r.places); map_free(r.starts_at); map_free(r.fn); map_free(r.consts); map_free(r.globals); map_free(r.enums); map_free(r.enumt); map_free(r.inside); map_free(r.outside);
    map_free(r.mine_static); map_free(r.hasinit); map_free(r.values); map_free(r.mine); map_free(r.vec);
    free(r.shapes.v); free(r.written.v); free(r.bodies.v); free(r.fns.v); free(r.nums.v); free(r.odd.v); free(r.skipped.v);
    map_free(r.seen); free(r.trusted.v); map_free(r.lib); map_free(r.known); map_free(r.used); free(r.scope.v); free(r.blocks.v);
}

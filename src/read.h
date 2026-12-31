/* Reads C with notes, after the preprocessor: words, types, expressions, statements. */
#include "base.h"
#include "words.h"

enum kind_of_tok { T_NUM, T_STR, T_CHR, T_ID, T_OP, T_SPACE, T_END };
struct tok { int k, v, at, end, line, file, sys; };      /* v: the word; file: its name without the folder */

/* An expression or a statement. What is not used is 0; node 0 is "nothing". Lists are pieces of `kids`. */
enum kind_of_node { E_NONE, E_NUM, E_CHR, E_STR, E_ID, E_PAR, E_UN, E_POST, E_BIN, E_SET, E_COMMA, E_AT, E_IF, E_MEM, E_CALL, E_CAST, E_SIZET, E_SIZEE, E_LIT, E_INIT, E_ITEM,
                    S_BLOCK, S_EMPTY, S_IF, S_WHILE, S_FOR, S_SWITCH, S_CASE, S_BREAK, S_CONTINUE, S_GOTO, S_RETURN, S_LABEL, S_DO, S_DECL, S_VAR, S_EXPR };
struct node { int k, s, t, a, b, c, d, at, n, file, line; };      /* s: a word. t: a type. a b c d: nodes. at n: the list */

/* params: name, type, name, type... notes: name, value (0: it has none)... */
enum kind_of_type { Y_NONE, Y_INT, Y_VOID, Y_PTR, Y_ARR, Y_STRUCT, Y_UNION, Y_FN, Y_NAMED, Y_FUNC };
struct type { int k, to, text, fixed, size, params, nparams, notes, nnotes, twin; };      /* fixed: const. twin: the same, but const */

struct fn { int stops, hidden, name, t, tok, file, body, start, brace, end, cast; };      /* cast: its parameters are void * in C, and t says what they are */

LIST(toks, struct tok)
LIST(nodes, struct node)
LIST(types, struct type)
LIST(fns, struct fn)

struct num { int ok, neg; unsigned long long v; };      /* a whole number, if it is known */
LIST(nums, struct num)
struct members { int at, n; };      /* name, type, name, type... in kids */
LIST(shapes, struct members)


/* ---- who owns what (owners.h). A set of names is a number too: 0 is empty, and the same set has the same number. */
struct state { struct map gone, into; int dead; };      /* gone: places that may not be used, and why. into: what each variable points into: a set. dead: never reached */
struct jump { struct state st; int label; struct ints vis; };      /* vis: the variables that were there */
struct end { int root, kinds, why; };
struct part { int e, from, to; };      /* a part of an expression, and which `ends` it caused */
LIST(states, struct state)
LIST(jumps, struct jump)
LIST(ends, struct end)
LIST(parts, struct part)
struct owner {
    struct shapes sets; struct ints pool;
    struct map own, types, fixed, lend, firm, into, set_ids, aimed;      /* fixed: static variables. aimed: variables that something may point to */
    struct map touch, loose, borrows;      /* of the whole file: functions */
    struct ints vis; struct states brk, cont; size_t brk0, cont0; struct jumps jumps, entries; struct ends ends;
    int fn, w, trace;                 /* the function, the statement */
};

/* ---- the C that is written out, with its checks (write.h) */
struct check { int file, line, kind, i, n, key, name, node, fn; };      /* kind: K_NEEDS and so on. i, n: words. key, name, node: what it is about. fn: in which function */
struct once { int path, name, t; };      /* s->a.b is read once, into s___a___b */
LIST(checks, struct check)
LIST(onces, struct once)
struct writer {
    struct checks log; struct onces cache;
    struct map steady, tables, temps, moved, regrown;      /* temps: the call that a temporary comes from */
    struct ints starts, asked;  /* asked: the questions before a loop without checks */
    struct map helps;           /* the functions of special.h that this function needs */
    struct map race, workers; struct ints calls, parallels; int sent;      /* race: what a function does that no thread may do. workers: what parallel() runs, and where. calls: who, whom, who, whom... parallels: the functions that parallel() needs, before the one it is in; the first `sent` are written */
    struct map have, rows; int row, whose, flux, opening;      /* flux: a struct of which several members change, one after the other. have: how much its pointers really lead to. opening: what notes that, just before the first change */
    int on, stable, bare, inside, regrows, loop, h, file, line, fixed;      /* loop: its variable, while the copy without checks is written */
};
struct reader {
    struct names names;
    struct text text;                 /* what is read; restrict is wiped out of it */
    struct toks t; int i;             /* where it is */
    struct nodes nodes; struct types types; struct ints kids, tmp;
    struct text msg;
    int bad, why, dead, deep;         /* an error: why it is. dead: the whole file is given up */
    int row;                   /* what the last entry_type() found as the length of a row, that is not a fixed number */
    struct map entries;         /* the kinds of pointers with notes that lie in arrays: see entry_type */
    struct map typedefs, structs, sound, places, starts_at, fn, consts, globals, enums, enumt, inside, outside, mine_static, hasinit, values;
    struct shapes shapes; struct fns fns; struct nums nums;
    struct ints odd, skipped;         /* skipped: file, why, file, why... */
    struct map mine, vec;
    int anon, threaded;
    struct map seen; struct ints trusted;      /* functions that were looked at, and those that are UNSAFE */
    struct ints written, bodies;      /* for --notes. written: all declarations of functions: name, first token, last token, type, has it a body. bodies: a struct's number and its { */
    struct map lib, known, used;      /* functions of the C library: their types. used: functions that were called */
    struct ints scope, blocks;        /* name, type, name, type...: the last one counts. blocks: where each block starts */
    struct owner o; struct writer w;
    int t_int, t_size, t_diff, t_long2, t_void, t_star;      /* types that are often needed */
};
static const char *say(const struct reader *r, int id) FROM(r) TEXT { return word(&r->names, id); }
static int flags_of(int id)
{
    switch (id) {
#define X(name, text, flags) case W_##name: return flags;
    WORDS(X)
#undef X
    default: return 0;
    }
}
static int intern(struct reader *r, const char *s TEXT) { return name_text(&r->names, s); }

/* ---- words */
static size_t quoted(const char *s COUNT(n), size_t n, size_t i)      /* the end of the text that starts at i; 0: it has none */
{
    char q = s[i];
    for (i++; i < n; i++) {
        if (s[i] == '\\') i++;
        else if (s[i] == q) return i + 1;
    }
    return 0;
}
struct piece { size_t end; int k; };
static struct piece piece(const char *s COUNT(n), size_t n, size_t i WITH(i < n))
{
    char c = s[i], d = i + 1 < n ? s[i + 1] : 0, e = i + 2 < n ? s[i + 2] : 0;
    struct piece p = {i + 1, T_OP};
    if (is_space(c)) { while (p.end < n && is_space(s[p.end])) p.end++; p.k = T_SPACE; return p; }
    if (is_digit(c) || c == '.' && is_digit(d)) {
        size_t j = i + (c == '.') + 1;
        while (j < n) {
            char x = s[j];
            if ((x == 'e' || x == 'E' || x == 'p' || x == 'P') && j + 1 < n && (s[j + 1] == '+' || s[j + 1] == '-')) j += 2;
            else if (is_word(x) || x == '.') j++;
            else break;
        }
        p.end = j; p.k = T_NUM; return p;
    }
    if (c == '"' || c == '\'' || c == 'L' && (d == '"' || d == '\'')) {
        size_t q = i + (c == 'L'), z = quoted(s, n, q);
        if (z) { p.k = s[q] == '"' ? T_STR : T_CHR; p.end = z; return p; }
    }
    if (is_letter(c)) { while (p.end < n && is_word(s[p.end])) p.end++; p.k = T_ID; return p; }
    if (c == '.' && d == '.' && e == '.' || (c == '<' || c == '>') && d == c && e == '=') { p.end = i + 3; return p; }
    if (c == '-' && d == '>' || (c == '+' || c == '-' || c == '<' || c == '>' || c == '&' || c == '|' || c == '=') && d == c
        || d == '=' && (c == '<' || c == '>' || c == '!' || c == '-' || c == '+' || c == '*' || c == '/' || c == '%' || c == '&' || c == '|' || c == '^')) p.end = i + 2;
    return p;
}
static size_t spaces(const char *s COUNT(n), size_t n, size_t i) { while (i < n && is_space(s[i])) i++; return i; }
/* Whether the word w stands at i */
static int stands(const char *s COUNT(n), size_t n, size_t i, const char *w TEXT)
{
    size_t m = strlen(w);
    return i <= n && n - i >= m && !memcmp(&s[i], w, m);
}
static int whole_word(const char *s COUNT(n), size_t n, size_t i, const char *w TEXT)
{
    size_t m = strlen(w);
    return stands(s, n, i, w) && (i + m == n || !is_word(s[i + m]));
}
static int pragma_ok(const char *s COUNT(n), size_t n)
{
    size_t i = spaces(s, n, 0);
    if (i == n || s[i] != '#') return 0;
    i = spaces(s, n, i + 1);
    if (i == n) return 1;
    if (!stands(s, n, i, "pragma") || i + 6 == n || !is_space(s[i + 6])) return 0;
    i = spaces(s, n, i + 6);
    if (stands(s, n, i, "GCC") && i + 3 < n && is_space(s[i + 3])) {
        i = spaces(s, n, i + 3);
        return whole_word(s, n, i, "diagnostic") || whole_word(s, n, i, "visibility") || whole_word(s, n, i, "unroll") || whole_word(s, n, i, "warning") || whole_word(s, n, i, "error") || whole_word(s, n, i, "poison");
    }
    return whole_word(s, n, i, "message") || whole_word(s, n, i, "region") || whole_word(s, n, i, "endregion") || whole_word(s, n, i, "once");
}
/* A file name without its folder */
static int short_name(struct reader *r, const char *s COUNT(n), size_t n)
{
    size_t end = n;
#ifdef _WIN32
#define SLASH(c) ((c) == '/' || (c) == '\\')
#else
#define SLASH(c) ((c) == '/')
#endif
    while (end && SLASH(s[end - 1])) end--;
    size_t at = end;
    while (at && !SLASH(s[at - 1])) at--;
    return name(&r->names, &s[at], end - at);
}
static int short_of(struct reader *r, int file)
{
    struct text t = {0};
    put(&t, say(r, file));
    int id = t.n ? short_name(r, t.v, t.n) : W_NONE;
    free(t.v);
    return id;
}
static void at_line(struct reader *r, int file, int line)      /* starts a message */
{
    r->msg.n = 0;
    put(&r->msg, word(&r->names, file)); put(&r->msg, ":"); put_int(&r->msg, line); put(&r->msg, ": ");
}
static void odd(struct reader *r) { int id = name_of(&r->names, &r->msg); ints_add(&r->odd, id); }

struct mark { int ok, line, sys; size_t from, to; };      /* # 12 "file" 3 */
static struct mark mark(const char *s COUNT(n), size_t n)
{
    struct mark m = {0};
    if (n < 5 || s[0] != '#' || s[1] != ' ' || !is_digit(s[2])) return m;
    size_t i = 2; int line = 0;
    while (i < n && is_digit(s[i])) { if (line < 100000000) line = line * 10 + (s[i] - '0'); i++; }
    if (!stands(s, n, i, " \"")) return m;
    size_t to = i + 2;
    while (to < n && s[to] != '"') to++;
    if (to == n) return m;
    m.ok = 1; m.line = line; m.from = i + 2; m.to = to;
    for (size_t j = to; j < n; j++) if (stands(s, n, j, " 3")) m.sys = 1;
    return m;
}
static void split(struct reader *r, const struct text *x)
{
    struct map first = {0}; struct text path = {0};
    int line = 0, sys = 0, file = W_NONE; size_t at = 0;
    while (at < x->n) {
        size_t end = at;
        while (end < x->n && x->v[end] != '\n') end++;
        if (end < x->n) end++;
        size_t n = end - at; const char *s = &x->v[at];
        struct mark m = mark(s, n);
        size_t k = spaces(s, n, 0);
        if (m.ok) {
            path.n = 0;
            for (size_t j = m.from; j < m.to; j++) { text_add(&path, s[j]); if (s[j] == '\\' && j + 1 < m.to && s[j + 1] == '\\') j++; }
            int id = name_of(&r->names, &path);
            if (!map_has(&first, id)) map_set(&first, id, m.sys);      /* as when it was entered: GCC also marks lines that use bool */
            sys = map_get(&first, id); line = m.line - 1; file = short_of(r, id);
            if (!sys && !(path.n && path.v[0] == '<')) map_set(&r->mine, id, 1);
        } else if (k < n && s[k] == '#') {
            line++;
            size_t z = n;
            while (z && is_space(s[z - 1])) z--;
            if (!sys && !pragma_ok(s, z)) { at_line(r, file, line); put(&r->msg, "this pragma may change what the code means"); odd(r); }
        } else {
            line++;
            for (size_t i = 0; i < n;) {
                struct piece p = piece(s, n, i);
                if (p.k != T_SPACE && p.end <= n) {
                    struct tok t = {p.k, name(&r->names, &s[i], p.end - i), (int)(at + i), (int)(at + p.end), line, file, sys};
                    toks_add(&r->t, t);
                }
                i = p.end;
            }
        }
        at = end;
    }
    struct tok e = {T_END, W_NONE, (int)at, (int)at, 0, W_NONE, 0};
    toks_add(&r->t, e);
    map_free(first); free(path.v);
}

/* ---- what the program tells GCC without proof: GCC would believe it */
static int bare(struct reader *r, int id)      /* the word without _ around it */
{
    struct text t = {0};
    put(&t, say(r, id));
    size_t a = 0, b = t.n;
    while (a < b && t.v[a] == '_') a++;
    while (b > a && t.v[b - 1] == '_') b--;
    int k = a < b ? name(&r->names, &t.v[a], b - a) : W_NONE;
    free(t.v);
    return k;
}
static int hides(const struct text *x)      /* a line that says: from here on this is a system header */
{
    struct text y = {0}, z = {0}; const char *s = x->v; size_t n = x->n; int found = 0;
    for (size_t i = 0; i < n; i++) {      /* all line ends the same, and lines that go on made one */
        if (s[i] == '\r') { text_add(&y, '\n'); if (i + 1 < n && s[i + 1] == '\n') i++; }
        else text_add(&y, s[i]);
    }
    n = y.n; s = y.v;
    for (size_t i = 0; i < n; i++) {
        if (s[i] == '\\') { size_t j = i + 1; while (j < n && (s[j] == ' ' || s[j] == '\t')) j++; if (j < n && s[j] == '\n') { i = j; continue; } }
        text_add(&z, s[i]);
    }
    y.n = 0; n = z.n; s = z.v;
    for (size_t i = 0; i < n; i++) {      /* without comments */
        char c = s[i];
        if (c == '/' && i + 1 < n && s[i + 1] == '*') {
            size_t j = i + 2;
            while (j + 1 < n && !(s[j] == '*' && s[j + 1] == '/')) j++;
            if (j + 1 < n) { text_add(&y, ' '); i = j + 1; continue; }
        }
        if (c == '/' && i + 1 < n && s[i + 1] == '/') { while (i + 1 < n && s[i + 1] != '\n') i++; text_add(&y, ' '); continue; }
        if (c == '"') {
            size_t j = i + 1;
            while (j < n && s[j] != '"' && s[j] != '\n') j += s[j] == '\\' ? 2 : 1;
            if (j < n && s[j] == '"') { put_n(&y, &s[i], j + 1 - i); i = j; continue; }
        }
        text_add(&y, c);
    }
    n = y.n; s = y.v;
    for (size_t i = 0; i < n; i++) if (!i || s[i - 1] == '\n') {
        size_t j = spaces(s, n, i);
        if (stands(s, n, j, "#")) j++;
        else if (stands(s, n, j, "%:")) j += 2;
        else if (stands(s, n, j, "?" "?=")) j += 3;
        else continue;
        j = spaces(s, n, j);
        if (j < n && is_digit(s[j]) || whole_word(s, n, j, "line") || whole_word(s, n, j, "include_next")) found = 1;
        else if (stands(s, n, j, "pragma")) {
            size_t k = spaces(s, n, j + 6);
            if (k > j + 6 && stands(s, n, k, "GCC")) { size_t l = spaces(s, n, k + 3); if (l > k + 3 && stands(s, n, l, "system_header")) found = 1; }
        }
    }
    free(y.v); free(z.v);
    return found;
}
static size_t vector(struct reader *r, size_t j)      /* a vector type: its names go into vec. Where it ends */
{
    size_t a = j, last = r->t.n - 1;
    for (; a; a--) { int v = r->t.v[a].v; if (v == W_TYPEDEF || v == W_SEMI || v == W_LCUR || v == W_RCUR) break; }
    int named = r->t.v[a].v == W_TYPEDEF;
    if (!named) map_set(&r->vec, W_NONE, 1);
    for (; j < last && r->t.v[j].v != W_SEMI; j++) if (named && r->t.v[j].k == T_ID) map_set(&r->vec, r->t.v[j].v, 1);
    if (named) for (; a < j; a++) { struct tok q = r->t.v[a]; if (q.k == T_ID && !(flags_of(q.v) & (BASE | VECWORD))) map_set(&r->vec, q.v, 1); }
    return j;
}
static void promises(struct reader *r)
{
    size_t last = r->t.n - 1;
    for (size_t i = 0; i < last; i++) {
        struct tok k = r->t.v[i];
        if (k.sys || k.k == T_STR) continue;
        if (k.v == W_RESTRICT || k.v == W_RESTRICT1 || k.v == W_RESTRICT2) for (int z = k.at; z < k.end; z++) r->text.v[z] = ' ';
        else if (k.v == W_ATTRIBUTE || k.v == W_ATTRIBUTE1 || k.v == W_DECLSPEC || k.v == W_LBRA && r->t.v[i + 1].v == W_LBRA) {
            int n = 0;
            for (size_t j = i + (k.v != W_LBRA); j < last; j++) {
                struct tok t = r->t.v[j];
                n += (t.v == W_LPAR || t.v == W_LBRA) - (t.v == W_RPAR || t.v == W_RBRA);
                int b = bare(r, t.v);
                if (b == W_VECTOR) { vector(r, j); break; }      /* a type of its own, which checked code may not use */
                if (!(flags_of(t.v) & LOOSE) && t.k != T_NUM && t.k != T_STR && !(flags_of(b) & HARMLESS)) {
                    at_line(r, k.file, k.line); put(&r->msg, "the attribute "); put(&r->msg, word(&r->names, t.v)); put(&r->msg, ": GCC would believe it without proof"); odd(r); break;
                }
                if (!n) break;
            }
        }
    }
    struct ints files = {0};      /* in the order of the alphabet */
    for (size_t i = 0; i < r->mine.p.n; i++) {
        ints_add(&files, r->mine.p.v[i].k);
        for (size_t j = files.n - 1; j && strcmp(say(r, files.v[j]), say(r, files.v[j - 1])) < 0; j--) { int x = files.v[j]; files.v[j] = files.v[j - 1]; files.v[j - 1] = x; }
    }
    for (size_t i = 0; i < files.n; i++) {
        struct text x = {0};
        if (read_file(&x, say(r, files.v[i])) && hides(&x)) {
            int f = short_of(r, files.v[i]);
            r->msg.n = 0; put(&r->msg, word(&r->names, f)); put(&r->msg, ": a #line, or something else that hides where the code comes from"); odd(r);
        }
        free(x.v);
    }
    free(files.v);
}

/* Threads: what a job may contain, what the code in a thread may touch, and which mutex is locked where.
 * No two threads may use the same memory while one of them writes it. That holds because, in all that a thread runs:
 *  - globals and statics are only named when they are constant, _Atomic, a mutex, or GUARDED by one (w.race)
 *  - a job reaches memory through its own pointers only (reaches): what it may write, no other job reaches; asked once, before the threads start
 *  - what jobs may share and still write is a struct of _Atomic numbers and members GUARDED by a mutex in it, used only while that is locked (locks)
 *  - what is GUARDED owns all it leads to (all_whole), and a pointer into it is dead after unlock() (gate, in owners.h) */

/* ---- types */
static struct members parts_of(struct reader *r, struct type y) { struct members none = {0}; return y.k == Y_STRUCT || y.k == Y_UNION ? inside_of(r, y.text) : none; }
static int guard_of(const struct reader *r, int t)      /* the value of GUARDED, or -1 */
{
    for (;;) {
        int g = with_type(r, t, W_GUARDED);
        if (g >= 0 || ty(r, t).k != Y_NAMED) return g;
        t = map_get(&r->typedefs, ty(r, t).text);
        if (t < 0) return -1;
    }
}
static int is_lock(struct reader *r, int t) { struct type y = ty(r, real(r, t)); return y.k == Y_STRUCT && y.text == W_MUTEX; }
static int sync_(struct reader *r, int t);
static int sync(struct reader *r, int t) { int yes = 0; if (deeper(r)) yes = sync_(r, t); r->deep--; return yes; }      /* any number of threads may use it at the same time */
static int sync_(struct reader *r, int t)
{
    struct type y = ty(r, real(r, t));
    if (is_mutex(r, t) || noted_any(r, t, W_GUARDED)) return 1;
    if (y.k == Y_ARR) return sync(r, y.to);
    if (y.k == Y_INT) return (noted_any(r, t, W_ATOM) || y.fixed) && !noted_any(r, t, W_BITS);
    if (y.k != Y_STRUCT) return 0;
    struct members m = inside_of(r, y.text);
    for (int i = 1; i < m.n; i += 2) if (!sync(r, r->kids.v[m.at + i])) return 0;
    return m.n > 0;
}
static int all_whole(struct reader *r, int t, const struct seen *up OPT);
/* May be GUARDED: numbers, and memory that it owns itself, all the way down. So whoever has not locked the mutex has no way to it. */
static int all_whole_(struct reader *r, int t, const struct seen *up OPT)
{
    struct type y = ty(r, real(r, t));
    if (y.k == Y_PTR) {
        if (noted(r, t, W_FROM) || noted(r, t, W_STAYS)) return 0;
        if (!noted(r, t, W_OWNED)) return noted(r, t, W_TEXT) && ty(r, real(r, y.to)).fixed;
        return is_system(r, y.to) || all_whole(r, y.to, up);
    }
    if (is_mutex(r, t) || noted_any(r, t, W_ATOM) || is_system(r, t)) return 0;
    if (y.k == Y_ARR) return all_whole(r, y.to, up);
    if (y.k != Y_STRUCT && y.k != Y_UNION) return y.k == Y_INT;
    if (was_seen(up, y.text)) return 1;
    struct members m = inside_of(r, y.text); struct seen s = {y.text, up};
    for (int i = 1; i < m.n; i += 2) { int q = r->kids.v[m.at + i]; if (noted_any(r, q, W_GUARDED) || !all_whole(r, q, &s)) return 0; }
    return m.n > 0;
}
static int all_whole(struct reader *r, int t, const struct seen *up) { int yes = 0; if (deeper(r)) yes = all_whole_(r, t, up); r->deep--; return yes; }
static int leads(struct reader *r, int t, const struct seen *up OPT)      /* has pointers in it that can be used without a mutex */
{
    struct type y = ty(r, real(r, t));
    if (noted_any(r, t, W_GUARDED) || is_mutex(r, t)) return 0;
    if (y.k == Y_ARR) return leads(r, y.to, up);
    if (y.k != Y_STRUCT) return holds(r, t, H_PTR);
    if (was_seen(up, y.text)) return 0;
    struct members m = inside_of(r, y.text); struct seen s = {y.text, up};
    for (int i = 1; i < m.n; i += 2) if (leads(r, r->kids.v[m.at + i], &s)) return 1;
    return 0;
}
static int holds_mutex(struct reader *r, int t)
{
    struct type y = ty(r, real(r, t)); int yes = 0;
    if (is_mutex(r, t)) return 1;
    if (!deeper(r)) { r->deep--; return 0; }
    if (y.k == Y_ARR) yes = holds_mutex(r, y.to);
    if (y.k == Y_STRUCT) { struct members m = inside_of(r, y.text); for (int i = 1; i < m.n && !yes; i += 2) yes = holds_mutex(r, r->kids.v[m.at + i]); }
    r->deep--;
    return yes;
}
/* Whether this may be the first value of something with a mutex in it: that has to start as zero. */
static int starts(struct reader *r, int t, int v)
{
    if (!shares(r, t)) return 1;
    struct type y = ty(r, real(r, t)); struct node n = nd(r, v);
    if (n.k != E_INIT) return y.k == Y_INT || y.k == Y_PTR && null(r, v);
    if (!n.n) return 1;
    struct node one = nd(r, r->kids.v[n.at]);
    if (n.n == 1 && !one.n && nd(r, one.a).k == E_NUM && nd(r, one.a).s == W_ZERO) return 1;
    if (y.k == Y_ARR) {
        int all = 1;
        for (int i = 0; i < n.n && all; i++) { struct node x = nd(r, r->kids.v[n.at + i]); all = shares(r, y.to) && nd(r, x.a).k == E_INIT && !x.n && starts(r, y.to, x.a); }
        return all || !holds_mutex(r, t);
    }
    if (y.k != Y_STRUCT || is_mutex(r, t)) return 0;
    struct members m = inside_of(r, y.text);
    for (int i = 0; i < n.n; i++) {
        struct node x = nd(r, r->kids.v[n.at + i]);
        if (x.n != 1) return 0;
        int q = member(r, m, r->kids.v[x.at]);
        if (!q || !starts(r, q, x.a)) return 0;
    }
    return 1;
}
static int never_changes(struct reader *r, int t)      /* nor does anything it leads to */
{
    struct type y = ty(r, real(r, t));
    if (is_mutex(r, t) || sync(r, t)) return 1;
    if (y.k == Y_ARR) return never_changes(r, y.to);
    if (y.k == Y_PTR) return y.fixed && ty(r, real(r, y.to)).fixed && !holds(r, y.to, H_PTR);
    if (y.k == Y_FUNC || y.k == Y_INT) return y.fixed;
    if (y.k != Y_STRUCT || !y.fixed) return 0;
    struct members m = inside_of(r, y.text);
    for (int i = 1; i < m.n; i += 2) {
        int q = r->kids.v[m.at + i]; struct type z = ty(r, real(r, q));
        if (z.k == Y_PTR ? !ty(r, real(r, z.to)).fixed || holds(r, z.to, H_PTR) : holds(r, q, H_PTR)) return 0;
    }
    return 1;
}
static int alone(struct reader *r, int n, const struct seen *up OPT)      /* a global that threads may name: nobody changes it, or only as threads may */
{
    int t = map_get(&r->globals, n), v = map_get(&r->values, n), yes = 1;
    if (t < 0) return 0;
    if (noted_any(r, t, W_GUARDED) || sync(r, t)) return 1;
    if (!never_changes(r, t)) return 0;
    if (!holds(r, t, H_PTR)) return 1;
    if (v < 0) return !map_has(&r->hasinit, n) && !map_has(&r->outside, n);
    struct ints all = {0}; struct seen s = {n, up};
    walk(r, v, &all);
    for (size_t i = 0; i < all.n && yes; i++) {
        struct node x = nd(r, all.v[i]);
        if (x.k == E_ID) yes = map_has(&r->fn, x.s) || map_has(&r->enums, x.s) || was_seen(&s, x.s) && x.s != n || was_seen(up, x.s) || map_has(&r->globals, x.s) && alone(r, x.s, &s);
    }
    free(all.v);
    return yes;
}

/* ---- what is wrong with the structs and globals that say something about threads */
static void fault(struct reader *r, struct ints *errors, int where, const char *a TEXT, int m, const char *b TEXT)      /* where a m b */
{
    r->msg.n = 0; put(&r->msg, word(&r->names, where)); put(&r->msg, a); put(&r->msg, word(&r->names, m)); put(&r->msg, b);
    int e = name_of(&r->names, &r->msg); ints_add(errors, e);
}
static void under(struct reader *r, int t, int where, const char *a TEXT, int m, struct ints *errors)
{
    for (; ty(r, t).k == Y_PTR || ty(r, t).k == Y_ARR; t = ty(r, t).to)
        if (ty(r, t).k == Y_PTR && is_atomic(r, ty(r, t).to)) fault(r, errors, where, a, m, ": a pointer to an _Atomic number: use a pointer to the struct it is in");
}
static int is_under(struct reader *r, int t) { for (; ty(r, t).k == Y_PTR || ty(r, t).k == Y_ARR; t = ty(r, t).to) if (ty(r, t).k == Y_PTR && is_atomic(r, ty(r, t).to)) return 1; return 0; }
static void shape_one(struct reader *r, struct ints *errors, int where, int m, int t, int tag)      /* tag: the struct it is in; 0: a global */
{
    if (noted_any(r, t, W_GUARDED)) {
        int g = guard_of(r, t), id = g > 0 ? id_of(r, g) : 0, q = 0, other = 0;
        if (id && !tag) { q = map_get(&r->globals, id); if (q < 0) q = 0; }
        if (id && tag) { struct members ms = inside_of(r, tag); q = member(r, ms, id); }
        if (!q || !is_lock(r, q)) fault(r, errors, where, ": ", m, " is GUARDED by something that is no mutex next to it");
        struct type y = ty(r, t);
        for (int i = 0; i < y.nnotes; i += 2) { int k = r->kids.v[y.notes + i]; other |= k != W_GUARDED && k != W_STATIC && k != W_OWNED && k != W_OPT && k != W_TEXT; }
        if (noted(r, t, W_COUNT)) fault(r, errors, where, ": ", m, " is GUARDED: put this pointer and its length in a struct, and make that GUARDED");
        else if (!tag && real_kind(r, t) == Y_PTR) fault(r, errors, where, ": ", m, " is GUARDED: put this pointer in a struct, and make that GUARDED");
        else if (!all_whole(r, t, 0)) fault(r, errors, where, ": ", m, " is GUARDED: that works for numbers, for pointers that are OWNED, and for arrays and structs of those (without a mutex or _Atomic in them)");
        else if (other) fault(r, errors, where, ": ", m, " is GUARDED, so it can have no other note than OWNED, OPT and TEXT");
    }
    if (is_atomic(r, t)) {
        struct type y = ty(r, t); int other = 0;
        for (int i = 0; i < y.nnotes; i += 2) { int k = r->kids.v[y.notes + i]; other |= k != W_ATOM && k != W_STATIC; }
        if (other) fault(r, errors, where, ": ", m, " is _Atomic, so it can have no note, and no width in bits");
    }
}
static void shape(struct reader *r, struct ints *errors)
{
    int all = intern(r, "global");
    for (size_t i = 0; i < r->structs.p.n && !r->bad; i++) {
        int tag = r->structs.p.v[i].k;
        if (tag < 0) continue;
        struct members ms = inside_of(r, tag); struct map yes = {0}; int is_union = !strncmp(say(r, tag), "union", 5);
        for (int k = 0; k < ms.n; k += 2) if (shares(r, r->kids.v[ms.at + k + 1])) map_set(&yes, r->kids.v[ms.at + k], 1);
        for (int k = 0; k < ms.n && !r->bad; k += 2) {
            int m = r->kids.v[ms.at + k], t = r->kids.v[ms.at + k + 1], q = real(r, t), in = 0;
            shape_one(r, errors, tag, m, t, tag);
            while (ty(r, q).k == Y_ARR) q = real(r, ty(r, q).to);
            if (ty(r, q).k == Y_UNION) { struct members z = inside_of(r, ty(r, q).text); for (int j = 1; j < z.n; j += 2) in |= shares(r, r->kids.v[z.at + j]); }
            if (is_union && map_has(&yes, m) || in) fault(r, errors, tag, ": ", m, ": what threads share cannot be in a union");
            struct type y = ty(r, t);
            for (int j = 0; j < y.nnotes; j += 2) {
                int note = r->kids.v[y.notes + j], v = r->kids.v[y.notes + j + 1], hit = 0; struct map ns = {0};
                if (note == W_GUARDED || !v) continue;
                names(r, v, &ns);
                for (size_t z = 0; z < ns.p.n; z++) hit |= map_has(&yes, ns.p.v[z].k);
                map_free(ns);
                if (hit) fault(r, errors, tag, ": the note of ", m, " depends on a number that other threads may change");
            }
            under(r, t, tag, ": ", m, errors);
        }
        map_free(yes);
    }
    for (size_t i = 0; i < r->globals.p.n && !r->bad; i++) {
        int n = r->globals.p.v[i].k, t = r->globals.p.v[i].v;
        if (n < 0) continue;
        shape_one(r, errors, all, n, t, 0);
        under(r, t, W_NONE, "", n, errors);
        int v = map_get(&r->values, n);
        if (shares(r, t) && map_has(&r->hasinit, n) && !(v >= 0 && starts(r, t, v))) fault(r, errors, W_NONE, "", n, ": what threads share starts as {0}, or with names: {.limit = 5}");
    }
}

/* ---- which mutex is locked where, and what a thread may not do.
 * Goes over every expression of a function, by the statements they are in. All ways to one place have to have the same locked. */
struct locks { struct node w; int fn, held; struct ints vars, out, next; struct map moved, calls; };      /* w: the statement. held: a set of names, as s.m. vars: every variable, as often as it is declared */
enum top { PART, VALUE, ADDRESS, ATOMIC };      /* what a place is for: part of a longer one, its value, &, an atomic function */
static void race(struct reader *r, struct locks *s, const char *a TEXT, int x, const char *b TEXT)      /* the first one counts */
{
    if (r->bad || map_has(&r->w.race, s->fn)) return;
    int why = line_of(r, a, x, b, 0, "");
    map_set(&r->w.race, s->fn, why);
}
static void mention(struct reader *r, struct locks *s, int n) { if (map_has(&r->globals, n) && !alone(r, n, 0)) race(r, s, "uses ", n, ", which another thread may change: make it const, _Atomic or GUARDED"); }
static int is_param(const struct reader *r, int t, int n) { struct type f = ty(r, t); for (int i = 0; i < f.nparams; i += 2) if (r->kids.v[f.params + i] == n) return 1; return 0; }
static int loose(struct reader *r, int f, int v)      /* what other threads may change in the value of a note. f: the type of the function */
{
    struct map m = {0}; struct ints all = {0}; size_t from = r->tmp.n; int found = 0;
    names(r, v, &m);
    for (size_t i = 0; i < m.p.n; i++) if (m.p.v[i].k >= 0) { int k = m.p.v[i].k; ints_add(&r->tmp, k); }
    sort_names(r, from);
    walk(r, v, &all);
    for (size_t i = from; i < r->tmp.n && !found && !r->bad; i++) {
        int n = r->tmp.v[i], g = map_get(&r->globals, n), in = 0;
        if (g >= 0 && !is_param(r, f, n) && (noted_any(r, g, W_GUARDED) || noted_any(r, g, W_ATOM))) found = n;
        for (size_t k = 0; k < all.n; k++) { struct node x = nd(r, all.v[k]); in |= x.k == E_MEM && x.s == n; }
        if (in) for (size_t k = 0; k < r->shapes.n && !found; k++) { struct members ms = r->shapes.v[k]; int q = member(r, ms, n); if (q && (noted_any(r, q, W_GUARDED) || is_atomic(r, q))) found = n; }
    }
    r->tmp.n = from; map_free(m); free(all.v);
    return found;
}
static void fixed_note(struct reader *r, int f, int t)      /* asked when the function is called, and nobody knows what is locked then */
{
    struct type y = ty(r, t);
    for (int i = 0; i < y.nnotes && !r->bad; i += 2) {
        int k = r->kids.v[y.notes + i], v = r->kids.v[y.notes + i + 1], n = v && k != W_FROM && k != W_K_INTO ? loose(r, f, v) : 0;
        if (n) wrong(r, "a note depends on ", n, ", which other threads may change", 0, "");
    }
}
static int times(const struct ints *l, int x) { int n = 0; for (size_t i = 0; i < l->n; i++) n += l->v[i] == x; return n; }
/* What a mutex, or the struct of a member that needs one, is called here: only something that stays the same. 0: it has no name */
static int key(struct reader *r, const struct locks *s, int e)
{
    int x = strip(r, e), far = 0; struct node n = nd(r, x);
    if (n.k == E_MEM) { int b = key(r, s, n.a); return b ? line_of(r, "", b, ".", n.s, "") : 0; }
    if (n.k == E_UN && n.s == W_MUL) { x = strip(r, n.a); far = 1; }
    else if (n.k == E_AT && nd(r, strip(r, n.b)).k == E_NUM && is_zero(r, n.b)) { x = strip(r, n.a); far = 1; }
    n = nd(r, x);
    if (far && n.k == E_UN && n.s == W_AND) { x = strip(r, n.a); n = nd(r, x); far = 0; }
    if (n.k != E_ID) return 0;
    int ptr = kind_at(r, x) == Y_PTR, here = scope_get(r, n.s) != 0;
    if (r->bad || ptr != far || here && times(&s->vars, n.s) != 1 || ptr && (map_has(&s->moved, n.s) || !here)) return 0;
    return n.s;
}
static int lock_of(struct reader *r, const struct locks *s, int e)
{
    struct node x = snd(r, e);
    if (no_lock(r, e)) { no(r, "lock() and unlock() need &s->m, where m is a mutex"); return 0; }
    int k = key(r, s, x.a), t = typ(r, x.a);
    if (r->bad) return 0;
    if (!k) no(r, "lock through a pointer variable that stays the same, as in  struct shared *s = j->s; lock(&s->m);");
    if (ty(r, real(r, t)).fixed) no(r, "locks something const");
    return k;
}
static int is_place(struct node n) { return n.k == E_MEM || n.k == E_AT || n.k == E_ID || n.k == E_UN && n.s == W_MUL; }
static int sleeps(int f) { return f == W_WAIT_ON || f == W_WAIT_UNTIL || f == W_WAKE_ONE || f == W_WAKE_ALL; }
static int denied(const struct reader *r, int f)      /* functions that are not made for threads */
{
    const char *s = say(r, f);
    return !strcmp(s, "strerror") || !strcmp(s, "getenv") || !strcmp(s, "rand") || !strcmp(s, "srand") || !strcmp(s, "system") || !strcmp(s, "exit") || !strcmp(s, "perror");
}
static int has_float(const struct reader *r, int t)      /* float or double, or with more words */
{
    const char *s = say(r, t); size_t n = strlen(s);
    for (size_t i = 0; i < n; i++) if ((!i || s[i - 1] == ' ') && (whole_word(s, n, i, "float") || whole_word(s, n, i, "double"))) return 1;
    return 0;
}
static void look_in(struct reader *r, struct locks *s, int e, int top);
static void chain(struct reader *r, struct locks *s, int e, int top)      /* a place: s->a.b[i] */
{
    int x = strip(r, e), needs = 0; struct node n = nd(r, x);
    if (r->bad) return;
    if (!is_place(n)) { look_in(r, s, x, VALUE); return; }
    int t = typ(r, x);
    if (r->bad) return;
    struct type y = ty(r, real(r, t));
    if (n.k == E_ID && !scope_get(r, n.s)) {
        int g = map_get(&r->globals, n.s);
        if (g < 0 && map_has(&r->fn, n.s)) return;
        mention(r, s, n.s);
        if (g >= 0 && noted_any(r, g, W_GUARDED)) { int k = guard_of(r, g); needs = k > 0 ? snd(r, k).s : W_NONE; if (!set_has(r, s->held, needs)) { no_name(r, "", line_of(r, "", n.s, " is GUARDED, and its mutex is not locked here", 0, "")); return; } }
    } else if (n.k == E_MEM) {
        int o = typ(r, n.a); struct members ms = members(r, o); int m = r->bad ? 0 : member(r, ms, n.s);
        if (r->bad) return;
        if (is_mutex(r, o)) { no(r, "the inside of a mutex or condition"); return; }
        if (noted_any(r, m, W_GUARDED)) {
            int b = key(r, s, n.a), k = guard_of(r, m);
            if (!b) { wrong(r, "", n.s, " is GUARDED: use it through a pointer variable that stays the same, as in  struct shared *s = j->s;", 0, ""); return; }
            needs = line_of(r, "", b, ".", k > 0 ? snd(r, k).s : W_NONE, "");
            if (!set_has(r, s->held, needs)) { wrong(r, "", n.s, " is GUARDED, and its mutex is not locked here", 0, ""); return; }
        }
    }
    if (top == ADDRESS && is_atomic(r, t)) no(r, "the address of an _Atomic number");
    if (top == VALUE) {
        int q = real(r, t);
        while (ty(r, q).k == Y_ARR) q = real(r, ty(r, q).to);
        if (y.k == Y_ARR && shares(r, not_guarded(r, t)) && (ty(r, q).k != Y_STRUCT || is_mutex(r, q))) no(r, "an array that threads share: use its elements, one by one");
        if (y.k == Y_STRUCT && shares(r, not_guarded(r, real(r, t)))) no(r, "a struct that threads share cannot be read or written as a whole");
    }
    if (n.k == E_MEM) chain(r, s, n.a, PART);
    else if (n.k == E_AT) { int array = kind_at(r, n.a) == Y_ARR; chain(r, s, n.a, array ? PART : VALUE); look_in(r, s, n.b, VALUE); }
    else if (n.k == E_UN) { struct node a = snd(r, n.a); if (a.k == E_UN && a.s == W_AND) chain(r, s, a.a, top); else chain(r, s, n.a, VALUE); }
}
static void look_call(struct reader *r, struct locks *s, int e)
{
    struct node c = nd(r, e); int f = direct(r, e);
    if (f == W_LOCK || f == W_UNLOCK || sleeps(f)) { int says = no_lines(r, f); wrong(r, "", says, "() is a statement of its own", 0, ""); return; }
    if (f == W_TIME_MS) return;
    if (f && flags_of(f) & ATOMF) {
        struct node x = snd(r, arg(r, c, 0)); int t = x.k == E_UN && x.s == W_AND ? typ(r, x.a) : 0;
        if (r->bad) return;
        if (!t || !noted_any(r, t, W_ATOM)) { wrong(r, "", f, "() needs the address of an _Atomic number", 0, ""); return; }
        chain(r, s, x.a, ATOMIC);
        for (int i = 1; i < c.n; i++) look_in(r, s, arg(r, c, i), VALUE);
        return;
    }
    if (f == W_PARALLEL) { int w = id_of(r, arg(r, c, 0)); map_set(&s->calls, w, 1); look_in(r, s, arg(r, c, 1), VALUE); look_in(r, s, arg(r, c, 2), VALUE); return; }
    if (!f) { race(r, s, "calls through a pointer, so nobody knows what the thread runs", 0, ""); look_in(r, s, c.a, VALUE); }
    else if (denied(r, f) && !body_of(r, f)) race(r, s, "calls ", f, "(), which is not made for threads");
    else map_set(&s->calls, f, 1);
    if (f == W_F_QSORT && !body_of(r, f) && c.n == 4) { struct node g = snd(r, arg(r, c, 3)); if (g.k == E_UN) g = snd(r, g.a); map_set(&s->calls, g.s, 1); c.n = 3; }
    for (int i = 0; i < c.n; i++) look_in(r, s, arg(r, c, i), VALUE);
}
static void look_in_(struct reader *r, struct locks *s, int e, int top)
{
    struct node n = nd(r, e);
    if (n.k == E_PAR) { look_in(r, s, n.a, top); return; }
    if (is_place(n)) { chain(r, s, e, top); return; }
    if (n.k == E_UN && n.s == W_AND) { if (is_place(snd(r, n.a))) chain(r, s, n.a, ADDRESS); else look_in(r, s, strip(r, n.a), VALUE); return; }
    if (n.k == E_CALL) { look_call(r, s, e); return; }
    if (n.k == E_SET && n.s != W_SET || n.k == E_POST || is_step(n)) {
        int t = typ(r, n.a);
        if (r->bad) return;
        if (noted_any(r, t, W_ATOM) && has_float(r, real_text(r, t))) no(r, "+= on an _Atomic float or double: use a mutex, or add up in the job");
    }
    if (n.k == E_LIT && shares(r, n.t)) no(r, "a struct that threads share is made where it is declared, or by calloc()");
    for (int i = 0, k; !r->bad && (k = kid(r, e, i)) >= 0; i++) look_in(r, s, k, VALUE);
}
static void look_in(struct reader *r, struct locks *s, int e, int top) { if (r->bad) return; if (deeper(r)) look_in_(r, s, e, top); r->deep--; }

/* Statements. 1: what comes after can be reached */
static void same_held(struct reader *r, const struct locks *s, int a, const char *what TEXT) { if (a == s->held || r->bad) return; int w = intern(r, what); wrong(r, "a mutex is locked in one case and not in another: ", w, "", 0, ""); }
static int last_of(const struct ints *l) { return l->n ? l->v[l->n - 1] : 0; }
static int locks_in(struct reader *r, struct locks *s, int x);
static int after(struct reader *r, struct locks *s, int x, int on)      /* the next statement. One that is only reached by a jump starts with what is locked at the switch, or nothing */
{
    int k = nd(r, x).k;
    if (!on && k == S_CASE) s->held = last_of(&s->out);
    if (!on && k == S_LABEL) s->held = 0;
    return locks_in(r, s, x);
}
static void locks_var(struct reader *r, struct locks *s, struct node v)
{
    if (is_atomic(r, v.t) || is_under(r, v.t)) wrong(r, "", v.s, ": _Atomic numbers live in a struct or a global", 0, "");
    if (noted(r, v.t, W_STATIC) && !never_changes(r, v.t)) race(r, s, "has a static, ", v.s, ", which another thread may change");
    if (noted(r, v.t, W_GUARDED)) wrong(r, "", v.s, ": GUARDED is for members of a struct, and globals", 0, "");
    if (v.a && shares(r, v.t) && real_kind(r, v.t) != Y_PTR && !(nd(r, v.a).k == E_INIT && starts(r, v.t, v.a))) wrong(r, "", v.s, ": what threads share starts as {0}, or with names: {.limit = 5}", 0, "");
    scope_add(r, v.s, v.t);
    if (v.a) look_in(r, s, v.a, VALUE);
}
static int locks_expr(struct reader *r, struct locks *s, int x)
{
    int e = strip(r, x), f = nd(r, e).k == E_CALL ? direct(r, e) : 0; struct node c = nd(r, e);
    if (f && sleeps(f)) {
        int wait = f == W_WAIT_ON ? 2 : f == W_WAIT_UNTIL ? 3 : 0, says = no_lines(r, f);
        if (c.n != (wait ? wait : 1)) { no(r, "wrong number of arguments"); return 0; }
        struct node a = snd(r, arg(r, c, 0)); int t = a.k == E_UN && a.s == W_AND ? typ(r, a.a) : 0;
        if (r->bad) return 0;
        if (!t || real_text(r, t) != W_CONDITION) { wrong(r, "", says, "() needs &s->c, where c is a condition", 0, ""); return 0; }
        if (ty(r, real(r, t)).fixed) no(r, "wakes something const");
        chain(r, s, a.a, ADDRESS);
        if (!wait || r->bad) return 1;
        int k = lock_of(r, s, arg(r, c, 1));
        if (r->bad) return 0;
        chain(r, s, snd(r, arg(r, c, 1)).a, ADDRESS);
        if (!set_has(r, s->held, k)) wrong(r, "", says, "() needs its mutex locked here", 0, "");
        for (int i = 2; i < c.n; i++) look_in(r, s, arg(r, c, i), VALUE);
        return 1;
    }
    if (f == W_LOCK || f == W_UNLOCK) {
        if (c.n != 1) { no(r, "wrong number of arguments"); return 0; }
        int k = lock_of(r, s, arg(r, c, 0));
        if (r->bad) return 0;
        chain(r, s, snd(r, arg(r, c, 0)).a, ADDRESS);
        int has = set_has(r, s->held, k);
        if (f == W_LOCK && has) no(r, "locks a mutex that is locked already");
        if (f == W_UNLOCK && !has) no(r, "unlocks a mutex that is not locked here");
        if (r->bad) return 0;
        s->held = f == W_LOCK ? set_add(r, s->held, k) : set_less(r, s->held, k);
        return 1;
    }
    look_in(r, s, x, VALUE);
    if (c.k != E_CALL || r->bad) return 1;
    int g = f ? map_get(&r->fn, f) : -1;
    return !(knows(r, e, W_F_EXIT) || knows(r, e, W_F_ABORT) || g >= 0 && r->fns.v[g].stops);
}
static int locks_loop(struct reader *r, struct locks *s, struct node n)
{
    int body = n.k == S_FOR ? n.d : n.b, c = n.k == S_FOR ? n.b : n.a;
    scope_open(r);
    if (n.k == S_FOR && n.a) locks_in(r, s, n.a);
    int a = s->held;
    ints_add(&s->out, a); ints_add(&s->next, a);
    if (c && n.k != S_DO) look_in(r, s, c, VALUE);
    if (after(r, s, body, 1)) same_held(r, s, a, "round a loop");
    s->held = a;
    if (c && n.k == S_DO) look_in(r, s, c, VALUE);
    if (n.k == S_FOR && n.c) look_in(r, s, n.c, VALUE);
    s->held = a; s->out.n--; s->next.n--;
    scope_close(r);
    return 1;
}
static int locks_in_(struct reader *r, struct locks *s, int x)
{
    struct node n = nd(r, x); int on = 1;
    s->w = n;
    switch (n.k) {
    case S_BLOCK:
        scope_open(r);
        for (int i = 0; i < n.n && !r->bad; i++) on = after(r, s, r->kids.v[n.at + i], on);
        scope_close(r);
        return on;
    case S_DECL: for (int i = 0; i < n.n && !r->bad; i++) locks_var(r, s, nd(r, r->kids.v[n.at + i])); return 1;
    case S_EXPR: return locks_expr(r, s, n.a);
    case S_IF: {
        look_in(r, s, n.a, VALUE);
        int a = s->held, one = after(r, s, n.b, 1), h = s->held, two = 1;
        s->held = a;
        if (n.c) two = after(r, s, n.c, 1);
        if (one && two) same_held(r, s, h, "after an if");
        else if (one) s->held = h;
        return one || two;
    }
    case S_WHILE: case S_FOR: case S_DO: return locks_loop(r, s, n);
    case S_SWITCH: {
        look_in(r, s, n.a, VALUE);
        int a = s->held;
        ints_add(&s->out, a);
        if (after(r, s, n.b, 1)) same_held(r, s, a, "after a switch");
        s->held = a; s->out.n--;
        return 1;
    }
    case S_CASE: if (s->out.n) same_held(r, s, last_of(&s->out), "at a case"); return 1;
    case S_BREAK: if (s->out.n) same_held(r, s, last_of(&s->out), "at a break"); return 0;
    case S_CONTINUE: if (s->next.n) same_held(r, s, last_of(&s->next), "at a continue"); return 0;
    case S_LABEL: case S_GOTO: if (s->held) no(r, n.k == S_LABEL ? "a label while a mutex is locked" : "a goto while a mutex is locked"); return n.k == S_LABEL;
    case S_RETURN: if (n.a) look_in(r, s, n.a, VALUE); if (s->held) no(r, "returns with a mutex still locked"); return 0;
    case S_EMPTY: return 1;
    default: no(r, "not a statement"); return 0;
    }
}
static int locks_in(struct reader *r, struct locks *s, int x) { int on = 0; if (r->bad) return 0; if (deeper(r)) on = locks_in_(r, s, x); r->deep--; return on; }
static void locks_begin(struct reader *r, struct locks *s, struct fn f)
{
    struct ints all = {0}; struct type y = ty(r, f.t);
    walk(r, f.body, &all);
    for (int i = 0; i < y.nparams; i += 2) ints_add(&s->vars, r->kids.v[y.params + i]);
    for (size_t i = 0; i < all.n; i++) {
        struct node x = nd(r, all.v[i]);
        if (x.k == S_VAR) ints_add(&s->vars, x.s);
        if (x.k == E_UN && x.s == W_AND) { int v = id_of(r, x.a); if (v) map_set(&s->moved, v, 1); }
        if (x.k == E_CALL && id_of(r, x.a) == W_N_TAKE) for (int k = 0; k < x.n; k++) { int v = id_of(r, arg(r, x, k)); if (v) map_set(&s->moved, v, 1); }
    }
    for (int i = 0; i < y.nparams && !r->bad; i += 2) {
        int n = r->kids.v[y.params + i], t = r->kids.v[y.params + i + 1]; struct type q = ty(r, t);
        if (is_atomic(r, t) || is_under(r, t)) wrong(r, "", n, ": _Atomic numbers live in a struct or a global", 0, "");
        if (real_kind(r, t) == Y_STRUCT && shares(r, t)) wrong(r, "", n, ": a struct that threads share cannot be copied: use a pointer", 0, "");
        for (int k = 1; k < q.nnotes && !r->bad; k += 2) {
            struct map m = {0}; size_t from = r->tmp.n;
            if (r->kids.v[q.notes + k]) names(r, r->kids.v[q.notes + k], &m);
            for (size_t z = 0; z < m.p.n; z++) if (m.p.v[z].k >= 0 && !is_param(r, f.t, m.p.v[z].k)) { int id = m.p.v[z].k; ints_add(&r->tmp, id); }
            map_free(m); sort_names(r, from);
            for (size_t z = from; z < r->tmp.n; z++) mention(r, s, r->tmp.v[z]);
            r->tmp.n = from;
        }
    }
    fixed_note(r, f.t, f.t);
    for (int i = 1; i < y.nparams; i += 2) fixed_note(r, f.t, r->kids.v[y.params + i]);
    for (size_t i = 0; i < all.n; i++) { struct node x = nd(r, all.v[i]); if (x.k == S_VAR) fixed_note(r, f.t, x.t); }
    free(all.v);
}
static void locks(struct reader *r, int f)      /* the function number f, after its owners */
{
    if (r->bad) return;
    struct fn x = r->fns.v[f]; struct type y = ty(r, x.t); struct locks s = {.w = {.file = x.file, .line = r->t.v[x.tok].line}, .fn = x.name, .moved = map_copy(&r->o.set_ids)};
    scope_clear(r); scope_open(r);
    for (int i = 0; i < y.nparams; i += 2) scope_add(r, r->kids.v[y.params + i], r->kids.v[y.params + i + 1]);
    locks_begin(r, &s, x);
    int on = locks_in(r, &s, x.body);
    if (on && s.held) no(r, "ends with a mutex still locked");
    if (r->bad) { r->w.fixed = 0; placed(r, s.w); map_drop(&r->w.race, x.name); }
    else for (size_t i = 0; i < s.calls.p.n; i++) { ints_add(&r->w.calls, x.name); int c = s.calls.p.v[i].k; ints_add(&r->w.calls, c); }
    free(s.vars.v); free(s.out.v); free(s.next.v); map_free(s.moved); map_free(s.calls);
}

/* ---- what a job reaches */
enum how { OWN, OWN1, SEE, SEE1, WRITES };
struct reach { int at, t, how, deep; };      /* the place and the type of a pointer, how it is used, and whether there are more behind it */
LIST(reachs, struct reach)
static int shown_place(struct reader *r, int at)      /* job.a[1].b */
{
    struct node n = nd(r, at);
    if (n.k == E_MEM) { int b = shown_place(r, n.a); return line_of(r, "", b, ".", n.s, ""); }
    if (n.k != E_AT || nd(r, n.b).k == E_ID) return intern(r, "job");
    int b = shown_place(r, n.a);
    return line_of(r, "", b, "[", nd(r, n.b).s, "]");
}
static void pointers(struct reader *r, int t, int at, struct reachs *out);
static void pointers_(struct reader *r, int t, int at, struct reachs *out)      /* every pointer in a job */
{
    struct type y = ty(r, real(r, t));
    if (y.k == Y_PTR) { reachs_add(out, (struct reach){.at = at, .t = t}); return; }
    if (y.k == Y_FUNC) { no(r, "a job with a pointer to a function"); return; }
    if (y.k == Y_UNION && (is_system(r, t) || holds(r, real(r, t), H_PTR))) { no(r, "a job with a pointer in a union"); return; }
    if (y.k == Y_ARR && holds(r, real(r, t), H_RAW) && !is_mutex(r, y.to)) {
        struct num n = {0};
        if (y.size) n = fold(r, y.size);
        if (!n.ok || !n.neg && n.v > 64) { no(r, "a job with a long array of pointers"); return; }
        for (int i = 0; !n.neg && i < (int)n.v && !r->bad; i++) { int k = number_of(r, i), z = leaf(r, E_NUM, k), x = pairs_of(r, E_AT, 0, at, z); pointers(r, y.to, x, out); }
    } else if (y.k == Y_STRUCT && !is_mutex(r, t)) {
        struct members m = inside_of(r, y.text);
        for (int i = 0; i < m.n && !r->bad; i += 2) {      /* what is GUARDED: only with the mutex, and nobody else has a pointer into it */
            int q = r->kids.v[m.at + i + 1];
            if (noted_any(r, q, W_GUARDED)) continue;
            int x = pairs_of(r, E_MEM, r->kids.v[m.at + i], at, 0);
            pointers(r, q, x, out);
        }
    }
}
static void pointers(struct reader *r, int t, int at, struct reachs *out) { if (r->bad) return; if (deeper(r)) pointers_(r, t, at, out); r->deep--; }
static void reached(struct reader *r, int t, struct map *seen)      /* all types that can be reached from it */
{
    struct type y = ty(r, real(r, t));
    if (y.k == Y_PTR || y.k == Y_ARR) { reached(r, y.to, seen); return; }
    if (map_has(seen, y.text)) return;
    map_set(seen, y.text, 1);
    struct members m = parts_of(r, y);
    for (int i = 1; i < m.n; i += 2) reached(r, r->kids.v[m.at + i], seen);
}
static int owns_all(struct reader *r, int t, const struct seen *up OPT)      /* every pointer in it owns what it points to, all the way down */
{
    struct type y = ty(r, real(r, t));
    if (y.k == Y_PTR) return noted(r, t, W_OWNED) && owns_all(r, y.to, up);
    if (y.k == Y_ARR) return owns_all(r, y.to, up);
    if (y.k == Y_FUNC || is_system(r, t)) return 0;
    if (y.k != Y_STRUCT && y.k != Y_UNION) return y.k == Y_INT;
    if (was_seen(up, y.text)) return 1;
    struct members m = inside_of(r, y.text); struct seen s = {y.text, up};
    for (int i = 1; i < m.n; i += 2) if (!owns_all(r, r->kids.v[m.at + i], &s)) return 0;
    return m.n > 0;
}
static void reaches(struct reader *r, int job, int at, struct reachs *out)      /* for the question before the threads start; or refuses what can never be known */
{
    int owned = 0, writes = 0;
    pointers(r, job, at, out);
    for (size_t i = 0; i < out->n && !r->bad; i++) {
        struct reach x = out->v[i]; int to = to_of(r, x.t), own = noted(r, x.t, W_OWNED), name = shown_place(r, x.at); struct type y = ty(r, real(r, to));
        if (y.k == Y_UNION && is_system(r, to)) { out->v[i].how = own ? OWN1 : SEE1; continue; }
        if (y.k != Y_INT && y.k != Y_STRUCT || y.k == Y_STRUCT && !inside_of(r, y.text).n) wrong(r, "", name, ": threads cannot be given this kind of pointer", 0, "");
        if (is_mutex(r, to)) wrong(r, "", name, ": a pointer to a mutex: use one to the struct it is in", 0, "");
        int deep = leads(r, to, 0);
        if (deep && !owns_all(r, to, 0)) wrong(r, "", name, " leads to pointers that borrow: nobody knows what else leads there", 0, "");
        if (deep && !own && !y.fixed) wrong(r, "", name, " leads to more pointers: a job may own such memory, or only read it (const)", 0, "");
        int how = own ? OWN : y.fixed || sync(r, to) ? SEE : WRITES;
        out->v[i].how = how; out->v[i].deep = deep;
        owned |= how == OWN; writes |= how == WRITES;
    }
    for (size_t i = 0; i < out->n && !r->bad; i++) {
        struct reach x = out->v[i]; struct map k = {0}; int name = shown_place(r, x.at), into = 0;
        if (!x.deep) continue;
        reached(r, x.t, &k);
        for (size_t j = 0; j < out->n; j++) { struct reach q = out->v[j]; int to = to_of(r, q.t); if (q.how == WRITES || q.how == SEE) into |= q.how == WRITES || !sync(r, to) || map_has(&k, real_text(r, to)); }
        if (x.how == OWN && into) wrong(r, "", name, " owns memory with more pointers in it, and another pointer of a job could lead into that", 0, "");
        if (x.how == SEE && (owned || writes)) wrong(r, "", name, " leads to more pointers, and a job can write through another pointer: it could be the same memory", 0, "");
        if (x.how == SEE && map_has(&k, real_text(r, job))) wrong(r, "", name, " leads to memory that can hold the jobs themselves", 0, "");
        map_free(k);
    }
}
static int job_type(struct reader *r, struct node c)      /* the type of a job in parallel(work, jobs, n) */
{
    if (c.n != 3) { no(r, "parallel(work, jobs, n)"); return 0; }
    int work = id_of(r, arg(r, c, 0)), f = work ? map_get(&r->fn, work) : -1, jobs = arg(r, c, 1);
    if (f < 0 || scope_get(r, work)) { no(r, "parallel() needs the name of a function"); return 0; }
    int ft = r->fns.v[f].t, t = typ(r, jobs);
    if (r->bad) return 0;
    struct type y = ty(r, ft), a = ty(r, real(r, t));
    if (a.k != Y_PTR && a.k != Y_ARR) { no(r, "parallel() needs an array of jobs"); return 0; }
    int job = real(r, a.to), p = y.nparams == 2 ? r->kids.v[y.params + 1] : 0;
    if (real_kind(r, y.to) != Y_VOID || !p || y.nnotes || ty(r, p).nnotes || real_kind(r, p) != Y_PTR || !same(r, to_of(r, p), a.to)) {
        int id = line_of(r, "", work, "() has to be  void ", work, "(T *job)  for an array of T");
        no_name(r, "", id); return 0;
    }
    struct type j = ty(r, job);
    if (j.k != Y_INT && j.k != Y_STRUCT || j.k == Y_STRUCT && !inside_of(r, j.text).n) no(r, "a job is a number or a struct");
    if (!pure(r, jobs)) no(r, "parallel() with side effects in its array");
    if (is_ptr(r, arg(r, c, 2))) no(r, "parallel(work, jobs, n): n is a number");
    return r->bad ? 0 : job;
}
static int parallel_code(struct reader *r, int e)
{
    struct node c = nd(r, e); int job = job_type(r, c), work = id_of(r, arg(r, c, 0));
    if (r->bad) return 0;
    if (!map_has(&r->w.workers, work)) { int line = number_of(r, r->w.line), at = line_of(r, "", r->w.file, ":", line, ""); map_set(&r->w.workers, work, at); }
    int i = (int)r->w.parallels.n + 1, id = number_of(r, i), pj = intern(r, "pj_"), pi = intern(r, "pi_"), jp = ptr_to(r, job), size = plain(r, Y_INT, W_SIZE_T);
    int at = pairs_of(r, E_AT, 0, leaf(r, E_ID, pj), leaf(r, E_ID, pi)), ptr = spelled(r, jp, W_NONE), n = 0; struct ints names = {0}, blocks = {0}; struct reachs out = {0};
    for (size_t k = 0; k < r->scope.n; k++) ints_add(&names, r->scope.v[k]);
    for (size_t k = 0; k < r->blocks.n; k++) ints_add(&blocks, r->blocks.v[k]);
    int on = r->w.on, loop = r->w.loop; size_t from = r->tmp.n;
    r->w.on = 0; r->w.loop = 0;
    scope_clear(r); scope_open(r); scope_add(r, pj, jp); scope_add(r, pi, size);      /* in a thread, nothing else is there */
    int a = pairs_of(r, E_UN, W_AND, at, 0);
    ints_add(&r->tmp, a);
    struct node call = {.k = E_CALL, .a = leaf(r, E_ID, work), .n = 1};
    call.at = keep(r, from);
    int run = code(r, make(r, call)), have = spelled(r, jp, pj);
    have = FILL("$ = j_; __attribute__((unused)) size_t pj___n = pi_ + 1;", have);
    reaches(r, job, at, &out);
    for (size_t k = 0; k < out.n && !r->bad; k++) {
        struct reach x = out.v[k]; int v = code(r, x.at), bytes = 0, nr = number_of(r, (int)k + 1);
        if (x.how == OWN1 || x.how == SEE1) bytes = intern(r, "sizeof(void *)");
        else if (x.how == OWN) bytes = FILL("($ ? par_block_((void *)($)) : 0)", v, v);
        else { int l = length(r, x.at), s = spelled(r, real(r, to_of(r, x.t)), W_NONE); bytes = FILL("($) * sizeof($)", l, s); }
        int one = FILL(x.how == OWN || x.how == OWN1 || x.how == WRITES ? "o_[$] = (struct par_span_){(char *)($), $, pi_, 1};" : "o_[$] = (struct par_span_){(char *)($), $, pi_, 0};", nr, v, bytes);
        ints_add(&r->tmp, one);
    }
    int spans = join(r, from, " "), count = number_of(r, (int)out.n + 1);
    scope_clear(r);
    for (size_t k = 0; k < names.n; k++) ints_add(&r->scope, names.v[k]);
    for (size_t k = 0; k < blocks.n; k++) ints_add(&r->blocks, blocks.v[k]);
    r->w.on = on; r->w.loop = loop;
    free(names.v); free(blocks.v); free(out.v);
    if (r->bad) return 0;
    int text = FILL("static void par_run_$(void *j_) { size_t pi_ = 0; $ $; }\nstatic void par_see_$(void *j_, size_t pi_, struct par_span_ *o_) { $ o_[0] = (struct par_span_){(char *)(pj_ + pi_), sizeof(*pj_), pi_, 1}; $ }\n", id, have, run, id, have, spans);
    ints_add(&r->w.parallels, text);
    int js = code(r, arg(r, c, 1)); n = code(r, arg(r, c, 2));
    int l = length(r, arg(r, c, 1)), fits = FILL("pn_ <= ($)", l); fits = need(r, fits, "arg", 0, e);
    int free_of = FILL("par_apart_((void *)pp_, pn_, $, par_see_$)", count, id); free_of = need(r, free_of, "par", 0, e);
    return FILL("({ $ pp_; size_t pn_ = $; pp_ = $; $; $; par_go_(par_run_$, (void *)pp_, sizeof(*pp_), pn_); })", ptr, n, js, fits, free_of, id);
}

/* The function number f as it is written out, checked by all rules; 0 and r->bad: it is refused. Its body has to be read */
static int checked(struct reader *r, int f)
{
    begin_fn(r, f);
    int c = function_code(r, f);
    if (!r->bad) owners(r, f);
    locks(r, f);
    if (r->bad) return 0;
    r->w.sent = (int)r->w.parallels.n;
    return c;
}

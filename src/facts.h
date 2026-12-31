/* What one file says of itself, kept until all files are read: they have to agree with each other. */
enum kind_of_fact {
    F_ERROR, F_FAILED, F_CHECK, F_TRUST,      /* name: the message. F_FAILED: GCC refused the file */
    F_HAS, F_NEED,                            /* a function that is made here, or used and not made here. a: its notes as a word */
    F_FORM, F_GLOBAL, F_OUTSIDE,              /* all that the type says. a: as a word, b: where its structs start in `tags` */
    F_CALL, F_RACE, F_WORKER,                 /* name calls a; name does a, which no thread may; parallel() runs name, at a */
    F_TOUCH, F_LOOSE, F_BORROW, F_VOID, F_REGROWN,
    F_LIBRARY };                              /* made here under a name of the C library */
struct fact { int file, kind, name, a, b; };
LIST(facts, struct fact)
struct facts_of { struct names names; struct facts all; struct ints tags, short_names, trusted; size_t elsewhere; };      /* tags: how many, tag, form, tag, form... elsewhere: globals that are made in no file given */
static void facts_free(struct facts_of w) { names_free(w.names); free(w.all.v); free(w.tags.v); free(w.short_names.v); free(w.trusted.v); }
static void fact(struct facts_of *w, struct fact f) { facts_add(&w->all, f); }
static void forget(struct facts_of *w, int file)
{
    size_t n = 0;
    for (size_t i = 0; i < w->all.n; i++) { struct fact f = w->all.v[i]; if (f.file == file) continue; w->all.v[n] = f; n++; }
    w->all.n = n;
}
static int has_fact(const struct facts_of *w, int file, int kind) { for (size_t i = 0; i < w->all.n; i++) if (w->all.v[i].file == file && w->all.v[i].kind == kind) return 1; return 0; }
static size_t count_facts(const struct facts_of *w, int kind) { size_t n = 0; for (size_t i = 0; i < w->all.n; i++) n += w->all.v[i].kind == kind; return n; }
static int find_fact(const struct facts_of *w, int file, int kind, int name)      /* the last one, or -1. file -1: any */
{
    int at = -1;
    for (size_t i = 0; i < w->all.n; i++) { struct fact f = w->all.v[i]; if (f.kind == kind && f.name == name && (file < 0 || f.file == file)) at = (int)i; }
    return at;
}
static int message(struct facts_of *w, const char *a TEXT, const char *b TEXT, const char *c TEXT, const char *e TEXT, const char *f TEXT)
{
    struct text t = {0};
    put(&t, a); put(&t, b); put(&t, c); put(&t, e); put(&t, f);
    int id = name_of(&w->names, &t);
    free(t.v);
    return id;
}
static const char *called(const struct facts_of *w, int id) FROM(w) TEXT { return word(&w->names, id); }
static int short_path(struct facts_of *w, int path)      /* without its folder */
{
    struct text t = {0};
    put(&t, called(w, path));
    size_t at = t.n;
    while (at && !SLASH(t.v[at - 1])) at--;
    int id = t.n ? name(&w->names, &t.v[at], t.n - at) : 0;
    free(t.v);
    return id;
}

/* ---- a type as text, so that two files can be compared. \1 opens, \2 closes, \3 stands between the parts */
static void put_word(struct text *t, const char *s TEXT) { size_t n = strlen(s); for (size_t i = 0; i < n; i++) text_add(t, s[i] > 0 && s[i] < 4 ? '?' : s[i]); }
static void put_kind(struct text *t, const struct reader *r, int x)
{
    if (!x) { put(t, "-"); return; }
    struct type y = ty(r, x);
    put(t, "<"); if (y.k) put(t, kind_name(y.k)); put(t, " "); put_word(t, say(r, y.text)); put(t, " "); put_kind(t, r, y.to); put(t, ">");
}
static void put_full(struct facts_of *w, struct text *t, struct reader *r, int x, int param, struct map *tags);
static void put_node(struct facts_of *w, struct text *t, struct reader *r, int e, struct map *tags OPT)      /* without parentheses. A constant of an enum is its number */
{
    while (nd(r, e).k == E_PAR) e = nd(r, e).a;
    struct node n = nd(r, e);
    if (n.k == E_ID && map_has(&r->places, n.s)) { put(t, "(@"); put_int(t, map_get(&r->places, n.s)); put(t, ")"); return; }
    if (n.k == E_ID && map_has(&r->enums, n.s)) {
        struct num x = r->nums.v[map_get(&r->enums, n.s)]; char b[40];
        snprintf(b, sizeof b, "%s%llu", x.neg ? "-" : "", x.v); put(t, "("); put_int(t, E_NUM); put(t, " "); put(t, b); put(t, ")");
        return;
    }
    if (n.k == E_ID && (map_has(&r->mine_static, n.s) || map_has(&r->fn, n.s) && r->fns.v[map_get(&r->fn, n.s)].hidden)) {      /* another file may have another one with this name */
        int v = map_get(&r->values, n.s), g = map_get(&r->globals, n.s); struct num x = v > 0 && ty(r, real(r, g)).fixed ? fold(r, v) : (struct num){0};
        if (x.ok) { char b[40]; snprintf(b, sizeof b, " %s%llu)", x.neg ? "-" : "", x.v); put(t, "("); put_kind(t, r, real(r, g)); put(t, b); return; }
        put(t, "(only in "); if (r->mine.p.n) put_word(t, say(r, r->mine.p.v[0].k)); put(t, " "); put_word(t, say(r, n.s)); put(t, ")");
        return;
    }
    if (!e) { put(t, "-"); return; }
    put(t, "("); put_int(t, n.k); put(t, " "); put_word(t, say(r, n.s));
    if (n.t) { put(t, " "); if (tags) put_full(w, t, r, n.t, 0, tags); else put_kind(t, r, n.t); }
    int parts[4] = {n.a, n.b, n.c, n.d};
    for (int i = 0; i < 4; i++) if (parts[i]) { put(t, " "); put_int(t, i); put_node(w, t, r, parts[i], tags); }
    if (n.k == E_CALL || n.k == E_LIT || n.k == E_INIT) for (int i = 0; i < n.n; i++) { put(t, " "); put_node(w, t, r, r->kids.v[n.at + i], tags); }
    put(t, ")");
}
static void put_notes(struct facts_of *w, struct text *t, struct reader *r, int x, struct map *tags OPT)      /* sorted. tags: also those of the type that it is another name for */
{
    struct map m = {0}; struct ints l = {0};
    int all = tags != 0;
    for (int more = 1; more;) {
        struct type y = ty(r, x);
        for (int i = 0; i < y.nnotes; i += 2) { int k = r->kids.v[y.notes + i], v = r->kids.v[y.notes + i + 1]; if (k != W_K_UNSAFE && !(all && k == W_STATIC)) map_set(&m, k, v); }
        more = all && y.k == Y_NAMED && map_has(&r->typedefs, y.text);
        if (more) x = map_get(&r->typedefs, y.text);
    }
    for (size_t i = 0; i < m.p.n; i++) ints_add(&l, m.p.v[i].k);
    sort_words(r, &l);
    for (size_t i = 0; i < l.n; i++) { int v = map_get(&m, l.v[i]); put(t, " "); put_word(t, say(r, l.v[i])); if (v) { put(t, "="); put_node(w, t, r, v, tags); } }
    map_free(m); free(l.v);
}
static void places(struct reader *r, struct type y)      /* a header may have other names for the parameters: their place counts */
{
    map_clear(&r->places);
    for (int i = 0; i < y.nparams; i += 2) if (r->kids.v[y.params + i]) map_set(&r->places, r->kids.v[y.params + i], i / 2);
}
static int signature(struct facts_of *w, struct reader *r, int f)      /* what a caller goes by: the kinds and the notes */
{
    struct text t = {0}; struct type y = ty(r, f);
    places(r, y);
    for (int i = 0; i < y.nparams; i += 2) { int q = r->kids.v[y.params + i + 1], x = real(r, q); put_kind(&t, r, x); put_notes(w, &t, r, q, 0); put(&t, "\3"); }
    int x = real(r, y.to);
    put_kind(&t, r, x); put_notes(w, &t, r, f, 0);
    map_clear(&r->places);
    int id = name_of(&w->names, &t);
    free(t.v);
    return id;
}
static void put_members(struct facts_of *w, struct text *t, struct reader *r, int tag, struct map *tags)
{
    struct members m = r->shapes.v[shape_of(r, tag)];
    for (int i = 0; i < m.n; i += 2) { put(t, "\3"); put_word(t, say(r, r->kids.v[m.at + i])); put(t, " "); put_full(w, t, r, r->kids.v[m.at + i + 1], 0, tags); }
}
static void put_full(struct facts_of *w, struct text *t, struct reader *r, int x, int param, struct map *tags)
{
    int q = real(r, x); struct type y = ty(r, q); struct num n = y.size ? fold(r, y.size) : (struct num){0};
    struct map outer = {0};
    if (y.k == Y_FN) { outer = TAKE(r->places); places(r, y); }
    put(t, "\1"); if (y.k) put(t, kind_name(y.k)); else put(t, "init"); put(t, "\3"); put_int(t, y.fixed && !param); put(t, "\3");      /* const int n is int n to who calls */
    if (n.ok) { char b[40]; snprintf(b, sizeof b, "%s%llu", n.neg ? "-" : "", n.v); put(t, b); } else if (y.size) put_node(w, t, r, y.size, tags);
    put(t, "\3"); put_notes(w, t, r, x, tags); put(t, "\3");
    if (y.k == Y_PTR || y.k == Y_ARR || y.k == Y_FUNC) put_full(w, t, r, y.to, 0, tags);
    else if (y.k == Y_FN) { for (int i = 0; i < y.nparams; i += 2) { put_full(w, t, r, r->kids.v[y.params + i + 1], 1, tags); put(t, "\3"); } put_full(w, t, r, y.to, 0, tags); }
    else if ((y.k == Y_STRUCT || y.k == Y_UNION) && shape_of(r, y.text) >= 0) {
        if (*say(r, y.text) == 60) { put(t, "<>"); put_members(w, t, r, y.text, tags); }
        else {
            put_word(t, say(r, y.text));
            if (!map_has(tags, y.text)) {
                struct text in = {0};
                map_set(tags, y.text, 0);
                put_members(w, &in, r, y.text, tags);
                int id = name_of(&w->names, &in);
                map_set(tags, y.text, id);
                free(in.v);
            }
        }
    } else put_word(t, say(r, y.text));
    put(t, "\2");
    if (y.k == Y_FN) { struct map in = TAKE(r->places); map_free(in); r->places = outer; }
}
static void add_form(struct facts_of *w, struct reader *r, int file, int kind, int name, int x)
{
    struct text t = {0}; struct map tags = {0};
    put_full(w, &t, r, x, 0, &tags);
    int form = name_of(&w->names, &t), at = ints_add(&w->tags, (int)tags.p.n);
    for (size_t i = 0; i < tags.p.n; i++) { int g = name_text(&w->names, say(r, tags.p.v[i].k)), v = tags.p.v[i].v; ints_add(&w->tags, g); ints_add(&w->tags, v); }
    fact(w, (struct fact){file, kind, name, form, at});
    free(t.v); map_free(tags);
}
/* ---- two of them are the same; an array without a size says less, but nothing else */
static size_t closes(const char *s COUNT(n), size_t n, size_t i)      /* s[i] is \1: where its \2 is */
{
    int deep = 0;
    for (; i < n; i++) { deep += (s[i] == 1) - (s[i] == 2); if (!deep) return i; }
    return n;
}
static size_t part_at(const char *s COUNT(n), size_t n, size_t i, int nr)      /* s[i] is \1: where its part number nr starts, in an array or something simpler */
{
    int deep = 0;
    for (; nr && i < n; i++) { deep += (s[i] == 1) - (s[i] == 2); if (deep == 1 && s[i] == 3) nr--; }
    return i;
}
static int is_array(const char *s COUNT(n), size_t n, size_t i) { return i + 4 < n && s[i] == 1 && !memcmp(&s[i + 1], "arr", 3) && s[i + 4] == 3; }
static int agree(const char *a COUNT(n), size_t n, size_t i, size_t iend WITH(iend <= n), const char *b COUNT(m), size_t m, size_t j, size_t jend WITH(jend <= m))
{
    while (i < iend && j < jend) {
        if (a[i] == 1 && b[j] == 1) {
            size_t x = closes(a, iend, i), y = closes(b, jend, j), from = i + 1, to = j + 1;
            if (is_array(a, iend, i) && is_array(b, jend, j)) {
                size_t p = part_at(a, iend, i, 2), q = part_at(b, jend, j, 2);
                if (p < iend && a[p] == 3 || q < jend && b[q] == 3) { from = part_at(a, iend, i, 4); to = part_at(b, jend, j, 4); }
            }
            if (!agree(a, n, from, x, b, m, to, y)) return 0;
            i = x + 1; j = y + 1;
        } else { if (a[i] != b[j]) return 0; i++; j++; }
    }
    return i >= iend && j >= jend;
}
static int agree_words(const struct facts_of *w, int a, int b)
{
    if (a == b) return 1;
    const char *x = called(w, a), *y = called(w, b); size_t n = strlen(x), m = strlen(y);
    return agree(x, n, 0, n, y, m, 0, m);
}
static int same_forms(const struct facts_of *w, struct fact f, struct fact g)
{
    if (!agree_words(w, f.a, g.a)) return 0;
    struct map m = {0}; int ok = 1;
    for (int i = 0; i < w->tags.v[f.b]; i++) map_set(&m, w->tags.v[f.b + 1 + 2 * i], w->tags.v[f.b + 2 + 2 * i]);
    for (int i = 0; ok && i < w->tags.v[g.b]; i++) { int tag = w->tags.v[g.b + 1 + 2 * i]; if (map_has(&m, tag)) ok = agree_words(w, map_get(&m, tag), w->tags.v[g.b + 2 + 2 * i]); }
    map_free(m);
    return ok;
}
/* ---- what is kept of a file */
static void add_words(struct facts_of *w, const struct reader *r, int file, int kind, const struct map *m) { for (size_t i = 0; i < m->p.n; i++) if (m->p.v[i].k >= 0) { int x = name_text(&w->names, say(r, m->p.v[i].k)); fact(w, (struct fact){file, kind, x, 0, 0}); } }
static int is_library(const struct reader *r, int f) { return map_has(&r->lib, f) || map_has(&r->known, f) || flags_of(f) & FORMATF; }
static void gather(struct facts_of *w, int file, int path, struct reader *r, int fine)      /* path: the word of the name without its folder. fine: nothing was wrong */
{
    if (r->dead) return;
    r->bad = 0; r->deep = 0;
    while (w->short_names.n <= (size_t)file) ints_add(&w->short_names, 0);
    w->short_names.v[file] = path;
    int own = r->mine.p.n ? short_of(r, r->mine.p.v[0].k) : W_NONE;
    add_words(w, r, file, F_TOUCH, &r->o.touch); add_words(w, r, file, F_LOOSE, &r->o.loose);
    for (size_t i = 0; i < r->trusted.n; i++) { int e = message(w, say(r, r->trusted.v[i]), "() in ", say(r, own), ": UNSAFE", ""); fact(w, (struct fact){file, F_TRUST, e, 0, 0}); }
    for (size_t i = 0; i < r->fn.p.n; i++) {
        struct fn f = r->fns.v[r->fn.p.v[i].v]; int id = name_text(&w->names, say(r, f.name));
        if (f.body && f.hidden) continue;      /* no other file can call it */
        if (f.body) { int s = signature(w, r, f.t); fact(w, (struct fact){file, F_HAS, id, s, f.stops}); if (is_library(r, f.name)) fact(w, (struct fact){file, F_LIBRARY, id, 0, 0}); }
        if (f.body || map_has(&r->used, f.name)) add_form(w, r, file, F_FORM, id, f.t);
    }
    for (size_t i = 0; i < r->globals.p.n; i++) {
        struct pair p = r->globals.p.v[i];
        if (p.k < 0) continue;
        int in = map_has(&r->inside, p.k), id = name_text(&w->names, say(r, p.k));
        if (in && is_library(r, p.k)) fact(w, (struct fact){file, F_LIBRARY, id, 0, 0});
        if (in || map_has(&r->outside, p.k)) add_form(w, r, file, in ? F_GLOBAL : F_OUTSIDE, id, p.v);
    }
    for (size_t i = 0; i + 1 < r->w.calls.n; i += 2) { int a = name_text(&w->names, say(r, r->w.calls.v[i])), b = name_text(&w->names, say(r, r->w.calls.v[i + 1])); fact(w, (struct fact){file, F_CALL, a, b, 0}); }
    for (size_t i = 0; i < r->w.race.p.n; i++) if (r->w.race.p.v[i].k >= 0) { int a = name_text(&w->names, say(r, r->w.race.p.v[i].k)), b = name_text(&w->names, say(r, r->w.race.p.v[i].v)); if (b) fact(w, (struct fact){file, F_RACE, a, b, 0}); }
    for (size_t i = 0; i < r->w.workers.p.n; i++) { int a = name_text(&w->names, say(r, r->w.workers.p.v[i].k)), b = name_text(&w->names, say(r, r->w.workers.p.v[i].v)); fact(w, (struct fact){file, F_WORKER, a, b, 0}); }
    if (!fine) return;
    add_words(w, r, file, F_BORROW, &r->o.borrows); add_words(w, r, file, F_REGROWN, &r->w.regrown);
    for (size_t i = 0; i < r->used.p.n; i++) {
        int u = r->used.p.v[i].k, g = u < 0 ? -1 : map_get(&r->fn, u);
        if (g < 0 || r->fns.v[g].body) continue;
        int t = r->fns.v[g].t, to = ty(r, t).to, id = name_text(&w->names, say(r, u));
        if (noted(r, t, W_FROM) && real_kind(r, to_of(r, to)) == Y_VOID) fact(w, (struct fact){file, F_VOID, id, 0, 0});
        if (noted(r, t, W_K_UNSAFE)) { int e = message(w, say(r, u), "(), used in ", say(r, own), ": UNSAFE", ""); fact(w, (struct fact){file, F_TRUST, e, 0, 0}); }
        else { int s = signature(w, r, t); fact(w, (struct fact){file, F_NEED, id, s, r->fns.v[g].stops}); }
    }
}
/* ---- all files together */
static void reaching(const struct facts_of *w, struct map *all) { for (size_t i = 0; i < w->all.n; i++) if (w->all.v[i].kind == F_TOUCH) map_set(all, w->all.v[i].name, 1); }
static int needs_more(const struct facts_of *w, int file, const struct map *all)
{
    struct map own = {0}; int why = 0, whole = 1;
    for (size_t i = 0; i < w->all.n; i++) {
        struct fact f = w->all.v[i];
        if (f.file != file) continue;
        if (f.kind == F_TOUCH) map_set(&own, f.name, 1);
        if (f.kind == F_LOOSE && all->p.n || f.kind == F_NEED && map_has(all, f.name)) why = 1;
    }
    for (size_t i = 0; i < all->p.n; i++) whole &= map_has(&own, all->p.v[i].k);
    map_free(own);
    return why && !whole;
}
/* What threads run may only name what threads may share: over all files together */
static void races(struct facts_of *w, struct ints *bad)
{
    size_t n = w->all.n;
    for (size_t i = 0; i < n; i++) {
        struct fact job = w->all.v[i];
        if (job.kind != F_WORKER) continue;
        struct map seen = {0}; struct ints todo = {0}, way = {0};
        map_set(&seen, job.name, 1); ints_add(&todo, job.name); ints_add(&way, job.name);
        for (size_t k = 0; k < todo.n; k++) {
            int at = todo.v[k], path = way.v[k], why = 0;
            for (size_t j = 0; j < n; j++) {
                struct fact f = w->all.v[j];
                if (f.name != at) continue;
                if (f.kind == F_RACE && !why) why = f.a;
                if (f.kind == F_CALL && !map_has(&seen, f.a)) { map_set(&seen, f.a, 1); ints_add(&todo, f.a); struct text t = {0}; put(&t, called(w, path)); put(&t, "() -> "); put(&t, called(w, f.a)); int id = name_of(&w->names, &t); free(t.v); ints_add(&way, id); }
            }
            if (why) { struct text t = {0}; put(&t, called(w, job.a)); put(&t, ": threads run "); put(&t, called(w, path)); put(&t, "(), which "); put(&t, called(w, why)); int id = name_of(&w->names, &t); free(t.v); ints_add(bad, id); }
        }
        map_free(seen); free(todo.v); free(way.v);
    }
}
static void say_of(struct facts_of *w, struct ints *bad, int file, int name, const char *why TEXT)
{
    struct text t = {0};
    put(&t, called(w, w->short_names.v[file])); put(&t, ": "); put(&t, called(w, name)); put(&t, why);
    int id = name_of(&w->names, &t);
    free(t.v);
    ints_add(bad, id);
}
/* A struct that two files know has to be the same in both, also when it only gets from one to the other through a third that does not know what is in it */
static void same_tags(struct facts_of *w, const struct map *shared, struct ints *bad)
{
    struct map form = {0}, from = {0}, told = {0};
    for (size_t k = 0; k < w->all.n; k++) {
        struct fact f = w->all.v[k];
        if (f.kind != F_FORM && f.kind != F_GLOBAL && f.kind != F_OUTSIDE || map_get(shared, f.name) != -2) continue;
        for (int i = 0; i < w->tags.v[f.b]; i++) {
            int tag = w->tags.v[f.b + 1 + 2 * i], is = w->tags.v[f.b + 2 + 2 * i];
            if (!map_has(&form, tag)) { map_set(&form, tag, is); map_set(&from, tag, f.file); continue; }
            if (map_get(&from, tag) == f.file || map_has(&told, tag) || agree_words(w, map_get(&form, tag), is)) continue;
            map_set(&told, tag, 1);
            struct text t = {0};
            put(&t, ": struct "); put(&t, called(w, tag)); put(&t, " is another one than in "); put(&t, called(w, w->short_names.v[map_get(&from, tag)]));
            int id = name_of(&w->names, &t); free(t.v);
            t = (struct text){0};
            put(&t, called(w, w->short_names.v[f.file])); put(&t, called(w, id));
            id = name_of(&w->names, &t); free(t.v);
            ints_add(bad, id);
        }
    }
    map_free(form); map_free(from); map_free(told);
}
static void together(struct facts_of *w, size_t files, int linked, struct ints *bad)      /* linked: there are objects or libraries as well */
{
    for (int i = 0; i < (int)files; i++) for (size_t k = 0; k < w->all.n; k++) {
        struct fact f = w->all.v[k];
        if (f.file != i) continue;
        if (f.kind == F_ERROR || f.kind == F_FAILED) ints_add(bad, f.name);
        if (f.kind == F_TRUST) ints_add(&w->trusted, f.name);
        if (f.kind == F_REGROWN && find_fact(w, i, F_BORROW, f.name) >= 0) say_of(w, bad, i, f.name, "() only lends its memory, so a struct cannot keep it");
    }
    struct map has = {0}, made = {0}, forms = {0}, lends = {0}, shared = {0}; size_t n = w->all.n, found = bad->n;
    for (size_t k = 0; k < n; k++) {
        struct fact f = w->all.v[k];
        if (f.kind == F_LIBRARY) say_of(w, bad, f.file, f.name, " is a name of the C library: the library itself and other files would use this one. Give it another name");
        if (f.kind == F_HAS) {
            if (map_has(&has, f.name) && w->all.v[map_get(&has, f.name)].a != f.a) say_of(w, bad, f.file, f.name, "() is made in another file too, with other notes");
            else if (!map_has(&has, f.name)) map_set(&has, f.name, (int)k);
        }
        if (f.kind == F_FORM || f.kind == F_GLOBAL || f.kind == F_OUTSIDE) { int one = map_get(&shared, f.name); if (!map_has(&shared, f.name)) map_set(&shared, f.name, f.file); else if (one != f.file) map_set(&shared, f.name, -2); }      /* -2: more than one file knows it */
        if (f.kind == F_BORROW) map_set(&lends, f.name, 1);
        if (f.kind == F_FORM && !map_has(&forms, f.name) && find_fact(w, f.file, F_HAS, f.name) >= 0) map_set(&forms, f.name, (int)k);
        if (f.kind == F_GLOBAL) {
            if (map_has(&made, f.name)) { if (!same_forms(w, w->all.v[map_get(&made, f.name)], f)) say_of(w, bad, f.file, f.name, " is declared in another way than in another file"); }
            else map_set(&made, f.name, (int)k);
        }
    }
    for (size_t k = 0; k < n; k++) {
        struct fact f = w->all.v[k];
        if (f.kind == F_VOID && map_has(&lends, f.name)) say_of(w, bad, f.file, f.name, "() lends memory as void *: give it a type");
        if (f.kind == F_NEED) {
            if (!map_has(&has, f.name)) say_of(w, bad, f.file, f.name, "() has no source here: give its file too, or write UNSAFE after its declaration to trust it");
            else if (w->all.v[map_get(&has, f.name)].a != f.a) say_of(w, bad, f.file, f.name, "() is declared with other notes than where it is made");
            else if (f.b && !w->all.v[map_get(&has, f.name)].b) say_of(w, bad, f.file, f.name, "() is _Noreturn here, but not where it is made");
            int own = find_fact(w, f.file, F_FORM, f.name);
            if (map_has(&forms, f.name) && own >= 0 && !same_forms(w, w->all.v[map_get(&forms, f.name)], w->all.v[own])) say_of(w, bad, f.file, f.name, "() has a struct in it that is another one where it is made");
        }
        if (f.kind != F_OUTSIDE) continue;
        if (map_has(&made, f.name)) { if (!same_forms(w, w->all.v[map_get(&made, f.name)], f)) say_of(w, bad, f.file, f.name, " is declared in another way than where it is made"); }
        else if (linked) { struct text t = {0}; put(&t, called(w, f.name)); put(&t, ", a global used in "); put(&t, called(w, w->short_names.v[f.file])); put(&t, ": made elsewhere"); int e = name_of(&w->names, &t); free(t.v); ints_add(&w->trusted, e); w->elsewhere++; }
        else say_of(w, bad, f.file, f.name, " is not made in any file given");
    }
    if (bad->n == found) same_tags(w, &shared, bad);
    races(w, bad);
    map_free(shared); map_free(has); map_free(made); map_free(forms); map_free(lends);
}

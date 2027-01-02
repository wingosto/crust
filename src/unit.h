/* A whole file: which functions are looked at, what is wrong with them, and the C that comes out. */
static void sort_words(const struct reader *r, struct ints *l)      /* in the order of the alphabet */
{
    for (size_t i = 1; i < l->n; i++) for (size_t j = i; j && strcmp(say(r, l->v[j]), say(r, l->v[j - 1])) < 0; j--) { int x = l->v[j]; l->v[j] = l->v[j - 1]; l->v[j - 1] = x; }
}
/* A struct with itself in it is no C, and nothing here would ever get to its end. in: 1 while its members are looked at, 2 after that */
static void endless_in(struct reader *r, int tag, struct map *in);
static void endless_(struct reader *r, int tag, struct map *in)
{
    int s = shape_of(r, tag);
    map_set(in, tag, 1);
    if (s >= 0) {
        struct members m = r->shapes.v[s];
        for (int i = 0; i < m.n && !r->bad; i += 2) {
            int t = real(r, r->kids.v[m.at + i + 1]);
            while (ty(r, t).k == Y_ARR) t = real(r, ty(r, t).to);
            struct type y = ty(r, t);
            if (y.k == Y_STRUCT || y.k == Y_UNION) endless_in(r, y.text, in);
        }
    }
    map_set(in, tag, 2);
}
static void endless_in(struct reader *r, int tag, struct map *in)
{
    int was = map_get(in, tag);
    if (was == 2 || r->bad) return;
    if (was == 1) { r->msg.n = 0; put(&r->msg, word(&r->names, tag)); put(&r->msg, " has itself in it"); stop(r); return; }
    if (deeper(r)) endless_(r, tag, in);
    r->deep--;
}
static void endless(struct reader *r)
{
    struct map in = {0};
    for (size_t i = 0; i < r->structs.p.n && !r->bad; i++) if (r->structs.p.v[i].k >= 0) endless_in(r, r->structs.p.v[i].k, &in);
    map_free(in);
}
static int fn_at(const struct reader *r, int name) { return map_get(&r->fn, name); }
struct place { int start, end, code; };      /* a function in the text, and what comes there */
LIST(places, struct place)
static void place_add(struct places *l, struct place p)      /* sorted by where they start */
{
    places_add(l, p);
    for (size_t j = l->n - 1; j && l->v[j].start < l->v[j - 1].start; j--) { struct place x = l->v[j]; l->v[j] = l->v[j - 1]; l->v[j - 1] = x; }
}
/* Where checked code, or a type or global that it sees, uses a vector type: how large that is, is not known here. done: 0 for what was not checked */
static void vectors(struct reader *r, const struct map *done, struct ints *errors)
{
    struct places out = {0}; size_t at = 0; int def = 0, found = 0;
    if (map_has(&r->vec, W_NONE)) { int e = intern(r, "vector_size outside a typedef"); ints_add(errors, e); found = 1; }
    for (size_t i = 0; i < r->fn.p.n; i++) {
        struct fn f = r->fns.v[r->fn.p.v[i].v];
        if (f.body && !map_has(done, f.name)) place_add(&out, (struct place){f.start, f.end, 0});
    }
    for (size_t j = 0; j < r->t.n && found < 3; j++) {
        struct tok k = r->t.v[j]; int own = 0;
        while (at < out.n && out.v[at].end <= k.at) at++;
        if (k.v == W_TYPEDEF || k.v == W_SEMI) def = k.v == W_TYPEDEF;
        if (k.k != T_ID || k.sys || !map_has(&r->vec, k.v) || at < out.n && out.v[at].start <= k.at) continue;
        if (def) for (size_t q = j; q < r->t.n && q < j + 8; q++) if (strstr(say(r, r->t.v[q].v), "vector_size")) own = 1;
        if (own) continue;
        at_line(r, k.file, k.line); put(&r->msg, word(&r->names, k.v)); put(&r->msg, " is a vector type");
        int e = name_of(&r->names, &r->msg); ints_add(errors, e); found++;
    }
    free(out.v);
}
static void note_error(struct reader *r, struct ints *errors, int why, const char *where TEXT, int fn)
{
    static const char hidden[] = ".an entry of the list";      /* p.<entry> is p */
    struct text w = {0};
    put(&w, word(&r->names, why));
    r->msg.n = 0;
    for (size_t i = 0; i < w.n;) { if (stands(w.v, w.n, i, hidden)) i += sizeof hidden - 1; else { text_add(&r->msg, w.v[i]); i++; } }
    free(w.v);
    put(&r->msg, "  ["); put(&r->msg, where); put(&r->msg, word(&r->names, fn)); put(&r->msg, "]");
    int e = name_of(&r->names, &r->msg); ints_add(errors, e);
}
static int one_function(struct reader *r, int f)      /* the function number f as it is written out; 0 and r->bad: it was refused */
{
    r->i = r->fns.v[f].brace; scope_clear(r);
    body_code(r, f);
    if (r->bad) return 0;
    return checked(r, f);
}
static int after_mutex(struct reader *r)      /* where the mutex is defined: what lock() and the others do comes right after it. 0: nowhere */
{
    int tag = intern(r, "mutex_"), name = intern(r, "mutex");
    for (size_t i = 0; i + 6 < r->t.n; i++) {
        if (r->t.v[i].v != W_TYPEDEF || r->t.v[i + 1].v != W_STRUCT || r->t.v[i + 2].v != tag || r->t.v[i + 3].v != W_LCUR) continue;
        size_t j = i;
        while (j < r->t.n && r->t.v[j].v != W_RCUR) j++;
        if (j + 2 < r->t.n && r->t.v[j + 1].v == name && r->t.v[j + 2].v == W_SEMI) return r->t.v[j + 2].end;
    }
    return 0;
}
static void put_head(struct text *t)
{
    put(t,
    "#define __count__(...)\n"
    "#define __owned__\n"
    "#define __opt__\n"
    "#define restrict\n"
    "#define __below__(...)\n"
    "#define __guarded__(...)\n"
    "#define __with__(...)\n"
    "#define __gives__(...)\n"
    "#define __atmost__(...)\n"
    "#define __fixed__\n"
    "#define __from__(...)\n"
    "#define __when__(...)\n"
    "#define __ends__\n"
    "#define __stays__\n"
    "#define __unsafe__\n"
    "#define __text__\n"
    "#define __into__(...)\n"
    "#ifdef __APPLE__\n"
    "#define __crust_stdin__() __stdinp\n"
    "#define __crust_stdout__() __stdoutp\n"
    "#define __crust_stderr__() __stderrp\n"
    "#else\n"
    "#define __crust_stdin__() stdin\n"
    "#define __crust_stdout__() stdout\n"
    "#define __crust_stderr__() stderr\n"
    "#endif\n"
    "#define ASSUME_(c) ({ if (!(c)) __builtin_unreachable(); (void)0; })\n"
    "#define PASTE_(a, k) a##k\n"
    "#ifdef CRUST\n"
    "#define FAIL_(k) PASTE_(fail_, k)()\n"
    "#elif defined PROVE\n"
    "#define FAIL_(k) ({ extern __attribute__((noreturn, cold, error(\"unproved\"))) void PASTE_(fail_, k)(void); PASTE_(fail_, k)(); })\n"
    "#elif defined COUNT_CHECKS\n"
    "#define FAIL_(k) ({ extern __attribute__((noreturn, cold)) void fail_(int); fail_(k); })\n"
    "#else\n"
    "#define FAIL_(k) __builtin_trap()\n"
    "#endif\n"
    "#define SIZE_(...) (sizeof(__VA_ARGS__) ? sizeof(__VA_ARGS__) : 1)\n"      /* to divide by: int [3][0] has rows of 0 bytes */
    "#define CK_(i, n, k) ({ unsigned long long i_ = (unsigned long long)(i); if (__builtin_expect(i_ >= (n), 0)) FAIL_(k); i_; })\n"
    "#define CE_(i, n, k) ({ unsigned long long i_ = (unsigned long long)(i); if (__builtin_expect(i_ > (n), 0)) FAIL_(k); i_; })\n"
    "__attribute__((noinline, cold, pure, unused)) static int crust_zero_(const char *s, __SIZE_TYPE__ n) { return __builtin_memchr(s, 0, n) != 0; }\n"
    "#define ZERO_(p, n) ({ const char *z_ = (p); __SIZE_TYPE__ m_ = (n); m_ && !z_[m_ - 1] || crust_zero_(z_, m_); })\n"      /* a zero in there: the last one mostly is */
    "#define STR_(p, n, k) ({ const char *s_ = (const char *)(p); if (__builtin_expect(!s_ || !ZERO_(s_, (n)), 0)) FAIL_(k); s_; })\n"
    "#define TXT_(p, k) ({ const char *s_ = (const char *)(p); if (__builtin_expect(!s_, 0)) FAIL_(k); s_; })\n"
    "#define REALLOC_(p, o, n) ({ __SIZE_TYPE__ o_ = (o), n_ = (n); char *r_ = realloc((p), n_); if (r_ && n_ > o_) __builtin_memset(r_ + o_, 0, n_ - o_); (void *)r_; })\n"
    "#define BARE_(p, n) ({ void *const *z_ = (void *const *)(const void *)(p); __SIZE_TYPE__ m_ = (n); while (m_ && !z_[m_ - 1]) m_--; !m_; })\n"      /* all of them are NULL */
    "#define NEED_(c, k) ({ if (__builtin_expect(!(c), 0)) FAIL_(k); (void)0; })\n");
}
static void join_up(struct reader *r, const struct places *l, const struct text *run, struct text *out)
{
    size_t at = 0; int cut = map_has(&r->structs, W_MUTEX) ? after_mutex(r) : 0;
    put_head(out);
    for (size_t i = 0; i <= l->n; i++) {
        size_t start = i < l->n ? (size_t)l->v[i].start : r->text.n;
        while (at < start) {
            text_add(out, r->text.v[at]); at++;
            if (cut && at == (size_t)cut) { text_add(out, '\n'); for (size_t j = 0; j < run->n; j++) text_add(out, run->v[j]); }
        }
        if (i < l->n) { put(out, say(r, l->v[i].code)); at = (size_t)l->v[i].end; }
    }
    for (size_t i = 0; i < r->w.starts.n; i++) {
        put(out, "\n__attribute__((constructor)) static void crust_start_"); put_int(out, (long long)i); put(out, "(void) { "); put(out, say(r, r->w.starts.v[i])); put(out, " }");
    }
}
enum { REFUSED, WRITTEN, AGAIN };
/* The file that r has read. WRITTEN: out has the C. REFUSED: errors says why.
 * AGAIN: functions in r->o.loose may reach a global that owns memory after all, through a pointer to a function. Read it anew, with those in r->o.touch. */
static int convert(struct reader *r, const struct text *run, struct text *out, struct ints *errors)
{
    if (r->bad) { int why = r->why; ints_add(errors, why); return REFUSED; }
    endless(r);
    if (r->bad) { int why = r->why; ints_add(errors, why); return REFUSED; }
    if (r->entries.p.n) entry_globals(r);
    for (size_t i = 0; i < r->hasinit.p.n; i++) {      /* other files may use it, and see nothing of how it starts */
        int g = r->hasinit.p.v[i].k;
        if (g < 0 || !map_has(&r->inside, g) || !holds(r, map_get(&r->globals, g), H_RAW)) continue;
        r->i = map_get(&r->starts_at, g); r->w.whose = g; r->w.file = r->t.v[r->i].file; r->w.line = r->t.v[r->i].line;
        if (!tabled(r, g) || r->bad) { note_error(r, errors, r->why, "", g); r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; }
        r->w.whose = 0;
    }
    comparisons(r);
    struct map near = {0}, done = {0}; struct ints todo = {0}, new = {0}; struct places l = {0}; int again = 0;
    touching(r);
    for (size_t i = 0; i < r->mine.p.n; i++) { int f = short_of(r, r->mine.p.v[i].k); map_set(&near, f, (int)i); }      /* 0: the file itself, the others are headers */
    for (size_t i = 0; i < r->fn.p.n; i++) {
        struct fn f = r->fns.v[r->fn.p.v[i].v];
        if (f.body && map_has(&near, f.file) && (!map_get(&near, f.file) || !r->t.v[f.tok].sys)) { ints_add(&todo, f.name); map_set(&r->seen, f.name, 1); if (noted(r, f.t, W_K_UNSAFE)) ints_add(&r->trusted, f.name); }
    }
    for (size_t i = 0; i + 1 < r->skipped.n; i += 2) if (map_has(&near, r->skipped.v[i])) note_error(r, errors, r->skipped.v[i + 1], "not read", W_NONE);
    for (size_t i = 0; i < r->odd.n; i++) ints_add(errors, r->odd.v[i]);
    for (size_t k = 0; k < todo.n; k++) {
        int name = todo.v[k], f = fn_at(r, name); struct fn x = r->fns.v[f];
        if (noted(r, x.t, W_K_UNSAFE)) continue;
        int c = one_function(r, f);
        if (r->bad) { note_error(r, errors, r->why, "", name); r->bad = 0; r->dead = 0; r->deep = 0; r->tmp.n = 0; }
        else place_add(&l, (struct place){x.start, x.end, c});
        map_set(&done, name, 1);
        new.n = 0;
        for (size_t i = 0; i < r->used.p.n; i++) {
            int u = r->used.p.v[i].k, g = u < 0 ? -1 : fn_at(r, u);
            if (g >= 0 && r->fns.v[g].body && !map_has(&r->seen, u)) { map_set(&r->seen, u, 1); ints_add(&new, u); }
        }
        sort_words(r, &new);
        for (size_t i = 0; i < new.n; i++) ints_add(&todo, new.v[i]);
    }
    if (r->o.touch.p.n) for (size_t i = 0; i < r->o.loose.p.n; i++) again |= !map_has(&r->o.touch, r->o.loose.p.v[i].k);
    if (!again) {
        size_t from = errors->n; int file = r->mine.p.n ? short_of(r, r->mine.p.v[0].k) : W_NONE;
        shape(r, errors);
        for (size_t i = from; i < errors->n; i++) { int e = line_of(r, "", file, ": ", errors->v[i], ""); errors->v[i] = e; }
        if (r->vec.p.n) vectors(r, &done, errors);
        if (!errors->n) join_up(r, &l, run, out);
    }
    map_free(near); map_free(done); free(todo.v); free(new.v); free(l.v);
    return again ? AGAIN : errors->n ? REFUSED : WRITTEN;
}

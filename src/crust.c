/* crust: safe C. Compiles C with notes. Ownership and borrowing are proved or refused; an index, a null pointer or a length that
 * GCC cannot prove is checked when the program runs, and stops it with a message, as Rust does. */
#include "read.h"
#include "parse.h"
#include "types.h"
#include "owners.h"
#include "special.h"
#include "write.h"
#include "threads.h"
#include "unit.h"
#include "parallel.h"
#include "facts.h"
#include "suggest.h"
#include <time.h>

static const char USAGE[] =
    "crust: safe C. Memory errors are refused, or stop the program with a message.\n\n"
    "    crust a.c b.c -o program [gcc flags]      build\n"
    "    crust a.c -c -o a.o                       one file of a program that is built in another way\n"
    "    crust a.c --check                         only say what is wrong and which checks stay\n"
    "    crust a.c --emit -o safe.c                the C with its checks, as GCC gets it\n"
    "    crust a.c --notes -o b.c                  a copy with the notes that crust guesses, to go on from\n"
    "    crust a.c b.c --notes -o folder           the same for several files and their headers\n";
/* max-inline: the checks make a function look bigger than it is, and -O2 would leave small ones out of line; 30 is what -O3 has */
/* ivopts: GCC 16.1 can delete a bounds check there, see prover/gcc_ivopts_bug.c. vrp: it takes (size_t)(5 - j) in a loop for always 5, when j is unsigned: attack_loops.py finds that. Only -fdisable-tree-vrp1 and -vrp2 is faster but not enough: with the first run on, -O3 deletes the check of a[j] in  for (unsigned j = 0; j < n + s; j++)  */
static const char *const SAFE[] = {"-fwrapv", "-fno-strict-aliasing", "-ftrivial-auto-var-init=zero", "-fno-delete-null-pointer-checks", "-fno-aggressive-loop-optimizations", "-fno-ivopts", "-fno-tree-vrp", "--param=max-inline-insns-auto=30", "-fsanitize=float-cast-overflow,bool", "-fsanitize-trap=float-cast-overflow,bool",
#ifndef _WIN32
    "-fstack-clash-protection",
#endif
};
/* GCC 13 and older only warn about the first four, and so do newer ones with -std=gnu89 or -Wno-...: a function that is not declared would return an int, also when it is a pointer */
static const char *const STRICT[] = {"-Werror=implicit-function-declaration", "-Werror=implicit-int", "-Werror=int-conversion", "-Werror=incompatible-pointer-types",
    "-Werror=format", "-Wno-format-truncation", "-Wno-format-overflow", "-Wno-format-zero-length", "-Wno-format-extra-args", "-fmax-errors=0"};
static const char *const PLAIN[] = {"-U_FORTIFY_SOURCE", "-D_FORTIFY_SOURCE=0", "-D__NO_CTYPE"};      /* the functions themselves, not what headers make of them */
#define COUNT_OF(a) (sizeof(a) / sizeof((a)[0]))

/* ---- which flags are allowed: the others could take promises away */
static int has_start(const char *s TEXT, const char *w TEXT) { return !strncmp(s, w, strlen(w)); }
static int ends(const char *s TEXT, const char *w TEXT) { size_t n = strlen(s), m = strlen(w); return n >= m && !strcmp(&s[n - m], w); }
static int only(const char *s TEXT, size_t from, const char *more TEXT)      /* letters, digits, _ and those in more */
{
    size_t n = strlen(s);
    for (size_t i = from; i < n; i++) if (!is_word(s[i]) && !strchr(more, s[i])) return 0;
    return 1;
}
static int followed(const char *s TEXT, const char *w TEXT, const char *more TEXT) { size_t n = strlen(w); return has_start(s, w) && only(s, n, more); }
static int flag_ok(const char *s TEXT)
{
    static const char *const same[] = {"-O0", "-O1", "-O2", "-O3", "-Os", "-Oz", "-w", "-pedantic", "-pipe", "-s", "-static", "-flto", "-fno-lto", "-funroll-loops", "-fno-tree-vectorize", "-fomit-frame-pointer", "-fno-omit-frame-pointer", "-fPIC", "-fPIE"};
    for (size_t i = 0; i < COUNT_OF(same); i++) if (!strcmp(s, same[i])) return 1;
    size_t n = strlen(s);
    if (n > 2 && (has_start(s, "-I") || has_start(s, "-D") || has_start(s, "-U"))) return !strchr(s, '\n');
    if (has_start(s, "-std=gnu") || has_start(s, "-std=c")) return n > 8 && only(s, 5, "") || n > 6 && s[5] == 'c' && only(s, 5, "");
    if (has_start(s, "-Wl,") || has_start(s, "-Wa,") || has_start(s, "-Wp,")) return 0;
    if (followed(s, "-W", "=+-") || followed(s, "-g", "")) return 1;
    if (n > 7 && followed(s, "-march=", ".+-") || n > 7 && followed(s, "-mtune=", ".+-") || n > 6 && followed(s, "-mcpu=", ".+-")) return 1;
    if (followed(s, "-msse", ".") || followed(s, "-mavx", ".") || followed(s, "-mbmi", ".") || followed(s, "-mpopcnt", ".") || followed(s, "-mfma", ".") || followed(s, "-mlzcnt", ".")) return 1;
    if (n > 6 && followed(s, "-flto=", "") || followed(s, "-fstack-protector", "-")) return 1;
    if (!has_start(s, "-fcf-protection") && !has_start(s, "-fprofile-use") && !has_start(s, "-fprofile-generate")) return 0;
    for (size_t i = 0; i < n; i++) if (is_space(s[i])) return 0;
    return 1;
}

/* ---- running GCC. What it gets is written into a file, so nothing in a name can mean something to a shell */
struct job { struct text cmd; int status; };
LIST(jobs, struct job)
static int go(const char *s TEXT) UNSAFE { return system(s); }      /* trusted: system() may run in several threads at once */
static void run_job(struct job *j) { if (j->cmd.v && j->cmd.n) j->status = go(j->cmd.v); }
static void run_all(struct jobs *l) { if (l->v) parallel(run_job, l->v, l->n); }
static void jobs_free(struct jobs l) { for (size_t i = 0; i < l.n; i++) { struct text t = TAKE(l.v[i].cmd); free(t.v); } free(l.v); }
static void shell_word(struct text *t, const char *s TEXT)
{
    size_t n = strlen(s);
#ifdef _WIN32
    text_add(t, '"');
    for (size_t i = 0; i < n; i++) text_add(t, s[i] == '/' ? '\\' : s[i]);
    text_add(t, '"');
#else
    text_add(t, '\'');
    for (size_t i = 0; i < n; i++) if (s[i] == '\'') put(t, "'\\''"); else text_add(t, s[i]);
    text_add(t, '\'');
#endif
}
static void one_arg(struct text *t, const char *s TEXT)      /* as GCC reads it from a file */
{
    size_t n = strlen(s);
    text_add(t, '"');
    for (size_t i = 0; i < n; i++) { if (s[i] == '"' || s[i] == '\\') text_add(t, '\\'); text_add(t, s[i]); }
    put(t, "\"\n");
}
static int write_file(const char *path TEXT, const struct text *t)
{
    FILE *f = fopen(path, "wb");
    if (!f) return 0;
    int ok = t->n == 0 || fwrite(t->v, 1, t->n, f) == t->n;
    return !fclose(f) && ok;
}
static int is_there(const char *path TEXT) { FILE *f = fopen(path, "rb"); if (!f) return 0; fclose(f); return 1; }

struct driver {
    struct facts_of w;                /* what is known of all files, and the words */
    struct ints files, flags, link;   /* words. A flag that belongs to the one before it, as after -I, has 1 in `second` */
    struct ints second;
    int dir, include, out, check, emit, given, notes;      /* words, 0: none. given: a file that is preprocessed already: GCC is not needed */
    struct text safe;                 /* what --emit writes */
};
static int temp_path(struct driver *d, int i, const char *end TEXT)
{
    struct text t = {0};
    put(&t, word(&d->w.names, d->dir)); put(&t, "/"); put_int(&t, i); put(&t, end);
    int id = name_of(&d->w.names, &t);
    free(t.v);
    return id;
}
static const char *str(const struct driver *d, int id) FROM(d) TEXT { return word(&d->w.names, id); }
static void read_text(struct driver *d, int path, struct text *out)      /* \r\n is a \n, nothing if it is not there */
{
    struct text x = {0};
    read_file(&x, str(d, path));
    for (size_t i = 0; i < x.n; i++) if (x.v[i] != '\r' || i + 1 == x.n || x.v[i + 1] != '\n') text_add(out, x.v[i]);
    free(x.v);
}
/* A program with the arguments in `args`; what it says goes into <i><name>.out and .err. It comes after what is in cmd already */
static void command(struct driver *d, struct text *cmd, const char *program TEXT, const struct text *args, int i, const char *name TEXT)
{
    struct text t = {0};
    put(&t, name); put(&t, ".args"); text_add(&t, 0);
    int file = temp_path(d, i, t.v);
    t.n = 0; put(&t, name); put(&t, ".out"); text_add(&t, 0);
    int out = temp_path(d, i, t.v);
    t.n = 0; put(&t, name); put(&t, ".err"); text_add(&t, 0);
    int err = temp_path(d, i, t.v);
    if (!write_file(str(d, file), args)) { fputs("crust: cannot write temporary files\n", stderr); exit(3); }
    if (cmd->n) { cmd->n--; put(cmd, " && "); }
#ifndef _WIN32
    put(cmd, "LC_ALL=C ");
#endif
    t.n = 0; put(&t, "@"); put(&t, str(d, file)); text_add(&t, 0);
    put(cmd, program); put(cmd, " "); shell_word(cmd, t.v);
    put(cmd, " > "); shell_word(cmd, str(d, out)); put(cmd, " 2> "); shell_word(cmd, str(d, err));
    text_add(cmd, 0);
    free(t.v);
}
/* preprocess: with -D, -U. warn: with -W, -w */
static void put_flags(const struct driver *d, struct text *t, int preprocess, int warn)
{
    int skip = 0;
    for (size_t i = 0; i < d->flags.n; i++) {
        const char *s = str(d, d->flags.v[i]);
        if (!d->second.v[i]) skip = !preprocess && (has_start(s, "-D") || has_start(s, "-U")) || !warn && (has_start(s, "-W") || has_start(s, "-w"));
        if (!skip) one_arg(t, s);
    }
}
#define PUT_TABLE(t, v) for (size_t i_table = 0; i_table < COUNT_OF(v); i_table++) one_arg(t, v[i_table])
static void put_out(struct driver *d, struct text *t, int i, const char *end TEXT) { int p = temp_path(d, i, end); put(t, "-o\n"); one_arg(t, str(d, p)); }
static int push_job(struct jobs *l, struct text cmd) { struct job j = {cmd, 0}; return jobs_add(l, j); }

/* The end of what the compiler said */
static int complaint(struct driver *d, int i, const char *end TEXT, const char *head TEXT, size_t most)
{
    struct text t = {0}, x = {0}; int p = temp_path(d, i, end);
    read_text(d, p, &x);
    put(&t, head);
    for (size_t j = x.n > most ? x.n - most : 0; j < x.n; j++) if (x.v[j]) text_add(&t, x.v[j]);
    while (t.n && is_space(t.v[t.n - 1])) t.n--;
    int id = name_of(&d->w.names, &t);
    free(t.v); free(x.v);
    return id;
}

/* ---- one file */
static void look_over(struct driver *d, struct jobs *l, int i)      /* what GCC makes of it: the preprocessed text, and the names of all its functions */
{
    struct text a = {0}, cmd = {0}, cmd2 = {0}; int path = d->files.v[i];
    if (ends(str(d, path), ".i")) return;
    put(&a, "-E\n-DCRUST_NOTES\n"); PUT_TABLE(&a, PLAIN); put_flags(d, &a, 1, 1);
    struct text own = {0};            /* headers that only crust sees, after the user's folders and before the system's */
    put(&own, str(d, d->include)); put(&own, "/crust"); text_add(&own, 0);
    put(&a, "-I\n"); one_arg(&a, own.v);
    free(own.v);
    one_arg(&a, str(d, path)); put_out(d, &a, i, ".i");
    command(d, &cmd, "gcc", &a, i, "_e");
    push_job(l, cmd);
    a.n = 0;
    put(&a, "-c\n-w\n"); PUT_TABLE(&a, PLAIN); put_flags(d, &a, 1, 1); put(&a, "-O0\n"); one_arg(&a, str(d, path)); put_out(d, &a, i, "_0.o");
    command(d, &cmd2, "gcc", &a, i, "_0");
    a.n = 0;
    int o = temp_path(d, i, "_0.o");
    one_arg(&a, str(d, o));
    command(d, &cmd2, "nm", &a, i, "_nm");
    push_job(l, cmd2);
    free(a.v);
}
struct reason { const char *key TEXT, *why TEXT; };
static int why_text(struct reader *r, int key, struct text *t)
{
    static const struct reason all[] = {
        {"par", "two jobs lead to the same memory, and one of them can write it"}, {"call", "a call through a null function pointer"}, {"over", "text written over itself"}, {"fits", "the text does not fit"}, {"at", "index out of bounds, or a null pointer"}, {"amp", "pointer past the end"}, {"add", "pointer past the end"},
        {"whole", "null pointer"}, {"when", "WHEN does not hold"}, {"div", "division by zero, or a shift too far"}, {"post", "more than ATMOST"}, {"setmax", "more than ATMOST"}, {"fitmax", "more than ATMOST"}, {"fit", "fewer elements than COUNT says, or a null pointer"},
        {"arg", "fewer elements than the function needs, or a null pointer"}, {"with", "WITH does not hold"}, {"size", "an array that is too big, or whose size is below zero"}, {"rows", "rows that are not as long as COUNT says"}, {"rowlen", "longer rows than there are: change their length while all rows are NULL"}, {"value", "a number that this function does not allow"}, {"below", "BELOW does not hold"}, {"gives", "GIVES does not hold"}, {"retlen", "returns fewer elements than COUNT says, or null"}, {"str", "text without a zero at its end"}};
    for (size_t i = 0; i < COUNT_OF(all); i++) if (!strcmp(all[i].key, say(r, key))) { put(t, all[i].why); return 1; }
    put(t, "the end of a function that never returns");
    return 0;
}
static void put_quoted_text(struct text *t, const char *s TEXT) { size_t n = strlen(s); for (size_t i = 0; i < n; i++) { if (s[i] == '"' || s[i] == '\\') text_add(t, '\\'); text_add(t, s[i]); } }
static void forget_text(struct driver *d) { d->safe.n = 0; }
static void sources(struct driver *d, int i, struct reader *r, const struct text *code)      /* the C for GCC, twice: one where a check that stays is an error, to list them, and the one that is built */
{
    static const char stop[] = "#define CRUST\ntypedef __SIZE_TYPE__ size_t;\nvoid *calloc(__SIZE_TYPE__, __SIZE_TYPE__);\n#define CRUST_TEXT2_(x) #x\n#define CRUST_TEXT_(x) CRUST_TEXT2_(x)\n"
        "extern int crust_flush_(void *) __asm__(CRUST_TEXT_(__USER_LABEL_PREFIX__) \"fflush\"); extern int crust_write_(int, const void *, __SIZE_TYPE__) __asm__(CRUST_TEXT_(__USER_LABEL_PREFIX__) \"write\");\n"
        "__attribute__((noreturn, cold, noinline, unused)) static void crust_stop(const char *m) { crust_flush_((void *)0); crust_write_(2, \"stopped: \", 9); crust_write_(2, m, __builtin_strlen(m)); crust_write_(2, \"\\n\", 1); __builtin_abort(); }\n";
    struct text a = {0}, b = {0}, m = {0};
    forget_text(d);
    put(&a, stop); put(&b, stop);
    for (size_t k = 0; k < r->w.log.n; k++) {
        struct check c = r->w.log.v[k]; long long nr = (long long)k + 1;
        m.n = 0;
        put(&m, say(r, c.file)); put(&m, ":"); put_int(&m, c.line); put(&m, ": "); why_text(r, c.key, &m); put(&m, " ["); put(&m, say(r, c.fn)); put(&m, "]");
        int id = name_of(&d->w.names, &m);
        fact(&d->w, (struct fact){i, F_CHECK, id, 0, 0});
        put(&a, "#define fail_"); put_int(&a, nr); put(&a, "() ({ extern __attribute__((noreturn, cold, error(\"unproved\"))) void left_"); put_int(&a, nr); put(&a, "(void); left_"); put_int(&a, nr); put(&a, "(); })\n");
        put(&b, "#define fail_"); put_int(&b, nr); put(&b, "() crust_stop(\""); put_quoted_text(&b, str(d, id)); put(&b, "\")\n");
    }
    for (size_t j = 0; j < code->n; j++) { text_add(&a, code->v[j]); text_add(&b, code->v[j]); }
    int p = temp_path(d, i, "_list.c"), q = temp_path(d, i, "_run.c");
    if (d->emit) { for (size_t j = 0; j < b.n; j++) text_add(&d->safe, b.v[j]); }
    else if (!write_file(str(d, p), &a) || !write_file(str(d, q), &b)) { fputs("crust: cannot write temporary files\n", stderr); exit(3); }
    free(a.v); free(b.v); free(m.v);
}
static int ours(const struct text *run, const char *s COUNT(n), size_t n)      /* a function of include/parallel_run.h */
{
    if (n < 5 || memcmp(s, "par_", 4)) return 0;
    for (size_t i = 1; i + n < run->n; i++) if (run->v[i] == 'p' && !is_word(run->v[i + n]) && !is_word(run->v[i - 1]) && !memcmp(&run->v[i], s, n)) return 1;
    return 0;
}
#ifdef __APPLE__
static int label(const char *s COUNT(n), size_t n)      /* ltmp0, ltmp1...: the assembler's own. A function has a _ in front here */
{
    if (n < 5 || s[0] != 'l' || s[1] != 't' || s[2] != 'm' || s[3] != 'p') return 0;
    for (size_t i = 4; i < n; i++) if (s[i] < '0' || s[i] > '9') return 0;
    return 1;
}
#endif
static void compiled(struct driver *d, int i, struct reader *r, const struct text *run)      /* GCC's own list of functions: none may be missing here */
{
    struct text x = {0}; int p = temp_path(d, i, "_nm.out"), locks = map_has(&r->structs, W_MUTEX);
    read_text(d, p, &x);
    for (size_t at = 0; at < x.n;) {
        size_t end = at;
        while (end < x.n && x.v[end] != '\n') end++;
        size_t k = at;
        while (k < end && is_word(x.v[k])) k++;
        if (k > at && k + 3 < end && x.v[k] == ' ' && (x.v[k + 1] == 't' || x.v[k + 1] == 'T') && x.v[k + 2] == ' ') {
            size_t from = k + 3;
#ifdef __APPLE__
            if (x.v[k + 1] == 't' && label(&x.v[from], end - from)) { at = end + 1; continue; }
            if (x.v[from] == '_') from++;
#endif
            size_t j = from;
            while (j < end && is_word(x.v[j])) j++;
            if (from < end && j == end && is_letter(x.v[from]) && !(locks && ours(run, &x.v[from], end - from))) {
                int id = name(&r->names, &x.v[from], end - from);
                if (!map_has(&r->seen, id)) { int e = message(&d->w, "", say(r, id), "() is compiled but was never looked at", "", ""); fact(&d->w, (struct fact){i, F_ERROR, e, 0, 0}); }
            }
        }
        at = end + 1;
    }
    free(x.v);
}
static void read_one(struct driver *d, int i, const struct map *more, const struct text *run)      /* more: functions of other files that can reach the globals that own memory */
{
    struct text x = {0}; struct ints extra = {0}; int path = d->files.v[i], how = AGAIN, given = ends(str(d, path), ".i"), at = given ? path : temp_path(d, i, ".i");
    forget(&d->w, i);
    read_text(d, at, &x);
    for (size_t k = 0; k < more->p.n; k++) ints_add(&extra, more->p.v[k].k);
    while (how == AGAIN) {
        struct reader r = {0}; struct text out = {0}; struct ints errors = {0};
        begin(&r);
        for (size_t k = 0; k < extra.n; k++) { int w = intern(&r, str(d, extra.v[k])); map_set(&r.o.touch, w, 1); }
        put_n(&r.text, x.v, x.n);
        split(&r, &x); promises(&r); top(&r);
        int none = r.bad;             /* nothing of it could be read */
        how = convert(&r, run, &out, &errors);
        if (how == AGAIN) {
            for (size_t k = 0; k < r.o.touch.p.n; k++) if (r.o.touch.p.v[k].k >= 0) { int w = name_text(&d->w.names, say(&r, r.o.touch.p.v[k].k)); ints_add(&extra, w); }
            for (size_t k = 0; k < r.o.loose.p.n; k++) if (r.o.loose.p.v[k].k >= 0) { int w = name_text(&d->w.names, say(&r, r.o.loose.p.v[k].k)); ints_add(&extra, w); }
        } else {
            int file = short_path(&d->w, path);
            for (size_t k = 0; k < errors.n; k++) { int w = name_text(&d->w.names, say(&r, errors.v[k])); fact(&d->w, (struct fact){i, none ? F_FAILED : F_ERROR, w, 0, 0}); }
            if (!given && !none) compiled(d, i, &r, run);
            gather(&d->w, i, file, &r, how == WRITTEN);
            if (how == WRITTEN) sources(d, i, &r, &out);
        }
        free(out.v); free(errors.v); owners_clear(&r); reader_free(r);
    }
    free(x.v); free(extra.v);
}
static void read_files(struct driver *d, const struct text *run)
{
    struct jobs l = {0}; int n = (int)d->files.n; struct map none = {0};
    for (int i = 0; i < n; i++) look_over(d, &l, i);
    run_all(&l);
    for (int i = 0, k = 0; i < n; i++) {
        int given = ends(str(d, d->files.v[i]), ".i"), e = given ? 0 : l.v[k].status, c = given ? 0 : l.v[k + 1].status;
        if (!given) k += 2;
        if (!e) read_one(d, i, &none, run);
        if (!e && !c || has_fact(&d->w, i, F_FAILED)) continue;      /* what crust says of a file that it cannot read is clearer */
        forget(&d->w, i);
        int x = complaint(d, i, e ? "_e.err" : "_0.err", "the C compiler says: ", 1500);
        fact(&d->w, (struct fact){i, F_FAILED, x, 0, 0});
    }
    jobs_free(l);
    int again = n > 1;
    while (again) {      /* who can reach the globals that own memory, over all files together */
        struct map all = {0};
        again = 0;
        reaching(&d->w, &all);
        for (int i = 0; i < n; i++) if (!has_fact(&d->w, i, F_FAILED) && needs_more(&d->w, i, &all)) { read_one(d, i, &all, run); again = 1; }
        map_free(all);
    }
}

/* ---- GCC, and which checks are left */
static int contains(const char *s COUNT(n), size_t n, const char *w TEXT) { size_t m = strlen(w); for (size_t i = 0; i + m <= n; i++) if (!memcmp(&s[i], w, m)) return 1; return 0; }
static int left_nr(const char *s COUNT(n), size_t n)      /* the number of the check in a line about one that stays, or 0 */
{
    static const char w[] = "left_";
    if (!contains(s, n, "error: ") || !contains(s, n, "attribute error: unproved")) return 0;
    for (size_t i = 0; i + 5 < n; i++) if (!memcmp(&s[i], w, 5) && is_digit(s[i + 5])) { int x = 0; for (size_t j = i + 5; j < n && is_digit(s[j]) && x < 100000000; j++) x = x * 10 + s[j] - '0'; return x; }
    return 0;
}
static int code_line(const char *s COUNT(n), size_t n) { size_t i = spaces(s, n, 0); while (i < n && is_digit(s[i])) i++; i = spaces(s, n, i); return i < n && s[i] == '|'; }      /* a piece of the program under an error */
static void listed(struct driver *d, int i, int failed, struct map *left, struct ints *bad)
{
    struct text x = {0}, real = {0}; int p = temp_path(d, i, "_list.err");
    read_text(d, p, &x);
    for (size_t at = 0; at < x.n;) {
        size_t end = at;
        while (end < x.n && x.v[end] != '\n') end++;
        size_t n = end - at; const char *s = &x.v[at]; int k = left_nr(s, n);
        if (k) map_set(left, k, 1);
        else if (contains(s, n, "error: ") && !code_line(s, n) && real.n < 3000) { if (real.n) text_add(&real, '\n'); for (size_t j = 0; j < n; j++) if (s[j]) text_add(&real, s[j]); }
        at = end + 1;
    }
    if (real.n) { int e = name_of(&d->w.names, &real); ints_add(bad, e); }
    else if (failed && !left->p.n) { int e = complaint(d, i, "_list.err", "", 3000); ints_add(bad, e); }
    free(x.v); free(real.v);
}
static int cannot_write(struct driver *d)
{
    struct text t = {0};
    put(&t, "cannot write "); put(&t, str(d, d->out));
    int id = name_of(&d->w.names, &t);
    free(t.v);
    return id;
}
static int copy_file(struct driver *d, int from, int to) { struct text x = {0}; int ok = read_file(&x, str(d, from)) && write_file(str(d, to), &x); free(x.v); return ok; }
static int objects_only(const struct driver *d) { for (size_t i = 0; i < d->link.n; i++) if (!strcmp(str(d, d->link.v[i]), "-c")) return 1; return 0; }
static void build(struct driver *d, struct ints *bad, struct ints *left)
{
    struct jobs l = {0}; int n = (int)d->files.n, make = d->out && !d->check, step = make ? 2 : 1;
    for (int i = 0; i < n; i++) {
        struct text a = {0}, c1 = {0}, c2 = {0};
        put(&a, "-c\n"); put_flags(d, &a, 0, 0); PUT_TABLE(&a, SAFE); PUT_TABLE(&a, STRICT);
        int p = temp_path(d, i, "_list.c"), q = temp_path(d, i, "_run.c");
        one_arg(&a, str(d, p)); put_out(d, &a, i, "_l.o");
        command(d, &c1, "gcc", &a, i, "_list");
        push_job(&l, c1);
        if (make) {
            a.n = 0;
            put(&a, "-c\n"); put_flags(d, &a, 0, 1); PUT_TABLE(&a, SAFE); one_arg(&a, str(d, q)); put_out(d, &a, i, ".o");
            command(d, &c2, "gcc", &a, i, "_run");
            push_job(&l, c2);
        }
        free(a.v);
    }
    run_all(&l);
    for (int i = 0; i < n; i++) {
        struct map some = {0}; size_t before = bad->n;
        listed(d, i, l.v[i * step].status, &some, bad);
        if (make && bad->n == before && l.v[i * step + 1].status) { int e = complaint(d, i, "_run.err", "", 3000); ints_add(bad, e); }
        int nr = 0;
        for (size_t k = 0; k < d->w.all.n; k++) { struct fact f = d->w.all.v[k]; if (f.file != i || f.kind != F_CHECK) continue; nr++; if (map_has(&some, nr)) ints_add(left, f.name); }
        map_free(some);
    }
    jobs_free(l);
    if (bad->n || !make) return;
    if (objects_only(d)) {
        int o = temp_path(d, 0, ".o");
        if (!copy_file(d, o, d->out)) { int e = cannot_write(d); ints_add(bad, e); }
        return;
    }
    struct text a = {0}, c = {0}; struct jobs one = {0};
    put_flags(d, &a, 1, 1);
    for (int i = 0; i < n; i++) { int o = temp_path(d, i, ".o"); one_arg(&a, str(d, o)); }
    for (size_t i = 0; i < d->link.n; i++) one_arg(&a, str(d, d->link.v[i]));
    put(&a, "-o\n"); one_arg(&a, str(d, d->out));
    command(d, &c, "gcc", &a, n, "_link");
    push_job(&one, c);
    run_all(&one);
    if (one.v[0].status) { int e = complaint(d, n, "_link.err", "", 3000); ints_add(bad, e); }
    jobs_free(one); free(a.v);
}

/* ---- where things are */
static int claim(const char *dir TEXT)      /* only one can make this file: mkdir may say yes to two at once */
{
    struct text t = {0};
    put(&t, dir); put(&t, "/claim"); text_add(&t, 0);
    FILE *f OWNED = fopen(t.v, "wx"); int ok = f != 0;
    if (f) fclose(f);
    free(t.v);
    return ok;
}
static int make_dir(struct driver *d)
{
    const char *base = 0;
#ifdef _WIN32
    base = getenv("TEMP"); if (!base) base = getenv("TMP"); if (!base) base = ".";
    if (strchr(base, '"') || strchr(base, '%')) { fputs("crust: TEMP has a \" or a % in it\n", stderr); return 0; }
#else
    base = getenv("TMPDIR"); if (!base) base = "/tmp";
#endif
    struct text t = {0}, c = {0}; long long nr = (long long)time(0) * 1000 + clock() % 1000; int ok = 0;
    for (int i = 0; i < 200 && !ok; i++) {
        t.n = 0; c.n = 0;
        put(&t, base); put(&t, "/crust_"); put_int(&t, nr + i * 7919); text_add(&t, 0);
#ifdef _WIN32
        put(&c, "mkdir "); shell_word(&c, t.v); put(&c, " 2>nul");
#else
        put(&c, "mkdir -m 700 "); shell_word(&c, t.v); put(&c, " 2>/dev/null");
#endif
        text_add(&c, 0);
        ok = !system(c.v) && claim(t.v);
    }
    if (ok) d->dir = name_text(&d->w.names, t.v); else fputs("crust: cannot make a folder for temporary files\n", stderr);
    free(t.v); free(c.v);
    return ok;
}
static void drop_dir(struct driver *d)
{
    static const char *const tails[] = {".i", "_0.o", "_l.o", ".o", "_list.c", "_run.c", "_e.args", "_e.out", "_e.err", "_0.args", "_0.out", "_0.err", "_nm.args", "_nm.out", "_nm.err", "_list.args", "_list.out", "_list.err", "_run.args", "_run.out", "_run.err", "_link.args", "_link.out", "_link.err", "_v.args", "_v.out", "_v.err"};
    for (int i = 0; i <= (int)d->files.n; i++) for (size_t k = 0; k < COUNT_OF(tails); k++) { int p = temp_path(d, i, tails[k]); remove(str(d, p)); }
    struct text c = {0};
    put(&c, str(d, d->dir)); put(&c, "/claim"); text_add(&c, 0); remove(c.v);
    c.n = 0;
#ifdef _WIN32
    put(&c, "rmdir "); shell_word(&c, str(d, d->dir)); put(&c, " 2>nul"); text_add(&c, 0);
#else
    put(&c, "rmdir "); shell_word(&c, str(d, d->dir)); put(&c, " 2>/dev/null"); text_add(&c, 0);
#endif
    system(c.v);
    free(c.v);
}
static int try_include(struct driver *d, const char *s COUNT(n), size_t n, const char *more TEXT)      /* s: a folder */
{
    struct text t = {0};
    put_n(&t, s, n); put(&t, more);
    int id = name_of(&d->w.names, &t);
    put(&t, "/notes.h"); text_add(&t, 0);
    int ok = is_there(t.v);
    free(t.v);
    if (ok) d->include = id;
    return ok;
}
static int near_it(struct driver *d, const char *s TEXT)      /* s: this program */
{
    size_t n = strlen(s);
    while (n && !SLASH(s[n - 1])) n--;
    return try_include(d, s, n, "include") || try_include(d, s, n, "../include");
}
static int find_include(struct driver *d, const char *self TEXT)
{
    size_t n = strlen(self); int plain = 1;
    for (size_t i = 0; i < n; i++) plain &= !SLASH(self[i]);
#ifndef _WIN32
    if (!plain)
#endif
    if (near_it(d, self)) return 1;
    const char *path = getenv("PATH");
    if (!plain || !path) return 0;
    size_t m = strlen(path); int ok = 0; struct text t = {0};
#ifdef _WIN32
    char between = ';';
#else
    char between = ':';
#endif
    for (size_t at = 0; at < m && !ok;) {
        size_t end = at;
        while (end < m && path[end] != between) end++;
        t.n = 0;
        for (size_t i = at; i < end; i++) text_add(&t, path[i]);
        put(&t, "/"); put(&t, self);
#ifdef _WIN32
        if (!ends(self, ".exe")) put(&t, ".exe");
#endif
        text_add(&t, 0);
        ok = is_there(t.v) && near_it(d, t.v);
        at = end + 1;
    }
    free(t.v);
    return ok;
}
static int real_gcc(struct driver *d)
{
    struct text a = {0}, c = {0}, x = {0}; struct jobs l = {0}; int n = (int)d->files.n;
    put(&a, "--version\n");
    command(d, &c, "gcc", &a, n, "_v");
    push_job(&l, c); run_all(&l);
    int bad = l.v[0].status, p = temp_path(d, n, "_v.out");
    read_text(d, p, &x);
    for (size_t i = 0; i < x.n; i++) if (x.v[i] >= 'A' && x.v[i] <= 'Z') x.v[i] = (char)(x.v[i] + 32);
    int clang = x.n && contains(x.v, x.n, "clang");
    if (bad) puts("ERROR gcc does not run: crust needs GCC in PATH");
    else if (clang) puts("ERROR gcc is Clang here (macOS does that): crust needs GCC itself. Put a link called gcc to it first in PATH");
    jobs_free(l); free(a.v); free(x.v);
    return !bad && !clang;
}
static void add_flag(struct driver *d, int w, int second) { ints_add(&d->flags, w); ints_add(&d->second, second); }
static void flag(struct driver *d, const char *s TEXT) { int w = name_text(&d->w.names, s); add_flag(d, w, 0); }
static int arguments(struct driver *d, const struct ints *args)      /* 0: something is wrong, and it was said */
{
    int level = 0, standard = 0, objects = 0;
    for (size_t i = 0; i < args->n; i++) {
        int w = args->v[i], next = i + 1 < args->n ? args->v[i + 1] : 0, more = i + 1 < args->n; const char *s = str(d, w);
        if (!strcmp(s, "-o")) { d->out = next; i++; }
        else if (!strcmp(s, "--check")) d->check = 1;
        else if (!strcmp(s, "--emit")) d->emit = 1;
        else if (!strcmp(s, "--notes")) d->notes = 1;
        else if (has_start(s, "--")) { printf("unknown: %s\n", s); return 0; }
        else if (!strcmp(s, "-I")) { if (more) { add_flag(d, w, 0); add_flag(d, next, 1); } i++; }
        else if (!strcmp(s, "-c") || has_start(s, "-l") || has_start(s, "-L") || ends(s, ".o") || ends(s, ".a")) { objects |= !strcmp(s, "-c"); ints_add(&d->link, w); }
        else if (ends(s, ".c") || ends(s, ".i")) { d->given |= ends(s, ".i"); ints_add(&d->files, w); }
        else if (has_start(s, "-") && flag_ok(s)) { level |= has_start(s, "-O"); standard |= has_start(s, "-std"); add_flag(d, w, 0); }
        else { printf("ERROR the flag %s is not allowed: it could change what the code means\n", s); return 0; }
    }
    if (!d->files.n || !d->out && !d->check && !d->notes || d->notes && (d->given || d->check || d->emit || d->out && d->files.n && !strcmp(str(d, d->out), str(d, d->files.v[0]))) || objects && d->files.n > 1 || d->emit && (d->files.n > 1 || !d->out) || d->given && !d->emit) { fputs(USAGE, stdout); return 0; }
    if (!level) flag(d, "-O3");
    if (!standard) flag(d, "-std=gnu17");
    return 1;
}
static int report(struct driver *d, const struct ints *bad, const struct ints *left)
{
    size_t total = count_facts(&d->w, F_CHECK), trusted = d->w.trusted.n, made = d->w.elsewhere;
    for (size_t i = 0; i < bad->n; i++) printf("ERROR %s\n", str(d, bad->v[i]));
    for (size_t i = 0; i < left->n; i++) printf("checked when it runs: %s\n", str(d, left->v[i]));
    for (size_t i = 0; i < trusted; i++) printf("trusted: %s\n", str(d, d->w.trusted.v[i]));
    if (bad->n) { printf("NOT SAFE: %zu errors, nothing was built\n", bad->n); return 1; }
    if (d->emit) printf("SAFE: %zu checks are written out. GCC drops those that it can prove", total);
    else printf("SAFE: %zu of %zu accesses need no check, %zu are checked when it runs", total - left->n, total, left->n);
    if (trusted > made) printf(", and %zu functions are trusted", trusted - made);
    if (made) printf(", and %zu globals are made in files that were not given", made);
    putchar('\n');
    return 0;
}
/* ---- --notes */
static int same_word(const char *s COUNT(n), size_t n, size_t i, const char *w TEXT)      /* w is at i, and is a whole word there */
{
    size_t m = strlen(w);
    if (!stands(s, n, i, w)) return 0;
    return !is_word(w[0]) || (!i || !is_word(s[i - 1])) && (i + m >= n || !is_word(s[i + m]));
}
static void put_source(struct text *t, const struct reader *r, size_t i)      /* the token i as the user wrote it: __count__ was COUNT */
{
    const char *w = i < r->t.n ? word(&r->names, r->t.v[i].v) : ""; size_t n = strlen(w);
    int note = n > 4 && w[0] == '_' && w[1] == '_' && w[n - 1] == '_' && flags_of(r->t.v[i].v) & NOTE;
    if (!note) { put(t, w); return; }
    for (size_t k = 2; k + 2 < n; k++) text_add(t, w[k] >= 'a' && w[k] <= 'z' ? (char)(w[k] - 32) : w[k]);
}
static int around(const struct reader *r, const struct text *src, size_t from, size_t to, size_t i)      /* the words before and after are those of the token i too */
{
    struct text a = {0}, b = {0};
    if (i) put_source(&a, r, i - 1);
    put_source(&b, r, i + 1);
    size_t n = a.n;
    text_add(&a, 0); text_add(&b, 0);
    while (from && is_space(src->v[from - 1])) from--;
    while (to < src->n && is_space(src->v[to])) to++;
    int yes = from >= n && same_word(src->v, src->n, from - n, a.v) && (b.n == 1 || same_word(src->v, src->n, to, b.v));
    free(a.v); free(b.v);
    return yes;
}
static size_t in_source(const struct reader *r, const struct text *src, int tok)      /* where the token ends in the user's file; 0: it cannot be told, as in a macro */
{
    struct tok k = r->t.v[tok]; const char *w = word(&r->names, k.v); int which = 0, all = 0, seen = 0, line = 1; size_t at = 0, found = 0;
    for (size_t i = 0; i < r->t.n; i++) if (r->t.v[i].line == k.line && r->t.v[i].file == k.file && r->t.v[i].v == k.v && (!i || r->t.v[i - 1].v == r->t.v[tok - (tok > 0)].v) && (i + 1 == r->t.n || (size_t)tok + 1 == r->t.n || r->t.v[i + 1].v == r->t.v[tok + 1].v)) { all++; if (i <= (size_t)tok) which++; }
    while (at < src->n && line < k.line) { if (src->v[at] == '\n') line++; at++; }
    for (; at < src->n && src->v[at] != '\n'; at++) if (same_word(src->v, src->n, at, w) && around(r, src, at, at + strlen(w), (size_t)tok)) { seen++; if (seen == which) found = at + strlen(w); }
    return line == k.line && seen == all ? found : 0;
}
static void no_comments(struct text *t)      /* spaces in their place */
{
    for (size_t i = 0; i < t->n;) {
        size_t end = i; int lines = i + 1 < t->n && t->v[i] == '/' && t->v[i + 1] == '/';
        if (lines) while (end < t->n && t->v[end] != '\n') end++;
        else if (i + 1 < t->n && t->v[i] == '/' && t->v[i + 1] == '*') { end = i + 2; while (end < t->n && !(end > i + 2 && t->v[end - 1] == '*' && t->v[end] == '/')) end++; end += end < t->n; }
        if (end == i) { struct piece p = piece(t->v, t->n, i); i = p.end; continue; }
        for (; i < end; i++) if (t->v[i] != '\n') t->v[i] = ' ';
    }
}
/* All notes that were found, as places in the user's files. Each file is read with those that are known by then: what one file says of a struct or a function in a header counts for the others. */
struct found { int path, at, line, after, words; };      /* at: behind which character; 0: it cannot be told. words 0: a header with other names */
LIST(founds, struct found)
struct copy { int path; struct text src, bare; };      /* bare: without comments */
LIST(copies, struct copy)
struct insert { int at, words; };      /* in the preprocessed text */
LIST(inserts, struct insert)

static int plain_path(struct driver *d, int path)      /* a/./b/../c.h is a/c.h, with / everywhere */
{
    struct text t = {0}, of = {0};
    put(&of, str(d, path)); text_add(&of, 0);
    const char *s = of.v; size_t n = of.n - 1;
    for (size_t i = 0; i < n;) {
        size_t e = i;
        while (e < n && !SLASH(s[e])) e++;
        size_t len = e - i, up = t.n;
        if (len == 1 && s[i] == '.' || !len && i) { i = e + 1; continue; }
        if (len == 2 && s[i] == '.' && s[i + 1] == '.' && t.n > 1) {
            up--;
            while (up && t.v[up - 1] != '/') up--;
            if (!(t.n - up == 3 && t.v[up] == '.' && t.v[up + 1] == '.') && t.v[up] != '/') { t.n = up; i = e + 1; continue; }
        }
        put_n(&t, &s[i], len);
        if (e < n) text_add(&t, '/');
        i = e + 1;
    }
    int id = name_of(&d->w.names, &t);
    free(t.v); free(of.v);
    return id;
}
static int path_of(struct driver *d, const struct reader *r, int file)      /* the whole path of a file of the user, that a token only has the last part of; 0: there are two such files */
{
    int found = 0;
    for (size_t i = 0; i < r->mine.p.n; i++) {
        int raw = name_text(&d->w.names, say(r, r->mine.p.v[i].k)), p = 0;
        p = plain_path(d, raw);
        const char *s = str(d, p), *w = say(r, file); size_t n = strlen(s), m = strlen(w);
        if (n < m || strcmp(&s[n - m], w) || n > m && s[n - m - 1] != '/') continue;
        if (found && found != p) return 0;
        found = p;
    }
    return found;
}
static size_t copy_of(struct driver *d, struct copies *l, int path)
{
    for (size_t i = 0; i < l->n; i++) if (l->v[i].path == path) return i;
    struct text src = {0}, bare = {0};
    read_text(d, path, &src); put_n(&bare, src.v, src.n); no_comments(&bare);
    copies_add(l, (struct copy){path, src, bare});
    return l->n - 1;
}
static void put_words(struct text *t, const char *s TEXT)      /* COUNT(n) as the preprocessor leaves it: __count__(n) */
{
    static const char *const all[] = {"COUNT", "OWNED", "OPT", "TEXT", "FROM", "TAKE"};
    size_t n = strlen(s);
    for (size_t i = 0; i < n;) {
        int k = -1;
        for (size_t j = 0; j < COUNT_OF(all); j++) if (same_word(s, n, i, all[j])) k = (int)j;
        if (k < 0) { text_add(t, s[i]); i++; continue; }
        put(t, "__");
        for (size_t j = 0; all[k][j]; j++) { text_add(t, (char)(all[k][j] + 32)); i++; }
        put(t, "__");
    }
}
static void put_known(struct driver *d, struct reader *r, struct copies *l, const struct founds *all, struct inserts *in)      /* where the known notes go in the preprocessed text, in order */
{
    for (size_t k = 0; k < all->n; k++) {
        struct found f = all->v[k]; int known = -1, same = 0;
        for (size_t i = 0; i < r->t.n && f.at && f.words; i++) {
            struct tok t = r->t.v[i];
            if (t.line != f.line || t.sys || strcmp(say(r, t.v), str(d, f.after))) continue;
            if (t.file != known) { int p = path_of(d, r, t.file); known = t.file; same = p == f.path; }
            if (!same) continue;
            size_t c = copy_of(d, l, f.path), e = in_source(r, &l->v[c].bare, (int)i);
            if (e != (size_t)f.at) continue;
            inserts_add(in, (struct insert){t.end, f.words});
            for (size_t j = in->n - 1; j && in->v[j].at < in->v[j - 1].at; j--) { struct insert x = in->v[j]; in->v[j] = in->v[j - 1]; in->v[j - 1] = x; }
            break;
        }
    }
}
static size_t place_in_source(struct driver *d, const struct reader *r, const struct reader *a, struct copies *l, const struct inserts *in, const struct ints *shift, struct tok t)      /* r has the known notes, a has not. 0: a macro made it */
{
    int before = 0, path = path_of(d, r, t.file); size_t j = 0;
    if (!path) return 0;
    for (size_t q = 0; q < in->n && in->v[q].at + before < t.end; q++) before += shift->v[q];
    while (j + 1 < a->t.n && a->t.v[j].at != t.at - before) j++;
    size_t c = copy_of(d, l, path);
    return in_source(a, &l->v[c].bare, (int)j);
}
static int find_notes(struct driver *d, int i, struct copies *l, struct founds *all, struct ints *mine)      /* how many are new; -1: the file cannot be read */
{
    struct text x = {0}, y = {0}; struct reader a = {0}, r = {0}; struct inserts in = {0}; struct ints shift = {0}; struct edits new = {0}; int at = temp_path(d, i, ".i"), more = 0;
    read_text(d, at, &x);
    begin(&a); put_n(&a.text, x.v, x.n); split(&a, &x);
    for (size_t k = 0; k < a.mine.p.n; k++) { int raw = name_text(&d->w.names, say(&a, a.mine.p.v[k].k)); int p = plain_path(d, raw); if (!ints_has(mine, p)) ints_add(mine, p); }
    put_known(d, &a, l, all, &in);
    size_t from = 0;
    for (size_t k = 0; k < in.n; k++) {
        struct insert w = in.v[k]; size_t n = 0;
        while (from < x.n && from < (size_t)w.at) { text_add(&y, x.v[from]); from++; }
        n = y.n; put_words(&y, str(d, w.words));
        int more_text = (int)(y.n - n); ints_add(&shift, more_text);
    }
    while (from < x.n) { text_add(&y, x.v[from]); from++; }
    begin(&r); put_n(&r.text, y.v, y.n); split(&r, &y); promises(&r); top(&r);
    if (r.bad) more = -1; else suggest(&r, &new);
    for (size_t k = 0; k < new.n; k++) {
        struct tok t = r.t.v[new.v[k].tok]; int path = path_of(d, &r, t.file), said = path ? path : name_text(&d->w.names, say(&r, t.file)); size_t e = 0;
        if (new.v[k].words) e = place_in_source(d, &r, &a, l, &in, &shift, t);
        size_t other = k;      /* TAKE( and its ): both, or none */
        if (!strcmp(say(&r, new.v[k].words), "TAKE(")) other = k + 1; else if (!strcmp(say(&r, new.v[k].words), ")")) other = k - 1;
        if (e && other != k && other < new.n) { struct tok u = r.t.v[new.v[other].tok]; size_t o = place_in_source(d, &r, &a, l, &in, &shift, u); if (!o) e = 0; }
        struct found f = {said, (int)e, t.line, name_text(&d->w.names, say(&r, t.v)), name_text(&d->w.names, say(&r, new.v[k].words))}; int old = 0;
        for (size_t q = 0; q < all->n && !old; q++) { struct found o = all->v[q]; old = o.path == f.path && o.at == f.at && o.line == f.line && o.after == f.after && o.words == f.words; }
        if (!old) { founds_add(all, f); more++; }
    }
    free(x.v); free(y.v); free(in.v); free(shift.v); free(new.v);
    owners_clear(&a); reader_free(a); owners_clear(&r); reader_free(r);
    return more;
}
static int rank(const char *s TEXT)      /* what comes first of several things in one place: a name, then OWNED */
{
    static const char *const notes[] = {" OPT", " TEXT", " COUNT(", " FROM(", " INTO("};
    if (!strcmp(s, " OWNED") || !strncmp(s, " OWNED ", 7)) return 1;
    for (int i = 0; i < 5; i++) if (!strncmp(s, notes[i], strlen(notes[i]))) return 2;
    return s[0] == ' ' ? 0 : 2;
}
static int noted_copy(struct driver *d, struct copies *l, const struct founds *all, int path, int out)      /* writes one file with its notes */
{
    struct text t = {0}; size_t c = copy_of(d, l, path); int any = 0;
    for (size_t k = 0; k < all->n; k++) any |= all->v[k].path == path && all->v[k].at && all->v[k].words;
    if (any && !contains(l->v[c].src.v, l->v[c].src.n, "notes.h")) put(&t, "#include \"notes.h\"\n");
    size_t n = l->v[c].src.n;
    struct inserts in = {0};
    for (size_t k = 0; k < all->n; k++) {
        struct found f = all->v[k];
        if (f.path != path || !f.at || !f.words) continue;
        int mine = rank(str(d, f.words));      /* OWNED OPT, not OPT OWNED */
        inserts_add(&in, (struct insert){f.at, f.words});
        for (size_t j = in.n - 1; j && (in.v[j].at < in.v[j - 1].at || in.v[j].at == in.v[j - 1].at && mine < rank(str(d, in.v[j - 1].words))); j--) { struct insert x = in.v[j]; in.v[j] = in.v[j - 1]; in.v[j - 1] = x; }
    }
    size_t k = 0;
    for (size_t i = 0; i <= n; i++) {
        while (k < in.n && (size_t)in.v[k].at == i) { put(&t, str(d, in.v[k].words)); k++; }
        if (i < n) { char ch = l->v[c].src.v[i]; text_add(&t, ch); }
    }
    int ok = write_file(str(d, out), &t);
    if (!ok) printf("ERROR cannot write %s\n", str(d, out));
    free(t.v); free(in.v);
    return ok;
}
static int folder(const char *s TEXT)      /* makes it, and those that it is in */
{
#ifdef _WIN32
    if (strchr(s, '"') || strchr(s, '%')) { puts("ERROR a folder with a \" or a % in its name"); return 0; }
#endif
    struct text c = {0}, t = {0};
#ifdef _WIN32
    size_t n = strlen(s);
    for (size_t i = 0; i < n; i++) text_add(&t, s[i] == '/' ? '\\' : s[i]);
    text_add(&t, 0);
    put(&c, "mkdir "); shell_word(&c, t.v); put(&c, " 2>nul");
#else
    put(&c, "mkdir -p "); if (s[0] == '-') put(&t, "./"); put(&t, s); text_add(&t, 0); shell_word(&c, t.v); put(&c, " 2>/dev/null");
#endif
    text_add(&c, 0);
    int e = system(c.v);      /* it may be there already: then writing in it works, or says that it does not */
    free(c.v); free(t.v);
    return e != -1;
}
static size_t common(const char *a TEXT, const char *b TEXT, size_t most)      /* how much of the folders is the same, up to a / */
{
    size_t n = 0, at = 0;
    while (n < most && a[n] && a[n] == b[n]) { n++; if (a[n - 1] == '/') at = n; }
    return at;
}
static int write_copies(struct driver *d, struct copies *l, const struct founds *all, const struct ints *mine)      /* -o names a folder: the files that were given and their own headers go there, each in the folder that it was in */
{
    struct ints files = {0}, to = {0}, done = {0}; struct text t = {0}; int own = d->include, ok = 1;
    own = plain_path(d, own);
    for (size_t i = 0; i < d->files.n; i++) { int p = d->files.v[i]; p = plain_path(d, p); if (!ints_has(&files, p)) ints_add(&files, p); }
    for (size_t i = 0; i < mine->n; i++) {
        const char *s = str(d, mine->v[i]), *o = str(d, own); size_t n = strlen(o);
        if (!ints_has(&files, mine->v[i]) && !(has_start(s, o) && s[n] == '/')) { int p = mine->v[i]; ints_add(&files, p); }
    }
    const char *first = str(d, files.v[0]); size_t base = strlen(first);
    for (size_t i = 0; i < files.n; i++) { const char *s = str(d, files.v[i]); base = common(first, s, base); }
    base = common(first, first, base);
    for (size_t i = 0; i < files.n; i++) {
        const char *s = &str(d, files.v[i])[base];
        if (has_start(s, "../") || s[0] == '/' || s[0] && s[1] == ':') { printf("ERROR %s is not in one folder with the other files: start crust from a folder that has them all in it\n", str(d, files.v[i])); ok = 0; }
        t.n = 0; put(&t, str(d, d->out)); put(&t, "/"); put(&t, s); text_add(&t, 0);
        int out = name_text(&d->w.names, t.v); ints_add(&to, out);
        if (is_there(str(d, out))) { printf("ERROR %s is there already, and crust does not write over it: name a new folder\n", str(d, out)); ok = 0; }
    }
    for (size_t i = 0; i < to.n && ok; i++) {
        t.n = 0; put(&t, str(d, to.v[i]));
        while (t.n && t.v[t.n - 1] != '/') t.n--;
        if (t.n) t.n--;
        text_add(&t, 0);
        int in = name_text(&d->w.names, t.v);
        if (!ints_has(&done, in)) { ok = folder(str(d, in)); ints_add(&done, in); }
        if (ok) ok = noted_copy(d, l, all, files.v[i], to.v[i]);
        if (ok) printf("written: %s\n", str(d, to.v[i]));
    }
    free(files.v); free(to.v); free(done.v); free(t.v);
    return ok;
}
static int write_notes(struct driver *d)
{
    struct founds all = {0}; struct copies l = {0}; struct ints mine = {0}; int bad = 0, more = 1, main_file = d->files.v[0], whole = d->out && (d->files.n > 1 || !ends(str(d, d->out), ".c")), n = 0;
    main_file = plain_path(d, main_file);
    for (int pass = 0; pass < 5 && more && !bad; pass++) {
        more = 0;
        for (size_t i = 0; i < d->files.n && !bad; i++) {
            int k = find_notes(d, (int)i, &l, &all, &mine);
            if (k < 0) { printf("ERROR %s cannot be read: see crust --check\n", str(d, d->files.v[i])); bad = 1; } else more += k;
        }
    }
    for (size_t i = 0; i < all.n; i++) {
        struct found f = all.v[i]; int here = whole || !d->out || f.path == main_file;
        if (!f.words) { printf("%s:%d: the parameters have other names here than in the function itself, or none: no notes for it here\n", str(d, f.path), f.line); continue; }
        if (!strcmp(str(d, f.words), ")")) continue;      /* the end of TAKE( */
        if (!strcmp(str(d, f.words), "TAKE(")) printf("%s:%d: TAKE() around what is freed or given away%s\n", str(d, f.path), f.line, !f.at ? "      (not written: this place is made by a macro)" : here ? "" : "      (not written: this is in a header. Give -o a folder instead of a .c file)");
        else printf("%s:%d: after %s:%s%s\n", str(d, f.path), f.line, str(d, f.after), str(d, f.words), !f.at ? "      (not written: this place is made by a macro)" : here ? "" : "      (not written: this is in a header. Give -o a folder instead of a .c file)");
        n += f.at && here;
    }
    if (!bad && whole) bad = !write_copies(d, &l, &all, &mine);
    else if (!bad && d->out && is_there(str(d, d->out))) { printf("ERROR %s is there already, and crust does not write over it: name a new file\n", str(d, d->out)); bad = 1; }
    else if (!bad && d->out) bad = !noted_copy(d, &l, &all, main_file, d->out);
    if (!bad) printf("%d notes. These are guesses: crust --check says which ones hold, and what is still missing\n", n);
    for (size_t i = 0; i < l.n; i++) { struct text a = TAKE(l.v[i].src), b = TAKE(l.v[i].bare); free(a.v); free(b.v); }
    free(l.v); free(all.v); free(mine.v);
    return bad;
}
static int only_notes(struct driver *d)
{
    struct jobs l = {0}; int bad = 0;
    for (int i = 0; i < (int)d->files.n; i++) look_over(d, &l, i);
    run_all(&l);
    for (int i = 0; i < (int)d->files.n; i++) {
        int e = l.v[i * 2].status, c = l.v[i * 2 + 1].status;
        if (!e && !c) continue;
        int x = complaint(d, i, e ? "_e.err" : "_0.err", "the C compiler says: ", 1500);
        printf("ERROR %s\n", str(d, x)); bad = 1;
    }
    jobs_free(l);
    return bad ? 1 : write_notes(d);
}
int main(int argc, char **argv)
{
    struct driver d = {0}; struct ints bad = {0}, left = {0}; int result = 2;
    name(&d.w.names, "", 0);                      /* the word 0: none */
    struct ints args = {0};
    for (int i = 1; i < argc; i++) { int w = name_text(&d.w.names, argv[i]); ints_add(&args, w); }
    if (arguments(&d, &args)) {
        if (!find_include(&d, argc > 0 ? argv[0] : "crust")) puts("ERROR include/notes.h has to be in the folder of crust, or next to it");
        else if (d.given || make_dir(&d)) {
            flag(&d, "-I"); int at = d.include; add_flag(&d, at, 1);
            if (d.notes) { if (real_gcc(&d)) result = only_notes(&d); }
            else if (d.given || real_gcc(&d)) {
                struct text run = {0}, p = {0};
                put(&p, str(&d, d.include)); put(&p, "/parallel_run.h");
                int file = name_of(&d.w.names, &p);
                read_text(&d, file, &run);
                read_files(&d, &run);
                together(&d.w, d.files.n, d.link.n > 0, &bad);
                if (!bad.n && d.emit) { if (!write_file(str(&d, d.out), &d.safe)) { int e = cannot_write(&d); ints_add(&bad, e); } }
                else if (!bad.n) build(&d, &bad, &left);
                result = report(&d, &bad, &left);
                free(run.v); free(p.v);
            }
            if (!d.given) drop_dir(&d);
        }
    }
    facts_free(d.w); free(d.files.v); free(d.flags.v); free(d.second.v); free(d.link.v); free(d.safe.v); free(args.v); free(bad.v); free(left.v);
    return result;
}

"""crust --notes: the guessed notes are the right ones, the copy is accepted, and it does what the program without notes does."""
import os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import tool
H = '#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n'
# name: (function, how main uses it, the first line of the function with its notes)
C = {
'sum': ('int f(int *v, int n) { int s = 0; for (int i = 0; i < n; i++) s += v[i]; return s; }', 'int v[3] = {1, 2, 3}; printf("%d", f(v, 3));', 'int f(int *v COUNT(n), int n)'),
'upto': ('int f(int *v, int n) { int s = 0; for (int i = 1; i <= n; i++) s += v[i]; return s; }', 'int v[4] = {1, 2, 3, 4}; printf("%d", f(v, 3));', 'int f(int *v COUNT(n + 1), int n)'),
'down': ('int f(int *v, int n) { for (int i = n - 1; i >= 0; i--) if (v[i]) return i; return -1; }', 'int v[3] = {1, 2, 0}; printf("%d", f(v, 3));', 'int f(int *v COUNT(n), int n)'),
'walk': ('int f(const int *v, int n) { int s = 0; while (n > 0) { s += *v++; n--; } return s; }', 'int v[3] = {1, 2, 3}; printf("%d", f(v, 3));', 'int f(const int *v COUNT(n), int n)'),
'grid': ('void f(double *m, int r, int c) { for (int i = 0; i < r; i++) for (int j = 0; j < c; j++) m[i * c + j] = i + j; }', 'double m[6]; f(m, 2, 3); printf("%g", m[5]);', 'void f(double *m COUNT(r * c), int r, int c)'),
'bubble': ('void f(int a[], int n) { for (int i = 0; i < n - 1; i++) for (int j = 0; j < n - 1 - i; j++) if (a[j] > a[j + 1]) { int t = a[j]; a[j] = a[j + 1]; a[j + 1] = t; } }', 'int v[3] = {3, 1, 2}; f(v, 3); printf("%d%d", v[0], v[2]);', 'void f(int a[] COUNT(n), int n)'),
'part': ('int f(int a[], int low, int high) { int p = a[high], i = low; for (int j = low; j < high; j++) if (a[j] < p) i++; return i; }', 'int v[3] = {3, 1, 2}; printf("%d", f(v, 0, 2));', 'int f(int a[] COUNT(high + 1), int low, int high)'),
'fixed': ('void f(double y[]) { y[0] = 1; y[1] = 2; y[2] = y[0]; }', 'double y[3]; f(y); printf("%g", y[2]);', 'void f(double y[] COUNT(3))'),
'text': ('size_t f(const char *s) { size_t n = 0; while (*s) { s++; n++; } return n; }', 'printf("%zu", f("abc"));', 'size_t f(const char *s TEXT)'),
'strlen': ('int f(char *s) { int n = strlen(s), k = 0; for (int i = 0; i < n; i++) k += s[i] == 97; return k; }', 'char s[] = "banana"; printf("%d", f(s));', 'int f(char *s TEXT)'),
'print': ('void f(const char *name) { printf("hi %s", name); }', 'f("you");', 'void f(const char *name TEXT)'),
'skip': ("char *f(char *s) { while (*s == ' ') s++; return s; }", 'char s[] = "  x"; printf("%s", f(s));', 'char *f(char *s TEXT) FROM(s) TEXT'),
'made': ('int *f(int n) { int *p = malloc(n * sizeof(int)); if (!p) return NULL; for (int i = 0; i < n; i++) p[i] = i; return p; }', 'int *p = f(4); if (p) printf("%d", p[3]); free(p);', 'int *f(int n) OWNED OPT COUNT(n)'),
'node': ('#include "notes.h"\nstruct p { int k; struct p *next OPT; };\nstruct p *f(struct p *a) { while (a->next) a = a->next; return a; }', 'struct p x = {5, NULL}; printf("%d", f(&x)->k);', 'struct p *f(struct p *a) FROM(a)'),
'passes': ('int g(int *v, int n) { int s = 0; for (int i = 0; i < n; i++) s += v[i]; return s; }\nint f(int *a, int len) { return g(a, len); }', 'int v[3] = {1, 2, 3}; printf("%d", f(v, 3));', 'int f(int *a COUNT(len), int len)'),
'comment': ('int f(int *v /* the list */, int n) // sums, see f(int *v, int n)\n{ int s = 0; for (int i = 0; i < n; i++) s += v[i]; return s; }', 'int v[3] = {1, 2, 3}; printf("%d", f(v, 3));', 'int f(int *v COUNT(n) /* the list */, int n)'),
'one': ('void f(int *a, int *b) { int t = *a; *a = *b; *b = t; }', 'int a = 1, b = 2; f(&a, &b); printf("%d%d", a, b);', 'void f(int *a, int *b)'),
'noted': ('#include "notes.h"\nint f(int *v COUNT(n), int n) { return n ? v[n - 1] : 0; }', 'int v[3] = {1, 2, 3}; printf("%d", f(v, 3));', 'int f(int *v COUNT(n), int n)'),
'list': ('struct p { int k; struct p *next; };\nstruct p *add(struct p *h, int k) { struct p *q = malloc(sizeof *q); if (!q) abort(); q->k = k; q->next = h; return q; }\nvoid f(struct p *n) { if (n == NULL) return; f(n->next); free(n); }', 'struct p *h = add(add(NULL, 1), 2); printf("%d%d", h->k, h->next->k); f(h);',
    'struct p { int k; struct p *next OWNED OPT; };\nstruct p *add(struct p *h OWNED OPT, int k) OWNED OPT { struct p *q = malloc(sizeof *q); if (!q) abort(); q->k = k; q->next = h; return q; }\nvoid f(struct p *n OWNED OPT)'),
'tree': ('typedef struct tree { struct tree *l, *r; int k; } tree;\ntree *f(int d) { if (!d) return NULL; tree *t = calloc(1, sizeof(tree)); if (!t) return NULL; t->k = d; t->l = f(d - 1); t->r = f(d - 1); return t; }\nint sum(const tree *t) { return t ? t->k + sum(t->l) + sum(t->r) : 0; }\nvoid drop(tree *t) { if (!t) return; drop(t->l); drop(t->r); free(t); }', 'tree *t = f(3); printf("%d", sum(t)); drop(t);',
    'struct tree *l OWNED OPT, *r OWNED OPT; int k; } tree;\ntree *f(int d) OWNED OPT'),
'loops': ('struct v { int *p; int n, extra; };\nint f(const struct v *s) { int t = 0; for (int i = 0; i < s->n; i++) t += s->p[i]; return t; }', 'int a[3] = {1, 2, 3}; struct v s = {a, 3, 0}; printf("%d", f(&s));', 'struct v { int *p COUNT(n); int n, extra; };'),
'room': ('struct v { size_t n, cap; int *p; };\nint f(struct v *s, int x) { if (s->n == s->cap) return 0; s->p[s->n++] = x; return 1; }\nstruct v make(size_t many) { int *p = calloc(many, sizeof *p); if (!p) abort(); return (struct v){0, many, p}; }\nvoid drop(struct v *s) { free(s->p); *s = (struct v){0}; }', 'struct v s = make(1); printf("%d", f(&s, 1)); printf("%d", f(&s, 2)); drop(&s);', 'struct v { size_t n, cap; int *p OWNED OPT COUNT(cap); };'),
'words': ('struct w { const char *name; int k; };\nvoid f(const struct w *w) { printf("%s %d", w->name, w->k); }', 'struct w w = {"ann", 3}; f(&w);', 'struct w { const char *name TEXT; int k; };'),
'slots': ('struct t { int *v[4]; };\nvoid f(struct t *t, int i) { t->v[i] = malloc(sizeof(int)); if (t->v[i]) *t->v[i] = i; }\nvoid drop(struct t *t) { for (int i = 0; i < 4; i++) { free(t->v[i]); t->v[i] = NULL; } }', 'struct t t = {0}; f(&t, 2); if (t.v[2]) printf("%d", *t.v[2]); drop(&t);', 'struct t { int *OWNED OPT v[4]; };'),
'takes': ('struct l { char **v; int n; char *name; };\nvoid put(struct l *l, const char *s) { l->v[l->n] = strdup(s); l->n = l->n + 1; }\nvoid named(struct l *l, const char *s) { free(l->name); l->name = strdup(s); }\nvoid f(struct l *l) { for (int i = 0; i < l->n; i++) free(l->v[i]); free(l->v); free(l->name); }\nvoid drop(struct l *l) { for (int i = 0; i < l->n; i++) free(l->v[i]); free(l->v); free(l->name); free(l); }', 'puts("x");', 'void f(struct l *l) { for (int i = 0; i < l->n; i++) free(TAKE(l->v[i])); free(TAKE(l->v)); free(TAKE(l->name)); }\nvoid drop(struct l *l OWNED) { for (int i = 0; i < l->n; i++) free(TAKE(l->v[i])); free(l->v); free(l->name); free(l); }'),
'takes_macro': ('#define AT(l, i) (l)->v[i]\nstruct l { int **v; int n; };\nvoid f(struct l *l) { for (int i = 0; i < l->n; i++) free(AT(l, i)); }', 'puts("x");', 'free(AT(l, i))'),
'rows': ('struct g { int n; int **e; };\nvoid f(struct g *g, int n) { g->n = n; g->e = malloc(n * sizeof *g->e); if (!g->e) abort(); for (int i = 0; i < n; i++) { g->e[i] = calloc(n, sizeof(int)); if (!g->e[i]) abort(); } }\nint sum(struct g *g) { int s = 0; for (int i = 0; i < g->n; i++) for (int j = 0; j < g->n; j++) s += g->e[i][j]; return s; }', 'struct g g = {0}; f(&g, 3); g.e[1][2] = 5; printf("%d", sum(&g));', 'struct g { int n; int *OWNED OPT COUNT(n) *e OWNED OPT COUNT(n); };'),
'out': ('struct p { int k; };\nint f(struct p **out, int k) { *out = malloc(sizeof(struct p)); if (!*out) return 0; (*out)->k = k; return 1; }', 'struct p *p = NULL; if (f(&p, 4) && p) printf("%d", p->k); free(p);', 'int f(struct p *OWNED OPT *out, int k)'),
'copy': ('char *f(char *to, const char *from, size_t size) { size_t i; for (i = 0; i < size - 1 && from[i]; i++) to[i] = from[i]; to[i] = 0; return to; }', 'char b[4]; printf("%s", f(b, "abcdef", 4));', 'char *f(char *to COUNT(size), const char *from TEXT, size_t size) FROM(to) TEXT'),
'literal': ('const char *f(int k) { if (k == 1) return "one"; return "many"; }', 'puts(f(1)); puts(f(2));', 'const char *f(int k) FROM(0) TEXT'),
'literal_null': ('const char *f(int k) { return k ? "yes" : NULL; }', 'const char *s = f(1); if (s) puts(s);', 'const char *f(int k) FROM(0) OPT TEXT'),
'literal_far': ('static const char *f(int k) { return k ? "a" : "b"; }\nconst char *g(int k) { return f(k + 1); }', 'puts(g(1));', 'const char *g(int k) FROM(0) TEXT'),
'literal_var': ('const char *f(int k) { const char *s = "a"; if (k) s = "b"; return s; }', 'puts(f(1));', 'const char *f(int k) FROM(0) TEXT'),
'table': ('static const char *const names[] = {"a", "b"};\nconst char *f(int i) { return names[i]; }', 'puts(f(1));', 'const char *f(int i) FROM(0) TEXT'),
'global': ('static int area[4];\nint *f(void) { return area; }\nint *g(int i) { return &area[i]; }', 'f()[3] = 2; *g(1) = 5; printf("%d %d", area[3], area[1]);', 'int *f(void) FROM(0) COUNT(4)'),
'static_text': ('char *f(int k) { static char b[20]; sprintf(b, "%d", k); return b; }', 'puts(f(7));', 'char *f(int k) FROM(0) TEXT'),
'itself': ('struct t { int k; struct t *right; };\nstruct t *f(struct t *t) { if (t->right == NULL) return t; return f(t->right); }', 'struct t a = {1, NULL}; printf("%d", f(&a)->k);', 'struct t *f(struct t *t) FROM(t)'),
'search': ('struct t { int k; struct t *next; };\nstruct t *f(struct t *t, int k) { if (!t) return NULL; if (t->k == k) return t; return f(t->next, k); }', 'struct t a = {1, NULL}; struct t *p = f(&a, 1); if (p) printf("%d", p->k);', 'struct t *f(struct t *t OPT, int k) FROM(t) OPT'),
'either': ('int *f(int *a, int *b) { return *a > *b ? a : b; }', 'int x = 3, y = 4; printf("%d", *f(&x, &y));', 'int *f(int *a, int *b) FROM(a, b)'),
'member_of': ('struct t { int k; };\nint *f(struct t *t) { return &t->k; }', 'struct t a = {6}; printf("%d", *f(&a));', 'int *f(struct t *t) FROM(t)'),
'inside': ('int *f(int *v, int n) { int b = 0; for (int i = 0; i < n; i++) if (v[i] > v[b]) b = i; return &v[b]; }', 'int a[3] = {1, 5, 2}; printf("%d", *f(a, 3));', 'int *f(int *v COUNT(n), int n) FROM(v)'),
'tree': ('struct t { int k; struct t *l, *r; };\nstruct t *f(struct t *t, int k) { if (!t) { struct t *n = malloc(sizeof *n); if (!n) return NULL; n->k = k; n->l = n->r = NULL; return n; } if (k < t->k) t->l = f(t->l, k); else t->r = f(t->r, k); return t; }\nvoid drop(struct t *t) { if (!t) return; drop(t->l); drop(t->r); free(t); }', 'struct t *t = NULL; t = f(t, 3); t = f(t, 5); t = f(t, 1); if (t && t->r) printf("%d", t->r->k); drop(t);', 'struct t *f(struct t *t OWNED OPT, int k) OWNED OPT'),
'gives_up': ('int f(int *p, int k) { if (k > 9) { free(p); exit(1); } return *p + k; }', 'int a = 1; printf("%d", f(&a, 2));', 'int f(int *p, int k)'),
'has_some': ('#include "notes.h"\nint f(int *v COUNT(n), int n, int *w) { int s = 0; if (!w) return 1; for (int i = 0; i < n; i++) s += v[i] + w[i]; return s; }', 'int v[3] = {1, 2, 3}; printf("%d", f(v, 3, v));', 'int f(int *v COUNT(n), int n, int *w COUNT(n) OPT)'),
}
ONLY = {'gives_up', 'takes', 'takes_macro'}      # the notes are right, and crust still wants other code: no free of what is borrowed
P = {      # a project: headers in another folder, and what one file knows counts in the other
'inc/list.h': '#ifndef LIST_H\n#define LIST_H\n/* a list */\nstruct node { int k; struct node *next; };\nint many(const struct node *head);\nvoid drop(struct node *n);\nstruct node *put(struct node *head, int k);\nint sum(const int *v, int n);\nvoid show(const char *text);\nint odd(const int *);\n#endif\n',
'src/list.c': H + '#include "../inc/list.h"\nint many(const struct node *head) { int n = 0; for (const struct node *q = head; q; q = q->next) n++; return n; }\nvoid drop(struct node *n) { if (n == NULL) return; drop(n->next); free(n); }\n'
    'struct node *put(struct node *head, int k) { struct node *q = malloc(sizeof *q); if (!q) abort(); q->k = k; q->next = head; return q; }\n'
    'int sum(const int *v, int n) { int t = 0; for (int i = 0; i < n; i++) t += v[i]; return t; }\nvoid show(const char *text) { printf("%s\\n", text); }\nint odd(const int *p) { return *p % 2; }\n',
'src/main.c': '#include <stdio.h>\n#include "list.h"\n#define NAME(x) x\nstatic int total(const int *w, int len) { return sum(w, len); }\n'
    'int main(void) { int v[3] = {1, 2, 3}; struct node *h = put(put(NULL, 1), 2); printf("%d %d %d\\n", total(v, 3), many(h), odd(v)); show("x"); drop(h); return 0; }\n'}
WANT = {'inc/list.h': ['struct node *next OWNED OPT;', 'void drop(struct node *n OWNED OPT);', '*put(struct node *head OWNED OPT, int k) OWNED OPT;', 'sum(const int *v COUNT(n), int n);', 'show(const char *text TEXT);', 'int odd(const int *);'],
    'src/list.c': ['void drop(struct node *n OWNED OPT)', 'show(const char *text TEXT)'], 'src/main.c': ['total(const int *w COUNT(len), int len)']}
def project(X, d):
    say = []; p = f'{d}/proj'
    for f, s in P.items(): os.makedirs(os.path.dirname(f'{p}/{f}'), exist_ok=True); open(f'{p}/{f}', 'w', newline='').write(s)
    cmd = [X, 'src/list.c', 'src/main.c', '-Iinc', '--notes', '-o', 'out']; r = run(cmd, cwd=p); say.append(('folder', '' if not r.returncode else r.stdout + r.stderr))
    for f, l in WANT.items():
        s = open(f'{p}/out/{f}').read() if os.path.exists(f'{p}/out/{f}') else ''
        say.append((f, '; '.join('not there: ' + w for w in l if w not in s) + (s[:900] if any(w not in s for w in l) else '')))
    exe = os.path.abspath(f'{p}/a' + ('.exe' if os.name == 'nt' else '')); r = run([X, 'out/src/list.c', 'out/src/main.c', '-Iout/inc', '-o', exe], cwd=p)
    say.append(('project accepted', r.stdout[:500] if r.returncode else '')); say.append(('project runs', '' if not r.returncode and run([exe]).stdout == '6 2 1\nx\n' else 'other output'))
    say.append(('sources as they were', '' if all(open(f'{p}/{f}').read() == s for f, s in P.items()) else 'changed'))
    was = open(f'{p}/out/src/main.c').read(); r = run(cmd, cwd=p); say.append(('no writing over', '' if r.returncode and 'there already' in r.stdout and open(f'{p}/out/src/main.c').read() == was else r.stdout[-300:]))
    r = run([X, 'src/list.c', '-Iinc', '--notes', '-o', 'one.c'], cwd=p); say.append(('header not written', '' if 'this is in a header' in r.stdout and not r.returncode else r.stdout[-300:]))
    r = run([X, 'out/src/list.c', 'out/src/main.c', '-Iout/inc', '--notes'], cwd=p); say.append(('nothing left', '' if '\n0 notes' in '\n' + r.stdout else r.stdout[-300:]))
    os.makedirs(f'{p}/x'); r = run([X, '../src/list.c', '--notes', '-o', 'new'], cwd=f'{p}/x'); say.append(('outside', '' if r.returncode == 0 and os.path.exists(f'{p}/x/new/src/list.c') and os.path.exists(f'{p}/x/new/inc/list.h') else r.stdout[-300:]))
    open(f'{p}/other.h', 'w').write('int f(const int *w, int m);\n'); open(f'{p}/other.c', 'w').write('#include "other.h"\nint f(const int *v, int n) { int t = 0; for (int i = 0; i < n; i++) t += v[i]; return t; }\n')
    r = run([X, 'other.c', '--notes', '-o', 'o2'], cwd=p); say.append(('other names', '' if 'const int *w COUNT(m), int m' in open(f'{p}/o2/other.h').read() and 'COUNT(n)' in open(f'{p}/o2/other.c').read() else r.stdout[-300:]))
    open(f'{p}/bare.h', 'w').write('int f(const int *, const int);\nconst char *g(int);\nchar *h(char *, int);\nvoid z(int[], int);\n'); open(f'{p}/bare.c', 'w').write('#include "bare.h"\nint f(const int *v, int n) { int t = 0; for (int i = 0; i < n; i++) t += v[i]; return t; }\nconst char *g(int k) { return k ? "a" : "b"; }\nchar *h(char *s, int k) { s[0] = (char)k; return s; }\nvoid z(int v[], const int n) { for (int i = 0; i < n; i++) v[i] = 0; }\n')
    open(f'{p}/usebare.c', 'w').write('#include <stdio.h>\n#include "bare.h"\nint main(void) { int a[2] = {3, 4}; printf("%d%s", f(a, 2), g(1)); return 0; }\n')
    r = run([X, 'bare.c', 'usebare.c', '--notes', '-o', 'o4'], cwd=p); new = open(f'{p}/o4/bare.h').read(); r2 = run([X, 'o4/bare.c', 'o4/usebare.c', '-o', exe], cwd=p)
    say.append(('names that are not there', '' if 'int f(const int * COUNT(n), const int n);' in new and 'g(int) FROM(0) TEXT;' in new else new + r.stdout[-600:])); say.append(('bare runs', '' if not r2.returncode and run([exe]).stdout == '7a' else r2.stdout[-500:]))
    open(f'{p}/half.h', 'w').write('#include "notes.h"\nint f(const int *v COUNT(n), int n, const char *s);\n'); open(f'{p}/half.c', 'w').write('#include <string.h>\n#include "half.h"\nint f(const int *v, int n, const char *s) { return n ? v[0] + (int)strlen(s) : 0; }\n')
    r = run([X, 'half.c', '--notes', '-o', 'o3'], cwd=p); say.append(('half noted', '' if 'const char *s TEXT);' in open(f'{p}/o3/half.h').read() and 'TEXT' not in open(f'{p}/o3/half.c').read() and not run([X, 'o3/half.c', '--check'], cwd=p).returncode else r.stdout[-400:]))
    return say
def run(c, **k): return subprocess.run(c, capture_output=True, text=True, errors='replace', timeout=120, **k)
def one(X, d, name):
    fn, use, want = C[name]; a, b = f'{d}/{name}.c', f'{d}/{name}_notes.c'
    src = H + fn + '\nint main(void) { ' + use + ' return 0; }\n'
    with open(a, 'w', newline='') as f: f.write(src)
    r = run([X, a, '--notes', '-o', b])
    if r.returncode or not os.path.exists(b): return name, 'no copy: ' + r.stdout + r.stderr
    new = open(b).read()
    if want not in new: return name, 'other notes: ' + '\n'.join(l for l in new.splitlines() if ' f(' in l or '*f(' in l)[:300]
    plain = new.replace('#include "notes.h"\n', '', 1)
    plain = re.sub(r'TAKE\(([^()]*)\)', r'\1', plain).replace('*OWNED OPT COUNT(n) *', '**').replace('*OWNED OPT ', '*')
    for w in (' COUNT(', ' TEXT', ' OWNED', ' OPT', ' FROM('):
        while w in plain:
            i = plain.index(w); j = i + len(w)
            if w.endswith('('):
                deep = 1
                while deep: deep += (plain[j] == '(') - (plain[j] == ')'); j += 1
            plain = plain[:i] + plain[j:]
    if name not in ('noted', 'node', 'has_some') and plain != src: return name, 'more than notes changed'
    if name in ONLY: return name, ''
    exe, old = (f'{d}/{name}_{k}' + ('.exe' if os.name == 'nt' else '') for k in 'cp')
    r = run([X, b, '-o', exe])
    if r.returncode: return name, 'refused: ' + r.stdout[:400]
    include = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'include')
    r = run(['gcc', '-w', '-I', include, a, '-o', old])
    x, y = run([os.path.abspath(old)]), run([os.path.abspath(exe)])
    return name, '' if (x.returncode, x.stdout) == (y.returncode, y.stdout) and x.stdout else f'plain {x.returncode} {x.stdout!r}, crust {y.returncode} {y.stdout!r} {y.stderr!r}'
def main():
    X = os.path.abspath(tool.ready()); bad = 0
    with tempfile.TemporaryDirectory() as d:
        with ThreadPoolExecutor(8) as ex: out = list(ex.map(lambda n: one(X, d, n), C))
        a = f'{d}/sum.c'; was = open(a).read(); r = run([X, a, '--notes', '-o', a])
        out += project(X, d)
        os.makedirs(f'{d}/q'); r = run([X, a, '--notes', '-o', f'{d}/q/../sum.c']); out.append(('over itself by another name', '' if r.returncode and open(a).read() == was else 'the source was written over'))
        out.append(('over itself', '' if r.returncode and open(a).read() == was else 'the source was written over'))
    for n, why in out:
        if why: bad += 1; print('WRONG', n, why)
    print(len(out) - bad, 'of', len(out), 'right'); return bad > 0
if __name__ == '__main__': raise SystemExit(main())

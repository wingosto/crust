"""crust --notes: the guessed notes are the right ones, the copy is accepted, and it does what the program without notes does."""
import os, subprocess, sys, tempfile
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
}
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
    for w in (' COUNT(', ' TEXT', ' OWNED', ' OPT', ' FROM('):
        while w in plain:
            i = plain.index(w); j = i + len(w)
            if w.endswith('('):
                deep = 1
                while deep: deep += (plain[j] == '(') - (plain[j] == ')'); j += 1
            plain = plain[:i] + plain[j:]
    if name not in ('noted', 'node') and plain != src: return name, 'more than notes changed'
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
        out.append(('over itself', '' if r.returncode and open(a).read() == was else 'the source was written over'))
    for n, why in out:
        if why: bad += 1; print('WRONG', n, why)
    print(len(out) - bad, 'of', len(out), 'right'); return bad > 0
if __name__ == '__main__': raise SystemExit(main())

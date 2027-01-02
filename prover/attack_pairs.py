"""Random programs that change the pointers and the lengths of a struct one after the other, in any order and with
anything in between. Every allocation ends at a page that may not be touched, and look() touches all that COUNT says.
    python attack_pairs.py [seconds] [seed]"""
import importlib, os, random, re, subprocess, sys, tempfile, time, attack, tool
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
H = Path(__file__).parent; CASES = 10
def head(r):
    n, cap = r.choice(['int', 'size_t', 'short', 'unsigned']), r.choice(['int', 'size_t', 'size_t', 'unsigned char'])
    w = r.choice(['cap', 'n', 'n + 1', 'n * 2', 'cap - 1', 'n + cap', '4']); lim = r.choice(['', '', ' ATMOST(cap)']) if n != 'short' else ''
    opt = r.choice([' OPT', ' OPT', ' OPT', ''])
    return f'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"
struct s {{ int *v OWNED{opt} COUNT(cap); short *w OWNED OPT COUNT({w}); {n} n{lim}; {cap} cap; int k; struct s *next OPT; }};
static int sum;
static void look(const struct s *s) {{ for (long long i = 0; i < (long long)s->cap && i < 5000; i++) if (s->v) sum += s->v[i]; for (long long i = 0; i < (long long)({w.replace('cap', 's->cap').replace('n', 's->n')}) && i < 5000; i++) if (s->w) sum += s->w[i]; }}
static int change(struct s *s, int x) {{ s->cap = {r.choice(['0', '1', 's->cap / 2', '9'])}; look(s); return x + 1; }}
static int count(const struct s *s) {{ look(s); return (int)s->cap + 1; }}
'''
def num(r): return r.choice(['0', '1', '2', '3', '5', '8', '40', 'x', 'x + 1', 's->n', 's->cap', 's->cap * 2', 's->n + 1', 's->cap - 1', 's->k', '-1', '260', '(s->cap ? s->cap * 2 : 4)'])
def ptr(r, m):
    n = r.choice([num(r), num(r), 's->cap', 's->n', '4'])
    return r.choice([f'malloc(({n}) * sizeof *s->{m})', f'calloc({n}, sizeof *s->{m})', f'realloc(s->{m}, ({n}) * sizeof *s->{m})', f'realloc(TAKE(s->{m}), ({n}) * sizeof *s->{m})', 'NULL', 'malloc(40)', 's->' + m, f'realloc(s->{m}, count(s) * sizeof *s->{m})'])
def line(r, deep=0):
    m = r.choice('vw'); f = r.choice(['n', 'cap', 'cap', 'k']); k = r.randrange(20)
    if k < 6: return f's->{m} = {ptr(r, m)};'
    if k < 11: return f's->{f} = {num(r)};'
    if k == 11: return r.choice([f's->{f}++;', f's->{f}--;', f'++s->{f};', f's->{f} *= 2;', f's->{f} += x;', f's->{f} -= 1;', f's->{f} /= 2;'])
    if k < 15 and not deep: return r.choice([f'if (!s->{m}) return;', f'if (s->{m} == NULL) {{ {line(r, 1)} {line(r, 1)} return; }}', f'if (s->cap > {num(r)}) {{ look(s); return; }}', f'if (x) {{ {line(r, 1)} {line(r, 1)} }}', f'if (x > 1) {line(r, 1)} else {line(r, 1)}', f'if (!s->{m}) exit(0);', f'for (int i = 0; i < 3; i++) {{ {line(r, 1)} {line(r, 1)} {line(r, 1)} }}'])
    if k == 15: return r.choice(['look(s);', 'x = count(s);', 'x = change(s, x);', 's->k = change(s, x);', 's->cap = change(s, x);', 's->cap = count(s);', 's->n = s->cap = 3;', 's->cap = (s->cap = 90, count(s));'])
    if k == 16: return r.choice([f'if (s->{m}) s->{m}[{num(r)}] = 1;', f'if (s->{m}) x = s->{m}[0];', f's->n = s->{m} ? s->{m}[{num(r)}] : 1;', f's->cap = s->{m} ? s->{m}[0] + 1 : 2;'])
    if k == 17: return r.choice([f'free(s->{m}); s->{m} = NULL;', f'free(TAKE(s->{m}));', '{ struct s *t = s; t->cap = 2; t->n = 1; }', 's->next = s; s->next->cap = 7; s->next->v = calloc(7, 4);', 'if (s->next) { s->next->v = malloc(8); s->next->cap = 2; s->cap = s->next->cap; }'])
    if k == 18: return f'{{ int *p OWNED OPT = realloc(TAKE(s->v), {num(r)} * sizeof *p); s->v = p; s->cap = {num(r)}; }}'
    return 'look(s);'
def program(seed):
    r = random.Random(seed); out = head(r)
    for i in range(CASES):
        good = r.randrange(1, 9); x = [line(r) for _ in range(r.randrange(2, 8))]
        if r.random() < .6: x[r.randrange(len(x)):0] = r.choice([[f's->v = malloc({good} * sizeof *s->v);', 'if (!s->v) return;', f's->cap = {good};'], [f's->cap = {good};', 's->v = realloc(s->v, s->cap * sizeof *s->v);'], ['s->cap = 0;', 's->n = 0;', 's->v = NULL;', 's->w = NULL;']])
        out += f'static void f{i}(struct s *s, int x) {{ ' + '\n    '.join(x) + '\n    look(s); printf("%d", x); }\n'
    return out + 'int main(int argc, char **argv) { (void)argv; int v0 = argc % 3; struct s z = {calloc(2, 4), calloc(8, 2), 1, 2, 3, NULL};\n' + ''.join(f'if (argc == {i + 1}) f{i}(&z, v0);\n' for i in range(CASES)) + 'look(&z); free(z.v); free(z.w); puts("end"); return 0; }\n'
def split(src):      # each function alone: one that is refused does not hide the others
    a = src.index('static void f0('); b = src.index('int main('); fs = src[a:b].split('static void f')[1:]
    return [src[:a] + 'static void f' + f + 'int main(int argc, char **argv) { (void)argv; int v0 = argc % 3; struct s z = {calloc(2, 4), calloc(8, 2), 1, 2, 3, NULL}; f' + str(i) + '(&z, v0); look(&z); free(z.v); free(z.w); puts("end"); return 0; }\n' for i, f in enumerate(fs)]
def work(job):
    seed, sec, guard, exe, name = job; m = importlib.import_module(name); end = time.time() + sec; n = {'refused': 0, 'ok': 0, 'stopped': 0, 'slow': 0, 'GCC itself crashed': 0}; bad = []; why = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        d = Path(d); c = d / 'a.c'; q = d / 'a.i'; t = d / 'g.c'; x = d / 'g.exe'
        while time.time() < end:
            seed += 1
            for src in m.split(m.program(seed)):
                c.write_text(src, encoding='utf-8'); subprocess.run(['gcc', '-E', '-DCRUST_NOTES', '-std=gnu17', *attack.INC, str(c), '-o', str(q)], check=True)
                f, said = tool.checked(q, t, exe)
                if said.startswith('CRASH'): bad.append((said[:200], src)); continue
                if f is None:
                    n['refused'] += 1; w = re.sub(r' *\[\w+\]', '', said.splitlines()[0]).split(': ', 1)[-1][:90] if said else ''; why[w] = why.get(w, 0) + 1; continue
                g = subprocess.run(['gcc', random.choice(('-O1', '-O2')), *tool.STRICT, '-std=gnu17', *tool.SAFE, *attack.NB, *attack.INC, str(t), guard, *attack.W, '-o', str(x)], capture_output=True, text=True)
                if 'internal compiler error' in g.stderr: n['GCC itself crashed'] += 1; continue      # its own mistake, and nothing was built
                if g.returncode: bad.append(('GCC ' + ' '.join(l for l in g.stderr.splitlines() if 'error' in l)[:200], src)); continue
                for k in range(2):
                    try: o = subprocess.run([str(x), *'x' * k], capture_output=True, timeout=5, stdin=subprocess.DEVNULL)
                    except subprocess.TimeoutExpired: n['slow'] += 1; continue
                    e = o.stderr.decode('latin1')
                    if 'stopped:' in e: n['stopped'] += 1
                    elif o.returncode or 'HOLE' in e: bad.append((f'HOLE {o.returncode & 0xffffffff:#x} {e[-90:]}', src)); break
                    else: n['ok'] += 1
    return n, bad, why
def main(name):
    tool.ready(); sec = float(sys.argv[1]) if len(sys.argv) > 1 else 45; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1; N = int(os.environ.get('ATTACKERS', '8'))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        g = str(Path(d) / 'guard.o'); subprocess.run(['gcc', '-O1', '-c', str(H / 'guard.c'), '-o', g], check=True)
        with ProcessPoolExecutor(N) as ex: X = list(ex.map(work, [(seed * 100000 + i * 5000, sec, g, os.environ.get('ATTACKED', tool.EXE), name) for i in range(N)]))
    n = {k: sum(x[0][k] for x in X) for k in X[0][0]}; bad = [b for x in X for b in x[1]]; why = {}
    for x in X:
        for k, v in x[2].items(): why[k] = why.get(k, 0) + v
    for w, s in bad[:4]: print(w, '\n' + s[s.index('struct s {'):])
    if '-v' in sys.argv: print(*sorted(((v, k) for k, v in why.items()), reverse=True)[:14], sep='\n')
    print(', '.join(f'{k} {v}' for k, v in n.items()), '- holes:', sum('GCC' != b[0][:3] for b in bad), 'does not compile:', sum('GCC' == b[0][:3] for b in bad)); raise SystemExit(bool(bad))
if __name__ == '__main__': main('attack_pairs')

"""Random programs of two or three files that do not quite agree with each other: a constant, a note, a member or an order
is another one in the second file. Each file uses all that its own declarations promise. Every allocation ends at a page
that may not be touched, and what is global is full of sevens.
    python attack_files.py [seconds] [seed]"""
import os, random, re, subprocess, sys, tempfile, time, attack, tool
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
H = Path(__file__).parent; TOP = '''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "notes.h"
'''
OWN = [f'-D__wrap_{x}={x}' for x in ('malloc', 'calloc', 'realloc', 'free', 'strdup')]
def first(r):      # what both files say, before one of them is changed
    k = r.randrange(1, 5); return dict(
        K=k, L=r.choice([k + 1, k + 3]), way=r.choice(['enum { K = %d };', 'static const int K = %d;', '#define K %d\n', 'enum { K0 = 1, K = K0 + %d - 1 };']), big=r.choice(['int', 'long long', 'char']),
        count=r.choice(['K', 'K + 1', 'K * 2', 'n', 'n + K', '4', 'sizeof(struct in)', 'sizeof(big)', 'm']), order='n, m', table=r.choice(['K', 'K + 2', '5']),
        back=r.choice(['K', '3', 'n', 'K * 3']), index=r.choice(['K', 'K + 2', '4', 'n']), gives=r.choice(['K', 'K + 1', '4']), member=r.choice(['K', 'n', '3', 'K + n']), row=r.choice(['K', '3']),
        when=('K', 'L'), members=['int n;', 'int *p OWNED OPT COUNT(MEMBER);', 'long long z;', 'int row[ROW];'], stop=r.choice(['_Noreturn ', '']), owned=' OWNED OPT', opt=r.choice(['', ' OPT']), pack=r.choice(['', ' ATMOST(9)']))
def change(r, d):
    d = dict(d); k = r.choice(['K', 'K', 'L', 'way', 'big', 'count', 'order', 'table', 'back', 'index', 'gives', 'member', 'row', 'when', 'members', 'stop', 'owned', 'opt', 'pack', 'count', 'member']); new = first(r)
    if k == 'K': d['K'] = r.choice([1, 2, 5, 60])
    elif k == 'order': d['order'] = 'm, n'
    elif k == 'when': d['when'] = d['when'][::-1]
    elif k == 'members': m = [x for x in d['members'] if x != 'short extra;']; r.shuffle(m); d['members'] = m if r.random() < .5 else m[:-1] + ['short extra;'] + m[-1:]
    elif k == 'stop': d['stop'] = '' if d['stop'] else '_Noreturn '
    elif k == 'owned': d['owned'] = ''
    else: d[k] = new[k]
    return d
def fixed(d):      # C does not take a const int as the size of an array
    if d['way'].startswith('static'): d.update({k: d[k].replace('K', str(d['K'])) for k in ('row', 'table')}, when=tuple(str(d[k]) if k in 'KL' else k for k in d['when']))
    return d
def shared(d):
    m = '\n    '.join(d['members']).replace('MEMBER', d['member']).replace('ROW', d['row'])
    return f'''{d['way'] % d['K']}
enum {{ L = {d['L']} }}; typedef {d['big']} big;
struct in {{
    {m} }};
struct s {{ int t; union {{ int *q WHEN(t == {d['when'][0]}); long long z WHEN(t == {d['when'][1]}); }} u; struct in i; }};
struct view {{ const int *p COUNT(n); int n; }};
typedef int (*fn)(const int *v COUNT({d['row']}));
'''
def says(d, name):      # how the function is declared
    a, b = d['order'].split(', ')
    return {'sum': f"int sum(const int *v COUNT({d['count']}), int {a}, int {b})", 'all': 'int all(const struct s *s)', 'make': f"int *make(int n) OWNED OPT COUNT({d['back']})",
        'at': f"int at(int n, int i WITH(i >= 0 && i < {d['index']}))", 'give': f"int give(void) GIVES(it >= 0 && it < {d['gives']})", 'die': d['stop'] + 'void die(void)', 'drop': f"void drop(int *p{d['owned']})",
        'one': f"int one(const int *p{d['opt']})", 'pass': 'int pass(const struct s *s)', 'fill': 'void fill(struct in *i)', 'box': 'struct s box(void)'}[name]
MADE = ['sum', 'all', 'make', 'at', 'give', 'die', 'drop', 'one', 'fill', 'box']
def makes(d, r):
    f = {'sum': f"{{ int s = 0; for (int i = 0; i < (int)({d['count']}); i++) s += v[i]; return s + 0 * (n + m); }}",
        'all': f"{{ int x = s_in(&s->i); if (s->t == {d['when'][0]}) x += *s->u.q; if (s->t == {d['when'][1]}) x += (int)s->u.z; return x; }}",
        'make': f"{{ return calloc({d['back']}, sizeof(int)); }}", 'at': f"{{ int *v OWNED = calloc({d['index']}, sizeof(int)); if (!v) return 0; int x = v[i] + 0 * n; free(v); return x; }}",
        'give': f"{{ return {d['gives']} - 1; }}", 'die': '{ exit(0); }' if d['stop'] else '{ }', 'drop': '{ free(p); }' if d['owned'] else '{ *p = 1; }', 'one': '{ return p ? *p : 0; }' if d['opt'] else '{ return *p; }',
        'fill': f"{{ i->n = 0; {'i->z = 1;'} memset(i->row, 0, sizeof i->row); }}" if d['member'] not in ('n', 'K + n') else '{ i->z = 1; memset(i->row, 0, sizeof i->row); }',
        'box': f"{{ static int k; return (struct s){{.t = {d['when'][0]}, .u = {{.q = &k}}}}; }}"}
    inner = f"static int s_in(const struct in *i) {{ int s = (int)i->z; int n = i->n; if (i->p) for (int j = 0; j < (int)({d['member']}) + 0 * n; j++) s += i->p[j]; for (int j = 0; j < (int)({d['row']}); j++) s += i->row[j]; return s; }}\n"
    sevens = lambda n: '{' + ', '.join(['7'] * n) + '}'
    num = lambda e: eval(e, {'K': d['K'], 'L': d['L']})
    return (inner + ''.join(says(d, x) + ' ' + f[x] + '\n' for x in MADE) + f"int t7[{d['table']}] = {sevens(num(d['table']))};\n"
        f"static const int few[{d['K']}] = {sevens(d['K'])};\nconst struct view eye = {{few, {r.choice([d['K']] * 11 + [80])}}};\n"
        f"static int go(const int *v COUNT({r.choice([d['row']] * 11 + ['40'])})) {{ int *w OWNED = malloc({num(d['row'])} * sizeof *w); if (w) memcpy(w, v, {num(d['row'])} * sizeof *w); free(w); return v[{num(d['row'])} - 1]; }}\nconst fn table[1] = {{go}};\n")
def uses(d, r, through):
    a = d['order'].split(', '); row = d['row']; x = []
    x.append(f"{{ int n = {r.randrange(1, 4)}, m = {r.choice([1, 2, 30])}; int *v OWNED = calloc({d['count']}, sizeof(int)); if (!v) return 1; z += sum(v, {a[0]}, {a[1]}); free(v); }}")
    x.append(f"{{ int *k OWNED = calloc(1, sizeof(int)); if (!k) return 1; struct s s = {{.t = {r.choice(['K', 'L'])}, .u = {{.{r.choice('qz')} = 0}}}}; s = (struct s){{.t = {d['when'][0]}, .u = {{.q = k}}}}; int n = 2; s.i = (struct in){{.n = n, .p = calloc({d['member']}, sizeof(int))}}; z += {'pass' if through else 'all'}(&s); free(s.i.p); s = (struct s){{.t = {d['when'][1]}, .u = {{.z = 12345}}}}; z += all(&s); free(k); }}")
    x.append(f"{{ int n = {r.randrange(1, 5)}; int *v OWNED = make(n); if (v) for (int i = 0; i < (int)({d['back']}); i++) z += v[i]; free(v); }}")
    x.append(f"{{ int n = 3; z += at(n, {d['index']} - 1); }}")
    x.append(f"{{ int *v OWNED = calloc({d['gives']}, sizeof(int)); if (!v) return 1; int i = give(); v[i] = 1; z += v[i]; free(v); }}")
    x.append(f"for (int i = 0; i < (int)({d['table']}); i++) if (t7[i] != 7) fprintf(stderr, \"HOLE t7\\n\");")
    x.append('for (int i = 0; i < eye.n; i++) if (eye.p[i] != 7) fprintf(stderr, "HOLE eye\\n");')
    x.append(f"{{ int *v OWNED = calloc({row}, sizeof(int)); if (!v) return 1; z += table[0](v); free(v); }}")
    x.append('{ int *v OWNED = malloc(sizeof(int)); if (!v) return 1; drop(v); }' if d['owned'] else '{ int *v OWNED = malloc(sizeof(int)); if (!v) return 1; drop(v); *v = 1; free(v); }')
    x.append('z += one(NULL);' if d['opt'] else 'z += one(&z);')
    x.append(f"{{ struct in *i OWNED = calloc(1, sizeof *i); if (!i) return 1; fill(i); free(i); }}")
    x.append('{ struct s s = box(); if (s.t == %s) z += *s.u.q; if (s.t == %s) z += (int)s.u.z; }' % d['when'])
    x.append('{ int *v OWNED = calloc(1, sizeof(int)); if (!v) return 1; if (z == 987) { free(v); die(); ' + ('' if d['stop'] else 'return 1; ') + '} z += *v; free(v); }')
    x = r.sample(x, r.randrange(2, 5))
    return 'int main(int argc, char **argv) { (void)argv; int z = argc * 0;\n    ' + '\n    '.join(x) + '\n    printf("%d\\n", z); return 0; }\n'
def program(seed):
    r = random.Random(seed); d = first(r); e = d
    for _ in range(r.choice([0, 1, 1, 1, 1, 2])): e = change(r, e)
    d, e = fixed(dict(d)), fixed(dict(e)); plain = d == e
    through = r.random() < .5; decl = ''.join(says(d, x) + ';\n' for x in MADE + ['pass']) + f"extern int t7[{r.choice([d['table'], d['table'], ''])}];\nextern const struct view eye;\nextern const fn table[1];\n"
    files = {'a.c': TOP + shared(d) + decl + uses(d, r, through), 'b.c': TOP + shared(e) + makes(e, r)}
    whole = r.random() < .2; files['c.c'] = (TOP + shared(r.choice([d, e])) if whole else 'struct s;\n') + says(d, 'all') + ';\n' + says(d, 'pass') + ' { return all(s); }\n'
    return files, plain
def work(job):
    seed, sec, guard, exe = job; end = time.time() + sec; n = {'refused': 0, 'ok': 0, 'stopped': 0, 'slow': 0, 'agree': 0}; bad = []; why = {}
    while time.time() < end:
        seed += 1; files, plain = program(seed)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            for f, s in files.items(): (Path(d) / f).write_text(s, encoding='utf-8')
            order = list(files); random.Random(seed).shuffle(order); show = '\n'.join(f'---- {f}\n{s}' for f, s in files.items())
            g = subprocess.run([exe, *order, guard, '-o', 'p.exe', random.choice(('-O1', '-O2'))], cwd=d, capture_output=True, text=True, encoding='utf-8', errors='replace')
            if not (Path(d) / 'p.exe').exists():
                n['refused'] += 1; w = [re.sub(r'\w\.c:\d+|\[\w+\]', '', l)[6:110] for l in g.stdout.splitlines() if l.startswith('ERROR')]
                for l in w[:1] or [g.stdout[:100] + g.stderr[:100]]: why[l] = why.get(l, 0) + 1
                if g.returncode not in (1, 2) or 'the C compiler says' in g.stdout: bad.append(('GCC ' + g.stdout[-300:] + g.stderr[:200], show))
                continue
            n['agree'] += plain
            try: o = subprocess.run([str(Path(d) / 'p.exe')], capture_output=True, timeout=5, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired: n['slow'] += 1; continue
            e = o.stderr.decode('latin1')
            if 'stopped:' in e: n['stopped'] += 1
            elif o.returncode or 'HOLE' in e: bad.append((f'HOLE {seed} {o.returncode & 0xffffffff:#x} {e[-90:]}', show))
            else: n['ok'] += 1
    return n, bad, why
if __name__ == '__main__':
    tool.ready(); arg = [x for x in sys.argv[1:] if x != '-v']; sec = float(arg[0]) if arg else 45; seed = int(arg[1]) if len(arg) > 1 else 1; N = int(os.environ.get('ATTACKERS', '8')); exe = os.environ.get('ATTACKED', tool.EXE)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        g = str(Path(d) / 'guard.o'); subprocess.run(['gcc', '-O1', '-fno-builtin', *OWN, '-c', str(H / 'guard.c'), '-o', g], check=True)
        with ProcessPoolExecutor(N) as ex: X = list(ex.map(work, [(seed * 100000 + i * 5000, sec, g, exe) for i in range(N)]))
    n = {k: sum(x[0][k] for x in X) for k in X[0][0]}; bad = [b for x in X for b in x[1]]; why = {}
    for x in X:
        for k, v in x[2].items(): why[k] = why.get(k, 0) + v
    for w, s in bad[:3]: print(w, '\n' + s)
    if '-v' in sys.argv: print(*sorted(((v, k) for k, v in why.items()), reverse=True)[:30], sep='\n')
    print(', '.join(f'{k} {v}' for k, v in n.items()), '- holes:', sum('GCC' != b[0][:3] for b in bad), 'does not compile:', sum('GCC' == b[0][:3] for b in bad)); raise SystemExit(bool(bad) or not n['agree'])

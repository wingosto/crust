"""Random programs around what a function says of its result: COUNT, GIVES, BELOW and WITH, with arguments that the
call itself changes, and numbers that become smaller or change their sign on the way in. The program knows what is
really there and says so before every access. python attack_results.py [seconds] [seed]"""
import re, sys, os, random, subprocess, tempfile, time, tool
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).parent
HEAD = '''#include <stdio.h>
#include <stdlib.h>
#include "notes.h"
static size_t real; static int cell; static int area[64];
struct two { int a; short b; size_t c; unsigned char d; };
struct room { int mem[64]; size_t used; };
struct grown { int *p FROM(from) COUNT(cap); size_t n ATMOST(cap), cap; struct room *from; };
static void say(long long i) { printf("at %lld of %lld\\n", i, (long long)real); fflush(stdout); }
static int *more(struct room *r, size_t *cap, size_t n, int less) FROM(r) COUNT(*cap) UNSAFE { real = n; *cap = n + (size_t)less; return r->mem; }
'''
KINDS = ['int', 'short', 'unsigned char', 'signed char', 'size_t', 'long long', 'unsigned', 'unsigned short']
def expr(r, n):
    return r.choice([n, n, n, f'{n} + 1', f'{n} * 2', f'{n} - 1', f'({n} - 5) / 2', f'{n} / 2', f'{n} > 100 ? 40 : 2', f'({n} - 3) * 1u', f'{n} & 63', f'sizeof(int) * {n}'])
def number(r): return r.choice(['0', '1', '3', '3', '5', '7', '7', '20', '40', '3u', '3LL', '-1', '-2', '250', '255', '256 + 3', '65535', '65536 + 4', '65536LL * 65536 + 3', '40000'])
def place(r):      # (declarations, the argument, how something else may reach it)
    k, v = r.choice(KINDS), number(r)
    return r.choice([(f'{k} v = {v};', 'v', '&v' if k == 'int' else None), (f'{k} v = {v};', 'v + 0', None), ('', v, None), (f'struct two s = {{{v}, 3, 4, 5}};', 's.a', '&s.a'), (f'struct two s = {{3, {v}, 4, 5}}; ', r.choice(['s.b', 's.d', 's.a', 's.b + s.a']), '&s.a'),
        (f'struct two s = {{0}}, *t = &s; t->c = {v}; t->a = {number(r)};', r.choice(['t->c', 't->a', '(t->a)', 't->a - 1']), '&t->a'), (f'cell = {v};', r.choice(['cell', 'cell + 1', '(short)cell']), '&cell'), (f'int w[2] = {{{v}, 3}}; int j = 0;', r.choice(['w[j]', 'w[0]', 'w[1]', '*w']), r.choice(['&w[0]', '&j', '&w[1]']))])
def case(r, i):
    k, e, (pre, arg, other) = r.choice(KINDS), expr(r, 'n'), place(r); write = r.choice(['*q = 1;', '*q = 30000;', '*q = 0;', '(void)q;', '*q = -1;']); own = r.choice(['', '', '', 'n = 2;', 'int *z = &n; *z = 2;' if k == 'int' else '', f'if (n > 50) {write}'])
    other = other if other and r.random() < .8 else '&cell'; at = r.choice(['0', '1', '2', '3', '4', '7', '9', '40', '1000', '70000', '1000000']); how = r.randrange(6); pre = pre + ' int here = ' + at + ';'
    if how < 2:
        note = r.choice(['', '', ' GIVES(it != 0 && it[0] == 0)', ' GIVES(it == 0 || n > 2)', f' GIVES(it == 0 || ({e}) > 0)']); get = r.choice([f'int *p OWNED OPT = {{}};', 'int *p OWNED OPT = 0; p = {};', 'int *p OWNED OPT = here ? {} : 0;']).replace('{}', f'mk{i}({arg}, {other})')
        return f'static int *mk{i}({k} n, int *q) OWNED OPT COUNT({e}){note} {{ {own} real = (size_t)({e}); {write} int *m OWNED OPT = calloc((size_t)({e}) > 100000 ? 0 : 1, 8); free(m); return calloc({e}, sizeof(int)); }}\n', f'{pre} {get} if (p) {{ say(here); area[0] = p[here]; puts("read"); }} free(p);'
    if how == 2:
        to = r.choice(KINDS); say = r.choice(['it < n', 'it >= 0 && it < n', f'it <= ({e})', 'it == n', 'it >= n', 'it < 64', 'it >= 0 && it < 64'])
        return f'static {to} low{i}({k} n, int *q) GIVES({say}) {{ {own} {write} return {r.choice(["n", "n - 1", "n / 2", "3", "0", "(n - 5) / 2", "900"])}; }}\n', f'{pre} {r.choice(KINDS)} g = low{i}({arg}, {other}); real = 64; say((long long)g); area[1] = area[g]; puts("read");' + (f' if (g < {arg}) puts("less");' if r.random() < .5 else '')
    if how == 3:
        real = r.choice(['', 'n = n;']); t = r.randrange(1, 60)
        return f'static int get{i}(int *p COUNT({e}), {k} n, int i) {{ {real} return p[i]; }}\n', f'{pre} int *p OWNED OPT = calloc({t}, 4); real = {t}; if (p) {{ say(here); area[0] = get{i}(p, {arg}, here); puts("read"); }} free(p);'
    if how == 4:
        below = r.random() < .6; note = f'BELOW({e})' if below else f'WITH(i >= 0 && i < ({e}))'; z = r.choice(KINDS); num = number(r)
        holds = re.sub(r'\bn\b', 'zn', re.sub(r'\bi\b', 'zi', f'i < ({e})' if below else f'i >= 0 && i < ({e})'))      # worked out by the program itself, with the numbers as the function gets them
        return f'static int in{i}({z} i {note}, {k} n, int *q) {{ puts("in"); {write} real = 64; if ((long long)({e}) > 64) return n > 0; say(i); int x = area[i]; puts("read"); return x; }}\n', f'{pre} {{ {z} zi = ({z})({arg}); {k} zn = ({k})({num}); if (!({holds})) puts("no"); }} area[2] = in{i}({arg}, {num}, {other});'
    n = r.randrange(1, 40); less = r.choice([0, 0, 0, -1, -2]) if n > 2 else 0; m = r.choice(['', f'g.n = 1;', ])
    return '', f'static struct room big; struct grown g = {{big.mem, 0, 4, &big}}; {m} int here = {at}; g.p = more(g.from, &g.cap, {n}, {less}); g.n = g.cap; say(here); g.p[here] = 5; puts("read");'
def program(seed):
    r = random.Random(seed); cs = [case(r, i) for i in range(2)]
    return HEAD + ''.join(f for f, _ in cs) + 'int main(int argc, char **argv) { (void)argv;\n' + ''.join(f'if (argc == {i + 1}) {{ {b} }}\n' for i, (_, b) in enumerate(cs)) + 'puts("end"); return 0; }\n'
def run(seed):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        c = Path(d) / 'a.c'; x = Path(d) / 'a.exe'; c.write_text(program(seed), encoding='utf-8')
        b = tool.limited([tool.EXE, str(c), '-o', str(x), '-O2', '-w'])
        if not x.exists(): return ('refused' if 'NOT SAFE' in b.stdout and not b.stderr else 'broken'), seed, (b.stdout + b.stderr)[-1500:]
        out = 'ok'
        for i in range(2):
            try: q = subprocess.run([str(x), *'x' * i], capture_output=True, text=True, errors='replace', timeout=20)
            except subprocess.TimeoutExpired: return 'hole', seed, 'never ends'
            at = None; no = 0
            for l in q.stdout.splitlines():
                no |= l == 'no'
                if l == 'in' and no: return 'hole', seed, f'case {i}: a promise that does not hold'
                if l.startswith('at '): at = [int(z) for z in l.split()[1::2]]
                if l == 'read' and at and not 0 <= at[0] < at[1] % (1 << 64): return 'hole', seed, f'case {i}: {at}'
            stopped = 'stopped:' in q.stdout + q.stderr
            if q.returncode and not stopped: return 'hole', seed, f'case {i}: exit {q.returncode} {q.stdout[-200:]}'
            if stopped: out = 'stopped'
        return out, seed, ''
if __name__ == '__main__':
    tool.ready()
    sec = float(sys.argv[1]) if len(sys.argv) > 1 else 45; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1; t0 = time.time(); n = {}; bad = []
    with ThreadPoolExecutor(min(12, os.cpu_count() or 4)) as ex:
        while time.time() - t0 < sec:
            for what, s, why in ex.map(run, range(seed, seed + 48)):
                n[what] = n.get(what, 0) + 1
                if what in ('hole', 'broken'): bad.append((what, s, why))
            seed += 48
    for w, s, why in bad[:6]: print(w.upper(), s, why); print(program(s)[len(HEAD):])
    print(sum(n.values()), 'programs:', ', '.join(f'{k} {v}' for k, v in sorted(n.items())), f'- holes: {n.get("hole", 0)}, {time.time() - t0:.0f} s'); raise SystemExit(bool(bad))

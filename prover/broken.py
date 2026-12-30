"""crust against programs that are wrong on purpose. First the samples, where it has to say exactly what is in the .txt next to them.
Then programs broken at random: it may never crash or hang, and has to say the same whether GCC or crust itself built it.
    python broken.py [seconds] [seed]        python broken.py -w writes the .txt files anew"""
import os, random, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tool
H = Path(__file__).parent; PLAIN = ['-U_FORTIFY_SOURCE', '-D_FORTIFY_SOURCE=0', '-D__NO_CTYPE']
WORDS = [*'( ) [ ] { } , ; : . ... -> ? = += - * & && || == < << ! ~ ++ -- 0 1 010 0x1Fu 1.5e+3 if else while for do switch case default break continue goto return sizeof struct union enum typedef static extern const volatile int char unsigned long float double void _Bool _Atomic __owned__ __opt__ __text__ __count__( __from__( __into__( __with__( __gives__( __atmost__( __below__( __when__( __guarded__( __unsafe__ __stays__ __ends__ __take__( __gone__( malloc free realloc memcpy strlen printf main # @ \\'.split(' '), "'a'", '"s"', '"\\""', 'L"x"', "'", '"', '\n', '\n# 1 "y.h"\n', '\n#pragma x\n', '/', '99999999999999999999', '\x01', '\xe9']
TOK = re.compile(r'''\s+|(\.?\d(?:[eEpP][+-]|[\w.])*|L?"(?:\\.|[^"\\])*"|L?'(?:\\.|[^'\\])*'|[A-Za-z_]\w*|\.\.\.|<<=|>>=|->|\+\+|--|<<|>>|[<>=!]=|&&|\|\||[-+*/%&|^]=|.)''', re.S | re.A)
def words(s): return [m.span() for m in TOK.finditer(s) if m[1]]
def mutate(text, rnd):
    lines = text.split('\n'); lo = max((i for i, l in enumerate(lines) if l.startswith('# ') and ' 3' in l and '<' not in l), default=0); cut = '\n'.join(lines[:lo]); body = '\n'.join(lines[lo:]); t = words(body)
    for _ in range(rnd.choice((1, 1, 2, 3, 6))):
        if len(t) < 4: break
        i, j = sorted(rnd.sample(range(len(t)), 2)); (a, b), (c, d) = t[i], t[j]; w = rnd.choice(WORDS)
        body = rnd.choice((body[:a] + body[b:], body[:a] + w + body[b:], body[:a] + w + ' ' + body[a:], body[:a] + body[c:d] + body[b:c] + body[a:b] + body[d:], body[:b] + ' ' + body[a:b] + body[b:], body[:a] + body[d:] if j - i < 12 else body[:c] + body[a:b] + body[d:])); t = words(body)
        if rnd.random() < .01 and t: body = body[:t[-1][0]]
    return cut + '\n' + body
def preprocess(q, d):
    if q.suffix == '.i': return q
    z = Path(d) / f'{q.stem}.i'; r = subprocess.run(['gcc', '-E', '-DCRUST_NOTES', *PLAIN, '-std=gnu17', *tool.INC, '-I', str(H.parent / 'include' / 'crust'), '-I', str(H.parent / 'src'), str(q), '-o', str(z)], capture_output=True, text=True); return z if not r.returncode else None
def said(exe, z, out):
    try: text, s = tool.checked(z, out, exe)
    except subprocess.TimeoutExpired: return 'CRASH hangs'
    return s if s.startswith('CRASH') else s + (text or '')
def errors(s): return sorted(re.sub(r'^C:\\dir\\|(has no source here|is not made in any file given).*', lambda m: m[1] or '', l[6:]) for l in s.split('\nNOT SAFE')[0].split('\n') if l.startswith('ERROR '))
if __name__ == '__main__':
    T0 = time.time(); exe = tool.ready(); write = sys.argv[1:] == ['-w']; sec = float(sys.argv[1]) if len(sys.argv) > 1 and not write else 40; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1; bad = 0
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        plain = tool.altered(Path(d) / 'plain')
        S = sorted((H / 'samples').glob('*.[ci]')); I = list(ex.map(lambda q: preprocess(q, d), S))
        for q, s in zip(S, ex.map(lambda x: said(exe, x[1], Path(d) / f'{x[0].stem}.out.c'), zip(S, I))):
            t = q.with_suffix('.txt'); got = [s[:300]] if s.startswith('CRASH') else errors(s)
            if write: t.write_text('\n'.join(got) + '\n', encoding='utf-8', newline='\n'); continue
            want = t.read_text(encoding='utf-8').strip('\n').split('\n'); got = got or ['']
            if got != want: bad += 1; print('WRONG', q.name); print('\n'.join(f'   {k} {l[:300]}' for k, x, y in (('new ', got, want), ('gone', want, got)) for l in [l for l in x if l not in y][:4]))
        print(f'{len(S) - bad} of {len(S)} samples right')
        G = [q for q in I if q] + [z for z in ex.map(lambda q: preprocess(q, d), [*(H / 'programs').glob('*.c'), H.parent / 'src' / 'crust.c']) if z]; src = [q.read_bytes().decode('latin-1').replace('\r\n', '\n') for q in G]; small = [x for x in src if len(x) < 400000]; end = time.time() + sec
        def one(k):
            rnd = random.Random(seed * 1000003 + k); z = Path(d) / f'r{k}.i'; text = mutate(rnd.choice(small), rnd); z.write_bytes(text.encode('latin-1', 'replace')); a, b = said(exe, z, Path(d) / f'a{k}.c'), said(plain, z, Path(d) / f'b{k}.c'); [x.unlink(missing_ok=True) for x in (z, Path(d) / f'a{k}.c', Path(d) / f'b{k}.c')]
            return None if a == b and 'CRASH' not in a else (text, a[:300], b[:300])
        n = 0; wrong = []
        while time.time() < end and not write and not wrong: wrong = [x for x in ex.map(one, range(n, n + 200)) if x]; n += 200
        (H / 'holes').mkdir(exist_ok=True)
        for i, (t, a, b) in enumerate(wrong[:4]): (H / 'holes' / f'broken_{seed}_{i}.i').write_bytes(t.encode('latin-1', 'replace')); print('WRONG', f'holes/broken_{seed}_{i}.i', a, '\n   GCC built it:', b)
        print(f'{n} programs broken at random, {len(wrong)} wrong, {time.time() - T0:.0f} s')
    raise SystemExit(bool(bad or wrong))

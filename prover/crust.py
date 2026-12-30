"""Safe C: compiles C with notes. Ownership and borrowing are proved or refused; an index, a null pointer or a length that
GCC cannot prove is checked when the program runs, and stops it with a message, as Rust does.

    python crust.py a.c b.c -o program.exe [gcc flags]      build
    python crust.py a.c -c -o a.o                           one file of a program that is built in another way
    python crust.py a.c --check                             only say what is wrong and which checks stay
"""
import os, re, subprocess, sys, tempfile
os.environ['CRUST_RUN'] = '1'
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
import strict2, prover
import threads as TH
from strict2 import norm

FLAGS = r'-(O[0123sz]|std=(gnu|c)\w+|[IDU].+|W(?!l,|a,|p,)[\w=+-]*|w|g\w*|pedantic|pipe|s|static|m(arch|tune|cpu)=[\w.+-]+|m(sse|avx|bmi|popcnt|fma|lzcnt)[\w.]*|flto(=\w+)?|fno-lto|funroll-loops|fno-tree-vectorize|f(no-)?omit-frame-pointer|fPI[CE]|fstack-protector[\w-]*|fcf-protection\S*|fprofile-(use|generate)\S*)'      # the others could take promises away
# ivopts: GCC 16.1 can delete a bounds check there, see gcc_ivopts_bug.c
SAFE = ['-fwrapv', '-fno-strict-aliasing', '-ftrivial-auto-var-init=zero', '-fno-delete-null-pointer-checks', '-fno-aggressive-loop-optimizations', '-fno-ivopts', '-fsanitize=float-cast-overflow,bool', '-fsanitize-trap=float-cast-overflow,bool'] + ([] if os.name == 'nt' else ['-fstack-clash-protection'])
# GCC 13 and older only warn about these, and so do newer ones with -std=gnu89 or -Wno-...: a function that is not declared would return an int, also when it is a pointer
STRICT = [f'-Werror={x}' for x in ('implicit-function-declaration', 'implicit-int', 'int-conversion', 'incompatible-pointer-types')]
SPECIAL = {'each', 'fixed', 'unique', 'adds', 'fills', 'budget', 'deep', 'in', 'after', 'keeps'}
STOP = '''#define CRUST_TEXT2_(x) #x
#define CRUST_TEXT_(x) CRUST_TEXT2_(x)
extern int crust_flush_(void *) __asm__(CRUST_TEXT_(__USER_LABEL_PREFIX__) "fflush"); extern int crust_write_(int, const void *, __SIZE_TYPE__) __asm__(CRUST_TEXT_(__USER_LABEL_PREFIX__) "write");
__attribute__((noreturn, cold, noinline, unused)) static void crust_stop(const char *m) { crust_flush_((void *)0); crust_write_(2, "stopped: ", 9); crust_write_(2, m, __builtin_strlen(m)); crust_write_(2, "\\n", 1); __builtin_abort(); }
'''
WHY = {'par': 'two jobs lead to the same memory, and one of them can write it', 'call': 'a call through a null function pointer', 'over': 'text written over itself', 'at': 'index out of bounds, or a null pointer', 'amp': 'pointer past the end', 'add': 'pointer past the end', 'whole': 'null pointer', 'when': 'WHEN does not hold', 'div': 'division by zero, or a shift too far',
       'post': 'more than ATMOST', 'setmax': 'more than ATMOST', 'fitmax': 'more than ATMOST', 'fit': 'fewer elements than COUNT says', 'arg': 'fewer elements than the function needs, or a null pointer', 'with': 'WITH does not hold',
       'below': 'BELOW does not hold', 'gives': 'GIVES does not hold', 'retlen': 'returns fewer elements than COUNT says, or null', 'str': 'text without a zero at its end'}

def full(u, t, all_):
    """All that a type says, so that two files that share something can be compared. The structs in it go into all_, once each."""
    r = u.real(t); notes = {k: v for q in TH.over(u, t) for k, v in q.notes.items()}
    def show(v): return repr(norm(('num', str(u.enum[v[1]])) if v[0] == 'id' and v[1] in u.enum else v)) if isinstance(v, tuple) else ''
    n = r.n and (u.fold(r.n) if u.fold(r.n) is not None else show(r.n)); head = (r.kind, r.const, n, tuple(sorted((k, show(v)) for k, v in notes.items() if k not in ('unsafe', 'static'))))
    if r.kind in ('ptr', 'arr', 'func'): return head + (full(u, r.to, all_),)
    if r.kind == 'fn': return head + (tuple(full(u, q, all_) for _, q in r.params or []), full(u, r.to, all_))
    if r.kind in ('struct', 'union') and r.text in u.structs:
        inside = lambda: tuple((m, full(u, q, all_)) for m, q in u.structs[r.text].items())
        if r.text.startswith('<'): return head + ('<>', inside())
        if r.text not in all_: all_[r.text] = None; all_[r.text] = inside()
    return head + (r.text,)
def whole(u, t): all_ = {}; return full(u, t, all_), all_
def fit(a, b): return agree(a[0], b[0]) and all(agree(a[1][n], b[1][n]) for n in a[1].keys() & b[1].keys())
def agree(a, b):
    """Two of them are the same; an array without a size says less, but nothing else."""
    if isinstance(a, tuple) and isinstance(b, tuple):
        if a[:1] == b[:1] == ('arr',) and (a[2] is None or b[2] is None): return agree(a[4], b[4])
        return len(a) == len(b) and all(map(agree, a, b))
    return a == b
def sig(u, f):
    t = f['t']; notes = lambda n: sorted((k, repr(norm(v)) if isinstance(v, tuple) else '') for k, v in n.items() if k != 'unsafe')
    return repr([(repr(norm(u.real(q))), notes(q.notes)) for _, q in t.params] + [repr(norm(u.real(t.to))), notes(t.notes)])
def special(u):
    def has(t): return SPECIAL & set(t.notes)
    return bool(u.sums) or any(has(f['t']) or any(has(q) for _, q in f['t'].params) for f in u.fns.values() if f['body']) or any(has(q) for z in u.structs.values() for q in z.values())

def read(job):
    """One file: its C with checks, what is wrong, what is trusted."""
    path, flags, *more = job; path = Path(path); ready, touch = (*more, None, None)[:2]
    try: text, errors, u, done = strict2.convert(path, flags, ready=ready, touch=touch or ())
    except strict2.Refuse as x: return {'path': path, 'errors': [str(x)], 'trusted': [], 'needs': {}, 'has': {}, 'log': {}, 'voids': ()}
    except SystemExit as x: return {'path': path, 'errors': ['the C compiler says: ' + str(x)[-1500:]], 'trusted': [], 'needs': {}, 'has': {}, 'log': {}, 'voids': ()}
    out = {'path': path, 'errors': errors, 'text': text, 'log': {}, 'proved': set(), 'trusted': [f'{n}() in {path.name}: UNSAFE' for n in u.trusted], 'needs': {}, 'has': {n: sig(u, f) for n, f in u.fns.items() if f['body']}, 'unsafe': set(u.trusted), 'touch': u.touch, 'loose': u.loose, 'race': u.race, 'calls': u.calls, 'workers': u.workers,
           'globals': {n: whole(u, u.globals[n]) for n in u.inside_}, 'outside': {n: whole(u, u.globals[n]) for n in u.outside - u.inside_}, 'forms': {n: whole(u, f['t']) for n, f in u.fns.items() if n in u.used or f['body']}}
    if errors: return out
    out['borrows'] = u.borrows; out['regrown'] = u.regrown; voids = {n for n in u.used if not u.fns[n]['body'] and 'from' in u.fns[n]['t'].notes and u.real(u.real(u.fns[n]['t'].to).to).kind == 'void'}; out['voids'] = voids
    for n in sorted(u.regrown & u.borrows): errors.append(f'{path.name}: {n}() only lends its memory, so a struct cannot keep it')
    for n in sorted(u.used):
        if u.fns[n]['body']: continue
        if 'unsafe' in u.fns[n]['t'].notes: out['trusted'].append(f'{n}(), used in {path.name}: UNSAFE')
        else: out['needs'][n] = sig(u, u.fns[n])
    names = sorted(n for n in done if n not in u.refused); hard = names if special(u) else [n for n in names if n in u.hard]
    ok, stopped = {}, []
    if hard:
        prover.U_ = (text, errors, u, done); u.sizes = {}
        for n in hard:
            why = []
            for fine in (False, True):
                try: _, res, _, w, _ = prover.work((n, fine))
                except (KeyError, AttributeError, TypeError, ValueError, IndexError, AssertionError) as x: res, w = {}, f'{path.name}: the prover does not understand this'
                why.append(w)
                for k, v in res.items(): ok[k] = ok.get(k, False) or v
            if all(why): out['errors'].append(f'{why[0]}  [{n}: this has to be proved, and the prover stops here]')
        asked = {v[-1] for v in u.log.values()}
        for k, v in sorted(ok.items(), key=str):
            if v or k[2] not in hard: continue
            if k[3] in ('grows', 'regrow', 'each', 'fills', 'fixed', 'set', 'adds', 'after') or k not in asked and k[3] not in ('inner', 'elem', 'whole'): out['errors'].append(f'{k[0]}:{k[1]}: ' + {'grows': 'may get smaller, against GROWS', 'regrow': 'the new memory and its length may not fit together', 'each': 'values may not be below what EACH says'}.get(k[3], f'a promise ({k[3]}) that is not proved') + f'  [{k[2]}]')
    for k in sorted(u.ours):
        v = u.log[k]
        if ok.get(v[-1]): out['proved'].add(k)          # asked of the prover alone, never a check
        else: out['errors'].append(f'{v[0]}:{v[1]}: {v[4]}: not proved  [{v[2]}]')
    out['log'] = {k: (v[0], v[1], v[2], v[-1][3] if v[-1] else 'end', re.sub(r'\s+', ' ', v[4])) for k, v in u.log.items()}
    return out

def message(v): return f'{v[0]}:{v[1]}: {WHY.get(v[3], "the end of a function that never returns")} [{v[2]}]'
def gcc(args): return subprocess.run(['gcc', *args], capture_output=True, text=True, encoding='utf-8')
def compile_(job):
    f, d, flags, make = job; flags = [x for x in flags if x[:2] not in ('-D', '-U')]      # used already
    stem = Path(d) / f"{f['path'].stem}_{abs(hash(str(f['path'])))}"
    def source(kind):
        z = [f'#define fail_{k}() ((void)0)' if k in f['proved'] else f'#define fail_{k}() crust_stop("{message(v)}")' if kind == 'run' else f'#define fail_{k}() ({{ extern __attribute__((noreturn, cold, error("unproved"))) void left_{k}(void); left_{k}(); }})' for k, v in f['log'].items()]
        q = Path(f'{stem}.{kind}.c'); q.write_text('#define CRUST\ntypedef __SIZE_TYPE__ size_t;\nvoid *calloc(__SIZE_TYPE__, __SIZE_TYPE__);\n' + STOP + '\n'.join(z) + '\n' + f['text'], encoding='utf-8', newline='\n'); return str(q)
    r = gcc(['-c', *(x for x in flags if x[:2] not in ('-w', '-W')), *SAFE, *STRICT, '-Werror=format', '-Wno-format-truncation', '-Wno-format-overflow', '-Wno-format-zero-length', '-Wno-format-extra-args', '-fmax-errors=0', source('list'), '-o', f'{stem}.l.o']); left = {int(x) for x in re.findall(r"call to '?.?left_(\d+)", r.stderr)}
    real = [l for l in r.stderr.splitlines() if re.search(r'error: ', l) and not re.match(r'\s*\d*\s*\|', l) and not re.search(r"call to '?.?left_\d+", l)]
    if real or r.returncode and not left: return None, left, '\n'.join(real)[:3000] or r.stderr[-3000:]
    if not make: return None, left, ''
    r = gcc(['-c', *flags, *SAFE, source('run'), '-o', f'{stem}.o']); return (f'{stem}.o' if not r.returncode else None), left, r.stderr[-3000:] if r.returncode else ''

def races(fs):
    """What threads run may only name what threads may share: over all files together."""
    calls, race, out = {}, {}, []
    for f in fs:
        for n, c in f.get('calls', {}).items(): calls.setdefault(n, set()).update(c)
        for n, m in f.get('race', {}).items():
            if m: race.setdefault(n, m)
    for f in fs:
        for w, at in f.get('workers', {}).items():
            seen, todo = {w}, [(w, w)]
            while todo:
                n, way = todo.pop()
                if n in race: out.append(f'{at[0]}:{at[1]}: threads run {way}(), which {race[n]}')
                for m in sorted(calls.get(n, ())):
                    if m not in seen: seen.add(m); todo.append((m, f'{way}() -> {m}'))
    return out
def build(files, out, flags, link=()):
    """(errors, checks left, trusted, number of questions)"""
    jobs = [(f, flags) for f in files]
    if len(files) > 1:
        with ProcessPoolExecutor(min(6, len(files))) as ex:
            fs = list(ex.map(read, jobs))
            while True:                                      # who can reach the globals that own memory, over all files together
                all_ = set().union(*(f.get('touch', ()) for f in fs))
                again = [i for i, f in enumerate(fs) if (set(f['needs']) & all_ or all_ and f.get('loose')) and not all_ <= f['touch']]
                if not again: break
                for i, f in zip(again, ex.map(read, [(*jobs[i], None, all_) for i in again])): fs[i] = f
    else: fs = [read(j) for j in jobs]
    errors = [e for f in fs for e in f['errors']]; trusted = [t for f in fs for t in f['trusted']]; has = {}
    for f in fs: has.update(f['has'])
    for f in fs:
        for n, s in f['needs'].items():
            if n in f.get('voids', ()) and any(n in g.get('borrows', ()) for g in fs): errors.append(f"{f['path'].name}: {n}() lends memory as void *: give it a type")
            if n not in has: errors.append(f"{f['path'].name}: {n}() has no source here: give its file too, or write UNSAFE after its declaration to trust it")
            elif has[n] != s: errors.append(f"{f['path'].name}: {n}() is declared with other notes than where it is made")
    made, forms = {}, {}
    for f in fs:
        for n, t in f.get('globals', {}).items():
            if n in made and not fit(made[n], t): errors.append(f"{f['path'].name}: {n} is declared in another way than in another file")
            made.setdefault(n, t)
        for n, t in f.get('forms', {}).items():
            if n in f['has']: forms.setdefault(n, t)
    for f in fs:
        for n, t in f.get('outside', {}).items():
            if n in made: errors += [] if fit(made[n], t) else [f"{f['path'].name}: {n} is declared in another way than where it is made"]
            elif link: trusted.append(f"{n}, a global used in {f['path'].name}: made elsewhere")
            else: errors.append(f"{f['path'].name}: {n} is not made in any file given")
        for n in f['needs']:
            if n in forms and n in f['forms'] and not fit(forms[n], f['forms'][n]): errors.append(f"{f['path'].name}: {n}() has a struct in it that is another one where it is made")
    errors += races(fs)
    if errors: return errors, [], trusted, 0
    with tempfile.TemporaryDirectory() as d:
        with ThreadPoolExecutor(6) as ex: rs = list(ex.map(compile_, [(f, d, flags, bool(out)) for f in fs]))
        bad = [e for _, _, e in rs if e]
        if bad: return bad, [], trusted, 0
        left = [message(f['log'][k]) for f, (_, l, _) in zip(fs, rs) for k in sorted(l)]
        if out:
            if '-c' in link: Path(out).write_bytes(Path(rs[0][0]).read_bytes()); r = gcc(['--version'])
            else: r = gcc([*flags, *(o for o, _, _ in rs), *link, '-o', out])
            if r.returncode: return [r.stderr[-3000:]], [], trusted, 0
    return [], left, trusted, sum(len(f['log']) for f in fs)

def main(a):
    files, flags, link, out, check = [], [], [], None, False; i = 0
    while i < len(a):
        if a[i] == '-o': i += 1; out = a[i]
        elif a[i] == '--check': check = True
        elif a[i].startswith('--'): print(f'unknown: {a[i]}'); return 2
        elif a[i] == '-I': flags += a[i:i + 2]; i += 1
        elif a[i] == '-c' or a[i].startswith(('-l', '-L')) or a[i].endswith(('.o', '.a')): link.append(a[i])
        elif a[i].endswith('.c'): files.append(a[i])
        elif re.fullmatch(FLAGS, a[i]): flags.append(a[i])
        else: print(f'ERROR the flag {a[i]} is not allowed: it could change what the code means'); return 2
        i += 1
    if not files or not (out or check) or '-c' in link and len(files) > 1: print(__doc__); return 2
    if 'clang' in gcc(['--version']).stdout.lower(): print('ERROR gcc is Clang here (macOS does that): crust needs GCC itself. Put a link called gcc to it first in PATH'); return 2
    if not any(f.startswith('-O') for f in flags): flags.insert(0, '-O3')
    if not any(f.startswith('-std') for f in flags): flags.append('-std=gnu17')
    flags += ['-I', str(Path(__file__).parent.parent / 'include')]
    errors, left, trusted, n = build(files, None if check else out, flags, link)
    for e in errors: print('ERROR', e)
    for l in left: print('checked when it runs:', l)
    for t in trusted: print('trusted:', t)
    made = sum(t.endswith(': made elsewhere') for t in trusted)
    print(f'NOT SAFE: {len(errors)} errors, nothing was built' if errors else f'SAFE: {n - len(left)} of {n} accesses need no check, {len(left)} are checked when it runs' + (f', and {len(trusted) - made} functions are trusted' if len(trusted) > made else '') + (f', and {made} globals are made in files that were not given' if made else ''))
    return 1 if errors else 0
if __name__ == '__main__': raise SystemExit(main(sys.argv[1:]))

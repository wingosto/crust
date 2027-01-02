"""Random inner loops with extreme numbers. The optimised program, with its unchecked copies of loops, must do exactly the same as the fully checked one that GCC does not optimise: same answer, or stop at the same place.
    python attack_loops.py [seconds] [seed]"""
import os, platform, random, re, subprocess, sys, tempfile, time, tool
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
H=Path(__file__).parent; F=['-std=gnu17','-w']; MARCH='-march=x86-64-v3' if platform.machine().lower() in ('amd64','x86_64') else '-march=native'
V={'int':['p','p2'],'unsigned':['q','q2'],'size_t':['r','r2','n'],'long long':['s','s2']}; NAMES=sum(V.values(),[])
BIG=['0','1','2','3','7','8','9','-1','-2','-7','2147483647','2147483646','-2147483648','4294967295','4294967294','4294967290','2147483648','4294967296','4294967297','9223372036854775807','-9223372036854775807','18446744073709551615','18446744073709551613','4294967289','1431655765','4294967298','4294967299','4294967301','8589934595']
def index(R,j):
    x=R.choice([j,j,f'({R.choice(["size_t","int","unsigned","long long"])}){j}'])
    for _ in range(R.choice((0,1,1,2,3))):
        y=R.choice(NAMES+['1','2','3','7']); y=R.choice([y,y,f'{y} * {R.choice(NAMES+["2","8"])}',f'({R.choice(["size_t","int","unsigned"])}){y}'])
        x=R.choice([f'{x} + {y}',f'{y} + {x}',f'{x} - {y}',f'({x}) + ({y})',f'({y} + {x}) - {R.choice(NAMES)}'])
    if R.random()<.08: x=R.choice([f'2 * {j}',f'{j} + {j}',f'5 - {j}',f'{j} & 7'])
    if R.random()<.25: x=R.choice([f'{R.choice(["5","7","q2","p","n"])} - {R.choice(["","(unsigned)","(int)"])}{j}',f'(unsigned)({R.choice(["5","7","p"])} - {j})',f'(unsigned)({j} - {R.choice(["1","q2","p"])})'])      # counts down: GCC 16.1 has a bug there
    return x
def function(R,k):
    t=R.choice(list(V)); e=R.choice(NAMES+['8','n','n']); c=R.choice(['j < {e}','j <= {e}','j + 1 < {e}','j + 2 <= {e}','j < {e} + {f}','j < {e} - {f}','j < ({t}){e}']).format(e=e,f=R.choice(NAMES+['1','2']),t=R.choice(list(V)))
    body=[f'sum = sum * 31 + (unsigned)a[{index(R,"j")}];' for _ in range(R.choice((1,1,2)))]
    if R.random()<.3: body.insert(0,f'if ({R.choice(NAMES)} > {R.choice("0123")}) '+R.choice(['continue;','sum++;','break;']))
    if R.random()<.2: body.append(f'b[{index(R,"j")}] = (int)sum;')
    if R.random()<.2: body.append(f'{R.choice(NAMES[:-1]+["j"]*4)} += {R.choice("0123")};')
    if R.random()<.1: body.append('look(&%s);'%R.choice(['p','p2']))
    if R.random()<.12: body.append('a = b;')
    if R.random()<.1: body.append(f'g[{index(R,"j")}]++; sum += (unsigned)g[1];')
    start=R.choice(NAMES+['0','0','1','1']); init=R.choice([f'{t} j = {start}',f'{t} j = {start}',f'{t} j = {start} + {R.choice(NAMES)}'])
    return f'''static unsigned f{k}(const int *a COUNT(n), int *b COUNT(n), size_t n, int p, int p2, unsigned q, unsigned q2, size_t r, size_t r2, long long s, long long s2)
{{ unsigned sum = 1; int steps = 0; for ({init}; {c}; {R.choice(["j++","++j","j += 1"])}) {{ if (++steps > 40) break; {" ".join(body)} }} return sum + (unsigned)steps; }}
'''
def work(job):
    seed,sec,fast,slow=job
    R=random.Random(seed); end=time.time()+sec; N=60; M=40; made=cases=split=stops=0; bad=[]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        d=Path(d)
        while time.time()<end:
            fs=[function(R,k) for k in range(N)]; rows=[[R.choice(BIG if i%3==0 else BIG[:8] if R.random()<.85 else BIG) for _ in range(8)] for i in range(M)]
            u=lambda v: f'{int(v)%2**64}ull'
            src='#include <stdio.h>\n#include <stdlib.h>\n#include "notes.h"\nstatic int g[8];\nstatic void look(int *x) { *x += 3; }\n'+''.join(fs)+f'static const unsigned long long rows[{M}][8] = {{'+', '.join('{'+', '.join(map(u,x))+'}' for x in rows)+'};\nstatic int at;\nstatic void one(int k, int m) { int a[8] = {3, 1, 4, 1, 5, 9, 2, 6}, b[8] = {0}; int p = (int)rows[m][0], p2 = (int)rows[m][1]; unsigned q = (unsigned)rows[m][2], q2 = (unsigned)rows[m][3]; size_t r = rows[m][4], r2 = rows[m][5]; long long s = (long long)rows[m][6], s2 = (long long)rows[m][7]; unsigned x = 0; for (int i = 0; i < 8; i++) g[i] = 0;\nprintf("%d %d: ", k, m); switch (k) {\n'+''.join(f'case {k}: x = f{k}(a, b, 8, p, p2, q, q2, r, r2, s, s2); break;\n' for k in range(N))+f'}} printf("%u %d %d\\n", x, b[0], b[7]); }}\nvoid again(void) {{ while (at < {N*M}) {{ int k = at; at++; one(k / {M}, k % {M}); }} fflush(stdout); exit(0); }}\nint main(void) {{ again(); return 0; }}\n'
            q=d/'l.c'; q.write_text(src,encoding='utf-8'); out=[]
            for w in ('fast','slow'):
                O=['-O0'] if w=='slow' else R.choice((['-O2'],['-O3'],['-O3',MARCH],['-O1']))
                t=d/f'{w}.c'; f,said=tool.checked(q,t,fast if w=='fast' else slow,F)
                if f is None: bad.append((f'BUILD {said[:300]}','')); break
                assert f.count('__builtin_abort()')==1; t.write_text('extern void again(void);\n'+f.replace('__builtin_abort()','again(); __builtin_abort()'),encoding='utf-8')
                b=subprocess.run(['gcc',*O,*F,*tool.SAFE,*os.environ.get('FLAGS','').split(),str(t),'-o',str(d/f'{w}.exe')],capture_output=True,text=True)
                if b.returncode: bad.append((f'BUILD {b.stderr[:300]}','')); break
                if w=='fast': how=' '.join(O); split+=f.count('jl_ >= jf_'); made+=N
                x=subprocess.run([str(d/f'{w}.exe')],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True); out.append(re.split(r'(?=\b\d+ \d+: )',x.stdout)+[str(x.returncode)])
            if len(out)<2: continue
            cases+=N*M; stops+=sum('stopped' in x for x in out[1])
            if len(out[1])!=N*M+2: bad.append((f'the slow one ended early: {len(out[1])} {out[1][-2:]}','')); (H/'holes').mkdir(exist_ok=True); (H/'holes'/f'loops_{seed}.c').write_text(src,encoding='utf-8')
            for x,y in zip(*out):
                if x!=y: k=int(y.split()[0]) if y[:1].isdigit() and ' ' in y else 0; m=int(y.split()[1][:-1]) if ':' in y else 0; bad.append((f'DIFFERENT {how} {rows[m]} {x!r} {y!r}',fs[k]))
    return made,split,cases,stops,bad
if __name__=='__main__':
    sec=int(sys.argv[1]) if len(sys.argv)>1 else 50; seed=int(sys.argv[2]) if len(sys.argv)>2 else 1; N=int(os.environ.get('ATTACKERS','10'))
    T=tempfile.TemporaryDirectory(ignore_cleanup_errors=True); weak=[tuple(sys.argv[3].split('=>'))] if len(sys.argv)>3 else []      # file=>old=>new: to see that this finds a wrong rule
    fast=tool.altered(Path(T.name)/'fast',*weak) if weak else tool.ready(); slow=tool.altered(Path(T.name)/'slow',('write.h','static struct twice twice(struct reader *r, struct node st)\n{\n','static struct twice twice(struct reader *r, struct node st)\n{\n    if (r) return (struct twice){0};\n'))
    with ProcessPoolExecutor(N) as ex: X=list(ex.map(work,[(seed*1000+i,sec,fast,slow) for i in range(N)]))
    print(f'{sum(x[0] for x in X)} loops, {sum(x[1] for x in X)} got an unchecked copy, {sum(x[2] for x in X)} runs, {sum(x[3] for x in X)} stopped, wrong: {sum(len(x[4]) for x in X)}')
    for w,c in [b for x in X for b in x[4]][:4]: print(w[:400]); print(c[:900] if len(c)<2000 else '')
    raise SystemExit(any(x[4] for x in X))

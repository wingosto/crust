"""The programs here, plain and safe, and in safe Rust where there is one: same output, and how long they run (best of 9, taking turns).
    python bench.py [--table] [names]        --table also prints the table that is in BENCH.md"""
import platform,subprocess,sys,tempfile,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
H=Path(__file__).parent; sys.path.insert(0,str(H.parent)); import tool; tool.ready(); X86=platform.machine().lower() in ('amd64','x86_64'); F=['-O3']+['-march=x86-64-v3']*X86; bad=0; T=[]; TABLE='--table' in sys.argv; NAMES=[x for x in sys.argv[1:] if x!='--table']; D=tempfile.mkdtemp()
def make(n):
    a=subprocess.run(['gcc',*F,'-std=gnu17','-Wall','-I',str(H.parent.parent/'include'),str(H/f'{n}.c'),'-o',f'{D}/{n}_plain.exe'],capture_output=True,text=True)
    t=time.time(); b=subprocess.run([tool.EXE,str(H/f'{n}.c'),*F,'-o',f'{D}/{n}_safe.exe'],capture_output=True,text=True); return n,a.stderr,b.stdout,b.stderr,time.time()-t
def run(x): t=time.perf_counter(); r=subprocess.run([x],capture_output=True,text=True); return time.perf_counter()-t,(r.returncode,r.stdout,r.stderr)
with ThreadPoolExecutor(5) as ex: M=list(ex.map(make,NAMES or ['words','sort','matrix','matrix_simple','tree','bytes','count','calc',*['t_primes','t_matrix','t_groups','t_queue']*TABLE]))
for n,w,o,e,t in M:
    if w: print(w[:1500])
    print(f'{n}: {o.strip().splitlines()[-1] if o else e[-500:]}  (built in {t:.1f} s)')
    if 'NOT SAFE' in o or not o: print(o[:1500]); bad=1; continue
    R=[]; q=H/'rust'/f'{n}.rs'; rust=q.exists() and not subprocess.run(['rustc','-C','opt-level=3',*['-C','target-cpu=x86-64-v3']*X86,'-C','codegen-units=1','-C','panic=abort',str(q),'-o',f'{D}/{n}_rust.exe'],capture_output=True).returncode
    P,S=[],[]
    for _ in range(9):
        a,x=run(f'{D}/{n}_plain.exe'); b,y=run(f'{D}/{n}_safe.exe'); P.append(a); S.append(b)
        if rust: c,z=run(f'{D}/{n}_rust.exe'); R.append(c)
    bad|=x!=y or bool(x[0]) or rust and z[1].strip()!=y[1].strip()
    p,q=min(P)*1e3,min(S)*1e3; T.append(f'| `{n}` | {p:.0f} ms | {q:.0f} ms ({100*(q/p-1):+.0f}%) | '+(f'{min(R)*1e3:.0f} ms ({100*(min(R)*1e3/p-1):+.0f}%) |' if rust else '- |'))
    print(f'   plain {min(P)*1e3:.0f} ms, safe {min(S)*1e3:.0f} ms, {100*(min(S)/min(P)-1):+.1f}%   {"same output" if x==y else f"DIFFERENT {x} {y}"}'+(f'   Rust {min(R)*1e3:.0f} ms {"same output" if z[1].strip()==y[1].strip() else "DIFFERENT"}' if rust else ''))
if TABLE: print('\n| Program | C | C with crust | Rust |\n|---|---|---|---|\n'+'\n'.join(T))
raise SystemExit(bad)

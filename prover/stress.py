"""The programs with sleeping threads many times over, plain C and safe C: a wake that gets lost shows as a program that hangs.
    python stress.py [seconds for each]"""
import subprocess,sys,tempfile,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tests3 as C
H=Path(__file__).parent; SEC=float(sys.argv[1]) if len(sys.argv)>1 else 8
def build(x):
    n,(s,w)=x; q=d/f'{n}.c'; q.write_text(C.A.HEAD+s,encoding='utf-8')
    for c in (['gcc','-O2','-w','-I',str(H.parent/'include'),str(q),'-o',str(d/f'{n}_p.exe')],[sys.executable,str(H/'crust.py'),str(q),'-o',str(d/f'{n}_s.exe'),'-O2','-w']):
        r=subprocess.run(c,capture_output=True,text=True)
        if r.returncode: raise SystemExit(f'{n}: {r.stdout[-600:]}{r.stderr[-1500:]}')
    return [(n+k,str(d/f'{n}{k}.exe'),w) for k in ('_p','_s')]
def many(x):
    n,e,w=x; bad=[]; k=0; end=time.time()+SEC
    while time.time()<end and len(bad)<3:
        k+=1
        try:
            r=subprocess.run([e],capture_output=True,text=True,timeout=30)
            if r.stdout.strip()!=w or r.returncode: bad.append(f'{r.returncode} {r.stdout.strip()[:60]!r}')
        except subprocess.TimeoutExpired: bad.append('HANGS')
    return n,k,bad
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        with ThreadPoolExecutor(5) as ex: J=[y for x in ex.map(build,{**C.GW,**C.GT}.items()) for y in x]
        with ThreadPoolExecutor(5) as ex: R=list(ex.map(many,J))
    for n,k,b in R:
        if b: print('WRONG',n,k,b)
    print(sum(k for _,k,_ in R),'runs,',sum(len(b) for *_,b in R),'wrong'); raise SystemExit(any(b for *_,b in R))

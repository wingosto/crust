"""Breaks working programs at random. What still builds as safe must never touch memory that is not its own.
    python attack.py [seconds] [seed]"""
import os, random, re, subprocess, sys, tempfile, time
os.environ['CRUST_RUN']='1'
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
H=Path(__file__).parent; sys.path.insert(0,str(H))
INC=['-I',str(H.parent/'include')]; W=[f'-Wl,--wrap={x}' for x in ('malloc','calloc','realloc','free','strdup')]; NB=[f'-fno-builtin-{x}' for x in ('malloc','calloc','realloc','free','strdup')]
def programs():
    import tests as A; end='void end_of_help_(void);\n'; h=A.HEAD+end; g=[(n,h+s) for n,(s,_) in A.G.items() for _ in 'ab']+[(n,h+s) for n,s in {**A.R,**A.S}.items()]
    import tests2 as B; h=A.HEAD+end
    big=[(n,(H/'programs'/f'{n}.c').read_text(encoding='utf-8').replace(a,b)) for n,a,b in (('count','400000','300'),('calc','6000000','50'))]*25; return g+big+[(n,h+s) for n,(s,_) in B.G.items() for _ in 'abc']+[(n,h+s) for n,s in {**B.R,**B.S}.items()]
END='void end_of_help_'
CUT='\n# 1 "t.c"\n'
class Ready: returncode=0
def prepare(src):
    """Preprocessed once; of the system headers only what the tool looks at."""
    with tempfile.TemporaryDirectory() as d:
        inc=re.findall(r'(?m)^#include.*$',src); h='\n'.join(inc); b=re.sub(r'(?m)^#include.*$','',src); q=Path(d)/'t.c'; q.write_text(h+'\nint cut_here_;\n'+b,encoding='utf-8'); r=subprocess.run(['gcc','-E','-DCRUST_NOTES','-std=gnu17',*INC,str(q)],capture_output=True,text=True)
    a,b=r.stdout.split('int cut_here_;',1); return a+CUT+re.sub(r'(?m)^# .*$','',b)
def split(body):
    """The program as pieces that end with ; { or }"""
    out,cur,par,q=[],'',0,None
    for c in body:
        cur+=c
        if q: q=None if c==q and not cur.endswith('\\'+c) else q; continue
        if c in '"': q=c
        elif c in '(': par+=1
        elif c in ')': par-=1
        elif c in ';{}' and not par: out.append(cur); cur=''
    return out+[cur]
def mutate(src,rnd,others):
    head,body=src.split(CUT,1); p=split(body)
    for _ in range(rnd.choice((1,1,1,2,2,3))):
        st=[i for i,x in enumerate(p) if x.strip().endswith(';')]; op=rnd.randrange(11)
        if not st: break
        own=next((n for n,x in enumerate(p) if END in x),0); late=[x for x in st if x>own] or st; i=rnd.choice(late if rnd.random()<.93 else st); j=rnd.choice(late)
        if op==0: del p[i]
        elif op==1: p.insert(j,p[i])
        elif op==2: p[i],p[j]=p[j],p[i]
        elif op==3: x=p.pop(i); p.insert(min(j,len(p)),x)
        elif op in (4,5):
            ids=[x for x in re.findall(r'\b[a-z]\w*\b',''.join(p[own:])) if len(x)<4 and x not in ('int','for','if','do')]; t=rnd.choice((i,j)); a=re.findall(r'\b[a-z]\w*\b',p[t])
            if not ids: a=[]
            if a: x=rnd.choice(a); n=[0]; w=rnd.randrange(len(re.findall(rf'\b{x}\b',p[t]))); y=rnd.choice(ids)
            if a:
                def f(m): n[0]+=1; return y if n[0]-1==w else m[0]
                p[t]=re.sub(rf'\b{x}\b',f,p[t])
        elif op==6: p[j]=re.sub(r'\b\d+\b',lambda m: str(rnd.choice((0,1,2,3,5,9,100,int(m[0])+1))) if rnd.random()<.5 else m[0],p[j])
        elif op==7: t=rnd.randrange(len(p)); p[t]=re.sub(r'\b(__owned__|__opt__|__text__|const|__from__\(\w+\)|__into__\(\w+\)|__count__\(\w+\))',lambda m: '' if rnd.random()<.5 else m[0],p[t])
        elif op==8: p.insert(j,rnd.choice((' free(p);',' free(b);',' free(l.v);',' push(&l, 1);',' if (argc) ',' { int a[2] = {1, 2}; q = a; }',' free(a);',' p = q;',' q = p;',' q = &p[0];',' printf("%d", q[0]);',' q = argc > 1 ? p : a;',' q = argc ? a : p;',' p = argc > 1 ? q : 0;',' p[0] = 1;',' break;',' for (int k = 0; k < 3; k++) ',' v = w;',' drop(&a);',' b = a;', ' printf("%d", p[0]);', ' l = (struct list){0};', ' a = b;')))
        elif op==9: p[j]=re.sub(r'if \([^()]*\) (return|exit)[^;]*;','',p[j])
        else:
            o=split(rnd.choice(others).split('int main',1)[-1]); o=[x for x in o if x.strip().endswith(';')]
            if o: p.insert(j,rnd.choice(o))
    return head+CUT+''.join(p)
def start(s,g): global SRC, GUARD; SRC=s; GUARD=g
def work(job):
    seed,sec,weak=job; import crust, strict2; exec(weak,{'s':strict2,'O':strict2.Owners}); rnd=random.Random(seed); src=SRC; end=time.time()+sec; n=built=stopped=0; holes=[]; fine=[]
    with tempfile.TemporaryDirectory() as d:
        d=Path(d); q=d/'t.c'
        while time.time()<end:
            name=rnd.randrange(len(src)); base=rnd.choice(fine) if fine and rnd.random()<.4 else src[name]; c=mutate(base,rnd,src); n+=1; ready=Ready(); ready.stdout=c
            try: f=crust.read((str(q),[],ready))
            except Exception as x: holes.append(('CRASH '+repr(x)[:150],c)); continue
            if f['errors'] or [z for z in f['needs'] if z not in f['has']]: continue
            t=d/'g.c'; t.write_text('#define CRUST\nvoid *calloc(__SIZE_TYPE__, __SIZE_TYPE__);\n'+crust.STOP+'\n'.join(f'#define fail_{k}() crust_stop("{crust.message(v)}")' for k,v in f['log'].items())+'\n'+f['text'],encoding='utf-8')
            r=subprocess.run(['gcc',rnd.choice(('-O1','-O2')),*crust.STRICT,'-std=gnu17','-fno-tree-vectorize',*crust.SAFE,*NB,*INC,str(t),GUARD,*W,'-o',str(d/'g.exe')],capture_output=True,text=True)
            if r.returncode: holes.append(('GCC '+' '.join(l for l in r.stderr.splitlines() if 'error' in l)[:150],c)) if 'error' in r.stderr else None; continue
            built+=1
            try: r=subprocess.run([str(d/'g.exe')],capture_output=True,timeout=3,cwd=d,stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired: continue
            e=r.stderr.decode('latin1'); code=r.returncode&0xffffffff
            if 'HOLE' in e or code in (0xC0000005,0xC0000374,0xFFFFFFF5,0xFFFFFFF9,77): holes.append((f'HOLE {code:#x} {e[-80:]}',c))
            elif 'stopped:' in e: stopped+=1
            elif len(c)<9000: fine=(fine+[c])[-60:]
    return n,built,stopped,holes
if __name__=='__main__':
    sec=int(sys.argv[1]) if len(sys.argv)>1 else 50; seed=int(sys.argv[2]) if len(sys.argv)>2 else 1
    T=tempfile.TemporaryDirectory(); g=str(Path(T.name)/'guard.o'); subprocess.run(['gcc','-O1','-c',str(H/'guard.c'),'-o',g],check=True); N=int(os.environ.get('ATTACKERS','8')); O=H/'holes'; O.mkdir(exist_ok=True)
    with ProcessPoolExecutor(N) as ex: S=[x for x in ex.map(prepare,[s for _,s in programs()])]
    weak=sys.argv[3] if len(sys.argv)>3 else ''
    with ProcessPoolExecutor(N,initializer=start,initargs=(S,g)) as ex: X=list(ex.map(work,[(seed*1000+i,sec,weak) for i in range(N)]))
    print(f'{sum(x[0] for x in X)} broken programs, {sum(x[1] for x in X)} still built, {sum(x[2] for x in X)} of those stopped themselves'); hs=[h for x in X for h in x[3]]; seen={}
    for i,(w,c) in enumerate(hs):
        k=re.sub(r'\d+','',w)[:70]; seen[k]=seen.get(k,0)+1
        if seen[k]<=4: (O/f'{seed}_{i}.c').write_text(f'// {w}\n{c.split(CUT)[-1]}',encoding='utf-8'); print(f'{seed}_{i}',w[:190])
    print('holes:',sum('HOLE' in w for w,_ in hs),'crashes of the tool:',sum('CRASH' in w for w,_ in hs),'code that does not compile:',sum(w[:3]=='GCC' for w,_ in hs))
    raise SystemExit(any('HOLE' in w or 'CRASH' in w for w,_ in hs))

"""attack.py for threads: breaks working threaded programs at random. What still builds as safe is run with race.c, which finds
every data race whatever the order the threads ran in, and with guard.c, which finds wrong memory use.
    python attack_threads.py [seconds] [seed] [weakening]"""
import random, re, subprocess, sys, tempfile, time, os
import attack as K
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
H=Path(__file__).parent
RT=['malloc','calloc','realloc','free','strdup','_msize' if os.name=='nt' else 'malloc_usable_size']; W=[f'-Wl,--wrap={x}' for x in RT]
def programs():
    import tests3 as C; h=C.A.HEAD+'void end_of_help_(void);\n'
    return [(n,h+s) for n,(s,_) in C.G.items() for _ in 'abc']+[(n,h+s) for n,s in {**C.R,**C.S}.items()]+[('t_'+p.stem,p.read_text(encoding='utf-8')) for p in sorted((H/'programs').glob('t_*.c')) for _ in range(12)]
EXTRA=(' lock(&s->m);',' unlock(&s->m);',' s->total++;',' s->total = j->sum;',' j->sum = s->total;',' s->seen++;',' plain++;',' gt++;',' { lock(&s->m); s->total++; unlock(&s->m); }',' j->sum++;',' *x = 1;',' js[1] = js[0];',' j[1] = j[0];',' parallel(work, js, 4);',' if (j->n > 3)',' for (int k = 0; k < 3; k++)',' break;',' return;',' continue;',' struct sh *q = s;',' j->s = 0;',' lock(&gm);',' unlock(&gm);',' js[0].out = 0;',' s = &s2;',' j->out[0] = 1;',' j->n = 9;',' if (j->sum) { unlock(&s->m); return; }',' struct jb t = *j;',' *j = t;',' js[2] = (struct jb){&s, b, b, 16, 0};',' struct ls *l = &s->l;',' __wait_on__(&s->more, &s->m);',' __wait_on__(&s->room, &s->m);',' __wake_all__(&s->more);',' __wake_one__(&s->more);',' __wait_until__(&s->more, &s->m, __time_ms__() + 3);',' while (!s->l.n && __time_ms__() < 9) __wait_until__(&s->more, &s->m, 9);',' while (!s->l.n) __wait_on__(&s->more, &s->m);',' if (s->open) __wait_on__(&s->more, &s->m);',' int *p = s->l.v;',' int *p = &s->left;',' int *p = atl(&s->l, 0);',' if (p) *p = 1;',' if (p) j->sum = *p;',' push2(&s->l, 1);',' push2(l, 1);',' l->n = 0;',' j->p = s->l.v;',' js[1].p = s.l.v;',' j->p = p;',' if (j->p) *j->p = 1;',' struct nd *n = s->head;',' struct nd *n = s->head; if (n) n = n->next;',' if (n) n->v = 1;',' if (n) j->sum = n->v;',' struct nd *n __owned__ = get(s);',' put(s, n);',' dropn(n);',' s->head = n;',' struct ls o = __take__(s->l); free(o.v);',' struct ls o = s->l;',' s->l = o;',' free(o.v);',' s->l = (struct ls){0, 0, 0};',' s->l2 = __take__(s->l);',' lock(&s->m2);',' unlock(&s->m2);',' push2(&ql, 1);',' lock(&qm);',' unlock(&qm);',' int *p = ql.v;',' long *p = &j->sum;',' *p = 1;')
def mutate(src,rnd,others):
    c=K.mutate(src,rnd,others) if rnd.random()<.75 else src
    for _ in range(rnd.choice((0,1,1,2,3)) if c!=src else rnd.choice((1,1,2,3))):
        head,body=c.split(K.CUT,1); p=K.split(body); own=next((n for n,x in enumerate(p) if K.END in x),0); st=[i for i in range(own+1,len(p)) if p[i].strip().endswith((';','{','}'))]
        if not st: break
        i=rnd.choice(st); op=rnd.randrange(6)
        if op<3: p.insert(i,rnd.choice(EXTRA))
        elif op==3:
            l=[k for k in range(own,len(p)) if 'lock__(' in p[k]]
            if l: k=rnd.choice(l); x=p.pop(k); p.insert(max(own+1,k+rnd.randrange(-3,4)),x) if rnd.random()<.7 else None
        elif op==4: p[i]=re.sub(r'\* 16|\b16\b|\+ i\b',lambda m: rnd.choice(('* 15','* 8','')) if m[0]=='* 16' else rnd.choice(('17','32','15')) if m[0]=='16' else '',p[i],count=1)
        else: k=rnd.randrange(own,len(p)); p[k]=re.sub(r'\b(_Atomic|atomic_int|__guarded__\(\w+\)|const|__owned__|__opt__|static)\b',lambda m: rnd.choice(('' if m[0]!='atomic_int' else 'int',m[0])),p[k])
        c=head+K.CUT+''.join(p)
    if rnd.random()<.3:                                       # weaken the declarations too
        head,body=c.split(K.CUT,1); body=re.sub(r'__guarded__\(\w+\)|_Atomic|atomic_int',lambda m: m[0] if rnd.random()<.85 else 'int' if m[0]=='atomic_int' else '',body); c=head+K.CUT+body
    return c
def start(s,g): global SRC, OBJ; SRC=s; OBJ=g
def one(q,d,c,rnd):
    """'' refused, 'ok', 'stopped', or what went wrong."""
    import crust, strict2
    ready=K.Ready(); ready.stdout=c
    try: f=crust.read((str(q),[],ready))
    except Exception as x: return 'CRASH '+repr(x)[:150]
    if f['errors'] or [z for z in f['needs'] if z not in f['has']] or crust.races([f]) or 'par_go_(par_run' not in f['text']: return ''
    t=d/'g.c'; t.write_text('#define CRUST\n#define PAR_TEST_\nvoid *calloc(__SIZE_TYPE__, __SIZE_TYPE__);\n'+crust.STOP+'\n'.join(f'#define fail_{k}() crust_stop("{crust.message(v)}")' for k,v in f['log'].items())+'\n'+f['text'],encoding='utf-8')
    r=subprocess.run(['gcc',rnd.choice(('-O0','-O1','-O2')),'-c','-w','-std=gnu17','-fsanitize=thread','-fno-tree-vectorize',*crust.SAFE,*K.NB,*K.INC,str(t),'-o',str(d/'g.o')],capture_output=True,text=True)
    if not r.returncode: r=subprocess.run(['gcc',str(d/'g.o'),*OBJ,*W,'-o',str(d/'g.exe')],capture_output=True,text=True)
    if r.returncode: return 'GCC '+' '.join(l for l in r.stderr.splitlines() if 'error' in l or 'undefined' in l)[:170]
    for k in range(20):                                       # Windows may still be looking at a new file
        try: r=subprocess.run([str(d/'g.exe')],capture_output=True,timeout=4,cwd=d,stdin=subprocess.DEVNULL); break
        except PermissionError: time.sleep(.2)
        except subprocess.TimeoutExpired: return 'slow'
    else: raise SystemExit('Windows does not let g.exe run')
    e=r.stderr.decode('latin1'); code=r.returncode&0xffffffff
    if 'RACE' in e or 'HOLE' in e or code in (0xC0000005,0xC0000374,0xFFFFFFF5,0xFFFFFFF9,77,78,79): return f'HOLE {code:#x} {e[-90:]}'
    return 'stopped' if 'stopped:' in e else 'ok'
def work(job):
    seed,sec,weak=job; import crust, strict2, threads; exec(weak,{'s':strict2,'O':strict2.Owners,'T':threads,'sc':crust}); rnd=random.Random(seed); src=SRC; end=time.time()+sec; n=0; got={}; holes=[]; fine=[]
    with tempfile.TemporaryDirectory() as d:
        d=Path(d); q=d/'t.c'
        while time.time()<end:
            base=rnd.choice(fine) if fine and rnd.random()<.35 else rnd.choice(src); c=mutate(base,rnd,src); n+=1; w=one(q,d,c,rnd); k=w.split(' ')[0]; got[k]=got.get(k,0)+1
            if k in ('CRASH','GCC','HOLE'): holes.append((w,c))
            elif k=='ok' and len(c)<60000: fine=(fine+[c])[-50:]
    return n,got,holes
if __name__=='__main__':
    sec=int(sys.argv[1]) if len(sys.argv)>1 else 50; seed=int(sys.argv[2]) if len(sys.argv)>2 else 1; weak=sys.argv[3] if len(sys.argv)>3 else ''
    T=tempfile.TemporaryDirectory(); g=[str(Path(T.name)/f'{n}.o') for n in ('guard','race')]; N=int(os.environ.get('ATTACKERS','8')); O=H/'holes'; O.mkdir(exist_ok=True)
    for n,o in zip(('guard','race'),g): subprocess.run(['gcc','-O2','-w','-DRACE','-c',str(H/f'{n}.c'),'-o',o],check=True)
    with ProcessPoolExecutor(N) as ex: S=list(ex.map(K.prepare,[s for _,s in programs()]))
    import tests3 as C                                        # a full stack in a thread is a clean stop, and has to be seen as one
    start(S,g); deep=K.prepare(C.A.HEAD+'void end_of_help_(void);\n'+C.m('struct dj js[4] = {0}; parallel(dw, js, 4);','struct dj { int x; }; void down(struct dj *j, int n) { int a[64] = {0}; a[n & 63] = n; j->x += a[one(3)]; down(j, n + 1); j->x += a[one(5)]; } void dw(struct dj *j) { down(j, 0); }'))
    with tempfile.TemporaryDirectory() as d: w=one(Path(d)/'t.c',Path(d),deep,random.Random(1))
    if w not in (('ok',) if os.name=='nt' else ('stopped',)): raise SystemExit(f'a full stack in a thread is seen as: {w or "refused"}')
    with ProcessPoolExecutor(N,initializer=start,initargs=(S,g)) as ex: X=list(ex.map(work,[(seed*1000+i,sec,weak) for i in range(N)]))
    all_={}
    for x in X:
        for k,v in x[1].items(): all_[k]=all_.get(k,0)+v
    print(sum(x[0] for x in X),'broken programs:',', '.join(f'{v} {k or "refused"}' for k,v in sorted(all_.items()))); seen={}
    for i,(w,c) in enumerate(h for x in X for h in x[2]):
        k=re.sub(r'[0-9A-F]{6,}|\d+','',w)[:70]; seen[k]=seen.get(k,0)+1
        if seen[k]<=3: (O/f't{seed}_{i}.c').write_text(f'// {w}\n{c.split(K.CUT)[-1]}',encoding='utf-8'); print(f't{seed}_{i}',w[:200])
    raise SystemExit(any(k in all_ for k in ('HOLE','CRASH')))

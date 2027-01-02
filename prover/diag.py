import os,re,random,shutil,subprocess,tempfile,tool,attack_loops as A
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
line=next(l for l in Path('attack_loops.py').read_text(encoding='utf-8').splitlines() if l.strip().startswith("src='#include")).strip()
N=60; M=40; R=random.Random(39002)
for batch in range(7):
    fs=[A.function(R,k) for k in range(N)]; rows=[[R.choice(A.BIG if i%3==0 else A.BIG[:8] if R.random()<.85 else A.BIG) for _ in range(8)] for i in range(M)]
    O=R.choice((['-O2'],['-O3'],['-O3',A.MARCH],['-O1']))
assert rows[0][1]=='2147483646' and O==['-O2']
d=Path(tempfile.mkdtemp()); shutil.copy(Path('..')/'include'/'notes.h',d); os.chdir(d); said=[]; F=['-std=gnu17','-w']; crust=tool.ready()
def make(name,fs):
    g=dict(fs=fs,rows=rows,N=N,M=M,u=lambda v: f'{int(v)%2**64}ull'); exec(line,g); Path(name+'.c').write_text(g['src'],encoding='utf-8')
    s,w=tool.checked(name+'.c',name+'_e.c',crust,F); assert s,w; Path(name+'_e.c').write_text('extern void again(void);\n'+s.replace('__builtin_abort()','again(); __builtin_abort()'),encoding='utf-8')
empty=lambda k: f'static unsigned f{k}(const int *a COUNT(n), int *b COUNT(n), size_t n, int p, int p2, unsigned q, unsigned q2, size_t r, size_t r2, long long s, long long s2) {{ return n ? (unsigned)a[0] : 0; }}\n'
make('all',fs); make('one',[f if k==13 else empty(k) for k,f in enumerate(fs)])
def go(src,flags):
    with tempfile.TemporaryDirectory(dir=d,ignore_cleanup_errors=True) as t:
        x=Path(t)/'x.exe'; b=subprocess.run(['gcc',*F,*flags,src,'-o',str(x)],capture_output=True,text=True)
        if b.returncode: return 'BUILD '+b.stderr[-150:]
        r=subprocess.run([str(x)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
        m=re.search(r'\b13 0: (.*)',r.stdout); return m[1][:30] if m else 'nothing'
for src in ('all_e.c','one_e.c'):
    for n,base in (('crust',tool.SAFE),('none',[]),('wrapv',['-fwrapv'])): said.append(f'{src} {n}: '+' | '.join(o+' '+go(src,[*base,o]) for o in ('-O0','-O1','-O2','-O3')))
src=next((s for s in ('one_e.c','all_e.c') if 'stopped' not in go(s,[*tool.SAFE,'-O2'])),None)
if src:
    base=[*tool.SAFE,'-O2']
    on=re.findall(r'^\s+-f([\w-]+)\s+\[enabled\]',subprocess.run(['gcc',*base,'-Q','--help=optimizers'],capture_output=True,text=True).stdout,re.M)
    P=subprocess.run(['gcc',*F,*base,'-fdump-passes','-S','-o','x.s',src],capture_output=True,text=True).stderr
    passes=sorted(set(re.findall(r'^\s*(tree-[\w-]+|rtl-[\w-]+|ipa-[\w-]+)\s*:\s+ON',P,re.M)))
    O=['-fno-'+x for x in on]+['-fdisable-'+x for x in passes]
    with ThreadPoolExecutor(4) as ex: X=list(ex.map(lambda o: (o,go(src,[*base,o])),O))
    said.append(f'{src} repaired by: '+' '.join(o for o,r in X if 'stopped' in r)+f' | tried {len(O)}, did not build: {sum(r.startswith("BUILD") for o,r in X)}')
    # where the loop is lost: which dump of f13 or one() no longer has its check
    fn=Path(src).read_text(encoding='utf-8'); i=fn.index('unsigned f13('); said.append(fn[i:fn.index('static unsigned f14(')][:2600])
print('\n'.join(said)); print('::warning title=diag::'+'\n'.join(said).replace('%','%25').replace('\r','').replace('\n','%0A'))

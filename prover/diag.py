import os,re,shutil,subprocess,tempfile,tool
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
d=Path(tempfile.mkdtemp()); H=Path('.').resolve(); shutil.copy(H.parent/'include'/'notes.h',d); shutil.copy('diag_f13.c',d/'f13.c'); os.chdir(d); said=[]
F=['-std=gnu17','-w']; s,w=tool.checked('f13.c','e.c',tool.ready(),F); Path('e.c').write_text(s,encoding='utf-8')
# the same shape, written by hand
Path('hand.c').write_text('''#include <stdio.h>
#include <stdlib.h>
__attribute__((noipa)) static unsigned f(const int *a, size_t n, int p2, long long s)
{ unsigned sum = 1, j = n + p2, first = j, last = (unsigned)(n + s - 1);
  if (last >= first && (unsigned)(last + 1) > last && !((unsigned)(last + 1) < n + s) && first < n && last < n) { for (; j < n + s; j++) sum = sum * 31 + a[j]; }
  else for (; j < n + s; j++) { if (j >= n) { puts("stopped"); exit(3); } sum = sum * 31 + a[j]; }
  return sum; }
int main(void) { int a[8] = {3, 1, 4, 1, 5, 9, 2, 6}; printf("%u\\n", f(a, 8, 2147483646, 4294967298ll)); return 0; }
''')
def go(src,flags):
    with tempfile.TemporaryDirectory(dir=d,ignore_cleanup_errors=True) as t:
        x=Path(t)/'x.exe'; b=subprocess.run(['gcc',*F,*flags,src,'-o',str(x)],capture_output=True,text=True)
        if b.returncode: return 'BUILD '+b.stderr[-150:]
        r=subprocess.run([str(x)],capture_output=True,text=True,timeout=20); return f'{r.returncode}:{(r.stdout+r.stderr).strip()[:40]}'
G=lambda src,base: [(o,go(src,[*base,o])) for o in ['-O0','-O1','-O2','-O3']]
for src in ('e.c','hand.c'):
    for name,base in (('crust flags',tool.SAFE),('no flags',[]),('-fwrapv',['-fwrapv'])): said.append(f'{src} {name}: {G(src,base)}')
for src,base in (('e.c',tool.SAFE),('hand.c',tool.SAFE),('hand.c',[])):
    bad=go(src,[*base,'-O2']); good=go(src,[*base,'-O0'])
    if bad==good: continue
    on=re.findall(r'^\s+-f([\w-]+)\s+\[enabled\]',subprocess.run(['gcc','-O2',*base,'-Q','--help=optimizers'],capture_output=True,text=True).stdout,re.M)
    passes=sorted(set(re.findall(r'^\s*(tree-[\w-]+|rtl-[\w-]+)\s+.*:\s+ON',subprocess.run(['gcc','-O2',*base,'-fdump-passes','-S','-o',os.devnull,src],capture_output=True,text=True).stderr,re.M)))
    O=['-fno-'+x for x in on]+['-fdisable-'+x for x in passes]
    with ThreadPoolExecutor(4) as ex: X=list(ex.map(lambda o: (o,go(src,[*base,'-O2',o])),O))
    said.append(f'{src} ({len(base)} flags) repaired by: '+' '.join(o for o,r in X if r==good)+f' | tried {len(O)}')
print('\n'.join(said)); print('::warning title=diag::'+'%0A'.join(said).replace('\r',''))

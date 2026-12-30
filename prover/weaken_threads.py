"""Switches off one rule for guarded pointers at a time: the bad programs of tests3.py have to get through then, and race.c or
guard.c has to see what goes wrong. Shows that each rule is needed, and that the detector would have noticed.   python weaken_threads.py"""
import os, random, subprocess, sys, tempfile, time, tool
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import attack as K, attack_threads as W
KILL='static void kill_(struct reader *r, struct state *st, int root, int why, const struct done *up OPT, int spare, int ks)      /* spare: a variable that stays, or 0 */\n{\n'
def unless(c): return [('owners.h',KILL,KILL+'    if (!r->bad && ('+c+')) return;\n')]
LOOSE='what other threads may change in the value of a note. f: the type of the function */\n{\n'; GROW='whoever sees them has to know */\n{\n'
WEAK={
'nothing':[],
'unlock ends borrowing':unless('strstr(say(r, why), "which was unlocked")'),
'sleeping ends borrowing':unless('strstr(say(r, why), "while it slept")'),
'changes end borrowing':unless('say(r, root)[0] == 33 && !strstr(say(r, why), "which was unlocked")'),
'moving in ends borrowing':unless('strstr(say(r, why), "moved") || strstr(say(r, why), "given")'),
'no storing elsewhere':[('owners.h',GROW,GROW+'    if (st || spots || more) return;\n')],
'mutex has to be locked':[('threads.h','if (!set_has(r, s->held, needs)) { no_name(','if (0) { no_name('),('threads.h','if (!set_has(r, s->held, needs)) { wrong(','if (0) { wrong('),('threads.h','if (f == W_UNLOCK && !has) no(','if (0) no(')],
'no notes on it':[('threads.h',LOOSE,LOOSE+'    if (f || v) return 0;\n')],
}
def change(job): return tool.altered(job[0],*job[1])
def go(job):
    rule,n,src=job; got=[]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for i in range(4):
            got.append(W.one(Path(d)/'t.i',Path(d),src,random.Random(i)))
            if got[-1] in ('','slow') or 'HOLE' in got[-1]: break
    return rule,n,next((g for g in got if 'HOLE' in g),got[-1])
if __name__=='__main__':
    T0=time.time(); import tests3 as C
    h=C.A.HEAD+'void end_of_help_(void);\n'; P=[(n,h+s) for n,s in C.R.items() if n.startswith(('gp_','sl_','ut_'))]; Good=[(n,h+s) for n,(s,_) in {**C.GP,**C.GW,**C.GT}.items()]
    T=tempfile.TemporaryDirectory(ignore_cleanup_errors=True); g=[str(Path(T.name)/f'{n}.o') for n in ('guard','race')]
    for n,o in zip(('guard','race'),g): subprocess.run(['gcc','-O2','-w','-DRACE','-c',str(W.H/f'{n}.c'),'-o',o],check=True)
    with ProcessPoolExecutor(10) as ex: S=dict(zip([n for n,_ in P+Good],ex.map(K.prepare,[s for _,s in P+Good])))
    X=[]; tool.ready()
    with ProcessPoolExecutor(6) as ex: A=dict(zip(WEAK,ex.map(change,[(str(Path(T.name)/f'a{i}'),WEAK[r]) for i,r in enumerate(WEAK)])))
    for r in WEAK:
        with ProcessPoolExecutor(10,initializer=W.start,initargs=([],g,A[r])) as ex: X+=list(ex.map(go,[(r,n,S[n]) for n,_ in (P+Good if r=='nothing' else P) if r=='nothing' or n.startswith(('sl_','ut_'))==('sleep' in r)]))
    for r in WEAK:
        x=[(n,w) for q,n,w in X if q==r]; print(f'{r}:',dict(Counter(w.split(' ')[0] or 'refused' for _,w in x)))
        for n,w in x:
            if w and (r!='nothing' or w not in ('ok',)): print('    ',n,w[:110])
    print(f'{time.time()-T0:.0f} s')

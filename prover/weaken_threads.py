"""Switches off one rule for guarded pointers at a time: the bad programs of tests3.py have to get through then, and race.c or
guard.c has to see what goes wrong. Shows that each rule is needed, and that the detector would have noticed.   python weaken_threads.py"""
import os, random, subprocess, sys, tempfile, time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import attack as K, attack_threads as W
WEAK={
'nothing':'',
'unlock ends borrowing':"old=O.kill\ndef f(s,st,root,why,*a,**k):\n    if 'which was unlocked' not in why: old(s,st,root,why,*a,**k)\nO.kill=f",
'sleeping ends borrowing':"old=O.kill\ndef f(s,st,root,why,*a,**k):\n    if 'while it slept' not in why: old(s,st,root,why,*a,**k)\nO.kill=f",
'changes end borrowing':"old=O.kill\ndef f(s,st,root,why,*a,**k):\n    if root[0]!='!' or 'which was unlocked' in why: old(s,st,root,why,*a,**k)\nO.kill=f",
'moving in ends borrowing':"old=O.kill\ndef f(s,st,root,why,*a,**k):\n    if 'moved' not in why and 'given' not in why: old(s,st,root,why,*a,**k)\nO.kill=f",
'no storing elsewhere':"O.grow=lambda s,st,spots,more: None",
'mutex has to be locked':"T.Locks.no=lambda s,why: None if 'not locked here' in why else (_ for _ in ()).throw(T.Wrong(why))",
'no notes on it':"T.Locks.loose=lambda s,v: None",
}
def go(job):
    rule,n,src=job; import crust, strict2, threads; exec(WEAK[rule],{'s':strict2,'O':strict2.Owners,'T':threads,'sc':crust}); got=[]
    with tempfile.TemporaryDirectory() as d:
        for i in range(4):
            got.append(W.one(Path(d)/'t.c',Path(d),src,random.Random(i)))
            if got[-1] in ('','slow') or 'HOLE' in got[-1]: break
    return rule,n,next((g for g in got if 'HOLE' in g),got[-1])
if __name__=='__main__':
    T0=time.time(); import tests3 as C
    h=C.A.HEAD+'void end_of_help_(void);\n'; P=[(n,h+s) for n,s in C.R.items() if n.startswith(('gp_','sl_','ut_'))]; Good=[(n,h+s) for n,(s,_) in {**C.GP,**C.GW,**C.GT}.items()]
    T=tempfile.TemporaryDirectory(); g=[str(Path(T.name)/f'{n}.o') for n in ('guard','race')]
    for n,o in zip(('guard','race'),g): subprocess.run(['gcc','-O2','-w','-DRACE','-c',str(W.H/f'{n}.c'),'-o',o],check=True)
    with ProcessPoolExecutor(10) as ex: S=dict(zip([n for n,_ in P+Good],ex.map(K.prepare,[s for _,s in P+Good])))
    X=[]
    for r in WEAK:                                             # a new process each time: a rule stays off
        with ProcessPoolExecutor(10,initializer=W.start,initargs=([],g)) as ex: X+=list(ex.map(go,[(r,n,S[n]) for n,_ in (P+Good if r=='nothing' else P) if r=='nothing' or n.startswith(('sl_','ut_'))==('sleep' in r)]))
    for r in WEAK:
        x=[(n,w) for q,n,w in X if q==r]; print(f'{r}:',dict(Counter(w.split(' ')[0] or 'refused' for _,w in x)))
        for n,w in x:
            if w and (r!='nothing' or w not in ('ok',)): print('    ',n,w[:110])
    print(f'{time.time()-T0:.0f} s')

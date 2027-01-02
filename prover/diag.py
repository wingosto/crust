import subprocess,sys,os
said=[os.environ['FLAGS'] or 'as it is']
for seed in (39,140,141,142,143,144):
    p=subprocess.run([sys.executable,'attack_loops.py','100',str(seed)],capture_output=True,text=True); said.append(f'{seed}: '+(p.stdout.splitlines() or [p.stderr[-300:]])[0]); print(said[-1],flush=True)
    said+=[l[:200] for l in p.stdout.splitlines() if 'DIFFERENT' in l or 'BUILD' in l or 'ended early' in l][:2]
print('::warning title=diag::'+'\n'.join(said).replace('%','%25').replace('\r','').replace('\n','%0A'))

"""For GitHub Actions: runs a Python script, and shows the end of what it said as a note on the run if it fails.
    python ci.py tests.py ..."""
import os, re, subprocess, sys, tempfile
from pathlib import Path
LIMIT = int(os.environ.get('LIMIT', '900'))
class r: pass
with tempfile.TemporaryFile() as out:      # a file: a program that is left behind cannot keep it open and make this wait
    p = subprocess.Popen([sys.executable, *sys.argv[1:]], stdout=out, stderr=subprocess.STDOUT); late = ''
    try: p.wait(timeout=LIMIT)
    except subprocess.TimeoutExpired:
        late = f'\nError: not ready after {LIMIT} s. Still running:\n'
        if os.name != 'nt': late += subprocess.run('ps -eo pid,ppid,stat,etimes,args | cut -c1-160 | grep -v "\\[" | tail -40', shell=True, capture_output=True, text=True).stdout.replace('\n', '\nError: ')
        p.kill(); p.wait()
    out.seek(0); r.stdout = out.read().decode('utf-8', 'replace').replace('\r\n', '\n') + late; r.returncode = p.returncode or bool(late)
print(r.stdout, flush=True)
if r.returncode:
    bad = sorted((l for l in r.stdout.splitlines() if re.search(r'WRONG|HOLE|CRASH|Error|error|DIFFERENT|NOT SAFE', l)), key=lambda l: ' GCC ' in l)[:45]; seen = '\n'.join([l[:330] for l in bad] + ['...'] + [l[:300] for l in r.stdout.splitlines()[-12:]])
    for q in [q for q in sorted((Path(__file__).parent / 'holes').glob('*.c')) if 'GCC' not in q.open(encoding='utf-8').readline()][:3]: seen += '\n=== ' + q.read_text(encoding='utf-8')[:200] + '\n...\n' + q.read_text(encoding='utf-8')[-1500:]
    print(f'::error title={" ".join(sys.argv[1:])[:60]} (exit {r.returncode})::' + seen.replace('%', '%25').replace('\r', '').replace('\n', '%0A'))
raise SystemExit(1 if r.returncode else 0)

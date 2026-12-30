"""For GitHub Actions: runs a Python script, and shows the end of what it said as a note on the run if it fails.
    python ci.py tests.py ..."""
import re, subprocess, sys
from pathlib import Path
r = subprocess.run([sys.executable, *sys.argv[1:]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace'); print(r.stdout, flush=True)
if r.returncode:
    bad = sorted((l for l in r.stdout.splitlines() if re.search(r'WRONG|HOLE|CRASH|Error|error|DIFFERENT|NOT SAFE', l)), key=lambda l: ' GCC ' in l)[:45]; seen = '\n'.join([l[:330] for l in bad] + ['...'] + [l[:300] for l in r.stdout.splitlines()[-12:]])
    for q in [q for q in sorted((Path(__file__).parent / 'holes').glob('*.c')) if 'GCC' not in q.open(encoding='utf-8').readline()][:3]: seen += '\n=== ' + q.read_text(encoding='utf-8')[:200] + '\n...\n' + q.read_text(encoding='utf-8')[-1500:]
    print(f'::error title={" ".join(sys.argv[1:])[:60]} (exit {r.returncode})::' + seen.replace('%', '%25').replace('\r', '').replace('\n', '%0A'))
raise SystemExit(1 if r.returncode else 0)

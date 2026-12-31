"""What the test scripts share: the crust command, built when it is not there or older than its source, and altered copies of it."""
import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
H = Path(__file__).parent; ROOT = H.parent; INC = ['-I', str(ROOT / 'include')]; E = '.exe' if os.name == 'nt' else ''
EXE = os.environ.get('CRUST') or str(ROOT / ('crust' + E))
def newest(): return max(p.stat().st_mtime for d in ('src', 'include') for p in (ROOT / d).glob('*.[ch]'))
def ready():
    """GCC builds crust, and that one builds crust again: safe from then on."""
    if os.environ.get('CRUST') or Path(EXE).exists() and Path(EXE).stat().st_mtime >= newest(): return EXE
    with tempfile.TemporaryDirectory() as d:
        q = Path(d) / ('crust' + E); gcc(q, ROOT); shutil.copytree(ROOT / 'include', Path(d) / 'include'); new = EXE + '.new'
        r = subprocess.run([str(q), str(ROOT / 'src' / 'crust.c'), '-o', new, '-O2'], capture_output=True, text=True)
        if r.returncode: raise SystemExit('crust does not accept itself:\n' + r.stdout[-3000:] + r.stderr[-3000:])
        os.replace(new, EXE); print('crust:', r.stdout.strip().splitlines()[-1])
    return EXE
def gcc(out, root, *flags):
    r = subprocess.run(['gcc', '-std=gnu17', '-O1', '-w', *flags, '-I', str(root / 'include'), str(root / 'src' / 'crust.c'), '-o', str(out), *([] if os.name == 'nt' else ['-pthread'])], capture_output=True, text=True)
    if r.returncode: raise SystemExit('GCC does not build crust:\n' + r.stderr[-3000:])
def altered(folder, *changes):
    """A crust that has other rules: (file in src, old text, new text)..."""
    d = Path(folder); shutil.copytree(ROOT / 'src', d / 'src', ignore=shutil.ignore_patterns('*.exe')); shutil.copytree(ROOT / 'include', d / 'include')
    for f, a, b in changes:
        q = d / 'src' / f; s = q.read_bytes().decode().replace('\r\n', '\n'); assert s.count(a) == 1, (f, a, s.count(a)); q.write_bytes(s.replace(a, b).encode())
    gcc(d / ('crust' + E), d); return str(d / ('crust' + E))
def lists(name): return re.findall(r'"(-[^"]+)"', re.search(rf'char \*const {name}\[\] = \{{(.*?)\n?\}};', (ROOT / 'src' / 'crust.c').read_text(encoding='utf-8').replace('\r\n', '\n').replace('#ifndef _WIN32\n    "-fstack-clash-protection",\n#endif', '' if os.name == 'nt' else '"-fstack-clash-protection",'), re.S)[1])
SAFE = lists('SAFE'); STRICT = [x for x in lists('STRICT') if x.startswith('-Werror') and x != '-Werror=format']
def limited(cmd, seconds=180):
    """Runs crust. If it never ends: what was still running is in the answer, as an error."""
    with tempfile.TemporaryFile() as o, tempfile.TemporaryFile() as e:
        p = subprocess.Popen(cmd, stdout=o, stderr=e); late = ''
        try: p.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            if os.name != 'nt':
                late = 'Error: crust never ends\n' + subprocess.run('ps -eo pid,ppid,stat,etimes,wchan:24,args | cut -c1-150 | grep -v "ps -eo" | tail -25; cat /proc/%d/task/*/syscall' % p.pid, shell=True, capture_output=True, text=True).stdout
            else: late = 'Error: crust never ends'
            p.kill(); p.wait()
        o.seek(0); e.seek(0); return subprocess.CompletedProcess(cmd, p.returncode, o.read().decode('utf-8', 'replace').replace('\r\n', '\n'), e.read().decode('utf-8', 'replace').replace('\r\n', '\n') + late)
def checked(path, out, exe=None, flags=()):
    """The C with checks of a file that is C or preprocessed already: (text or None, what crust said). A crash is said as such."""
    r = subprocess.run([exe or EXE, str(path), '--emit', '-o', str(out), *flags], capture_output=True); said = (r.stdout + r.stderr).decode('utf-8', 'replace').replace('\r\n', '\n')
    if r.returncode not in (0, 1) or r.stderr: return None, f'CRASH {r.returncode & 0xffffffff:#x} ' + said[-300:]
    return (Path(out).read_text(encoding='utf-8', errors='replace') if not r.returncode else None), said
if __name__ == '__main__': print(ready())

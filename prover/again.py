"""Starts crust over and over on a small program, several at once: does it always end, and always say the same? python again.py [seconds]"""
import sys, tempfile, time, tool
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
if __name__ == '__main__':
    tool.ready(); sec = float(sys.argv[1]) if len(sys.argv) > 1 else 45; t0 = time.time(); seen = Counter(); slow = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        f = Path(d) / 'a.c'; f.write_text('int f(int *p) { return *p; }\nint main(void) { int a[2] = {0}; return f(a) + a[1]; }\n')
        def one(_):
            t = time.time(); r = tool.limited([tool.EXE, str(f), '--check'], 60); return f'{r.returncode} {r.stdout.strip()} {r.stderr.strip()}'.strip(), time.time() - t
        with ThreadPoolExecutor(8) as ex:
            while time.time() - t0 < sec:
                for what, s in ex.map(one, range(40)): seen[what] += 1; slow = max(slow, s)
    good = [w for w in seen if w.startswith('0 SAFE')]; bad = [w for w in seen if w not in good]
    for w in bad: print('WRONG', seen[w], 'x', w[:2500])
    print(sum(seen.values()), f'runs, {sum(seen[w] for w in bad)} wrong, slowest {slow:.1f} s'); raise SystemExit(bool(bad) or len(good) != 1)

# crust

Memory safety like Rust's, for C.

You write normal C and add a few notes, such as `OWNED` or `COUNT(n)`. `crust` then checks the program and builds it with GCC:

- **When compiling** it follows who owns memory, who borrows it, and for how long. Use after free, double free, dangling pointers and data races are errors, and nothing is built.
- **When running,** an index, a NULL or a length that could not be proved gets a check. If one fails, the program stops with a message. It never goes on with bad memory.

The notes are macros that expand to nothing, so any C compiler can still build the program.

```c
#include "notes.h"
struct list { int *v OWNED OPT COUNT(cap); size_t n, cap; };

int *at(struct list *l, size_t i) FROM(l) { return &l->v[i]; }

int *p = at(&l, 0);
push(&l, 5);
*p = 1;     /* error: p is used, but push() may have freed what it points into */
```

There are threads too: `parallel`, `mutex`, `GUARDED`, `condition`. All rules are in [RULES.md](RULES.md).

## Use

You need Python 3.12 or newer and GCC, both in `PATH`, on a 64-bit system. Nothing else.

```
./crust program.c -o program            Linux, macOS
crust program.c -o program.exe          Windows
crust program.c --check                 only say what is wrong, and which checks stay
```

On macOS `gcc` is really Clang, which does not work here. Run `brew install gcc`, and put a link called `gcc` to it first in `PATH`.

## Tests

```
cd prover
python tests.py                         memory rules: programs that must work, be refused, or stop
python tests2.py
python tests3.py                        threads
python stress.py                        sleeping threads, many times
python attack.py 60 1                   breaks programs at random; what still builds may never touch wrong memory (Windows, Linux)
python attack_threads.py 60 1           the same for threads, with a race detector
python weaken_threads.py                turns rules off one by one: the tests have to notice
python programs/bench.py                speed against plain C, and Rust if it is installed
```

GitHub runs them on Windows, Linux (x86-64 and ARM) and macOS (ARM) after every push.

## crust in crust

`crust` is Python today (`prover/`). It is being rewritten in C with its own notes (`src/`), one part at a time. The Python version stays until both give the same answers.

| Part | |
|---|---|
| Reading C | done: `src/base.h`, `words.h`, `read.h`, `parse.h` |
| Ownership, and the C with checks | done: `src/types.h` works out what every expression is, `src/owners.h` who owns and borrows what, `src/write.h` writes out the C with its checks, `src/unit.h` puts the whole file together |
| Threads | done: `src/threads.h`: what threads may share, which mutex is locked where, and `parallel()` |
| Solver | left out: ordinary C never used it. What needed it is checked when the program runs, or refused |
| The command | next |

`python prover/same_read.py 60 1` builds the new part with crust and compares it with the Python version, on all tests and on programs broken at random.

## What it does not promise

`crust` is new. It is tested, not proved, and holes were found and closed along the way, so there may be more.
What it leaves out is listed at the end of [RULES.md](RULES.md).

## License

[MIT](LICENSE)

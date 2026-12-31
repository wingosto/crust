# crust

Memory safety like Rust's, for C.

You write normal C and add a few notes, such as `OWNED` or `COUNT(n)`. `crust` then checks the program and builds it with GCC:

- **When compiling** it follows who owns memory, who borrows it, and for how long. Use after free, double free, dangling pointers and data races are errors, and nothing is built.
- **When running,** an index, a NULL or a length that could not be proved gets a check. If one fails, the program stops with a message. It never goes on with bad memory.

The notes are macros that expand to nothing in a normal build, so GCC and Clang can still build the program without `crust`. It then has no checks, and memory from `malloc` does not start as zero.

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

You need GCC in `PATH`, on a 64-bit system. Nothing else. It is tested with GCC 13, 15 and 16. Build `crust` once, in this folder:

```
gcc -O2 -w -pthread -Iinclude src/crust.c -o crust          Linux, macOS
gcc -O2 -w -Iinclude src/crust.c -o crust.exe               Windows
```

`crust` is written in its own safe C, so it can build itself from then on, with all checks: `./crust src/crust.c -o crust2`, and put that one in its place. It looks for the folder `include` next to it.

```
./crust program.c -o program            Linux, macOS
.\crust program.c -o program.exe        Windows
```

The rest is the same everywhere:

```
crust a.c b.c -o program -O2 -lm        several files, GCC's flags and libraries
crust a.c -c -o a.o                     one file of a program that is built in another way
crust program.c --check                 only say what is wrong, and which checks stay
crust program.c --emit -o safe.c        the C with its checks, as GCC gets it
crust old.c --notes -o new.c            a copy with the notes that crust can guess
crust a.c b.c --notes -o folder         the same for several files, with their headers
```

Without a `-O` flag it builds with `-O3`. Flags that could change what the code means, such as `-Ofast`, are refused.

### A program without notes

`--notes` is where to start with a program that has no notes yet. It writes a copy in which it has added the notes it can guess, and `TAKE()` where memory is
freed that a list or struct still has, and lists them:

```
old.c:4: after next: OWNED OPT
old.c:9: after v: COUNT(n)
old.c:15: after ): OWNED OPT COUNT(n)
```

If `-o` names a folder and not a `.c` file, the copies go there, together with the headers of the program that they include. Files keep the folders that they were in.
What one file shows counts for the others: a function in a header gets its notes there too. `crust` never writes over your files, nor over any other file that is there already.

It goes by the loops around an index, by the functions that a pointer is given to, by what a function returns, and for the members of a struct by what is put
in them, freed and compared with NULL. A function may return what it made (`OWNED`), a part of a parameter (`FROM(list)`), or something that is always there, such as a global or fixed text (`FROM(0)`).
In a header the notes use the names that the parameters have there. A parameter without a name gets one if a note needs it. There are no notes for globals and locals.

Notes are not always enough. Where a program changes a pointer in a struct and later, after other things, its length, or frees `v[--n]`,
the code itself has to change. `crust new.c --check` says where. These are guesses, but a wrong one is no risk: `crust` checks them like notes that you wrote, and then
refuses the program or stops it.

This was measured on 407 C files from TheAlgorithms/C, cJSON and inih that `crust` refused without notes. With only the guessed notes it accepts 134 of them.
63 of those are programs that could be run and compared. 59 do the same as before. Four stop: two read outside their array in plain C too, and for two the guess was too short.

On macOS `gcc` is really Clang, which does not work here. Run `brew install gcc`, and put a link called `gcc` to it first in `PATH`.

## Tests

The tests need Python 3.12. They build `crust` first if it is older than its source.

```
cd prover
python tests.py                         memory rules: programs that must work, be refused, or stop
python tests2.py
python tests3.py                        threads
python tests4.py                        the command: several files, flags
python tests5.py                        qsort, strtok, memchr, strtod, div, and the order inside an expression
python tests6.py                        lists of pointers, and the address of a pointer
python tests7.py                        the notes that --notes guesses
python tests8.py                        a pointer and its length in a struct, changed one after the other
python tests9.py                        attacks by hand: notes in unusual places, and files that do not agree
python tests10.py                       lists of rows, int **v, whose length is a variable
python tests11.py                       arrays whose size is a variable, int v[n]
python broken.py 60 1                   programs that are wrong: the right errors, and never a crash
python stress.py                        sleeping threads, many times
python attack.py 60 1                   breaks programs at random; what still builds may never touch wrong memory (Windows, Linux)
python attack_pairs.py 60 1             the same for a pointer and its length in a struct (Windows, Linux)
python attack_arrays.py 60 1            the same for arrays whose size is a variable (Windows, Linux)
python attack_rows.py 60 1              the same for lists of rows (Windows, Linux)
python attack_files.py 60 1             the same for programs of several files that do not agree (Windows, Linux)
python attack_results.py 60 1           the same for what functions promise of their results (Windows, Linux)
python attack_threads.py 60 1           the same for threads, with a race detector (Windows, Linux)
python attack_loops.py 60 1             random loops: with and without checks they have to do the same
python weaken_threads.py                turns rules off one by one: the tests have to notice
python programs/bench.py                speed against plain C, and Rust if it is installed
```

GitHub runs them on Windows, Linux (x86-64 and ARM) and macOS (ARM) after every push. Not there: `attack_loops.py` and `weaken_threads.py`, and on macOS the attacks.

## Speed

In eleven small programs `crust` is on average about 4% slower than plain C, and safe Rust about 5%: see [BENCH.md](BENCH.md).

## How it is made

`crust` is written in crust: safe C with its own notes, in `src/`. One function is `UNSAFE`: the call of `system()` that starts GCC.

| File | |
|---|---|
| `base.h`, `words.h`, `read.h`, `parse.h`, `library.h` | read C, and what the functions of the C library promise |
| `types.h`, `owners.h` | what every expression is; who owns and borrows what |
| `write.h`, `threads.h`, `unit.h` | write the C with its checks; what threads may share; the whole file |
| `facts.h`, `crust.c` | whether several files agree; the command |

There is no solver: what cannot be shown with simple rules is checked when the program runs, or refused.

## What it does not promise

`crust` is new. It is tested, not proved, and holes were found and closed along the way, so there may be more.
What it leaves out is listed at the end of [RULES.md](RULES.md).

## License

[MIT](LICENSE)

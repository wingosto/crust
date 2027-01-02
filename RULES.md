# Safe C: the rules

Normal C plus notes. Notes are macros from `notes.h` that expand to nothing in a normal build, so GCC and Clang still build the program without
`crust`: then without checks, and without rule 8.

    crust program.c -o program.exe        build it safely (several .c files are fine)
    crust program.c --check               only say what is wrong, and which checks stay
    crust one.c -c -o one.o               one file of a program that is built in another way
    crust program.c --emit -o safe.c      the C with its checks, as GCC gets it
    crust old.c --notes -o new.c          a copy with the notes that crust can guess: a start for a program without notes
    crust a.c b.c --notes -o folder       the same for several files, with their headers

It works as in Rust:

- **When compiling:** who owns memory, who borrows it, and for how long. Breaking these is an error, and nothing is built.
- **When running:** an index, a NULL or a length that the compiler cannot prove gets a check. If it fails, the program stops
  and says where and why, such as `stopped: file.c:17: index out of bounds, or a null pointer [main]`. It never goes on with bad memory.

## The notes

| Note | Where | Meaning |
|---|---|---|
| `OWNED` | pointer, result | Whoever holds it frees it, once. Giving it away ends your use of it. |
| `T *p OWNED = l->v;` | local | Takes `v` out of `l`. It has to be put back before the function ends. |
| `TAKE(l->v)` | expression | Takes something owned out and leaves NULL or zero there. Also for a whole struct: `TAKE(a->v[i])`. |
| `FROM(x)` | result | Borrowed: valid as long as `x` is, and until `x` changes what it owns. `FROM(a, b)`: from either. `FROM(0)`: from a global, or written in the program. |
| `INTO(x)` | parameter | This pointer (or struct with pointers) is stored in `x`, so it has to live as long as `x`. |
| `OPT` | pointer | May be NULL. |
| `COUNT(n)` | pointer | Points to `n` elements. Without it, to one: using such a parameter as an array or as text is an error that says which note is missing. |
| `TEXT` | `char` pointer | Text with a zero at its end. `"..."` in the program is `const`: a `char *` may not point to it. In a struct: `const char *s TEXT` holds only `"..."` from the program; `const char *s OWNED TEXT` owns it. |
| `WITH(c)` | parameter | What the caller has to make sure of. |
| `GIVES(c)` | function | What is true of the result, called `it`. |
| `ATMOST(n)` | member | Never more than `n`. |
| `WHEN(c)` | union member | May only be used while `c` is true. What `c` looks at changes only together with the whole struct. |
| `*OWNED`, `*TEXT`... | after a star | What the pointers in a list are: see [Lists of pointers](#lists-of-pointers). |
| `STAYS` | pointer member | Is set once, when the struct is made. After that neither the pointer nor, through it, what it points to can be changed. |
| `UNSAFE` | function | Not checked, trusted, and always listed. Like `unsafe` in Rust. |

`BELOW(n)` is short for `WITH(x < n)`. `GROWS`, `FACT`, `EACH` and some others needed a slow solver, which `crust` no longer
has: using one is an error that says so. `ENDS` is left over too: a function with it cannot be called.

The notes of a function can be in the header, at its definition, or in both if they are the same.

`COUNT` and `GIVES` on a function are checked where it returns, and the caller goes by them. So they cannot use a parameter
that the function changes. An argument that the call itself may change is read once, before the call.

## The rules

1. Memory has one owner. Using it after it is freed or given away is an error, also through loops, `switch` and `goto`.
2. Only an owner may free. A pointer without `OWNED` is borrowed.
3. A borrowed pointer may not outlive what it points into: freed memory, a list that may have grown, or a block that ended.
   A `(type){...}` ends with its block too, and the body of an `if` or a loop is a block, also without `{ }`.
4. While a function may change what `x` owns, no other argument may point into `x`. Two members are two things: `put(&r->text, r->other.v)` is fine if
   both own all that they point to.
   The same goes for the parts of any expression, because C may work them out in any order: `l->v[0] = add(l, x);` is an
   error if `add` may move the list. Write `int k = add(l, x); l->v[0] = k;`.
   So is using a variable in one part that another part assigns, as in `v[i] + i++`. In C that is undefined.
5. `const` goes all the way down: through a `const` pointer nothing can be freed or replaced. A `const` local only borrows.
6. A pointer and its `COUNT` change together. Either in one assignment, `*l = (struct list){v, n, cap};`, or in statements right after each other, in any order:

       l->v = malloc(n * sizeof *l->v);
       if (!l->v) return 0;
       l->n = 0;
       l->cap = n;

   After the last one it is checked that the pointer leads to as many elements as `COUNT` says, and also where an `if` leaves halfway. Such an `if` has no `else`, and ends
   in `return`, `break`, `continue`, `goto` or `exit`. In between, only the first statement may call anything but `malloc`, `calloc`, `realloc` and `strlen`: another
   function could look at the struct while it is not right. Anything else between them ends the group, and then what came before has to fit by itself.
   So a length can become smaller alone, and a pointer can change alone if there is still enough behind it, or if it becomes `NULL` and has `OPT`.
   `COUNT`, `ATMOST` and `WHEN` in a struct may only name plain numbers of that same struct, not a part of an array or of a struct in it, and constants.
   If the `WHEN` of two members of a union can hold at once, and one of them has a pointer, neither may be used while both hold: the program stops.
7. No reading memory as another type, no numbers that become pointers, no removing `const`.
8. Memory from `malloc` and `realloc`, and all locals, start as zero.
9. A struct can hold borrowed pointers and be passed, returned and copied. The tool follows how long they are valid. A struct
   that owns something is moved, not copied: the old one cannot be used afterwards.
   Nothing may point into itself: `x.cur = x.buf`, `x.b = x.a` and rings of locals are errors, as in Rust. Keep an index instead.
10. A function pointer only takes a function with the same types **and the same notes**. Calling a NULL one stops the program.
11. All memory owned by globals and `static`s counts as one owner. After calling a function that uses such a global (also
    through others, a function pointer or another file), nothing borrowed from it may be used.
12. A global may not hold a borrowed pointer. What it starts as is checked in the file that makes it: functions need the notes of their place, and `OWNED` starts as `NULL`.
13. Nothing is promised to GCC without proof: `restrict` is ignored, attributes such as `noreturn` or `packed`, most
    `#pragma`s and flags such as `-Ofast` are refused.
14. No function or global may have the name of a function of the C library, unless it is `static`: other files, and the library itself, would use it.
    A function without source here must be `UNSAFE`. About 130 library functions are known: memory, `str...`, `ctype.h`,
    `math.h`, files (`fopen fgets fread fprintf fclose`...), `printf snprintf sscanf`, `sprintf` (the program stops when the text does not fit), and `assert`. Not `gets`.
15. Some of them are read in a special way:
    - `qsort(v, n, sizeof *v, cmp)`: `cmp` is a function `int cmp(const void *a, const void *b)` in the same file that casts `a` and `b`, or puts
      them in variables, as pointers to what is in the array. It may not change them, nor use globals that own memory if the array belongs to one. The sort is
      crust's own merge sort: whatever `cmp` answers, it stays inside the array.
    - `strtok(s, " ")` and `strtok(NULL, " ")`: in one function, on one variable that does not change. How far it got is
      kept per function, not in the library, so two functions or threads do not disturb each other.
    - `strtod(s, &end)`, `strtol(s, &end, 10)` and the rest of that family: `end` points into `s`. `NULL` is fine too.
    - `memchr(v, c, n)` gives a pointer into `v`, which has to be an array of `char`.
    - `div(a, b)`, `ldiv` and `lldiv`: the program stops if `b` is 0.

## Lists of pointers

A note after a star is about that pointer, as with `*const`. So a list that owns its texts is:

```c
struct names { const char *OWNED OPT TEXT *v OWNED OPT COUNT(cap); size_t n, cap; };

l->v[i] = strdup("ann");                 /* the list owns it now */
const char *s = l->v[i];                 /* borrowed, until the list changes */
free(TAKE(l->v[i]));                     /* takes it out, and leaves NULL */
const char *last OWNED = TAKE(l->v[n]);
```

- Every entry follows the rules of a pointer in a struct. It can be `OWNED`, `OPT`, `TEXT` and `COUNT`: see [Rows](#rows). In an array of pointers the `COUNT` has
  to be a fixed number.
- It works for arrays too, `struct node *OWNED OPT child[4];`, and for a pointer that a function fills in: `void make(const char *OWNED OPT TEXT *out)`, called with `&l->v[i]`.
- The address of a local pointer goes to such a function too: `const char *s = NULL; make(&s);`. The local then follows what the note of the function says, so
  here `s` owns its text. This does not work for a parameter: copy it to a local first.
- A list of borrowed pointers has a note as well: `int *OPT v[2]`, or `const char *TEXT days[] = {"mon", "tue"}`.
- Freeing the list does not free what is in it, as in C: free the entries first. Forgetting that is a leak, not an error.
- A function that only reads the list takes `const char *OWNED OPT TEXT const *v COUNT(n)`. The comparison function of `qsort` casts to the same.
- A list whose entries have no notes can only be read.

### Rows

The `COUNT` of an entry says how long every row is. It can be a number in the same struct, or a parameter:

```c
struct graph { int nV; int *OWNED OPT COUNT(nV) *edges OWNED OPT COUNT(nV); };
int *OWNED OPT COUNT(w) *table(int h, int w) OWNED OPT COUNT(h);
int sum(int *OWNED OPT COUNT(w) const *a COUNT(h), int h, int w);

g->nV = n;
g->edges = calloc(n, sizeof *g->edges);                  /* all rows are NULL */
g->edges[i] = calloc(g->nV, sizeof(int));                /* a row: at least nV long, or NULL */
g->edges[v][w] = 1;
```

- All rows are at least that long, or `NULL`. This is checked when a row is put in the list, and when the list goes somewhere that says another length.
- The length of the rows can always become less. It can only become more while all rows are `NULL`, which is checked when it runs by looking at every row. So set it
  before the rows are made. Its address cannot be taken, and it is changed with `x = x + 1`, not `x++`.
- In a struct, the list has to be `OWNED`, and the length a plain number of that same struct.
- In a function, the length can only name what does not change there: a parameter or a local that is never assigned again, an `enum`. A local list has to be `OWNED`.
- For rows of different lengths, make a list of structs with a pointer and a length. `int ***` is not possible.

## Arrays with a variable size

`int dist[n];` works, also with more dimensions, and so does `int (*p)[n] = malloc(...)`.

- The size is worked out once, where the array is declared. When `n` changes after that, the array and all checks keep the old size.
- The program stops when the size is below zero, or the array is over 1 GB. A smaller one can still be too big for the stack: then the system stops the program, as with
  a fixed array.
- It starts with zeros, as every variable does here. It cannot start with a list: use `memset` or a loop.
- As a parameter, `int v[n]` is the same as `int *v COUNT(n)`. `int a[n][m]` is refused there, and so is `sizeof(int[n])`: write `n * sizeof(int)`.

## Threads

`#include "parallel.h"`. It also works in plain C, without the checks.

```c
struct shared { mutex m; long total GUARDED(m); _Atomic size_t next; const int limit; };
struct job { struct shared *s; const int *in COUNT(n); int *out COUNT(n); size_t n; };

void work(struct job *j)
{
    struct shared *s = j->s; long mine = 0;
    for (size_t i = 0; i < j->n; i++) { j->out[i] = j->in[i] * 2; mine += j->in[i]; }
    lock(&s->m); s->total += mine; unlock(&s->m);
}

parallel(work, jobs, n);      /* work(&jobs[i]) for every i < n, on all cores; returns when all are done */
```

- **Memory of a job:** two jobs may read the same memory. If one can write or free it, no other job may reach it. This is asked once, before the threads start, and stops the program if it does not hold.
- **Shared and written:** only a struct of `_Atomic` numbers, `mutex`es, `const` numbers, and members that are `GUARDED(m)`.
- **`GUARDED(m)`:** may only be used where `m` is locked on every way there. Use it through a pointer variable that does not change, as `s` above. `lock` and `unlock` belong in the same function.
- **What can be `GUARDED`:** numbers, `OWNED` pointers, and arrays and structs of those, all the way down. No borrowed pointers, and no `mutex` or `_Atomic` inside it. A pointer with a `COUNT` goes in a struct with its length, and that struct is `GUARDED`.
- **Pointers into it** end at `unlock`, like the guard of a `Mutex` in Rust. What is taken out without `TAKE` has to be put back before that. What you give to it belongs to it: older pointers to that memory end too.
- **Sleeping until there is work:** a `condition` is all zero at the start too. `wait_on(&s->more, &s->m);` sleeps until another thread calls `wake_one(&s->more);` or `wake_all(&s->more);`. `m` has to be locked. It is unlocked during the sleep, so pointers into what it guards end there, as at `unlock`. It can wake up for nothing, so ask again in a loop.
- **Not longer than:** `wait_until(&s->more, &s->m, end);` also stops sleeping when `time_ms()` is `end`. `time_ms()` gives milliseconds from a clock that only goes forward.
- **Globals in a thread:** only constant ones, `_Atomic` ones, `mutex`es and `GUARDED` ones. The same goes for every function the thread calls, in all files.
- **A `mutex`** starts as zero, and needs no init or destroy. A struct with one cannot be copied or overwritten as a whole.
- **More pointers behind a pointer** (a tree): jobs may all read it (`const`) if the job has no other pointer to write through, or each may own its own.
- **Not in a thread:** calls through pointers, `exit`, `rand`, `getenv`, `strerror`, `perror`, `system`.
- **A note on a function** (`COUNT`, `WITH`, `GIVES`) cannot use something `GUARDED` or `_Atomic`.
- `atomic_fetch_add` and the like, `atomic_load`, `atomic_store`, `atomic_exchange` and `atomic_compare_exchange_strong`/`_weak` work, for numbers.

A list that all threads add to, with the `push` of the example below:

```c
struct shared { mutex m; struct list l GUARDED(m); };

void work(struct job *j)
{
    struct shared *s = j->s;
    lock(&s->m);
    push(&s->l, 5);
    int *p = &s->l.v[0];
    unlock(&s->m);
    *p = 1;          /* error: p is used, but what it points into is GUARDED by s->m, which was unlocked */
}

lock(&s.m); struct list l = TAKE(s.l); unlock(&s.m);      /* take all of it out: now it is yours */
```

A queue: threads without work sleep.

```c
struct shared { mutex m; condition more; struct list l GUARDED(m); };

lock(&s->m);                                              /* put something in */
push(&s->l, 5);
unlock(&s->m);
wake_one(&s->more);

lock(&s->m);                                              /* take something out */
while (!s->l.n) wait_on(&s->more, &s->m);
int x = s->l.v[s->l.n - 1];
s->l.n--;
unlock(&s->m);
```

The same, but give up after 100 milliseconds:

```c
long long end = time_ms() + 100;
lock(&s->m);
while (!s->l.n && time_ms() < end) wait_until(&s->more, &s->m, end);
if (s->l.n) s->l.n--;                                     /* ask what happened: it can be both late and there */
unlock(&s->m);
```

There may be more jobs than cores: if a thread goes to sleep while a job has not started yet, an extra thread starts for it.

All files of a program have to declare a shared global, struct or function in the same way. In a note the value of a constant counts, not its name.
That also holds for a struct that gets from one file to another through a third, which does not know what is in it.

## Example

```c
struct list { int *v OWNED OPT COUNT(cap); size_t n, cap; };

void push(struct list *l, int x)
{
    if (l->n == l->cap) {
        size_t n = l->n, cap = l->cap ? l->cap * 2 : 4;
        int *v OWNED = l->v;                                    /* take it out */
        v = realloc(v, cap * sizeof *v);
        if (!v) abort();
        *l = (struct list){v, n, cap};                          /* put it back */
    }
    l->v[l->n] = x;
    l->n++;
}
int *at(struct list *l, size_t i) FROM(l) { return &l->v[i]; }

int *p = at(&l, 0);
push(&l, 5);
*p = 1;              /* error: p is used, but push() may have freed what it points into */
```

## What it does not promise

- **Threads outside `parallel()`.** Only `parallel()` starts threads. The runtime in `include/parallel_run.h` is trusted. A deadlock is possible, as in Rust: the program then hangs. So does one that sleeps and is never woken.
- **`UNSAFE` functions**, the C library itself, and unchecked code that calls checked functions with wrong arguments.
- **Leaks and wrong answers.** Rust does not rule these out either. A full stack stops the program cleanly.
- **The tool itself** is new. It is tested with small programs, planted bugs and random attacks (`prover/attack.py`), not proved.
  Holes were found and closed this way, so more may be left.

## Safe code that is refused today

`pthread_create` and `CreateThread` (use `parallel()`), `goto` backwards, arrays of pointers without notes that change, the address of a pointer (`&p`) for a function that does not say what it leads to, a function that returns `"text"`, borrowed pointers in globals, parameters that are
arrays of arrays with a variable size (`int a[n][m]`), structs with a flexible array at the end, unions without `WHEN`, `bsearch` and functions of your own that take `void *`,
a borrowed pointer to something that may end in the list of an array (`struct s a[1] = {{&x}};`: start with `{0}`, then `a[0] = (struct s){&x};`),
a whole struct with pointers as one value in the list of an array or a global (`struct s a[1] = {b};`: use `a[0] = b;`),
functions with `...` of your own, `setjmp`, assembly, and structures with two owners (a doubly linked list, a graph with
pointers: use indexes, as in Rust). There is no `Rc`, and no generics: that stays C.

## Speed

A simple inner loop (`for (..; j < n; j++)`, indexes that go up with `j`) is checked once before it starts, and then runs
without checks. Other checks in an innermost loop can stop the compiler from using vector instructions. Give a row to a small
function (`&a[i * n]` with `COUNT(n)`) and it is checked once a row. `prover/programs/bench.py` measures it, also against Rust.

GCC itself can be wrong: GCC 16.1 can delete a bounds check at `-O2` (`prover/gcc_ivopts_bug.c`), and can take an index that counts down for a constant.
`crust` turns those two steps off (`-fno-ivopts`, `-fno-tree-vrp`). GCC 16.2 works out the size of an array twice if it is a `const` variable: `crust` uses one that is not `const`.

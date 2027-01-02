# Benchmarks

Twelve small programs, each built three ways: as plain C with GCC, with `crust`, and as safe Rust. The percentages compare with plain C;
less is faster. All three print the same result.

| Program | What it does | C | C with crust | Rust |
|---|---|---|---|---|
| `words` | counts words in a hash table | 213 ms | 299 ms (+40%) | 238 ms (+12%) |
| `sort` | quicksort and heapsort | 338 ms | 346 ms (+3%) | 316 ms (-7%) |
| `matrix` | matrix product and a smoothed grid, a row at a time | 69 ms | 79 ms (+15%) | 71 ms (+4%) |
| `matrix_simple` | the same, with plain indexes | 72 ms | 79 ms (+10%) | 89 ms (+24%) |
| `tree` | search tree and linked list | 197 ms | 230 ms (+17%) | 217 ms (+10%) |
| `bytes` | Base64, checksum, sieve | 124 ms | 127 ms (+2%) | 115 ms (-8%) |
| `count` | counts the words in a file | 371 ms | 381 ms (+3%) | 85 ms (-77%), see below |
| `calc` | reads a formula and works it out many times | 242 ms | 222 ms (-8%) | 286 ms (+18%) |
| `t_primes` | threads: prime numbers | 192 ms | 194 ms (+1%) | 195 ms (+2%) |
| `t_matrix` | threads: matrix product | 49 ms | 54 ms (+9%) | 48 ms (-3%) |
| `t_groups` | threads: many lists, each with its own lock | 75 ms | 79 ms (+4%) | 82 ms (+9%) |
| `t_queue` | threads: a queue between makers and takers | 501 ms | 490 ms (-2%) | 594 ms (+19%) |

On average, without `count`, `crust` is about 8% slower than plain C and Rust is about 7% slower.

## How to read this

- **`count` compares libraries, not languages.** It reads a file with `fgetc`, which locks the file for every byte. With the version of `fgetc`
  that does not lock, plain C takes about half as long. The Rust program reads through a buffer without a lock.
- **Two compilers.** C goes through GCC, Rust through LLVM. Part of each difference comes from that and not from the safety.
- **Differences of a few percent mean little.** Between two runs most percentages moved by a few points, and that of Rust in `matrix_simple` by 15.
- **`words` pays for a bug in GCC.** One step of GCC 16.1 can delete a bounds check that is needed, so `crust` turns it off (see the end of
  [RULES.md](RULES.md)). Without that, `words` was 16% slower than plain C.
- **Small programs.** They show what checks cost in loops, tables, trees and threads. They do not say how a large program will do.
- The Rust versions use the same algorithms and no `unsafe`. Some are written line by line like the C, others in the usual Rust way.

## How it was measured

2 January 2027, Windows 11, Intel Core i7-11850H (8 cores, 16 threads). Best of 9 runs, taking turns, with the start of the program included.

| | Version | Options |
|---|---|---|
| C | GCC 16.1 | `-O3 -march=x86-64-v3` |
| C with crust | the same GCC | the same |
| Rust | rustc 1.101 | `opt-level=3`, `target-cpu=x86-64-v3`, `codegen-units=1`, `panic=abort` |

To repeat it, with GCC, Python and Rust installed:

    cd prover
    python programs/bench.py --table

The C programs are in `prover/programs`, the Rust ones in `prover/programs/rust`.

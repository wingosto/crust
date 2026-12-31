# Benchmarks

Twelve small programs, each built three ways: as plain C with GCC, with `crust`, and as safe Rust. The percentages compare with plain C;
less is faster. All three print the same result.

| Program | What it does | C | C with crust | Rust |
|---|---|---|---|---|
| `words` | counts words in a hash table | 156 ms | 181 ms (+16%) | 172 ms (+10%) |
| `sort` | quicksort and heapsort | 333 ms | 329 ms (-1%) | 309 ms (-7%) |
| `matrix` | matrix product and a smoothed grid, a row at a time | 68 ms | 76 ms (+11%) | 72 ms (+6%) |
| `matrix_simple` | the same, with plain indexes | 69 ms | 78 ms (+14%) | 75 ms (+9%) |
| `tree` | search tree and linked list | 155 ms | 172 ms (+11%) | 167 ms (+8%) |
| `bytes` | Base64, checksum, sieve | 113 ms | 116 ms (+3%) | 106 ms (-6%) |
| `count` | counts the words in a file | 362 ms | 369 ms (+2%) | 85 ms (-77%), see below |
| `calc` | reads a formula and works it out many times | 237 ms | 208 ms (-12%) | 287 ms (+21%) |
| `t_primes` | threads: prime numbers | 179 ms | 180 ms (+0%) | 181 ms (+1%) |
| `t_matrix` | threads: matrix product | 35 ms | 36 ms (+5%) | 35 ms (+2%) |
| `t_groups` | threads: many lists, each with its own lock | 51 ms | 54 ms (+6%) | 53 ms (+4%) |
| `t_queue` | threads: a queue between makers and takers | 433 ms | 434 ms (+0%) | 508 ms (+17%) |

On average, without `count`, `crust` is about 4% slower than plain C and Rust is about 5% slower.

## How to read this

- **`count` compares libraries, not languages.** It reads a file with `fgetc`, which locks the file for every byte. With the version of `fgetc`
  that does not lock, plain C takes about half as long. The Rust program reads through a buffer without a lock.
- **Two compilers.** C goes through GCC, Rust through LLVM. Part of each difference comes from that and not from the safety.
- **Differences of a few percent mean little.** Between two runs, the percentages moved by up to 4 points.
- **Small programs.** They show what checks cost in loops, tables, trees and threads. They do not say how a large program will do.
- The Rust versions use the same algorithms and no `unsafe`. Some are written line by line like the C, others in the usual Rust way.

## How it was measured

31 December 2026, Windows 11, Intel Core i7-11850H (8 cores, 16 threads). Best of 9 runs, taking turns, with the start of the program included.

| | Version | Options |
|---|---|---|
| C | GCC 16.1 | `-O3 -march=x86-64-v3` |
| C with crust | the same GCC | the same |
| Rust | rustc 1.101 | `opt-level=3`, `target-cpu=x86-64-v3`, `codegen-units=1`, `panic=abort` |

To repeat it, with GCC, Python and Rust installed:

    cd prover
    python programs/bench.py --table

The C programs are in `prover/programs`, the Rust ones in `prover/programs/rust`.

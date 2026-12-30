#ifndef NOTES_H
#define NOTES_H
/* COUNT(n): points to n of them. OWNED: whoever has it frees it, once. OPT: may be NULL. After a function: what it returns.
 * BELOW(n): a number less than n. ATMOST(n): never more than n. WITH(c): what a call has to see to. GIVES(c): what is true of `it`,
 * the result. IN(a): points to an element of a. FACT(struct, member, e, c): c is true of every e there, once it is made.
 * A pointer without COUNT points to one. Compilers see nothing of this. */
#ifdef CRUST_NOTES
#define COUNT(n) __count__(n)
#define OWNED __owned__
#define OPT __opt__
#define BELOW(...) __below__(__VA_ARGS__)
#define WITH(...) __with__(__VA_ARGS__)
#define GIVES(...) __gives__(__VA_ARGS__)
#define ATMOST(...) __atmost__(__VA_ARGS__)
#define IN(...) __in__(__VA_ARGS__)
#define STAYS __stays__
#define UNSAFE __unsafe__
#define TEXT __text__
#define INTO(...) __into__(__VA_ARGS__)
#define TAKE(p) __take__(p)
#define GROWS __grows__
#define FROZEN __deep__
#define ENDS __ends__
#define FROM(...) __from__(__VA_ARGS__)
#define WHEN(...) __when__(__VA_ARGS__)
#define KEEPS(...) __keeps__(__VA_ARGS__)
#define AFTER(...) __after__(__VA_ARGS__)
#define ADDS(...) __adds__(__VA_ARGS__)
#define ALLOWANCE(...) __budget__(__VA_ARGS__)
#define SUM_IN(...) __sum__(__VA_ARGS__)
#define UNIQUE(...) __unique__(__VA_ARGS__)
#define EACH(...) __each__(__VA_ARGS__)
#define FILLS(...) __fills__(__VA_ARGS__)
#define UNTOUCHED __fixed__
#define FACT(...) __fact__(__VA_ARGS__)
#else
#define COUNT(n)
#define OWNED
#define OPT
#define BELOW(...)
#define WITH(...)
#define GIVES(...)
#define ATMOST(...)
#define IN(...)
#define STAYS
#define UNSAFE
#define TEXT
#define INTO(...)
#define TAKE(p) ({ __typeof__(p) take_ = (p); (p) = (__typeof__(p)){0}; take_; })     /* takes it out and leaves NULL or zero */
#define GROWS
#define FROZEN
#define ENDS
#define FROM(...)
#define WHEN(...)
#define KEEPS(...)
#define AFTER(...)
#define ADDS(...)
#define ALLOWANCE(...)
#define SUM_IN(...)
#define UNIQUE(...)
#define EACH(...)
#define FILLS(...)
#define UNTOUCHED
#define FACT(...)
#endif
#endif

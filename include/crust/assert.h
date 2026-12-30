/* assert() for programs that crust reads: only crust looks in this folder. It prints what is wrong and ends the program. */
#undef assert
#ifdef NDEBUG
#define assert(x) ((void)0)
#else
#include <stdio.h>
#include <stdlib.h>
#define assert(x) ((x) ? (void)0 : (void)(fprintf(stderr, "%s:%d: assert failed: %s\n", __FILE__, __LINE__, #x), abort()))
#endif
#ifndef static_assert
#define static_assert _Static_assert
#endif

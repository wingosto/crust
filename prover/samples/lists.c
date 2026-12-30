#include "notes.h"
int cell = 5;
struct s { int *p OPT; int n; };
struct o { struct s in; };
int local(void) { int x = 3; struct s a[1] = {{&x, 1}}; return a[0].n; }
int deep(void) { int x = 3; struct o a[1] = {{{&x, 1}}}; return a[0].in.n; }
int plain(void) { int x = 3; int *a[2] = {&x, &x}; return *a[1]; }
int fine(void) { struct s a[1] = {{&cell, 1}}; int *b[2] = {&cell, &cell}; return a[0].n + *b[1]; }
int after(void) { int x = 3; struct s a[1] = {0}; a[0] = (struct s){&x, 1}; return a[0].n; }
int main(void) { return local() + deep() + plain() + fine() + after(); }

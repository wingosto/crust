#include <assert.h>
#include <string.h>
#include "notes.h"
static int all(const int *a COUNT(n), int n) { int s = 0; for (int i = 0; i < n; i++) s += a[i]; return s; }
int index_it(int *a, int n) { return a[n]; }
int address(int *a, int n) { int *p = &a[n]; return *p; }
int chars(const char *s, int n) { return s[n]; }
int text(const char *s) { return (int)strlen(s); }
int more(const int *a, int n) { return all(a, n); }
int one(const int *a, const int *b COUNT(n), int n) { assert(n > 1); return *a + a[0] + all(a, 1) + b[1]; }
int main(void) { int x[2] = {1, 2}; assert(one(x, x, 2)); return index_it(x, 1) + address(x, 1) + chars("a", 1) + text("a") + more(x, 2); }

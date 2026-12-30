#include <stdio.h>
#include <string.h>
#include "notes.h"
struct s { char *p TEXT; int k; }; struct t { struct s in; }; struct c { char *p COUNT(4); };
static void put_it(char *p COUNT(2)) { p[0] = 'x'; }
static void put_text(char *p TEXT) { p[0] = 'x'; }
int a1(void) { "abc"[0] = 'x'; return 0; }
int a2(void) { char *p = "abc"; p[0] = 'x'; return 0; }
int a3(void) { char *p; p = "abc"; p[0] = 'x'; return 0; }
int a4(void) { put_it("abc"); return 0; }
int a5(void) { put_text("abc"); return 0; }
int a6(void) { struct s a = {"abc"}; a.p[0] = 'x'; return 0; }
int a7(void) { struct s a = {0}; a.p = "abc"; a.p[0] = 'x'; return 0; }
int a8(void) { struct t a = {{"abc", 1}}; a.in.p[0] = 'x'; return 0; }
int a9(void) { struct c a = {0}; a = (struct c){"abc"}; a.p[0] = 'x'; return 0; }
int b1(void) { static char *t[2] TEXT = {"a", "b"}; t[0][0] = 'x'; return 0; }
int b2(int k) { char b[4] = "ab"; char *p = k ? b : "abc"; p[0] = 'x'; return 0; }
int b3(void) { char *p = (char *)"abc"; p[0] = 'x'; return 0; }
int b4(void) { char *p = "abc" + 1; p[0] = 'x'; return 0; }
char *b5(void) FROM(0) TEXT { return "abc"; }
int b6(void) { sprintf("abc", "%d", 1); return 0; }
int b7(void) { strcpy("abc", "x"); return 0; }
int b8(void) { memset("abc", 0, 2); return 0; }
int c1(char *s) { return sprintf(s, "%d", 12); }
int ok(void) { const char *p = "abc"; char b[] = "abc"; b[0] = 'x'; return b[0] + p[0] + sprintf(b, "%.3s", p); }
int main(void) { return ok() - b2(0) + a1() + a2() + a3() + a4() + a5() + a6() + a7() + a8() + a9() + b1() + b3() + b4() + b5()[0] + b6() + b7() + b8() + c1("a"); }

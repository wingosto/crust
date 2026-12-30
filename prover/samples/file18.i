# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2

int body(int argc, char **argv) { int a = 1, *p = &a, b[3] = { 1, 2 }, c[2][3], n = sizeof(int) + sizeof a + sizeof(a) + sizeof(int *) * sizeof(struct tag3 { int x; }); struct tag3 { int x; char y[4]; }; struct tag3 s = { 1, "abc" }, *q = &s; static int count, count2 = 4; static const int tab[2] = { 1, 2 }; ; const int k = (int)a + (unsigned char)b[1] * (int)-1; int (*f)(int, char **) = body; void (*g)(void) = 0;
  if (a) b[0] = 1; else if (b[1]) { a++; } else ; if (a) if (b[0]) a--; else a = 2; while (a--) continue; do a++; while (a < 3); do { break; } while (0); for (int i = 0, j = 1; i < 3; i++, j--) { } for (;;) break; for (a = 0; ; ) { break; } for (; a < 3; a++) ;
  switch (a) { case 1: case B: a = 2; break; case 'x': { } default: a = 3; } goto out; label1: a = 1; label2: out: q->x = s.y[1] + (*q).x + q->y[a + 1]; s = (struct tag3){ 5, { 1 } }; q = &(struct tag3){ .x = 1, .y = { 2 } }; f(1, argv)[2]->z.w++; ((a)); (void)a; (*f)(1, 0); x ? y : z ? w : (v, u); return; return a, b[0]; extern int no; }
int body2(void) { register int r; } int body3(void) { int x = 1 } int body4(void) { asm("x"); } int body5(void) { __asm__("x"); } int body6(void) { a = [1]; } int body7(void) { int; struct s { int x; } ; union u { int z; } v; enum { LOCAL = 3 } l; l = LOCAL; __take__(v.z); stdin; } int body8(void) { do x; if (1) ; } void body9(void) { case 1 ? 2 : 3: ; default : ; sizeof (int){1}; sizeof (int) - 1; -(int)1; (int)(1)[2]; }

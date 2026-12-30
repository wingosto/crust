# 1 "/usr/include/x.h" 1 3
typedef unsigned long long size_t; typedef long long ptrdiff_t; typedef struct file_ { int x; } FILE; extern _Noreturn void exit(int); extern void *malloc(size_t n);
typedef _Atomic size_t atomic_size_t; __extension__ typedef long long wide; static inline int sys(int x) { return x; }
# 1 "t.c" 2

enum e { A, B = 5, C, D = -3, E, F = sizeof(int), G, H = 1 << 4 | 3, I = 0x10u * 2 - 7, J = 010, K, L_ = 'a', M, N = B + C, O = 1 + -2, P = 0b101, Q = -(3) - 4, R = 5 % 2, S };
enum e e1; enum { X1, X2, } e2; enum never e3; enum big { Y1 = 0xFFFFFFFFFFFFFFFFull, Y2, Y3 = 9223372036854775807 }; typedef enum { T1 = -1 } te; typedef int same; typedef same same; typedef same same2; typedef same2 same; typedef same2 *same; same s3; const te tv = T1;
int prec(int a, int b, int c) { return a || b && c | a ^ b & c == a != b < c > a <= b >= c << a >> b + c - a * b / c % a, a = b += c -= a *= b /= c %= a &= b |= c ^= a <<= b >>= c; }
int prec2(int a, int b, int c) { return a ^ b | c ^ a & b ^ c && a | b || c == a & b != c ? a ? b : c : b ? c : a, !~-+a - -b - --c + ++a + a++ + b-- & *&a; }

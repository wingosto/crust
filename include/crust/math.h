/* math.h for programs that crust reads: only crust looks in this folder. The functions are those of the C library; what a system's
 * own math.h makes of isnan() and the like is different everywhere, and here it is what GCC has for it. */
#ifndef CRUST_MATH_H
#define CRUST_MATH_H
typedef double double_t; typedef float float_t;
#define F1(name) double name(double); float name##f(float); long double name##l(long double);
#define F2(name) double name(double, double); float name##f(float, float); long double name##l(long double, long double);
F1(acos) F1(asin) F1(atan) F1(cos) F1(sin) F1(tan) F1(acosh) F1(asinh) F1(atanh) F1(cosh) F1(sinh) F1(tanh)
F1(exp) F1(exp2) F1(expm1) F1(log) F1(log10) F1(log1p) F1(log2) F1(logb) F1(cbrt) F1(fabs) F1(sqrt) F1(erf) F1(erfc) F1(lgamma) F1(tgamma)
F1(ceil) F1(floor) F1(nearbyint) F1(rint) F1(round) F1(trunc)
F2(atan2) F2(hypot) F2(pow) F2(fmod) F2(remainder) F2(copysign) F2(nextafter) F2(fdim) F2(fmax) F2(fmin)
#undef F1
#undef F2
double fma(double, double, double); float fmaf(float, float, float); long double fmal(long double, long double, long double);
double ldexp(double, int); float ldexpf(float, int); long double ldexpl(long double, int);
double scalbn(double, int); float scalbnf(float, int); long double scalbnl(long double, int);
double frexp(double, int *); float frexpf(float, int *); long double frexpl(long double, int *);
double modf(double, double *); float modff(float, float *); long double modfl(long double, long double *);
int ilogb(double); int ilogbf(float); int ilogbl(long double);
long lround(double); long lroundf(float); long lroundl(long double); long lrint(double); long lrintf(float); long lrintl(long double);
long long llround(double); long long llroundf(float); long long llroundl(long double); long long llrint(double); long long llrintf(float); long long llrintl(long double);
#define isnan(x) __builtin_isnan(x)
#define isinf(x) __builtin_isinf_sign(x)
#define isfinite(x) __builtin_isfinite(x)
#define isnormal(x) __builtin_isnormal(x)
#define signbit(x) __builtin_signbit(x)
#define isgreater(x, y) __builtin_isgreater(x, y)
#define isgreaterequal(x, y) __builtin_isgreaterequal(x, y)
#define isless(x, y) __builtin_isless(x, y)
#define islessequal(x, y) __builtin_islessequal(x, y)
#define islessgreater(x, y) __builtin_islessgreater(x, y)
#define isunordered(x, y) __builtin_isunordered(x, y)
#define HUGE_VAL __builtin_huge_val()
#define HUGE_VALF __builtin_huge_valf()
#define HUGE_VALL __builtin_huge_vall()
#define INFINITY __builtin_inff()
#define NAN __builtin_nanf("")
#define FP_NAN 0
#define FP_INFINITE 1
#define FP_ZERO 2
#define FP_SUBNORMAL 3
#define FP_NORMAL 4
#define fpclassify(x) __builtin_fpclassify(FP_NAN, FP_INFINITE, FP_NORMAL, FP_SUBNORMAL, FP_ZERO, x)
#if !defined(__STRICT_ANSI__) || defined(_USE_MATH_DEFINES) || defined(_GNU_SOURCE) || defined(_DEFAULT_SOURCE) || defined(_XOPEN_SOURCE)
#define M_E 2.7182818284590452354
#define M_LOG2E 1.4426950408890634074
#define M_LOG10E 0.43429448190325182765
#define M_LN2 0.69314718055994530942
#define M_LN10 2.30258509299404568402
#define M_PI 3.14159265358979323846
#define M_PI_2 1.57079632679489661923
#define M_PI_4 0.78539816339744830962
#define M_1_PI 0.31830988618379067154
#define M_2_PI 0.63661977236758134308
#define M_2_SQRTPI 1.12837916709551257390
#define M_SQRT2 1.41421356237309504880
#define M_SQRT1_2 0.70710678118654752440
#endif
#endif

/* The words the tool knows: X(name, text, what it is). LEVEL(n): how strongly an operator between two values binds. */
#define BASE 1
#define STORE 2
#define QUAL 4
#define NOTE 8
#define WITHARG 16
#define HARMLESS 32
#define VECWORD 64
#define LOOSE 128
#define SPEC 256
#define SETS 512
#define SIGN 1024
#define THREAD 2048      /* what parallel.h makes of its words */
#define ATOMF 4096
#define KNOWNF 8192
#define FORMATF 16384
#define LEVEL(n) ((n) << 16)
#define WORDS(X) \
    X(NONE, "", 0) \
    X(LPAR, "(", LOOSE) X(RPAR, ")", LOOSE) X(LBRA, "[", LOOSE) X(RBRA, "]", LOOSE) X(LCUR, "{", 0) X(RCUR, "}", 0) \
    X(COMMA, ",", LOOSE) X(SEMI, ";", 0) X(COLON, ":", LOOSE) X(COLON2, "::", LOOSE) X(GNU, "gnu", LOOSE) X(DOT, ".", 0) X(DOTS, "...", 0) X(ARROW, "->", 0) X(ASK, "?", 0) \
    X(SET, "=", SETS) X(SETADD, "+=", SETS) X(SETSUB, "-=", SETS) X(SETMUL, "*=", SETS) X(SETDIV, "/=", SETS) X(SETMOD, "%=", SETS) X(SETAND, "&=", SETS) X(SETOR, "|=", SETS) X(SETXOR, "^=", SETS) X(SETSHL, "<<=", SETS) X(SETSHR, ">>=", SETS) \
    X(ADD, "+", SIGN | LEVEL(9)) X(SUB, "-", SIGN | LEVEL(9)) X(MUL, "*", SIGN | LEVEL(10)) X(DIV, "/", LEVEL(10)) X(MOD, "%", LEVEL(10)) \
    X(AND, "&", SIGN | LEVEL(5)) X(OR, "|", LEVEL(3)) X(XOR, "^", LEVEL(4)) X(SHL, "<<", LEVEL(8)) X(SHR, ">>", LEVEL(8)) \
    X(LAND, "&&", LEVEL(2)) X(LOR, "||", LEVEL(1)) X(EQ, "==", LEVEL(6)) X(NE, "!=", LEVEL(6)) X(LT, "<", LEVEL(7)) X(GT, ">", LEVEL(7)) X(LE, "<=", LEVEL(7)) X(GE, ">=", LEVEL(7)) \
    X(NOT, "!", SIGN) X(INV, "~", SIGN) X(INC, "++", SIGN) X(DEC, "--", SIGN) X(ZERO, "0", 0) \
    X(VOID, "void", BASE) X(CHAR, "char", BASE) X(SHORT, "short", BASE) X(INT, "int", BASE) X(LONG, "long", BASE) X(SIGNED, "signed", BASE) X(UNSIGNED, "unsigned", BASE) X(FLOAT, "float", BASE) X(DOUBLE, "double", BASE) X(BOOL, "_Bool", BASE) \
    X(UINT, "unsigned int", 0) X(LLONG, "long long", 0) \
    X(STATIC, "static", STORE) X(EXTERN, "extern", STORE) X(TYPEDEF, "typedef", STORE | VECWORD) X(REGISTER, "register", STORE) X(INLINE, "inline", STORE) X(INLINE1, "__inline", STORE) X(INLINE2, "__inline__", STORE) X(NORETURN, "_Noreturn", STORE) X(EXTENSION, "__extension__", STORE) \
    X(CONST, "const", QUAL | VECWORD) X(RESTRICT, "restrict", QUAL) X(RESTRICT1, "__restrict", QUAL) X(RESTRICT2, "__restrict__", QUAL) \
    X(STRUCT, "struct", SPEC) X(UNION, "union", SPEC) X(ENUM, "enum", SPEC) X(VOLATILE, "volatile", SPEC) X(ATTRIBUTE, "__attribute__", SPEC | VECWORD) \
    X(ATTRIBUTE1, "__attribute", VECWORD) X(DECLSPEC, "__declspec", 0) X(ATOMIC, "_Atomic", 0) X(ASM2, "__asm__", 0) X(ASM, "asm", 0) X(ASSERT, "_Static_assert", 0) \
    X(N_COUNT, "__count__", NOTE | WITHARG) X(N_BELOW, "__below__", NOTE | WITHARG) X(N_WITH, "__with__", NOTE | WITHARG) X(N_GIVES, "__gives__", NOTE | WITHARG) X(N_ATMOST, "__atmost__", NOTE | WITHARG) \
    X(N_IN, "__in__", NOTE | WITHARG) X(N_EACH, "__each__", NOTE | WITHARG) X(N_FILLS, "__fills__", NOTE | WITHARG) X(N_UNIQUE, "__unique__", NOTE | WITHARG) X(N_ADDS, "__adds__", NOTE | WITHARG) X(N_BUDGET, "__budget__", NOTE | WITHARG) \
    X(N_FROM, "__from__", NOTE | WITHARG) X(N_WHEN, "__when__", NOTE | WITHARG) X(N_KEEPS, "__keeps__", NOTE | WITHARG) X(N_AFTER, "__after__", NOTE | WITHARG) X(N_INTO, "__into__", NOTE | WITHARG) X(N_GUARDED, "__guarded__", NOTE | WITHARG) \
    X(N_OWNED, "__owned__", NOTE) X(N_OPT, "__opt__", NOTE) X(N_FIXED, "__fixed__", NOTE) X(N_GROWS, "__grows__", NOTE) X(N_DEEP, "__deep__", NOTE) X(N_ENDS, "__ends__", NOTE) X(N_STAYS, "__stays__", NOTE) X(N_UNSAFE, "__unsafe__", NOTE) X(N_TEXT, "__text__", NOTE) \
    X(N_SUM, "__sum__", 0) X(N_FACT, "__fact__", 0) X(N_TAKE, "__take__", 0) \
    X(COUNT, "count", 0) X(WHEN, "when", 0) X(OWNED, "owned", 0) X(OPT, "opt", 0) X(TEXT, "text", 0) X(STAYS, "stays", 0) X(FROM, "from", 0) X(GUARDED, "guarded", 0) \
    X(BITS, "bits", 0) X(ATOM, "atomic", 0) X(INNER, "<inner>", 0) X(ANONYMOUS, "anonymous", 0) X(MUTEX, "struct mutex_", 0) X(CONDITION, "struct condition_", 0) \
    X(SIZEOF, "sizeof", VECWORD) X(IF, "if", 0) X(ELSE, "else", 0) X(WHILE, "while", 0) X(FOR, "for", 0) X(DO, "do", 0) X(SWITCH, "switch", 0) X(CASE, "case", 0) X(DEFAULT, "default", 0) \
    X(BREAK, "break", 0) X(CONTINUE, "continue", 0) X(GOTO, "goto", 0) X(RETURN, "return", 0) \
    X(UNUSED, "unused", HARMLESS) X(MAYBE_UNUSED, "maybe_unused", HARMLESS) X(USED, "used", HARMLESS) X(NOINLINE, "noinline", HARMLESS) X(ALWAYS_INLINE, "always_inline", HARMLESS) X(COLD, "cold", HARMLESS) X(HOT, "hot", HARMLESS) \
    X(FLATTEN, "flatten", HARMLESS) X(DEPRECATED, "deprecated", HARMLESS) X(WARN_UNUSED, "warn_unused_result", HARMLESS) X(NODISCARD, "nodiscard", HARMLESS) X(FALLTHROUGH, "fallthrough", HARMLESS) X(FORMAT, "format", HARMLESS) \
    X(GNU_PRINTF, "gnu_printf", HARMLESS) X(PRINTF, "printf", HARMLESS | FORMATF) X(SCANF, "scanf", HARMLESS | FORMATF) X(MS_PRINTF, "ms_printf", HARMLESS) \
    X(VECTOR, "vector_size", VECWORD) X(VECTOR2, "__vector_size__", VECWORD) X(U8, "uint8_t", VECWORD) X(I8, "int8_t", VECWORD) X(U16, "uint16_t", VECWORD) X(I16, "int16_t", VECWORD) X(U32, "uint32_t", VECWORD) X(I32, "int32_t", VECWORD) X(U64, "uint64_t", VECWORD) X(I64, "int64_t", VECWORD) \
    X(STDIN, "stdin", 0) X(STDOUT, "stdout", 0) X(STDERR, "stderr", 0) X(STDINP, "__stdinp", 0) X(STDOUTP, "__stdoutp", 0) X(STDERRP, "__stderrp", 0) \
    X(C_STDIN, "__crust_stdin__", 0) X(C_STDOUT, "__crust_stdout__", 0) X(C_STDERR, "__crust_stderr__", 0) \
    X(PARALLEL, "__parallel__", THREAD) X(LOCK, "__lock__", THREAD) X(UNLOCK, "__unlock__", THREAD) X(TIME_MS, "__time_ms__", THREAD) X(WAIT_ON, "__wait_on__", THREAD) X(WAIT_UNTIL, "__wait_until__", THREAD) X(WAKE_ONE, "__wake_one__", THREAD) X(WAKE_ALL, "__wake_all__", THREAD) \
    X(AT_ADD, "__atomic_fetch_add", THREAD | ATOMF) X(AT_SUB, "__atomic_fetch_sub", THREAD | ATOMF) X(AT_AND, "__atomic_fetch_and", THREAD | ATOMF) X(AT_OR, "__atomic_fetch_or", THREAD | ATOMF) X(AT_XOR, "__atomic_fetch_xor", THREAD | ATOMF) \
    X(AT_SWAP, "__atomic_exchange_n", THREAD | ATOMF) X(AT_CAS, "__atomic_compare_exchange_n", THREAD | ATOMF) \
    X(F_FREE, "free", KNOWNF) X(F_MALLOC, "malloc", KNOWNF) X(F_CALLOC, "calloc", KNOWNF) X(F_REALLOC, "realloc", KNOWNF) X(F_MEMCPY, "memcpy", KNOWNF) X(F_MEMMOVE, "memmove", KNOWNF) X(F_MEMCMP, "memcmp", KNOWNF) X(F_MEMSET, "memset", KNOWNF) \
    X(F_STRLEN, "strlen", KNOWNF) X(F_STRCMP, "strcmp", KNOWNF) X(F_PUTS, "puts", KNOWNF) X(F_PUTCHAR, "putchar", KNOWNF) X(F_GETCHAR, "getchar", KNOWNF) X(F_ABORT, "abort", KNOWNF) X(F_EXIT, "exit", KNOWNF) X(F_CTZ, "__builtin_ctz", KNOWNF) \
    X(F_FPRINTF, "fprintf", FORMATF) X(F_SNPRINTF, "snprintf", FORMATF) X(F_FSCANF, "fscanf", FORMATF) X(F_SSCANF, "sscanf", FORMATF) \
    X(MAIN, "main", 0) X(ZEROED, "zero", 0) X(K_UNSAFE, "unsafe", 0) X(K_GROWS, "grows", 0) X(K_ATMOST, "atmost", 0) X(K_INTO, "into", 0) X(K_FIXED, "fixed", 0) X(K_ENDS, "ends", 0) X(K_WITH, "with", 0) X(K_BELOW, "below", 0) X(K_GIVES, "gives", 0) X(K_IN, "in", 0) \
    X(SIZE_T, "size_t", 0) X(PTRDIFF_T, "ptrdiff_t", 0) X(TIME_T, "time_t", 0) X(CLOCK_T, "clock_t", 0) X(T_FILE, "FILE", 0) X(UCHAR, "unsigned char", 0) X(SCHAR, "signed char", 0) \
    X(V_A, "a", 0) X(V_B, "b", 0) X(V_C, "c", 0) X(V_D, "d", 0) X(V_F, "f", 0) X(V_N, "n", 0) X(V_P, "p", 0) X(V_S, "s", 0) X(V_X, "x", 0) X(V_F0, "f_", 0) X(V_D0, "d_", 0) X(V_N0, "n_", 0) X(ONE, "1", 0) X(STAR, "[]*", 0)
#define X(name, text, flags) W_##name,
enum word { WORDS(X) W_LAST };
#undef X

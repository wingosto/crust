"""Reads C with notes (COUNT, OWNED, OPT), refuses what breaks the ownership rules or what it does not
understand, and writes the same C with a check at every memory access. GCC then drops the checks it can
prove. A null pointer has length 0, so one check covers both.

    python notes.py <file.c> <out.c> <gcc flags...>"""
import os, re, subprocess, sys, tempfile
from pathlib import Path

class Refuse(Exception): pass
RUN = bool(os.environ.get('CRUST_RUN'))                # what is not proved is checked when the program runs (crust.py)
TOK = re.compile(r'''(?P<ws>\s+)|(?P<num>\.?\d(?:[eEpP][+-]|[\w.])*)|(?P<str>L?"(?:\\.|[^"\\])*")|(?P<chr>L?'(?:\\.|[^'\\])*')|(?P<id>[A-Za-z_]\w*)|(?P<op>\.\.\.|<<=|>>=|->|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&|^]=|.)''', re.S | re.A)
WITHARG = {'__count__', '__below__', '__with__', '__gives__', '__atmost__', '__in__', '__each__', '__fills__', '__unique__', '__adds__', '__budget__', '__from__', '__when__', '__keeps__', '__after__', '__into__', '__guarded__'}
NOTE = WITHARG | {'__owned__', '__opt__', '__fixed__', '__grows__', '__deep__', '__ends__', '__stays__', '__unsafe__', '__text__'}
BASE = {'void', 'char', 'short', 'int', 'long', 'signed', 'unsigned', 'float', 'double', '_Bool'}
STORE = {'static', 'extern', 'typedef', 'register', 'inline', '__inline', '__inline__', '_Noreturn', '__extension__'}
QUAL = {'const', 'restrict', '__restrict', '__restrict__'}

LIB, FORMAT = {}, {}
# Not on Windows, where the header makes calls of them: globals of the C library. Nobody may change them, so here they are functions.
STREAMS = {} if sys.platform == 'win32' else {p + n + q: f'__crust_{n}__' for n in ('stdin', 'stdout', 'stderr') for p, q in (('', ''), ('__', 'p'))}
PLAIN = ['-U_FORTIFY_SOURCE', '-D_FORTIFY_SOURCE=0', '-D__NO_CTYPE']      # the functions themselves, not what headers make of them
LIBRARY = '''
typedef unsigned long long size_t;
void *memchr_(void);
char *strcpy(char *d __count__(strlen(s) + 1), const char *s __text__) __from__(d) __text__;
char *strcat(char *d __text__ __count__(strlen(d) + strlen(s) + 1), const char *s __text__) __from__(d) __text__;
char *strncpy(char *d __count__(n), const char *s __text__, size_t n) __from__(d) __count__(n);
const char *strchr(const char *s __text__, int c) __from__(s) __opt__ __text__;
const char *strrchr(const char *s __text__, int c) __from__(s) __opt__ __text__;
const char *strstr(const char *s __text__, const char *t __text__) __from__(s) __opt__ __text__;
size_t strspn(const char *s __text__, const char *t __text__); size_t strcspn(const char *s __text__, const char *t __text__);
int strncmp(const char *a __text__, const char *b __text__, size_t n); int stricmp(const char *a __text__, const char *b __text__); int strcasecmp(const char *a __text__, const char *b __text__);
char *strdup(const char *s __text__) __owned__ __opt__ __text__; char *_strdup(const char *s __text__) __owned__ __opt__ __text__;
const char *strerror(int e) __from__(0) __text__; const char *getenv(const char *s __text__) __from__(0) __opt__ __text__;
int atoi(const char *s __text__); long atol(const char *s __text__); long long atoll(const char *s __text__); double atof(const char *s __text__);
long strtol(const char *s __text__, void *end __fixed__, int base __with__(base == 0 || base >= 2 && base <= 36)); long long strtoll(const char *s __text__, void *end __fixed__, int base __with__(base == 0 || base >= 2 && base <= 36)); unsigned long strtoul(const char *s __text__, void *end __fixed__, int base __with__(base == 0 || base >= 2 && base <= 36)); unsigned long long strtoull(const char *s __text__, void *end __fixed__, int base __with__(base == 0 || base >= 2 && base <= 36)); double strtod(const char *s __text__, void *end __fixed__);
FILE *fopen(const char *p __text__, const char *m __text__) __owned__ __opt__; int fclose(FILE *f __owned__); FILE *tmpfile(void) __owned__ __opt__; int remove(const char *p __text__); int rename(const char *a __text__, const char *b __text__);
FILE *__acrt_iob_func(unsigned i __with__(i <= 2)) __from__(0); int fflush(FILE *f __opt__); int feof(FILE *f); int ferror(FILE *f); void clearerr(FILE *f); void rewind(FILE *f); long ftell(FILE *f); int fseek(FILE *f, long n, int w);
int fgetc(FILE *f); int getc(FILE *f); int ungetc(int c, FILE *f); int fputc(int c, FILE *f); int putc(int c, FILE *f); int fputs(const char *s __text__, FILE *f); void perror(const char *s __text__);
char *fgets(char *s __count__(n), int n __with__(n > 0), FILE *f) __from__(s) __opt__ __text__;
size_t fread(void *p __count__(z * n), size_t z, size_t n __with__(z == 0 || n <= 18446744073709551615ull / (z + !z)), FILE *f); size_t fwrite(const void *p __count__(z * n), size_t z, size_t n __with__(z == 0 || n <= 18446744073709551615ull / (z + !z)), FILE *f);
int *_errno(void) __from__(0); int *__errno_location(void) __from__(0); int *__error(void) __from__(0);
FILE *__crust_stdin__(void) __from__(0); FILE *__crust_stdout__(void) __from__(0); FILE *__crust_stderr__(void) __from__(0);
int isalpha(int c __with__(c >= -1 && c <= 255)); int isdigit(int c __with__(c >= -1 && c <= 255)); int isalnum(int c __with__(c >= -1 && c <= 255)); int isspace(int c __with__(c >= -1 && c <= 255)); int isupper(int c __with__(c >= -1 && c <= 255)); int islower(int c __with__(c >= -1 && c <= 255)); int ispunct(int c __with__(c >= -1 && c <= 255)); int isprint(int c __with__(c >= -1 && c <= 255)); int isxdigit(int c __with__(c >= -1 && c <= 255)); int iscntrl(int c __with__(c >= -1 && c <= 255)); int isgraph(int c __with__(c >= -1 && c <= 255)); int toupper(int c __with__(c >= -1 && c <= 255)); int tolower(int c __with__(c >= -1 && c <= 255));
int rand(void); void srand(unsigned s); int abs(int x); long labs(long x); long long llabs(long long x); time_t time(time_t *t __opt__); clock_t clock(void); int system(const char *s __text__);
double sqrt(double x); double sin(double x); double cos(double x); double tan(double x); double asin(double x); double acos(double x); double atan(double x); double atan2(double y, double x); double exp(double x); double log(double x); double log2(double x); double log10(double x); double pow(double x, double y); double floor(double x); double ceil(double x); double round(double x); double trunc(double x); double fabs(double x); double fmod(double x, double y); double hypot(double x, double y); double fmin(double x, double y); double fmax(double x, double y); double cbrt(double x);
float sqrtf(float x); float sinf(float x); float cosf(float x); float powf(float x, float y); float floorf(float x); float ceilf(float x); float fabsf(float x); float expf(float x); float logf(float x);
'''
def library():
    if not LIB:
        u = Unit(LIBRARY); u.typedefs = {n: T('int', text='long long') for n in ('time_t', 'clock_t', 'FILE')}; u.top()
        if u.skipped: raise SystemExit(str(u.skipped))
        LIB.update({n: f['t'] for n, f in u.fns.items()}); LIB.pop('memchr_'); f = T('ptr', T('named', text='FILE')); c = lambda *q: T('int', text='char', const=bool(q))
        FORMAT.update({'printf': (0, 0, []), 'fprintf': (1, 0, [('f', f)]), 'snprintf': (2, 0, [('d_', T('ptr', c(), notes={'count': ('id', 'n_')})), ('n_', T('int', text='unsigned long long'))]),
                       'scanf': (0, 1, []), 'fscanf': (1, 1, [('f', f)]), 'sscanf': (1, 1, [('s', T('ptr', c(1), notes={'text': 1}))])})
    return LIB
class T:
    """kind: int void ptr arr struct union fn named"""
    def __init__(s, kind, to=None, text='', const=False, n=None, params=None, notes=None):
        s.kind, s.to, s.text, s.const, s.n, s.params, s.notes = kind, to, text, const, n, params, notes or {}
    def __repr__(s): return f'<{s.kind} {s.text} {s.to}>'
def norm(x):
    """An expression without its parentheses, to compare"""
    if isinstance(x, tuple):
        while len(x) == 2 and x[0] == 'par': x = x[1]
        return tuple(norm(y) for y in x)
    return repr(x) if isinstance(x, T) else tuple(map(norm, x)) if isinstance(x, list) else x
def parts(x): return [d[2] for d in x[2]] if isinstance(x, tuple) and x and x[0] == 'decl' else x      # a variable may be called `call` or `if`: its declaration is no expression
class Tok:
    __slots__ = ('k', 'v', 'at', 'end', 'line', 'file', 'sys')

import threads as TH
class Unit:
    refuse = Refuse
    def __init__(self, text):
        self.text = text; self.t = []; self.i = 0
        self.typedefs, self.structs, self.fns, self.consts, self.globals = {}, {}, {}, set(), {}
        self.anon = 0; self.checks = 0; self.log = {}; self.ours = set(); self.sums = {}; self.enum = {}; self.firm = {}; self.skipped = []; self.facts = {}; self.cache = None; self.copy = {}; self.orig = {}; self.asts = {}; self.hard = set(); self.borrows = set(); self.regrown = set(); self.tempcall = {}; self.values = {}; self.starts = []; self.temps = 0; self.tables = {}; self.hasinit = set(); self.inside_ = set(); self.outside = set(); self.mine_static = set(); self.parallels = []; self.sent = 0; self.race = {}; self.calls = {}; self.workers = {}; self.threaded = False
        file, line, system, at, first = '', 0, False, 0, {}; name = ''; self.mine, self.odd, self.vec = set(), [], set()
        for raw in re.findall(r'[^\n]*\n|[^\n]+', text):
            m = re.match(r'# (\d+) "([^"]*)"(.*)', raw)
            if m: file, line, system = m[2].replace('\\\\', '\\'), int(m[1]) - 1, first.setdefault(m[2], ' 3' in m[3]); name = Path(file).name; self.mine |= set() if system or file[:1] == '<' else {file}     # as when it was entered: GCC also marks lines that use bool
            elif raw.lstrip().startswith('#'):
                line += 1
                if RUN and not system and not re.match(r'\s*#\s*(pragma\s+(GCC\s+(diagnostic|unroll|warning|error|poison)|message|region|endregion|once)\b.*)?$', raw.rstrip()): self.odd.append(f'{name}:{line}: this pragma may change what the code means')
            else:
                line += 1
                for m in TOK.finditer(raw):
                    if m.lastgroup == 'ws': continue
                    k = Tok(); k.k, k.v, k.at, k.end, k.line, k.file, k.sys = m.lastgroup, m[0], at + m.start(), at + m.end(), line, name, system
                    self.t.append(k)
            at += len(raw)
        e = Tok(); e.k, e.v, e.at, e.end, e.line, e.file, e.sys = 'end', '', at, at, 0, '', False; self.t.append(e)
        if RUN: self.promises()
    HARMLESS = {'unused', 'maybe_unused', 'used', 'noinline', 'always_inline', 'cold', 'hot', 'flatten', 'deprecated', 'warn_unused_result', 'nodiscard', 'fallthrough', 'format', 'gnu_printf', 'printf', 'scanf', 'ms_printf'}
    VECWORDS = {'typedef', '__attribute__', '__attribute', 'vector_size', '__vector_size__', 'sizeof', 'uint8_t', 'int8_t', 'uint16_t', 'int16_t', 'uint32_t', 'int32_t', 'uint64_t', 'int64_t', 'const'}
    def vectors(self, done):
        """Where checked code, or a type or global that it sees, uses a vector type: how large that is, is not known here."""
        if '' in self.vec: yield 'vector_size outside a typedef'
        skip = sorted((f['start'], f['end']) for n, f in self.fns.items() if f['body'] and n not in done); i = 0; line = ''
        for j, k in enumerate(self.t):
            while i < len(skip) and skip[i][1] <= k.at: i += 1
            if k.v in ('typedef', ';'): line = k.v
            if k.k == 'id' and k.v in self.vec and not k.sys and not (i < len(skip) and skip[i][0] <= k.at) and not (line == 'typedef' and 'vector_size' in ''.join(q.v for q in self.t[j:j + 8])): yield f'{k.file}:{k.line}: {k.v} is a vector type'
    def promises(self):
        """What the program tells GCC without proof: GCC would believe it."""
        cut = []; t = self.t
        for i, k in enumerate(t):
            if k.sys or k.k == 'str': continue
            if k.v in ('restrict', '__restrict', '__restrict__'): cut.append(k)
            elif k.v in ('__attribute__', '__attribute', '__declspec') or k.v == '[' and t[i + 1].v == '[':
                j, n = i + (k.v != '['), 0
                while t[j].k != 'end':
                    n += (t[j].v in ('(', '[')) - (t[j].v in (')', ']'))
                    if t[j].v.strip('_') == 'vector_size':        # a type of its own, which checked code may not use
                        a = j
                        while t[a].v not in ('typedef', ';', '{', '}') and a: a -= 1
                        while t[j].v != ';' and t[j].k != 'end': self.vec |= {t[j].v} if t[a].v == 'typedef' and t[j].k == 'id' else set(); j += 1
                        self.vec |= {q.v for q in t[a:j] if q.k == 'id' and q.v not in BASE and q.v not in self.VECWORDS} if t[a].v == 'typedef' else {''}
                        break
                    if t[j].v not in ('(', ')', '[', ']', ',', ':', '::', 'gnu') and t[j].k not in ('num', 'str') and t[j].v.strip('_') not in self.HARMLESS: self.odd.append(f'{k.file}:{k.line}: the attribute {t[j].v}: GCC would believe it without proof'); break
                    j += 1
                    if n == 0: break
        if cut:
            q, at = [], 0
            for k in cut: q += [self.text[at:k.at], ' ' * (k.end - k.at)]; at = k.end
            self.text = ''.join(q) + self.text[at:]
        for f in sorted(self.mine):                                  # a line that says: from here on this is a system header
            try: x = Path(f).read_text(encoding='utf-8', errors='replace')
            except OSError: continue
            x = re.sub(r'\\[ \t]*\r?\n', '', x); x = re.sub(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\\n])*"', lambda m: m[0] if m[0][0] == '"' else ' ', x, flags=re.S)
            if re.search(r'(?ma)^\s*(#|%:|\?\?=)\s*(line\b|\d|include_next\b|pragma\s+GCC\s+system_header)', x): self.odd.append(f'{Path(f).name}: a #line, or something else that hides where the code comes from')

    # ---- small helpers
    @property
    def v(self): return self.t[self.i].v
    def peek(self, n=1): return self.t[min(self.i + n, len(self.t) - 1)].v
    def no(self, why, tok=None):
        k = tok or self.t[self.i]; raise Refuse(f'{k.file}:{k.line}: {why}')
    def take(self, v=None):
        k = self.t[self.i]
        if v is not None and k.v != v: self.no(f'expected {v!r}, found {k.v!r}')
        self.i += 1; return k.v
    def got(self, v):
        if self.v == v and self.t[self.i].k != 'str': self.i += 1; return True
        return False
    def skip(self):                                    # a balanced ( [ {
        n = 0
        while True:
            v = self.take()
            if v in ('(', '[', '{'): n += 1
            elif v in (')', ']', '}'): n -= 1
            if not n: return
            if self.t[self.i].k == 'end': self.no('unbalanced')
    def attributes(self):
        while self.v in ('__attribute__', '__declspec', '__asm__'):
            if self.v == '__asm__': self.no('inline assembly')
            self.take(); self.skip()

    # ---- types
    def is_type(self, v=None):
        v = v if v is not None else self.v
        return v in BASE or RUN and v == '_Atomic' or v in QUAL or v in STORE or v in ('struct', 'union', 'enum', 'volatile', '__attribute__') or v in self.typedefs
    def specs(self):
        store, const, words, base = set(), False, [], None; atom = False
        while True:
            v = self.v
            if v in ('__attribute__', '__declspec'): self.attributes()
            elif v in STORE: store.add(self.take())
            elif RUN and v == '_Atomic':
                self.take(); atom = True
                if self.got('('): base = self.typename(); self.take(')')
            elif v in QUAL: const |= self.take() == 'const'
            elif v in BASE: words.append(self.take())
            elif v in ('struct', 'union'): base = self.struct()
            elif v == 'enum':
                self.take(); name = self.take() if self.t[self.i].k == 'id' else ''
                if self.v == '{':
                    self.take(); at = -1; low = 0
                    while not self.got('}'):
                        c = self.take(); self.consts.add(c); self.odd += [f'{Path(self.t[self.i].file).name}:{self.t[self.i].line}: {c}: a name that the tool uses itself'] if RUN and c.endswith('_') and not self.t[self.i - 1].sys else []; at = at + 1 if at is not None and at + 1 < 1 << 64 else None
                        if self.got('='): at = self.fold(self.cond())
                        if at is not None: self.enum[c] = at; low = min(low, at)
                        self.got(',')
                    if name: self.enumt = {**getattr(self, 'enumt', {}), name: 'int' if low < 0 else 'unsigned int'}
                    base = T('int', text='int' if low < 0 else 'unsigned int')
                else: base = T('int', text=getattr(self, 'enumt', {}).get(name, 'unsigned int'))
            elif not words and base is None and v in self.typedefs: base = T('named', text=self.take())
            else: break
        if words: base = T('void', text='void') if words == ['void'] else T('int', text=' '.join(words))
        if base is None: self.no(f'expected a type, found {self.v!r}')
        if atom:
            if self.real(base).kind != 'int': self.no('_Atomic works for numbers only')
            self.threaded = True; return store, T(base.kind, base.to, base.text, const, base.n, None, {'atomic': 1})
        return store, T(base.kind, base.to, base.text, const, base.n)
    def within(self, t, name, seen):
        """Whether the type t is made with the typedef `name`."""
        if t is None: return False
        if t.kind == 'named':
            if t.text == name: return True
            if t.text in seen: return False
            seen.add(t.text); return self.within(self.typedefs[t.text], name, seen)
        return self.within(t.to, name, seen) or any(self.within(q, name, seen) for _, q in t.params or [])
    def fold(self, e):
        v = self.fold_(e); return v if v is not None and abs(v) < 1 << 64 else None      # larger ones do not exist in C
    def fold_(self, e):
        e = self.strip(e); k = e[0]
        if k == 'num':
            try: return int(re.sub(r'[uUlL]+$', '', e[1]), 0)
            except ValueError: return None
        if k == 'id': return self.enum.get(e[1])
        if k == 'un' and e[1] == '-': v = self.fold(e[2]); return None if v is None else -v
        if k == 'bin':
            a, b = self.fold(e[2]), self.fold(e[3])
            if a is not None and b is not None and e[1] in ('+', '-', '*', '<<', '|'): return {'+': a + b, '-': a - b, '*': a * b, '<<': a << b if 0 <= b < 64 else None, '|': a | b if min(a, b) >= 0 or max(abs(a), abs(b)) < 1 << 63 else None}[e[1]]
    def struct(self):
        kind = self.take(); self.attributes()
        if self.t[self.i].k == 'id': tag = self.take(); text = f'{kind} {tag}'
        else: self.anon += 1; tag = text = f'<{self.anon}>'
        if self.v == '{':
            self.take(); m = {}
            while not self.got('}'):
                _, b = self.specs()
                if self.got(';'): m['<inner>'] = T('union', text='anonymous'); continue
                while True:
                    name, t = self.declarator(b)
                    if self.got(':'): self.cond(); t = T(t.kind, t.to, t.text, t.const, t.n, None, {**t.notes, 'bits': 1})
                    m[name] = t
                    if not self.got(','): break
                self.take(';')
            self.structs[text] = m; self.threaded |= RUN and text == TH.MUTEX
        self.attributes()
        return T(kind, text=text)
    def notes(self):
        n = {}
        while self.v in NOTE:
            v = self.take()
            if v in WITHARG: self.take('('); n[v.strip('_')] = self.expr(); self.take(')')
            else: n[v.strip('_')] = True
        return n
    def declarator(self, base, need=True):
        while self.v == '*':
            self.take(); base = T('func', self.real(base)) if RUN and base.kind == 'named' and self.real(base).kind == 'fn' else T('ptr', base)
            while self.v in QUAL or self.v == 'volatile': base.const |= self.take() == 'const'
        self.attributes()
        inner = None
        if self.v == '(' and (self.peek() in ('*', '(')):
            if not RUN:
                self.skip()
                if self.v == '(': self.skip()
                return '', T('ptr', T('fn', text='function pointer'))
            self.take(); self.take('*'); const = False
            while self.v in QUAL: const |= self.take() == 'const'
            name = self.named() if self.t[self.i].k == 'id' else ''; dims = []
            if not name and need: self.no('expected a name')
            while self.got('['): dims.append(None if self.v == ']' else self.cond()); self.take(']')
            self.take(')')
            if self.v == '(': t = T('func', T('fn', base, params=self.params()), const=const); t.to.notes = self.notes()
            elif self.v == '[' and not dims:
                inner = []
                while self.got('['): inner.append(self.cond()); self.take(']')
                for d in reversed(inner): base = T('arr', base, n=d)
                t = T('ptr', base, notes=self.notes())
            else: self.no('a declaration that is not understood')
            for d in reversed(dims): t = T('arr', t, n=d)
            return name, t
        name = self.named() if self.t[self.i].k == 'id' and self.v not in NOTE and self.v != '__attribute__' else ''
        if not name and need: self.no('expected a name')
        if self.v == '(':
            ps = self.params(); self.attributes()
            return name, T('fn', base, params=ps, notes=self.notes())
        dims = []
        while self.got('['):
            dims.append(None if self.v == ']' else self.cond()); self.take(']')
        for d in reversed(dims): base = T('arr', base, n=d)
        n = self.notes(); self.attributes()
        if n: self.threaded |= 'guarded' in n; base = T(base.kind, base.to, base.text, base.const, base.n, base.params, {**base.notes, **n} if 'atomic' in base.notes else n)
        return name, base
    def named(self):
        k = self.t[self.i]
        if RUN and k.v in STREAMS and not k.sys: self.no(f'{k.v} is a name of the C library')
        return self.take()
    def params(self):
        self.take('('); ps = []
        if self.v == 'void' and self.peek() == ')': self.take()
        while not self.got(')'):
            if self.got('...'): ps.append(('...', T('void'))); continue
            _, b = self.specs(); pn, pt = self.declarator(b, False)
            if pt.kind == 'arr': pt = T('ptr', pt.to, notes={**pt.notes, 'count': pt.n} if pt.n else pt.notes)
            if pt.kind == 'ptr' and pt.to.kind == 'named' and self.real(pt.to).kind == 'fn': pt = T('func', self.real(pt.to))
            ps.append((pn, pt)); self.got(',')
        return ps
    def typename(self):
        _, b = self.specs(); return self.declarator(b, False)[1]
    def real(self, t):
        const = t.const
        while t.kind == 'named': t = self.typedefs[t.text]; const |= t.const
        return T(t.kind, t.to, t.text, True, t.n, t.params, t.notes) if RUN and const and not t.const else t
    def show(self, t, name=''):
        if t.kind == 'ptr': return self.show(t.to, '*' + ('const ' if t.const else '') + name)
        if t.kind == 'func' and not t.text: return self.show(t.to.to, f"(*{'const ' if t.const else ''}{name})(" + (', '.join(self.show(q) for _, q in t.to.params) or 'void') + ')')
        if t.kind == 'arr': return self.show(t.to, (f'({name})' if name.startswith('*') else name) + f'[{self.plain(t.n) if t.n else ""}]')
        if t.text.startswith('<') or t.kind == 'fn': self.no('a type without a name')
        return ('const ' if t.const else '') + t.text + ' ' + name
    def same(self, a, b):
        a, b = self.real(a), self.real(b)
        if a.kind != b.kind: return False
        if a.kind == 'ptr': return self.same(a.to, b.to)
        return a.text == b.text
    def size1(self, t): t = self.real(t); return t.kind == 'int' and t.text in ('char', 'unsigned char', 'signed char')
    def members(self, t):
        t = self.real(t)
        if t.kind == 'union' and self.structs.get(t.text) and all('when' in q.notes for q in self.structs[t.text].values()): return self.structs[t.text]
        if t.kind != 'struct' or t.text not in self.structs: self.no(f'cannot look inside {t.text or t.kind}')
        return self.structs[t.text]
    def union(self, e): return e[0] == 'mem' and self.real(self.typ(e[1])).kind == 'union'
    def sib(self, e):
        """What the names in a note of this member stand for: members of the same struct, or of the one the union is in"""
        own = self.strip(e[1]) if self.union(e) else e
        if own[0] != 'mem': self.no('a union by itself')
        return {m: ('mem', own[1], m) for m in self.members(self.typ(own[1]))}
    def holds(self, t, what, seen=()):
        """ptr: pointers. owned: that it has to free. mine: the same, but not what is GUARDED. lent: that belong to something else. raw: anything that may not be made up from bytes."""
        if RUN and what == 'raw' and self.threaded and (TH.ismutex(self, t) or self.real(t).kind == 'struct' and any(TH.atomic(self, q) or TH.noted(self, q, 'guarded') for q in self.structs.get(self.real(t).text, {}).values())): return True
        if what == 'mine':
            if self.threaded and TH.noted(self, t, 'guarded'): return False
            if self.real(t).kind == 'ptr': return 'owned' in self.real(t).notes or 'owned' in t.notes
        t = self.real(t); go = lambda q: self.holds(q, what, seen)
        if t.kind == 'func': return what == 'raw'
        if t.kind == 'ptr':
            if what in ('ptr', 'raw'): return True
            if what == 'owned' or 'owned' not in t.notes: return ('owned' in t.notes) == (what == 'owned') and (what == 'owned' or not {'text', 'stays', 'from'} & set(t.notes))
            q = self.real(t.to); return q.text not in seen and go(q) if q.kind == 'struct' else go(q)
        if t.kind == 'arr': return go(t.to)
        if t.kind == 'union': return any(map(go, self.structs[t.text].values())) if RUN and self.structs.get(t.text) and all('when' in q.notes for q in self.structs[t.text].values()) else True
        return t.kind == 'struct' and t.text in self.structs and t.text not in seen and any(self.holds(q, what, (*seen, t.text)) for q in self.structs[t.text].values())
    def endless(self):
        """A struct with itself in it is no C, and nothing here would ever get to its end."""
        done = set()
        def go(tag, way):
            if tag in way: raise SystemExit(f'{tag} has itself in it')
            if tag in done: return
            for q in self.structs.get(tag, {}).values():
                r = self.real(q)
                while r.kind == 'arr': r = self.real(r.to)
                if r.kind in ('struct', 'union'): go(r.text, (*way, tag))
            done.add(tag)
        for tag in list(self.structs): go(tag, ())
    def muts(self, t, seen=()):
        """Whether who may write to this may free something."""
        t = self.real(t)
        if t.const: return False
        if t.kind == 'arr': return self.muts(t.to, seen)
        if t.kind in ('struct', 'union'): return t.text not in seen and any(('owned' in m.notes or self.muts(m if m.kind != 'ptr' else m.to, (*seen, t.text))) and not (self.threaded and TH.noted(self, m, 'guarded')) for m in self.structs.get(t.text, {}).values())
        return t.kind == 'ptr' and ('owned' in t.notes or self.muts(t.to, seen))

    # ---- expressions
    LEVEL = {'||': 1, '&&': 2, '|': 3, '^': 4, '&': 5, '==': 6, '!=': 6, '<': 7, '>': 7, '<=': 7, '>=': 7, '<<': 8, '>>': 8, '+': 9, '-': 9, '*': 10, '/': 10, '%': 10}
    def expr(self):
        e = self.assign()
        while self.got(','): e = ('comma', e, self.assign())
        return e
    def assign(self):
        a = self.cond()
        if self.v in ('=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>='):
            op = self.take(); return ('set', op, a, self.assign())
        return a
    def cond(self):
        c = self.binary(1)
        if self.got('?'):
            a = self.expr(); self.take(':'); return ('if', c, a, self.cond())
        return c
    def binary(self, low):
        a = self.unary()
        while self.LEVEL.get(self.v, 0) >= low and self.t[self.i].k == 'op':
            op = self.take(); a = ('bin', op, a, self.binary(self.LEVEL[op] + 1))
        return a
    def unary(self):
        k = self.t[self.i]; v = k.v
        if k.k == 'op' and v in ('+', '-', '!', '~', '*', '&', '++', '--'): self.take(); return ('un', v, self.unary())
        if v == 'sizeof':
            self.take()
            if self.v == '(' and self.is_type(self.peek()): self.take(); t = self.typename(); self.take(')'); return ('sizeT', t)
            return ('sizeE', self.unary())
        if v == '(' and self.is_type(self.peek()):
            self.take(); t = self.typename(); self.take(')')
            if self.v == '{': return self.post(('lit', t, self.inits()))
            return ('cast', t, self.unary())
        return self.post(self.primary())
    def primary(self):
        k = self.t[self.i]
        if self.got('('):
            if self.v == '{': self.no('a statement inside an expression')
            e = self.expr(); self.take(')'); return ('par', e)
        if k.k == 'str':
            v = self.take()
            while self.t[self.i].k == 'str': v += ' ' + self.take()
            return ('str', v)
        if k.k in ('num', 'chr'): return (k.k, self.take())
        if RUN and k.k == 'id' and k.v in STREAMS: return ('call', ('id', STREAMS[self.take()]), [])
        if k.k == 'id' and not self.is_type(): return ('id', self.take())
        self.no(f'not understood: {k.v!r}')
    def post(self, e):
        while True:
            if self.got('['): e = ('at', e, self.expr()); self.take(']')
            elif self.got('.'): e = ('mem', e, self.take())
            elif self.got('->'): e = ('mem', ('at', e, ('num', '0')), self.take())
            elif self.got('('):
                a = []
                while not self.got(')'): a.append(self.assign()); self.got(',')
                e = ('call', e, a)
            elif self.v in ('++', '--'): e = ('post', self.take(), e)
            else: return e
    def inits(self):
        self.take('{'); v = []
        while not self.got('}'):
            d = []
            while self.v in ('.', '['):
                if self.take() == '[': self.no('[n] = in an initializer')
                d.append(self.take())
            if d: self.take('=')
            v.append((d, ('init', self.inits()) if self.v == '{' else self.assign())); self.got(',')
        return v

    # ---- statements
    def stmt(self):
        k = self.t[self.i]; v = k.v; w = (k.file, k.line)
        if v == '{':
            self.take(); b = []
            while not self.got('}'): b.append(self.stmt())
            return ('block', w, b)
        if self.got(';'): return ('empty', w)
        if v == 'if':
            self.take(); self.take('('); c = self.expr(); self.take(')'); a = self.stmt()
            return ('if', w, c, a, self.stmt() if self.got('else') else None)
        if v == 'while': self.take(); self.take('('); c = self.expr(); self.take(')'); return ('while', w, c, self.stmt())
        if v == 'for':
            self.take(); self.take('('); a = self.decl(w) if self.is_type() else self.simple(w)
            c = None if self.v == ';' else self.expr(); self.take(';')
            n = None if self.v == ')' else self.expr(); self.take(')'); return ('for', w, a, c, n, self.stmt())
        if v == 'switch': self.take(); self.take('('); c = self.expr(); self.take(')'); return ('switch', w, c, self.stmt())
        if v == 'case': self.take(); e = self.cond(); self.take(':'); return ('case', w, e)
        if v == 'default': self.take(); self.take(':'); return ('case', w, None)
        if v in ('break', 'continue'): self.take(); self.take(';'); return (v, w)
        if v == 'goto': self.take(); n = self.take(); self.take(';'); return ('goto', w, n)
        if v == 'return':
            self.take(); e = None if self.v == ';' else self.expr(); self.take(';'); return ('return', w, e)
        if k.k == 'id' and self.peek() == ':' : self.take(); self.take(); return ('label', w, v)
        if v == 'do' and RUN:
            self.take(); a = self.stmt(); self.take('while'); self.take('('); c = self.expr(); self.take(')'); self.take(';'); return ('do', w, c, a)
        if v in ('asm', '__asm__', 'do'): self.no(f'{v} is not supported')
        return self.decl(w) if self.is_type() else self.simple(w)
    def simple(self, w):
        if self.got(';'): return ('empty', w)
        e = self.expr(); self.take(';'); return ('expr', w, e)
    def decl(self, w):
        at = self.i; s, b = self.specs(); d = []
        if not s and self.got(';'): return ('empty', w, self.text[self.t[at].at:self.t[self.i - 1].end])
        if s and (not RUN or s - {'static'}): self.no('storage class inside a function')
        while True:
            name, t = self.declarator(b)
            if s: t = T(t.kind, t.to, t.text, t.const, t.n, t.params, {**t.notes, 'static': 1})
            d.append((name, t, (('init', self.inits()) if self.v == '{' else self.assign()) if self.got('=') else None))
            if not self.got(','): break
        self.take(';'); return ('decl', w, d)

    # ---- the file
    def top(self):
        while self.t[self.i].k != 'end':
            a = self.i
            if self.t[a].sys: self.system(); continue
            try:
                if self.got(';'): continue
                if self.got('__sum__'):
                    self.take('('); ty = self.typename(); self.take(','); m = self.take(); self.take(','); e = self.take(); self.take(','); c = self.cond(); self.take(','); z = self.cond(); self.take(')')
                    self.sums[self.real(ty).text, m] = (e, c, z); continue
                if self.got('__fact__'):
                    self.take('('); ty = self.typename(); self.take(','); m = self.take(); self.take(','); e = self.take(); self.take(','); c = self.cond(); self.take(')')
                    self.facts.setdefault(self.real(ty).text, {})[m] = (e, c); continue
                if self.v == '_Static_assert': raise Refuse('')
                s, b = self.specs()
                if self.got(';'): continue
                while True:
                    name, t = self.declarator(b); self.attributes()
                    if RUN and (t.kind != 'fn' or 'typedef' in s) and 'typedef' not in s and (name.endswith('_') or '__' in name): self.odd.append(f'{Path(self.t[a].file).name}:{self.t[a].line}: {name}: a name that the tool uses itself')
                    if t.kind == 'fn' and 'typedef' not in s:
                        old = self.fns.get(name)
                        f = {'stops': '_Noreturn' in s or bool(old and old['stops']), 'name': name, 't': t, 'tok': self.t[a], 'file': self.t[a].file, 'body': None, 'start': self.t[a].at}
                        if old:
                            if any(p.notes for _, p in old['t'].params) or old['t'].notes:
                                if any(p.notes for _, p in t.params) or t.notes: self.no(f'notes for {name} in two places')
                                if [n for n, _ in old['t'].params] != [n for n, _ in t.params]: self.no(f'{name} names its parameters differently in the header')
                                f['t'] = T('fn', t.to, params=[(n, T(q.kind, q.to, q.text, q.const, q.n, None, p.notes)) for (n, q), (_, p) in zip(t.params, old['t'].params)], notes=old['t'].notes)
                        if self.v == '{': f['brace'] = self.i; self.skip(); f['end'] = self.t[self.i - 1].end; f['body'] = True
                        if not (old and old['body'] and not f['body']): self.fns[name] = f
                        if f['body']: break
                    elif 'typedef' in s:
                        if t.text.startswith('<') and t.kind in ('struct', 'union'): self.structs[name] = self.structs.pop(t.text, {}); t = T(t.kind, text=name)
                        if name not in self.typedefs or not self.within(t, name, set()): self.typedefs[name] = t      # typedef T T; says nothing new
                    else:
                        self.globals[name] = t
                        if 'extern' in s and self.v != '=': self.outside.add(name)
                        else: self.inside_.add(name) if 'static' not in s else self.mine_static.add(name)
                        if self.got('='):
                            self.hasinit.add(name)
                            i = self.i
                            try: self.values[name] = ('init', self.inits()) if self.v == '{' else self.assign()
                            except Refuse:
                                self.i = i
                                while self.v not in (',', ';'): self.no('unbalanced') if self.t[self.i].k == 'end' else self.skip() if self.v in ('(', '[', '{') else self.take()
                    if not self.got(','): self.take(';'); break
            except Refuse as e: self.skipped.append((self.t[a].file, str(e))); self.i = a; self.system()
    def system(self):
        a = self.i; fn = False
        while True:
            v = self.v
            if v in ('(', '['): self.skip(); fn |= v == '('
            elif v == '{':
                self.skip()
                if fn and self.t[a].v != 'typedef' and self.v != ';': return
            elif v == ';': break
            elif self.t[self.i].k == 'end': return
            else: self.take()
        if self.t[a].v == 'typedef' or self.t[a].v == '__extension__':
            ids = [k.v for k in self.t[a:self.i] if k.k == 'id']; words = [k.v for k in self.t[a:self.i] if k.v not in ('typedef', '__extension__')]
            if RUN and words[0] == '_Atomic' and len(words) > 2 and all(w in BASE or w in self.typedefs and self.real(self.typedefs[w]).kind == 'int' for w in words[1:-1]): self.typedefs[words[-1]] = T('int', text=' '.join(words[1:-1]) if words[1] in BASE else self.real(self.typedefs[words[1]]).text, notes={'atomic': 1}); self.threaded = self.threaded
            elif all(w in BASE for w in words[:-1]): self.typedefs[words[-1]] = T('int', text=' '.join(words[:-1]))
            elif len(words) == 2 and words[0] in self.typedefs: self.typedefs[words[1]] = self.typedefs[words[0]]
            elif ids and ids[-1] not in BASE: self.typedefs.setdefault(ids[-1], T('union', text='system type' + (' ' + ids[-1] if RUN else '')))
        self.take(';')

    # ---- what an expression does
    def strip(self, e):
        while e[0] == 'par': e = e[1]
        return e
    def null(self, e):
        e = self.strip(e)
        return e == ('num', '0') or (e[0] == 'cast' and self.real(e[1]).kind == 'ptr' and self.null(e[2]))
    def kids(self, e):
        k = e[0]
        if k in ('num', 'chr', 'str', 'id', 'sizeT', 'sizeE'): return []
        if k == 'par': return [e[1]]
        if k in ('un', 'post'): return [e[2]]
        if k in ('bin', 'set'): return [e[2], e[3]]
        if k in ('comma', 'at'): return [e[1], e[2]]
        if k == 'if': return [e[1], e[2], e[3]]
        if k == 'mem': return [e[1]]
        if k == 'cast': return [e[2]]
        if k == 'call': return list(e[2])
        if k in ('lit', 'init'): return [x for _, x in e[-1]]
        self.no(k)
    def pure(self, e): return not (RUN and self.threaded and e[0] in ('id', 'mem', 'at') and self.lively(e)) and (e[0] not in ('set', 'post', 'call') or RUN and e[0] == 'call' and self.strip(e[1]) == ('id', 'strlen') and 'strlen' not in self.fns) and not (e[0] == 'un' and e[1] in ('++', '--')) and all(map(self.pure, self.kids(e)))
    def lively(self, e):
        try: return self.real(self.typ(e)).kind == 'int' and TH.noted(self, self.typ(e), 'atomic')      # another number each time it is read
        except (Refuse, KeyError, AttributeError, TypeError, IndexError): return False
    def changed(self, e):                              # names of what it assigns
        r = set()
        if e[0] in ('set', 'post') or (e[0] == 'un' and e[1] in ('++', '--')):
            x = self.strip(e[2]); el = ''
            while x[0] == 'at': x = self.strip(x[1]); el = '[]'
            r.add(el + x[-1] if x[0] in ('mem', 'id') else '*')
        for k in self.kids(e): r |= self.changed(k)
        return r
    def names(self, e):
        r = {e[1]} if e[0] == 'id' else {e[2]} if e[0] == 'mem' else set()
        for k in self.kids(e): r |= self.names(k)
        if e[0] == 'at':
            x = self.strip(e)
            while x[0] == 'at': x = self.strip(x[1])
            r.add('[]' + (x[-1] if x[0] in ('mem', 'id') else '*'))
        if e[0] in ('id', 'mem'):
            try: n = self.typ(e).notes.get('count')
            except Refuse: n = None
            if n and e[0] == 'mem': r |= self.names_only(n)
        return r
    def names_only(self, e): return ({e[1]} if e[0] == 'id' else {e[2]} if e[0] == 'mem' else set()).union(*[self.names_only(k) for k in self.kids(e)], set())
    def apart(self, a, b):
        if self.names(a) & self.changed(b) or '*' in self.changed(b): self.no('a length changes in the expression that uses it')
    def subst(self, e, m):
        k = e[0]
        if k == 'id': return ('par', m[e[1]]) if e[1] in m else e
        if k in ('num', 'chr', 'str', 'sizeT'): return e
        return tuple(self.subst(x, m) if isinstance(x, tuple) and x and isinstance(x[0], str) else [self.subst(y, m) if isinstance(y, tuple) and y and isinstance(y[0], str) else y for y in x] if RUN and isinstance(x, list) else x for x in e)

    # ---- types of expressions
    def typ(self, e):
        k = e[0]
        if k == 'par': return self.typ(e[1])
        if k == 'id':
            for s in reversed(self.scope):
                if e[1] in s: return s[e[1]]
            if e[1] in self.consts: return T('int', text='int')
            if e[1] in self.globals: return self.globals[e[1]]
            if RUN and e[1] in self.fns: self.used.add(e[1]); return T('func', self.fns[e[1]]['t'])
            self.no(f'unknown name {e[1]}')
        if k in ('num', 'chr', 'sizeT', 'sizeE'): return T('int', text='size_t')
        if k == 'str': return T('arr', T('int', text='char'), n=('num', str(self.strsize(e[1]))))
        if k == 'at':
            t = self.real(self.typ(e[1]))
            if t.kind not in ('ptr', 'arr'): self.no('indexes something that is no array')
            return t.to
        if k == 'mem':
            m = self.members(self.typ(e[1]))
            if e[2] not in m: self.no(f'no member {e[2]}')
            q = m[e[2]]
            if RUN and q.kind in ('ptr', 'arr') and self.real(self.typ(e[1])).const:       # const goes all the way down
                return T(q.kind, T(q.to.kind, q.to.to, q.to.text, True, q.to.n, q.to.params, q.to.notes), q.text, True, q.n, None, q.notes)
            if RUN and q.kind in ('struct', 'named', 'union') and self.real(self.typ(e[1])).const: return T(q.kind, q.to, q.text, True, q.n, q.params, q.notes)
            return q
        if k == 'un':
            if self.isfunc(e[2]) and e[1] in '*&': return self.typ(e[2])
            if e[1] == '*': return self.typ(('at', e[2], None))
            if e[1] == '&': return T('ptr', self.typ(e[2]))
            return T('int', text='int') if e[1] == '!' else self.typ(e[2])
        if k in ('post', 'set'): return self.typ(e[2])
        if k == 'bin':
            a, b = self.real(self.typ(e[2])), self.real(self.typ(e[3]))
            if e[1] in ('+', '-'):
                pa, pb = a.kind in ('ptr', 'arr'), b.kind in ('ptr', 'arr')
                if pa and pb and e[1] == '-': return T('int', text='ptrdiff_t')
                if pa: return T('ptr', a.to)
                if pb: self.no('number + pointer')
            return T('int', text='size_t')
        if k == 'if': return self.either(e) if RUN else self.typ(e[3]) if self.null(e[2]) else self.typ(e[2])
        if k in ('cast', 'lit'): return e[1]
        if k == 'comma': return self.typ(e[2])
        if k == 'call': return self.callee(e).to
        if k == 'init': return T('init')
        self.no(k)
    def either(self, e):
        """The type of c ? a : b. An array is a pointer there, const on one side counts, and void * wins."""
        flat = lambda t: T('ptr', self.real(t).to, const=False) if self.real(t).kind == 'arr' else t
        a, b = flat(self.typ(e[2])), flat(self.typ(e[3])); x, y = self.real(a), self.real(b)
        if self.null(e[2]) and y.kind in ('ptr', 'func'): return b
        if self.null(e[3]) and x.kind in ('ptr', 'func') or x.kind not in ('ptr', 'func') and y.kind not in ('ptr', 'func'): return a
        if not x.to or not y.to: self.no('the two sides of ? : are different kinds of pointers')
        p, q = self.real(x.to), self.real(y.to)
        if x.kind == y.kind == 'ptr' and 'void' in (p.kind, q.kind): return T('ptr', T('void', text='void', const=p.const or q.const))
        if x.kind != y.kind or not (x.kind == 'func' or p.kind == q.kind and (self.tsig(p.to) == self.tsig(q.to) and (p.kind == 'ptr' or norm(p.n) == norm(q.n)) if p.kind in ('ptr', 'arr') else p.text == q.text)): self.no('the two sides of ? : are different kinds of pointers')
        return b if q.const and not p.const else a
    def strsize(self, v):
        n = 1
        for m in re.finditer(r'(L?)"((?:\\.|[^"\\])*)"', v, re.S):
            if m[1]: self.no('a wide string')
            n += len(re.sub(r'\\(x[0-9a-fA-F]+|[0-7]{1,3}|.)', '.', m[2], flags=re.S).encode('utf-8'))
        return n
    def isfunc(self, e): return self.real(self.typ(e)).kind == 'func'
    def isptr(self, e): return self.real(self.typ(e)).kind in ('ptr', 'arr')
    V, SZ = T('void', text='void'), T('int', text='size_t')
    KNOWN = {'free': T('fn', V, params=[('p', T('ptr', V, notes={'owned': 1, 'opt': 1}))]),
             'malloc': T('fn', T('ptr', V), params=[('n', SZ)], notes={'owned': 1, 'opt': 1, 'count': ('id', 'n')}),
             'calloc': T('fn', T('ptr', V), params=[('a', SZ), ('b', SZ)], notes={'owned': 1, 'opt': 1, 'zero': 1, 'count': ('bin', '*', ('id', 'a'), ('id', 'b'))}),
             'memcpy': T('fn', V, params=[('d', T('ptr', V, notes={'count': ('id', 'n')})), ('s', T('ptr', T('void', text='void', const=True), notes={'count': ('id', 'n')})), ('n', SZ)]),
             'memmove': T('fn', V, params=[('d', T('ptr', V, notes={'count': ('id', 'n')})), ('s', T('ptr', T('void', text='void', const=True), notes={'count': ('id', 'n')})), ('n', SZ)]),
             'memcmp': T('fn', T('int', text='int'), params=[('a', T('ptr', T('void', text='void', const=True), notes={'count': ('id', 'n')})), ('b', T('ptr', T('void', text='void', const=True), notes={'count': ('id', 'n')})), ('n', SZ)]),
             'memset': T('fn', V, params=[('d', T('ptr', V, notes={'count': ('id', 'n')})), ('c', SZ), ('n', SZ)]),
             'realloc': T('fn', T('ptr', V), params=[('p', T('ptr', V, notes={'owned': 1, 'opt': 1})), ('n', SZ)], notes={'owned': 1, 'opt': 1, 'count': ('id', 'n')}),
             'strlen': T('fn', SZ, params=[('s', T('ptr', T('int', text='char', const=True), notes={'text': 1}))]),
             'strcmp': T('fn', T('int', text='int'), params=[(x, T('ptr', T('int', text='char', const=True), notes={'text': 1})) for x in 'ab']),
             'puts': T('fn', T('int', text='int'), params=[('s', T('ptr', T('int', text='char', const=True), notes={'text': 1}))]),
             'putchar': T('fn', T('int', text='int'), params=[('c', T('int', text='int'))]),
             'getchar': T('fn', T('int', text='int'), params=[]),
             'abort': T('fn', V, params=[]), 'exit': T('fn', V, params=[('c', T('int', text='int'))]),
             '__builtin_ctz': T('fn', T('int', text='int'), params=[('x', T('int', text='unsigned'))])}
    def direct(self, e):
        f = self.strip(e[1]); return f[1] if f[0] == 'id' and RUN and f[1] in TH.WORDS else f[1] if f[0] == 'id' and not any(f[1] in z for z in getattr(self, 'scope', None) or []) and f[1] not in self.globals else None
    def callee(self, e):
        f = self.direct(e)
        if f is None:
            if not RUN: self.no('a call through a pointer')
            t = self.real(self.typ(e[1]))
            if t.kind != 'func': self.no('a call of something that is no function')
            return t.to
        if f == '__take__' and not e[2]: self.no('TAKE of nothing')
        if f == '__take__': t = self.typ(e[2][0]); return T('fn', T(t.kind, t.to, t.text, False, t.n, t.params), params=[('p', T('void', text='void'))], notes={**t.notes, 'owned': 1})
        if not (f in self.fns and (self.fns[f]['body'] or RUN and 'unsafe' in self.fns[f]['t'].notes)):
            if RUN and f in FORMAT: return self.printf(e[2], f)
            if f == 'printf': self.no('nothing is known of printf()')
            if f in self.KNOWN or RUN and f in library():
                if f == 'realloc' and not RUN: self.no('nothing is known of realloc()')
                t = library()[f] if RUN and f in library() else self.KNOWN[f]
                for q in (t.to, *(q for _, q in t.params)):
                    while q.kind == 'ptr': q = q.to
                    if q.kind == 'named' and q.text not in self.typedefs: self.no(f'{f}() needs its header')
                return t
        if RUN and f in TH.WORDS:
            q = T('int', text='long long') if f == TH.TIME else T('void', text='void')
            if f in TH.ATOMS:
                q = self.real(self.typ(self.strip(e[2][0])[2])) if len(e[2]) > 2 and self.strip(e[2][0])[:2] == ('un', '&') and not f.endswith('compare_exchange_n') else T('int', text='int')
                if q.kind != 'int': self.no('atomic functions work on numbers only')
            return T('fn', T(q.kind, None, q.text), params=[(f'x{i}', T('int', text='int')) for i in range(len(e[2]))])
        if f not in self.fns: self.no(f'nothing is known of {f}()')
        self.used.add(f); t = self.fns[f]['t']
        if any(n == '...' for n, _ in t.params): self.no(f'{f}() takes any number of arguments')
        return t
    def known(self, e, *names): f = self.direct(e) if e[0] == 'call' else None; return f in names and not (f in self.fns and self.fns[f]['body'])
    def tsig(self, t):
        t = self.real(t)
        if t.kind == 'func': return ('func', self.fsig(t.to))
        return (t.kind, t.const) + ((self.tsig(t.to),) if t.kind in ('ptr', 'arr') else (t.text,))
    def fsig(self, f):
        m = {n: ('id', f'#{i}') for i, (n, _) in enumerate(f.params)}; notes = lambda n: tuple(sorted((k, repr(norm(self.subst(v, m))) if isinstance(v, tuple) else '') for k, v in n.items() if k not in ('unsafe', 'static')))
        return tuple((self.tsig(q), notes(q.notes)) for _, q in f.params), self.tsig(f.to), notes(f.notes)
    def match(self, t, e):
        """A function goes only where one with the same notes is expected."""
        if not RUN or e[0] == 'init': return
        if self.strip(e)[0] == 'if': self.match(t, self.strip(e)[2]); return self.match(t, self.strip(e)[3])
        t = self.real(t); a, b = t.kind == 'func', self.isfunc(e)
        if a and self.null(e): return
        if a != b: self.no('a function where a number or pointer belongs' if b else 'a function pointer made from something else')
        if a and self.fsig(t.to) != self.fsig(self.real(self.typ(e)).to): self.no('a function with other types or notes than expected')
    def printf(self, args, name):
        k, scan, first = FORMAT[name]; text = T('ptr', T('int', text='char', const=True), notes={'text': 1})
        a = self.strip(args[k]) if len(args) > k else ('num', '0')
        if a[0] != 'str': self.no(f'{name} needs its format written out')
        ps = [*first, ('f_', text)]; v = ''.join(re.findall(r'"((?:\\.|[^"\\])*)"', a[1])); num = lambda: ps.append((f'a{len(ps)}_', T('int', text='size_t')))
        if scan:
            for m in re.finditer(r'%(?:%|(\*?)(\d*)(hh|h|ll|l|z|j|t)?(\[\^?\]?[^\]]*\]|.))', v, re.S):
                if m[0] == '%%' or m[1]: continue
                if m[4][0] in 's[' and m[2] and len(m[2]) < 18 and not m[3]: ps.append((f'a{len(ps)}_', T('ptr', T('int', text='char'), notes={'count': ('num', str(int(m[2]) + 1))})))
                elif m[4] == 'c' and not m[3]: ps.append((f'a{len(ps)}_', T('ptr', T('int', text='char'), notes={'count': ('num', m[2] or '1')})))
                elif m[4] in 'diuxXo': ps.append((f'a{len(ps)}_', T('ptr', T('int', text=('unsigned ' if m[4] in 'uxXo' else '') + {'hh': 'char', 'h': 'short', 'l': 'long', 'll': 'long long', None: 'int', 'z': 'long long', 'j': 'long long', 't': 'long long'}[m[3]]))))
                elif m[4] in 'feg' and m[3] in (None, 'l'): ps.append((f'a{len(ps)}_', T('ptr', T('int', text='double' if m[3] else 'float'))))
                else: self.no(f'{m[0]} in {name}' + (': give it a width, one less than the size of the array' if m[4][0] in 's[' else ''))
            return T('fn', T('int', text='int'), params=ps)
        for m in re.finditer(r'%(?:%|[-+ #0]*(\*|\d*)(?:\.(\*|\d*))?(hh|h|ll|l|z|j|t|I64)?(.))', v, re.S):
            if m[0] == '%%': continue
            for w in m[1], m[2]:
                if w == '*': num()
            if m[4] == 's' and not m[3]: ps.append((f'a{len(ps)}_', text))
            elif m[4] in 'diuxXoc' or m[4] in 'feEgG' and m[3] in (None, 'l'): num()
            elif m[4] == 'p': ps.append((f'a{len(ps)}_', T('ptr', T('void', text='void', const=True), notes={'opt': 1, 'count': ('num', '0')})))
            else: self.no(f'{m[0]} in {name}')
        return T('fn', T('int', text='int'), params=ps)

    # ---- facts: true of every element of an array in a finished, constant struct; checked when that is made
    def ast(self, n):
        if n not in self.asts:
            i, s = self.i, getattr(self, 'scope', None); self.i = self.fns[n]['brace']; a = self.stmt(); self.i = i; self.scope = s
            names = {}
            for k, t in [*self.fns[n]['t'].params, *((k, t) for x in self.walk(a) if x[0] == 'decl' for k, t, _ in x[2])]: names.setdefault(k, set()).add(self.real(t).kind)
            self.asts[n] = self.steps(a, {k for k, v in names.items() if v == {'ptr'}})
        return self.asts[n]
    def steps(self, x, ps):
        def one(e):
            z = self.strip(e)
            if z[0] == 'comma': return ('comma', one(z[1]), one(z[2]))
            if z[0] in ('post', 'un') and z[1] == '++' and self.strip(z[2])[0] == 'id' and self.strip(z[2])[1] in ps: v = self.strip(z[2]); return ('set', '=', v, ('un', '&', ('at', v, ('num', '1'))))
            if z[0] == 'set' and z[1] == '+=' and self.strip(z[2])[0] == 'id' and self.strip(z[2])[1] in ps: v = self.strip(z[2]); return ('set', '=', v, ('un', '&', ('at', v, z[3])))
            return e
        if isinstance(x, list): return [self.steps(y, ps) for y in x]
        if not isinstance(x, tuple) or not x: return x
        if x[0] == 'expr': return (x[0], x[1], one(x[2]))
        if x[0] == 'for': return (*x[:2], self.steps(x[2], ps), x[3], x[4] and one(x[4]), self.steps(x[5], ps))
        if x[0] in ('block', 'if', 'while', 'switch', 'do'): return tuple(self.steps(y, ps) if isinstance(y, list) or isinstance(y, tuple) and y and y[0] in ('block', 'expr', 'for', 'if', 'while', 'switch', 'do') and i > 1 else y for i, y in enumerate(x))
        return x
    def walk(self, x):
        if isinstance(x, (tuple, list)):
            if isinstance(x, tuple) and x and isinstance(x[0], str): yield x
            for y in parts(x): yield from self.walk(y)
    def moves(self, n):
        """Whether it changes a pointer or a length in a struct by itself: in an assignment, or by giving its address away."""
        a = self.ast(n); names = {k: [t] for k, t in self.fns[n]['t'].params}
        for x in self.walk(a):
            if x[0] == 'decl':
                for k, t, _ in x[2]: names.setdefault(k, []).append(t)
        if any(len({repr(self.real(t)) + t.text for t in v}) > 1 and any(self.real(t).kind != 'int' for t in v) for v in names.values()): return True      # two types under one name: not worth telling apart
        old, self.scope = getattr(self, 'scope', None), [{k: v[0] for k, v in names.items()}]
        try:
            for x in self.walk(a):
                if x[0] in ('set', 'post') or (x[0] == 'un' and x[1] in ('++', '--')):
                    z = self.strip(x[2])
                    if z[0] != 'id' and (self.holds(self.typ(z), 'ptr') or self.is_count(z)): return True
                if x[0] == 'un' and x[1] == '&':
                    z = self.strip(x[2])
                    if z[0] == 'mem' and (self.real(self.typ(z)).kind == 'ptr' or self.is_count(z)): return True
            return False
        except (Refuse, KeyError, AttributeError, TypeError, IndexError): return True
        finally: self.scope = old
    def quiet(self, f): return all(self.real(q).kind != 'ptr' or 'owned' not in q.notes and (self.real(q).to.const or not self.holds(self.real(q).to, 'ptr')) for _, q in f.params)
    def stable(self, n, seen=()):
        """No struct with pointers changes in it, so lengths and such pointers can be read once."""
        if n in seen: return True
        if self.moves(n): return False
        for x in self.walk(self.ast(n)):
            if x[0] == 'lit' and self.holds(x[1], 'ptr'): return False
            if x[0] == 'decl' and any(self.real(t).kind == 'struct' and self.holds(t, 'ptr') for _, t, _ in x[2]): return False
            if x[0] == 'call':
                f = self.strip(x[1])[1]
                if not isinstance(f, str): return False
                if RUN and (f in library() or f in FORMAT) and f not in self.fns and self.quiet(library().get(f) or T('fn', params=[])): continue
                if not isinstance(f, str) or f == '__take__': return False
                if f in ('memset', 'memcpy', 'memmove', 'memcmp', '__builtin_ctz', 'strlen', 'strcmp', 'puts', 'putchar', 'getchar', 'printf', 'exit', 'abort'): continue
                if f not in self.fns: return False
                if self.fns[f]['body'] and 'unsafe' not in self.fns[f]['t'].notes:
                    if not self.stable(f, (*seen, n)): return False
                elif any('owned' in t.notes or (self.real(t).kind == 'ptr' and not self.real(t).to.const and self.holds(self.real(t).to, 'ptr')) for _, t in self.fns[f]['t'].params): return False
        return True
    def begin(self, name):
        f = self.fns[name]; a = self.ast(name); self.cache, self.copy, self.orig = {}, {}, {}
        self.set_ids = {self.strip(x[2])[1] for x in self.walk(a) if x[0] in ('set', 'post') or (x[0] == 'un' and x[1] in ('++', '--')) if self.strip(x[2])[0] == 'id'}
        names = [d[0] for x in self.walk(a) if x[0] == 'decl' for d in x[2]]
        self.once = {n for n in names if names.count(n) == 1} - self.set_ids - {n for n, _ in f['t'].params}
        self.steady = {n for n, t in f['t'].params if self.real(t).kind == 'ptr' and not {'opt', 'count', 'owned'} & set(t.notes)} - self.set_ids - set(names)
        self.is_stable = self.stable(name); self.firm[name] = set(self.steady)
    def path(self, e):
        ms = []; e = self.strip(e)
        while True:
            if e[0] == 'mem':
                if RUN and self.threaded and TH.noted(self, self.typ(e), 'guarded'): return None      # not to be read before the mutex is locked
                ms.append(e[2]); e = self.strip(e[1])
            elif e[0] == 'at' and self.strip(e[2]) == ('num', '0') and self.strip(e[1])[:2] == ('un', '&'): e = self.strip(self.strip(e[1])[2])
            else: break
        if e[0] == 'un' and e[1] == '*': e = ('at', e[2], ('num', '0'))
        if e[0] == 'at' and self.strip(e[2]) == ('num', '0') and self.strip(e[1])[0] == 'id' and self.strip(e[1])[1] in self.steady and self.strip(e[1])[1] in self.scope[0]: return self.strip(e[1])[1], tuple(reversed(ms))
    def cached(self, e):
        if self.cache is None or not self.is_stable: return None
        z = self.strip(e)
        while RUN and z[0] in ('mem', 'at'):                 # in a union: only there while its WHEN holds, so not to be read beforehand
            if self.union(z): return None
            z = self.strip(z[1])
        p = self.path(e)
        if not p or not p[1]: return None
        t = self.typ(e); r = self.real(t); own = self.real(self.typ(e[1])); obj = self.real(self.scope[0][p[0]]).to
        if r.kind not in ('ptr', 'int'): return None
        fixed = obj.const and self.real(obj).text in self.facts
        if not fixed and not (r.kind == 'ptr' and t.notes) and not self.is_count(e): return None
        self.cache[p] = t; return '___'.join((p[0], *p[1]))
    def origin(self, e):
        """(struct, member) of the constant array with facts that e points into."""
        e = self.strip(e)
        if e[0] == 'id': return self.orig.get(e[1])
        if e[0] == 'bin' and e[1] == '+': return self.origin(e[2])
        if e[0] == 'un' and e[1] == '&' and self.strip(e[2])[0] == 'at': return self.origin(self.strip(e[2])[1])
        if e[0] == 'mem' and self.cache is not None and self.is_stable and self.path(e) and len(self.path(e)[1]) == 1:
            o = self.real(self.typ(e[1])); obj = self.real(self.scope[0][self.path(e)[0]]).to; m = self.members(o)[e[2]]
            if obj.const and e[2] in self.facts.get(o.text, {}) and m.kind == 'ptr' and m.to.const: return e[1], e[2]
    def says(self, o, value):
        if RUN: return ''
        ty = self.real(self.typ(o[0])); e, c = self.facts[ty.text][o[1]]
        c = self.subst(c, {**{m: ('mem', o[0], m) for m in self.members(ty)}, e: value}); return ' '.join(f'ASSUME_({self.g(x)});' for x in self.ands(c))
    def ands(self, c):
        c = self.strip(c); return self.ands(c[2]) + self.ands(c[3]) if c[0] == 'bin' and c[1] == '&&' else [c]
    def element(self, a, member=None):
        """An element of such an array, with what is known of it."""
        b = self.strip(a[1]); o = self.origin(b)
        if not o or getattr(self, 'bare', False): return None
        if b[0] == 'id' and b[1] in self.copy and self.strip(a[2]) == ('num', '0'): return f'{b[1]}__v.{member}' if member else None
        t = self.typ(a); self.scope.append({'v_': T(t.kind, t.to, t.text, True)}); s = self.says(o, ('id', 'v_')); self.scope.pop()
        self.apart(a[1], a[2]); return f'({{ {self.show(T(t.kind, t.to, t.text, True), "v_")} = ({self.g(a[1])})[{self.ck(self.g(a[2]), self.length(a[1]), key=('at', a))}]; {s} v_{"." + member if member else ""}; }})'
    def limit(self, x):
        x = self.strip(x)
        if x[0] != 'mem': return None
        m = self.members(self.typ(x[1])); n = m[x[2]].notes.get('atmost')
        return n and self.g(self.subst(n, {k: ('mem', x[1], k) for k in m}))
    def lv(self, x):
        z = x = self.strip(x)
        while z[0] in ('mem', 'par', 'at'):
            if self.union(z) and not (RUN and self.pure(x)): self.no('writes into a union')
            if z[0] == 'mem' and 'grows' in self.typ(z).notes: self.hard.add(self.fn['name'])
            if z[0] == 'mem' and 'stays' in self.typ(z).notes: self.no(f'changes {z[2]}, which STAYS')
            z = self.strip(z[1])
        q = RUN and self.guard(x)
        if q:
            old, self.inside = getattr(self, 'inside', False), True
            try: return f'(*({{ {q} &{self.lv1(x)}; }}))'
            finally: self.inside = old
        return self.lv1(x)
    def guard(self, x):
        """A place in a union may only be written while that is what is in it."""
        out = []; z = self.strip(x)
        while z[0] in ('mem', 'at'):
            if self.union(z): out.append(self.need(self.g(self.subst(self.typ(z).notes['when'], self.sib(z))), 'when', z))
            z = self.strip(z[1])
        return ' '.join(q + ';' for q in out)
    def lv1(self, x): x = self.strip(x); return f'{self.g(x[1])}.{x[2]}' if x[0] == 'mem' else self.g(x)
    def limits(self, t, at):
        for m, q in self.members(t).items():
            if 'atmost' in q.notes: yield ('mem', at, m)
            elif self.real(q).kind == 'struct': yield from self.limits(q, ('mem', at, m))
    def proven(self, ty):
        """C that checks every fact about one struct."""
        t = T('struct', text=ty); self.scope = [{'x': T('ptr', T('struct', text=ty, const=True))}]; self.cache = None; out = []; x = ('at', ('id', 'x'), ('num', '0'))
        self.bare = True
        for m, (e, c) in self.facts[ty].items():
            q = self.members(t)[m]; sib = {k: ('mem', x, k) for k in self.members(t)}
            if q.kind == 'ptr':
                self.scope[0]['v'] = q.to; k = self.g(self.subst(c, {**sib, e: ('id', 'v')}))
                out.append(f'    for (size_t i = 0; i < {self.g(self.subst(q.notes["count"], sib))}; i++) {{ {self.show(T(q.to.kind, q.to.to, q.to.text, True), "v")} = x->{m}[i]; if (!({k})) __builtin_trap(); }}')
            else: out.append(f'    if (!({self.g(self.subst(c, {**sib, e: ("mem", x, m)}))})) __builtin_trap();')
        self.bare = False; return f'void {ty.split()[-1]}_proven(const {ty} *x)\n{{\n' + '\n'.join(out) + '\n}\n'

    # ---- code with checks
    def key(self, kind, node): return (*self.where, self.fn['name'], kind, norm(node))
    # ---- inner loops, twice: without checks when the first and the last index fit, which is asked once before it starts
    loop = None                                              # (its variable, what changes in it, the questions) while the copy without checks is written
    def same_each(self, e):
        """The same each time round: numbers, and locals that nothing in the loop changes and nobody has the address of."""
        e = self.strip(e); k = e[0]
        if k == 'num': return True
        if k == 'id':
            t = next((z[e[1]] for z in reversed(self.scope) if e[1] in z), None)
            return bool(t) and e[1] != self.loop[0] and e[1] not in self.loop[1] and 'static' not in t.notes and self.real(t).kind in ('int', 'ptr') if self.loop else False
        if k == 'cast': return self.real(e[1]).kind == 'int' and self.real(self.typ(e[2])).kind == 'int' and self.same_each(e[2])
        return k == 'bin' and e[1] in ('+', '-', '*') and self.same_each(e[2]) and self.same_each(e[3])
    def climbs(self, e):
        """Goes up by one each time round, or stays the same."""
        e = self.strip(e); k = e[0]
        if self.same_each(e) or e == ('id', self.loop[0]): return True
        if k == 'cast': return self.strip(e[2]) == ('id', self.loop[0]) and self.wide(e[1])
        return k == 'bin' and (e[1] == '+' and (self.climbs(e[2]) and self.same_each(e[3]) or self.same_each(e[2]) and self.climbs(e[3])) or e[1] == '-' and self.climbs(e[2]) and self.same_each(e[3]))
    def wide(self, t): t = self.real(t); return t.kind == 'int' and bool(t.text) and set(t.text.split()) <= {'int', 'long', 'signed', 'unsigned', 'size_t'}
    def ahead(self, i, n):
        """The index i needs no check in this copy of the loop: the question is asked before it.
        Both fit and the last is as much above the first as the loop variable climbs: so it goes round fewer than n times, and no number wrapped on the way."""
        if not self.loop or not self.wide(self.typ(i)) or not self.climbs(i): return False
        a, b = (self.g(self.subst(i, {self.loop[0]: ('id', x)})) for x in ('jf_', 'jl_'))
        q = f'(unsigned long long)({a}) < ({n})'
        if not self.same_each(i): q += f' && (unsigned long long)({b}) < ({n}) && (unsigned long long)({a}) <= (unsigned long long)({b}) && (unsigned long long)({b}) - (unsigned long long)({a}) == (unsigned long long)jl_ - (unsigned long long)jf_'
        if q not in self.loop[2]: self.loop[2].append(q)
        return True
    def twice(self, st):
        """The body of  for (..; j < e; j++)  without its checks, and when that may be used. None: only the plain one."""
        _, _, init, cond, step, body = st
        if not RUN or self.loop or not cond or not step: return None
        c, p = self.strip(cond), self.strip(step)
        if p[0] in ('un', 'post') and p[1] == '++': j = self.strip(p[2])
        elif p[0] == 'set' and p[1] == '+=' and self.strip(p[3]) == ('num', '1'): j = self.strip(p[2])
        else: return None
        t = next((z[j[1]] for z in reversed(self.scope) if j[1] in z), None) if j[0] == 'id' else None
        if not t or not self.wide(t) or set(t.notes) or t.const or c[0] != 'bin' or c[1] not in ('<', '<='): return None
        left = self.strip(c[2]); plus = '0'
        if left[0] == 'bin' and left[1] == '+' and self.strip(left[3])[0] == 'num': plus = self.strip(left[3])[1]; left = self.strip(left[2])
        if left != j: return None
        changed = set()
        for x in self.walk(body):
            if x[0] in ('for', 'while', 'do', 'label') or x[0] == 'decl' and any('static' in q.notes for _, q, _ in x[2]): return None
            if x[0] == 'set' or x[0] in ('un', 'post') and x[1] in ('++', '--'):
                y = self.strip(x[2]); changed |= {y[1]} if y[0] == 'id' else set()
            if x[0] == 'decl': changed |= {n for n, _, _ in x[2]}
        for x in self.walk(self.fn['ast']):                  # whose address was taken may change behind our back
            if x[0] == 'un' and x[1] == '&':
                y = self.strip(x[2])
                while y[0] in ('mem', 'at'): y = self.strip(y[1])
                changed |= {y[1]} if y[0] == 'id' and self.strip(x[2])[0] != 'at' else set()
        if j[1] in changed: return None
        self.loop = (j[1], changed, []); n = self.checks
        try:
            if not self.same_each(c[3]): return None
            J = T('int', text=self.real(t).text); self.scope.append({'jf_': J, 'jl_': J}); text = self.block(body)
            over = self.g(self.subst(c, {j[1]: ('cast', J, ('bin', '+', ('id', 'jl_'), ('num', '1')))})); asked = self.loop[2]; s = self.show(J)
            if not asked:
                for k in [k for k in self.log if k > n]: del self.log[k]
                self.checks = n; return None
            return f'{s} jf_ = {j[1]}, jl_ = ({s})(({self.g(c[3])}) - ({plus}){" - 1" if c[1] == "<" else ""}); if (jl_ >= jf_ && ({s})(jl_ + 1) > jl_ && !({over}) && {" && ".join(asked)}) ', text
        finally:
            self.loop = None
            if self.scope and 'jl_' in self.scope[-1]: self.scope.pop()
    def ck(self, i, n, past=False, key=None):
        self.checks += 1; self.log[self.checks] = (*self.where, self.fn['name'], 'past the end' if past else 'index', i, n, key and self.key(*key)); return f'{"CE_" if past else "CK_"}({i}, {n}, {self.checks})'
    def need(self, cond, *key): self.checks += 1; self.log[self.checks] = (*self.where, self.fn['name'], 'needs', cond, '', key and self.key(*key)); return f'NEED_({cond}, {self.checks})'
    def plain(self, e):
        old, self.bare = getattr(self, 'bare', False), True
        try: return self.g(e)
        finally: self.bare = old
    def table(self, e): return e[0] == 'id' and not any(e[1] in s for s in self.scope) and e[1] in self.globals and self.globals[e[1]].kind == 'arr' and 'count' in self.globals[e[1]].notes
    def length(self, e):
        """How many elements there are from where e points."""
        e = self.strip(e); k = e[0]
        if self.null(e): return '(size_t)0'
        t = self.real(self.typ(e))
        if t.kind == 'arr' and not self.table(e):
            if RUN and k == 'id' and (t.n is None or self.fold(t.n) is None): return f'(sizeof({e[1]}) / sizeof({e[1]}[0]))'
            if t.n is None: self.no('an array of unknown size')
            return f'(size_t)({self.g(t.n)})'
        if k == 'id' and self.table(e): return '(size_t)(' + self.g(self.globals[e[1]].notes['count']) + ')'
        t = self.typ(e) if self.typ(e).notes else t
        if RUN and k in ('at', 'mem') and 'text' in t.notes: return f'({self.g(e)} ? (size_t)__builtin_strlen({self.g(e)}) + 1 : 0)'
        if k == 'at' and RUN and not t.notes:
            b = self.strip(e[1]); ps = self.fn['t'].params; text = self.fn['name'] == 'main' and len(ps) > 1 and b == ('id', ps[1][0]) and b[1] not in self.set_ids
            return f'({self.g(e)} ? (size_t)__builtin_strlen({self.g(e)}) + 1 : 0)' if text else f'({self.g(e)} ? (size_t)1 : 0)'
        if k == 'at': return '(size_t)1' if not t.notes else self.no('the length of this pointer is not known')      # the prover asks where it is from
        if k == 'call' and self.known(e, '__take__') and RUN: return self.length(e[2][0])
        if k == 'id' and e[1] in self.globals and not any(e[1] in z for z in self.scope) and 'text' in t.notes: return f'({e[1]} ? (size_t)__builtin_strlen({e[1]}) + 1 : 0)'
        if k == 'id': return e[1] + '__n' if any(e[1] in s for s in self.scope) else self.no('a global pointer')
        if k == 'mem':
            n = t.notes
            c = '(size_t)(' + self.g(self.subst(n['count'], self.sib(e))) + ')' if 'count' in n else '(size_t)1'
            return f'({self.g(e)} ? {c} : 0)' if 'opt' in n or RUN else c
        if k == 'bin' and e[1] == '+': return f'({self.length(e[2])} - (size_t)({self.g(e[3])}))'
        if k == 'un' and e[1] == '&':
            x = self.strip(e[2])
            return f'({self.length(x[1])} - (size_t)({self.g(x[2])}))' if x[0] == 'at' else '(size_t)1'
        if k == 'if': return f'({self.g(e[1])} ? {self.length_as(t, e[2])} : {self.length_as(t, e[3])})' if RUN else f'({self.g(e[1])} ? {self.length(e[2])} : {self.length(e[3])})'
        if k == 'cast': return self.length_as(e[1], e[2])
        self.no('the length of this pointer is not known')
    def reborn(self, a, e):
        """Memory that is zero, or was the same kind before: it may hold pointers."""
        x = self.strip(e)
        while x[0] == 'cast': x = self.strip(x[2])
        if x[0] == 'id': x = self.tempcall.get(x[1], x)
        if a.text.startswith('system type'): return False
        if self.known(x, 'malloc', 'calloc'): return True
        return self.known(x, 'realloc') and (self.null(x[2][0]) or self.same(a, self.real(self.typ(x[2][0])).to))
    def zeroed(self, q, p, x, n, where):
        """p, just stored in a member that owns text, has to have its zero; const, so nobody can take it away later."""
        t = self.real(self.real(q).to)
        if not self.size1(t): self.no('text that is not char')
        if not t.const: self.no('OWNED TEXT in a struct has to be const char *: a change could remove the zero at its end')
        self.checks += 1; self.log[self.checks] = (*self.where, self.fn['name'], 'needs', f'{p} has a zero at its end', '', self.key('str', where))
        return ('!%s || ' % p if 'opt' in q.notes else '') + f'STR_({p}, {n}, {self.checks})'
    def static_text(self, e):
        e = self.strip(e)
        if e[0] == 'str' or self.null(e): return True
        if e[0] == 'if': return self.static_text(e[2]) and self.static_text(e[3])
        return e[0] in ('mem', 'at', 'id') and 'text' in self.typ(e).notes and 'owned' not in self.typ(e).notes and 'from' not in self.typ(e).notes and not (e[0] == 'id' and any(e[1] in z for z in self.scope))
    def length_as(self, to, e, inner=None):
        """The same after converting it to another type, with whether that is allowed at all."""
        if self.null(e): return '(size_t)0'
        to, fr = self.real(to), self.real(self.typ(e))
        if fr.kind not in ('ptr', 'arr'): self.no('a number becomes a pointer')
        if RUN and self.real(fr.to).const and not self.real(to.to).const: self.no('takes const away')
        a, b = self.real(to.to), self.real(fr.to)
        n = inner or self.length(e)
        if a.kind in ('void', 'int') and not inner and self.holds(b, 'raw' if RUN else 'ptr') and not to.to.const: self.no('memory with pointers in it becomes plain memory')
        if RUN and self.threaded and not (a.kind == b.kind and a.text == b.text) and (TH.shares(self, TH.T_(fr.to)) or b.kind != 'void' and TH.shares(self, to.to)): self.no('memory that threads share becomes another kind of memory')
        if a.kind == 'void' and b.kind == 'void': return n
        if a.kind == 'void': return f'({n} * sizeof({self.show(fr.to)}))'
        if b.kind == 'void':
            if RUN and self.holds(a, 'raw') and not self.reborn(a, e) or not RUN and self.holds(a, 'ptr') and not (self.strip(e)[0] == 'call' and 'zero' in self.callee(self.strip(e)).notes): self.no('memory that is not cleared becomes something with pointers in it')
            return f'({n} / sizeof({self.show(to.to)}))'
        if not self.same(a, b) and not (self.size1(a) and self.size1(b)): self.no('one kind of pointer becomes another')
        return n
    def hoist(self, e):
        """Numbers with side effects get a name first, so that a check can look at them again."""
        pre = []
        def go(x):
            if self.pure(x): return x
            if x[0] == 'cast' and self.real(x[1]).kind == 'ptr' and self.strip(x[2])[0] == 'call': x = ('call', *self.strip(x[2])[1:]) if self.real(self.typ(x[2])).to.kind == 'void' or self.same(self.typ(x[2]), x[1]) else x
            if x[0] in ('call', 'post', 'set') or x[0] == 'un' and x[1] in ('++', '--'):
                t = self.real(self.typ(x))
                if t.kind == 'ptr' and x[0] in ('call', 'set'):
                    self.temps += 1; n = f'h{self.temps}_'; c = self.store(n, t, x) if x[0] == 'call' else f'{self.g(x)}; {n} = {self.strip(x[2])[1]}; {n}__n = {self.strip(x[2])[1]}__n;' if self.strip(x[2])[0] == 'id' else None
                    if not c: return x
                    if x[0] == 'call': self.tempcall[n] = x
                    self.scope[-1][n] = T('ptr', t.to); pre.append(f'{self.show(T("ptr", t.to), n)} = 0; __attribute__((unused)) size_t {n}__n = 0; {c}'); return ('id', n)
                if t.kind == 'func': self.temps += 1; n = f'h{self.temps}_'; c = self.g(x); self.scope[-1][n] = T('func', t.to); pre.append(f'{self.show(T("func", t.to), n)} = {c};'); return ('id', n)
                if t.kind != 'int': return x
                self.temps += 1; n = f'h{self.temps}_'; c = self.g(x); self.scope[-1][n] = T('int', text=t.text)
                pre.append(f'{t.text} {n} = {c};'); return ('id', n)
            if x[0] in ('par', 'cast', 'at', 'un', 'mem') or x[0] == 'bin' and x[1] not in ('&&', '||'): return tuple(go(y) if isinstance(y, tuple) else y for y in x)
            return x
        e = go(e); return ' '.join(pre), e
    def store(self, var, vt, e):
        """var = e, for a pointer, with its length."""
        if RUN and self.strip(e)[0] not in ('if', 'call') and not self.pure(e):
            pre, e = self.hoist(e)
            if pre: return f'{{ {pre} {self.store(var, vt, e)} }}'
        x = self.strip(e)
        if x[0] == 'if' and any(self.strip(b)[0] == 'call' for b in x[2:]):
            return f'if ({self.g(x[1])}) {{ {self.store(var, vt, x[2])} }} else {{ {self.store(var, vt, x[3])} }}'
        if RUN and x[0] == 'cast' and self.strip(x[2])[0] == 'call':
            if not self.same(x[1], vt): self.no('one kind of pointer becomes another')
            x = self.strip(x[2])
        if RUN and self.known(x, '__take__'): return f'{{ size_t l_ = {self.length_as(vt, x[2][0])}; {var} = {self.g(x)}; {var}__n = l_; }}'
        if RUN and x[0] == 'call' and not all(map(self.pure, x[2])):
            hs = [self.hoist(a) for a in x[2]]; pre = ' '.join(h for h, _ in hs if h); y = ('call', x[1], [h for _, h in hs])
            if pre and all(map(self.pure, y[2])): return f'{{ {pre} {self.store(var, vt, y)} }}'
        if RUN and x[0] == 'call':
            f = self.callee(x)
            if self.real(f.to).kind != 'ptr': self.no('a number becomes a pointer')
            if 'text' in f.notes and 'count' not in f.notes: self.length_as(vt, x, 'l_'); return f'{{ {var} = {self.g(x)}; {var}__n = {var} ? __builtin_strlen({var}) + 1 : 0; }}'
        if x[0] == 'call':
            f = self.callee(x)
            if 'owned' not in f.notes and 'from' not in f.notes: self.no('a function that returns a borrowed pointer')
            c = self.subst(f.notes.get('count', ('num', '1')), {n: a for (n, _), a in zip(f.params, x[2])})
            if not self.pure(c): self.no('the length of the result depends on something with side effects')
            after = self.real(f.to).to.kind != 'void' or any(y[0] == 'un' and y[1] == '*' for y in self.walk(c))      # *cap: known afterwards
            n = f'(size_t)({self.g(c)})'; done = f'{var}__n = {var} ? {self.length_as(vt, x, "l_")} : 0;'
            return f'{{ size_t l_; {"" if after else f"l_ = {n}; "}{var} = {self.g(x)}; {f"l_ = {var} ? {n} : 0; " if after else ""}{done} }}'
        if not self.pure(x): self.no('a pointer from an expression with side effects')
        return f'{{ size_t l_ = {self.length_as(vt, e)}; {var} = {self.g(e)}; {var}__n = l_; }}'
    def is_count(self, x):
        x = self.strip(x)
        if x[0] != 'mem': return []
        return [m for m, t in self.members(self.typ(x[1])).items() if 'count' in t.notes and x[2] in self.names_only(t.notes['count'])]
    def g(self, e, arg=None):
        k = e[0]; g = self.g
        if k == 'par': return f'({g(e[1])})'
        if k in ('num', 'chr', 'str'): return e[1]
        if k == 'id':
            self.typ(e)
            if e[1] in self.globals and self.holds(self.globals[e[1]], 'ptr') and not any(e[1] in s for s in self.scope) and not (RUN and self.tabled(e[1])): self.no('a global with pointers')
            if RUN and self.isfunc(e) and e[1] in self.fns and not any(e[1] in s for s in self.scope) and e[1] not in self.globals and self.fns[e[1]]['stops']: pass
            return e[1]
        if k == 'sizeT': return f'sizeof({self.show(e[1])})'
        if k == 'sizeE':
            if self.strip(e[1])[0] not in ('id', 'mem', 'at', 'str') and self.strip(e[1])[:2] != ('un', '*'): self.no('sizeof of a calculation')
            return f'sizeof({self.plain(e[1])})'
        if k == 'at':
            if getattr(self, 'bare', False): return f'{g(e[1])}[{g(e[2])}]'
            c = self.strip(e[1])
            if RUN and c[0] == 'call' and self.real(self.typ(c)).kind == 'ptr' and 'owned' not in self.callee(c).notes:
                if not self.pure(e[2]): self.no('indexes the result of something with side effects')
                t = self.real(self.typ(c)); return f'(*({{ {self.show(T("ptr", t.to), "t_")} = 0; size_t t___n = 0; {self.store("t_", t, c)} t_ + {self.ck(g(e[2]), "t___n", key=("at", e))}; }}))'
            a = self.real(self.typ(e[1]))
            if RUN and c[0] == 'at' and a.kind == 'arr' and a.n and self.fold(a.n) is not None and self.ahead(e[2], str(self.fold(a.n))): return f'({g(e[1])})[(unsigned long long)({g(e[2])})]'
            if RUN and c[0] == 'at' and a.kind == 'arr' and a.n and self.fold(a.n) is not None: return f'({g(e[1])})[{self.ck(g(e[2]), str(self.fold(a.n)), key=("at", e))}]'
            if not self.pure(e[1]): self.no('indexes the result of something with side effects')
            q = self.element(e) if self.real(self.typ(e)).kind == 'int' else None
            if q: return q
            self.apart(e[1], e[2])
            if RUN and c[0] == "id" and (a.kind == "arr" and a.n and self.fold(a.n) is not None and not self.table(c) or a.kind == "ptr" and self.same_each(c)) and self.ahead(e[2], self.length(e[1])): return f'({g(e[1])})[(unsigned long long)({g(e[2])})]'
            return f'({g(e[1])})[{self.ck(g(e[2]), self.length(e[1]), key=("at", e))}]'
        if k == 'mem':
            if self.union(e) and not getattr(self, 'bare', False) and not getattr(self, 'inside', False):
                if not self.pure(e): self.no('a union in something with side effects')
                return f"({self.need(g(self.subst(self.typ(e).notes['when'], self.sib(e))), 'when', e)}, {g(e[1])}.{e[2]})"
            t = self.typ(e); q = None if getattr(self, 'bare', False) else self.cached(e)
            if q: return q
            x = self.strip(e[1]); x = ('at', x[2], ('num', '0')) if x[0] == 'un' and x[1] == '*' else x
            if x[0] == 'at' and self.real(t).kind == 'int' and self.pure(x): q = self.element(x, e[2])
            if q: return q
            if 'atmost' in t.notes and not RUN and not getattr(self, 'bare', False): return f'({{ {self.show(T(t.kind, t.to, t.text), "v_")} = {g(e[1])}.{e[2]}; ASSUME_(v_ <= {self.limit(e)}); v_; }})'
            return f'{g(e[1])}.{e[2]}'
        if k == 'un':
            op, x = e[1], self.strip(e[2])
            if RUN and self.isfunc(x): return g(x) if op in '*&' else f'({op}{g(x)})' if op == '!' else self.no('arithmetic on a function')
            if op == '*' and RUN and x[0] == 'post' and x[1] == '++' and self.isptr(x[2]):
                p = self.strip(x[2])
                if p[0] != 'id' or not any(p[1] in z for z in self.scope): self.no('steps a pointer')
                t = self.real(self.typ(p)); return f'(*({{ {self.show(T("ptr", t.to), "o_")} = {p[1]}; {self.ck("0", p[1] + "__n", key=("at", e))}; {p[1]} = {p[1]} + 1; {p[1]}__n -= 1; o_; }}))'
            if op == '*': return g(x[2]) if x[0] == 'un' and x[1] == '&' else g(('at', e[2], ('num', '0')))
            if op == '&':
                if x[0] == 'at': self.apart(x[1], x[2]); return f'(({g(x[1])}) + {self.ck(g(x[2]), self.length(x[1]), True, ("amp", x))})'
                r = x
                while r[0] == 'mem': r = self.strip(r[1])
                if r[0] == 'id' and arg is None and not RUN: self.no('the address of a local variable, other than as an argument')
                if r[0] not in ('id', 'at'): self.no('the address of something temporary')
                if self.is_count(x) and arg != 'with' and norm(x) != getattr(self, 'regrows', None): self.no(f'the address of a length, {x[2]}')
                if x[0] == 'mem' and {'atmost', 'grows'} & set(self.typ(x).notes) and norm(x) != getattr(self, 'regrows', None): self.no(f'the address of a limited number, {x[2]}')
                if x[0] == 'mem' and 'stays' in self.typ(x).notes: self.no(f'the address of {x[2]}, which STAYS')
                if self.real(self.typ(x)).kind in ('ptr', 'arr'): self.no('the address of a pointer or array')
                if RUN and self.tag_of(x): self.no(f'the address of {x[2]}, which says what is in a union')
                return f'(&{self.lv(x)})'
            if op in ('++', '--'):
                self.plainset(x)
                n = self.limit(x); r = f'({op}{self.lv(x)})'
                return f'({self.need(f"{self.lv(x)} < {n}" if op == "++" else f"{self.lv(x)} > 0", "post", e)}, {r})' if n else r
            if self.isptr(x) and op != '!': self.no('arithmetic on a pointer')
            return f'({op}{g(e[2])})'
        if k == 'post':
            self.plainset(self.strip(e[2])); n = self.limit(e[2])
            if n and not self.pure(e[2]): self.no('changes a limited number in a place with side effects')
            r = f'({self.lv(e[2])}{e[1]})'
            return f'({self.need(f"{self.lv(e[2])} < {n}" if e[1] == "++" else f"{self.lv(e[2])} > 0", "post", e)}, {r})' if n else r
        if k == 'bin':
            if self.isptr(e[2]) and e[1] in ('+', '-') and not self.isptr(e[3]):
                if e[1] == '-': self.no('goes backwards from a pointer')
                self.apart(e[2], e[3]); return f'(({g(e[2])}) + {self.ck(g(e[3]), self.length(e[2]), True, ("add", e))})'
            if RUN and (self.isfunc(e[2]) or self.isfunc(e[3])) and e[1] not in ('==', '!=', '&&', '||'): self.no('arithmetic on a function')
            if RUN and e[1] == '-' and self.isptr(e[2]) != self.isptr(e[3]) and self.isptr(e[3]): self.no('arithmetic on a pointer')
            if e[1] in ('/', '%', '<<', '>>') and not (RUN and e[1] in '/%' and (self.floats(e[2]) or self.floats(e[3]))) and not getattr(self, 'bare', False) and not self.constant(e[3], 1 << 64 if e[1] in '/%' else 31):
                if RUN and not self.pure(e[3]):
                    c = 'd_ != 0' if e[1] in '/%' else f'(unsigned long long)d_ < 8 * sizeof(+({self.plain(e[2]) if self.pure(e[2]) else "0"}))'
                    return f'({{ __auto_type d_ = {g(e[3])}; {self.need(c, "div", e)}; {g(e[2])} {e[1]} d_; }})'
                if not self.pure(e[3]): self.no('divides or shifts by something with side effects')
                return f'({g(e[2])} {e[1]} ({self.need(f"{g(e[3])} != 0" if e[1] in "/%" else f"(unsigned long long)({g(e[3])}) < 8 * sizeof(+({g(e[2])}))", "div", e)}, {g(e[3])}))'
            return f'({g(e[2])} {e[1]} {g(e[3])})'
        if k == 'if': return f'({g(e[1])} ? {g(e[2])} : {g(e[3])})'
        if k == 'comma': return f'({g(e[1])}, {g(e[2])})'
        if k == 'cast':
            t = self.real(e[1])
            if RUN and t.kind != 'void' and (t.kind == 'func' or self.isfunc(e[2])): self.no('a cast of a function')
            if t.kind == 'void': return f'((void)({g(e[2])}))'
            if t.kind == 'ptr':
                if not self.null(e[2]):
                    if not self.isptr(e[2]): self.no('a number becomes a pointer')
                    self.length_as(e[1], e[2])
                    if self.real(self.typ(e[2])).to.const and not t.to.const: self.no('takes const away')
            elif t.kind != 'int': self.no('a strange cast')
            return f'(({self.show(e[1])})({g(e[2])}))'
        if k == 'lit':
            if self.real(e[1]).kind == 'arr' and self.holds(e[1], 'raw'): self.no('an array of pointers made in an expression')
            if self.holds(e[1], 'raw') and not RUN and self.holds(e[1], 'ptr'): self.no('a struct with pointers may only be made where it is stored')
            if RUN and self.holds(e[1], 'raw'):
                if self.real(e[1]).kind not in ('struct', 'union'): self.no('{ } around one value')
                pre, v = self.lift(e[2]); c = T(self.real(e[1]).kind, None, e[1].text) if e[1].kind != 'named' else T('named', text=e[1].text)
                return f'({{ {pre} {self.show(c, "v_")} = {self.ginit(v)}; {self.fits(c, v)} v_; }})'
            return f'(({self.show(e[1])}){self.ginit(e[2])})'
        if k == 'set': return self.gset(e)
        if k == 'call':
            f = self.callee(e); args = e[2]; name = self.direct(e)
            if RUN and name in TH.WORDS: return self.thread(name, e)
            if name == '__take__':
                x = self.strip(args[0]); t = self.typ(x)
                if len(args) != 1 or x[0] not in ('mem', 'at') or not self.pure(x): self.no('TAKE needs a member or an element')
                if self.real(t).kind == 'ptr' and not {'owned', 'opt'} <= set(t.notes): self.no('TAKE needs an OWNED OPT pointer')
                if self.real(t).kind not in ('ptr', 'struct') or not self.holds(t, 'owned') or self.shrinks(t): self.no('TAKE needs something that owns memory')
                if self.real(t).const or self.real(self.typ(x[1])).const or self.real(self.typ(x[1])).kind == 'ptr' and self.real(self.typ(x[1])).to.const: self.no('changes something const')
                c = T('ptr', self.real(t).to) if self.real(t).kind == 'ptr' else T(self.real(t).kind, None, self.real(t).text)
                return f'({{ {self.show(c, "t_")} = {self.lv(x)}; {self.lv(x)} = ({self.show(c)}){{0}}; t_; }})'
            if len(args) != len(f.params): self.no('wrong number of arguments')
            if RUN and not all(map(self.pure, args)) and any(not self.pure(a) and self.real(self.typ(a)).kind != 'struct' for a in args):
                hs = [self.hoist(a) for a in args]; e = ('call', e[1], [h for _, h in hs]); hp = ' '.join(h for h, _ in hs if h)
                if hp: return f'({{ {hp} {g(e)}; }})'
            m = {n: a for (n, _), a in zip(f.params, args)}; pre, out = [], []
            for (_, t), a in zip(f.params, args): self.match(t, a)
            if RUN and self.known(e, 'free', 'realloc') and not self.null(args[0]) and self.isptr(args[0]) and self.real(self.real(self.typ(args[0])).to).text.startswith('system type'): self.no(f'{name}() of something that has its own way to end')
            for (n, t), a in zip(f.params, args):
                for note in ('below', 'with'):
                    if note in t.notes:
                        c = self.subst(t.notes[note], m)
                        if not self.pure(c) or not self.pure(a):
                            if note == 'with' or not self.pure(c): self.no(f'what {n} needs depends on something with side effects')
                        for b in args: self.apart(c, b)
                        if note == 'with': pre.append(self.need(g(c), 'with', (n, e)))
                if 'below' in t.notes:
                    out.append(self.ck(g(a), g(self.subst(t.notes['below'], m)), key=('below', (n, e)))); continue
                if 'in' in t.notes:                          # points into that array, so what is known of its elements holds
                    o, w = self.origin(a), self.strip(self.subst(t.notes['in'], m))
                    if not o or o[1] != w[2] or self.path(('mem', *o)) != self.path(w): self.no(f'{n} has to point into {w[2]}')
                if self.real(t).kind != 'ptr':
                    if self.holds(t, 'ptr') and not RUN: self.no('a struct with pointers as an argument')
                    if RUN and self.isptr(a): self.no('a pointer where something else belongs')
                    out.append(g(a)); continue
                if RUN and 'fixed' in t.notes and name in library():
                    if not self.null(a): self.no(f'{name}() needs NULL for {n} here')
                    out.append('0'); continue
                if 'text' in t.notes and 'count' not in t.notes and (self.strip(a)[0] == 'str' or not self.null(a) and self.static_text(a) and self.strip(a)[0] == 'str'): out.append(g(a)); continue
                if self.null(a):
                    if 'opt' not in t.notes: self.no(f'null for {n}, which has no OPT')
                    out.append(g(a)); continue
                if not self.isptr(a): self.no('a number where a pointer belongs')
                if not self.pure(a): self.no('a pointer argument with side effects')
                x = self.strip(a); how = 'yes'
                if x[0] == 'un' and x[1] == '&':          # &s.cap together with s.ptr, which it goes with
                    dep, base = self.is_count(x[2]), self.strip(self.strip(x[2]))
                    if dep and all(any(norm(b) == norm(('mem', base[1], d)) and 'owned' in q.notes for (_, q), b in zip(f.params, args)) for d in dep): how = 'with'
                if self.real(self.typ(a)).to.const and not self.real(t).to.const and 'owned' not in t.notes: self.no(f'const memory for {n}, which may be written')
                if any(f is self.KNOWN[z] for z in ('memset', 'memcpy', 'memmove')) and self.real(t).to.const is False and self.holds(self.real(self.typ(a)).to, 'raw' if RUN else 'ptr'): self.no('memset over pointers')
                if 'text' in t.notes:
                    if not self.size1(self.real(self.typ(a)).to): self.no('text that is not char')
                    if self.real(self.typ(a)).to.const and not self.real(t).to.const: self.no(f'const memory for {n}, which may be written')
                    p, long = g(a), self.length(a); self.checks += 1; k = self.checks; self.log[k] = (*self.where, self.fn['name'], 'needs', f'{p} has a zero at its end', '', self.key('str', (n, e)))      # its own number: p has checks too
                    q = f'STR_({p}, {long}, {k})'
                    if 'opt' in t.notes: q = f'({p} ? {q} : 0)'
                    out.append(q if self.real(t).to.const else f'({self.show(T("ptr", self.real(t).to))}){q}')
                    if name == 'snprintf': pre.append(self.need(f'(__UINTPTR_TYPE__)({p}) >= (__UINTPTR_TYPE__)({g(args[0])}) + ({g(args[1])}) || (__UINTPTR_TYPE__)({p}) + {long} <= (__UINTPTR_TYPE__)({g(args[0])})', 'over', (n, e)))
                    if 'count' not in t.notes: continue
                    out.pop()
                out.append(g(a, how))
                if f is self.KNOWN['free']: continue
                if 'owned' in t.notes and self.real(t).to.kind == 'void': continue
                if RUN and 'owned' in t.notes and not self.same(t, self.typ(a)): self.no('one kind of pointer becomes another')
                c = self.subst(t.notes['count'], m) if 'count' in t.notes else ('num', '1')
                if not self.pure(c): self.no(f'the length of {n} depends on an argument with side effects')
                for b in args: self.apart(('comma', a, c), b)
                have = self.length_as(t, a) if how != 'with' and (RUN or not (x[0] == 'un' and x[1] == '&' and self.strip(x[2])[0] != 'at')) else None
                if have: pre.append(self.need((f'!({g(a)}) || ' if 'opt' in t.notes else '') + f'{have} >= (size_t)({g(c)})', 'arg', (n, e)))
            fn = name; r = f'{fn}({", ".join(out)})'
            if fn is None: r = f'({{ __auto_type f_ = {g(e[1])}; {self.need("f_ != 0", "call", e)}; f_; }})({", ".join(out)})'
            if RUN and self.known(e, 'strcpy'): r = f'({{ char *d_ = {out[0]}; const char *q_ = {out[1]}; __builtin_memmove(d_, q_, __builtin_strlen(q_) + 1); d_; }})'
            if RUN and self.known(e, 'strcat'): r = f'({{ char *d_ = {out[0]}; const char *q_ = {out[1]}; __builtin_memmove(d_ + __builtin_strlen(d_), q_, __builtin_strlen(q_) + 1); d_; }})'
            if RUN and self.known(e, 'malloc'): r = f'calloc(1, {out[0]})'
            if RUN and self.known(e, 'realloc'):
                r = f'REALLOC_({out[0]}, {self.length_as(self.KNOWN["free"].params[0][1], args[0], None if self.null(args[0]) else self.length(args[0]))}, {out[1]})'
            if 'gives' in f.notes:
                c = self.subst(f.notes['gives'], {**m, 'it': ('id', 'v_')})
                if self.pure(c):
                    self.scope.append({'v_': f.to}); r = f'({{ {self.show(f.to, "v_")} = {r}; ASSUME_({g(c)}); v_; }})'; self.scope.pop()
            return '(' + ', '.join(pre + [r]) + ')'
        self.no(k)
    def floats(self, e):
        e = self.strip(e); k = e[0]
        if k == 'num': return not re.match(r'0[xX]', e[1]) and bool(re.search(r'[.eE]', e[1]))
        if k == 'bin': return e[1] in '+-*/' and (self.floats(e[2]) or self.floats(e[3]))
        if k == 'un': return e[1] in '+-' and self.floats(e[2])
        if k == 'if': return self.floats(e[2]) or self.floats(e[3])
        return k not in ('chr', 'sizeT', 'sizeE') and self.real(self.typ(e)).kind == 'int' and bool(re.search(r'\b(float|double)\b', self.real(self.typ(e)).text))
    def lift(self, v):
        """The pointers in { } that come from calls get a name first."""
        pre, out = [], []
        for ds, x in v:
            if x[0] == 'init': p, y = self.lift(x[1]); x = ('init', y)
            elif self.pure(x) or self.real(self.typ(x)).kind == 'struct': p = ''
            else: p, x = self.hoist(x)
            pre.append(p); out.append((ds, x))
        return ' '.join(filter(None, pre)), out
    def tag_of(self, x):
        """The union that this member says something about."""
        x = self.strip(x)
        if x[0] != 'mem' or self.union(x): return None
        for m, q in self.members(self.typ(x[1])).items():
            u = self.real(q)
            if u.kind == 'union' and any('when' in z.notes and x[2] in self.names_only(z.notes['when']) for z in self.structs.get(u.text, {}).values()): return m
    def tabled(self, name):
        """A global with pointers, all of them to things that are always there. Checked before main() starts."""
        if name not in self.tables:
            self.tables[name] = False; t = self.globals[name]; v = self.values.get(name); old = self.scope, self.where; self.scope = [{}]
            try:
                if v is None: v = ('init', [([], ('num', '0'))])
                self.lasting(t, v); self.tables[name] = True
                if v[0] == 'init' and v[1]:
                    q = self.fits(t, v[1], ('id', name))
                    if q.strip(): self.starts.append(q)
            finally: self.scope, self.where = old
        return self.tables[name]
    def lasting(self, t, v):
        t = self.real(t); q = t
        while q.kind == 'arr': q = self.real(q.to) if self.real(q.to).kind == 'arr' else q.to; 
        if t.kind == 'arr' and q.kind == 'ptr' and not q.notes and self.size1(q.to) and v[0] == 'init' and all(self.static_text(x) for _, _, _, x in list(self.leaves(t, v[1], ('id', 'v_')))): q.notes = {'text': 1}      # a table of "..."
        if v[0] != 'init':
            if t.kind != 'ptr': self.no('a struct with pointers as one value: write its members out, { {...} }, or put it in afterwards')      # nobody would look at what its pointers lead to
            if not ('text' in t.notes and self.static_text(v)):
                x = self.strip(v); b = self.strip(x[2]) if x[:2] == ('un', '&') else x
                while b[0] in ('at', 'mem') and self.real(self.typ(b[1])).kind != 'ptr': b = self.strip(b[1])
                if not (self.null(v) or x[0] == 'str' or b[0] == 'id' and b[1] in self.globals and (self.real(self.globals[b[1]]).kind != 'ptr')): self.no('a global that points to something that may end')
            return
        for _, q, _, x in list(self.leaves(t, v[1], ('id', 'v_'))):
            self.lasting(q, x)
    def constant(self, e, most):
        """A written number that is no 0, and not above most. What else is constant GCC sees by itself, and drops the check."""
        e = self.strip(e); v = self.fold(e) if e[0] == 'num' else None; return v is not None and 0 < v <= most
    def shrinks(self, t): t = self.real(t); return t.kind == 'struct' and any({'grows', 'stays'} & set(q.notes) or self.shrinks(q) for q in self.structs.get(t.text, {}).values())
    def thread(self, name, e):
        args = e[2]
        if name == TH.TIME: return 'par_time_()' if not args else self.no('time_ms() takes nothing')
        x = self.strip(args[0]) if args else self.no('wrong number of arguments')
        if name == '__parallel__':
            j = TH.Jobs(self, e); self.workers.setdefault(j.work, self.where); i = len(self.parallels) + 1
            at = ('at', ('id', 'pj_'), ('id', 'pi_')); ty = self.show(T('ptr', j.t)); old = self.scope, self.cache, self.loop; self.loop = None
            self.scope = [{'pj_': T('ptr', j.t), 'pi_': T('int', text='size_t')}]; self.cache = None; spans = []
            try:
                run = self.g(('call', ('id', j.work), [('un', '&', at)])); have = f'{self.show(T("ptr", j.t), "pj_")} = j_; __attribute__((unused)) size_t pj___n = pi_ + 1;'
                for p, t, how, deep in j.reaches():
                    v = self.g(p); n = 'sizeof(void *)' if how[-1] == '1' else f'({v} ? par_block_((void *)({v})) : 0)' if how == 'own' else f'({self.length(p)}) * sizeof({self.show(self.real(t).to)})'
                    spans.append(f'o_[{len(spans) + 1}] = (struct par_span_){{(char *)({v}), {n}, pi_, {int(how[:3] == "own" or how == "write")}}};')
            finally: self.scope, self.cache, self.loop = old
            self.parallels.append(f'static void par_run_{i}(void *j_) {{ size_t pi_ = 0; {have} {run}; }}\n'
                f'static void par_see_{i}(void *j_, size_t pi_, struct par_span_ *o_) {{ {have} o_[0] = (struct par_span_){{(char *)(pj_ + pi_), sizeof(*pj_), pi_, 1}}; {" ".join(spans)} }}\n')
            js, n = self.g(j.jobs), self.g(j.n)
            return f'({{ {ty} pp_; size_t pn_ = {n}; pp_ = {js}; {self.need(f"pn_ <= ({self.length(j.jobs)})", "arg", (0, e))}; {self.need(f"par_apart_((void *)pp_, pn_, {len(spans) + 1}, par_see_{i})", "par", e)}; par_go_(par_run_{i}, (void *)pp_, sizeof(*pp_), pn_); }})'
        if x[:2] != ('un', '&'): self.no(f'{name.strip("_")}() needs the address of something')
        x = self.strip(x[2])
        if name in TH.SLEEP:
            n = TH.WAIT.get(name, 1); y = self.strip(args[1]) if name in TH.WAIT and len(args) == n else None
            if len(args) != n or self.real(self.typ(x)).text != TH.CONDITION or y is not None and (y[:2] != ('un', '&') or not TH.islock(self, self.typ(y[2]))): self.no('wait_on() needs &s->c and &s->m, where c is a condition and m a mutex; wake_one() and wake_all() need &s->c')
            if not self.pure(x) or y and not self.pure(y): self.no(f'{name.strip("_")}() with side effects')
            if n == 3 and (self.real(self.typ(args[2])).kind != 'int' or self.floats(args[2])): self.no('wait_until() needs a whole number, as in time_ms() + 100')
            if n == 3: return f'par_wait_until_(&{self.lv(x)}, &{self.lv(self.strip(y[2]))}, {self.g(args[2])})'
            return f'par_wait_on_(&{self.lv(x)}, &{self.lv(self.strip(y[2]))})' if y else f'par_wake_(&{self.lv(x)}, {int(name == "__wake_all__")})'
        if name in ('__lock__', '__unlock__'):
            if not TH.islock(self, self.typ(x)): self.no('lock() and unlock() need &s->m, where m is a mutex')
            return f'par_{name.strip("_")}_(&{self.lv(x)})'
        if self.real(self.typ(x)).const: self.no('changes something const')
        if not TH.noted(self, self.typ(x), 'atomic'): self.no(f'{name}() needs the address of an _Atomic number')
        rest = args[1:]; want = 5 if name.endswith('compare_exchange_n') else 2
        if len(rest) != want or any(self.fold(a) is None for a in rest[2 if want == 5 else 1:]): self.no(f'{name}() with other arguments than expected')
        if want == 5:
            o = self.strip(rest[0]); o = self.strip(o[2]) if o[:2] == ('un', '&') else ('',)
            if o[0] != 'id' or self.real(self.typ(o)).kind != 'int' or self.real(self.typ(o)).const or not self.same(self.typ(o), self.typ(x)) or not any(o[1] in z for z in self.scope): self.no('the expected value has to be the address of a local number of the same type')
            if self.isptr(rest[1]): self.no('a pointer becomes a number')
            return f'{name}(&{self.lv(x)}, &{o[1]}, {self.g(rest[1])}, 0, 5, 5)'
        if self.isptr(rest[0]): self.no('a pointer becomes a number')
        return f'{name}(&{self.lv(x)}, {self.g(rest[0])}, 5)'
    def plainset(self, x):
        t = self.real(self.typ(x))
        if t.kind in ('ptr', 'arr'): self.no('steps a pointer')
        if t.kind == 'func': self.no('arithmetic on a function')
        if RUN and self.real(self.typ(x)).kind == 'int' and self.tag_of(x): self.no(f'{x[2]} says what is in {self.tag_of(x)}: they can only change together, in one assignment of the struct')
        if self.is_count(x): self.no(f'{x[2]} is the length of {self.is_count(x)[0]}: they can only change together, in one assignment of the struct')
    def ginit(self, v): return '{' + ', '.join(''.join('.' + d for d in ds) + (' = ' if ds else '') + (self.ginit(x[1]) if x[0] == 'init' else self.g(x)) for ds, x in v) + '}'
    def gset(self, e, w=None):
        _, op, a, b = e; x = self.strip(a); t = self.real(self.typ(x))
        if RUN:
            self.match(t, b)
            if t.const and t.kind in ('ptr', 'struct', 'func', 'arr') and (x[0] != 'id' or t.kind != 'ptr') or x[0] == 'mem' and t.kind == 'ptr' and self.real(self.typ(x[1])).const: self.no('changes something const')
            if t.kind == 'func':
                if op != '=': self.no('arithmetic on a function')
                return f'({self.lv(a)} = {self.g(b)})'
            if t.kind == 'struct' and self.holds(t, 'raw') and not self.shrinks(t):
                if op != '=': self.no('arithmetic on a struct')
                return f'({{ {self.show(T(t.kind, t.to, t.text), "w_")} = {self.g(b)}; {self.lv(a)} = w_; }})'
        if t.kind == 'ptr':
            if x[0] == 'mem': return self.regrow(x, b, op)
            if x[0] == 'id' and not any(x[1] in z for z in self.scope): self.no('a pointer in a global')
            if x[0] != 'id': self.no('a pointer in memory can only change together with its length, in one assignment of the struct')
            if op != '=': self.no('steps a pointer')
            return f'({{ {self.store(x[1], t, b)} {x[1]}; }})'
        if t.kind == 'arr': self.no('assigns an array')
        if t.kind in ('struct', 'union') and self.shrinks(t): self.no('overwrites a number that may only grow (GROWS)')
        if t.kind in ('struct', 'union') and self.holds(t, 'ptr'):
            y = self.strip(b)
            if y[0] == 'lit': return f'({{ {self.show(e2 := y[1])} v_ = {self.ginit(y[2])}; {self.fits(y[1], y[2])} {self.g(a)} = v_; }})'
            if y[0] not in ('at', 'mem', 'id'): self.no('a struct with pointers from an expression')
            self.no('copies a struct with pointers')
        self.plainset(x); n = self.limit(x)
        if self.isptr(b): self.no('a pointer becomes a number')
        y = x
        while y[0] == 'mem': y = self.strip(y[1])
        if y[0] == 'at': self.apart(y[1], b); self.apart(y[2], b)
        if n and op != '=':
            if not self.pure(x): self.no('changes a limited number in a place with side effects')
            b = ('bin', op[:-1], x, b)
        if n: return f'({self.lv(a)} = ({{ {self.show(T(t.kind, t.to, t.text), "w_")} = {self.g(b)}; {self.need(f"w_ <= {n}", "setmax", e)}; w_; }}))'
        return f'({self.lv(a)} {op} {self.g(b)})'
    def regrow(self, x, b, op):
        """s->p = f(arena, .., &s->cap, ..): the pointer, and its length with it. What has to be true of them after that is asked by the prover alone ('regrow')."""
        q = self.members(self.typ(x[1]))[x[2]]
        if RUN and op == '=' and 'text' in q.notes and 'owned' in q.notes:
            if 'count' in q.notes or not self.pure(x): self.no('OWNED TEXT with a COUNT, or in a place with side effects')
            t = self.real(q); return f'({{ {self.show(T("ptr", t.to), "t_")} = 0; size_t t___n = 0; {self.store("t_", t, b)} (void)({self.zeroed(q, "t_", b, "t___n", x)}); {self.lv(x)} = t_; }})'
        if RUN and op == '=' and 'text' in q.notes:
            if 'count' in q.notes or not self.static_text(b): self.no(f'{x[2]} is TEXT, so it may only point to "..." written in the program')
            if self.null(b) and 'opt' not in q.notes: self.no(f'null for {x[2]}, which has no OPT')
            return f'({self.lv(x)} = {self.g(b)})'
        if RUN and op == '=' and not {'count', 'from', 'each', 'stays'} & set(q.notes) and not self.is_count(x):
            if not self.pure(x): self.no('changes a pointer in a place with side effects')
            t = self.real(q); return f'({{ {self.show(T("ptr", t.to), "t_")} = 0; size_t t___n = 0; {self.store("t_", t, b)} {self.need(("!t_ || " if "opt" in q.notes else "") + "t___n >= 1", "fit", x)}; {self.lv(x)} = t_; }})'
        self.hard.add(self.fn['name'])
        old = 'a pointer in memory can only change together with its length, in one assignment of the struct'
        q = self.members(self.typ(x[1]))[x[2]]; y = self.strip(b); n = self.strip(q.notes.get('count', ('num', '1')))
        if op != '=' or y[0] != 'call' or 'from' not in q.notes or n[0] != 'id' or self.union(x) or {'each', 'opt', 'owned'} & set(q.notes): self.no(old)
        self.regrown.add(self.strip(y[1])[1]); f = self.callee(y); m = {k: a for (k, _), a in zip(f.params, y[2])}; cap = ('mem', x[1], n[1])
        if 'from' not in f.notes or 'opt' in f.notes or not self.pure(x): self.no(old)
        if self.strip(q.notes['from']) != ('id', 'any') and norm(self.subst(f.notes['from'], m)) != norm(self.subst(q.notes['from'], self.sib(x))): self.no('memory from another arena than FROM says')
        if self.is_count(cap) != [x[2]] or sum(norm(a) == norm(('un', '&', cap)) for a in y[2]) != 1: self.no(old)
        if self.holds(self.real(q).to, 'ptr'): self.no('memory that is not cleared becomes something with pointers in it')
        self.regrows = norm(cap)
        try: c = self.g(y)
        finally: self.regrows = None
        return f'({{ void *q_ = {c}; {self.lv(x)} = q_; }})'
    def leaves(self, t, v, at, tags=None):
        """(place, member type, struct place, value) of every pointer in an initializer, and of every struct with pointers."""
        if v and v[0] == ([], ('num', '0')) and (len(v) == 1 or not RUN): v = v[1:]
        r = self.real(t); i = 0
        if r.kind == 'arr':
            if not RUN: self.no('an array of pointers')
            for i, (ds, x) in enumerate(v):
                if ds: self.no('a name in an array')
                yield from self.leaf(r.to, ('at', at, ('num', str(i))), at, x, tags)
            return
        if r.kind == 'union' and self.structs.get(r.text) and len(v) > 1: self.no('two members of a union')
        m = self.members(t); order = list(m)
        for ds, x in v:
            if ds: i = order.index(ds[0]) if ds[0] in m else self.no(f'no member {ds[0]}')
            if len(ds) > 1: self.no('.a.b = in an initializer')
            if i >= len(order): self.no('too many values')
            q, p = m[order[i]], ('mem', at, order[i])
            if r.kind == 'union' and tags is not None: tags.append(p)
            yield from self.leaf(q, p, at, x, tags)
            i += 1
    def leaf(self, q, p, at, x, tags):
        k = self.real(q).kind
        if x[0] == 'init':
            if k == 'ptr' or k == 'int' or k == 'func': self.no('{ } around one value')
            if not RUN or self.holds(q, 'raw'): yield from self.leaves(q, x[1], p, tags)
        elif k == 'func': self.match(q, x)
        elif k == 'ptr': yield p, q, at, x
        elif self.holds(q, 'raw'):
            if not RUN or k != 'struct' or self.real(self.typ(x)).kind != 'struct': self.no('a struct with pointers from an expression')
            if not self.same(q, self.typ(x)): self.no('another kind of struct')
            yield p, q, at, x
        elif RUN: self.match(q, x)
    def fits(self, t, v, at=None):
        self.scope.append({'v_': t}); out = []; tags = []; at0 = at or ('id', 'v_')
        for p, q, at, x in list(self.leaves(t, v, at0, tags)):
            if self.real(q).kind == 'struct': continue
            if self.null(x):
                if 'opt' in q.notes or 'text' in q.notes and RUN: continue
            elif not self.pure(x): self.no('a pointer from an expression with side effects')
            if RUN and 'text' in q.notes and 'owned' in q.notes:
                if 'count' in q.notes: self.no('OWNED TEXT with a COUNT')
                out.append(f'(void)({self.zeroed(q, self.plain(p), x, self.length_as(q, x), p)});'); continue
            if RUN and 'text' in q.notes:
                if not self.static_text(x): self.no(f'{p[2]} is TEXT, so it may only point to "..." written in the program' if p[0] == 'mem' else 'only "..." written in the program')
                continue
            c = self.g(self.subst(q.notes['count'], self.sib(p) if RUN and p[0] == 'mem' else {m: ('mem', at, m) for m in self.members(self.typ(at))})) if 'count' in q.notes else '1'
            out.append(self.need((f'!{self.plain(p)} || ' if 'opt' in q.notes else '') + f'{self.length_as(q, x)} >= (size_t)({c})', 'fit', p) + ';')
        for p in tags: out.append(self.need(self.g(self.subst(self.typ(p).notes['when'], self.sib(p))), 'when', p) + ';')
        if self.real(t).kind == 'struct':
            for p in self.limits(t, at0): out.append(self.need(f'{self.lv(p)} <= {self.limit(p)}', 'fitmax', p) + ';')
        self.scope.pop(); return ' '.join(out)

    def s(self, st):
        k, w = st[0], st[1]; self.where = w
        try: r = self.s1(k, w, st); self.where = w; return r
        except Refuse as e: raise Refuse(str(e) if getattr(e, 'fixed', None) else self.fix(e, w))
    def fix(self, e, w):
        m = str(e); return m if m.startswith('@') else f'@{w[0]}:{w[1]}: ' + m.split(': ', 1)[-1]
    def block(self, st): return self.s(st) if st[0] == 'block' else '{ ' + self.s(st) + ' }'
    def s1(self, k, w, st):
        g = self.g
        if k == 'block':
            self.scope.append({}); r = '{\n' + '\n'.join(self.s(x) for x in st[2]) + '\n}'; self.scope.pop(); return r
        if k == 'empty': return st[2] if len(st) > 2 else ';'
        if k == 'expr': return g(st[2]) + ';'
        if k == 'if': return f'if ({g(st[2])}) {self.block(st[3])}' + (f' else {self.block(st[4])}' if st[4] else '')
        if k == 'while': return f'while ({g(st[2])}) {self.block(st[3])}'
        if k == 'do': return f'do {self.block(st[3])} while ({g(st[2])});'
        if k == 'switch': return f'switch ({g(st[2])}) {self.block(st[3])}'
        if k == 'for':
            self.scope.append({}); r = '{ ' + self.s(st[2]); head = lambda: f' for (; {g(st[3]) if st[3] else ""}; {g(st[4]) if st[4] else ""}) '; two = self.twice(st)
            if two: r += f' {two[0]} {{{head()}{two[1]} }} else {{'
            r += head() + self.block(st[5]) + (' } }' if two else ' }'); self.scope.pop(); return r
        if k == 'case': return f'case {g(st[2])}: ;' if st[2] else 'default: ;'
        if k in ('break', 'continue'): return k + ';'
        if k == 'goto': return f'goto {st[2]};'
        if k == 'label': return f'{st[2]}: ;'
        if k == 'return':
            r = self.fn['t'].to
            if st[2] is None: return 'return;' if not RUN or self.real(r).kind == 'void' else self.no('return without a value')
            if self.real(r).kind == 'ptr':
                n = self.fn['t'].notes
                if 'owned' not in n and 'from' not in n: self.no('returns a pointer without OWNED')
                x = self.strip(st[2])
                if RUN and (not self.pure(x) or 'text' in n) and not self.null(x):
                    self.temps += 1; h = f'h{self.temps}_'; c = T('ptr', self.real(r).to); pre = self.store(h, c, x); self.scope[-1][h] = c; self.tempcall[h] = x; v = ('id', h); self.set_ids.discard(h)
                    if 'gives' in n: self.no('GIVES about a pointer: put it in a variable first')
                    o = f'!{h} || ' if 'opt' in n else ''
                    if 'text' in n:
                        if not self.size1(c.to): self.no('text that is not char')
                        q = self.need(f'{o}({h} && __builtin_memchr({h}, 0, {h}__n))', 'str', x)
                    else: q = self.need(f'{o}{h}__n >= ' + (f"(size_t)({g(n['count'])})" if 'count' in n else '1'), 'retlen', x)
                    return f'{{ {self.show(c, h)} = 0; size_t {h}__n = 0; {pre} {q}; return {h}; }}'
                if 'count' in n and self.names_only(n['count']) & self.set_ids: self.no('the length of the result depends on something that changes')
                if self.null(st[2]) and 'gives' in n:
                    self.checks += 1; self.log[self.checks] = (*self.where, self.fn['name'], 'needs', 'null keeps the promise in GIVES', '', self.key('gives', st[2])); self.ours.add(self.checks); self.hard.add(self.fn['name'])
                if self.null(st[2]): return 'return 0;' if 'opt' in n else self.no('returns null without OPT')
                if 'gives' in n:                       # asked of the prover only: GCC has no part in it
                    self.checks += 1; self.log[self.checks] = (*self.where, self.fn['name'], 'needs', 'what it returns keeps the promise in GIVES', '', self.key('gives', st[2])); self.ours.add(self.checks); self.hard.add(self.fn['name'])
                c = self.length_as(r, st[2]); return f'{{ {self.need(("!" + g(st[2]) + " || " if "opt" in n else "") + c + (f" >= (size_t)({g(n['count'])})" if 'count' in n else " >= 1"), "retlen", st[2])}; return {g(st[2])}; }}'
            if self.isptr(st[2]): self.no('returns a pointer as a number')
            self.match(r, st[2])
            if 'gives' in self.fn['t'].notes:
                self.scope.append({'v_': r}); c = g(self.subst(self.fn['t'].notes['gives'], {'it': ('id', 'v_')})); self.scope.pop()
                return f'{{ {self.show(r, "v_")} = {g(st[2])}; {self.need(c, "gives", st[2])}; return v_; }}'
            return f'return {g(st[2])};'
        if k == 'decl':
            out = []
            for name, t, init in st[2]:
                r = self.real(t); fixed = 'static' in t.notes
                if RUN and r.kind == 'arr':
                    z = r
                    while z.kind == 'arr':
                        if z.n and self.fold(z.n) is None and not self.whole_number(z.n): self.no('an array whose size is not constant')
                        z = self.real(z.to)
                if RUN and (fixed or r.kind == 'arr') and self.holds(r, 'ptr') and (fixed or init and init != ('init', [([], ('num', '0'))])):
                    if r.kind == 'ptr': self.no('a static pointer')
                    self.lasting(t, init or ('init', []))
                    if any(name in z for z in self.scope): self.no(f'{name} hides another variable')
                    if name.endswith('_') or '__' in name: self.no('a name that the tool uses itself')
                    self.scope[-1][name] = t; out.append(('static ' if fixed else '') + self.show(t, name) + (' = ' + self.ginit(init[1]) if init else '') + ';')
                    if init: q = self.fits(t, init[1], ('id', name)); out.append(q)
                    continue
                if name.endswith('_') or '__' in name: self.no('a name that the tool uses itself')
                if RUN and any(name in z for z in self.scope): self.no(f'{name} hides another variable')
                if r.kind == 'ptr' and fixed: self.no('a static pointer')
                if r.kind == 'ptr':
                    bare = T('ptr', t.to if t.kind == 'ptr' else r.to)
                    q = f'{self.show(bare, name)} = 0; __attribute__((unused)) size_t {name}__n = 0;'
                    self.scope[-1][name] = bare
                    if init: q += ' ' + self.store(name, bare, init)
                    o = self.origin(init) if init and name in self.once else None
                    if o:
                        self.orig[name] = o
                        if self.real(r.to).kind == 'struct' and self.strip(init)[0] == 'un': q += self.whole(name, r.to)
                elif r.kind == 'struct' and self.holds(r, 'ptr'):
                    if RUN:
                        c = T(r.kind, r.to, r.text); q = f'{self.show(c, name)} = {{0}};'; self.scope[-1][name] = t if t.const else c
                        if init == ('init', [([], ('num', '0'))]): init = None
                        if init: q += f' {name} = {self.g(("lit", c, init[1]) if init[0] == "init" else init)};'
                        if init and init[0] != 'init' and not self.same(c, self.typ(init)): self.no('another kind of struct')
                        out.append(q); continue
                    y = self.strip(init) if init else self.no('a struct with pointers that is not set')
                    if y[0] == 'at' or (y[0] == 'un' and y[1] == '*'): q = f'{self.show(t, name)} = {g(y)};'
                    else: self.no('a local struct with pointers, other than as a copy')
                    self.scope[-1][name] = t
                else:
                    if self.holds(r, 'ptr') and not RUN: self.no('an array of pointers')
                    if init and init[0] != 'init': self.match(r, init)
                    elif init and self.holds(r, 'raw'): list(self.leaves(t, init[1], ('id', name)))
                    if init and init[0] != 'init' and self.isptr(init) and not (RUN and r.kind == 'arr' and self.size1(r.to) and self.strip(init)[0] == 'str'): self.no('a pointer becomes a number')
                    q = ('static ' if fixed else '') + self.show(t, name) + (' = ' + (self.ginit(init[1]) if init[0] == 'init' else g(init)) if init else '') + ';'
                    self.scope[-1][name] = t
                out.append(q)
            return ' '.join(out)
        self.no(k)

    def whole_number(self, e):
        e = self.strip(e); return e[0] in ('num', 'chr', 'sizeT', 'sizeE') or e[0] == 'id' and e[1] in self.enum or e[0] in ('bin', 'un', 'cast') and all(map(self.whole_number, self.kids(e)))
    def whole(self, name, t):
        self.copy[name] = 1; c = T(t.kind, t.to, t.text, True); self.scope[-1][name + '__v'] = c
        return f' __attribute__((unused)) {self.show(c, name + "__v")} = ({name})[{self.ck("0", name + "__n", key=("whole", name))}]; ' + self.says(self.orig[name], ('id', name + '__v'))
    def main_args(self, f):
        if RUN and f['name'] == 'main' and len(f['t'].params) == 2 and self.real(f['t'].params[1][1]).kind == 'ptr' and f['t'].params[0][0] not in self.set_ids: f['t'].params[1][1].notes = {'count': ('id', f['t'].params[0][0])}
    def function(self, name):
        self.begin(name)
        f = self.fn = self.fns[name]; self.i = f['brace']; self.scope = [{}]; self.where = (f['file'], f['tok'].line)
        try: body = self.ast(name)
        except Refuse as e: raise Refuse('@' + str(e))
        self.main_args(f)
        head, first, later = self.text[f['start']:self.t[f['brace']].at], [], []
        for n, t in f['t'].params:
            r = self.real(t)
            if r.kind != 'ptr' and self.holds(r, 'ptr') and not RUN: raise Refuse(f"@{f['file']}:{f['tok'].line}: {n} is a struct with pointers")
            if RUN and (n.endswith('_') or '__' in n): raise Refuse(f"@{f['file']}:{f['tok'].line}: {n}: a name that the tool uses itself")
            self.scope[0][n] = t
        for n, t in f['t'].params:
            if self.real(t).kind != 'ptr': continue
            u = '__attribute__((unused)) size_t '
            if 'text' in t.notes and 'count' not in t.notes: first.append(f'{u}{n}__n = {n} ? __builtin_strlen({n}) + 1 : 0;')
            elif 'count' in t.notes: later.append(f'{u}{n}__n = {f"!{n} ? 0 : " if "opt" in t.notes else ""}(size_t)({self.g(t.notes["count"])});')
            else: first.append(f'{u}{n}__n = {n} ? 1 : 0;' if 'opt' in t.notes else f'{u}{n}__n = 1;')
        facts = []
        for n, t in f['t'].params:
            if 'in' in t.notes and n not in self.set_ids:
                w = self.strip(t.notes['in']); self.orig[n] = (w[1], w[2])
                if not self.origin(w): raise Refuse(f"@{f['file']}:{f['tok'].line}: nothing is known of what {n} points into")
                facts.append(self.whole(n, self.real(t).to))
            for note, c in t.notes.items():
                if note in ('below', 'with'): facts.append(f'ASSUME_({self.g(("bin", "<", ("id", n), c) if note == "below" else c)});')
        code = self.s(body)
        if f['stops']:                                     # callers count on it
            if any(x[0] == 'return' for x in self.walk(body)): self.no('returns from a _Noreturn function')
            code += f'\n{self.need("0")};'
        for (p, ms), t in list(self.cache.items()):
            o = self.real(self.scope[0][p]).to; fs = self.facts.get(self.real(o).text, {})
            if len(ms) == 1 and ms[0] in fs and self.real(t).kind == 'int': facts.append(self.says((('at', ('id', p), ('num', '0')), ms[0]), ('mem', ('at', ('id', p), ('num', '0')), ms[0])))
        first += [f'__attribute__((unused)) {self.show(T(self.real(t).kind, self.real(t).to, t.text, True) if self.real(t).kind == "ptr" else T(t.kind, t.to, t.text, True), "___".join((p, *ms)))} = {p}->{".".join(ms)};' for (p, ms), t in self.cache.items()]
        later += facts; self.cache = None
        self.scope = [dict(f['t'].params)]; Owners(self, f).run(body)
        if RUN: f['ast'] = body; k = TH.Locks(self, f); k.run(); self.race[name] = k.race and f'{k.race}'; self.calls[name] = k.calls
        first_ = ''.join(self.parallels[self.sent:]); self.sent = len(self.parallels); head = first_ + head
        return head + '{ ' + ' '.join(first + later) + '\n' + code + '\n}\n'

class Owners:
    """Who may still use what. A state: places that are gone, with why; what each local points into; which locals own."""
    def __init__(s, u, f): s.u, s.f, s.own, s.types, s.ends = u, f, set(), {}, []
    def run(s, body):
        s.vis, s.brk, s.cont, s.jumps, s.entry = [], [], [], {}, None; s.w = body[1]; seen = set()
        for x in s.u.walk(body):
            if x[0] == 'label': seen.add(x[2])
            if x[0] == 'goto' and x[2] in seen: s.w = x[1]; s.no('a goto backwards')
        for n, t in s.f['t'].params:
            s.types[n] = t
            if 'owned' in t.notes: s.own.add(n)
        s.lend = {n for n, t in s.f['t'].params if s.u.real(t).kind == 'ptr' and 'owned' not in t.notes and not s.u.real(t).to.const and n not in s.u.set_ids and 'count' not in t.notes}
        s.firm = {n for n, t in s.f['t'].params if s.u.real(t).kind == 'ptr' and 'owned' not in t.notes and n not in s.u.set_ids}
        s.into = {n: s.names(t.notes['into']) for n, t in s.f['t'].params if 'into' in t.notes}; s.static = set()
        z = s.stmt(body, ({}, {n: frozenset(['~' + n] if RUN and ('owned' in t.notes or s.u.real(t).kind == 'struct') else ['^' + n, '~' + n] if RUN else ['^' + n]) for n, t in s.f['t'].params if s.u.real(t).kind == 'ptr' and ('owned' not in t.notes or RUN and s.u.holds(s.u.real(t).to, 'lent')) or s.u.real(t).kind == 'struct' and s.u.holds(t, 'lent')}))
        if z:
            s.back(z)
            if RUN and s.u.real(s.f['t'].to).kind != 'void' and s.f['name'] != 'main' and not s.f['stops'] and s.u.holds(s.f['t'].to, 'raw'): s.no('the function can end without return')
    def names(s, e): return {y[1] for y in s.u.walk(('expr', 0, e)) if y[0] == 'id'}
    def copy(s, st): return dict(st[0]), dict(st[1])
    def base(s, r): return r.lstrip('^~')
    def lent(s, v): return v in s.lend
    def whole(s, e, st):
        """Nothing may be missing from what is handed on."""
        p = s.place(s.u.strip(e)[2] if s.u.strip(e)[:2] == ('un', '&') else e)
        for q in st[0]:
            for b in ([p] if p else [s.base(x) for x in sorted(s.roots(e, st))]):
                if q.startswith(b + '->') or q.startswith(b + '.'): s.no(f'{b} is handed on, but {st[0][q]}')
    def back(s, st):
        for q in st[0]:
            if q.split('->')[0] in s.lend and '->' in q: s.no(f'{st[0][q]} and not put back')
    def leave(s, at, n, *live):
        """The end of a block: what points into its variables is dead, also where a break or goto left it."""
        gone = [v for v in s.vis[at:] if v not in s.static]; del s.vis[at:]
        for st in [*live, *s.brk[n[0]:], *s.cont[n[1]:], *(q for q, _ in sum(s.jumps.values(), []))]:
            if st:
                for v in gone:
                    if s.u.real(s.types[v]).kind != 'ptr': s.kill(st, v, f'what it points into, {v}, ended with its block')
    def marks(s): return len(s.vis), (len(s.brk), len(s.cont))
    def arrive(s, st, froms):
        """Joins jumps to here. What was declared on the way was never set there."""
        for q, vis in froms:
            q = s.copy(q)
            for v in s.vis:
                if v not in vis: q[0][v] = 'a jump can skip its declaration'
            st = s.join(st, q)
        return st
    def no(s, why): raise Refuse(f'@{s.w[0]}:{s.w[1]}: {why}')
    def join(s, *v):
        v = [x for x in v if x]
        if not v: return None
        g, b = {}, {}
        for a, c in v:
            g.update(a)
            for k, r in c.items(): b[k] = b.get(k, frozenset()) | r
        return g, b
    def place(s, e):
        e = s.u.strip(e)
        if e[0] == 'id': return e[1]
        if e[0] == 'un' and e[1] == '*': b = s.place(e[2]); return b and f'{b}->'
        if e[0] == 'mem': b = s.place(e[1]); return b and f'{b}.{e[2]}'
        if e[0] == 'at' and s.u.strip(e[2]) == ('num', '0'): b = s.place(e[1]); return b and f'{b}->'
    def text(s, p): return p.replace('->.', '->')
    def isown(s, v): return v in s.own
    # '@' stands for all memory that globals and statics own: whoever may change one of them may change all
    def glob(s, v): return v in s.static or v not in s.types
    def shared(s, v):
        t = s.types.get(v) or s.u.globals.get(v) or next((z[v] for z in reversed(s.u.scope) if v in z), None); return frozenset(['@']) if RUN and t and s.u.holds(t, 'mine') else frozenset()
    def touches(s, e):
        n = s.u.direct(e)
        if n == '__take__' or (n in library() or n in FORMAT or n in s.u.KNOWN) and not (s.u.fns.get(n, {}).get('body') and not s.u.t[s.u.fns[n]['brace']].sys): return False
        if n is None or n not in s.u.fns: s.u.loose.add(s.f['name']); return bool(s.u.touch)      # through a pointer: any of them
        return n in s.u.touch
    def zero(s, e): return any(y == ('num', '0') for y in s.u.walk(('expr', 0, e)))
    def var(s, v): return v in s.types and (v in s.own or s.u.real(s.types[v]).kind in ('struct', 'arr', 'union', 'int', 'func'))
    def owner(s, v):
        """Whether pointers inside it may point to memory that it owns itself."""
        t = s.u.real(s.types[v]); return s.u.holds(t.to if t.kind == 'ptr' else t, 'owned') if RUN else True
    # '!s->.m' stands for what is GUARDED by s->m, and all that it owns: whatever points there is dead once that is unlocked
    def gate(s, e):
        u = s.u
        if not (RUN and u.threaded): return None
        if e[0] == 'id': t, b = s.glob(e[1]) and not any(e[1] in z for z in u.scope) and u.globals.get(e[1]), ''
        elif e[0] == 'mem': t, b = u.members(u.typ(e[1])).get(e[2]) or u.no(f'no member {e[2]}'), None
        else: return None
        g = t and next((q.notes['guarded'] for q in TH.over(u, t) if 'guarded' in q.notes), None)
        if not g: return None
        if b is None: b = s.place(e[1]) or s.no(f'{e[2]} is GUARDED: use it through a pointer variable that stays the same, as in  struct shared *s = j->s;'); b += '.'
        return frozenset([f'!{b}{u.strip(g)[1]}'])
    def roots(s, e, st):
        """What has to stay for the pointer e, or for the place e, to be valid."""
        e = s.u.strip(e); k = e[0]
        if s.gate(e): return s.gate(e)
        if s.u.null(e): return frozenset(['0'])
        if k == 'id':
            v = e[1]
            if s.glob(v): return s.shared(v)
            return frozenset([v]) | (st[1].get(v, frozenset()) if RUN else frozenset()) - {'0'} if s.var(v) else st[1].get(v, frozenset())
        if k == 'call' and 'from' in s.u.callee(e).notes:
            f = s.u.callee(e); q = frozenset(['@']) if RUN and s.touches(e) else frozenset(); m = {n: x for (n, _), x in zip(f.params, e[2])}
            if s.u.strip(f.notes['from'])[0] == 'mem' and s.apart(s.u.strip(s.u.subst(f.notes['from'], m))): return s.roots(s.u.strip(s.u.subst(f.notes['from'], m)), st)
            for n in sorted(s.names(f.notes['from'])):
                if n in m: q |= (s.held(m[n], st) if s.u.real(dict(f.params)[n]).kind == 'struct' else s.roots(m[n], st)) - {'0'}
            return q
        if k == 'call' and s.u.known(e, '__take__'): return s.held(e[2][0], st)
        if RUN and k == 'call' and 'owned' in s.u.callee(e).notes and s.u.real(s.u.callee(e).to).kind == 'ptr' and s.u.holds(s.u.real(s.u.callee(e).to).to, 'lent'):      # it may be what went in, with what that borrows
            return frozenset().union(*[s.inside(a, st) for (_, t), a in zip(s.u.callee(e).params, e[2]) if s.u.holds(t, 'owned') and s.u.real(t).kind in ('ptr', 'struct') and ('owned' in t.notes or s.u.real(t).kind == 'struct')] or [frozenset()]) - {'0'}
        if k in ('call', 'num', 'chr', 'str', 'sizeT', 'sizeE'): return frozenset()
        if k == 'at': return s.roots(e[1], st)
        if s.apart(e): return s.roots(e[1], st) | {'^' + s.place(e)}
        if k == 'if': return s.roots(e[2], st) | s.roots(e[3], st)
        if k == 'set': return s.roots(e[2], st) | s.roots(e[3], st)
        if k == 'comma': return s.roots(e[2], st)
        if RUN and k == 'mem' and s.u.real(s.u.typ(e)).kind == 'ptr' and 'owned' not in s.u.typ(e).notes: return s.held(e, st)
        if RUN and k in ('mem', 'cast', 'un', 'post'): return s.roots(e[1] if k == 'mem' else e[2], st)
        return frozenset().union(*[s.roots(q, st) for q in s.u.kids(e) if s.u.kids(e)] or [frozenset()]) if k != 'bin' else s.roots(e[2], st)
    # '^p' stands for the memory that the parameter p points into, '~p' for all that the pointers in there lead to
    def led(s, q, st):
        """What the pointers in this memory lead to. Never back into it: nothing may point into itself."""
        return frozenset().union(*[st[1].get(x, frozenset()) if x in s.types else ['~' + x[1:]] if x[0] == '^' and '->' not in x and '.' not in x else [x] for x in q] or [()]) - {'0'}
    def held(s, e, st):
        """What the pointers inside the value e need. Not the place it is read from, unless they can point into that."""
        e = s.u.strip(e)
        if s.gate(e): return s.gate(e)
        if e[0] == 'if': return s.held(e[2], st) | s.held(e[3], st)
        if e[0] in ('call', 'comma', 'set'): return s.roots(e, st) if e[0] == 'call' else s.held(e[2] if e[0] == 'comma' else e[3], st)
        if e[0] in ('lit', 'init'): return frozenset()
        if RUN:
            if e[0] in ('cast', 'post', 'bin') or e[0] == 'un' and e[1] not in '*&': return s.held(e[2], st)
            if e[:2] == ('un', '&') or e[0] == 'id' and s.u.real(s.u.typ(e)).kind == 'ptr' or e[0] not in ('id', 'mem', 'at', 'un') or s.apart(e): return s.roots(e, st)
            return s.led(s.roots(e[1] if e[0] in ('mem', 'at') else e[2] if e[0] == 'un' else e, st), st)
        q = s.roots(e[1] if e[0] == 'mem' else e[2] if e[0] in ('un', 'cast', 'post', 'bin') else e, st); b = e
        while b[0] in ('mem', 'at', 'un', 'par', 'cast'): b = s.u.strip(b[1] if b[0] in ('mem', 'at', 'par') else b[2])
        return q - {b[1]} if b[0] == 'id' and s.var(b[1]) and not s.owner(b[1]) else q
    def inside(s, e, st):
        """What the borrowed pointers in the memory that e owns need."""
        e = s.u.strip(e)
        while e[0] == 'cast': e = s.u.strip(e[2])
        if e[0] == 'if': return s.inside(e[2], st) | s.inside(e[3], st)
        if s.u.known(e, '__take__'):                            # what is GUARDED holds nothing borrowed
            z = s.u.strip(e[2][0])
            while z[0] in ('mem', 'at'):
                if s.gate(z): return frozenset()
                z = s.u.strip(z[1])
            if s.gate(z): return frozenset()
        if RUN and e[0] in ('mem', 'at') and not s.gate(e): return s.led(s.roots(e, st), st)
        return s.roots(e, st) - {e[1] if e[0] == 'id' else '', '0'}
    def spot(s, e, st):
        """The things that are changed by writing to the place e."""
        e = s.u.strip(e); k = e[0]
        if s.gate(e): return s.gate(e)
        if k == 'id': return s.shared(e[1]) if s.glob(e[1]) else frozenset([e[1]]) if s.var(e[1]) else frozenset(['^' + e[1]]) if RUN and e[1] in s.firm else st[1].get(e[1], frozenset())
        if k in ('mem', 'at'):
            t = s.u.typ(e[1])
            if s.u.real(t).kind == 'ptr' and s.u.strip(e[1])[0] == 'mem' and 'owned' not in t.notes: return s.held(e[1], st)
            return s.spot(e[1], st)
        if k in ('un', 'cast'): return s.spot(e[2], st)
        return s.roots(e, st)
    def grow(s, st, spots, more):
        """Pointers to more are now stored in these places: whoever sees them has to know."""
        more = more - {'0'}; spots = spots - {'0'}
        if not more: return
        if not spots: s.no('something borrowed is stored where nobody can follow it')
        if '@' in spots: s.no('something borrowed is stored in a global')
        if any(x[0] == '!' for x in spots): s.no('something borrowed is stored in what is GUARDED')
        for x in sorted(spots):
            if RUN and x[0] == '~': s.no(f'something borrowed is stored in what a pointer in {x[1:]} leads to: nobody else can know that')
            if RUN and x in more: s.itself(x)
            if x[0] == '^':
                for y in sorted(more):
                    if y != x and not (RUN and y == '~' + x[1:]) and not (y[0] in '^~' and x[1:].split('->')[0].split('.')[0] in s.into.get(y[1:], ())): s.no(f'{y[1:]} is stored in {x[1:]}: that needs INTO({x[1:]}) at {y[1:]}' if y[0] in '^~' else f'a pointer to what is GUARDED is stored in {x[1:]}, where it stays after the mutex is unlocked' if y[0] == '!' else f'what a global owns is stored in {x[1:]}' if y == '@' else f'{y} is stored in {x[1:]}, which lives longer')
        for v in [*st[1], *sorted(x for x in spots if x[0] != '^' and x not in st[1])]:
            if v in spots or st[1].get(v, frozenset()) & spots:
                if RUN and v in more: s.itself(v)
                st[1][v] = st[1].get(v, frozenset()) | (more - {v})
    def itself(s, x): s.no(f'{x.lstrip("^~")} would point into itself, and nobody could follow that when it is moved, copied or freed: keep an index in place of the pointer')
    def apart(s, e):
        """Memory of its own, that the struct only points to: a member with STAYS or FROM."""
        return e[0] == 'mem' and s.u.real(s.u.typ(e)).kind == 'ptr' and bool({'stays', 'from'} & set(s.u.typ(e).notes)) and s.place(e)
    def tree(s, t, seen=()):
        """Owns all that it leads to: no other pointer goes out of it, or into another part of the same struct."""
        u = s.u; r = u.real(t)
        if r.kind in ('int', 'func'): return True
        if r.kind == 'ptr': return bool({'owned', 'text'} & {*r.notes, *t.notes}) and not {'stays', 'from'} & {*r.notes, *t.notes} and s.tree(r.to, seen)
        if r.kind == 'arr': return s.tree(r.to, seen)
        return r.kind == 'struct' and r.text in u.structs and (r.text in seen or all(s.tree(q, (*seen, r.text)) for q in u.structs[r.text].values()))
    def lane(s, e, place=False):
        """The way to what the pointer e (or the place e) leads to, from a variable through what it owns: [variable, (member, its type)...], or None."""
        u = s.u; e = u.strip(e); k = e[0]
        if k == 'id': return ([e[1]] if place or u.real(u.typ(e)).kind == 'arr' else [e[1], ('->', None)]) if e[1] in s.types and not s.glob(e[1]) else None
        if k == 'un' and e[1] == ('*' if place else '&'): w = s.lane(e[2], not place); return w and w + [('[]', None)] * place
        if k == 'call' and not place:
            f = u.callee(e); w = u.strip(f.notes['from']) if 'from' in f.notes else ('',)
            if w[0] != 'id' or s.touches(e) or any(u.muts(t) for _, t in f.params): return None
            return next((s.lane(a) for (n, _), a in zip(f.params, e[2]) if n == w[1]), None)
        if k == 'at' and (place or u.real(u.typ(e)).kind == 'arr'): w = s.lane(e[1]); return w and w + [('[]', None)]
        if k == 'mem':
            t = u.typ(e); w = s.lane(e[1], True)
            if not w or u.real(u.typ(e[1])).kind != 'struct' or s.gate(e): return None
            w = w + [(e[2], t)]
            return w if place or u.real(t).kind == 'arr' else w + [('->', None)] if u.real(t).kind == 'ptr' and 'owned' in {*u.real(t).notes, *t.notes} else None
        return None
    def quiet(s, e):
        """Changes nothing that has an owner."""
        return e[0] not in ('set', 'post', 'lit', 'init') and not (e[0] == 'un' and e[1] in ('++', '--')) and not (e[0] == 'call' and (s.u.direct(e) in (None, '__take__') or s.touches(e) or any(s.u.muts(t) or 'owned' in t.notes for _, t in s.u.callee(e).params))) and all(map(s.quiet, s.u.kids(e)))
    def separate(s, a, b, st):
        """Two pointers into one variable, but into two members that each own what they lead to."""
        if not RUN or not s.quiet(a) or not s.quiet(b): return False
        x, y = s.lane(a), s.lane(b)
        if not x or not y or x[0] != y[0] or (s.reach(a, st) & s.roots(b, st)) - {'0', x[0]} - st[1].get(x[0], frozenset()): return False
        for (m, t), (n, q) in zip(x[1:], y[1:]):
            if m != n: return t is not None and q is not None and s.tree(t) and s.tree(q)
        return False
    def reach(s, a, st): a = s.u.strip(a); return frozenset(['^' + s.place(a)]) if s.apart(a) else s.roots(a, st)
    def kill(s, st, root, why, done=(), keep=None, kinds=None):
        if root == '0': return
        s.ends.append((root, kinds, why)); gone = {s.base(root)}
        for v, r in st[1].items():
            if (root in r or '^' + root in r) and not (v == s.base(root) and (v in s.firm or v in s.own)) and v != keep and not (kinds is not None and s.elsewhere(v, kinds)): st[0][v] = why; gone.add(v)
        if RUN and s.u.threaded:                                # and what is GUARDED in there
            for q in sorted({q for r in st[1].values() for q in r if q[0] == '!' and q != root and q not in done and re.split(r'->|\.', q[1:])[0] in gone}): s.kill(st, q, why, (*done, root))
    def kinds(s, t):
        """The structs in all memory that can be reached from t, or None if that is not known."""
        u = s.u; seen = set(); todo = [t]
        while todo:
            r = u.real(todo.pop())
            if r.kind in ('void', 'func', 'fn') or r.kind == 'union' and not u.structs.get(r.text) and not r.text.startswith('system type'): return None
            if r.kind in ('ptr', 'arr'): todo.append(r.to)
            elif r.kind in ('struct', 'union') and r.text not in seen:
                if r.kind == 'struct' and not u.structs.get(r.text) and not r.text.startswith('system type'): return None
                seen.add(r.text); todo += list(u.structs.get(r.text, {}).values())
        return seen
    def elsewhere(s, v, kinds):
        """Points to a struct of a kind that is not in there, with nothing borrowed in it: so it is not among what was freed."""
        u = s.u; t = s.types.get(v); r = t and u.real(t)
        if not RUN or not r or r.kind != 'ptr' or v in s.own: return False
        q = u.real(r.to); return q.kind == 'struct' and bool(u.structs.get(q.text)) and not q.text.startswith('<') and q.text not in kinds and not u.holds(q, 'lent')
    def use(s, e, st):
        """Reads e; everything it names has to be there still."""
        e = s.u.strip(e); k = e[0]
        if k == 'id' and e[1] in st[0]: s.no(f'{e[1]} is used, but {st[0][e[1]]}')
        if k == 'mem':
            p = s.place(e)
            if p in st[0]: s.no(f'{s.text(p)} is used, but {st[0][p]}')
        if RUN and k in ('mem', 'at') or RUN and k == 'un' and e[1] == '*':      # all of *p was moved, so every part of it
            b = s.place(e[2] if k == 'un' else e[1])
            if b and b + '->' in st[0] and s.u.isptr(e[2] if k == 'un' else e[1]): s.no(f'{s.text(b)} is used, but {st[0][b + "->"]}')
        if RUN and k == 'at' and s.place(e) is None and s.place(e[1]):
            for q in st[0]:
                if q.startswith(s.place(e[1]) + '->'): s.no(f'an element is used, but {st[0][q]}')
        if RUN and k in ('post', 'un') and e[1] in ('++', '--') and s.u.isptr(e[2]) and s.u.strip(e[2])[0] == 'id' and s.u.strip(e[2])[1] in s.own: s.no(f'{s.u.strip(e[2])[1]} owns, so it cannot be moved along')
        if k == 'call': return s.call(e, st)
        if k == 'set': return s.set(e, st)
        if RUN and k == 'lit' and s.u.holds(e[1], 'raw'): s.value(e, st); return
        if k in ('if',):
            s.use(e[1], st); a, b = s.copy(st), s.copy(st); s.use(e[2], a); s.use(e[3], b); s.become(st, s.join(a, b)); return
        if k == 'bin' and e[1] in ('&&', '||'): s.use(e[2], st); a = s.copy(st); s.use(e[3], a); s.become(st, s.join(st, a)); return
        s.each(s.u.kids(e), st, s.use, k == 'comma')
    def looks(s, e):
        yield s.place(e) if e[0] in ('id', 'mem') else None
        for x in s.u.kids(e): yield from s.looks(x)
    def each(s, v, st, do, ordered=False):
        """C may work these out in any order, so none may end what another one uses."""
        seen, v, log = [], list(v), []; was = dict(st[1])
        for x in v:
            old = set(st[0]); n = len(s.ends); do(x, st); log.append((x, s.ends[n:]))
            for q in sorted(set(st[0]) - old):
                if q in seen and not ordered: s.no(f'{q} is used, and in the same expression {st[0][q]}')
            seen += [y for y in s.looks(x) if y]
        if not ordered: s.clash(log, was)
        return log
    def hot(s, e, place=False):
        """The pointers that e reads from memory, or gets from a call. (Variables are in seen.)"""
        u = s.u; e = u.strip(e); k = e[0]
        if k == 'un' and e[1] == '&': yield from s.hot(e[2], True); return
        if k in ('mem', 'at', 'un') and not place and (k != 'un' or e[1] == '*') and u.real(u.typ(e)).kind == 'ptr': yield e
        if k == 'call' and not u.known(e, '__take__') and 'owned' not in u.callee(e).notes and (u.real(u.callee(e).to).kind == 'ptr' or u.real(u.callee(e).to).kind == 'struct' and u.holds(u.callee(e).to, 'lent')): yield e
        for x in u.kids(e): yield from s.hot(x, k == 'mem' or k == 'call' and u.known(e, '__take__'))
    def clash(s, log, was):
        """log: parts that C may work out in any order, or a bit of each in turn, and what each of them ends. was: what the variables pointed into before."""
        if not RUN or len(log) < 2: return
        for i, (x, _) in enumerate(log):
            ends = [q for j, (_, z) in enumerate(log) if j != i for q in z]
            for p in s.hot(x) if ends else ():
                r = s.roots(p, ({}, was)); q = s.u.real(s.u.real(s.u.typ(p)).to) if s.u.real(s.u.typ(p)).kind == 'ptr' else None
                for root, kinds, why in ends:
                    if (root in r or '^' + root in r) and not (kinds is not None and q and q.kind == 'struct' and s.u.structs.get(q.text) and not q.text.startswith('<') and q.text not in kinds and not s.u.holds(q, 'lent')):
                        s.no(f'a pointer {"from a call" if p[0] == "call" else "in " + (p[2] if p[0] == "mem" else "an array")} is used, and in the same expression {why}: do that first, in a statement of its own')
    def busy(s, e): return any(y[0] in ('call', 'set', 'post') for y in s.u.walk(('expr', 0, e)))
    def become(s, st, j):
        for a, b in zip(st, j): b = dict(b); a.clear(); a.update(b)
    def consume(s, e, st, why, whole=True):
        e = s.u.strip(e)
        if s.u.null(e): return
        if e[0] == 'if': s.use(e[1], st); a, b = s.copy(st), s.copy(st); s.consume(e[2], a, why, whole); s.consume(e[3], b, why, whole); s.become(st, s.join(a, b)); return
        if e[0] == 'call':
            s.call(e, st)
            if 'owned' not in s.u.callee(e).notes: s.no('only borrowed, so it cannot be freed or given away')
            return
        if e[0] == 'cast': return s.consume(e[2], st, why, whole)
        p = s.place(e)
        if not p: s.no('gives away something that is not a plain owner')
        root = p.split('->')[0].split('.')[0]
        s.use(e, st)
        if e[0] == 'id':
            if p not in s.own and st[1].get(p) == {'0'}: return
            if p not in s.own: s.no(f'{p} is only borrowed here, so it cannot be freed or given away')
            if whole:
                for q in st[0]:
                    if q.startswith(p + '->'): s.no(f'{p} is given away, but {st[0][q]}')
        else:
            if 'owned' not in s.u.typ(e).notes: s.no(f'{s.text(p)} is not an owner')
            if s.glob(root): s.no(f'{s.text(p)} belongs to a global, so it can only be taken out with TAKE')
            if root not in s.own and s.u.real(s.types[root]).kind != 'struct' and not (s.lent(root) and p.startswith(root + '->.') and '->' not in p[len(root) + 2:]): s.no(f'{root} is only borrowed here, so what it owns cannot be freed')
        st[0][p] = f'{s.text(p)} was {why}'; s.kill(st, root, f'what it points into, {s.text(p)}, was {why}')
    def value(s, e, st):
        """A struct with pointers is copied, or moved if it owns. Gives what its borrowed pointers need."""
        x = s.u.strip(e)
        if x[:2] == ('un', '*'): x = ('at', x[2], ('num', '0'))
        k = x[0]
        if k == 'if':
            s.use(x[1], st); a, b = s.copy(st), s.copy(st); q = s.value(x[2], a) | s.value(x[3], b); s.become(st, s.join(a, b)); return q
        if k in ('lit', 'init'):
            v = x[-1]; need, moved, inner = frozenset(), set(), []; log, was = [], dict(st[1])
            t = x[1] if k == 'lit' else None; ls = list(s.u.leaves(t, v, ('id', 'v_')))
            for _, q, _, y in ls:
                if s.u.real(q).kind == 'struct': inner.append(y); continue
                if s.u.null(y): continue
                if 'owned' in q.notes:
                    z = s.u.strip(y)
                    while z[0] == 'cast': z = s.u.strip(z[2])
                    if z[0] == 'id': moved.add(z[1])
                else: n = len(s.ends); s.use(y, st); s.whole(y, st); need |= s.roots(y, st); log.append((y, s.ends[n:]))
            log += s.each([y for y in s.scalars(v) if not any(y is z for z in inner)], st, s.use)
            m1 = []
            for y in inner: n = len(s.ends); need |= s.value(y, st); m1 += [] if s.busy(y) else s.ends[n:]; log.append((y, s.ends[n:] if s.busy(y) else []))
            for _, q, _, y in ls:
                if s.u.real(q).kind == 'ptr' and 'owned' in q.notes and not s.u.null(y):
                    r = s.inside(y, st); n = len(s.ends); w = s.source(y, st, True); m1 += [] if s.busy(y) else s.ends[n:]; log.append((y, s.ends[n:] if s.busy(y) else []))
                    if w == 'borrowed': s.no('this member owns, and the pointer is only borrowed')
                    if s.u.holds(q, 'lent'): need |= r
            if RUN and any(x[0] in need or '^' + x[0] in need for x in m1): s.no('a struct that would point into itself, and nobody could follow that when it is moved, copied or freed: keep an index in place of the pointer')
            for y in ls:
                if s.u.real(y[1]).kind == 'ptr' and 'owned' not in y[1].notes and not s.u.null(y[3]):
                    for z in s.looks(y[3]):
                        if z in st[0] and z not in moved and not any(z in (s.place(q[3]),) for q in ls if 'owned' in q[1].notes) and not s.roots(y[3], st) & moved: s.no(f'{z} is stored, but {st[0][z]}')
            s.clash(log, was); return need - moved - {'0'}
        need = s.held(x, st) if s.u.holds(s.u.typ(x), 'lent') else frozenset()
        if k in ('call', 'set', 'comma'):
            s.use(x, st)
            if k != 'call': s.no('a struct with pointers from an expression')
            return need - {'0'}
        s.use(x, st)
        if not s.u.holds(s.u.typ(x), 'owned'): s.whole(x, st); return need - {'0'}
        p = s.place(x)
        if not p: s.no('moves something that owns memory out of an array: use TAKE')
        root = p.split('->')[0].split('.')[0]; s.whole(x, st)
        if root not in s.types or root in s.static or not (s.isown(root) or s.u.real(s.types[root]).kind == 'struct' or s.lent(root) and p.startswith(root + '->') and '->' not in p[len(root) + 2:]): s.no(f'{s.text(p)} is only borrowed here, so it cannot be moved: use TAKE')
        z = x
        while z[0] in ('mem', 'at'):
            z = s.u.strip(z[1])
            if s.u.real(s.u.typ(z)).const or s.u.real(s.u.typ(z)).kind == 'ptr' and s.u.real(s.u.typ(z)).to.const: s.no('moves something const')
        st[0][p] = f'{s.text(p)} was moved'; s.kill(st, root, f'what it points into, {s.text(p)}, was moved'); return need - {'0'}
    def call(s, e, st):
        f = s.u.callee(e); name = s.u.direct(e) or 'the function'
        if RUN and name in TH.WORDS:
            if name == TH.TIME: return
            if name != '__parallel__':
                if not e[2] or s.u.strip(e[2][0])[:2] != ('un', '&'): s.no(f'{name.strip("_")}() needs the address of something')
                s.each(e[2], st, lambda a, st: s.use(s.u.strip(a)[2] if a is e[2][0] else a, st))
                if name == '__unlock__' or name in TH.WAIT:               # who sleeps has it unlocked
                    z = s.u.strip(e[2][0 if name == '__unlock__' else 1]) if name == '__unlock__' or len(e[2]) == TH.WAIT[name] else s.no('wrong number of arguments'); p = z[:2] == ('un', '&') and s.place(z[2]) or s.no('unlock through a pointer variable that stays the same, as in  struct shared *s = j->s; unlock(&s->m);'); v = re.split(r'->|\.', p)[0]
                    for q in st[0]:
                        if q.startswith(v + '->') or q.startswith(v + '.'): s.no(f'{st[0][q]} and not put back before {name.strip("_")}(): use TAKE, or put something back')
                    s.kill(st, '!' + p, f'what it points into is GUARDED by {s.text(p)}, which was unlocked' + ('' if name == '__unlock__' else ' while it slept'))
                return
            if len(e[2]) != 3: s.no('wrong number of arguments')
            w, j, n = e[2]; s.use(n, st); return s.call(('call', w, [('un', '&', ('at', j, n))]), st)
        was = dict(st[1]); log = []
        if s.u.direct(e) is None: s.use(e[1], st); log.append((e[1], []))
        if s.u.known(e, '__take__'):
            x = s.u.strip(e[2][0]); s.use(x, st); s.whole(x, st)
            if not s.spot(x, st): s.no('TAKE from something that is not followed')
            for q in sorted(s.spot(x, st)): s.kill(st, q, 'what it points into was taken out', kinds=s.kinds(s.u.typ(x)))
            return
        if any('ends' in t.notes for _, t in f.params): s.no('the arena ends here, which this version does not follow')
        def arg(a, st):
            t = kinds[id(a)]
            if RUN and s.u.real(t).kind == 'struct' and s.u.holds(t, 'raw'): vals[id(a)] = s.value(a, st)
            else: s.use(a, st)
        kinds = {id(a): t for (_, t), a in zip(f.params, e[2])}; vals = {}
        log += s.each([a for (n, t), a in zip(f.params, e[2]) if 'owned' not in t.notes], st, arg)
        rs = [s.roots(a, st) if s.u.real(t).kind == 'ptr' else vals.get(id(a), frozenset()) for (_, t), a in zip(f.params, e[2])]
        if RUN:
            for i, (n, t) in enumerate(f.params):                    # by value, but it can free through it
                if s.u.real(t).kind == 'struct' and s.u.muts(t):
                    for j, (m, q) in enumerate(f.params):
                        if i != j and rs[i] & rs[j] - {'0'}: s.no(f'{name}() may change what {n} points to, and {m} points into the same')
        for (n, t), a in zip(f.params, e[2]):
            if s.u.real(t).kind == 'ptr' and 'owned' not in t.notes and not s.u.null(a):
                s.whole(a, st)
                if (s.u.muts(s.u.real(t).to) if RUN else not s.u.real(t).to.const and s.u.holds(s.u.real(t).to, 'owned')):      # nobody else may look at it meanwhile
                    for (m, q), b in zip(f.params, e[2]):
                        if m != n and (s.u.real(q).kind == 'ptr' and s.reach(a, st) & s.roots(b, st) - {'0'} and not s.separate(a, b, st) or s.u.real(q).kind == 'struct' and s.reach(a, st) & vals.get(id(b), frozenset())): s.no(f'{name}() may change what {n} owns, and {m} points into the same')
        for (n, t), a in zip(f.params, e[2]):
            if 'owned' in t.notes: k = len(s.ends); s.consume(a, st, 'freed' if 'free' in name else f'given to {name}()', name != 'free'); log.append((a, s.ends[k:] if s.busy(a) else []))
            elif RUN and s.u.real(t).kind == 'struct' and s.u.muts(t):
                for r in sorted(vals.get(id(a), ())): s.kill(st, r, f'{name}() may have freed what it points into')
            elif s.u.real(t).kind == 'ptr' and (s.u.muts(s.u.real(t).to) if RUN else not s.u.real(t).to.const and s.u.holds(s.u.real(t).to, 'owned')):
                x = s.u.strip(a); keep = x[1] if RUN and x[0] == 'id' and not s.glob(x[1]) and x[1] not in s.own else None      # it frees what *l owns, and not *l
                for r in sorted(s.reach(a, st)): s.kill(st, r, f'{name}() may have freed what it points into', (), keep, s.kinds(s.u.real(t).to))
        s.clash(log, was)
        if RUN and s.touches(e):                                # it can reach the globals: it must not get what they own by another way too
            for (n, t), a, q in zip(f.params, e[2], rs):
                if '@' in q or s.u.real(t).kind == 'ptr' and not s.u.null(a) and '@' in s.reach(a, st): s.no(f'{name}() uses globals that own memory, and {n} already points to what they own')
            s.kill(st, '@', f'{name}() may have changed the global that owns what it points into')
        for (n, t), a in zip(f.params, e[2]):
            if any('owned' in q.notes for _, q in f.params) and 'owned' not in t.notes and s.u.real(t).kind == 'ptr':
                for y in s.looks(a):
                    if y in st[0]: s.no(f'{y} is handed to {name}(), but {st[0][y]}')
        if RUN:
            for i, (n, t) in enumerate(f.params):
                if 'into' not in t.notes: continue
                for m in sorted(s.names(t.notes['into'])):
                    j = [q for q, _ in f.params].index(m) if m in dict(f.params) else s.no(f'INTO({m}), but there is no {m}')
                    s.grow(st, s.spot(('at', e[2][j], ('num', '0')), st), rs[i])
    def source(s, e, st, whole=False):
        """own, none, or borrowed; the owner loses it."""
        x = s.u.strip(e)
        if s.u.null(x): return 'none'
        if x[0] == 'call': s.call(x, st); return 'own' if 'owned' in s.u.callee(x).notes else 'borrowed'
        if x[0] == 'if':
            s.use(x[1], st); a, b = s.copy(st), s.copy(st); r = {s.source(x[2], a), s.source(x[3], b)} - {'none'}; s.become(st, s.join(a, b))
            if len(r) > 1: s.no('owned in one case and borrowed in the other')
            return r.pop() if r else 'none'
        if x[0] == 'id' and x[1] in s.own: s.consume(x, st, 'moved'); return 'own'
        if x[0] == 'id' and st[1].get(x[1]) == {'0'}: s.use(x, st); return 'none'
        if whole and x[0] == 'mem' and 'owned' in s.u.typ(x).notes: s.consume(x, st, 'moved'); return 'own'
        if RUN and x[0] == 'cast': return s.source(x[2], st, whole)
        s.use(x, st); s.whole(x, st); return 'borrowed'
    def fresh(s, st, v):
        for q in [q for q in st[0] if q == v or q.startswith(v + '->') or q.startswith(v + '.')]: del st[0][q]
        st[1].pop(v, None)
    def to_local(s, v, e, st):
        r = s.roots(e, st); x = s.u.strip(e); inner = s.inside(e, st) if RUN else r
        if RUN:
            y = x
            while y[0] == 'cast': y = s.u.strip(y[2])
            if s.u.known(y, 'realloc') and not s.u.null(y[2][0]): r = inner = s.held(('at', y[2][0], ('num', '0')), st) - {s.u.strip(y[2][0])[1] if s.u.strip(y[2][0])[0] == 'id' else ''}
        if x[0] == 'mem' and 'owned' in s.types[v].notes and 'owned' in s.u.typ(x).notes: s.consume(x, st, 'moved'); k = 'own'      # T *p OWNED = q->next takes it out
        elif RUN and x[0] == 'id' and x[1] in s.own and s.u.real(s.types[v]).to.const: s.use(x, st); s.whole(x, st); k = 'borrowed'      # a const pointer only looks
        else: k = s.source(e, st)
        s.fresh(st, v)
        if k == 'own':
            s.own.add(v)
            if RUN and s.u.holds(s.u.real(s.types[v]).to, 'lent') and inner - {'0', v}: st[1][v] = inner - {'0', v}
        elif k == 'none': st[1][v] = frozenset(['0'])
        elif k == 'borrowed':
            if v in s.own: s.no(f'{v} owns in one place and borrows in another')
            st[1][v] = r if not RUN or len(r) < 2 else r - {'0'} or r
    def set(s, e, st):
        a, b = s.u.strip(e[2]), s.u.strip(e[3]); t = s.u.real(s.u.typ(a))
        if a[0] == 'un' and a[1] == '*': a = ('at', a[2], ('num', '0'))
        if RUN and t.kind == 'ptr' and a[0] == 'mem' and 'owned' in s.u.typ(a).notes and 'count' not in s.u.typ(a).notes:
            r = s.inside(b, st)
            if s.source(b, st, True) == 'borrowed': s.no(f'{a[2]} owns, and this is only borrowed')
            if s.u.holds(s.u.typ(a), 'lent'): s.grow(st, s.spot(a, st), r)
            s.use(a[1], st); p = s.place(a)
            for q in [q for q in st[0] if p and (q == p or q.startswith(p + '->'))]: del st[0][q]
            return
        if RUN and t.kind == 'ptr' and a[0] == 'mem' and not {'text', 'from', 'stays'} & set(s.u.typ(a).notes):
            s.each([a[1], b], st, s.use); s.whole(b, st); s.grow(st, s.spot(a, st), s.roots(b, st)); return
        if t.kind == 'ptr' and a[0] == 'mem': s.use(a[1], st); return s.use(b, st)
        if RUN and t.kind == 'ptr' and (a[0] != 'id' or a[1] not in s.types or a[1] in s.static): s.no('a pointer in a global')
        if RUN and t.kind == 'struct' and s.u.holds(t, 'raw'):
            p = s.place(a); need = s.value(b, st); root = p and p.split('->')[0].split('.')[0]
            if not (p and root == p):
                z = [y for y in (a[1:] if a[0] == 'at' else [a[1]]) if isinstance(y, tuple)]
                for y in z: s.use(y, st)
            to = s.spot(a, st)
            if not to and s.u.holds(t, 'ptr'): s.no('changes a global with pointers')
            for q in sorted(to): s.kill(st, q, f'{s.text(p) if p else "an element"} was overwritten')
            for q in [q for q in st[0] if p and (q == p or q.startswith(p + '->') or q.startswith(p + '.') or p.endswith('->') and q.startswith(p))]: del st[0][q]
            if p and root == p and not s.glob(root):
                if RUN and p in need: s.itself(p)
                st[1][p] = need - {p}
            else: s.grow(st, to, need)
            return
        if t.kind == 'ptr': return s.to_local(a[1], b, st)
        if t.kind == 'struct' and s.u.holds(t, 'ptr'):
            p = s.place(a); root = p and p.split('->')[0].split('.')[0]
            local = p == root and p in s.types and s.u.real(s.types[p]).kind == 'struct'
            if b[0] != 'lit' or not root or not local and (p != root + '->' or root not in s.own and not s.lent(root)): s.no('a struct with pointers may only be stored whole, from { }, in something owned here')
            v = list(s.u.leaves(b[1], b[2], ('id', root))); moved = {s.u.strip(x)[1] for _, q, _, x in v if 'owned' in q.notes and s.u.strip(x)[0] == 'id'}
            for pl, q, _, x in v:
                if 'owned' not in q.notes and not s.u.null(x):
                    s.use(x, st)
                    if not s.roots(x, st) or not s.roots(x, st) - {'0'} <= moved: s.no(f'{pl[2]} would point into something that this struct does not own')
            for x in s.scalars(b[2]): s.use(x, st)
            s.kill(st, root, f'{root} was overwritten')
            for _, q, _, x in v:
                if 'owned' in q.notes: s.consume(x, st, 'moved into the struct')
            for q in [q for q in st[0] if q.startswith(root + '->') or q.startswith(root + '.')]: del st[0][q]
            if local: st[0].pop(root, None)
            return
        s.each([a, b], st, s.use)
    def same_arena(s, e, seen=()):
        """What is returned as FROM(x) is from x, wherever the variable got it"""
        e = s.u.strip(e); want = norm(s.f['t'].notes['from']); params = dict(s.f['t'].params)
        if s.u.names_only(s.f['t'].notes['from']) & s.u.set_ids: s.no('the arena changes')
        if e[0] == 'cast': return s.same_arena(e[2], seen)
        if e[0] == 'if': s.same_arena(e[2], seen); return s.same_arena(e[3], seen)
        if e[0] == 'call':
            f = s.u.callee(e); have = 'from' in f.notes and norm(s.u.subst(f.notes['from'], {n: a for (n, _), a in zip(f.params, e[2])}))
            return None if have == want else s.no('returns memory from another arena')
        if e[0] != 'id' or e[1] not in s.types or s.u.real(s.types[e[1]]).kind != 'ptr': s.no('returns memory from an unknown arena')
        if e[1] in seen: return
        if e[1] in params and norm(params[e[1]].notes.get('from')) != want: s.no('returns memory from an unknown arena')
        for y in s.u.walk(s.f['ast']):
            if y[0] == 'set' and s.u.strip(y[2]) == e: s.same_arena(y[3], (*seen, e[1]))
            if y[0] == 'decl':
                for n, _, i in y[2]:
                    if n == e[1] and i: s.same_arena(i, (*seen, e[1]))
    def scalars(s, v):
        for _, x in v:
            if x[0] == 'init': yield from s.scalars(x[1])
            elif not s.u.isptr(x): yield x
    def stmt(s, x, st):
        """The state after it, or None if that is never reached."""
        k = x[0]; s.w = x[1]
        if st is None: st = ({}, {})
        if k == 'block':
            s.u.scope.append({}); dead = False; at, n = s.marks()
            for y in x[2]:
                r = s.stmt(y, st); dead = r is None; st = r or st if not dead else (({}, {}))
            s.leave(at, n, st); s.u.scope.pop(); return None if dead else st
        if k == 'decl':
            for name, t, init in x[2]:
                r = s.u.real(t); s.types[name] = t; s.static.discard(name)
                if 'static' in t.notes or RUN and r.kind == 'arr' and s.u.holds(r, 'ptr') and init and init != ('init', [([], ('num', '0'))]):
                    s.static.add(name) if 'static' in t.notes else None; s.fresh(st, name); s.u.scope[-1][name] = t; s.vis.append(name); continue
                if RUN and r.kind == 'struct' and s.u.holds(r, 'raw'):
                    if init == ('init', [([], ('num', '0'))]): init = None
                    s.u.scope[-1][name] = t; need = s.value(('lit', t, init[1]) if init and init[0] == 'init' else init, st) if init else frozenset()
                    s.fresh(st, name); st[1][name] = need - {name}; s.vis.append(name); continue
                if init:
                    if r.kind == 'ptr': s.to_local(name, init, st)
                    elif r.kind == 'struct' and s.u.holds(r, 'ptr') and (init[0] == 'init' or s.u.strip(init)[0] == 'lit'):
                        s.fresh(st, name); v = init[1] if init[0] == 'init' else s.u.strip(init)[2]
                        if v and v[0] == ([], ('num', '0')): v = v[1:]
                        s.u.scope[-1][name] = t
                        if v: s.set(('set', '=', ('id', name), ('lit', t, v)), st)
                    elif r.kind == 'struct' and s.u.holds(r, 'owned'):
                        p = s.place(('at', s.u.strip(init)[2], ('num', '0')) if s.u.strip(init)[0] == 'un' else init); s.use(s.u.strip(init)[2] if s.u.strip(init)[0] == 'un' else s.u.strip(init)[1], st)
                        if not p or p[:-2] not in s.own: s.no('copies a struct that owns memory, without owning it')
                        for m, q in s.u.members(r).items():
                            if q.kind == 'ptr':
                                if f'{p}.{m}' in st[0]: s.no(f'{s.text(p + "." + m)} is copied, but {st[0][p + "." + m]}')
                                st[0][f'{p}.{m}'] = f'{s.text(p)}{m} was moved out'
                            elif s.u.holds(q, 'ptr'): st[0][f'{p}.{m}'] = f'{s.text(p)}{m} was moved out'
                    elif r.kind == 'struct' and s.u.holds(r, 'ptr'): s.no('copies a struct with borrowed pointers')
                    elif init[0] == 'init': s.each(s.scalars(init[1]), st, s.use)
                    else: s.use(init, st)
                s.u.scope[-1][name] = t; s.vis.append(name)
                if not init: s.fresh(st, name)
            return st
        if k == 'expr':
            s.use(x[2], st); y = s.u.strip(x[2])
            return None if RUN and y[0] == 'call' and (s.u.known(y, 'exit', 'abort') or s.u.fns.get(s.u.direct(y), {}).get('stops')) else st
        if k == 'if':
            s.use(x[2], st); a = s.stmt(x[3], (dict(st[0]), dict(st[1]))); b = s.stmt(x[4], (dict(st[0]), dict(st[1]))) if x[4] else st
            return s.join(a, b)
        if k == 'do':
            old = s.brk, s.cont; start = st
            for _ in range(200):
                s.brk, s.cont = [], []; a = s.join(s.stmt(x[3], s.copy(st)), *s.cont)
                if a: s.w = x[1]; s.use(x[2], a)
                now = s.join(start, a)
                if s.same(now, st): break
                st = now
            else: s.no('a loop that does not settle')
            out = s.join(a, *s.brk); s.brk, s.cont = old; return out
        if k in ('while', 'for'):
            s.u.scope.append({}); c, body = (x[2], x[3]) if k == 'while' else (x[3], x[5]); at, n = s.marks()
            if k == 'for': st = s.stmt(x[2], st) or ({}, {})
            old = s.brk, s.cont; start = st
            for _ in range(200):
                s.brk, s.cont = [], []; b = s.copy(st)
                if RUN and c and s.u.strip(c)[0] == 'num' and s.u.fold(c): c = None
                if c: s.use(c, b)
                a = s.join(s.stmt(body, s.copy(b)), *s.cont)
                if a and k == 'for' and x[4]: s.w = x[1]; s.use(x[4], a)
                now = s.join(start, a)
                if s.same(now, st): break
                st = now
            else: s.no('a loop that does not settle')
            out = s.join(b if c else None, *s.brk); s.brk, s.cont = old
            s.leave(at, n, out); s.u.scope.pop(); return out
        if k == 'switch':
            s.use(x[2], st); body = x[3]
            if body[0] != 'block' or any(y[0] == 'case' for z in body[2] if z[0] != 'case' for y in s.outer_cases(z)): s.no('a case inside a block')
            old = s.brk, s.entry; s.brk, s.entry = [], (s.copy(st), tuple(s.vis)); a = s.stmt(body, ({}, {}))
            out = s.join(None if RUN and any(y[0] == 'case' and y[2] is None for y in body[2]) else st, a, *s.brk); s.brk, s.entry = old; return out
        if k == 'case':
            if s.entry is None: s.no('a case outside a switch')
            return s.arrive(st, [s.entry])
        if k == 'break': s.brk.append(s.copy(st)); return None
        if k == 'continue': s.cont.append(s.copy(st)); return None
        if k == 'goto': s.jumps.setdefault(x[2], []).append((s.copy(st), tuple(s.vis))); return None
        if k == 'label': return s.arrive(st, s.jumps.get(x[2], []))
        if k == 'return':
            if x[2]:
                if RUN and s.u.real(s.f['t'].to).kind == 'struct' and s.u.holds(s.f['t'].to, 'raw'):
                    q = s.value(x[2], st); w = {c + y for y in s.names(s.f['t'].notes['from']) for c in '^~'} | ({'@'} if s.zero(s.f['t'].notes['from']) else set()) if 'from' in s.f['t'].notes else set()
                    if q - w: s.no('returns what a global owns: say so with FROM(0)' if min(q - w) == '@' else f'returns something that needs {s.base(min(q - w))}: say so with FROM' if min(q - w)[0] in '^~' else 'returns a pointer to what is GUARDED' if min(q - w)[0] == '!' else f'returns something that points into {min(q - w)}, which ends here')
                elif s.u.real(s.f['t'].to).kind == 'ptr' and 'from' in s.f['t'].notes:
                    s.use(x[2], st); w = s.u.strip(s.f['t'].notes['from'])
                    try: s.same_arena(x[2])
                    except Refuse:
                        if not RUN or w[0] == 'mem' or s.roots(x[2], st) - {c + y for y in s.names(w) for c in '^~'} - {'0'} - ({'@'} if s.zero(w) else set()): raise
                        s.whole(x[2], st); s.u.borrows.add(s.f['name'])
                elif s.u.real(s.f['t'].to).kind == 'ptr':
                    if RUN and s.u.holds(s.u.real(s.f['t'].to), 'lent') and not s.u.null(x[2]):      # of what came in owned the caller knows it
                        q = s.inside(x[2], st) - {'~' + n for n, t in s.f['t'].params if 'owned' in t.notes or s.u.real(t).kind == 'struct' and s.u.holds(t, 'owned')}
                        if q: s.no('returns memory that holds something borrowed')
                    s.consume(x[2], st, 'returned')
                else: s.use(x[2], st)
            s.back(st); return None
        return st
    def same(s, a, b): return bool(a) and bool(b) and a[0].keys() == b[0].keys() and {k: v for k, v in a[1].items() if v} == {k: v for k, v in b[1].items() if v}
    def outer_cases(s, x):
        if isinstance(x, tuple) and x and x[0] == 'switch': return
        if isinstance(x, tuple) and x and isinstance(x[0], str): yield x
        if isinstance(x, (tuple, list)):
            for y in parts(x): yield from s.outer_cases(y)
    def moves(s, x):
        if isinstance(x, tuple) and x and x[0] == 'call' and s.u.strip(x[1])[0] == 'id':
            f = s.u.callee(x)
            if 'owned' in f.notes or any('owned' in t.notes for _, t in f.params): return True
        return any(s.moves(y) for y in parts(x) if isinstance(y, (tuple, list))) if isinstance(x, (tuple, list)) else False

HEAD = '''#define __count__(...)
#define __owned__
#define __opt__
#define restrict
#define __fact__(...)
#define __below__(...)
#define __guarded__(...)
#define __with__(...)
#define __gives__(...)
#define __atmost__(...)
#define __in__(...)
#define __each__(...)
#define __fills__(...)
#define __fixed__
#define __unique__(...)
#define __adds__(...)
#define __budget__(...)
#define __sum__(...)
#define __from__(...)
#define __when__(...)
#define __keeps__(...)
#define __after__(...)
#define __grows__
#define __deep__
#define __ends__
#define __stays__
#define __unsafe__
#define __text__
#define __into__(...)
#ifdef __APPLE__
#define __crust_stdin__() __stdinp
#define __crust_stdout__() __stdoutp
#define __crust_stderr__() __stderrp
#else
#define __crust_stdin__() stdin
#define __crust_stdout__() stdout
#define __crust_stderr__() stderr
#endif
#define ASSUME_(c) ({ if (!(c)) __builtin_unreachable(); (void)0; })
#define PASTE_(a, k) a##k
#ifdef CRUST
#define FAIL_(k) PASTE_(fail_, k)()
#elif defined PROVE
#define FAIL_(k) ({ extern __attribute__((noreturn, cold, error("unproved"))) void PASTE_(fail_, k)(void); PASTE_(fail_, k)(); })
#elif defined COUNT_CHECKS
#define FAIL_(k) ({ extern __attribute__((noreturn, cold)) void fail_(int); fail_(k); })
#else
#define FAIL_(k) __builtin_trap()
#endif
#define CK_(i, n, k) ({ unsigned long long i_ = (unsigned long long)(i); if (__builtin_expect(i_ >= (n), 0)) FAIL_(k); i_; })
#define CE_(i, n, k) ({ unsigned long long i_ = (unsigned long long)(i); if (__builtin_expect(i_ > (n), 0)) FAIL_(k); i_; })
#define STR_(p, n, k) ({ const char *s_ = (const char *)(p); if (__builtin_expect(!s_ || !__builtin_memchr(s_, 0, (n)), 0)) FAIL_(k); s_; })
#define REALLOC_(p, o, n) ({ __SIZE_TYPE__ o_ = (o), n_ = (n); char *r_ = realloc((p), n_); if (r_ && n_ > o_) __builtin_memset(r_ + o_, 0, n_ - o_); (void *)r_; })
#define NEED_(c, k) ({ if (__builtin_expect(!(c), 0)) FAIL_(k); (void)0; })
'''
def touching(u, more):
    """The functions that may reach a global or static that owns memory, themselves or through others."""
    ids, out = {}, set(more); heavy = {n for n, t in u.globals.items() if u.holds(t, 'mine')}
    for n, f in u.fns.items():
        if not f['body'] or n in library() and u.t[f['brace']].sys: continue
        i, d, got = f['brace'], 0, set()
        while True:
            k = u.t[i]
            if k.k == 'id': got.add(k.v)
            if k.v == 'static':                               # a static local: is it of a kind that owns?
                j = i
                while u.t[j].v not in (';', '=') and u.t[j].k != 'end':
                    w = u.t[j].v
                    if w == '__owned__' or any(q + w in u.structs and u.holds(T(q[:-1], text=q + w), 'mine') for q in ('struct ', 'union ')) or w in u.typedefs and u.holds(u.typedefs[w], 'mine'): out.add(n)
                    j += 1
            d += (k.v == '{' and k.k != 'str') - (k.v == '}' and k.k != 'str'); i += 1
            if not d or k.k == 'end': break
        ids[n] = got
        if got & heavy: out.add(n)
    while True:
        new = {n for n, got in ids.items() if n not in out and got & out}
        if not new: return out
        out |= new
def after_mutex(u):
    """What lock() and the others do comes right after the mutex is defined."""
    v = [k.v for k in u.t]
    for i in range(len(v) - 6):
        if v[i:i + 4] != ['typedef', 'struct', 'mutex_', '{']: continue
        j = v.index('}', i) if '}' in v[i:] else len(v)
        if v[j:j + 3] == ['}', 'mutex', ';']: at = u.t[j + 2].end; return [(at, at, '\n' + (Path(__file__).parent.parent / 'include' / 'parallel_run.h').read_text(encoding='utf-8'))]
    return []
def convert(path, flags, part=False, ready=None, touch=()):
    r = ready or subprocess.run(['gcc', '-E', '-DCRUST_NOTES', *PLAIN, *flags, str(path)], capture_output=True, text=True, encoding='utf-8')
    if r.returncode: raise SystemExit(r.stderr)
    u = Unit(r.stdout); u.top(); u.scope = [{}]
    if RUN: u.endless()
    u.used = set(); u.refused = set(); u.touch = touching(u, touch) if RUN else set(); u.loose = set()
    mine = {Path(x).name for x in u.mine} if RUN else set(); todo = [n for n, f in u.fns.items() if f['body'] and (f['file'] == Path(path).name or f['file'] in mine and not f['tok'].sys)]; done = {}; u.trusted = [n for n in todo if 'unsafe' in u.fns[n]['t'].notes]; errors = [f'{m}  [not read]' for f, m in u.skipped if f == Path(path).name or f in mine] + u.odd
    while todo:
        n = todo.pop(0)
        if n in done: continue
        if 'unsafe' in u.fns[n]['t'].notes: done[n] = None; continue
        try:
            u.i = u.fns[n]['brace']; u.scope = [{}]
            try: u.fns[n]['ast'] = u.ast(n)
            except Refuse as e: raise Refuse('@' + str(e))
            done[n] = u.function(n)
        except Refuse as e: done[n] = None; errors.append(f'{str(e).lstrip("@")}  [{n}]')
        todo += [m for m in sorted(u.used) if u.fns[m]['body'] and m not in done]
    if u.touch and u.loose - u.touch: return convert(path, flags, part, r, u.touch | u.loose)
    if not ready:
      with tempfile.TemporaryDirectory() as d:                 # GCC's own list of functions: none may be missing here
          r = subprocess.run(['gcc', '-c', '-w', *PLAIN, *flags, '-O0', str(path), '-o', d + '/x.o'], capture_output=True, text=True)
          if r.returncode: raise SystemExit(r.stderr)
          for l in subprocess.run(['nm', d + '/x.o'], capture_output=True, text=True).stdout.splitlines():
              m = re.match(r'\w+ [tT] ' + '_' * (sys.platform == 'darwin') + r'([A-Za-z_]\w*)$', l)
              if m and m[1] not in done and not (TH.MUTEX in u.structs and m[1] in TH.OURS): errors.append(f'{m[1]}() is compiled but was never looked at')
    if RUN: errors += [f'{Path(path).name}: {m}' for m in TH.shape(u)]
    if RUN and u.vec: errors += list(u.vectors({n for n in done if 'unsafe' not in u.fns[n]['t'].notes}))[:3]
    if errors and not part: return None, errors, u, done
    for n in done:                                           # only to see how far it is: what is refused stays as it was
        if done[n] is None: done[n] = u.text[u.fns[n]['start']:u.fns[n]['end']]; u.refused.add(n)
    text, at, parts = '', 0, [(u.fns[n]['start'], u.fns[n]['end'], c) for n, c in done.items()]
    if RUN and TH.MUTEX in u.structs: parts += after_mutex(u)
    for start, end, c in sorted(parts): text += u.text[at:start] + c; at = end
    tail = ''.join(f'\n__attribute__((constructor)) static void crust_start_{i}(void) {{ {q} }}' for i, q in enumerate(u.starts))
    return HEAD + text + u.text[at:] + tail, errors, u, done

if __name__ == '__main__':
    text, errors, u, done = convert(Path(sys.argv[1]), [a for a in sys.argv[3:] if a != '-v'])
    for f, m in u.skipped:
        if '-v' in sys.argv: print('skipped', f, m)
    for e in errors: print('REFUSED', e)
    if errors: raise SystemExit(1)
    Path(sys.argv[2]).write_text(text, encoding='utf-8', newline='\n')
    import tempfile
    flags = [a for a in sys.argv[3:] if a != '-v']
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run(['gcc', '-c', '-DPROVE', '-fwrapv', '-fno-strict-aliasing', '-ftrivial-auto-var-init=zero', '-fmax-errors=0', *flags, '-fno-aggressive-loop-optimizations', '-fno-delete-null-pointer-checks', '-fno-builtin-malloc', '-fno-builtin-calloc', '-fno-builtin-free', sys.argv[2], '-o', d + '/x.o'], capture_output=True, text=True, encoding='utf-8')
    left = sorted({int(x) for x in re.findall(r"call to '?.?fail_(\d+)", r.stderr)})
    if r.returncode and not left: raise SystemExit(r.stderr[-3000:])
    raw = {}
    for k in left:
        f, l, fn, kind, i, n = u.log[k]; raw.setdefault((f, l, fn), []).append((kind, re.sub(r"\s+", " ", i), re.sub(r"\s+", " ", n)))
    for (f, l, fn), v in sorted(raw.items()):
        for kind, i, n in dict.fromkeys(v): print(f'UNPROVED {f}:{l} [{fn}] ' + (f'{i[:150]} < {n[:110]}' if kind == 'index' else f'{i[:150]} <= {n[:110]}' if kind != 'needs' else f'{i[:230]}'))
    facts = [(ty, m) for ty, f in u.facts.items() for m in f]; ext = sorted(n for n in u.used if not u.fns[n]['body'])
    print(f'{u.checks} questions, {u.checks - len(left)} proved, {len(left)} not. Taken for granted: {len(facts)} facts about {", ".join(sorted({a for a, _ in facts}))}; {", ".join(ext)}')
    raise SystemExit(1 if left else 0)

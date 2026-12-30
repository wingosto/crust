// calc.c in safe Rust: the same tree, worked out the same number of times.
enum Expr { Num(i32), Var(usize), Op(Box<Expr>, Box<Expr>, fn(i32, i32) -> i32) }
fn add(a: i32, b: i32) -> i32 { a.wrapping_add(b) }
fn sub(a: i32, b: i32) -> i32 { a.wrapping_sub(b) }
fn mul(a: i32, b: i32) -> i32 { a.wrapping_mul(b) }
fn div(a: i32, b: i32) -> i32 { if b == 0 || b == -1 { 0 } else { a / b } }
static SIGNS: [(u8, i32, fn(i32, i32) -> i32); 4] = [(b'+', 1, add), (b'-', 1, sub), (b'*', 2, mul), (b'/', 2, div)];
struct Reader { s: &'static [u8], at: usize }
fn next(r: &mut Reader) -> u8 { while r.s[r.at] == b' ' { r.at += 1; } r.s[r.at] }
fn one(r: &mut Reader) -> Box<Expr> {
    let mut c = next(r);
    if c == b'(' { r.at += 1; let e = parse(r, 0); if next(r) == b')' { r.at += 1; } return e; }
    if c >= b'a' && c <= b'z' { r.at += 1; return Box::new(Expr::Var((c - b'a') as usize)); }
    let mut n = 0i32; while c >= b'0' && c <= b'9' { n = n * 10 + (c - b'0') as i32; r.at += 1; c = r.s[r.at]; }
    Box::new(Expr::Num(n))
}
fn parse(r: &mut Reader, level: i32) -> Box<Expr> {
    let mut left = one(r);
    loop {
        let c = next(r); let mut i = 0; while i < SIGNS.len() && SIGNS[i].0 != c { i += 1; }
        if i == SIGNS.len() || SIGNS[i].1 <= level { return left; }
        r.at += 1; let right = parse(r, SIGNS[i].1); left = Box::new(Expr::Op(left, right, SIGNS[i].2));
    }
}
fn work(e: &Expr, v: &[i32; 26]) -> i32 { match e { Expr::Num(n) => *n, Expr::Var(i) => v[*i], Expr::Op(a, b, f) => { let x = work(a, v); let y = work(b, v); f(x, y) } } }
fn main() {
    let mut r = Reader { s: b"(a + 3) * (b - 2) + a * a / (c + 1) - 7 * (d + 2 * (a + b))\0", at: 0 };
    let e = parse(&mut r, 0); let mut v = [0i32; 26]; let mut sum = 0u32;
    for i in 0..6000000i32 { v[0] = i & 255; v[1] = i >> 3 & 63; v[2] = i & 7; v[3] = i % 11; sum = sum.wrapping_mul(31).wrapping_add(work(&e, &v) as u32); }
    println!("{}", sum);
}

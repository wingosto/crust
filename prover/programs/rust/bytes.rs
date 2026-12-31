// bytes.c, line by line, in safe Rust.
static DIGITS: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
fn encode(s: &[u8], d: &mut [u8]) -> usize {
    let (mut k, mut i) = (0, 0);
    while i + 2 < s.len() && k + 4 <= d.len() { let x = (s[i] as u32) << 16 | (s[i + 1] as u32) << 8 | s[i + 2] as u32; d[k] = DIGITS[(x >> 18 & 63) as usize]; d[k + 1] = DIGITS[(x >> 12 & 63) as usize]; d[k + 2] = DIGITS[(x >> 6 & 63) as usize]; d[k + 3] = DIGITS[(x & 63) as usize]; k += 4; i += 3; }
    k
}
fn decode(s: &[u8], d: &mut [u8]) -> usize {
    let mut back = [0u8; 256]; for i in 0..64 { back[DIGITS[i] as usize] = i as u8; }
    let (mut k, mut i) = (0, 0);
    while i + 3 < s.len() && k + 3 <= d.len() { let x = (back[s[i] as usize] as u32) << 18 | (back[s[i + 1] as usize] as u32) << 12 | (back[s[i + 2] as usize] as u32) << 6 | back[s[i + 3] as usize] as u32; d[k] = (x >> 16) as u8; d[k + 1] = (x >> 8) as u8; d[k + 2] = x as u8; k += 3; i += 4; }
    k
}
fn adler(p: &[u8]) -> u32 { let (mut a, mut b) = (1u32, 0u32); for c in p { a = (a + *c as u32) % 65521; b = (b + a) % 65521; } b << 16 | a }
fn primes(v: &mut [u8]) -> i32 { let n = v.len(); let mut c = 0; for i in 0..n { v[i] = 0; } for i in 2..n { if v[i] == 0 { c += 1; let mut j = i * i; while j < n { v[j] = 1; j += i; } } } c }
fn main() {
    let n: usize = if std::env::args().count() > 1 { 3000 } else { 12000000 }; let m = n / 3 * 4; let mut a = vec![0u8; n]; let mut b = vec![0u8; n]; let mut t = vec![0u8; m];
    let mut r = 9u32; for i in 0..n { r = r.wrapping_mul(1103515245).wrapping_add(12345); a[i] = (r >> 16) as u8; }
    let e = encode(&a, &mut t); let k = decode(&t[..e], &mut b); let x = adler(&a); let y = adler(&b[..k]); println!("{} {} {}", x, y, primes(&mut b));
}

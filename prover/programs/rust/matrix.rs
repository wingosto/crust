// matrix.c in safe Rust: a row at a time there too.
fn add_row(c: &mut [f64], b: &[f64], x: f64) { for (o, y) in c.iter_mut().zip(b) { *o += x * y; } }
fn mul(a: &[f64], b: &[f64], c: &mut [f64], n: usize) { for i in 0..n { for k in 0..n { add_row(&mut c[i * n..(i + 1) * n], &b[k * n..(k + 1) * n], a[i * n + k]); } } }
fn smooth_row(up: &[f64], a: &[f64], down: &[f64], b: &mut [f64]) {
    let n = b.len(); let (up, a, down) = (&up[..n], &a[..n], &down[..n]);
    for j in 1..n - 1 { b[j] = (a[j - 1] + a[j + 1] + up[j] + down[j]) * 0.25; }
}
fn smooth(a: &[f64], b: &mut [f64], n: usize) { for i in 1..n - 1 { smooth_row(&a[(i - 1) * n..i * n], &a[i * n..(i + 1) * n], &a[(i + 1) * n..(i + 2) * n], &mut b[i * n..(i + 1) * n]); } }
fn main() {
    let n: usize = if std::env::args().count() > 1 { 20 } else { 700 };
    let mut a: Vec<f64> = (0..n * n).map(|i| (i % 7) as f64).collect(); let b: Vec<f64> = (0..n * n).map(|i| (i % 5) as f64).collect(); let mut c = vec![0.0f64; n * n];
    mul(&a, &b, &mut c, n);
    for _ in 0..40 { smooth(&c, &mut a, n); smooth(&a, &mut c, n); }
    let mut s = 0.0; for x in &c { s += x; }
    println!("{:.3}", s);
}

// matrix_simple.c, line by line, in safe Rust.
fn mul(a: &[f64], b: &[f64], c: &mut [f64], n: usize) {
    for i in 0..n { for k in 0..n { let x = a[i * n + k]; for j in 0..n { c[i * n + j] += x * b[k * n + j]; } } }
}
fn smooth(a: &[f64], b: &mut [f64], n: usize) {
    for i in 1..n - 1 { for j in 1..n - 1 { b[i * n + j] = (a[i * n + j - 1] + a[i * n + j + 1] + a[(i - 1) * n + j] + a[(i + 1) * n + j]) * 0.25; } }
}
fn main() {
    let n: usize = if std::env::args().count() > 1 { 20 } else { 700 };
    let mut a: Vec<f64> = (0..n * n).map(|i| (i % 7) as f64).collect();
    let b: Vec<f64> = (0..n * n).map(|i| (i % 5) as f64).collect();
    let mut c = vec![0.0f64; n * n];
    mul(&a, &b, &mut c, n);
    for _ in 0..40 { smooth(&c, &mut a, n); smooth(&a, &mut c, n); }
    let mut s = 0.0; for i in 0..n * n { s += c[i]; }
    println!("{:.3}", s);
}

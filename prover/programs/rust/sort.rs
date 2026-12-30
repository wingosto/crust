// sort.c, line by line, in safe Rust.
fn quick(v: &mut [i32]) {
    let n = v.len();
    if n < 16 { let mut i = 1; while i < n { let x = v[i]; let mut j = i; while j > 0 && v[j - 1] > x { v[j] = v[j - 1]; j -= 1; } v[j] = x; i += 1; } return; }
    let p = v[n / 2]; let mut i = 0; let mut j = n - 1;
    loop { while v[i] < p { i += 1; } while v[j] > p { j -= 1; } if i >= j { break; } let t = v[i]; v[i] = v[j]; v[j] = t; i += 1; j -= 1; }
    let (l, r) = v.split_at_mut(i); quick(l); quick(r);
}
fn sift(v: &mut [i32], mut i: usize, n: usize) {
    loop { let mut k = 2 * i + 1; if k >= n { return; } if k + 1 < n && v[k + 1] > v[k] { k += 1; } if v[i] >= v[k] { return; } let t = v[i]; v[i] = v[k]; v[k] = t; i = k; }
}
fn heap(v: &mut [i32], n: usize) {
    let mut i = n / 2; while i > 0 { sift(v, i - 1, n); i -= 1; }
    let mut e = n; while e > 1 { let t = v[0]; v[0] = v[e - 1]; v[e - 1] = t; sift(v, 0, e - 1); e -= 1; }
}
fn fill(v: &mut [i32], n: usize) { let mut r: u32 = 7; for i in 0..n { r = r.wrapping_mul(1103515245).wrapping_add(12345); v[i] = (r >> 8) as i32; } }
fn sorted(v: &[i32], n: usize) -> i32 { for i in 1..n { if v[i - 1] > v[i] { return 0; } } 1 }
fn main() {
    let n: usize = if std::env::args().count() > 1 { 1000 } else { 3000000 };
    let mut v = vec![0i32; n];
    fill(&mut v, n); quick(&mut v); let a = sorted(&v, n); let x = v[n / 3];
    fill(&mut v, n / 2); heap(&mut v, n / 2); println!("{} {} {}", a, sorted(&v, n / 2), x);
}

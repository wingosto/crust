use std::sync::atomic::{AtomicUsize, Ordering::SeqCst}; use std::sync::Mutex; use std::thread;
fn main() {
    let (n, step) = (1000usize, 20usize);
    let a: Vec<f64> = (0..n * n).map(|i| (i % 7) as f64).collect(); let b: Vec<f64> = (0..n * n).map(|i| (i % 5) as f64).collect(); let mut c = vec![0f64; n * n];
    { let parts: Vec<Mutex<(usize, &mut [f64])>> = c.chunks_mut(step * n).enumerate().map(Mutex::new).collect(); let next = AtomicUsize::new(0);
      thread::scope(|t| { for _ in 0..thread::available_parallelism().unwrap().get() { t.spawn(|| loop {
        let q = next.fetch_add(1, SeqCst); if q >= parts.len() { return; }
        let mut g = parts[q].lock().unwrap(); let first = g.0 * step; let c = &mut *g.1;
        for i in 0..step { for k in 0..n { let x = a[(first + i) * n + k]; for (o, y) in c[i * n..(i + 1) * n].iter_mut().zip(&b[k * n..(k + 1) * n]) { *o += x * y; } } }
      }); } }); }
    println!("{:.0}", c.iter().sum::<f64>());
}

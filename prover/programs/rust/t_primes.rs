use std::sync::atomic::{AtomicI32, Ordering::SeqCst}; use std::sync::Mutex; use std::thread;
fn prime(n: i32) -> bool { if n < 2 { return false; } let mut d = 2; while d * d <= n { if n % d == 0 { return false; } d += 1; } true }
fn main() {
    let end = 6000000; let next = AtomicI32::new(0); let m = Mutex::new((0i64, [0i64; 10]));
    thread::scope(|t| { for _ in 0..16 { t.spawn(|| loop {
        let from = next.fetch_add(1000, SeqCst); if from >= end { return; }
        let mut n = from; while n < from + 1000 && n < end { if prime(n) { let mut g = m.lock().unwrap(); g.0 += 1; g.1[(n % 10) as usize] += 1; } n += 1; }
    }); } });
    let g = m.lock().unwrap(); println!("{} {}", g.0, g.1[7]);
}

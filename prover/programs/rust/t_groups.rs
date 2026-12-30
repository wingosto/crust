use std::sync::{Mutex, atomic::{AtomicUsize, Ordering}};
use std::thread;
const GROUPS: usize = 1024;
const JOBS: usize = 64;
const EACH: usize = 125000;

fn work(g: &[Mutex<Vec<u32>>], seed: u32) {
    let mut x = seed;
    for _ in 0..EACH {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        g[x as usize % GROUPS].lock().unwrap().push(x);
    }
}

fn main() {
    let g: Vec<Mutex<Vec<u32>>> = (0..GROUPS).map(|_| Mutex::new(Vec::new())).collect();
    let next = AtomicUsize::new(0);
    let cores = thread::available_parallelism().map(|n| n.get()).unwrap_or(1);
    thread::scope(|s| {
        for _ in 0..cores {
            s.spawn(|| loop {
                let i = next.fetch_add(1, Ordering::SeqCst);
                if i >= JOBS { break; }
                work(&g, (i as u32) * 7919 + 1);
            });
        }
    });
    let (mut all, mut most, mut sum) = (0usize, 0usize, 0u64);
    for k in g {
        let l = k.into_inner().unwrap();
        all += l.len();
        most = most.max(l.len());
        for q in &l { sum += *q as u64; }
    }
    println!("{} {} {}", all, most, sum);
}

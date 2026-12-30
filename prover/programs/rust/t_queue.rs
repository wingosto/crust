use std::sync::{Condvar, Mutex};
use std::thread;
const ROOM: usize = 64;
const MAKERS: usize = 4;
const JOBS: usize = 12;
const NUMBERS: usize = 250000;
struct Ring { v: [u32; ROOM], from: usize, n: usize, open: usize }
struct Shared { m: Mutex<Ring>, more: Condvar, room: Condvar }

fn make(s: &Shared, mut x: u32) {
    for _ in 0..NUMBERS {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        let mut q = s.m.lock().unwrap();
        while q.n == ROOM { q = s.room.wait(q).unwrap(); }
        let at = (q.from + q.n) % ROOM;
        q.v[at] = x; q.n += 1;
        drop(q);
        s.more.notify_one();
    }
    s.m.lock().unwrap().open -= 1;
    s.more.notify_all();
}
fn take(s: &Shared) -> u64 {
    let mut sum = 0u64;
    loop {
        let mut q = s.m.lock().unwrap();
        while q.n == 0 && q.open > 0 { q = s.more.wait(q).unwrap(); }
        if q.n == 0 { return sum; }
        let x = q.v[q.from % ROOM];
        q.from = (q.from + 1) % ROOM; q.n -= 1;
        drop(q);
        s.room.notify_one();
        sum += x as u64;
    }
}
fn main() {
    let s = Shared { m: Mutex::new(Ring { v: [0; ROOM], from: 0, n: 0, open: MAKERS }), more: Condvar::new(), room: Condvar::new() };
    let sum: u64 = thread::scope(|t| {
        let h: Vec<_> = (0..JOBS).map(|i| { let s = &s; t.spawn(move || if i < MAKERS { make(s, i as u32 * 7919 + 1); 0 } else { take(s) }) }).collect();
        h.into_iter().map(|x| x.join().unwrap()).sum()
    });
    println!("{}", sum);
}

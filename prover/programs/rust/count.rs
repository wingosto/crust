// count.c in safe Rust: the same hash map, each key its own piece of memory, and the file read byte by byte through a buffer.
use std::fs::File; use std::io::{BufReader, BufWriter, Read, Seek, SeekFrom, Write};
#[derive(Default)]
struct Entry { key: Option<Box<[u8]>>, count: i32 }
struct Map { e: Vec<Entry>, n: usize }
fn hash(s: &[u8]) -> usize { let mut h = 1469598103934665603u64; for c in s { h = (h ^ *c as u64).wrapping_mul(1099511628211); } h as usize }
fn find(e: &[Entry], key: &[u8]) -> usize {
    let mut i = hash(key) & (e.len() - 1);
    loop { match &e[i].key { Some(k) if **k != *key => i = (i + 1) & (e.len() - 1), _ => return i } }
}
fn grow(m: &mut Map) {
    let cap = if m.e.is_empty() { 16 } else { m.e.len() * 2 }; let mut e: Vec<Entry> = (0..cap).map(|_| Entry::default()).collect();
    for x in std::mem::take(&mut m.e) { let j = match &x.key { Some(k) => find(&e, k), None => continue }; e[j] = x; }
    m.e = e;
}
fn add(m: &mut Map, word: &[u8]) {
    if m.n * 2 >= m.e.len() { grow(m); }
    let i = find(&m.e, word);
    if m.e[i].key.is_none() { m.e[i] = Entry { key: Some(word.into()), count: 0 }; m.n += 1; }
    m.e[i].count += 1;
}
fn read_words(m: &mut Map, f: &mut File) {
    let mut word = [0u8; 32]; let mut n = 0;
    for c in BufReader::new(f).bytes() {
        let c = c.expect("cannot read");
        if c.is_ascii_alphabetic() { if n + 1 < word.len() { word[n] = c.to_ascii_lowercase(); n += 1; } } else if n > 0 { add(m, &word[..n]); n = 0; }
    }
    if n > 0 { add(m, &word[..n]); }
}
fn make(path: &str) {
    let part = ["al", "be", "cor", "du", "en", "fi", "gam", "ho"]; let mut f = BufWriter::new(File::create(path).expect("cannot write")); let mut x = 12345u32;
    for i in 0..400000 { x = x.wrapping_mul(1103515245).wrapping_add(12345); let p = |k: u32| part[(x >> k & 7) as usize]; write!(f, "{}{}{}{}", p(16), p(20), p(24), if i % 12 == 11 { '\n' } else { ' ' }).expect("cannot write"); }
    f.flush().expect("cannot write");
}
fn main() {
    let arg = std::env::args().nth(1); let own = arg.is_none(); let path = arg.unwrap_or("count_words.tmp".to_string()); if own { make(&path); }
    let mut f = File::open(&path).expect("cannot read"); let mut m = Map { e: Vec::new(), n: 0 };
    for _ in 0..5 { f.seek(SeekFrom::Start(0)).expect("cannot read"); read_words(&mut m, &mut f); }
    drop(f); if own { let _ = std::fs::remove_file(&path); }
    let (mut best, mut at, mut total) = (0, 0, 0i64);
    for (i, x) in m.e.iter().enumerate() { total += x.count as i64; if x.count > best { best = x.count; at = i; } }
    if let Some(k) = m.e.get(at).and_then(|x| x.key.as_ref()) { println!("{} words, {} in all, most often {} ({})", m.n, total, String::from_utf8_lossy(k), best); }
}

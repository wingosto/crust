// words.c in safe Rust: the same hash table.
#[derive(Clone, Copy, Default)]
struct Slot { word: [u8; 16], count: u32 }
struct Map { v: Vec<Slot>, n: usize }
fn hash(s: &[u8]) -> u32 { let mut h = 2166136261u32; for c in s { h = (h ^ *c as u32).wrapping_mul(16777619); } h }
fn find(v: &[Slot], w: &[u8; 16], n: usize) -> usize {
    let mut i = hash(&w[..n]) as usize & (v.len() - 1);
    while v[i].count != 0 && v[i].word != *w { i = (i + 1) & (v.len() - 1); }
    i
}
fn grow(m: &mut Map) {
    let cap = if m.v.is_empty() { 64 } else { m.v.len() * 2 }; let mut v = vec![Slot::default(); cap];
    for s in &m.v { if s.count != 0 { let len = s.word.iter().position(|c| *c == 0).unwrap_or(16); if len < 16 { let k = find(&v, &s.word, len); v[k] = *s; } } }
    m.v = v;
}
fn add(m: &mut Map, s: &[u8]) {
    let mut w = [0u8; 16]; w[..s.len()].copy_from_slice(s);
    if m.n * 2 >= m.v.len() { grow(m); }
    let i = find(&m.v, &w, s.len()); let p = &mut m.v[i];
    if p.count == 0 { p.word = w; m.n += 1; }
    p.count = p.count.wrapping_add(1);
}
fn main() {
    let size: usize = if std::env::args().count() > 1 { 1000 } else { 60000000 }; let mut text = vec![0u8; size]; let mut len = 0;
    let mut r = 1u32;
    while len + 12 < size { r = r.wrapping_mul(1103515245).wrapping_add(12345); let mut k = (r >> 16) % 20000; for _ in 0..4 { text[len] = b'a' + (k % 13) as u8; len += 1; k /= 13; } text[len] = b' '; len += 1; }
    let mut m = Map { v: Vec::new(), n: 0 }; let mut start = 0;
    for i in 0..len { if text[i] == b' ' { if i - start < 16 { add(&mut m, &text[start..i]); } start = i + 1; } }
    let mut s = 0u64; for x in &m.v { s = s.wrapping_mul(31).wrapping_add(x.count as u64); }
    println!("{} words, {}", m.n, s);
}

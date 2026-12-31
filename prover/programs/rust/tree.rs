// tree.c in safe Rust: the same tree and list.
struct Tree { key: i32, n: i32, l: Option<Box<Tree>>, r: Option<Box<Tree>> }
struct Item { key: i32, next: Option<Box<Item>> }
fn insert(t: &mut Option<Box<Tree>>, key: i32) {
    match t {
        None => *t = Some(Box::new(Tree { key, n: 1, l: None, r: None })),
        Some(x) => if key < x.key { insert(&mut x.l, key) } else if key > x.key { insert(&mut x.r, key) } else { x.n += 1 },
    }
}
fn count(mut t: &Option<Box<Tree>>, key: i32) -> i32 { while let Some(x) = t { if key == x.key { return x.n; } t = if key < x.key { &x.l } else { &x.r }; } 0 }
fn main() {
    let n = if std::env::args().count() > 1 { 100 } else { 400000 }; let mut t = None; let mut h: Option<Box<Item>> = None; let mut r = 3u32; let mut s = 0i64;
    for _ in 0..n { r = r.wrapping_mul(1103515245).wrapping_add(12345); let k = ((r >> 12) % 200000) as i32; insert(&mut t, k); h = Some(Box::new(Item { key: k, next: h })); }
    let mut i = &h; while let Some(x) = i { s += count(&t, x.key) as i64 * (x.key % 9) as i64; i = &x.next; }
    while let Some(mut x) = h { h = x.next.take(); }
    drop(t); println!("{}", s);
}

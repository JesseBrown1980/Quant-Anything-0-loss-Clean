#![forbid(unsafe_code)]
use std::{fs, io::{self, Write}, path::{Path, PathBuf}};
const CELLS: usize = 1 << 20;
const BLOCK: usize = 4096;
const CHECKPOINTS: [usize; 4] = [0,59049,177147,531441];
struct State { history: u32, phase: u8 }
impl State {
    fn new() -> Self { Self { history: 0, phase: 0 } }
    fn index(&self, node: usize) -> usize {
        let mut h = ((u64::from(self.history) << 8) | node as u64) * 3 + u64::from(self.phase);
        h = h.wrapping_mul(0x9e3779b97f4a7c15);
        h ^= h >> 29; h = h.wrapping_mul(0xbf58476d1ce4e5b9);
        ((h ^ (h >> 32)) as usize) & (CELLS - 1)
    }
    fn bit(&mut self, b: u16) { self.phase = (self.phase + if b == 1 {1} else {2}) % 3; }
    fn byte(&mut self, b: u8) { self.history = (self.history << 8) | u32::from(b); }
}
fn learn(p: u16, bit: u16) -> u16 {
    let p = i32::from(p);
    let err = i32::from(bit) * 65536 - p;
    let d = err / 32;
    (p + if d == 0 {err.signum()} else {d}).clamp(1,65534) as u16
}
fn exchange(a: u16, b: u16) -> u16 {
    ((7 * u32::from(a) + u32::from(b) + 4) / 8) as u16
}
fn load(path: &Path) -> Vec<u16> {
    let b = fs::read(path).expect("prior");
    assert_eq!(b.len(), 9+2*CELLS);
    assert_eq!(&b[..9], b"TRIDST01\x01");
    let v: Vec<u16> = b[9..].chunks_exact(2).map(|p| u16::from_le_bytes([p[0],p[1]])).collect();
    assert!(v.iter().all(|&p| p > 0 && p < 65535)); v
}
fn freeze(path: &Path, bank: &[u16]) -> io::Result<()> {
    let mut w = io::BufWriter::new(fs::File::create(path)?);
    w.write_all(b"TRIDST01\x01")?;
    for p in bank { w.write_all(&p.to_le_bytes())?; }
    w.flush()
}
fn main() -> io::Result<()> {
    let a: Vec<String> = std::env::args().collect();
    assert_eq!(a.len(),5,"train.bin initial.prior seats/ checkpoints/");
    let raw = fs::read(&a[1])?; assert!(!raw.is_empty());
    let mut omega = load(Path::new(&a[2])); let mut control = omega.clone();
    let mut paths: Vec<PathBuf> = fs::read_dir(&a[3])?.map(|x| x.map(|e| e.path().join("prior"))).collect::<Result<_,_>>()?;
    paths.retain(|p| p.is_file()); paths.sort(); assert_eq!(paths.len(),30);
    let mut seats: Vec<Vec<u16>> = paths.iter().map(|p| load(p)).collect();
    let out = Path::new(&a[4]); fs::create_dir_all(out)?;
    let blocks = raw.len().div_ceil(BLOCK);
    let mode = std::env::var("TRADE_ORDER").expect("TRADE_ORDER");
    let mut stride = match mode.as_str() { "quarter" => blocks/4+1, "fifth" => blocks/5+1, "shuffle" => 1, _ => panic!("bad order") };
    fn gcd(mut a: usize, mut b: usize) -> usize { while b != 0 { let r = a % b; a = b; b = r; } a }
    while gcd(stride,blocks) != 1 {stride += 1;}
    println!("SCHEDULE|order={mode}|blocks={blocks}|stride={stride}|lag2_shift={}|lag3_shift={}|lag4_shift={}|lag5_shift={}",2*stride%blocks,3*stride%blocks,4*stride%blocks,5*stride%blocks);
    let mut permutation: Vec<usize> = (0..blocks).collect();
    let mut rng=0x9e3779b97f4a7c15u64;
    let mut state = State::new();
    let mut wave = io::BufWriter::new(fs::File::create(out.join("wave.bin"))?);
    let mut probes = io::BufWriter::new(fs::File::create(out.join("probes.bin"))?);
    let mut checkpoint = 0usize;
    let max = *CHECKPOINTS.last().unwrap();
    for trade in 0..=max {
        if trade == CHECKPOINTS[checkpoint] {
            freeze(&out.join(format!("omega-{trade}.prior")), &omega)?;
            freeze(&out.join(format!("noexchange-{trade}.prior")), &control)?;
            println!("TRADE_CHECKPOINT|trades={trade}|training_bytes={}|full_sweeps={}|training_only_seats=30|bank_bytes={}|json=0", trade*BLOCK, trade*BLOCK/raw.len(),9+2*CELLS);
            checkpoint+=1;
            if trade==max {break;}
        }
        let seat = &mut seats[trade % paths.len()];
        let mut net = [0i64; 6];
        let sweep = trade / blocks;
        let position = trade % blocks;
        if mode=="shuffle" && position==0 {
            for j in (1..blocks).rev() {
                rng^=rng<<13; rng^=rng>>7; rng^=rng<<17;
                permutation.swap(j,(rng % (j as u64+1)) as usize);
            }
        }
        let block=if mode=="shuffle" {permutation[position]} else {(position*stride+sweep*131)%blocks};
        let mut offset = block*BLOCK;
        // Reset context at training block boundaries, identical in both arms.
        state.history = 0; state.phase = 0;
        for _ in 0..BLOCK {
            let byte=raw[offset]; offset+=1; if offset==raw.len(){offset=0;}
            let mut node=1usize;
            for j in (0..8).rev() {
                let bit=u16::from((byte>>j)&1); let i=state.index(node);
                let a=omega[i]; let b=seat[i];
                let x=exchange(a,b);
                let old_control=control[i];
                omega[i]=learn(x,bit);
                seat[i]=learn(exchange(b,a),bit);
                control[i]=learn(old_control,bit);
                let d=i64::from(omega[i])-i64::from(a);
                let e=i64::from(control[i])-i64::from(old_control);
                let f=i64::from(x)-i64::from(a);
                net[0]+=d; net[1]+=d.abs();
                net[2]+=e; net[3]+=e.abs();
                net[4]+=f; net[5]+=f.abs();
                state.bit(bit); node=2*node+usize::from(bit);
            }
            state.byte(byte);
        }
        for x in net { wave.write_all(&x.to_le_bytes())?; }
        if trade % 27 == 0 {
            for j in 0..27 { let i=(j*38873+104729)%CELLS; probes.write_all(&omega[i].to_le_bytes())?; probes.write_all(&control[i].to_le_bytes())?; }
        }
    }
    wave.flush()?; probes.flush()?;
    freeze(&out.join("cold.prior"),&vec![32768;CELLS])?;
    assert_eq!(checkpoint,CHECKPOINTS.len()); Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn bounded() {
        for p in [1,2,32768,65533,65534] {
            for q in [1,32768,65534] {
                for b in [0,1] { assert!((1..=65534).contains(&learn(exchange(p,q),b))); }
            }
            assert_eq!(exchange(p,p),p);
        }
    }
    #[test] fn shared_state() {
        let mut a=State::new(); let mut b=State::new();
        for byte in 0..=255u8 {
            let mut node=1usize;
            for j in (0..8).rev() {
                assert_eq!(a.index(node),b.index(node));
                let bit=u16::from((byte>>j)&1); a.bit(bit); b.bit(bit); node=2*node+usize::from(bit);
            }
            a.byte(byte); b.byte(byte);
        }
    }
}

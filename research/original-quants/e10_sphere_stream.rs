#![forbid(unsafe_code)]
// Integer port of original mythos_vs_wikipedia cube accumulation; no claim of inverse.
// 20 aligned logical partitions, single streamed input, no original data persisted.
use std::io::{self,Read,Write};
const CELLS:usize=64*64*64;
const TOTAL:u64=10_000_000_000;
fn sizes()->[u64;20] {
    let units=TOTAL/105; let mut a=[0;20];
    for (i,n) in a.iter_mut().enumerate(){*n=(units/20+u64::from((i as u64)<units%20))*105;}
    a[19]+=TOTAL%105;a
}
fn main()->io::Result<()> {
    let mut src=io::stdin().lock();let mut out=io::stdout().lock();
    let mut buf=vec![0u8;3*1024*1024];let mut whole=vec![0u64;CELLS];
    for (i,n) in sizes().into_iter().enumerate() {
        let mut remaining=n;let mut cube=vec![0u64;CELLS];let mut count=0u64;
        while remaining>=3 {
            let k=(remaining/3*3).min(buf.len() as u64) as usize;
            src.read_exact(&mut buf[..k])?;
            for t in buf[..k].chunks_exact(3) {
                let x=usize::from(t[0]>>2);let y=usize::from(t[1]>>2);let z=usize::from(t[2]>>2);
                if z>x && z>y {cube[x*4096+y*64+z]+=1;count+=1;}
            }
            remaining-=k as u64;
        }
        let mut tail=[0u8;2];src.read_exact(&mut tail[..remaining as usize])?;
        for (a,b) in whole.iter_mut().zip(&cube){*a+=*b;}
        for x in cube{out.write_all(&x.to_le_bytes())?;}
        eprintln!("E10_LEAF|id={i}|bytes={n}|triples={}|tail={remaining}|selected={count}",n/3);
    }
    let mut extra=[0u8;1];if src.read(&mut extra)?!=0{return Err(io::Error::other("extra source bytes"));}
    // Original global tau=2 is applied after summing, never per leaf.
    for x in whole{out.write_all(&(if x>=2{x}else{0}).to_le_bytes())?;}
    out.flush()
}

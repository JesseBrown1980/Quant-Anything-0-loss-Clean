#![forbid(unsafe_code)]
use std::collections::BTreeMap;
use std::fs::File;
use std::io::{self, BufReader, BufWriter, Read, Write};
const N: usize = 6 * 65536;
const MAGIC: &[u8; 8] = b"OMGF6701";
fn bad() -> io::Error { io::Error::new(io::ErrorKind::InvalidData, "omega frame invariant") }
fn need(ok: bool) -> io::Result<()> { if ok { Ok(()) } else { Err(bad()) } }
fn put(v: &mut Vec<u8>, mut x: usize) {
    while x >= 128 { v.push((x as u8) | 128); x >>= 7; }
    v.push(x as u8);
}
fn get(v: &[u8], i: &mut usize) -> io::Result<usize> {
    let mut x = 0usize;
    for s in (0..35).step_by(7) {
        let b = *v.get(*i).ok_or_else(bad)?; *i += 1;
        x |= usize::from(b & 127) << s;
        if b < 128 { return Ok(x); }
    }
    Err(bad())
}
fn width(mut x: usize) -> usize { let mut n=1; while x >= 128 { x >>= 7; n+=1; } n }
fn key(b: &[u8]) -> [u8;6] { let mut a=[0;6]; a.copy_from_slice(b); a.sort_unstable(); a }
fn rank(a: &[u8;6], b: &[u8]) -> io::Result<u16> {
    let mut rest=a.to_vec(); let mut r=0usize;
    for &x in b {
        let j=rest.iter().position(|&y|y==x).ok_or_else(bad)?;
        r=r*rest.len()+j; rest.remove(j);
    }
    Ok(r as u16)
}
fn unrank(a: &[u8;6], mut r: usize) -> io::Result<[u8;6]> {
    need(r<720)?; let mut d=[0;6];
    for (i,x) in d.iter_mut().enumerate().rev() { *x=r%(6-i); r/=6-i; }
    let mut rest=a.to_vec(); let mut b=[0;6];
    for (x,j) in b.iter_mut().zip(d) { *x=rest.remove(j); }
    Ok(b)
}
fn pack(raw: &[u8]) -> io::Result<(u8,Vec<u8>)> {
    let mut groups: BTreeMap<[u8;6],Vec<usize>>=BTreeMap::new();
    for (i,b) in raw.chunks_exact(6).enumerate() { groups.entry(key(b)).or_default().push(i); }
    let mut out=Vec::new(); let mut marked=vec![false;raw.len()/6]; let mut count=0;
    for (a,positions) in groups {
        if positions.len()<2 { continue; }
        let mut prev=0;
        let mut cost=width(positions.len())+6;
        for &p in &positions { cost+=width(p-prev)+2; prev=p; }
        if cost>=positions.len()*6 { continue; }
        count+=1; put(&mut out,positions.len()); out.extend(a); prev=0;
        for p in positions {
            put(&mut out,p-prev); prev=p; marked[p]=true;
            out.extend(rank(&a,&raw[6*p..6*p+6])?.to_le_bytes());
        }
    }
    let mut result=Vec::new(); put(&mut result,count); result.extend(out);
    for (i,b) in raw.chunks_exact(6).enumerate() { if !marked[i] { result.extend(b); } }
    result.extend(&raw[6*marked.len()..]);
    if result.len()<raw.len() { Ok((1,result)) } else { Ok((0,raw.to_vec())) }
}
fn unpack(mode:u8, p:&[u8], n:usize) -> io::Result<Vec<u8>> {
    need(n<=N)?;
    if mode==0 { need(p.len()==n)?; return Ok(p.to_vec()); }
    need(mode==1)?;
    let mut i=0; let count=get(p,&mut i)?; let mut raw=vec![0;n]; let mut marked=vec![false;n/6];
    need(count<=marked.len())?;
    for _ in 0..count {
        let m=get(p,&mut i)?; need(m>=2 && m<=marked.len() && i+6<=p.len())?;
        let mut a=[0;6]; a.copy_from_slice(&p[i..i+6]); i+=6; need(a.windows(2).all(|w|w[0]<=w[1]))?;
        let mut pos=0usize;
        for _ in 0..m {
            let delta=get(p,&mut i)?; pos=pos.checked_add(delta).ok_or_else(bad)?;
            need(pos<marked.len() && !marked[pos] && i+2<=p.len())?;
            let r=u16::from_le_bytes([p[i],p[i+1]]) as usize; i+=2;
            raw[6*pos..6*pos+6].copy_from_slice(&unrank(&a,r)?); marked[pos]=true;
        }
    }
    for (j,&seen) in marked.iter().enumerate() {
        if !seen { need(i+6<=p.len())?; raw[6*j..6*j+6].copy_from_slice(&p[i..i+6]); i+=6; }
    }
    let tail=n%6; need(i+tail==p.len())?; raw[n-tail..].copy_from_slice(&p[i..]); Ok(raw)
}
fn encode(input:&str,output:&str)->io::Result<()> {
    let mut r=BufReader::new(File::open(input)?); let mut w=BufWriter::new(File::create(output)?);
    w.write_all(MAGIC)?; let mut raw=vec![0;N];
    loop {
        let mut n=0;
        while n<N { let k=r.read(&mut raw[n..])?; if k==0 {break;} n+=k; }
        if n==0 {break;}
        let (mode,p)=pack(&raw[..n])?;
        w.write_all(&[mode])?; w.write_all(&(n as u32).to_le_bytes())?; w.write_all(&(p.len() as u32).to_le_bytes())?; w.write_all(&p)?;
    }
    w.flush()
}
fn decode(input:&str,output:&str)->io::Result<()> {
    let mut r=BufReader::new(File::open(input)?); let mut w=BufWriter::new(File::create(output)?);
    let mut h=[0;8]; r.read_exact(&mut h)?; need(&h==MAGIC)?;
    loop {
        let mut mode=[0]; if r.read(&mut mode)?==0 {break;}
        r.read_exact(&mut h)?;
        let n=u32::from_le_bytes(h[..4].try_into().map_err(|_|bad())?) as usize;
        let len=u32::from_le_bytes(h[4..].try_into().map_err(|_|bad())?) as usize;
        need(n>0 && n<=N && len<=N)?;
        let mut p=vec![0;len]; r.read_exact(&mut p)?; w.write_all(&unpack(mode[0],&p,n)?)?;
    }
    w.flush()
}
fn main()->io::Result<()> {
    let a:Vec<String>=std::env::args().collect(); need(a.len()==4)?;
    match a[1].as_str() {"encode"=>encode(&a[2],&a[3]),"decode"=>decode(&a[2],&a[3]),_=>Err(bad())}
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn orbit_ranks() { let a=*b"ABCDEF"; for r in 0..720 { let b=unrank(&a,r).unwrap(); assert_eq!(rank(&a,&b).unwrap() as usize,r); } }
    #[test] fn roundtrip() { let mut raw=Vec::new(); for r in 0..720 {raw.extend(unrank(b"ABCDEF",r).unwrap());} raw.push(13); let (m,p)=pack(&raw).unwrap(); assert_eq!(m,1); assert_eq!(unpack(m,&p,raw.len()).unwrap(),raw); assert!(unpack(m,&p[..p.len()-1],raw.len()).is_err()); }
}

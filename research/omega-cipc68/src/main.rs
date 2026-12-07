#![forbid(unsafe_code)]
mod nested;
use std::collections::BTreeMap;
use std::fs::File;
use std::io::{self, BufReader, BufWriter, Read, Write};

const FLOORS: [usize; 4] = [16384, 4096, 1024, 256];
const FRAME: usize = 1 << 20;
const MAGIC: &[u8; 8] = b"OMGL6801";

fn invalid() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, "invalid glyph frame")
}
fn need(ok: bool) -> io::Result<()> {
    if ok { Ok(()) } else { Err(invalid()) }
}
fn put(out: &mut Vec<u8>, mut n: usize) {
    while n >= 128 {
        out.push((n as u8) | 128);
        n >>= 7;
    }
    out.push(n as u8);
}
fn get(data: &[u8], i: &mut usize) -> io::Result<usize> {
    let mut n = 0usize;
    for shift in (0..28).step_by(7) {
        let b = *data.get(*i).ok_or_else(invalid)?;
        *i += 1;
        n |= usize::from(b & 127) << shift;
        if b < 128 {
            need(shift == 0 || b != 0)?;
            return Ok(n);
        }
    }
    Err(invalid())
}
fn width(mut n: usize) -> usize {
    let mut w = 1;
    while n >= 128 { n >>= 7; w += 1; }
    w
}
fn family(w: &[u8]) -> Option<(Vec<u8>, u8)> {
    if !(4..=64).contains(&w.len()) { return None; }
    let mode = if w.iter().all(u8::is_ascii_lowercase) { 1 }
    else if w.iter().all(u8::is_ascii_uppercase) { 2 }
    else if w[0].is_ascii_uppercase() && w[1..].iter().all(u8::is_ascii_lowercase) { 3 }
    else { return None; };
    Some((w.to_ascii_lowercase(), mode))
}
fn spans(raw: &[u8]) -> impl Iterator<Item = (usize, usize, bool)> + '_ {
    let mut i = 0;
    std::iter::from_fn(move || {
        if i == raw.len() { return None; }
        let start = i;
        let alpha = raw[i].is_ascii_alphabetic();
        i += 1;
        while i < raw.len() && raw[i].is_ascii_alphabetic() == alpha { i += 1; }
        Some((start, i, alpha))
    })
}
fn candidates(raw: &[u8]) -> Vec<Vec<u8>> {
    let mut counts: BTreeMap<Vec<u8>, usize> = BTreeMap::new();
    for (a,b,alpha) in spans(raw) {
        if alpha {
            if let Some((k,_)) = family(&raw[a..b]) {
                *counts.entry(k).or_default() += 1;
            }
        }
    }
    let mut scored: Vec<_> = counts.into_iter().filter_map(|(k,n)| {
        let saved = n * k.len().saturating_sub(3);
        let charge = k.len() + width(k.len());
        if n >= 2 && saved > charge { Some((saved-charge,k)) } else { None }
    }).collect();
    scored.sort_unstable_by(|a,b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
    scored.into_iter().take(FLOORS[0]).map(|(_,k)| k).collect()
}
fn literal(out: &mut Vec<u8>, data: &[u8]) {
    if !data.is_empty() {
        out.push(0);
        put(out,data.len());
        out.extend_from_slice(data);
    }
}
fn coded(raw: &[u8], dict: &[Vec<u8>]) -> Vec<u8> {
    let ids: BTreeMap<&[u8],usize> = dict.iter().enumerate().map(|(i,k)|(k.as_slice(),i)).collect();
    let mut out = Vec::new();
    put(&mut out,dict.len());
    for k in dict { put(&mut out,k.len()); out.extend_from_slice(k); }
    let mut start = 0;
    for (a,b,alpha) in spans(raw) {
        if !alpha { continue; }
        if let Some((k,mode)) = family(&raw[a..b]) {
            if let Some(&id) = ids.get(k.as_slice()) {
                literal(&mut out,&raw[start..a]);
                out.push(mode);
                put(&mut out,id);
                start=b;
            }
        }
    }
    literal(&mut out,&raw[start..]);
    out
}
fn pack(raw: &[u8]) -> (u8,Vec<u8>) {
    let dict = candidates(raw);
    let mut best=(0,raw.to_vec());
    for (i,&cap) in FLOORS.iter().enumerate() {
        let payload=coded(raw,&dict[..cap.min(dict.len())]);
        if payload.len()<best.1.len() { best=((i+1) as u8,payload); }
    }
    best
}
fn unpack(mode:u8, p:&[u8], n:usize)->io::Result<Vec<u8>> {
    need(n>0 && n<=FRAME && p.len()<=n)?;
    if mode==0 { need(p.len()==n)?; return Ok(p.to_vec()); }
    let cap=*FLOORS.get(usize::from(mode)-1).ok_or_else(invalid)?;
    let mut i=0;
    let count=get(p,&mut i)?;
    need(count<=cap)?;
    let mut dict=Vec::with_capacity(count);
    let mut seen=std::collections::BTreeSet::new();
    for _ in 0..count {
        let len=get(p,&mut i)?;
        need((4..=64).contains(&len) && len<=p.len()-i)?;
        let word=&p[i..i+len];
        need(word.iter().all(u8::is_ascii_lowercase) && seen.insert(word))?;
        dict.push(word);
        i+=len;
    }
    let mut out=Vec::with_capacity(n);
    while i<p.len() {
        let op=p[i]; i+=1;
        let v=get(p,&mut i)?;
        match op {
            0 => {
                need(v>0 && v<=p.len()-i && v<=n-out.len())?;
                out.extend_from_slice(&p[i..i+v]); i+=v;
            }
            1..=3 => {
                let word=*dict.get(v).ok_or_else(invalid)?;
                need(word.len()<=n-out.len())?;
                let start=out.len();
                out.extend_from_slice(word);
                if op==2 { out[start..].make_ascii_uppercase(); }
                if op==3 { out[start].make_ascii_uppercase(); }
            }
            _=>return Err(invalid()),
        }
    }
    need(out.len()==n)?;
    Ok(out)
}
fn encode<R:Read,W:Write>(mut r:R,mut w:W)->io::Result<()> {
    w.write_all(MAGIC)?;
    let mut buf=vec![0;FRAME];
    loop {
        let mut n=0;
        while n<FRAME {
            let k=r.read(&mut buf[n..])?;
            if k==0 {break;} n+=k;
        }
        if n==0 {break;}
        let (mode,p)=pack(&buf[..n]);
        w.write_all(&[mode])?;
        w.write_all(&(n as u32).to_le_bytes())?;
        w.write_all(&(p.len() as u32).to_le_bytes())?;
        w.write_all(&p)?;
    }
    w.flush()
}
fn decode<R:Read,W:Write>(mut r:R,mut w:W)->io::Result<()> {
    let mut h=[0;8]; r.read_exact(&mut h)?; need(&h==MAGIC)?;
    loop {
        let mut mode=[0];
        if r.read(&mut mode)?==0 {break;}
        r.read_exact(&mut h)?;
        let n=u32::from_le_bytes(h[..4].try_into().map_err(|_|invalid())?) as usize;
        let len=u32::from_le_bytes(h[4..].try_into().map_err(|_|invalid())?) as usize;
        need(n>0 && n<=FRAME && len<=n)?;
        let mut p=vec![0;len]; r.read_exact(&mut p)?;
        w.write_all(&unpack(mode[0],&p,n)?)?;
    }
    w.flush()
}
fn main()->io::Result<()> {
    let args:Vec<_>=std::env::args().collect(); need(args.len()==4)?;
    let r=BufReader::new(File::open(&args[2])?);
    let w=BufWriter::new(File::create(&args[3])?);
    match args[1].as_str() {"encode"=>encode(r,w),"decode"=>decode(r,w),"encode-nested"=>nested::encode(r,w),"decode-nested"=>nested::decode(r,w),_=>Err(invalid())}
}
#[cfg(test)]
mod tests {
    use super::*;
    fn check(raw:&[u8]) {
        let mut p=Vec::new(); encode(raw,&mut p).unwrap();
        let mut out=Vec::new(); decode(p.as_slice(),&mut out).unwrap();
        assert_eq!(out,raw);
        let mut q=Vec::new(); encode(raw,&mut q).unwrap(); assert_eq!(p,q);
        if !raw.is_empty() { assert!(decode(&p[..p.len()-1],Vec::new()).is_err()); }
    }
    #[test] fn variants_and_escape() {
        let r=b"alpha ALPHA Alpha aLpHa <tag> alpha Alpha ALPHA \xff\0".repeat(100);
        let (m,p)=pack(&r); assert_ne!(m,0); assert!(p.len()<r.len());
        assert_eq!(unpack(m,&p,r.len()).unwrap(),r); check(&r);
    }
    #[test] fn all_bytes() { check(&(0..=255).collect::<Vec<u8>>()); check(b""); }
    #[test] fn floors() {
        let r=b"alpha ALPHA Alpha omega Omega OMEGA ".repeat(100);
        let d=candidates(&r);
        for (i,&cap) in FLOORS.iter().enumerate() {
            let p=coded(&r,&d[..cap.min(d.len())]);
            assert_eq!(unpack((i+1) as u8,&p,r.len()).unwrap(),r);
        }
    }
    #[test] fn malformed() {
        assert!(unpack(5,&[0],1).is_err());
        assert!(unpack(1,&[0,1,0],8).is_err());
        assert!(unpack(1,&[1,4,b'a',b'a',b'a',b'a',0,0],8).is_err());
        assert!(unpack(1,&[128,0],8).is_err());
    }
    #[test] fn frame_boundary() { check(&b"alpha Alpha ALPHA \0".repeat(FRAME/10)); }
}

#![forbid(unsafe_code)]
// CR02: new conditional playback construction, not an original Quant codec.
// Historical coordinate rules: Asolaria dev b29aa1fa... blob 490da269...
// Input/output through stdin/stdout. Outer HMAC is a separate protocol layer.
use std::io::{self, Read, Write};
const N: usize = 13932;
const Q: usize = 3200;
const MASK: u32 = (1 << 18) - 1;
type R<T> = Result<T, &'static str>;

fn status(v: u32, l: usize, p: usize, s: usize, d: usize) -> u8 {
    let present = |a: usize, i: usize| (v & (1 << (6*a+i))) != 0;
    if (l == 0 && p == 0 && s == 3) || (d == 5 && p == 1 && !present(1,p)) { 3 }
    else if present(0,l) && present(1,p) && present(2,s) { 0 }
    else if (l == 3 && s == 0) || (p == 1 && l == 2) || (s == 3 && p == 4) { 2 }
    else { 1 }
}
fn play(frame: &[u8]) -> R<Vec<u8>> {
    if frame.len()!=49 || &frame[..4]!=b"CR01" { return Err("frame"); }
    let root=u32::from_be_bytes([0,frame[4],frame[5],frame[6]]);
    if root>MASK || frame[7..].iter().any(|&v| v>=64) { return Err("range"); }
    let mut nodes=vec![root];
    for p in 0..7 {
        for j in 0..6 {
            let shift=(j%3)*6;
            nodes.push((nodes[p]&!(63<<shift)) | (u32::from(frame[7+6*p+j])<<shift));
        }
    }
    let mut out=vec![0u8; N];
    for (k,&v) in nodes.iter().enumerate() {
        for i in 0..1296 {
            let s=status(v,i/216,(i/36)%6,(i/6)%6,i%6);
            out[k*324+i/4] |= s << (2*(i%4));
        }
    }
    Ok(out)
}
fn tuple(raw: &[u8]) -> R<Vec<u8>> {
    if raw.len()!=N { return Err("raw length"); }
    let mut p=[0i64;1024];
    for (i,&b) in raw.iter().enumerate() {
        let h=(i as u32).wrapping_mul(2654435761);
        let x=i64::from(b);
        p[(h&1023) as usize] += if h&0x80000000!=0 {-x} else {x};
    }
    let m=p.iter().map(|x|x.abs()).max().ok_or("projection")?;
    let mut out=vec![0u8; Q];
    let mut hist=[0u32;256];
    for (j,&x) in p.iter().enumerate() {
        let q=if m==0 {0} else {(254*x+m).div_euclid(2*m)};
        out[j]=q as u8;
        if x<0 {out[1024+j/8]|=1<<(j%8);}
        let a=x.abs();
        let mut z=15u8;
        if a!=0 && a*1_000_000_000>=m {
            z=0;
            while z<15 && (a << (z+1))<=m {z+=1;}
        }
        out[1152+j]=z;
        hist[((q+128)&255) as usize]+=1;
    }
    for (i,&v) in hist.iter().enumerate() {
        out[2176+i*4..2180+i*4].copy_from_slice(&v.to_le_bytes());
    }
    Ok(out)
}
fn encode(frame:&[u8],raw:&[u8])->R<Vec<u8>> {
    if raw.len()!=N {return Err("raw length");}
    let pred=play(frame)?;
    let mut body=frame.to_vec();
    body.extend_from_slice(&[0,0]);
    let mut k=0u16;
    for (i,(&a,&b)) in raw.iter().zip(&pred).enumerate() {
        if a!=b {
            body.extend_from_slice(&(i as u16).to_be_bytes());
            body.push(a^b); k+=1;
        }
    }
    body[49..51].copy_from_slice(&k.to_be_bytes());
    let structured=body.len()<N;
    let mut out=b"CR02".to_vec();
    out.push(if structured {0} else {1});
    out.extend_from_slice(&tuple(raw)?);
    out.extend_from_slice(if structured {&body} else {raw});
    Ok(out)
}
fn decode(data:&[u8])->R<Vec<u8>> {
    if data.len()<5+Q || data.len()>5+Q+N || &data[..4]!=b"CR02" {return Err("frame");}
    let s=&data[5+Q..];
    let raw=match data[4] {
        1=>{if s.len()!=N {return Err("raw size");} s.to_vec()},
        0=>{
            if s.len()<51 || s.len()>=N {return Err("residual size");}
            let mut out=play(&s[..49])?;
            let k=usize::from(u16::from_be_bytes([s[49],s[50]]));
            if s.len()!=51+3*k {return Err("residual count");}
            let mut prev=None;
            for e in s[51..].chunks_exact(3) {
                let i=usize::from(u16::from_be_bytes([e[0],e[1]]));
                if i>=N || e[2]==0 || prev.is_some_and(|p|i<=p) {return Err("noncanonical residual");}
                out[i]^=e[2]; prev=Some(i);
            }
            out
        },
        _=>return Err("mode"),
    };
    if tuple(&raw)?.as_slice()!=&data[5..5+Q] {return Err("tuple");}
    Ok(raw)
}
fn main()->Result<(),Box<dyn std::error::Error>> {
    let mut b=Vec::new();
    io::stdin().take((N+Q+128) as u64).read_to_end(&mut b)?;
    let result=match std::env::args().nth(1).as_deref() {
        Some("play")=>play(&b),
        Some("encode") if b.len()==49+N=>encode(&b[..49],&b[49..]),
        Some("decode")=>decode(&b),
        Some("tuple")=>tuple(&b),
        _=>Err("usage or length"),
    };
    let out=result.map_err(io::Error::other)?;
    io::stdout().write_all(&out)?;
    Ok(())
}

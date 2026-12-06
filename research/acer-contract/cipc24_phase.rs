//! Preserve one canonical phase plus exact reconstruction selectors.
#![forbid(unsafe_code)]
use std::{fs,io,path::Path};
const P:u64=1_299_079;
#[path="cipc23_brown_slice.rs"] mod brown;
#[path="cipc23_sha256.rs"] mod sha256;
use brown::BrownSlice;
use sha256::hash_bytes;
fn hashwords(v:&[u64])->String{hash_bytes(&v.iter().flat_map(|x|x.to_le_bytes()).collect::<Vec<_>>())}
fn pack(v:&[u64])->Vec<u8>{
 let mut acc=0u64;let mut bits=0;let mut out=Vec::new();
 for &x in v{assert!(x<P);acc|=x<<bits;bits+=21;while bits>=8{out.push(acc as u8);acc>>=8;bits-=8;}}
 if bits>0{out.push(acc as u8);}out
}
fn unpack(b:&[u8],n:usize)->Option<Vec<u64>>{
 if b.len()!=(21*n+7)/8{return None;}
 let mut acc=0u64;let mut bits=0;let mut out=Vec::new();
 for &v in b{acc|=u64::from(v)<<bits;bits+=8;if bits>=21{let x=acc&((1<<21)-1);if x>=P||out.len()>=n{return None;}out.push(x);acc>>=21;bits-=21;}}
 if acc!=0||out.len()!=n{return None;}Some(out)
}
fn phase(x:&[u64],r:usize)->Vec<u64>{x.chunks_exact(3).flat_map(|c|(0..3).map(move|i|c[(i+3-r)%3])).collect()}
fn brown_wire(x:&[u64])->Vec<u8>{
 let mut b=b"BROW23V1".to_vec();b.extend((x.len() as u32).to_le_bytes());
 for c in x.chunks_exact(27){let a:[i64;27]=std::array::from_fn(|i|c[i] as i64);let v=BrownSlice::freeze(&a);let len=v.paid_bytes();b.extend((len as u16).to_le_bytes());b.extend(v.serialized());}b
}
fn brown_read(b:&[u8],n:usize)->Option<Vec<u64>>{
 if b.get(..8)?!=b"BROW23V1"||b.get(8..12)?!=(n as u32).to_le_bytes()||n%27!=0{return None;}
 let mut pos=12;let mut x=Vec::new();
 for _ in 0..n/27{let m=u16::from_le_bytes(b.get(pos..pos+2)?.try_into().ok()?) as usize;pos+=2;
 let a=BrownSlice::load(b.get(pos..pos+m)?.to_vec()).ok()?.play().ok()?;pos+=m;
 for v in a{if v<0||v as u64>=P{return None;}x.push(v as u64);}}
 if pos!=b.len(){return None;}Some(x)
}
fn packed_wire(x:&[u64])->Vec<u8>{
 let mut b=b"PACK23V1".to_vec();b.extend((x.len() as u32).to_le_bytes());
 for c in x.chunks_exact(27){let mut v=vec![1];v.extend(pack(c));v.extend(hashwords(c).as_bytes());b.extend((v.len() as u16).to_le_bytes());b.extend(v);}b
}
fn packed_read(b:&[u8],n:usize)->Option<Vec<u64>>{
 if b.get(..8)?!=b"PACK23V1"||b.get(8..12)?!=(n as u32).to_le_bytes()||n%27!=0{return None;}
 let mut pos=12;let mut x=Vec::new();
 for _ in 0..n/27{let m=u16::from_le_bytes(b.get(pos..pos+2)?.try_into().ok()?) as usize;pos+=2;let v=b.get(pos..pos+m)?;pos+=m;
 if v.first()!=Some(&1)||m!=1+71+64{return None;}let c=unpack(&v[1..72],27)?;if v[72..]!=*hashwords(&c).as_bytes(){return None;}x.extend(c);}
 if pos!=b.len(){return None;}Some(x)
}

fn phases(x:&[u64],n:usize,r:usize)->Vec<u64>{assert_eq!(x.len(),3*n);x.chunks_exact(n).flat_map(|f|phase(f,r)).collect()}
fn freeze(raw:&[u8],n:usize)->Vec<u8>{
 let x=packed_read(raw,9*n).expect("accepted packed source");assert_eq!(packed_wire(&x),raw);
 let base=&x[..3*n];for r in 0..3{assert_eq!(phases(base,n,r),x[r*3*n..(r+1)*3*n]);}
 let canonical=(0..3).map(|r|(phases(base,n,r),r)).min().expect("three phases");
 let mut b=b"OMEG2401".to_vec();b.extend((n as u32).to_le_bytes());b.push(canonical.1 as u8);
 b.extend(hashwords(&x).as_bytes());b.extend(hash_bytes(raw).as_bytes());b.extend(packed_wire(&canonical.0));
 b
}
fn play(b:&[u8],n:usize)->Option<Vec<u8>>{
 if b.get(..8)?!=b"OMEG2401"||b.get(8..12)?!=(n as u32).to_le_bytes(){return None;}
 let r=*b.get(12)? as usize;if r>=3{return None;}
 let canonical=packed_read(b.get(141..)?,3*n)?;
 if (0..3).any(|s|phases(&canonical,n,s)<canonical){return None;}
 let mut x=Vec::new();for s in 0..3{x.extend(phases(&canonical,n,(s+3-r)%3));}
 if b.get(13..77)?!=hashwords(&x).as_bytes(){return None;}
 let raw=packed_wire(&x);if b.get(77..141)?!=hash_bytes(&raw).as_bytes(){return None;}
 // Preserve a canonical selector even when phases coincide.
 if freeze(&raw,n)!=b{return None;}Some(raw)
}
fn main()->io::Result<()>{
 let a:Vec<_>=std::env::args().collect();assert_eq!(a.len(),3);let src=Path::new(&a[1]);let out=Path::new(&a[2]);fs::create_dir(out)?;
 let mut old=0;let mut new=0;
 for n in [27usize,81,243,6561]{for seed in 1..=3{
 let stem=format!("{n}-{seed}");let raw=fs::read(src.join(format!("{stem}.wire")))?;let b=freeze(&raw,n);
 assert_eq!(play(&b,n).as_deref(),Some(raw.as_slice()));
 let mut bad=b.clone();bad[12]=3;assert!(play(&bad,n).is_none());assert!(play(&b[..b.len()-1],n).is_none());
 let mut bad=b.clone();bad[77]^=1;assert!(play(&bad,n).is_none());
 println!("CANONICAL_PHASE|sites={n}|seed={seed}|old={}|new={}|phase={}|source_sha256={}|bundle_sha256={}",raw.len(),b.len(),b[12],hash_bytes(&raw),hash_bytes(&b));
 old+=raw.len();new+=b.len();fs::write(out.join(format!("{stem}.omega")),b)?;
 }}
 println!("CANONICAL_TOTAL|exact_wires=12|old_bytes={old}|new_bytes={new}|status=PASS");Ok(())
}

//! Canonical parent count encoding; exact checked u64 values.
#![forbid(unsafe_code)]
use std::io::{Read,Write,BufReader,BufWriter};
use std::fs::File;
const N:usize=1<<24;
fn put(mut x:u64,w:&mut impl Write){while x>=128{w.write_all(&[(x as u8&127)|128]).unwrap();x>>=7;}w.write_all(&[x as u8]).unwrap();}
fn get(r:&mut impl Read)->u64{let mut x=0;for i in 0..10{let mut b=[0];r.read_exact(&mut b).unwrap();assert!(i<9||b[0]<=1);x|=u64::from(b[0]&127)<<(7*i);if b[0]<128{assert!(i==0||b[0]!=0);return x;}}panic!("noncanonical varint");}
fn word(r:&mut impl Read)->u64{let mut b=[0;8];r.read_exact(&mut b).unwrap();u64::from_le_bytes(b)}
fn main(){
 let a:Vec<_>=std::env::args().collect();assert_eq!(a.len(),4);
 let mut r=BufReader::with_capacity(1<<20,File::open(&a[2]).unwrap());
 let mut w=BufWriter::with_capacity(1<<20,File::create(&a[3]).unwrap());
 let enc=a[1]=="encode";assert!(enc||a[1]=="decode");
 let mut h=[0;8];r.read_exact(&mut h).unwrap();assert_eq!(&h,if enc{b"CNT27001"}else{b"CNT30V01"});
 let n=word(&mut r);w.write_all(if enc{b"CNT30V01"}else{b"CNT27001"}).unwrap();w.write_all(&n.to_le_bytes()).unwrap();
 let mut mass=0u128;let mut occupied=0;
 for _ in 0..N/256{
  let mut mask=[0u8;32];let mut values=[(0u64,0u64);256];
  if enc{
   for (i,v) in values.iter_mut().enumerate(){*v=(word(&mut r),word(&mut r));if *v!=(0,0){mask[i/8]|=1<<(i%8);}}
   w.write_all(&mask).unwrap();for &(x,y) in &values{if x!=0||y!=0{put(x,&mut w);put(y,&mut w);}}
  }else{
   r.read_exact(&mut mask).unwrap();for (i,v) in values.iter_mut().enumerate(){if mask[i/8]&(1<<(i%8))!=0{*v=(get(&mut r),get(&mut r));assert_ne!(*v,(0,0));}w.write_all(&v.0.to_le_bytes()).unwrap();w.write_all(&v.1.to_le_bytes()).unwrap();}
  }
  for (x,y) in values{mass+=u128::from(x)+u128::from(y);occupied+=usize::from(x!=0||y!=0);}
 }
 assert_eq!(mass,8*u128::from(n));assert_eq!(r.read(&mut [0]).unwrap(),0);w.flush().unwrap();
 println!("COUNT_CODEC|mode={}|source_bytes={n}|occupied={occupied}|status=PASS",a[1]);
}

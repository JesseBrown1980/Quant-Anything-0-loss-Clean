#![forbid(unsafe_code)]
mod vc65;
mod student;
use std::io::{Read,Write,BufReader,BufWriter};
use std::fs::{self,File};
use vc65::{Enc,Dec};
const N:u64=1_000_000_000;
const MAGIC:&[u8;8]=b"TRISTU01";
fn encode(prior:&str,input:&str,output:&str){
 let mut m=student::Student::load(prior);let mut coder=Enc::new();
 let mut r=BufReader::new(File::open(input).unwrap());let mut w=BufWriter::new(File::create(output).unwrap());
 w.write_all(MAGIC).unwrap();w.write_all(&N.to_le_bytes()).unwrap();
 let mut b=[0u8;65536];let mut n=0u64;
 loop{
  let size=r.read(&mut b).unwrap();if size==0{break;}
  for &x in &b[..size]{
   let mut node=1;
   for j in (0..8).rev(){let bit=i32::from((x>>j)&1);coder.encode(bit,m.predict(node));m.learn(node,bit);node=2*node+bit as usize;}
   m.state.byte(x);
  }
  n+=size as u64;coder.drain(&mut w);
 }
 assert_eq!(n,N);w.write_all(&coder.flush()).unwrap();w.flush().unwrap();
 println!("STUDENT_STATE|raw={n}|state_witness={:016x}|teachers_at_play=0|json=0",m.receipt());
}
fn decode(prior:&str,input:&str,output:&str){
 let a=fs::read(input).unwrap();assert_eq!(&a[..8],MAGIC);assert_eq!(u64::from_le_bytes(a[8..16].try_into().unwrap()),N);
 let mut m=student::Student::load(prior);let mut coder=Dec::new(&a[16..]);let mut w=BufWriter::new(File::create(output).unwrap());
 for _ in 0..N{
  let mut node=1;
  for _ in 0..8{let bit=coder.decode(m.predict(node));m.learn(node,bit);node=2*node+bit as usize;}
  let x=(node-256) as u8;m.state.byte(x);w.write_all(&[x]).unwrap();
 }
 w.flush().unwrap();println!("STUDENT_STATE|raw={N}|state_witness={:016x}|teachers_at_play=0|json=0",m.receipt());
}
fn main(){let a=std::env::args().collect::<Vec<_>>();assert_eq!(a.len(),5);match a[1].as_str(){"encode"=>encode(&a[2],&a[3],&a[4]),"decode"=>decode(&a[2],&a[3],&a[4]),_=>panic!("mode")}}

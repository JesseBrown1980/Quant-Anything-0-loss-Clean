#![forbid(unsafe_code)]
mod vc65;mod vc28m;mod rainbow24;mod stack1g;
use std::{fs::{self,File},io::{Read,Write,BufReader,BufWriter}};
use vc65::{Enc,Dec};
const N:u64=1_000_000_000;
const Q:u64=1<<20;
const MAGIC:&[u8;8]=b"COLCRN01";
const PARENT:[&str;4]=["vc65","vc28m","rainbow24","stack1g"];
struct Collective{
 a:vc65::Model,b:vc28m::Model,c:rainbow24::Model,d:stack1g::Model,
}
impl Collective{
 fn new()->Self{Self{a:vc65::Model::new(256,10),b:vc28m::Model::new(256,10),c:rainbow24::Model::new(256,10),d:stack1g::Model::new(256,10)}}
 fn begin(&mut self){
  self.a.begin_symbol();
  self.b.begin_symbol(self.a.history(),self.a.matches());
  self.c.begin_symbol(self.a.history(),self.a.matches());
  self.d.begin_symbol(self.a.history());
 }
 fn predict(&mut self,ctx:usize,j:u32)->[i32;4]{
  [self.a.predict_bit(ctx,j),self.b.predict_bit(ctx,j,self.a.tables()),self.c.predict_bit(ctx,j),self.d.predict_bit(ctx,j,self.c.tables())]
 }
 fn bit(&mut self,b:i32){
  self.b.update_bit(b);self.d.update_bit(b);
  self.a.update_bit(b);self.c.update_bit(b);
 }
 fn symbol(&mut self,s:i32){
  self.b.update_symbol(s,self.a.history());
  self.c.update_symbol(s,self.a.history());
  self.d.update_symbol(s,self.a.history());
  self.a.update_symbol(s);
  self.d.map_after(self.a.history());
 }
}
struct Gate{w:[[u64;4];24],mode:u8}
impl Gate{
 fn new(mode:u8)->Self{assert!(mode<=1);Self{w:[[Q/4;4];24],mode}}
 fn row(&self,previous:u8,j:u32)->usize{if self.mode==0{0}else{usize::from(previous%3)*8+j as usize}}
 fn predict(&self,row:usize,p:[i32;4])->i32{
  let w=self.w[row];let total=w.iter().sum::<u64>();
  let v=w.iter().zip(p).map(|(&a,b)|a*b as u64).sum::<u64>();
  ((v+total/2)/total).clamp(1,65534) as i32
 }
 fn update(&mut self,row:usize,p:[i32;4],bit:i32){
  let w=&mut self.w[row];
  let mut likelihood=[0u64;4];
  for i in 0..4{likelihood[i]=w[i]*(if bit==1{p[i]}else{65536-p[i]}) as u64;}
  let sum=likelihood.iter().sum::<u64>();assert!(sum>0);
  for i in 0..4{
   let posterior=(likelihood[i]*Q+sum/2)/sum;
   // Contextual mode: a small fixed share keeps alternative experts alive.
   w[i]=if self.mode==0{posterior.max(1)}else{((posterior*1023+Q/4)/1024).max(1)};
  }
 }
}
fn encode(path:&str){
 let mut model=Collective::new();
 let mut gates=[Gate::new(0),Gate::new(1)];
 let mut coders=[Enc::new(),Enc::new()];
 let mut parents=[Enc::new(),Enc::new(),Enc::new(),Enc::new()];
 let mut files=[0u8,1].map(|m|{let mut w=BufWriter::new(File::create(format!("candidate-{m}.arc")).unwrap());w.write_all(MAGIC).unwrap();w.write_all(&[m]).unwrap();w.write_all(&N.to_le_bytes()).unwrap();w});
 let mut pw=PARENT.map(|n|{let mut w=BufWriter::new(File::create(format!("{n}.arc")).unwrap());w.write_all(b"CROWN001").unwrap();w.write_all(&N.to_le_bytes()).unwrap();w});
 let mut r=BufReader::new(File::open(path).unwrap());let mut buffer=[0u8;65536];let mut previous=0;let mut n=0u64;
 let mut disagreement=0u64;
 loop{
  let size=r.read(&mut buffer).unwrap();if size==0{break;}
  for &x in &buffer[..size]{
   model.begin();let mut ctx=1usize;
   for j in 0..8u32{
    let p=model.predict(ctx,j);
    let bit=i32::from((x>>(7-j))&1);
    if p.iter().any(|&v|v!=p[0]){disagreement+=1;}
    for i in 0..4{parents[i].encode(bit,p[i]);}
    for i in 0..2{
     let row=gates[i].row(previous,j);
     let q=gates[i].predict(row,p);
     coders[i].encode(bit,q);gates[i].update(row,p,bit);
    }
    model.bit(bit);ctx=(ctx<<1)|bit as usize;
   }
   model.symbol(i32::from(x));previous=x;
  }
  n+=size as u64;
  for i in 0..2{coders[i].drain(&mut files[i]);}
  for i in 0..4{parents[i].drain(&mut pw[i]);}
  if n/10_000_000!=(n-size as u64)/10_000_000{eprintln!("COLLECTIVE_PROGRESS|bytes={n}|json=0");}
 }
 assert_eq!(n,N);
 for (e,w) in coders.into_iter().zip(&mut files){w.write_all(&e.flush()).unwrap();w.flush().unwrap();}
 for (e,w) in parents.into_iter().zip(&mut pw){w.write_all(&e.flush()).unwrap();w.flush().unwrap();}
 println!("COLLECTIVE_FUSION|status=ENCODED|bytes={n}|experts=4|bits_disagree={disagreement}|predictor_initializations=4|shared_table_groups=2|json=0");
}
fn decode(input:&str,output:&str){
 let wire=fs::read(input).unwrap();assert!(wire.len()>=21);assert_eq!(&wire[..8],MAGIC);
 let mode=wire[8];assert!(mode<=1);assert_eq!(u64::from_le_bytes(wire[9..17].try_into().unwrap()),N);
 let mut decoder=Dec::new(&wire[17..]);let mut model=Collective::new();let mut gate=Gate::new(mode);
 let mut w=BufWriter::new(File::create(output).unwrap());let mut previous=0u8;
 for n in 0..N{
  model.begin();let mut ctx=1usize;
  for j in 0..8u32{
   let p=model.predict(ctx,j);let row=gate.row(previous,j);let q=gate.predict(row,p);
   let bit=decoder.decode(q);gate.update(row,p,bit);model.bit(bit);ctx=(ctx<<1)|bit as usize;
  }
  let x=(ctx-256) as u8;model.symbol(i32::from(x));w.write_all(&[x]).unwrap();previous=x;
  if (n+1)%10_000_000==0{eprintln!("COLLECTIVE_PLAY_PROGRESS|bytes={}|json=0",n+1);}
 }
 w.flush().unwrap();println!("COLLECTIVE_FUSION|status=DECODED|bytes={N}|experts=4|mode={mode}|json=0");
}
fn main(){let a=std::env::args().collect::<Vec<_>>();match a[1].as_str(){"encode"=>encode(&a[2]),"decode"=>decode(&a[2],&a[3]),_=>panic!("mode")}}

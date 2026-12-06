#![forbid(unsafe_code)]
mod vc65;mod vc28m;mod rainbow24;mod stack1g;
use std::{fs::{self,File},io::{Read,Write,BufReader,BufWriter}};
use vc65::{Enc,Dec};
const N:u64=1_000_000_000;
const Q:u64=1<<20;
const MAGIC:&[u8;8]=b"COLCRN02";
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
struct Gate<const K:usize>{w:[[u64;K];24],mode:u8}
impl<const K:usize> Gate<K>{
 fn new(mode:u8)->Self{assert!(mode<=1);Self{w:[[Q/K as u64;K];24],mode}}
 fn row(&self,previous:u8,j:u32)->usize{if self.mode==0{0}else{usize::from(previous%3)*8+j as usize}}
 fn predict(&self,row:usize,p:[i32;K])->i32{
  let w=self.w[row];let total=w.iter().sum::<u64>();
  let v=w.iter().zip(p).map(|(&a,b)|a*b as u64).sum::<u64>();
  ((v+total/2)/total).clamp(1,65534) as i32
 }
 fn update(&mut self,row:usize,p:[i32;K],bit:i32){
  let w=&mut self.w[row];
  let mut likelihood=[0u64;K];
  for i in 0..K{likelihood[i]=w[i]*(if bit==1{p[i]}else{65536-p[i]}) as u64;}
  let sum=likelihood.iter().sum::<u64>();assert!(sum>0);
  for i in 0..K{
   let posterior=(likelihood[i]*Q+sum/2)/sum;
   // Contextual mode: a small fixed share keeps alternative experts alive.
   w[i]=if self.mode==0{posterior.max(1)}else{((posterior*1023+Q/K as u64)/1024).max(1)};
  }
 }
}
fn encode(path:&str){
 let mut model=Collective::new();
 let mut gates=[Gate::<4>::new(0),Gate::<4>::new(1)];
 let mut gates5=[Gate::<5>::new(0),Gate::<5>::new(1)];
 let mut glyph=make_glyph();
 let mut coders=[Enc::new(),Enc::new(),Enc::new(),Enc::new()];
 let mut parents=[Enc::new(),Enc::new(),Enc::new(),Enc::new()];
 let mut files=[0u8,1,2,3].map(|m|{let mut w=BufWriter::new(File::create(format!("candidate-{m}.arc")).unwrap());w.write_all(MAGIC).unwrap();w.write_all(&[m]).unwrap();w.write_all(&N.to_le_bytes()).unwrap();w});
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
    let p5=[p[0],p[1],p[2],p[3],glyph.predict(ctx)];
    for i in 0..2{
     let row=gates5[i].row(previous,j);
     let q=gates5[i].predict(row,p5);
     coders[i+2].encode(bit,q);gates5[i].update(row,p5,bit);
    }
    glyph.observe(ctx,bit as u8);
    model.bit(bit);ctx=(ctx<<1)|bit as usize;
   }
   model.symbol(i32::from(x));glyph.symbol(x);previous=x;
  }
  n+=size as u64;
  for i in 0..4{coders[i].drain(&mut files[i]);}
  for i in 0..4{parents[i].drain(&mut pw[i]);}
  if n/10_000_000!=(n-size as u64)/10_000_000{eprintln!("COLLECTIVE_PROGRESS|bytes={n}|json=0");}
 }
 assert_eq!(n,N);
 for (e,w) in coders.into_iter().zip(&mut files){w.write_all(&e.flush()).unwrap();w.flush().unwrap();}
 for (e,w) in parents.into_iter().zip(&mut pw){w.write_all(&e.flush()).unwrap();w.flush().unwrap();}
 println!("COLLECTIVE_FUSION|status=ENCODED|bytes={n}|experts=5|bits_disagree={disagreement}|predictor_initializations=5|shared_table_groups=2|json=0");
}
fn decode(input:&str,output:&str){
 let wire=fs::read(input).unwrap();assert!(wire.len()>=21);assert_eq!(&wire[..8],MAGIC);
 let mode=wire[8];assert!(mode<=3);assert_eq!(u64::from_le_bytes(wire[9..17].try_into().unwrap()),N);
 let mut decoder=Dec::new(&wire[17..]);let mut model=Collective::new();let mut gate=Gate::<4>::new(mode%2);let mut gate5=Gate::<5>::new(mode%2);let mut glyph=make_glyph();
 let mut w=BufWriter::new(File::create(output).unwrap());let mut previous=0u8;
 for n in 0..N{
  model.begin();let mut ctx=1usize;
  for j in 0..8u32{
   let p=model.predict(ctx,j);
   let p5=[p[0],p[1],p[2],p[3],glyph.predict(ctx)];
   let row=gate.row(previous,j);
   let q=if mode<2{gate.predict(row,p)}else{gate5.predict(row,p5)};
   let bit=decoder.decode(q);
   if mode<2{gate.update(row,p,bit);}else{gate5.update(row,p5,bit);}
   glyph.observe(ctx,bit as u8);model.bit(bit);ctx=(ctx<<1)|bit as usize;
  }
  let x=(ctx-256) as u8;model.symbol(i32::from(x));glyph.symbol(x);w.write_all(&[x]).unwrap();previous=x;
  if (n+1)%10_000_000==0{eprintln!("COLLECTIVE_PLAY_PROGRESS|bytes={}|json=0",n+1);}
 }
 w.flush().unwrap();println!("COLLECTIVE_FUSION|status=DECODED|bytes={N}|experts={}|mode={mode}|json=0",if mode<2{4}else{5});
}
fn main(){let a=std::env::args().collect::<Vec<_>>();match a[1].as_str(){"encode"=>encode(&a[2]),"decode"=>decode(&a[2],&a[3]),_=>panic!("mode")}}

// Causal bridge from the original frozen glyph catalog to byte-bit prediction.
// This is a NEW expert derived from the original expansions, not a conversion
// of the original lookahead tokenizer or its WidePredictor probabilities.
// Same decoded-prefix automaton at encode and decode. No source lookahead.
struct CausalGlyphExpert {
    go: Vec<[usize;256]>,
    context: Vec<usize>,
    prob: Vec<[u16;256]>,
    state: usize,
}
impl CausalGlyphExpert {
    fn new(exp:&[Vec<u8>],seed:bool)->Self{
        use std::collections::VecDeque;
        let mut go=vec![[usize::MAX;256]];
        let mut prior=vec![[0u32;256]];
        for bytes in exp {
            let mut u=0;
            for &byte in bytes {
                let b=usize::from(byte);
                let mut node=1;
                for j in (0..8).rev(){
                    let bit=(b>>j)&1;
                    // Counts of prefixes in the frozen expansion population.
                    prior[u][node]+=1;
                    node=2*node+bit;
                }
                if go[u][b]==usize::MAX{
                    go[u][b]=go.len();go.push([usize::MAX;256]);prior.push([0;256]);
                }
                u=go[u][b];
            }
        }
        // Branch counts for each internal byte-bit node, from original trie edges.
        // Track multiplicities by a separate pass; leaf index 256..511 is not stored.
        let mut ones=vec![[0u32;256];go.len()];
        for bytes in exp {
            let mut u=0;
            for &byte in bytes {
                let b=usize::from(byte);let mut node=1;
                for j in (0..8).rev(){let bit=(b>>j)&1;ones[u][node]+=bit as u32;node=2*node+bit;}
                u=go[u][b];
            }
        }
        let mut fail=vec![0;go.len()];let mut context=vec![0;go.len()];let mut q=VecDeque::new();
        for b in 0..256{let v=go[0][b];if v==usize::MAX{go[0][b]=0;}else{q.push_back(v);}}
        while let Some(u)=q.pop_front(){
            context[u]=if prior[u][1]>0{u}else{context[fail[u]]};
            for b in 0..256{
                let v=go[u][b];
                if v==usize::MAX{go[u][b]=go[fail[u]][b];}else{fail[v]=go[fail[u]][b];q.push_back(v);}
            }
        }
        let mut prob=vec![[32768;256];go.len()];
        if seed{
            for u in 0..go.len(){for j in 1..256{
                let n=u64::from(prior[u][j]);let k=u64::from(ones[u][j]);
                prob[u][j]=(((k+1)*65536/(n+2)).clamp(1,65534)) as u16;
            }}
        }
        Self{go,context,prob,state:0}
    }
    fn predict(&self,node:usize)->i32{
        i32::from(self.prob[self.context[self.state]][node])
    }
    fn observe(&mut self,node:usize,bit:u8){
        let p=&mut self.prob[self.context[self.state]][node];
        let old=i32::from(*p);let err=i32::from(bit)*65536-old;
        let d=err/32;
        *p=(old+if d==0{err.signum()}else{d}).clamp(1,65534) as u16;
    }
    fn symbol(&mut self,b:u8){self.state=self.go[self.state][usize::from(b)];}
}

fn make_glyph()->CausalGlyphExpert{
 // Embedded bytes are charged once in the executable, authenticated at build.
 let glyph=include_bytes!("glyph.bin");let bank=include_bytes!("g2.bank");
 assert_eq!(glyph.len(),3080);assert_eq!(&glyph[..8],b"ACERGM01");
 let mut exp=(0..256).map(|x|vec![x as u8]).collect::<Vec<_>>();
 let append=|exp:&mut Vec<Vec<u8>>,row:&[u8],bound:usize|{
  let a=usize::from(u16::from_le_bytes([row[0],row[1]]));
  let b=usize::from(u16::from_le_bytes([row[2],row[3]]));
  assert!(a<bound&&b<bound);
  let mut v=exp[a].clone();v.extend_from_slice(&exp[b]);assert!(v.len()<=160);exp.push(v);
 };
 for row in glyph[8..].chunks_exact(4){let bound=exp.len();append(&mut exp,row,bound);}
 assert_eq!(&bank[..8],b"ACERIX16");let depth=usize::from(u16::from_le_bytes([bank[40],bank[41]]));
 assert_eq!(depth,16);let mut off=42+depth*2;
 for c in bank[42..off].chunks_exact(2){
  let count=usize::from(u16::from_le_bytes([c[0],c[1]]));
  let bound=exp.len();
  for _ in 0..count{append(&mut exp,&bank[off..off+4],bound);off+=4;}
 }
 assert_eq!(off,bank.len());assert_eq!(exp.len(),1040);
 let expert=CausalGlyphExpert::new(&exp,true);
 assert_eq!(expert.go.len(),1447);
 expert
}

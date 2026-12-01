#![forbid(unsafe_code)]
#[allow(dead_code)]
mod room_core;
#[allow(dead_code)]
mod path2;
use std::io::{self,Read,Write};
use path2::sha256;
use room_core::{OnlineEnc,OnlineDec};
const W:usize=65520;
const MAGIC:&[u8;8]=b"ASYNCL01";
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"synchronized glyph archive")}
fn read_block(r:&mut impl Read,b:&mut[u8])->io::Result<usize>{
 let mut n=0;while n<b.len(){let k=r.read(&mut b[n..])?;if k==0{break;}n+=k;}Ok(n)
}
fn get16(b:&[u8],p:&mut usize)->usize{let v=u16::from_le_bytes(b[*p..*p+2].try_into().unwrap());*p+=2;usize::from(v)}
struct Prior{groups:Vec<usize>,p:Vec<u16>,hash:[u8;32]}
impl Prior{
 fn load(n:usize,path:Option<&str>)->io::Result<Self>{
  if let Some(path)=path{
   let b=std::fs::read(path)?;assert_eq!(&b[..8],b"ACERPR01");
   let mut pos=8;let mut ans=None;
   for _ in 0..2{
    let k=get16(&b,&mut pos);let ng=get16(&b,&mut pos);
    let groups=b[pos..pos+k].iter().map(|&x|usize::from(x)).collect::<Vec<_>>();pos+=k;
    assert!(groups.iter().all(|&x|x<ng));
    let p=(0..ng*k).map(|_|get16(&b,&mut pos) as u16).collect::<Vec<_>>();
    assert!(p.iter().all(|&x|x>0&&x<4096));
    if k==n{ans=Some(Self{groups,p,hash:sha256(&b).0});}
   }
   assert_eq!(pos,b.len());ans.ok_or_else(bad)
  }else{Ok(Self{groups:vec![0;n],p:vec![2048;n],hash:[0;32]})}
 }
}
struct Learner{
 n:usize,bits:usize,prev:usize,prior:Prior,neural:bool,p:Vec<u16>,w:Vec<u16>,symbols:u64
}
impl Learner{
 fn new(bits:usize,prior:Prior,neural:bool)->Self{
  let n=1<<bits;Self{n,bits,prev:0,prior,neural,p:vec![2048;n*n],w:vec![if neural{64}else{0};n*n],symbols:0}
 }
 fn prob(&self,node:usize)->(usize,i32,i32,i32){
  let i=self.prev*self.n+node;
  let base=i32::from(self.p[i]);
  let prior=i32::from(self.prior.p[self.prior.groups[self.prev]*self.n+node]);
  let mix=(base+i32::from(self.w[i])*(prior-base)/256).clamp(1,4095);
  (i,base,prior,mix)
 }
 fn observe(&mut self,i:usize,base:i32,prior:i32,mix:i32,bit:u8){
  let target=i32::from(bit)*4096;
  // Integer delta adaptation; same causal update at encode/decode.
  let delta=(target-base)/32;
  self.p[i]=(base+if delta==0{(target-base).signum()}else{delta}).clamp(1,4095) as u16;
  if self.neural{
   let grad=(target-mix)*(prior-base)/262144;
   self.w[i]=(i32::from(self.w[i])+grad).clamp(0,256) as u16;
  }
 }
 fn put(&mut self,x:usize,e:&mut OnlineEnc){
  let mut node=1;
  for k in (0..self.bits).rev(){
   let bit=((x>>k)&1) as u8;let(i,base,prior,mix)=self.prob(node);
   e.bit(mix as u16,bit);self.observe(i,base,prior,mix,bit);node=node*2+usize::from(bit);
  }
  self.prev=x;self.symbols+=1;
 }
 fn get(&mut self,d:&mut OnlineDec<'_>)->usize{
  let mut node=1;
  for _ in 0..self.bits{
   let(i,base,prior,mix)=self.prob(node);let bit=d.bit(mix as u16);
   self.observe(i,base,prior,mix,bit);node=node*2+usize::from(bit);
  }
  let x=node-self.n;self.prev=x;self.symbols+=1;x
 }
 fn hash(&self)->String{
  let mut v=Vec::with_capacity(4*self.p.len()+48);
  v.extend((self.prev as u64).to_le_bytes());v.extend(self.symbols.to_le_bytes());v.extend(self.prior.hash);
  for &x in self.p.iter().chain(&self.w){v.extend(x.to_le_bytes());}sha256(&v).hex()
 }
 fn encode(&mut self,b:&[u8])->Vec<u8>{
  let mut e=OnlineEnc::new();
  if self.bits==8{for &x in b{self.put(usize::from(x),&mut e);}}
  else{
   assert_eq!(b.len()%5,0);
   for c in b.chunks_exact(5){
    let v=c.iter().enumerate().map(|(i,&x)|u64::from(x)<<(8*i)).sum::<u64>();
    for k in 0..4{self.put(((v>>(10*k))&1023) as usize,&mut e);}
   }
  }
  e.finish()
 }
 fn decode(&mut self,b:&[u8],len:usize)->Vec<u8>{
  let mut d=OnlineDec::new(b);let mut out=Vec::with_capacity(len);
  if self.bits==8{for _ in 0..len{out.push(self.get(&mut d) as u8);}}
  else{
   assert_eq!(len%5,0);
   for _ in 0..len/5{
    let mut v=0u64;for k in 0..4{v|=(self.get(&mut d) as u64)<<(10*k);}
    out.extend(&v.to_le_bytes()[..5]);
   }
  }
  out
 }
}
fn run(enc:bool,bits:usize,prior:Prior,neural:bool)->io::Result<()>{
 let mut input=io::stdin().lock();let mut out=io::stdout().lock();
 let mut header=[0u8;42];header[..8].copy_from_slice(MAGIC);header[8]=bits as u8;header[9]=u8::from(neural);header[10..].copy_from_slice(&prior.hash);
 let mut state=Learner::new(bits,prior,neural);let(mut raw,mut frames,mut archive)=(0u64,0u64,42u64);
 if enc{
  out.write_all(&header)?;let mut b=vec![0;W];
  loop{
   let n=read_block(&mut input,&mut b)?;if n==0{break;}
   if bits==10&&n%5!=0{return Err(bad());}
   let payload=state.encode(&b[..n]);
   out.write_all(&(n as u32).to_le_bytes())?;out.write_all(&(payload.len() as u32).to_le_bytes())?;
   out.write_all(&sha256(&b[..n]).0)?;out.write_all(&payload)?;
   raw+=n as u64;archive+=40+payload.len() as u64;frames+=1;
  }
 }else{
  let mut h=[0;42];input.read_exact(&mut h)?;if h!=header{return Err(bad());}
  loop{
   let mut h=[0u8;40];let got=read_block(&mut input,&mut h)?;if got==0{break;}if got!=40{return Err(bad());}
   let n=u32::from_le_bytes(h[..4].try_into().unwrap()) as usize;let size=u32::from_le_bytes(h[4..8].try_into().unwrap()) as usize;
   if n==0||n>W||size<4||size>12*n+16||(bits==10&&n%5!=0){return Err(bad());}
   let mut payload=vec![0;size];input.read_exact(&mut payload)?;
   let b=state.decode(&payload,n);if sha256(&b).0!=h[8..40]{return Err(bad());}
   out.write_all(&b)?;raw+=n as u64;archive+=40+size as u64;frames+=1;
  }
 }
 out.flush()?;
 eprintln!("SYNC_GLYPH|phase={}|bits={bits}|neural={}|raw_bytes={raw}|frames={frames}|archive_bytes={archive}|symbols={}|state_sha256={}|updates_stored=0",if enc{"encode"}else{"decode"},u8::from(neural),state.symbols,state.hash());
 Ok(())
}
fn main()->io::Result<()>{
 let a=std::env::args().collect::<Vec<_>>();if a.len()!=4{return Err(bad());}
 let enc=match a[1].as_str(){"encode"=>true,"decode"=>false,_=>return Err(bad())};
 let bits:usize=a[2].parse().map_err(|_|bad())?;if bits!=8&&bits!=10{return Err(bad());}
 let neural=a[3]!="cold";let prior=Prior::load(1<<bits,if neural{Some(&a[3])}else{None})?;
 run(enc,bits,prior,neural)
}

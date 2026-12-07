// One student, frozen soft teacher probabilities, persistent C3 phase.
// Two matched arms use identical table capacity and adaptation. Phase is
// advanced only by decoded bits (0=-1,1=+1), never transmitted separately.
// Full corpus fitted priors are explicitly charged; not held-out evidence.
pub const CELLS:usize=1<<20;
pub struct State{history:u32,phase:u8,triad:bool}
impl State{
 pub fn new(triad:bool)->Self{Self{history:0,phase:0,triad}}
 pub fn index(&self,node:usize)->usize{
  let mut h=(u64::from(self.history)<<8)|node as u64;
  if self.triad{h=h*3+u64::from(self.phase);}
  h=h.wrapping_mul(0x9e3779b97f4a7c15);
  h^=h>>29;h=h.wrapping_mul(0xbf58476d1ce4e5b9);
  ((h^(h>>32)) as usize)&(CELLS-1)
 }
 pub fn bit(&mut self,b:i32){assert!(b==0||b==1);self.phase=(self.phase+if b==1{1}else{2})%3;}
 pub fn byte(&mut self,x:u8){self.history=(self.history<<8)|u32::from(x);}
}
pub struct Fit{pub state:State,sum:Vec<u64>,count:Vec<u32>}
impl Fit{
 pub fn new(triad:bool)->Self{Self{state:State::new(triad),sum:vec![0;CELLS],count:vec![0;CELLS]}}
 pub fn observe(&mut self,node:usize,teacher:i32,bit:i32){
  let i=self.state.index(node);self.sum[i]+=teacher as u64;self.count[i]=self.count[i].checked_add(1).unwrap();self.state.bit(bit);
 }
 pub fn freeze(&self,path:&str){
  use std::io::Write;
  let mut f=std::io::BufWriter::new(std::fs::File::create(path).unwrap());
  f.write_all(b"TRIDST01").unwrap();f.write_all(&[u8::from(self.state.triad)]).unwrap();
  for (&s,&n) in self.sum.iter().zip(&self.count){
   let p=((s+32768)/(u64::from(n)+1)).clamp(1,65534) as u16;
   f.write_all(&p.to_le_bytes()).unwrap();
  }
  f.flush().unwrap();
  println!("DISTILL_FREEZE|phase={}|observations={}|occupied={}|table_bytes={}|json=0",u8::from(self.state.triad),self.count.iter().map(|&n|u64::from(n)).sum::<u64>(),self.count.iter().filter(|&&n|n!=0).count(),9+2*CELLS);
 }
}
pub struct Student{pub state:State,prob:Vec<u16>}
impl Student{
 pub fn load(path:&str)->Self{
  let b=std::fs::read(path).unwrap();assert_eq!(b.len(),9+2*CELLS);assert_eq!(&b[..8],b"TRIDST01");assert!(b[8]<=1);
  let prob=b[9..].chunks_exact(2).map(|p|u16::from_le_bytes([p[0],p[1]])).collect::<Vec<_>>();
  assert!(prob.iter().all(|&p|p>0&&p<65535));Self{state:State::new(b[8]==1),prob}
 }
 pub fn predict(&self,node:usize)->i32{i32::from(self.prob[self.state.index(node)])}
 pub fn learn(&mut self,node:usize,bit:i32){
  let i=self.state.index(node);let p=i32::from(self.prob[i]);let err=bit*65536-p;let d=err/32;
  self.prob[i]=(p+if d==0{err.signum()}else{d}).clamp(1,65534) as u16;self.state.bit(bit);
 }
 pub fn receipt(&self)->u64{
  let mut h=u64::from(self.state.history)*3+u64::from(self.state.phase);
  for &p in &self.prob{h=(h^u64::from(p)).wrapping_mul(1099511628211);}
  h
 }
}

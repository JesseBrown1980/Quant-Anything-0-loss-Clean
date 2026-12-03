// New causal integer mixer; original dictionary, range coder and neural prior unchanged.
// Learns from actual recovered glyph bits; no transmitted parameter updates.
// Bounded tagged order-two graph edge memory. A collision is a miss, never a false hit.
const T_BITS:usize=22;
const T_LEN:usize=1<<T_BITS;
#[derive(Clone,Copy)]
struct Cell{tag:u32,p:u16,visits:u16}
struct Learner2{
 base:Learner, prev2:usize, symbols:u64, cells:Vec<Cell>, gate:Vec<u16>,
 hits:u64,misses:u64,evictions:u64
}
impl Learner2{
 fn new(bits:usize,prior:Prior,neural:bool)->Self{
  assert_eq!(bits,10);
  Self{base:Learner::new(bits,prior,neural),prev2:0,symbols:0,
   cells:vec![Cell{tag:u32::MAX,p:2048,visits:0};T_LEN],
   gate:vec![128;1024*10],hits:0,misses:0,evictions:0}
 }
 fn slot(tag:u32)->usize{
  let mut h=tag;h^=h>>16;h=h.wrapping_mul(0x7feb352d);
  h^=h>>15;h=h.wrapping_mul(0x846ca68b);h^=h>>16;
  h as usize&(T_LEN-1)
 }
 fn predict(&mut self,node:usize,depth:usize)->(usize,i32,i32,i32,usize,usize,i32,i32){
  let (i,p1,prior,base_mix)=self.base.prob(node);
  let tag=((self.prev2 as u32)<<20)|((self.base.prev as u32)<<10)|node as u32;
  let s=Self::slot(tag);let c=&mut self.cells[s];
  if c.tag==tag{self.hits+=1;}else{
   self.misses+=1;if c.tag!=u32::MAX{self.evictions+=1;}
   *c=Cell{tag,p:base_mix as u16,visits:0};
  }
  let g=self.base.prev*10+depth;
  let p2=i32::from(c.p);
  // Scale trust by observed count; cold/evicted contexts start from the base.
  let trust=i32::from(c.visits.min(8));
  let w=i32::from(self.gate[g])*trust/8;
  let mix=(base_mix+w*(p2-base_mix)/256).clamp(1,4095);
  (i,p1,prior,base_mix,s,g,p2,mix)
 }
 fn learn(&mut self,t:(usize,i32,i32,i32,usize,usize,i32,i32),bit:u8){
  let (i,p1,prior,base_mix,s,g,p2,mix)=t;
  let target=i32::from(bit)*4096;
  let c=&mut self.cells[s];
  let delta=(target-p2)/if c.visits<32{16}else{64};
  c.p=(p2+if delta==0{(target-p2).signum()}else{delta}).clamp(1,4095) as u16;
  let trust=i64::from(c.visits.min(8));
  let grad=i64::from(target-mix)*i64::from(p2-base_mix)*trust/(8*1048576);
  self.gate[g]=(i64::from(self.gate[g])+grad).clamp(0,256) as u16;
  c.visits=c.visits.saturating_add(1);
  self.base.observe(i,p1,prior,base_mix,bit);
 }
 fn finish_symbol(&mut self,x:usize){
  self.prev2=self.base.prev;self.base.prev=x;self.symbols+=1;self.base.symbols+=1;
 }
 fn put(&mut self,x:usize,e:&mut OnlineEnc){
  let mut node=1;
  for depth in 0..10{
   let bit=((x>>(9-depth))&1) as u8;
   let t=self.predict(node,depth);e.bit(t.7 as u16,bit);self.learn(t,bit);
   node=node*2+usize::from(bit);
  }
  self.finish_symbol(x);
 }
 fn get(&mut self,d:&mut OnlineDec<'_>)->usize{
  let mut node=1;
  for depth in 0..10{
   let t=self.predict(node,depth);let bit=d.bit(t.7 as u16);self.learn(t,bit);
   node=node*2+usize::from(bit);
  }
  let x=node-1024;self.finish_symbol(x);x
 }
 fn hash(&self)->String{
  let mut b=Vec::with_capacity(8*T_LEN+2*self.gate.len()+128);
  b.extend(self.base.hash().as_bytes());
  for v in [self.prev2 as u64,self.symbols,self.hits,self.misses,self.evictions]{b.extend(v.to_le_bytes());}
  for c in &self.cells{b.extend(c.tag.to_le_bytes());b.extend(c.p.to_le_bytes());b.extend(c.visits.to_le_bytes());}
  for &v in &self.gate{b.extend(v.to_le_bytes());}
  sha256(&b).hex()
 }
}

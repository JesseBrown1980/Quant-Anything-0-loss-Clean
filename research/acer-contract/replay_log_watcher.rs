// Watcher-gated replay: first half of a completed frame supplies a
// candidate update; second half supplies strictly later prequential evidence.
// All changes become visible only at the frame boundary. No future raw reads.
// Original prediction and learning rules remain the incumbent.
struct ReplayTrial{index:usize,base:u16,alt:u16,gain:i64,seen:u32}
struct ReplayWatcher{loss:[u32;4096],slots:Vec<u32>,trials:Vec<ReplayTrial>,accepted:u64,considered:u64,validation:u64}
impl ReplayWatcher{
 // Fixed-point -log2(p/4096) in Q16, via integer squaring.
 fn coding_loss(p:u32)->u32{
  assert!((1..=4095).contains(&p));
  let exponent=31-p.leading_zeros();
  let mut x=u64::from(p)<<(31-exponent);
  let mut frac=0u32;
  for j in (0..16).rev(){
   x=(x*x)>>31;
   if x>=1u64<<32{x>>=1;frac|=1<<j;}
  }
  ((12-exponent)<<16)-frac
 }
 fn new(nodes:usize)->Self{
  let loss=std::array::from_fn(|i|if i==0{u32::MAX}else{Self::coding_loss(i as u32)});
  assert_eq!(loss[1],12<<16);assert_eq!(loss[2048],1<<16);
  assert!(loss[1..].windows(2).all(|w|w[0]>=w[1]));
  Self{loss,slots:vec![0;nodes*256],trials:Vec::new(),accepted:0,considered:0,validation:0}}
 fn adapt(p:u16,b:u8)->u16{
  let p=i32::from(p);let err=i32::from(b)*65536-p;let d=err/32;
  (p+if d==0{err.signum()}else{d}).clamp(1,65534) as u16
 }
 fn start(&mut self,m:&CausalGlyphExpert,trace:&[u32],reverse:bool){
  assert!(self.trials.is_empty());
  for j in 0..trace.len(){
   let v=trace[if reverse{trace.len()-1-j}else{j}];let i=(v>>1) as usize;let b=(v&1) as u8;
   if self.slots[i]==0{
    let p=m.prob[i/256][i%256];self.trials.push(ReplayTrial{index:i,base:p,alt:p,gain:0,seen:0});
    self.slots[i]=u32::try_from(self.trials.len()).unwrap();
   }
   let t=&mut self.trials[self.slots[i] as usize-1];// Replay uses one quarter of the ordinary learning rate.
   let p=i32::from(t.alt);let err=i32::from(b)*65536-p;
   t.alt=(p+err/128).clamp(1,65534) as u16;
  }
 }
 fn finish(&mut self,m:&mut CausalGlyphExpert,validation:&[u32]){
  for &v in validation{
   let i=(v>>1) as usize;let bit=(v&1) as u8;let k=self.slots[i];
   if k==0{continue;}
   let t=&mut self.trials[k as usize-1];
   // Match the actual coder's 12-bit probability resolution.
   // Log loss is evaluated before either arm sees this observation.
   let p=usize::from((t.base>>4).clamp(1,4095));
   let q=usize::from((t.alt>>4).clamp(1,4095));
   let (p,q)=if bit==1{(p,q)}else{(4096-p,4096-q)};
   t.gain+=i64::from(self.loss[p])-i64::from(self.loss[q]);
   t.seen+=1;self.validation+=1;
   t.base=Self::adapt(t.base,bit);t.alt=Self::adapt(t.alt,bit);
  }
  for t in self.trials.drain(..){
   let p=&mut m.prob[t.index/256][t.index%256];
   assert_eq!(*p,t.base,"incumbent shadow must match exactly");
   if t.seen>=32{
    self.considered+=1;
    // Fixed preregistered gate; no selection by future frame or final BPC.
    if t.gain>=65536&&t.alt!=t.base{*p=t.alt;self.accepted+=1;}
   }
   self.slots[t.index]=0;
  }
 }
}

// Watcher-gated replay: first half of a completed frame supplies a
// candidate update; second half supplies strictly later prequential evidence.
// All changes become visible only at the frame boundary. No future raw reads.
// Original prediction and learning rules remain the incumbent.
struct ReplayTrial{index:usize,base:u16,alt:u16,gain:i64,seen:u32}
struct ReplayWatcher{slots:Vec<u32>,trials:Vec<ReplayTrial>,accepted:u64,considered:u64,validation:u64}
impl ReplayWatcher{
 fn new(nodes:usize)->Self{Self{slots:vec![0;nodes*256],trials:Vec::new(),accepted:0,considered:0,validation:0}}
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
   let t=&mut self.trials[self.slots[i] as usize-1];t.alt=Self::adapt(t.alt,b);
  }
 }
 fn finish(&mut self,m:&mut CausalGlyphExpert,validation:&[u32]){
  for &v in validation{
   let i=(v>>1) as usize;let bit=(v&1) as u8;let k=self.slots[i];
   if k==0{continue;}
   let t=&mut self.trials[k as usize-1];
   // Integer Brier loss, evaluated BEFORE the observed bit updates either arm.
   let target=i64::from(bit)*4096;
   let e=target-i64::from((t.base>>4).clamp(1,4095));
   let f=target-i64::from((t.alt>>4).clamp(1,4095));
   t.gain+=e*e-f*f;t.seen+=1;self.validation+=1;
   t.base=Self::adapt(t.base,bit);t.alt=Self::adapt(t.alt,bit);
  }
  for t in self.trials.drain(..){
   let p=&mut m.prob[t.index/256][t.index%256];
   assert_eq!(*p,t.base,"incumbent shadow must match exactly");
   if t.seen>=8{
    self.considered+=1;
    // Fixed preregistered gate; no selection by future frame or final BPC.
    if t.gain>0&&t.alt!=t.base{*p=t.alt;self.accepted+=1;}
   }
   self.slots[t.index]=0;
  }
 }
}

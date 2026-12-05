// Experimental 4096-address predictor: two independent accepted 11-bit
// predictor pages plus a causal page-bit probability conditioned on the
// preceding global ID. Both page states persist through bank admissions.
const WIDE_CAP:usize=4096;
struct WidePredictor{
 pages:[IxLearner;2],gate:Vec<u16>,prev:usize,high:u64
}
impl WidePredictor{
 fn new()->io::Result<Self>{
  Ok(Self{pages:[switch_new()?,switch_new()?],gate:vec![2048;WIDE_CAP],prev:0,high:0})
 }
 fn advance(&mut self,x:usize,bit:u8){
  let p=i32::from(self.gate[self.prev]);let diff=i32::from(bit)*4096-p;let d=diff/32;
  self.gate[self.prev]=(p+if d==0{diff.signum()}else{d}).clamp(1,4095) as u16;
  self.prev=x;self.high+=u64::from(bit);
 }
 fn put(&mut self,x:usize,e:&mut OnlineEnc){
  assert!(x<WIDE_CAP);let page=x/2048;let bit=page as u8;
  e.bit(self.gate[self.prev],bit);self.pages[page].put(x%2048,e);self.advance(x,bit);
 }
 fn get(&mut self,d:&mut OnlineDec<'_>)->usize{
  let bit=d.bit(self.gate[self.prev]);let page=usize::from(bit);
  let x=page*2048+self.pages[page].get(d);self.advance(x,bit);x
 }
 fn hash(&self)->String{
  let mut b=Vec::new();b.extend((self.prev as u64).to_le_bytes());b.extend(self.high.to_le_bytes());
  for p in &self.pages{b.extend(p.hash().as_bytes());}
  for g in &self.gate{b.extend(g.to_le_bytes());}
  sha256(&b).hex()
 }
}
// Compare each page's exact local state with independently fed legacy
// predictors, including transitions across the 2047/2048 boundary.
fn wide_selftest()->io::Result<()>{
 let seq=(0..8192usize).map(|j|match j%7{0=>0,1=>2047,2=>2048,3=>4095,_=>(j*7919+j/11)%4096}).collect::<Vec<_>>();
 let mut s=WidePredictor::new()?;let mut e=OnlineEnc::new();
 let mut a=[switch_new()?,switch_new()?];let mut discard=[OnlineEnc::new(),OnlineEnc::new()];
 for &x in &seq{s.put(x,&mut e);a[x/2048].put(x%2048,&mut discard[x/2048]);}
 for (p,r) in s.pages.iter().zip(&a){if p.hash()!=r.hash(){return Err(bad());}}
 let payload=e.finish();let mut decoder=WidePredictor::new()?;let mut d=OnlineDec::new(&payload);
 for &x in &seq{if decoder.get(&mut d)!=x{return Err(bad());}}
 if decoder.hash()!=s.hash()||s.high!=seq.iter().filter(|&&x|x>=2048).count() as u64{return Err(bad());}
 println!("WIDE_SELFTEST|symbols={}|high={}|state_sha256={}|payload_sha256={}|status=PASS",seq.len(),s.high,s.hash(),sha256(&payload).hex());
 Ok(())
}

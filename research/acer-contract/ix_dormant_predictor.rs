// Allocation-only change to IXPG4096. A missing page is logically cold;
// its canonical hash equals the original materialized cold predictor hash.
const WIDE_CAP:usize=4096;
struct WidePredictor{
 pages:[Option<IxLearner>;2],gate:Vec<u16>,prev:usize,high:u64,cold_hash:String
}
impl WidePredictor{
 fn new()->io::Result<Self>{
  let mode=std::env::var("IX_PAGE_ALLOC").unwrap_or_else(|_|"lazy".to_string());
  if !matches!(mode.as_str(),"eager"|"lazy"){return Err(bad());}
  let first=switch_new()?;let cold_hash=first.hash();
  let second=if mode=="eager"{Some(switch_new()?)}else{None};
  Ok(Self{pages:[Some(first),second],gate:vec![2048;WIDE_CAP],prev:0,high:0,cold_hash})
 }
 fn page(&mut self,k:usize)->&mut IxLearner{
  // Prior::load(n,None) is the infallible cold-prior branch.
  self.pages[k].get_or_insert_with(||switch_new().expect("cold predictor"))
 }
 fn advance(&mut self,x:usize,bit:u8){
  let p=i32::from(self.gate[self.prev]);let diff=i32::from(bit)*4096-p;let d=diff/32;
  self.gate[self.prev]=(p+if d==0{diff.signum()}else{d}).clamp(1,4095) as u16;
  self.prev=x;self.high+=u64::from(bit);
 }
 fn put(&mut self,x:usize,e:&mut OnlineEnc){
  assert!(x<WIDE_CAP);let page=x/2048;let bit=page as u8;
  e.bit(self.gate[self.prev],bit);self.page(page).put(x%2048,e);self.advance(x,bit);
 }
 fn get(&mut self,d:&mut OnlineDec<'_>)->usize{
  let bit=d.bit(self.gate[self.prev]);let page=usize::from(bit);
  let x=page*2048+self.page(page).get(d);self.advance(x,bit);x
 }
 fn hash(&self)->String{
  let mut b=Vec::new();b.extend((self.prev as u64).to_le_bytes());b.extend(self.high.to_le_bytes());
  for p in &self.pages{
   if let Some(p)=p{b.extend(p.hash().as_bytes());}else{b.extend(self.cold_hash.as_bytes());}
  }
  for g in &self.gate{b.extend(g.to_le_bytes());}
  sha256(&b).hex()
 }
 fn allocated(&self)->usize{self.pages.iter().flatten().count()}
 fn page_bytes(&self)->usize{
  self.pages.iter().flatten().map(|p|
   (p.base.p.capacity()+p.base.w.capacity()+p.gate.capacity()+p.base.prior.p.capacity())*std::mem::size_of::<u16>()+
   p.base.prior.groups.capacity()*std::mem::size_of::<usize>()+
   p.cells.capacity()*std::mem::size_of::<Cell>()
  ).sum()
 }
}
// The same boundary sequence as PR93, with independent materialized local
// predictors and the original logical hash.
fn wide_selftest()->io::Result<()>{
 let seq=(0..8192usize).map(|j|match j%7{0=>0,1=>2047,2=>2048,3=>4095,_=>(j*7919+j/11)%4096}).collect::<Vec<_>>();
 let mut s=WidePredictor::new()?;let mut e=OnlineEnc::new();
 let mut a=[switch_new()?,switch_new()?];let mut discard=[OnlineEnc::new(),OnlineEnc::new()];
 for &x in &seq{s.put(x,&mut e);a[x/2048].put(x%2048,&mut discard[x/2048]);}
 for (p,r) in s.pages.iter().zip(&a){if p.as_ref().ok_or_else(bad)?.hash()!=r.hash(){return Err(bad());}}
 let payload=e.finish();let mut decoder=WidePredictor::new()?;let mut d=OnlineDec::new(&payload);
 for &x in &seq{if decoder.get(&mut d)!=x{return Err(bad());}}
 if decoder.hash()!=s.hash()||s.high!=seq.iter().filter(|&&x|x>=2048).count() as u64{return Err(bad());}
 println!("WIDE_SELFTEST|symbols={}|high={}|state_sha256={}|payload_sha256={}|status=PASS",seq.len(),s.high,s.hash(),sha256(&payload).hex());
 Ok(())
}

// Experimental INDEXER / retention adapter, not the original live engine.
// Stable append-only glyph identities; training and playback see identical observations.
const GMAGIC3:&[u8;8]=b"ASGROW01";
const START:usize=512;
const END:usize=1024;
#[derive(Clone,Copy,Default)]
struct Observation{count:u32,frames:u32,last:u32}
struct Growth{
 dict:GlyphDict, obs:Vec<Observation>, frame:u32, adaptive:bool,
 promotions:Vec<(u16,u16)>, class:Vec<u8>, seen:u64
}
impl Growth{
 fn new(mut dict:GlyphDict,adaptive:bool)->Self{
  dict.exp.truncate(START);dict.pairs.retain(|_,v|usize::from(*v)<START);dict.cache.clear();
  let class=dict.exp.iter().map(|b|{
   let white=|x:u8|matches!(x,9|10|11|12|13|32);
   if b.iter().all(|&x|white(x)){1}else if b.iter().all(|&x|!white(x)){2}else{0}
  }).collect();
  Self{dict,obs:vec![Observation::default();END*END],frame:0,adaptive,promotions:Vec::new(),class,seen:0}
 }
 fn observe(&mut self,tokens:&[u16]){
  self.frame+=1;self.seen+=tokens.len() as u64;
  if !self.adaptive||self.dict.exp.len()==END{return;}
  let mut touched=Vec::new();
  for t in tokens.windows(2){
   let (a,b)=(t[0],t[1]);let (i,j)=(usize::from(a),usize::from(b));
   if self.class[i]==0||self.class[i]!=self.class[j]||self.dict.exp[i].len()+self.dict.exp[j].len()>40||self.dict.pairs.contains_key(&(a,b)){continue;}
   let k=i*END+j;let o=&mut self.obs[k];o.count=o.count.saturating_add(1);
   if o.last!=self.frame{o.last=self.frame;o.frames+=1;touched.push(k);}
  }
  // Promotion is based on observed reuse across frames, not a claimed oracle
  // gain. Only candidates seen in this frame are considered; deterministic ties.
  touched.retain(|&k|self.obs[k].frames>=2&&self.obs[k].count>=32);
  touched.sort_unstable_by_key(|&k|(std::cmp::Reverse(self.obs[k].count),k));
  for k in touched.into_iter().take(4){
   let (a,b)=(k/END,k%END);
   if self.dict.exp.len()==END{break;}
   let id=self.dict.exp.len() as u16;
   assert!(self.dict.pairs.insert((a as u16,b as u16),id).is_none());
   let mut e=self.dict.exp[a].clone();e.extend_from_slice(&self.dict.exp[b]);
   self.dict.exp.push(e);self.class.push(self.class[a]);self.promotions.push((a as u16,b as u16));
  }
  // Cache entries depend on dictionary version. Invalidate after every update.
  self.dict.cache.clear();
 }
 fn hash(&self)->String{
  let mut b=Vec::with_capacity(12*END*END+16384);
  b.extend(self.dict.hash);b.extend(self.frame.to_le_bytes());b.extend(self.seen.to_le_bytes());b.push(u8::from(self.adaptive));
  for &(a,z) in &self.promotions{b.extend(a.to_le_bytes());b.extend(z.to_le_bytes());}
  for o in &self.obs{b.extend(o.count.to_le_bytes());b.extend(o.frames.to_le_bytes());b.extend(o.last.to_le_bytes());}
  sha256(&b).hex()
 }
}
fn grow_train(state:&mut Learner2,g:&mut Growth,seed:&[u8],rounds:u8){
 for _ in 0..rounds{
  state.prev2=0;state.base.prev=0;
  for frame in seed.chunks(W){
   let tokens=g.dict.tokenize(frame);let mut sink=OnlineEnc::new();
   for &x in &tokens{state.put(usize::from(x),&mut sink);}
   let _=sink.finish();g.observe(&tokens);
  }
 }
 state.prev2=0;state.base.prev=0;
}
fn grow_run(enc:bool,dict:GlyphDict,adaptive:bool,seed:&[u8],rounds:u8)->io::Result<()>{
 if ![0,1,3,9,27,81].contains(&rounds)||rounds==0&&!seed.is_empty()||rounds!=0&&seed.is_empty(){return Err(bad());}
 let mut header=[0u8;74];header[..8].copy_from_slice(GMAGIC3);
 header[8]=rounds;header[9]=u8::from(adaptive);header[10..42].copy_from_slice(&sha256(seed).0);header[42..].copy_from_slice(&dict.hash);
 let mut g=Growth::new(dict,adaptive);let mut state=Learner2::new(10,Prior::load(1024,None)?,false);
 grow_train(&mut state,&mut g,seed,rounds);
 let initial=state.hash();let initial_dict=g.hash();let initial_symbols=state.symbols;let initial_vocab=g.dict.exp.len();
 let mut input=io::stdin().lock();let mut out=io::stdout().lock();let(mut raw,mut frames,mut archive)=(0u64,0u64,74u64);
 if enc{
  out.write_all(&header)?;let mut b=vec![0;W];
  loop{
   let n=read_block(&mut input,&mut b)?;if n==0{break;}
   let tokens=g.dict.tokenize(&b[..n]);let mut e=OnlineEnc::new();
   for &x in &tokens{state.put(usize::from(x),&mut e);}
   let payload=e.finish();
   out.write_all(&(n as u32).to_le_bytes())?;out.write_all(&(tokens.len() as u32).to_le_bytes())?;
   out.write_all(&(payload.len() as u32).to_le_bytes())?;out.write_all(&sha256(&b[..n]).0)?;out.write_all(&payload)?;
   g.observe(&tokens);
   raw+=n as u64;frames+=1;archive+=44+payload.len() as u64;
  }
 }else{
  let mut h=[0;74];input.read_exact(&mut h)?;if h!=header{return Err(bad());}
  loop{
   let mut h=[0u8;44];let got=read_block(&mut input,&mut h)?;if got==0{break;}if got!=44{return Err(bad());}
   let n=u32::from_le_bytes(h[..4].try_into().unwrap()) as usize;let count=u32::from_le_bytes(h[4..8].try_into().unwrap()) as usize;
   let size=u32::from_le_bytes(h[8..12].try_into().unwrap()) as usize;
   if n==0||n>W||count==0||count>n||size<4||size>12*n+16{return Err(bad());}
   let mut payload=vec![0;size];input.read_exact(&mut payload)?;let mut d=OnlineDec::new(&payload);
   let mut b=Vec::with_capacity(n);let mut tokens=Vec::with_capacity(count);
   for _ in 0..count{
    let x=state.get(&mut d);if x>=g.dict.exp.len()||b.len()+g.dict.exp[x].len()>n{return Err(bad());}
    b.extend_from_slice(&g.dict.exp[x]);tokens.push(x as u16);
   }
   if b.len()!=n||sha256(&b).0!=h[12..44]{return Err(bad());}
   out.write_all(&b)?;g.observe(&tokens);
   raw+=n as u64;frames+=1;archive+=44+size as u64;
  }
 }
 out.flush()?;
 eprintln!("GROWTH|phase={}|rounds={rounds}|adaptive={}|seed_bytes={}|seed_symbols={initial_symbols}|seed_sha256={}|initial_state_sha256={initial}|initial_dictionary_sha256={initial_dict}|initial_vocab={initial_vocab}|final_state_sha256={}|final_dictionary_sha256={}|final_vocab={}|promotions={}|target_symbols={}|raw_bytes={raw}|frames={frames}|archive_bytes={archive}|updates_stored=0",
 if enc{"encode"}else{"decode"},u8::from(adaptive),seed.len(),sha256(seed).hex(),state.hash(),g.hash(),g.dict.exp.len(),g.promotions.len(),state.symbols-initial_symbols);
 Ok(())
}
fn main()->io::Result<()>{
 let a=std::env::args().collect::<Vec<_>>();if a.len()!=6{return Err(bad());}
 let enc=match a[1].as_str(){"encode"=>true,"decode"=>false,_=>return Err(bad())};
 let dict=GlyphDict::load(&a[2])?;
 let adaptive=match a[3].as_str(){"fixed"=>false,"adaptive"=>true,_=>return Err(bad())};
 let rounds:u8=a[4].parse().map_err(|_|bad())?;let seed=if rounds==0{Vec::new()}else{std::fs::read(&a[5])?};
 grow_run(enc,dict,adaptive,&seed,rounds)
}

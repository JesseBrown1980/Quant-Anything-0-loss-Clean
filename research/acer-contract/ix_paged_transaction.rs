// Multi-page first-write journal. Each page retains its existing local
// predictor semantics; routing probabilities and global counters also roll back.
struct WideJournal{
 pages:[IxBitmapJournal;2],seen:Vec<u64>,gate:Vec<(usize,u16)>
}
impl WideJournal{
 fn new(s:&WidePredictor)->Self{Self{
  pages:[IxBitmapJournal::new(&s.pages[0]),IxBitmapJournal::new(&s.pages[1])],
  seen:vec![0;WIDE_CAP.div_ceil(64)],gate:Vec::new()
 }}
 fn empty(&self)->bool{self.gate.is_empty()&&self.pages.iter().all(IxBitmapJournal::empty)}
 fn reserved(&self)->usize{self.pages.iter().map(IxBitmapJournal::reserved_bytes).sum::<usize>()+
 self.seen.capacity()*8+self.gate.capacity()*std::mem::size_of::<(usize,u16)>()}
}
fn wide_payloads(s:&mut WidePredictor,frames:&[Vec<usize>])->Vec<Vec<u8>>{
 frames.iter().map(|f|{let mut e=OnlineEnc::new();for &x in f{s.put(x,&mut e);}e.finish()}).collect()
}
fn wide_trial(s:&mut WidePredictor,frames:&[Vec<usize>],j:&mut WideJournal)->io::Result<(Vec<Vec<u8>>,[usize;3],String)>{
 if !j.empty()||frames.iter().flatten().any(|&x|x>=WIDE_CAP){return Err(bad());}
 let before=s.hash();let prev=s.prev;let high=s.high;
 let saved=s.pages.each_ref().map(|p|(p.prev2,p.base.prev,p.symbols,p.base.symbols,p.hits,p.misses,p.evictions));
 let mut out=Vec::new();
 for frame in frames{
  let mut e=OnlineEnc::new();
  for &x in frame{
   let k=x/2048;let local=x%2048;let bit=k as u8;
   if IxBitmapJournal::mark(&mut j.seen,s.prev){j.gate.push((s.prev,s.gate[s.prev]));}
   e.bit(s.gate[s.prev],bit);
   let p=&mut s.pages[k];let mut node=1usize;
   for depth in 0..11{
    let i=p.base.prev*p.base.n+node;
    let tag=((p.prev2 as u64)<<22)|((p.base.prev as u64)<<11)|node as u64;
    let slot=IxLearner::slot(tag);let g=p.base.prev*11+depth;
    j.pages[k].record(p,i,slot,g);
    let bit=((local>>(10-depth))&1) as u8;let t=p.predict(node,depth);
    if (t.0,t.4,t.5)!=(i,slot,g){return Err(bad());}
    e.bit(t.7 as u16,bit);p.learn(t,bit);node=node*2+usize::from(bit);
   }
   p.finish_symbol(local);s.advance(x,bit);
  }
  out.push(e.finish());
 }
 let after=s.hash();
 let counts=j.pages.each_ref().map(|p|{let (a,b,c)=p.counts();a+b+c});
 let counts=[counts[0],counts[1],j.gate.len()];
 for (i,p) in s.pages.iter_mut().enumerate(){
  j.pages[i].restore(p);
  (p.prev2,p.base.prev,p.symbols,p.base.symbols,p.hits,p.misses,p.evictions)=saved[i];
 }
 while let Some((i,v))=j.gate.pop(){s.gate[i]=v;IxBitmapJournal::unmark(&mut j.seen,i);}
 s.prev=prev;s.high=high;
 if !j.empty()||s.hash()!=before{return Err(bad());}
 Ok((out,counts,after))
}
fn wide_trial_selftest()->io::Result<()>{
 let mut s=WidePredictor::new()?;let mut e=OnlineEnc::new();
 for i in 0..4096usize{s.put((i*7919+i/7)%4096,&mut e);}
 let before=s.hash();let mut j=WideJournal::new(&s);
 if wide_trial(&mut s,&[vec![0,4096]],&mut j).is_ok()||s.hash()!=before{return Err(bad());}
 for n in [0usize,1,27,243,2187,8192,243,0]{
  let frames=(0..3).map(|k|(0..n).map(|i|match i%7{0=>2047,1=>2048,2=>4095,_=>(i*31337+k*97+i/9)%4096}).collect::<Vec<_>>()).collect::<Vec<_>>();
  let mut copy=s.clone();let expected=wide_payloads(&mut copy,&frames);let target=copy.hash();
  let (actual,c,h)=wide_trial(&mut s,&frames,&mut j)?;
  if actual!=expected||h!=target||s.hash()!=before||j.seen.iter().any(|&x|x!=0)||
    j.pages.iter().any(|p|p.p_seen.iter().chain(&p.c_seen).chain(&p.g_seen).any(|&x|x!=0)){return Err(bad());}
  println!("WIDE_TX_TEST|symbols={}|page0={}|page1={}|routing={}|status=PASS",3*n,c[0],c[1],c[2]);
 }
 Ok(())
}
fn wide_probe(mut dict:GlyphDict,mode:&str,policy:&str,schedule:&str,paths:&[String])->io::Result<()>{
 if !matches!(mode,"copy"|"bitmap")||!matches!(policy,"fixed"|"select")||paths.is_empty()||paths.len()>32{return Err(bad());}
 let mut raw=Vec::new();io::stdin().take(16_000_001).read_to_end(&mut raw)?;
 let sc=std::fs::read(schedule)?;if sc.is_empty()||sc.len()%6!=0||sc.len()/6>1024||raw.len()>16_000_000{return Err(bad());}
 let mut lib=WideLibrary::new(&dict)?;let mut state=WidePredictor::new()?;let mut journal=WideJournal::new(&state);
 let mut pos=0usize;let mut visible=0usize;let mut calls=0usize;let mut total=[0usize;3];let mut peak=0usize;
 for (seg,h) in sc.chunks_exact(6).enumerate(){
  let n=switch_u32(&h[..4]);let k=usize::from(h[4]);let v=usize::from(h[5]);
  if n==0||n>1_000_000||v<visible||v==0||v>paths.len()||k>=v{return Err(bad());}
  let before=state.hash();
  if v>visible{
   let old=if visible>0{Some(lib.digest(visible)?)}else{None};
   for p in &paths[visible..v]{lib.admit(&dict,p)?;}
   if let Some(hash)=old{if lib.digest(visible)?!=hash{return Err(bad());}}
   if state.hash()!=before{return Err(bad());}visible=v;
  }
  let b=switch_take(&raw,&mut pos,n)?;
  let mut routes=vec![0,k];routes.sort_unstable();routes.dedup();
  let mut candidates=Vec::new();
  for route in routes{
   let mut frames=Vec::new();
   for f in b.chunks(W){
    let ids=lib.banks[route].tokenize(&mut dict,f).iter().map(|&x|lib.maps[route][usize::from(x)]).collect::<Vec<_>>();
    let mut back=Vec::new();for &x in &ids{back.extend_from_slice(&lib.exp[x]);}if back!=f{return Err(bad());}
    frames.push(ids);
   }
   let (payload,c,after)=if mode=="bitmap"{wide_trial(&mut state,&frames,&mut journal)?}else{
    let mut copy=state.clone();let payload=wide_payloads(&mut copy,&frames);(payload,[0;3],copy.hash())
   };
   if state.hash()!=before{return Err(bad());}
   calls+=1;for i in 0..3{total[i]+=c[i];}peak=peak.max(journal.reserved());
   let cost=payload.iter().map(Vec::len).sum::<usize>();
   let digests=payload.iter().map(|p|sha256(p).hex()).collect::<Vec<_>>().join(",");
   println!("WIDE_TRIAL|segment={seg}|route={route}|cost={cost}|digests={digests}|after={after}");
   candidates.push((cost,route,frames,payload,after));
  }
  let best=if policy=="fixed"{candidates.iter().position(|r|r.1==k).ok_or_else(bad)?}else{
   (0..candidates.len()).min_by_key(|&i|(candidates[i].0,candidates[i].1)).ok_or_else(bad)?
  };
  let (cost,route,frames,payload,after)=&candidates[best];
  if wide_payloads(&mut state,frames)!=*payload||state.hash()!=*after{return Err(bad());}
  println!("WIDE_COMMIT|segment={seg}|route={route}|visible={v}|cost={cost}|before={before}|after={after}|map_sha256={}",lib.digest(v)?);
 }
 if pos!=raw.len()||visible!=paths.len(){return Err(bad());}
 println!("WIDE_FINAL|calls={calls}|state_sha256={}|raw_sha256={}|global_ids={}|high_symbols={}|initializations=1",state.hash(),sha256(&raw).hex(),lib.exp.len(),state.high);
 eprintln!("WIDE_WORK|clones={}|rollbacks={}|page0={}|page1={}|routing={}|reserved_bytes={peak}",if mode=="copy"{calls}else{0},if mode=="bitmap"{calls}else{0},total[0],total[1],total[2]);
 Ok(())
}

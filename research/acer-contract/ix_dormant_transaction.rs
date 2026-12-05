// Research-only: preserve allocation topology as well as logical state.
type DormantTrial=(Vec<Vec<u8>>,String,usize);
fn dormant_payloads(s:&mut WidePredictor,frames:&[Vec<usize>])->Vec<Vec<u8>>{
 frames.iter().map(|f|{let mut e=OnlineEnc::new();for &x in f{s.put(x,&mut e);}e.finish()}).collect()
}
fn dormant_trial(s:&mut WidePredictor,frames:&[Vec<usize>])->io::Result<DormantTrial>{
 if frames.iter().flatten().any(|&x|x>=WIDE_CAP){return Err(bad());}
 let before=s.hash();let alloc=s.allocated();let bytes=s.page_bytes();
 let prev=s.prev;let high=s.high;
 let saved=s.pages.each_ref().map(|p|p.as_ref().map(|p|
  (p.prev2,p.base.prev,p.symbols,p.base.symbols,p.hits,p.misses,p.evictions)));
 let mut journals=s.pages.each_ref().map(|p|p.as_ref().map(IxBitmapJournal::new));
 let mut seen=vec![0;WIDE_CAP.div_ceil(64)];let mut gate=Vec::new();
 let mut out=Vec::new();let mut peak=alloc;
 let mut valid=true;
 'frames: for frame in frames{
  let mut e=OnlineEnc::new();
  for &x in frame{
   let k=x/2048;let local=x%2048;let bit=k as u8;
   if IxBitmapJournal::mark(&mut seen,s.prev){gate.push((s.prev,s.gate[s.prev]));}
   e.bit(s.gate[s.prev],bit);
   let p=s.page(k);
   if let Some(j)=&mut journals[k]{
    let mut node=1usize;
    for depth in 0..11{
     let i=p.base.prev*p.base.n+node;
     let tag=((p.prev2 as u64)<<22)|((p.base.prev as u64)<<11)|node as u64;
     let slot=IxLearner::slot(tag);let g=p.base.prev*11+depth;
     j.record(p,i,slot,g);
     let b=((local>>(10-depth))&1) as u8;let t=p.predict(node,depth);
     if (t.0,t.4,t.5)!=(i,slot,g){valid=false;break 'frames;}
     e.bit(t.7 as u16,b);p.learn(t,b);node=node*2+usize::from(b);
    }
    p.finish_symbol(local);
   }else{
    // The page did not exist at entry. Discard the entire trial page on rollback.
    p.put(local,&mut e);
   }
   s.advance(x,bit);peak=peak.max(s.allocated());
  }
  out.push(e.finish());
 }
 let after=s.hash();
 for (k,entry) in saved.into_iter().enumerate(){
  if let Some(v)=entry{
   let p=s.pages[k].as_mut().ok_or_else(bad)?;
   let j=journals[k].as_mut().ok_or_else(bad)?;
   j.restore(p);
   (p.prev2,p.base.prev,p.symbols,p.base.symbols,p.hits,p.misses,p.evictions)=v;
   if !j.empty()||j.p_seen.iter().chain(&j.c_seen).chain(&j.g_seen).any(|&x|x!=0){valid=false;}
  }else{s.pages[k]=None;}
 }
 while let Some((i,v))=gate.pop(){s.gate[i]=v;IxBitmapJournal::unmark(&mut seen,i);}
 s.prev=prev;s.high=high;
 if !valid||seen.iter().any(|&x|x!=0)||s.hash()!=before||s.allocated()!=alloc||s.page_bytes()!=bytes{return Err(bad());}
 Ok((out,after,peak))
}
fn dormant_tx_selftest()->io::Result<()>{
 let mut trials=0usize;let mut activations=0usize;let mut committed=0usize;
 for mode in ["lazy","eager"]{
  std::env::set_var("IX_PAGE_ALLOC",mode);
  let mut s=WidePredictor::new()?;
  for warm_high in [false,true]{
   let warm=vec![(0..243usize).map(|i|if warm_high{2048+(i*17)%2048}else{(i*17)%2048}).collect::<Vec<_>>()];
   dormant_payloads(&mut s,&warm);
   let before=s.hash();let alloc=s.allocated();let bytes=s.page_bytes();
   if dormant_trial(&mut s,&[vec![0,4096]]).is_ok()||s.hash()!=before||s.allocated()!=alloc{return Err(bad());}
   for n in [0usize,1,27,243,2187,243,0]{
    for upper in [false,true]{
     let frames=(0..3).map(|k|(0..n).map(|i|if upper&&i%3==0{2048+(i*313+k*97)%2048}else{(i*313+k*97)%2048}).collect::<Vec<_>>()).collect::<Vec<_>>();
     // Reconstruct the independent full-copy reference using the exact warm history.
     let mut reference=WidePredictor::new()?;
     let w0=vec![(0..243usize).map(|i|(i*17)%2048).collect::<Vec<_>>()];
     dormant_payloads(&mut reference,&w0);
     if warm_high{dormant_payloads(&mut reference,&warm);}
     if reference.hash()!=before{return Err(bad());}
     let expected=dormant_payloads(&mut reference,&frames);let expected_hash=reference.hash();
     let (actual,after,peak)=dormant_trial(&mut s,&frames)?;
     if actual!=expected||after!=expected_hash||s.hash()!=before||s.allocated()!=alloc||s.page_bytes()!=bytes||peak!=reference.allocated(){return Err(bad());}
     trials+=1;if peak>alloc{activations+=1;}
    }
   }
  }
  // A winning route is replayed and must retain its newly activated page.
  let mut winner=WidePredictor::new()?;
  let frames=vec![vec![2047,2048,4095,0]];
  let (payload,after,_)=dormant_trial(&mut winner,&frames)?;
  if dormant_payloads(&mut winner,&frames)!=payload||winner.hash()!=after||winner.allocated()!=2{return Err(bad());}
  committed+=1;
 }
 if trials!=56||activations!=5||committed!=2{return Err(bad());}
 println!("DORMANT_TX_ACCEPT|trials={trials}|activation_rollbacks={activations}|commit_replays={committed}|status=PASS");
 Ok(())
}
